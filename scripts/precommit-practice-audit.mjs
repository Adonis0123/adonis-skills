// Pre-commit: run the agent-practice-audit suites when a commit changes or deletes its scripts or practice data.
// Runs after lint-staged, so Prettier is not rewriting practices.json while the suites read it. Offline, about 5 s.
import { execFileSync, spawn } from "node:child_process";

const WATCHED =
  /^skills\/agent-practice-audit\/(scripts\/.*\.py|references\/practices\.json|references\/sources\/.*\.md)$/;
const TIMEOUT_MS = 60_000;

const staged = execFileSync("git", ["diff", "--cached", "--name-only"], {
  encoding: "utf8",
}).split("\n");
if (!staged.some((file) => WATCHED.test(file))) process.exit(0);

const cwd = new URL("../skills/agent-practice-audit/scripts/", import.meta.url);
const suites = [
  "test_agent_practice_audit",
  "test_consensus_run",
  "test_measurement",
  "test_prejudge",
];

const run = (suite) =>
  new Promise((resolve) => {
    const child = spawn("python3", ["-m", "unittest", suite], {
      cwd,
      timeout: TIMEOUT_MS,
    });
    let out = "";
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (out += d));
    child.on("error", (e) => resolve({ suite, code: 1, out: String(e) }));
    child.on("close", (code, signal) => {
      if (signal)
        out += `\nstopped by ${signal} (limit ${TIMEOUT_MS / 1000} s)`;
      resolve({ suite, code, out });
    });
  });

const failed = (await Promise.all(suites.map(run))).filter((r) => r.code !== 0);
for (const r of failed) {
  console.error(
    `${r.suite} failed. Rerun: cd skills/agent-practice-audit/scripts && python3 -m unittest ${r.suite}`,
  );
  console.error(r.out.split("\n").slice(-25).join("\n"));
}
process.exitCode = failed.length ? 1 : 0;
