import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  renameSync,
  rmSync,
  symlinkSync,
  unlinkSync,
  writeFileSync,
} from "node:fs";
import { devNull, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("./scope-state.sh", import.meta.url));

function fixture(t) {
  const cwd = mkdtempSync(join(tmpdir(), "scope-state-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const env = {
    PATH: process.env.PATH,
    HOME: cwd,
    TMPDIR: tmpdir(),
    GIT_CONFIG_GLOBAL: devNull,
    GIT_CONFIG_NOSYSTEM: "1",
    AGENT_STATE_DIR: join(cwd, "state"),
  };
  execFileSync("git", ["init", "-q"], { cwd, env });
  mkdirSync(join(cwd, "src"));
  const run = (...paths) =>
    spawnSync(script, paths, { cwd, env, encoding: "utf8" });
  const state = (...paths) => {
    const result = run(...paths);
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  };
  const origin = (value) => {
    execFileSync("git", ["config", "remote.origin.url", value], { cwd, env });
    return state("src");
  };
  return { cwd, env, run, state, origin };
}

test("a newline in a filename cannot drop a file or include a neighbour", (t) => {
  const { cwd, state } = fixture(t);
  const selected = join(cwd, "src/part\noutside");
  const outside = join(cwd, "outside");
  writeFileSync(selected, "a");
  writeFileSync(outside, "b");
  const before = state("src");
  assert.equal(before.fileCount, 1);
  writeFileSync(outside, "changed");
  assert.equal(state("src/**").digest, before.digest);
  writeFileSync(selected, "changed");
  assert.notEqual(state("src").digest, before.digest);
});

test("a symlink hashes the link itself, including a dangling link", (t) => {
  const { cwd, state } = fixture(t);
  const link = join(cwd, "src/link");
  const target = join(cwd, "outside");
  writeFileSync(target, "a");
  symlinkSync("../outside", link);
  const before = state("src");
  writeFileSync(target, "b");
  assert.equal(state("src").digest, before.digest);
  unlinkSync(link);
  symlinkSync("../missing", link);
  const after = state("src");
  assert.equal(after.fileCount, 1);
  assert.notEqual(after.digest, before.digest);
});

test("a tracked path under a replaced directory cannot follow a parent link", (t) => {
  const { cwd, env, state } = fixture(t);
  writeFileSync(join(cwd, "src/file"), "original");
  execFileSync("git", ["add", "src/file"], { cwd, env });
  renameSync(join(cwd, "src"), join(cwd, "outside"));
  symlinkSync("outside", join(cwd, "src"));
  const before = state("src");
  writeFileSync(join(cwd, "outside/file"), "external change");
  assert.equal(state("src").digest, before.digest);
  assert.equal(before.fileCount, 1);
});

test("an empty selector never silently hashes the whole repository", (t) => {
  const { cwd, run } = fixture(t);
  writeFileSync(join(cwd, "outside"), "out of scope");
  for (const paths of [[""], ["src", ""], ["/**"]]) {
    const result = run(...paths);
    assert.equal(result.status, 2);
    assert.equal(result.stdout, "");
  }
});

test("state paths with quotes and backslashes round-trip through JSON", (t) => {
  const { cwd, env, state } = fixture(t);
  env.AGENT_STATE_DIR = join(cwd, 'a"b\\c\n\t');
  const { ledger, repoKey, fileCount } = state("src");
  assert.equal(fileCount, 0);
  assert.equal(
    ledger,
    join(
      env.AGENT_STATE_DIR,
      "architecture-hardening-loop",
      "ledgers",
      repoKey + ".md",
    ),
  );
});

test("a frozen filename is literal even when it looks like a Git selector", (t) => {
  const { cwd, env, state } = fixture(t);
  for (const name of ["[id]", "i", "d"]) {
    mkdirSync(join(cwd, "src", name));
    writeFileSync(join(cwd, "src", name, "index.ts"), name);
  }
  writeFileSync(join(cwd, ":(exclude)other"), "selected");
  assert.equal(state("src/[id]/index.ts").fileCount, 1);
  assert.equal(state(":(exclude)other").fileCount, 1);
  assert.equal(state("src/**/index.ts").fileCount, 3);
  env.GIT_LITERAL_PATHSPECS = "0";
  assert.equal(state("src/[id]/index.ts").fileCount, 1);
  env.GIT_LITERAL_PATHSPECS = "1";
  writeFileSync(join(cwd, "src/*"), "literal");
  assert.equal(state("src/*").fileCount, 1);
});

test("a nested glob cannot collapse into the whole parent directory", (t) => {
  const { cwd, state } = fixture(t);
  writeFileSync(join(cwd, "src/top"), "top");
  mkdirSync(join(cwd, "src/sub"));
  writeFileSync(join(cwd, "src/sub/x"), "nested");
  assert.deepEqual(state("src/*/**"), state("src/sub"));
  assert.deepEqual(state("src/*/*"), state("src/sub"));
  assert.deepEqual(state("src/**"), state("src"));
});

test("hyphenated repos keep the original ledger, including unmarked history", (t) => {
  const { cwd, env, origin, state } = fixture(t);
  writeFileSync(join(cwd, "src/file"), "unchanged");
  const { digest } = state("src");
  const dir = join(
    env.AGENT_STATE_DIR,
    "architecture-hardening-loop",
    "ledgers",
  );
  mkdirSync(dir, { recursive: true });
  const history = [
    "CANDIDATE | earlier | a | Backlog",
    "CANDIDATE | earlier | b | Reject",
    "CANDIDATE | earlier | c | Fixed (Local)",
    `RUN | earlier | digest: ${digest} | result: NO_ACTIONABLE_FINDINGS`,
    "",
  ].join("\n");
  for (const [url, repoKey] of [
    [
      "git@github.com:Adonis0123/adonis-skills.git",
      "github.com-Adonis0123-adonis-skills",
    ],
    [
      "https://github.com/Adonis0123/adonis-skills.git/",
      "github.com-Adonis0123-adonis-skills",
    ],
    [
      "git@git-host:my-team/sub-group/my-repo.git",
      "git-host-my-team-sub-group-my-repo",
    ],
    ["ssh://git@host:2222/team-name/a--b.git", "host-2222-team-name-a-b"],
    ["file:///repos/abc@domain/work.git", "domain-work"],
  ]) {
    const ledger = join(dir, repoKey + ".md");
    writeFileSync(ledger, history);
    const result = origin(url);
    assert.equal(result.repoKey, repoKey);
    assert.equal(result.ledger, ledger);
    assert.equal(result.fileCount, 1);
    assert.equal(result.digest, digest);
    assert.equal(result.legacyLedger, undefined);
    assert.equal(readFileSync(result.ledger, "utf8"), history);
  }
});

test("separate origin paths cannot share a ledger after punctuation folding", (t) => {
  const { cwd, env, state, origin } = fixture(t);
  env.AGENT_STATE_DIR = join(cwd, 'a"b\\c\n\t');
  const first = origin("git@host:a-b/c.git");
  assert.equal(first.repoKey, "host-a-b-c");
  assert.match(first.originId, /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/);
  mkdirSync(dirname(first.ledger), { recursive: true });
  const history = `ORIGIN | ${first.originId}\nRUN | earlier | result: NO_ACTIONABLE_FINDINGS\n`;
  writeFileSync(first.ledger, history);

  const second = origin("git@host:a/b-c.git");
  assert.notEqual(first.ledger, second.ledger);
  assert.equal(second.repoKey, `origin-${second.originId}`);
  assert.equal(second.legacyLedger, first.ledger);
  writeFileSync(second.ledger, "");
  assert.deepEqual(origin("https://host/a/b-c.git"), second);
  writeFileSync(second.ledger, `ORIGIN | ${second.originId}\n`);
  assert.deepEqual(state("src"), second);
  writeFileSync(second.ledger, `ORIGIN | ${second.originId}\nRUN | later\n`);
  assert.deepEqual(state("src"), second);
  assert.deepEqual(origin("https://host/a-b/c.git"), first);
  assert.equal(readFileSync(first.ledger, "utf8"), history);
});

test("a marked repository accepts equivalent SSH paths without changing keys", (t) => {
  const { origin } = fixture(t);
  const first = origin("git@host:/team/my-repo.git");
  mkdirSync(dirname(first.ledger), { recursive: true });
  writeFileSync(first.ledger, `ORIGIN | ${first.originId}\n`);
  assert.deepEqual(origin("ssh://git@host/team/my-repo.git"), first);
});

test("a marked local directory keeps its ledger with a trailing slash", (t) => {
  const { origin } = fixture(t);
  const first = origin("/x/c#/one.git");
  assert.equal(first.repoKey, "x-c-one");
  mkdirSync(dirname(first.ledger), { recursive: true });
  writeFileSync(first.ledger, `ORIGIN | ${first.originId}\n`);
  assert.deepEqual(origin("file:///x/c#/one.git/"), first);
});

for (const [url, repoKey] of [
  ["https://host/team/project.git?view=one", "host-team-project.git-view-one"],
  ["https://host/team/project.git#ref", "host-team-project.git-ref"],
  ["git+ssh://host/team/project.git", "git-ssh-host-team-project"],
  ["HTTPS://host/team/project.git", "HTTPS-host-team-project"],
  [
    "git@host:team/project.git?redirect=https://other/path",
    "host-team-project.git-redirect-https-other-path",
  ],
]) {
  test(`raw origin keeps the HEAD ledger for ${url}`, (t) => {
    const { env, origin } = fixture(t);
    const dir = join(
      env.AGENT_STATE_DIR,
      "architecture-hardening-loop",
      "ledgers",
    );
    const ledger = join(dir, repoKey + ".md");
    mkdirSync(dir, { recursive: true });
    writeFileSync(ledger, "RUN | earlier\n");
    const result = origin(url);
    assert.equal(result.repoKey, repoKey);
    assert.equal(result.ledger, ledger);
    assert.equal(result.legacyLedger, undefined);
    writeFileSync(ledger, `ORIGIN | ${result.originId}\nRUN | earlier\n`);
    assert.deepEqual(origin(url), result);
  });
}

for (const char of ["#", "?"]) {
  test(`local paths retain the part after ${char}`, (t) => {
    const { origin } = fixture(t);
    const one = origin(`/x/c${char}/one`);
    const two = origin(`/x/c${char}/two`);
    assert.equal(one.repoKey, "x-c-one");
    assert.equal(two.repoKey, "x-c-two");
    assert.notEqual(one.originId, two.originId);
    assert.notEqual(one.ledger, two.ledger);
    assert.equal(one.legacyLedger, undefined);
    assert.equal(two.legacyLedger, undefined);
  });
}

for (const [a, b] of [
  ["/x/c#/one", "/x/c?/one"],
  ["/x/a:b", "/x/a/b"],
  ["/x/repo.git", "/x/repo"],
  ["team/repo", "team:repo"],
  ["/#", "/?"],
  ["alice@host:project.git", "bob@host:project.git"],
  ["alice@host:project.git", "alice@host:project"],
  ["git@host:project.git", "git@host:/project.git"],
  ["ssh://git@host/team/repo.git", "ssh://git@host/team/repo"],
  ["file://server/team/project.git", "https://server/team/project.git"],
  ["https://host//org/repo.git", "https://host/org/repo.git"],
  ["https://host?repo=a//b", "https://host?repo=a/b"],
  ["https://host/project.git?ref", "https://host/project.git#ref"],
  ["https://host/project?ref", "https://host/project?ref.git"],
]) {
  test(`only a recorded collision separates ${a} from ${b}`, (t) => {
    const { origin } = fixture(t);
    const first = origin(a);
    const unclaimed = origin(b);
    assert.equal(unclaimed.repoKey, first.repoKey);
    assert.notEqual(unclaimed.originId, first.originId);
    mkdirSync(dirname(first.ledger), { recursive: true });
    writeFileSync(first.ledger, `ORIGIN | ${first.originId}\n`);
    const second = origin(b);
    assert.notEqual(second.ledger, first.ledger);
    assert.equal(second.legacyLedger, first.ledger);
    assert.equal(second.originId, unclaimed.originId);
    assert.deepEqual(origin(a), first);
  });
}

test("an origin-shaped local path cannot claim another repo's fallback", (t) => {
  const { origin } = fixture(t);
  const first = origin("git@host:a-b/c.git");
  const second = origin("git@host:a/b-c.git");
  const third = origin(`/origin-${second.originId}`);
  mkdirSync(dirname(first.ledger), { recursive: true });
  for (const owner of [first, third]) {
    writeFileSync(owner.ledger, `ORIGIN | ${owner.originId}\n`);
  }
  const resolved = origin("git@host:a/b-c.git");
  assert.notEqual(resolved.ledger, first.ledger);
  assert.notEqual(resolved.ledger, third.ledger);
  assert.equal(resolved.legacyLedger, first.ledger);
  writeFileSync(
    resolved.ledger,
    `ORIGIN | ${resolved.originId}\nRUN | later\n`,
  );
  assert.deepEqual(origin("git@host:a/b-c.git"), resolved);
});

test("multiple batches preserve ordinary Git blob rows around a linked path", (t) => {
  const { cwd, state } = fixture(t);
  const blob = (input) =>
    createHash("sha1")
      .update(`blob ${Buffer.byteLength(input)}\0`)
      .update(input)
      .digest("hex");
  let rows = "";
  for (let i = 0; i < 513; i++) {
    const name = "src/" + String(i).padStart(4, "0");
    writeFileSync(join(cwd, name), name);
    rows += `${name} ${blob(name)}\n`;
  }
  for (let i = 0; i < 300; i++) {
    const name = "src/" + "x".repeat(220) + String(i).padStart(3, "0");
    writeFileSync(join(cwd, name), name);
    rows += `${name} ${blob(name)}\n`;
  }
  symlinkSync("missing", join(cwd, "src/linked"));
  assert.equal(state("src/**").fileCount, 814);
  unlinkSync(join(cwd, "src/linked"));
  assert.equal(state("src", "src/**").digest, blob(rows));
});
