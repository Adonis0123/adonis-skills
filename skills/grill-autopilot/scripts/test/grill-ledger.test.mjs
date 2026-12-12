import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import {
  checkRound,
  classify,
  parseAnswers,
  recordRedteam,
  validate,
} from "../grill-ledger.mjs";

const SCRIPT = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
  "grill-ledger.mjs",
);

function block(id, over = {}) {
  const f = {
    Decision: "Use library X",
    Reason: "maintained and already a dependency",
    Evidence: "https://github.com/example/x; package.json",
    Confidence: "high",
    Reversibility: "easy",
    Kind: "solution",
    "Revisit if": "X stops being maintained",
    ...over,
  };
  const lines = Object.entries(f)
    .filter(([, v]) => v != null)
    .map(([k, v]) => `- ${k}: ${v}`);
  return `### ${id}\n${lines.join("\n")}\n`;
}

const fresh = () => ({ rounds: [], questions: {} });

describe("parse and validate", () => {
  it("reads every field of a Q block", () => {
    const [b] = parseAnswers(block("Q1"));
    assert.equal(b.id, "Q1");
    assert.deepEqual(validate(b.fields), []);
    assert.equal(b.fields.revisit, "X stops being maintained");
  });

  it("phrases each problem as a fix", () => {
    const [b] = parseAnswers(
      block("Q2", { Evidence: "none", Confidence: "sure" }),
    );
    const problems = validate(b.fields);
    assert.ok(
      problems.some((p) => /solution answers need at least one URL/.test(p)),
    );
    assert.ok(problems.some((p) => /high, medium or low/.test(p)));
  });
});

describe("classify", () => {
  const f = (over) => parseAnswers(block("Q1", over))[0].fields;
  it("escalates side effects, open questions and costly low-confidence choices", () => {
    assert.equal(classify(f({ Kind: "side-effect" })).status, "Escalation");
    assert.equal(
      classify(f({ Kind: "fact", Decision: "OPEN", Evidence: "none" })).status,
      "Escalation",
    );
    assert.equal(
      classify(f({ Reversibility: "costly", Confidence: "low" })).status,
      "Escalation",
    );
  });

  it("decides a costly choice with strong evidence but flags it for red-team", () => {
    const r = classify(f({ Reversibility: "costly", Confidence: "high" }));
    assert.equal(r.status, "Decided");
    assert.equal(r.hardToReverse, true);
  });

  it("records taste as an Assumption", () => {
    assert.equal(
      classify(f({ Kind: "taste", Evidence: "none" })).status,
      "Assumption",
    );
  });
});

describe("checkRound", () => {
  it("rejects empty first replies without requested IDs and wrong-round repairs", () => {
    const ledger = fresh();
    checkRound({ answers: block("Q1"), ledger, round: 1 });
    const saved = structuredClone(ledger);
    const empty = checkRound({ answers: "", ledger, round: 2 });
    assert.equal(empty.ok, false);
    assert.match(empty.error, /### Q<n>/);
    assert.deepEqual(ledger, saved);
    checkRound({
      answers: block("Q2") + block("Q3", { Reason: null }),
      ledger,
      round: 2,
    });
    const before = structuredClone(ledger);
    for (const answers of ["", "No structured answer."]) {
      const result = checkRound({ answers, ledger, round: 3, attempt: 2 });
      assert.equal(result.ok, false);
      assert.match(result.error, /--round=2 --attempt=2/);
      assert.equal(result.parsed, 0);
      assert.deepEqual(result.stop, []);
      assert.deepEqual(ledger, before);
    }
    checkRound({ answers: block("Q3"), ledger, round: 2, attempt: 2 });
    assert.equal(ledger.rounds[1].newDecisions, 2);
  });

  it("re-asks once, then keeps a still-broken answer as an unverified Assumption", () => {
    const ledger = fresh();
    const broken = block("Q1", { Reason: null });
    const first = checkRound({ answers: broken, ledger, round: 1 });
    assert.equal(first.ok, false);
    assert.equal(first.reask[0].id, "Q1");
    assert.equal(ledger.rounds.length, 0);

    const second = checkRound({
      answers: broken,
      ledger,
      round: 1,
      attempt: 2,
    });
    assert.equal(second.ok, true);
    assert.equal(ledger.questions.Q1.status, "Assumption");
    assert.match(ledger.questions.Q1.why, /^UNVERIFIED/);
    assert.equal(ledger.rounds[0].newDecisions, 1);
  });

  it("carries new decisions across a re-ask of the same round", () => {
    const ledger = fresh();
    checkRound({
      answers: block("Q1") + block("Q2", { Reason: null }),
      ledger,
      round: 1,
    });
    checkRound({ answers: block("Q2"), ledger, round: 1, attempt: 2 });
    assert.equal(ledger.rounds.length, 1);
    assert.equal(ledger.rounds[0].newDecisions, 2);
  });

  it("uses the last duplicate once without a spurious reversal or repair", () => {
    const ledger = fresh();
    const result = checkRound({
      answers:
        block("Q1", { Decision: "First" }) +
        block("Q2", { Reason: null }) +
        block("q1", { Decision: "Last" }) +
        block("Q2"),
      ledger,
      round: 1,
      requestedIds: ["Q1", "Q2"],
    });
    assert.equal(result.ok, true, result.error);
    assert.equal(result.parsed, 4);
    assert.deepEqual(result.reask, []);
    assert.deepEqual(
      result.results.map((r) => r.id),
      ["Q1", "Q2"],
    );
    assert.equal(ledger.questions.Q1.decision, "Last");
    assert.equal(ledger.questions.Q1.reversals, 0);
    assert.equal(ledger.rounds[0].newDecisions, 2);
    assert.equal(
      checkRound({ answers: block("Q3"), ledger, round: 2 }).ok,
      true,
    );
  });

  it("preserves a safety kind across duplicates and a subsequent repair", () => {
    for (const Kind of ["side-effect", "fact"]) {
      const ledger = fresh();
      const risky = block("Q1", { Kind, Reversibility: "costly" });
      const first = checkRound({
        answers: risky + block("q1", { Reason: null }),
        ledger,
        round: 1,
      });
      assert.deepEqual(
        first.reask.map((r) => r.id),
        ["Q1"],
      );
      const retry = checkRound({
        answers: block("Q1") + block("q1", { Decision: "Last" }),
        ledger,
        round: 1,
        attempt: 2,
      });
      assert.equal(retry.ok, true, retry.error);
      assert.deepEqual(retry.totals.Escalation, ["Q1"]);
      assert.equal(ledger.questions.Q1.kind, Kind);
      assert.equal(ledger.questions.Q1.hardToReverse, true);
      assert.equal(ledger.questions.Q1.decision, "Last");
      assert.equal(ledger.rounds[0].newDecisions, 1);
    }
  });

  it("counts wholly missing first answers toward the stall limit without inventing decisions", () => {
    const ledger = fresh();
    for (const [i, answers] of ["No answer yet.", block("Q99")].entries()) {
      const gate = checkRound({
        answers,
        ledger,
        round: i + 1,
        requestedIds: ["Q1"],
      });
      assert.equal(gate.ok, true, gate.error);
      assert.deepEqual(gate.missing, ["Q1"]);
      assert.deepEqual(gate.reask, []);
      assert.deepEqual(ledger.questions, {});
      assert.equal(ledger.rounds[i].newDecisions, 0);
      assert.equal(gate.stop.length, i);
    }
  });

  it("carries missing questions through a separate same-round repair", () => {
    const ledger = fresh();
    const first = checkRound({
      answers: block("Q1") + block("Q2", { Kind: "fact", Reason: null }),
      ledger,
      round: 1,
      requestedIds: ["Q1", "Q2", "Q3"],
    });
    assert.deepEqual(first.missing, ["Q3"]);
    assert.deepEqual(
      first.reask.map((r) => r.id),
      ["Q2"],
    );
    const retry = checkRound({
      answers: block("Q2") + block("Q3"),
      ledger,
      round: 1,
      attempt: 2,
    });
    assert.equal(retry.ok, true);
    assert.deepEqual(retry.missing, ["Q3"]);
    assert.deepEqual(retry.totals.Escalation, ["Q2"]);
    assert.deepEqual(retry.totals.Decided, ["Q1"]);
    assert.equal(ledger.questions.Q3, undefined);
    assert.equal(ledger.pending, undefined);
  });

  it("ignores an accepted answer repeated alongside a repair, including on old ledgers", () => {
    for (const legacy of [false, true]) {
      const ledger = fresh();
      checkRound({
        answers:
          block("Q1", { Kind: "side-effect" }) + block("Q2", { Reason: null }),
        ledger,
        round: 1,
      });
      const accepted = structuredClone(ledger.questions.Q1);
      if (legacy) ledger.pending = { round: 1, newDecisions: 1 };
      const retry = checkRound({
        answers: block("q1", { Decision: "Replace it" }) + block("Q2"),
        ledger,
        round: 1,
        attempt: 2,
      });
      assert.equal(retry.ok, true, retry.error);
      assert.deepEqual(
        retry.results.map((r) => r.id),
        ["Q2"],
      );
      assert.deepEqual(ledger.questions.Q1, accepted);
      assert.deepEqual(retry.totals.Escalation, ["Q1"]);
      assert.deepEqual(retry.totals.Decided, ["Q2"]);
      assert.equal(ledger.pending, undefined);
      assert.equal(ledger.rounds.length, 1);
      assert.equal(ledger.rounds[0].newDecisions, 2);
    }
  });

  it("protects accepted legacy answers even if the host repeats the full ID list", () => {
    const ledger = fresh();
    checkRound({
      answers: block("Q1", { Kind: "fact" }) + block("Q2", { Reason: null }),
      ledger,
      round: 1,
    });
    ledger.pending = { round: 1, newDecisions: 1 };
    const retry = (answers, requestedIds) =>
      checkRound({ answers, ledger, round: 1, attempt: 2, requestedIds });
    const before = structuredClone(ledger);
    const wrongRound = checkRound({
      answers: "",
      ledger,
      round: 2,
      requestedIds: ["Q2"],
    });
    assert.equal(wrongRound.ok, false);
    assert.match(wrongRound.error, /--round=1 --attempt=2/);
    assert.deepEqual(ledger, before);
    const echoed = checkRound({
      answers: block("Q1"),
      ledger: structuredClone(before),
      round: 1,
      attempt: 2,
      requestedIds: ["Q1", "Q2"],
    });
    assert.equal(echoed.ok, true, echoed.error);
    assert.deepEqual(echoed.missing, ["Q2"]);
    assert.deepEqual(echoed.totals.Escalation, ["Q1"]);
    const repaired = retry(block("Q1") + block("Q2"), ["Q1", "Q2"]);
    assert.equal(repaired.ok, true, repaired.error);
    assert.deepEqual(ledger.questions.Q1, before.questions.Q1);
    assert.deepEqual(repaired.totals.Decided, ["Q2"]);
    assert.equal(ledger.rounds[0].newDecisions, 2);
  });

  it("requires a repair in the right round and accepts pending IDs in any order", () => {
    const ledger = fresh();
    checkRound({
      answers:
        block("Q1", { Kind: "side-effect" }) +
        block("Q2", { Reason: null }) +
        block("Q3", { Reason: null }),
      ledger,
      round: 1,
    });
    const before = structuredClone(ledger);
    const retry = (answers) =>
      checkRound({ answers, ledger, round: 1, attempt: 2 });
    for (const round of [1, 2]) {
      assert.equal(
        checkRound({ answers: block("Q4"), ledger, round }).ok,
        false,
      );
      assert.deepEqual(ledger, before);
    }
    assert.equal(retry(block("Q3") + block("Q2")).ok, true);
    assert.equal(ledger.questions.Q1.status, "Escalation");
    assert.equal(ledger.rounds[0].newDecisions, 3);
  });

  it("closes a partial repair and carries omissions from both attempts forward", () => {
    const ledger = fresh();
    checkRound({
      answers:
        block("Q1", { Kind: "side-effect" }) +
        block("Q2", { Reason: null }) +
        block("Q3", { Reason: null }) +
        block("Q4", { Kind: "fact", Reason: null }),
      ledger,
      round: 1,
      requestedIds: ["Q1", "Q2", "Q3", "Q4", "Q5"],
    });
    const accepted = structuredClone(ledger.questions.Q1);
    const retry = checkRound({
      answers: block("Q1") + block("Q2") + block("Q5") + block("Q99"),
      ledger,
      round: 1,
      attempt: 2,
    });
    assert.equal(retry.ok, true, retry.error);
    assert.deepEqual(retry.reask, []);
    assert.deepEqual(retry.missing.toSorted(), ["Q3", "Q5"]);
    assert.deepEqual(retry.totals.Decided, ["Q2"]);
    assert.deepEqual(retry.totals.Escalation, ["Q1", "Q4"]);
    assert.deepEqual(ledger.questions.Q1, accepted);
    assert.equal(ledger.questions.Q4.kind, "fact");
    assert.match(ledger.questions.Q4.why, /^UNVERIFIED/);
    assert.equal(ledger.questions.Q4.decision, undefined);
    assert.equal(ledger.pending, undefined);
    assert.equal(ledger.rounds[0].newDecisions, 2);
    const next = checkRound({
      answers: block("Q3") + block("Q5"),
      ledger,
      round: 2,
      requestedIds: retry.missing,
    });
    assert.equal(next.ok, true, next.error);
    assert.deepEqual(next.totals.Decided, ["Q2", "Q3", "Q5"]);
    assert.equal(ledger.questions.Q99, undefined);
  });

  it("closes an empty repair on older ledgers even without saved IDs", () => {
    for (const requestedIds of [undefined, ["Q1", "Q2"]]) {
      const ledger = fresh();
      checkRound({
        answers: block("Q1") + block("Q2", { Reason: null }),
        ledger,
        round: 1,
      });
      ledger.pending = { round: 1, newDecisions: 1 };
      const retry = checkRound({
        answers: "",
        ledger,
        round: 1,
        attempt: 2,
        requestedIds,
      });
      assert.equal(retry.ok, true, retry.error);
      assert.deepEqual(retry.missing, requestedIds && ["Q2"]);
      assert.deepEqual(retry.totals.Decided, ["Q1"]);
      assert.equal(ledger.pending, undefined);
      assert.equal(ledger.rounds[0].newDecisions, 1);
    }
  });

  it("keeps risks recognized on the first try when a broken retry drops them", () => {
    for (const risk of [
      { Kind: "side-effect" },
      { Kind: "fact" },
      { Decision: "OPEN" },
      { Reversibility: "costly", Confidence: "low" },
    ]) {
      const ledger = fresh();
      checkRound({
        answers: block("Q1", { ...risk, Reason: null }),
        ledger,
        round: 1,
      });
      checkRound({ answers: "### Q1", ledger, round: 1, attempt: 2 });
      assert.equal(ledger.questions.Q1.status, "Escalation");
      assert.match(ledger.questions.Q1.why, /^UNVERIFIED/);
    }
  });

  it("cannot settle side effects or private facts by relabeling a format repair", () => {
    for (const Kind of ["side-effect", "fact"]) {
      const ledger = fresh();
      checkRound({
        answers: block("Q1", {
          Kind,
          Decision: "Send to Team",
          Reversibility: "costly",
          Reason: null,
        }),
        ledger,
        round: 1,
      });
      const gate = checkRound({
        answers: block("Q1", { Kind: "scope", Decision: "Send to Team" }),
        ledger,
        round: 1,
        attempt: 2,
      });
      assert.deepEqual(gate.totals.Escalation, ["Q1"]);
      assert.match(ledger.questions.Q1.why, /side effect|fact only the user/);
      assert.equal(ledger.questions.Q1.kind, Kind);
      assert.equal(ledger.questions.Q1.reversibility, "costly");
      assert.equal(ledger.questions.Q1.hardToReverse, true);
    }
  });

  it("keeps a prior choice without counting an empty repair as a reversal", () => {
    for (const Kind of ["solution", "side-effect"]) {
      const ledger = fresh();
      checkRound({
        answers: block("Q1", { Kind, Reversibility: "costly" }),
        ledger,
        round: 1,
      });
      for (const attempt of [1, 2])
        checkRound({ answers: "### Q1", ledger, round: 2, attempt });
      const q = ledger.questions.Q1;
      assert.equal(q.decision, "Use library X");
      assert.equal(q.reversals, 0);
      assert.equal(q.hardToReverse, true);
      assert.match(q.why, /^UNVERIFIED/);
      assert.equal(q.status, Kind === "solution" ? "Assumption" : "Escalation");
      assert.equal(ledger.rounds[1].newDecisions, 0);
    }
  });

  it("keeps new risk labels alongside the prior choice if a repair omits Decision", () => {
    const ledger = fresh();
    checkRound({ answers: block("Q1"), ledger, round: 1 });
    checkRound({ answers: "### Q1", ledger, round: 2 });
    checkRound({
      answers: block("Q1", {
        Decision: null,
        Kind: "side-effect",
        Reversibility: "costly",
      }),
      ledger,
      round: 2,
      attempt: 2,
    });
    const q = ledger.questions.Q1;
    assert.equal(q.status, "Escalation");
    assert.equal(q.decision, "Use library X");
    assert.equal(q.kind, "side-effect");
    assert.equal(q.reversibility, "costly");
    assert.equal(q.hardToReverse, true);
  });

  it("escalates a question whose answer changed twice", () => {
    const ledger = fresh();
    checkRound({ answers: block("Q1", { Decision: "A" }), ledger, round: 1 });
    checkRound({ answers: block("Q1", { Decision: "B" }), ledger, round: 2 });
    const third = checkRound({
      answers: block("Q1", { Decision: "A" }),
      ledger,
      round: 3,
    });
    assert.equal(ledger.questions.Q1.status, "Escalation");
    assert.ok(third.totals.Escalation.includes("Q1"));
  });

  it("stops after two rounds without a new decision", () => {
    const ledger = fresh();
    checkRound({ answers: block("Q1"), ledger, round: 1 });
    checkRound({ answers: block("Q1"), ledger, round: 2 });
    const r = checkRound({ answers: block("Q1"), ledger, round: 3 });
    assert.deepEqual(r.stop, ["2 rounds without a new decision"]);
  });

  it("stops at the round cap", () => {
    const ledger = fresh();
    let r;
    for (let i = 1; i <= 8; i += 1)
      r = checkRound({ answers: block(`Q${i}`), ledger, round: i });
    assert.ok(r.stop.includes("reached 8 rounds"));
  });
});

describe("cli", () => {
  it("records requested answers only and leaves omitted IDs for the next round", (t) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const answers = path.join(dir, "answers.md");
    const file = path.join(dir, "ledger.json");
    const run = (round, text, ...args) => {
      fs.writeFileSync(answers, text);
      return JSON.parse(
        execFileSync(
          process.execPath,
          [
            SCRIPT,
            "check",
            `--answers=${answers}`,
            `--ledger=${file}`,
            `--round=${round}`,
            ...args,
          ],
          { encoding: "utf8" },
        ),
      );
    };
    const first = run(1, block("Q1") + block("Q99"), "--ids=Q1,Q2");
    assert.deepEqual(first.totals.Decided, ["Q1"]);
    assert.deepEqual(first.missing, ["Q2"]);
    assert.deepEqual(first.reask, []);
    const second = run(2, block("Q2"));
    assert.deepEqual(second.totals.Decided, ["Q1", "Q2"]);
    const ledger = JSON.parse(fs.readFileSync(file, "utf8"));
    assert.deepEqual(
      ledger.rounds.map((r) => r.newDecisions),
      [1, 1],
    );
    assert.equal(ledger.questions.Q2.round, 2);
  });

  it("does not create a ledger and exits 1 with a fix when no blocks are found", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
    const answers = path.join(dir, "a.md");
    const ledger = path.join(dir, "state", "ledger.json");
    fs.writeFileSync(answers, "I think we should use X.");
    let out;
    try {
      execFileSync("node", [
        SCRIPT,
        "check",
        `--answers=${answers}`,
        `--ledger=${ledger}`,
        "--round=1",
      ]);
      assert.fail("expected exit 1");
    } catch (err) {
      assert.equal(err.status, 1);
      out = JSON.parse(err.stdout.toString());
    }
    assert.match(out.error, /### Q<n>/);
    assert.equal(fs.existsSync(ledger), false);
    assert.equal(fs.existsSync(path.dirname(ledger)), false);
    fs.rmSync(dir, { recursive: true, force: true });
  });
});

it("cli preserves the ledger on a wrong round, then closes an unparseable repair", (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const answers = path.join(dir, "a.md");
  const file = path.join(dir, "ledger.json");
  const ledger = fresh();
  checkRound({ answers: block("Q1"), ledger, round: 1 });
  checkRound({
    answers: block("Q2") + block("Q3", { Reason: null }),
    ledger,
    round: 2,
  });
  const before = JSON.stringify(ledger);
  fs.writeFileSync(file, before);
  const run = (...args) =>
    spawnSync(
      process.execPath,
      [SCRIPT, "check", `--answers=${answers}`, `--ledger=${file}`, ...args],
      { encoding: "utf8" },
    );
  fs.writeFileSync(answers, block("Q3"));
  const wrong = run("--round=3", "--attempt=2");
  assert.equal(wrong.status, 1, wrong.stdout);
  assert.match(JSON.parse(wrong.stdout).error, /--round=2 --attempt=2/);
  assert.equal(fs.readFileSync(file, "utf8"), before);

  fs.writeFileSync(answers, "No answer blocks.");
  const repair = run("--round=2", "--attempt=2");
  assert.equal(repair.status, 0, repair.stdout);
  const gate = JSON.parse(repair.stdout);
  assert.equal(gate.ok, true);
  assert.equal(gate.parsed, 0);
  assert.deepEqual(gate.reask, []);
  assert.deepEqual(gate.missing, ["Q3"]);
  assert.deepEqual(gate.totals.Decided, ["Q1", "Q2"]);
  const saved = JSON.parse(fs.readFileSync(file, "utf8"));
  assert.equal(saved.pending, undefined);
  assert.deepEqual(
    saved.rounds.map((r) => r.newDecisions),
    [1, 1],
  );
  fs.writeFileSync(answers, block("Q3"));
  const next = run("--round=3", "--ids=Q3");
  assert.equal(next.status, 0, next.stdout);
  assert.deepEqual(JSON.parse(next.stdout).totals.Decided, ["Q1", "Q2", "Q3"]);
});

it("cli writes the same result to --out for the watch page", (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const answers = path.join(dir, "a.md");
  const out = path.join(dir, "run", "gate-1.json");
  fs.writeFileSync(answers, block("Q1") + block("Q2", { Reason: null }));
  const run = spawnSync(process.execPath, [
    SCRIPT,
    "check",
    `--answers=${answers}`,
    `--ledger=${path.join(dir, "ledger.json")}`,
    "--round=1",
    `--out=${out}`,
  ]);
  assert.equal(run.status, 1);
  const written = JSON.parse(fs.readFileSync(out, "utf8"));
  assert.deepEqual(written, JSON.parse(run.stdout.toString()));
  assert.deepEqual(
    written.reask.map((r) => r.id),
    ["Q2"],
  );
});

describe("review regressions", () => {
  it("escalates concrete user-only facts", () => {
    const answers = block("Q1", { Kind: "fact", Evidence: "none" });
    assert.equal(
      classify(parseAnswers(answers)[0].fields).status,
      "Escalation",
    );
    assert.deepEqual(
      checkRound({ answers, ledger: fresh(), round: 1 }).totals.Escalation,
      ["Q1"],
    );
  });
  it("keeps incomplete side effects and facts escalated after re-ask", () => {
    for (const Kind of ["side-effect", "fact"]) {
      const ledger = fresh();
      checkRound({
        answers: block("Q1", { Kind, Reason: null }),
        ledger,
        round: 1,
        attempt: 2,
      });
      assert.equal(ledger.questions.Q1.status, "Escalation");
      assert.match(ledger.questions.Q1.why, /^UNVERIFIED/);
    }
  });
  it("requires a source-shaped solution reference", () => {
    for (const Evidence of ["looked at the repo", "none", "n/a"]) {
      assert.ok(
        validate(parseAnswers(block("Q1", { Evidence }))[0].fields).some((p) =>
          /solution answers/.test(p),
        ),
      );
    }
    for (const Evidence of [
      "https://example.com",
      "http://example.com",
      "package.json",
      "src/index.ts:12",
      "README.md",
      "docs/adr/",
      "`src/index.ts`",
      "[docs](https://example.com)",
    ]) {
      assert.deepEqual(
        validate(parseAnswers(block("Q1", { Evidence }))[0].fields),
        [],
        Evidence,
      );
    }
  });
  it("runs the CLI from an encoded directory using relative and absolute paths", (t) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill cli #"));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const script = path.join(dir, "grill-ledger.mjs");
    fs.copyFileSync(SCRIPT, script);
    fs.writeFileSync(path.join(dir, "a.md"), block("Q1"));
    for (const entry of [script, "grill-ledger.mjs"]) {
      const usage = spawnSync(process.execPath, [entry], {
        cwd: dir,
        encoding: "utf8",
      });
      assert.equal(usage.status, 2);
      assert.match(JSON.parse(usage.stdout).error, /usage:/);
      const run = spawnSync(
        process.execPath,
        [entry, "check", "--answers=a.md", "--ledger=l.json", "--round=1"],
        { cwd: dir, encoding: "utf8" },
      );
      assert.equal(run.status, 0);
      assert.equal(JSON.parse(run.stdout).ok, true);
    }
  });
});

describe("red-team", () => {
  const costly = (id, over = {}) =>
    block(id, { Reversibility: "costly", ...over });
  /** Q1 and Q2 decided as hard to reverse; the red-team overturns Q1. */
  const overturned = () => {
    const ledger = fresh();
    checkRound({ answers: costly("Q1") + costly("Q2"), ledger, round: 1 });
    const result = recordRedteam({
      verdicts: "Q1: overturn: packages need their own config\nQ2: hold\n",
      ledger,
    });
    return { ledger, result };
  };

  it("reports every requested ID as unreviewed when no verdict parses", () => {
    const ledger = fresh();
    checkRound({ answers: costly("Q1") + block("Q2"), ledger, round: 1 });
    const before = structuredClone(ledger);
    const result = recordRedteam({ verdicts: "No verdict.", ledger });
    assert.equal(result.ok, true);
    assert.equal(result.error, undefined);
    assert.deepEqual(result.unreviewed, ["Q1"]);
    assert.deepEqual(result.reopen, []);
    assert.deepEqual(ledger, before);
  });

  it("keeps the first verdict, ignores out-of-scope IDs and leaves missing decisions unreviewed", () => {
    const ledger = fresh();
    checkRound({
      answers: costly("Q1") + costly("Q2") + block("Q3"),
      ledger,
      round: 1,
    });
    const result = recordRedteam({
      verdicts:
        "Q1: hold\nQ1: overturn: duplicate\nQ3: overturn: unrelated\nQ9: hold",
      ledger,
    });
    assert.equal(result.ok, true);
    assert.deepEqual(result.reopen, []);
    assert.deepEqual(result.unknown, ["Q3", "Q9"]);
    assert.deepEqual(result.unreviewed, ["Q2"]);
    assert.equal(ledger.questions.Q1.redteam.verdict, "hold");
    assert.equal(ledger.questions.Q2.redteam, undefined);
    assert.equal(ledger.questions.Q3.redteam, undefined);
    assert.deepEqual(result.totals.Decided, ["Q1", "Q2", "Q3"]);
  });

  it("cli records verdicts, changes no status, lists what to reopen and is idempotent", (t) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const file = path.join(dir, "ledger.json");
    const verdicts = path.join(dir, "redteam.md");
    const ledger = fresh();
    checkRound({ answers: costly("Q1") + costly("Q2"), ledger, round: 1 });
    fs.writeFileSync(file, JSON.stringify(ledger));
    fs.writeFileSync(
      verdicts,
      "Q1: overturn: packages need their own config\nQ2: hold\nQ9: hold\n",
    );
    const run = () =>
      spawnSync(
        process.execPath,
        [SCRIPT, "redteam", `--verdicts=${verdicts}`, `--ledger=${file}`],
        { encoding: "utf8" },
      );
    const first = run();
    assert.equal(first.status, 0, first.stdout);
    const out = JSON.parse(first.stdout);
    assert.deepEqual(out.reopen, [
      { id: "Q1", why: "packages need their own config" },
    ]);
    assert.equal(out.nextRound, 2);
    assert.deepEqual(out.unknown, ["Q9"]);
    assert.deepEqual(out.totals.Decided, ["Q1", "Q2"]);
    const saved = fs.readFileSync(file, "utf8");
    const { questions } = JSON.parse(saved);
    assert.equal(questions.Q1.status, "Decided");
    assert.deepEqual(questions.Q1.redteam, {
      verdict: "overturn",
      why: "packages need their own config",
    });
    assert.deepEqual(questions.Q2.redteam, { verdict: "hold", why: "" });

    const second = run();
    assert.equal(second.stdout, first.stdout);
    assert.equal(fs.readFileSync(file, "utf8"), saved);
  });

  it("cli closes normally with zero verdicts without rewriting the ledger", (t) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const file = path.join(dir, "ledger.json");
    const verdicts = path.join(dir, "redteam.md");
    const ledger = fresh();
    const first = checkRound({
      answers: costly("Q1") + costly("Q2") + block("Q3"),
      ledger,
      round: 1,
    });
    const before = JSON.stringify(ledger);
    fs.writeFileSync(file, before);
    fs.writeFileSync(verdicts, "Both decisions look fine to me.");
    const run = spawnSync(
      process.execPath,
      [SCRIPT, "redteam", `--verdicts=${verdicts}`, `--ledger=${file}`],
      { encoding: "utf8" },
    );
    assert.equal(run.status, 0, run.stdout);
    const out = JSON.parse(run.stdout);
    assert.equal(out.ok, true);
    assert.equal(out.error, undefined);
    assert.deepEqual(out.verdicts, []);
    assert.deepEqual(out.unreviewed, ["Q1", "Q2"]);
    assert.deepEqual(out.reopen, []);
    assert.deepEqual(out.totals, first.totals);
    assert.equal(fs.readFileSync(file, "utf8"), before);
  });

  it("cli refuses unreadable input and usage errors as JSON, leaving the ledger alone", (t) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grill-ledger-"));
    t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
    const file = path.join(dir, "ledger.json");
    const verdicts = path.join(dir, "redteam.md");
    const before = JSON.stringify(overturned().ledger);
    fs.writeFileSync(file, before);
    fs.writeFileSync(verdicts, "Both decisions look fine to me.");
    for (const [args, status] of [
      [[`--verdicts=${path.join(dir, "missing.md")}`, `--ledger=${file}`], 1],
      [[`--verdicts=${verdicts}`, `--ledger=${path.join(dir, "no.json")}`], 1],
      [[`--ledger=${file}`], 2],
    ]) {
      const run = spawnSync(process.execPath, [SCRIPT, "redteam", ...args], {
        encoding: "utf8",
      });
      assert.equal(run.status, status, run.stdout);
      assert.equal(run.stderr, "");
      const out = JSON.parse(run.stdout);
      assert.equal(out.ok, false);
      assert.ok(out.error);
    }
    assert.equal(fs.readFileSync(file, "utf8"), before);
  });

  it("classifies a changed re-answer as usual, marks it amended and does not count it as a reversal", () => {
    const { ledger } = overturned();
    const fixed = costly("Q1", {
      Decision: "Use X with per-package overrides",
    });
    // The re-ask of a broken re-answer is still the red-team's re-answer.
    const broken = checkRound({
      answers: costly("Q1", { Decision: "anything", Reason: null }),
      ledger,
      round: 2,
    });
    assert.equal(broken.ok, false);
    assert.equal(ledger.questions.Q1.decision, "Use library X");

    const r = checkRound({ answers: fixed, ledger, round: 2, attempt: 2 });
    const q = ledger.questions.Q1;
    assert.equal(q.status, "Decided");
    assert.equal(q.why, "hard to reverse, evidence strong enough");
    assert.equal(q.decision, "Use X with per-package overrides");
    assert.deepEqual(q.amended, {
      from: "Use library X",
      by: "redteam",
      round: 2,
    });
    assert.equal(q.reversals, 0);
    assert.deepEqual(q.redteam, {
      verdict: "overturn",
      why: "packages need their own config",
      resolved: true,
    });
    assert.deepEqual(r.results[0].amended, q.amended);
    assert.deepEqual(
      recordRedteam({ verdicts: "Q1: overturn: x", ledger }).reopen,
      [],
    );

    // A later change is an ordinary one: it counts, and twice escalates.
    checkRound({ answers: costly("Q1", { Decision: "B" }), ledger, round: 3 });
    assert.equal(ledger.questions.Q1.reversals, 1);
    assert.equal(ledger.questions.Q1.status, "Decided");
    checkRound({ answers: costly("Q1", { Decision: "C" }), ledger, round: 4 });
    assert.equal(ledger.questions.Q1.why, "answer changed 2 times");
  });

  it("escalates when the Proxy keeps a decision the red-team overturned", () => {
    const { ledger } = overturned();
    const r = checkRound({ answers: costly("Q1"), ledger, round: 2 });
    assert.equal(ledger.questions.Q1.status, "Escalation");
    assert.equal(
      ledger.questions.Q1.why,
      "red-team and Proxy disagree on a hard-to-reverse choice",
    );
    assert.equal(ledger.questions.Q1.amended, undefined);
    assert.deepEqual(r.totals.Escalation, ["Q1"]);
    // Keeping a decision the red-team held is not a disagreement.
    checkRound({ answers: costly("Q2"), ledger, round: 3 });
    assert.equal(ledger.questions.Q2.status, "Decided");
  });

  it("does not claim an amendment when the re-answer still has no decision", () => {
    const { ledger } = overturned();
    const answers = "### Q1";
    checkRound({ answers, ledger, round: 2 });
    checkRound({ answers, ledger, round: 2, attempt: 2 });
    const q = ledger.questions.Q1;
    assert.equal(q.amended, undefined);
    assert.equal(q.decision, "Use library X");
    assert.equal(q.hardToReverse, true);
    assert.equal(q.status, "Escalation");
    assert.match(q.why, /^UNVERIFIED/);
  });

  it("keeps incomplete repairs UNVERIFIED when a disagreement or reversal escalates", () => {
    for (const id of ["Q1", "Q2"]) {
      const { ledger } = overturned();
      if (id === "Q2")
        checkRound({
          answers: costly(id, { Decision: "B" }),
          ledger,
          round: 2,
        });
      const answers = costly(id, { Reason: null });
      const round = ledger.rounds.length + 1;
      for (const attempt of [1, 2])
        checkRound({ answers, ledger, round, attempt });
      assert.equal(ledger.questions[id].status, "Escalation");
      assert.match(ledger.questions[id].why, /^UNVERIFIED/);
    }
  });

  it("keeps redteam and amended on untouched and re-answered questions", () => {
    const { ledger } = overturned();
    checkRound({
      answers: costly("Q1", { Decision: "Use X with overrides" }),
      ledger,
      round: 2,
    });
    const amended = structuredClone(ledger.questions.Q1.amended);
    const redteam = structuredClone(ledger.questions.Q1.redteam);
    checkRound({ answers: costly("Q2") + block("Q3"), ledger, round: 3 });
    assert.deepEqual(ledger.questions.Q1.amended, amended);
    assert.deepEqual(ledger.questions.Q2.redteam, { verdict: "hold", why: "" });

    // A second re-answer of the overturned question is an ordinary answer.
    checkRound({
      answers: costly("Q1", { Decision: "Use X with overrides" }),
      ledger,
      round: 4,
    });
    assert.equal(ledger.questions.Q1.status, "Decided");
    assert.deepEqual(ledger.questions.Q1.amended, amended);
    assert.deepEqual(ledger.questions.Q1.redteam, redteam);
  });

  it("holds an unanswered overturn when the last round closes, including after a repair", () => {
    for (const repair of [false, true]) {
      const ledger = fresh();
      for (let i = 1; i <= 7; i++)
        checkRound({ answers: costly(`Q${i}`), ledger, round: i });
      const red = recordRedteam({
        verdicts:
          "Q1: overturn: costly" + (repair ? "\nQ2: overturn: complex" : ""),
        ledger,
      });
      let gate = checkRound({
        answers: repair ? "### Q2" : "No answer",
        ledger,
        round: red.nextRound,
        requestedIds: red.reopen.map((r) => r.id),
      });
      if (repair) {
        assert.deepEqual(
          gate.reask.map((r) => r.id),
          ["Q2"],
        );
        gate = checkRound({
          answers: costly("Q2", { Decision: "Change Q2" }),
          ledger,
          round: red.nextRound,
          attempt: 2,
        });
        assert.equal(ledger.questions.Q2.amended.from, "Use library X");
      }
      assert.deepEqual(gate.missing, ["Q1"]);
      assert.deepEqual(gate.stop, ["reached 8 rounds"]);
      assert.deepEqual(gate.totals.Escalation, ["Q1"]);
      assert.equal(ledger.questions.Q1.decision, "Use library X");
      assert.equal(ledger.questions.Q1.redteam.resolved, true);
      assert.equal(ledger.questions.Q1.amended, undefined);
      assert.match(ledger.questions.Q1.why, /UNVERIFIED/);
    }
  });

  it("escalates an overturn itself only when no round is left", () => {
    const ledger = fresh();
    for (let i = 1; i <= 8; i += 1)
      checkRound({ answers: costly(`Q${i}`), ledger, round: i });
    const verdicts = "Q1: overturn: wrong key\nQ2: hold\n";
    const first = recordRedteam({ verdicts, ledger });
    assert.deepEqual(first.reopen, []);
    assert.deepEqual(first.escalated, ["Q1"]);
    assert.equal(ledger.questions.Q1.status, "Escalation");
    assert.equal(
      ledger.questions.Q1.why,
      "red-team overturned; no round left to resolve it",
    );
    assert.equal(ledger.questions.Q2.status, "Decided");
    const saved = structuredClone(ledger);
    assert.deepEqual(recordRedteam({ verdicts, ledger }), first);
    assert.deepEqual(ledger, saved);
  });
});

it("can be imported with a non-file argv entry without running the CLI", () => {
  const code = `process.argv[1] = 'offline-eval'; await import(${JSON.stringify(SCRIPT)}); console.log('imported');`;
  const result = spawnSync(
    process.execPath,
    ["--input-type=module", "-e", code],
    { encoding: "utf8" },
  );
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout.trim(), "imported");
});

it("preserves recognizable costly-low and OPEN escalation on malformed retries", () => {
  for (const over of [
    { Reversibility: "costly", Confidence: "low" },
    { Decision: "OPEN" },
  ]) {
    const ledger = fresh();
    checkRound({
      answers: block("Q1", { ...over, Reason: null }),
      ledger,
      round: 1,
      attempt: 2,
    });
    assert.equal(ledger.questions.Q1.status, "Escalation");
    assert.match(ledger.questions.Q1.why, /^UNVERIFIED/);
  }
});

it("accepts absolute paths and existing extensionless repository files as evidence", () => {
  for (const Evidence of [
    path.resolve("package.json"),
    "LICENSE",
    "`LICENSE`",
    "none; LICENSE",
  ]) {
    assert.deepEqual(
      validate(parseAnswers(block("Q1", { Evidence }))[0].fields),
      [],
      Evidence,
    );
  }
  assert.ok(
    validate(
      parseAnswers(block("Q1", { Evidence: "looked at the repo" }))[0].fields,
    ).length,
  );
});

it("distinguishes OPEN sentinels from ordinary action decisions", () => {
  for (const Decision of [
    "OPEN",
    "OPEN: missing recipient",
    "OPEN — missing recipient",
    "OPEN - missing recipient",
  ]) {
    assert.equal(
      classify(parseAnswers(block("Q1", { Decision }))[0].fields).status,
      "Escalation",
    );
  }
  assert.equal(
    classify(
      parseAnswers(block("Q1", { Decision: "Open-source library" }))[0].fields,
    ).status,
    "Decided",
  );
  const fields = parseAnswers(
    block("Q1", { Decision: "Open the settings page", Evidence: "none" }),
  )[0].fields;
  assert.equal(classify(fields).status, "Decided");
  assert.ok(validate(fields).some((p) => /solution answers/.test(p)));
});

it("rejects version and prose dots but accepts existing bare file citations", () => {
  for (const Evidence of ["v1.2", "e.g.", "looked at the repo"]) {
    assert.ok(
      validate(parseAnswers(block("Q1", { Evidence }))[0].fields).length,
      Evidence,
    );
  }
  for (const Evidence of [
    "package.json",
    "`package.json`:12",
    "`README.md:12`",
    "package.json:12",
    "[manifest](package.json)",
    "LICENSE",
  ]) {
    assert.deepEqual(
      validate(parseAnswers(block("Q1", { Evidence }))[0].fields),
      [],
      Evidence,
    );
  }
});

it("documents pi pairing through explicit peers rather than unsupported host routing", () => {
  const skill = fs.readFileSync(
    path.join(path.dirname(SCRIPT), "..", "SKILL.md"),
    "utf8",
  );
  assert.match(skill, /Interviewer is pi.*review-loop prefs.*--peer/s);
  assert.match(skill, /Do not pass `--host=pi`/);
});
