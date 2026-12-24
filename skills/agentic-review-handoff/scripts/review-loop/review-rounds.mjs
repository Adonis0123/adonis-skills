/**
 * Round budget for code reviews sent through `consult` instead of `review-loop run`.
 *
 * A caller that loops `consult` over a diff bypasses run's 3-round budget and its
 * blocking/non-blocking split, so reviews keep finding P2/P3 edge cases forever.
 * This counts rounds per review target and blocks round 4+ unless the user granted more.
 * Counting is best effort: any failure here lets the consult through with a warning.
 *
 * State: ${XDG_STATE_HOME:-~/.local/state}/agentic-review-handoff/consult-rounds.json
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";

export const REVIEW_ROUND_LIMIT = 3;
export const ROUND_IDLE_RESET_MS = 8 * 60 * 60 * 1000;
export const GRANT_ENV = "REVIEW_EXTRA_ROUNDS_GRANTED_BY_USER";

// ASCII path chars only: questions are Chinese and a path is often followed by `，` with no space.
const ABS_PATH = /(?:~|\/)[A-Za-z0-9._\-/@+~]+/g;
const DIFF_RANGE =
  /(?:^|[\s(（`'"：:])[A-Za-z0-9_][A-Za-z0-9_./~^@{}-]*\.\.\.?[A-Za-z0-9_][A-Za-z0-9_./~^@{}-]*/m;
const DIFF_WORDS = /git\s+diff|新增提交|new commits?\b/i;
const WORKTREE_PATH = /worktree\s*[:：]?\s*`?((?:~|\/)[A-Za-z0-9._\-/@+~]+)/gi;
// `review` inside a file or skill name (H4-review-r4.md, agentic-review-handoff, code-review) is not a review request.
const REVIEW_WORDS =
  /审查|复审|评审|代码审核|(?<![-/.\w])re-?review(?![-/\w]|\.\w)|(?<![-/.\w])review(?![-/\w]|\.\w)|PASS\s*\/\s*FAIL/i;

const CN_DIGITS = {
  一: 1,
  二: 2,
  两: 2,
  三: 3,
  四: 4,
  五: 5,
  六: 6,
  七: 7,
  八: 8,
  九: 9,
};

function trimPath(p) {
  return p.replace(/[.\-/]+$/, "") || p;
}

function expandHome(p, env) {
  return p.startsWith("~")
    ? path.join(env.HOME || os.homedir(), p.slice(1))
    : p;
}

/** Paths named right after the word "worktree", in order. */
function worktreeMentions(text) {
  return [...String(text).matchAll(WORKTREE_PATH)].map((m) => trimPath(m[1]));
}

/** A code-review question: a diff range or worktree path, plus a review word. */
export function detectReviewIntent(text) {
  const t = String(text ?? "");
  if (!REVIEW_WORDS.test(t)) return false;
  const hasDiff = DIFF_RANGE.test(t) || DIFF_WORDS.test(t);
  const hasWorktree =
    worktreeMentions(t).length > 0 || /\/\.?worktrees\//.test(t);
  return hasDiff || hasWorktree;
}

function parseCnNumber(s) {
  if (/^\d+$/.test(s)) return Number(s);
  if (s === "十") return 10;
  const m = /^([一二两三四五六七八九])?十([一二三四五六七八九])?$/.exec(s);
  if (m)
    return (m[1] ? CN_DIGITS[m[1]] : 1) * 10 + (m[2] ? CN_DIGITS[m[2]] : 0);
  return CN_DIGITS[s] ?? NaN;
}

/**
 * Highest round the caller declared. `-rN-` is read from the file name only:
 * question bodies cite earlier rounds' files (`H4-r4-fix.md`) and other lanes'.
 */
export function declaredRound(text, questionFile) {
  const found = [];
  for (const m of String(text ?? "").matchAll(
    /第\s*([0-9]+|[一二两三四五六七八九十]+)\s*轮/g,
  ))
    found.push(parseCnNumber(m[1]));
  for (const m of String(text ?? "").matchAll(/\bround\s*#?\s*(\d+)\b/gi))
    found.push(Number(m[1]));
  if (questionFile) {
    for (const m of path.basename(questionFile).matchAll(/-r(\d+)(?=[-_.])/gi))
      found.push(Number(m[1]));
  }
  const valid = found.filter((n) => Number.isInteger(n) && n > 0 && n < 1000);
  return valid.length ? Math.max(...valid) : 0;
}

function gitOut(cwd, args) {
  return execFileSync("git", ["-C", cwd, ...args], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "ignore"],
  }).trim();
}

function gitToplevel(p) {
  try {
    if (!fs.statSync(p).isDirectory()) return null;
    return fs.realpathSync(gitOut(p, ["rev-parse", "--show-toplevel"]));
  } catch {
    return null;
  }
}

/** First path in the question that is a Git work tree; paths after "worktree" win. */
export function resolveReviewWorktree(text, repoRoot, env = process.env) {
  const t = String(text ?? "");
  const candidates = [
    ...worktreeMentions(t),
    ...[...t.matchAll(ABS_PATH)].map((m) => trimPath(m[0])),
  ];
  for (const raw of candidates) {
    const top = gitToplevel(expandHome(raw, env));
    if (top) return top;
  }
  return fs.realpathSync(repoRoot);
}

/** Separates reviews of one branch by lane: `H4-review-r2-question.md` → `H4`. */
export function questionPrefix(questionFile) {
  if (!questionFile) return null;
  const i = path.basename(questionFile).indexOf("-review");
  return i > 0 ? path.basename(questionFile).slice(0, i) : null;
}

export function reviewTargetKey({ repoRoot, text, questionFile, env }) {
  const worktree = resolveReviewWorktree(text, repoRoot, env);
  let branch = null;
  try {
    branch = gitOut(worktree, ["rev-parse", "--abbrev-ref", "HEAD"]);
  } catch {
    /* not a Git work tree: the path alone identifies the target */
  }
  const parts = [fs.realpathSync(repoRoot), worktree, branch ?? ""];
  const prefix = questionPrefix(questionFile);
  if (prefix) parts.push(prefix);
  return { key: parts.join("|"), worktree, branch, prefix };
}

export function roundsStatePath(env = process.env) {
  const base =
    env.XDG_STATE_HOME && path.isAbsolute(env.XDG_STATE_HOME)
      ? env.XDG_STATE_HOME
      : path.join(env.HOME || os.homedir(), ".local", "state");
  return path.join(base, "agentic-review-handoff", "consult-rounds.json");
}

function readState(file) {
  if (!fs.existsSync(file)) return { targets: {} };
  const data = JSON.parse(fs.readFileSync(file, "utf8"));
  if (!data || typeof data.targets !== "object" || data.targets === null)
    throw new Error(`malformed round state: ${file}`);
  return data;
}

/** User grant: extra rounds beyond the limit. Anything but a positive integer grants nothing. */
export function parseGrant(env = process.env) {
  const raw = env[GRANT_ENV];
  if (raw === undefined || raw === "") return 0;
  return /^\d+$/.test(String(raw).trim()) && Number(raw) > 0 ? Number(raw) : 0;
}

/**
 * Round number of this review and whether it may run. Throws on state or Git
 * errors; the caller treats a throw as "let it through".
 */
export function assessReviewRound({ repoRoot, text, questionFile, env, now }) {
  const target = reviewTargetKey({ repoRoot, text, questionFile, env });
  const stateFile = roundsStatePath(env);
  const entry = readState(stateFile).targets[target.key];
  const idle =
    !entry || !(now - Date.parse(entry.updated) <= ROUND_IDLE_RESET_MS);
  const counted = idle ? 0 : Number(entry.round) || 0;
  const declared = declaredRound(text, questionFile);
  const round = Math.max(counted + 1, declared);
  const grant = parseGrant(env);
  const limit = REVIEW_ROUND_LIMIT + grant;
  // Reported only when the grant is what lets this round run.
  const granted = round > REVIEW_ROUND_LIMIT ? grant : 0;
  return {
    ...target,
    stateFile,
    round,
    counted,
    declared,
    limit,
    granted,
    allowed: round <= limit,
  };
}

/** Saves the round after the peer answered; a failed delivery does not use up a round. */
export function recordReviewRound(assessment, now) {
  const { stateFile, key, round, worktree, branch, prefix, granted } =
    assessment;
  const state = readState(stateFile);
  state.targets[key] = {
    round,
    worktree,
    branch,
    ...(prefix ? { prefix } : {}),
    updated: new Date(now).toISOString(),
  };
  // Drop targets idle past the reset window so the file does not grow forever.
  for (const [k, v] of Object.entries(state.targets)) {
    if (!(now - Date.parse(v.updated) <= ROUND_IDLE_RESET_MS))
      delete state.targets[k];
  }
  fs.mkdirSync(path.dirname(stateFile), { recursive: true });
  const tmp = `${stateFile}.${process.pid}.${Date.now()}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(state, null, 2)}\n`, "utf8");
  fs.renameSync(tmp, stateFile);
  if (granted > 0) {
    fs.appendFileSync(
      path.join(path.dirname(stateFile), "consult-rounds.log"),
      `${new Date(now).toISOString()} round=${round} limit=${assessment.limit} ${GRANT_ENV}=${granted} key=${key}\n`,
      "utf8",
    );
  }
}

export function refusalMessage(a) {
  return [
    `[review-loop consult] Refused: this is code review round ${a.round} of ${a.worktree}${a.branch ? ` (branch ${a.branch})` : ""}${a.prefix ? ` ${a.prefix}` : ""}, and the limit is ${a.limit} rounds. The reviewer was not called.`,
    "Next steps:",
    "1. User present: stop and report the remaining findings and each round's verdict to the user in Chinese; the user decides whether to add rounds.",
    // The user reads the deferred line, so its text stays Chinese.
    '2. Unattended: run sideby unattended defer "<N> 条审查发现在 <分支> 上 <轮数> 轮后仍未关闭" and continue with work that does not depend on it.',
    "3. Only small issues left, a few lines each and checkable by a deterministic check (lint, test, script): the coordinator fixes them, reruns the check, and notes in the report that they were not sent for review again.",
    "4. While any P0/P1 remains, do not merge or commit.",
    `Extra rounds need the user's authorization: the user sets ${GRANT_ENV}=<n>, which raises the limit to ${REVIEW_ROUND_LIMIT}+n. An agent must not set it.`,
    "For multi-round reviews prefer review-loop run, which has a round budget and blocking levels.",
  ].join("\n");
}

/** Replaces the decision-consult framing for code reviews; the question follows unchanged. */
export function reviewFraming(round, limit) {
  const lines = [
    "You are a read-only code reviewer (advisory; do not edit files or commit).",
    `This is review round ${round} of at most ${limit} for the same target.`,
    "Respond in English. This overrides any reply-language rule you were given.",
    "",
    "The output format in this frame takes precedence over any format requested in the question below: if the question asks for a PASS/FAIL verdict, use the three verdicts here instead.",
    "",
    "Give exactly one verdict: BLOCKED / PASS_WITH_CONCERNS / PASS.",
    "- BLOCKED: at least one blocking finding.",
    "- PASS_WITH_CONCERNS: no blocking findings, some non-blocking findings.",
    "- PASS: no findings.",
    "",
    "Mark a finding [blocking] only when it meets one of these:",
    "- P0/P1: correctness, data loss, security or a broken contract that real users will hit.",
    "- P2 that meets all three: reproduced, introduced by this diff, and on a real user path.",
    "Mark everything else [non-blocking]; it goes to the backlog and does not block the merge.",
    "These are [non-blocking] by default unless you can show that real users will hit them: React StrictMode double mounting, artificial millisecond-level timing, unverified host or platform behavior.",
    "",
    "Open every finding with three labels: [blocking]/[non-blocking], introduced/pre-existing, reproduced/speculative. Then give file:line, the triggering scenario and the suggested fix. Sort by severity.",
  ];
  if (round >= 2) {
    lines.push(
      "",
      `Scope of round ${round}:`,
      "- Check only whether the previous round's blocking findings are fixed and whether the fix diff introduced regressions.",
      "- If a previous blocking finding was fixed only at the spot that was named, point out the other instances of the same problem.",
      "- Mark any other new finding [non-blocking] unless it is P0/P1.",
    );
  }
  lines.push("", "--- original question ---");
  return lines.join("\n");
}

export const REREVIEW_EFFORT_ENV = "REVIEW_REREVIEW_EFFORT";
export const DEFAULT_REREVIEW_EFFORT = "high";
const EFFORTS = ["minimal", "low", "medium", "high", "xhigh"];

/**
 * Reasoning effort for a code re-review (round 2 and later), or null to keep the configured one.
 * @param {{ round?: number } | null} reviewRound
 * @param {NodeJS.ProcessEnv} env
 */
export function rereviewEffortFor(reviewRound, env = {}) {
  if (!reviewRound || !(reviewRound.round >= 2)) return null;
  const raw = String(env[REREVIEW_EFFORT_ENV] ?? "")
    .trim()
    .toLowerCase();
  if (raw === "default") return null;
  return EFFORTS.includes(raw) ? raw : DEFAULT_REREVIEW_EFFORT;
}
