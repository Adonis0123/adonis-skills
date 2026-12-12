#!/usr/bin/env node
/**
 * grill-ledger — deterministic gate for grill-autopilot.
 *
 *   node grill-ledger.mjs check --answers=<proxy-reply.md> --ledger=<ledger.json> --round=<n> [--ids=Q1,Q2] [--attempt=2] [--out=<gate.json>]
 *   node grill-ledger.mjs redteam --verdicts=<redteam.md> --ledger=<ledger.json> [--out=<json>]
 *
 * `check` parses the Proxy's answer blocks, rejects incomplete ones, classifies
 * each answer as Decided / Assumption / Escalation, merges it into the ledger
 * and reports whether a stop rule fired.
 *
 * `redteam` stores the red-team's `Q<n>: hold` / `Q<n>: overturn: <why>` lines
 * on the ledger and lists the overturned ids in `reopen`. It settles nothing:
 * those questions go back to the Proxy for one more round, and the `check` of
 * that round classifies the re-answer (changed → the usual rules, marked
 * `amended`; unchanged → Escalation). Only when no round is left does it
 * escalate them itself.
 *
 * Both print one JSON object (also written to --out). Exit 0 includes a
 * completed repair or advisory review with no usable blocks. Exit 1 means a
 * block must be re-asked or the input was refused, 2 means a usage error.
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const MAX_ROUNDS = 8;
export const MAX_REVERSALS = 2;
export const STALL_ROUNDS = 2;
export const REDTEAM_DISAGREE =
  "red-team and Proxy disagree on a hard-to-reverse choice";
export const REDTEAM_NO_ROUND =
  "red-team overturned; no round left to resolve it";

const FIELDS = {
  decision: /^decision$/i,
  reason: /^reason$/i,
  evidence: /^evidence$/i,
  confidence: /^confidence$/i,
  reversibility: /^reversibility$/i,
  kind: /^kind$/i,
  revisit: /^revisit(?: if)?$/i,
};
const CONFIDENCE = ["high", "medium", "low"];
const REVERSIBILITY = ["easy", "costly"];
const KINDS = ["scope", "term", "solution", "taste", "fact", "side-effect"];
const OPEN = /^open(?:\s*$|\s*[:：—–]|\s+-\s)/i;
const NO_EVIDENCE = /^(none|n\/a|-|无)$/i;
// Recognize source references, not claims such as "looked at the repo".
// URL/path shapes are accepted; bare filenames must exist. The host verifies relevance.
const SOURCE_REFERENCE =
  /https?:\/\/[^\s)]+|(?:^|[\s`(;])\/?(?:[\w@.-]+\/)+[\w.-]*/i;

function hasSourceReference(evidence) {
  if (SOURCE_REFERENCE.test(evidence)) return true;
  // Bare filenames, including extensionless ones, must exist in the repo cwd.
  return evidence.split(";").some((citation) => {
    const target =
      citation.trim().match(/^\[[^\]]*\]\(([^)]+)\)$/)?.[1] ?? citation.trim();
    const file = target
      .replace(/^`|`$/g, "")
      .replace(/[:#]\d+(?:[-:]\d+)?$/, "")
      .replace(/`$/, "");
    try {
      return fs.statSync(path.resolve(file)).isFile();
    } catch {
      return false;
    }
  });
}

/** How to fix each missing or invalid field; sent back to the Proxy on re-ask. */
const FIX = {
  decision:
    "add `- Decision: <choice>` or `- Decision: OPEN` when it cannot be settled",
  reason: "add `- Reason: <why this choice beats the alternatives>`",
  evidence:
    "add `- Evidence: <URL or repo path>[; more]`, or `none` for scope/term/taste questions",
  confidence: "set `- Confidence:` to high, medium or low",
  reversibility:
    "set `- Reversibility:` to easy or costly (costly = migration, rework or cross-team change to undo)",
  kind: `set \`- Kind:\` to one of ${KINDS.join(", ")}`,
  revisit: "add `- Revisit if: <evidence that would change this answer>`",
  solutionEvidence:
    "solution answers need at least one URL or repo path in Evidence",
};

/**
 * Splits a Proxy reply into `### Q<n>` blocks of `- Field: value` lines.
 * @param {string} text
 * @returns {{ id: string, fields: Record<string, string> }[]}
 */
export function parseAnswers(text) {
  const blocks = [];
  let current = null;
  for (const raw of String(text ?? "").split("\n")) {
    const head = raw.match(/^#{2,4}\s*(Q\d+)\b/i);
    if (head) {
      current = { id: head[1].toUpperCase(), fields: {} };
      blocks.push(current);
      continue;
    }
    if (!current) continue;
    const line = raw.match(/^\s*[-*]\s*\**([A-Za-z ]+?)\**\s*:\s*(.*)$/);
    if (!line) continue;
    const key = Object.keys(FIELDS).find((k) => FIELDS[k].test(line[1].trim()));
    if (key && current.fields[key] == null)
      current.fields[key] = line[2].trim();
  }
  return blocks;
}

/**
 * @param {Record<string, string>} f
 * @returns {string[]} problems, each phrased as a fix
 */
export function validate(f) {
  const problems = [];
  for (const key of Object.keys(FIELDS)) {
    if (!f[key]) problems.push(FIX[key]);
  }
  if (f.confidence && !CONFIDENCE.includes(f.confidence.toLowerCase()))
    problems.push(FIX.confidence);
  if (f.reversibility && !REVERSIBILITY.includes(f.reversibility.toLowerCase()))
    problems.push(FIX.reversibility);
  if (f.kind && !KINDS.includes(f.kind.toLowerCase())) problems.push(FIX.kind);
  if (
    f.kind?.toLowerCase() === "solution" &&
    f.decision &&
    !OPEN.test(f.decision) &&
    (!f.evidence ||
      NO_EVIDENCE.test(f.evidence) ||
      !hasSourceReference(f.evidence))
  ) {
    problems.push(FIX.solutionEvidence);
  }
  return [...new Set(problems)];
}

/**
 * Confidence alone never authorizes a choice: reversibility and kind decide first.
 * @param {Record<string, string>} f possibly incomplete fields during a format repair
 * @returns {{ status: 'Decided'|'Assumption'|'Escalation', why: string, hardToReverse: boolean }}
 */
export function classify(f) {
  const kind = f.kind?.toLowerCase();
  const costly = f.reversibility?.toLowerCase() === "costly";
  const confidence = f.confidence?.toLowerCase();
  if (kind === "side-effect") {
    return {
      status: "Escalation",
      why: "side effect (safety, external send, payment or deletion)",
      hardToReverse: costly,
    };
  }
  if (kind === "fact") {
    return {
      status: "Escalation",
      why: "a fact only the user knows",
      hardToReverse: costly,
    };
  }
  if (OPEN.test(f.decision)) {
    return {
      status: "Escalation",
      why:
        kind === "fact"
          ? "a fact only the user knows"
          : "the Proxy could not settle it",
      hardToReverse: costly,
    };
  }
  if (costly && confidence === "low") {
    return {
      status: "Escalation",
      why: "hard to reverse with weak evidence",
      hardToReverse: true,
    };
  }
  if (kind === "taste") {
    return {
      status: "Assumption",
      why: "taste: repo-consistent default, user may overturn",
      hardToReverse: costly,
    };
  }
  return {
    status: "Decided",
    why: costly ? "hard to reverse, evidence strong enough" : "reversible",
    hardToReverse: costly,
  };
}

/** Fenced blocks (format examples, quoted prompts) carry no live lines. */
export function withoutFences(text) {
  let fenced = false;
  return String(text ?? "")
    .split("\n")
    .filter((line) => {
      if (/^\s*(```|~~~)/.test(line)) {
        fenced = !fenced;
        return false;
      }
      return !fenced;
    });
}

/**
 * Red-team replies: one `hold` or `overturn: <why>` per question id.
 * @returns {{ id: string, verdict: 'hold'|'overturn', why: string }[]}
 */
export function parseVerdicts(text) {
  const out = [];
  for (const line of withoutFences(text)) {
    const m = line.match(/\b(Q\d+)\b.*?\b(hold|overturn)\b\s*[:：-]?\s*(.*)$/i);
    if (m && !out.some((v) => v.id === m[1].toUpperCase()))
      out.push({
        id: m[1].toUpperCase(),
        verdict: m[2].toLowerCase(),
        why: m[3].trim(),
      });
  }
  return out;
}

function loadLedger(file) {
  if (!fs.existsSync(file)) return { rounds: [], questions: {} };
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

export function isRedteamTarget(q) {
  return q?.status === "Decided" && q.hardToReverse;
}

function needsReanswer(q) {
  return q?.redteam?.verdict === "overturn" && !q.redteam.resolved;
}

function escalateOverturn(q, why = REDTEAM_NO_ROUND) {
  q.status = "Escalation";
  q.why = why;
  q.redteam.resolved = true;
}

function totalsOf(ledger) {
  const all = Object.entries(ledger.questions);
  const pick = (s) => all.filter(([, q]) => q.status === s).map(([id]) => id);
  return {
    Decided: pick("Decided"),
    Assumption: pick("Assumption"),
    Escalation: pick("Escalation"),
    hardToReverseDecided: all
      .filter(([, q]) => isRedteamTarget(q))
      .map(([id]) => id),
  };
}

/**
 * Stores the red-team verdicts on the ledger. An overturn is not settled here:
 * `reopen` lists what goes back to the Proxy, and checkRound rules on the
 * re-answer. Re-running with the same reply changes nothing.
 * @param {{ verdicts: string, ledger: object }} input
 */
export function recordRedteam({ verdicts, ledger }) {
  const parsed = parseVerdicts(verdicts);
  const noRoundLeft = ledger.rounds.length >= MAX_ROUNDS;
  const unknown = [];
  const overturned = [];
  for (const { id, verdict, why } of parsed) {
    const q = ledger.questions[id];
    // A resolved overturn must still be recognized on replay at the round cap.
    if (!isRedteamTarget(q) && !q?.redteam?.resolved) {
      unknown.push(id);
      continue;
    }
    // A settled overturn stays as it is: there is no second red-team pass.
    if (!q.redteam?.resolved) {
      q.redteam = { verdict, why };
      if (verdict === "overturn" && noRoundLeft) escalateOverturn(q);
    }
    if (q.redteam.verdict === "overturn") overturned.push(id);
  }
  const reopen = overturned
    .filter((id) => !ledger.questions[id].redteam.resolved)
    .map((id) => ({ id, why: ledger.questions[id].redteam.why }));
  const totals = totalsOf(ledger);
  return {
    ok: true,
    verdicts: parsed,
    reopen,
    ...(reopen.length
      ? {
          nextRound:
            Math.max(
              0,
              ledger.pending?.round ?? 0,
              ...ledger.rounds.map((r) => r.round),
            ) + 1,
        }
      : {}),
    escalated: overturned.filter(
      (id) => ledger.questions[id].status === "Escalation",
    ),
    unknown,
    unreviewed: totals.hardToReverseDecided.filter(
      (id) => !ledger.questions[id].redteam,
    ),
    totals,
  };
}

function safetyKind(kind) {
  const name = kind?.toLowerCase();
  return name === "side-effect" || name === "fact" ? name : undefined;
}

/**
 * @param {{ answers: string, ledger: object, round: number, attempt?: number, requestedIds?: string[] }} input
 */
export function checkRound({
  answers,
  ledger,
  round,
  attempt = 1,
  requestedIds,
}) {
  const parsed = parseAnswers(answers);
  const refuse = (error) => ({
    ok: false,
    error,
    round,
    attempt,
    parsed: parsed.length,
    results: [],
    reask: [],
    stop: [],
    totals: totalsOf(ledger),
  });
  const pending = ledger.pending;
  if (pending && (attempt !== 2 || round !== pending.round))
    return refuse(
      `expected --round=${pending.round} --attempt=2 for the pending repair`,
    );
  if (!parsed.length && !pending && !(attempt === 1 && requestedIds?.length))
    return refuse(
      "no `### Q<n>` answer blocks found: ask the Proxy to answer every question under a `### Q<n>` heading using the answer format",
    );

  const wanted = new Set(pending?.ids ?? requestedIds);
  // Older ledgers only identify accepted answers by their round.
  const accepted = (id) =>
    attempt === 2 && ledger.questions[id]?.round === round;
  // Only the last block counts, but a duplicate cannot erase a safety label.
  const blocks = new Map();
  const heldById = { ...pending?.escalations };
  for (const { id, fields } of parsed) {
    if ((wanted.size && !wanted.has(id)) || accepted(id)) continue;
    blocks.set(id, fields);
    const kind = safetyKind(fields.kind);
    if (kind) {
      const held = heldById[id];
      heldById[id] = {
        kind: safetyKind(held?.kind) ?? kind,
        hardToReverse:
          held?.hardToReverse ||
          fields.reversibility?.toLowerCase() === "costly",
      };
    }
  }
  if (attempt === 2 && !pending && !blocks.size)
    return refuse("no repair blocks found for this round");

  // A retry exhausts the repair budget. Carry omissions forward unless a
  // recognized escalation needs to stay UNVERIFIED when pending is cleared.
  const missing = [...(pending?.missing ?? [])];
  for (const id of wanted) {
    if (blocks.has(id) || accepted(id)) continue;
    if (pending?.escalations?.[id]) blocks.set(id, {});
    else missing.push(id);
  }
  const results = [];
  const reask = [];
  const escalations = {};
  let newDecisions = 0;
  for (const [id, fields] of blocks) {
    const problems = validate(fields);
    const prev = ledger.questions[id];
    const keepPrevious = prev && !fields.decision;
    // Preserve safety labels even when the decision text comes from an earlier round.
    const held = heldById[id];
    const labels = {};
    const riskKind = safetyKind(held?.kind);
    if (riskKind) labels.kind = riskKind;
    if (
      (held?.hardToReverse && (riskKind || problems.length)) ||
      (keepPrevious && fields.reversibility?.toLowerCase() === "costly")
    )
      labels.reversibility = "costly";
    let entry = classify({ ...fields, ...labels });
    if (problems.length && attempt < 2) {
      if (entry.status === "Escalation")
        escalations[id] = {
          kind: riskKind ?? fields.kind?.toLowerCase(),
          hardToReverse: entry.hardToReverse,
        };
      reask.push({ id, fix: problems });
      results.push({ id, status: "Invalid", fix: problems });
      continue;
    }
    const requested = needsReanswer(prev);
    const changed = prev && !keepPrevious && prev.decision !== fields.decision;
    // The one re-answer the red-team asked for: a change is the requested
    // fix, not a flip-flop, and keeping the decision means the two disagree.
    const reversals = (prev?.reversals ?? 0) + (changed && !requested ? 1 : 0);
    if (requested && !changed && entry.status !== "Escalation") {
      entry = { ...entry, status: "Escalation", why: REDTEAM_DISAGREE };
    }
    if (reversals >= MAX_REVERSALS && entry.status !== "Escalation") {
      entry = {
        ...entry,
        status: "Escalation",
        why: `answer changed ${reversals} times`,
      };
    }
    if (problems.length) {
      const mustEscalate =
        held || entry.status === "Escalation" || prev?.status === "Escalation";
      entry = {
        status: mustEscalate ? "Escalation" : "Assumption",
        why: `UNVERIFIED: answer still incomplete after re-ask (${problems.length} problem(s))`,
        hardToReverse:
          (keepPrevious && prev.hardToReverse) || entry.hardToReverse,
      };
    }
    if (fields.decision && (!prev || changed)) newDecisions += 1;
    const redteam = requested
      ? { ...prev.redteam, resolved: true }
      : prev?.redteam;
    const amended =
      requested && changed
        ? { from: prev.decision, by: "redteam", round }
        : prev?.amended;
    ledger.questions[id] = {
      ...(keepPrevious ? prev : fields),
      ...labels,
      ...entry,
      round,
      reversals,
      ...(redteam ? { redteam } : {}),
      ...(amended ? { amended } : {}),
    };
    results.push({
      id,
      ...entry,
      reversals,
      ...(requested && changed ? { amended } : {}),
    });
  }

  // A repair closes the same round even if the Proxy returned no blocks.
  const carried =
    ledger.pending?.round === round ? ledger.pending.newDecisions : 0;
  if (reask.length) {
    ledger.pending = {
      round,
      newDecisions: carried + newDecisions,
      ids: reask.map(({ id }) => id),
      escalations,
      ...(missing.length ? { missing } : {}),
    };
  } else {
    delete ledger.pending;
    ledger.rounds.push({
      round,
      newDecisions: carried + newDecisions,
      at: new Date().toISOString(),
    });
  }
  const stop = [];
  if (ledger.rounds.length >= MAX_ROUNDS)
    stop.push(`reached ${MAX_ROUNDS} rounds`);
  const tail = ledger.rounds.slice(-STALL_ROUNDS);
  if (tail.length === STALL_ROUNDS && tail.every((r) => r.newDecisions === 0)) {
    stop.push(`${STALL_ROUNDS} rounds without a new decision`);
  }
  if (stop.length && !reask.length) {
    for (const id of missing) {
      const q = ledger.questions[id];
      if (!needsReanswer(q)) continue;
      escalateOverturn(q, `UNVERIFIED: ${REDTEAM_NO_ROUND}`);
      results.push({
        id,
        status: q.status,
        why: q.why,
        hardToReverse: q.hardToReverse,
        reversals: q.reversals,
      });
    }
  }
  return {
    ok: reask.length === 0,
    round,
    attempt,
    parsed: parsed.length,
    ...(missing.length ? { missing } : {}),
    results,
    reask,
    stop,
    totals: totalsOf(ledger),
  };
}

function parseArgs(argv) {
  const args = { _: [] };
  for (const a of argv) {
    const m = a.match(/^--([^=]+)(?:=(.*))?$/);
    if (m) args[m[1]] = m[2] ?? true;
    else args._.push(a);
  }
  return args;
}

function writeFile(file, text) {
  fs.mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
  fs.writeFileSync(file, text, "utf8");
}

function redteam(args, usage) {
  if (typeof args.verdicts !== "string" || typeof args.ledger !== "string") {
    console.log(JSON.stringify({ ok: false, error: usage }));
    process.exit(2);
  }
  let result;
  let ledger;
  try {
    const verdicts = fs.readFileSync(args.verdicts, "utf8");
    ledger = JSON.parse(fs.readFileSync(args.ledger, "utf8"));
    if (!ledger?.questions || !Array.isArray(ledger.rounds))
      throw new Error(`${args.ledger} is not a grill ledger`);
    result = recordRedteam({ verdicts, ledger });
  } catch (err) {
    result = {
      ok: false,
      error: `cannot read the verdicts or the ledger (${err.message}): save the red-team reply to --verdicts, and pass the --ledger that \`check\` wrote`,
    };
  }
  if (result.ok && result.verdicts.length)
    writeFile(args.ledger, `${JSON.stringify(ledger, null, 2)}\n`);
  const output = JSON.stringify(result, null, 2);
  if (typeof args.out === "string") writeFile(args.out, `${output}\n`);
  console.log(output);
  process.exit(result.ok ? 0 : 1);
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const usage =
    "usage: grill-ledger.mjs check --answers=<proxy-reply.md> --ledger=<ledger.json> --round=<n> [--ids=Q1,Q2] [--attempt=2] [--out=<gate.json>] | redteam --verdicts=<redteam.md> --ledger=<ledger.json> [--out=<json>]";
  if (args._[0] === "redteam") redteam(args, usage);
  if (args._[0] !== "check" || !args.answers || !args.ledger || !args.round) {
    console.log(JSON.stringify({ ok: false, error: usage }));
    process.exit(2);
  }
  const round = Number(args.round);
  if (!Number.isInteger(round) || round < 1) {
    console.log(
      JSON.stringify({
        ok: false,
        error: `--round must be a positive integer. ${usage}`,
      }),
    );
    process.exit(2);
  }
  if (args.ids !== undefined && !/^Q\d+(?:,Q\d+)*$/i.test(args.ids)) {
    console.log(
      JSON.stringify({
        ok: false,
        error: `--ids expects a list like Q1,Q2. ${usage}`,
      }),
    );
    process.exit(2);
  }
  const answers = fs.readFileSync(args.answers, "utf8");
  const ledger = loadLedger(args.ledger);
  const result = checkRound({
    answers,
    ledger,
    round,
    attempt: Number(args.attempt ?? 1),
    requestedIds: args.ids?.toUpperCase().split(","),
  });
  // Refused replies must leave the previous ledger byte-for-byte intact.
  if (result.ok || result.reask.length)
    writeFile(args.ledger, `${JSON.stringify(ledger, null, 2)}\n`);
  const output = JSON.stringify(result, null, 2);
  if (typeof args.out === "string") writeFile(args.out, `${output}\n`);
  console.log(output);
  process.exit(result.ok ? 0 : 1);
}

if (
  process.argv[1] &&
  fs.existsSync(process.argv[1]) &&
  import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href
)
  main();
