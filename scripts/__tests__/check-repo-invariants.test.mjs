import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { checkRepoInvariants } from "../check-repo-invariants.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..", "..");

function makeMinimalValidRepo() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "repo-invariants-"));
  fs.mkdirSync(path.join(dir, ".agents", "skills"), { recursive: true });
  fs.mkdirSync(path.join(dir, ".claude"), { recursive: true });
  fs.mkdirSync(path.join(dir, "skills", "managed-a"), { recursive: true });

  fs.writeFileSync(path.join(dir, "CLAUDE.md"), "# rules\n");
  fs.symlinkSync("CLAUDE.md", path.join(dir, "AGENTS.md"));
  fs.symlinkSync("../.agents/skills", path.join(dir, ".claude", "skills"));
  fs.writeFileSync(path.join(dir, "README.md"), "[中文](README.zh-CN.md)\n");
  fs.writeFileSync(path.join(dir, "README.zh-CN.md"), "[English](README.md)\n");
  fs.writeFileSync(
    path.join(dir, "skills", "managed-a", "SKILL.md"),
    "---\nname: managed-a\n---\n",
  );
  fs.writeFileSync(
    path.join(dir, ".export-manifest.json"),
    JSON.stringify({
      managed: ["skills/managed-a"],
      files: [{ path: "skills/managed-a/SKILL.md" }],
    }),
  );
  return dir;
}

test("current repository passes all repo invariant checks", () => {
  assert.deepEqual(checkRepoInvariants(repoRoot), []);
});

test("detects broken symlinks, unpaired READMEs, missing reciprocal links, and unmanifested managed files", () => {
  const dir = makeMinimalValidRepo();
  try {
    assert.deepEqual(checkRepoInvariants(dir), []);

    fs.unlinkSync(path.join(dir, "AGENTS.md"));
    fs.writeFileSync(path.join(dir, "AGENTS.md"), "# copy instead of symlink");

    fs.mkdirSync(path.join(dir, "plugins", "demo"), { recursive: true });
    fs.writeFileSync(
      path.join(dir, "plugins", "demo", "README.md"),
      "# demo without zh\n",
    );

    fs.writeFileSync(path.join(dir, "README.md"), "# missing zh link\n");
    fs.writeFileSync(
      path.join(dir, "skills", "managed-a", "local-edit.md"),
      "stray file",
    );

    const errors = checkRepoInvariants(dir);
    assert.equal(errors.length, 4);
    assert.match(errors[0], /AGENTS\.md.*软链/);
    assert.match(errors[1], /README\.md.*README\.zh-CN\.md/);
    assert.match(errors[2], /plugins\/demo.*双语配对/);
    assert.match(errors[3], /local-edit\.md.*export-manifest\.json/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("detects tracked or unignored python bytecode under skills/", () => {
  const dir = makeMinimalValidRepo();
  try {
    execFileSync("git", ["init", "-q"], { cwd: dir });
    fs.mkdirSync(path.join(dir, "skills", "demo", "scripts", "__pycache__"), {
      recursive: true,
    });
    fs.writeFileSync(
      path.join(dir, "skills", "demo", "scripts", "__pycache__", "run.pyc"),
      "pyc",
    );
    const errors = checkRepoInvariants(dir);
    assert.equal(errors.length, 1);
    assert.match(errors[0], /Python 字节码缓存.*\.pyc/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
