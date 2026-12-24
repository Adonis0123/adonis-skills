---
name: grill-autopilot
description: "Run a two-AI grill-with-docs interview (auto grill、自动互审设计). One AI questions, another researches answers. Escalate only user facts/risks at close."
metadata:
  author: adonis
  version: "1.2.0"
disable-model-invocation: true
---

# Grill Autopilot

`/grill-autopilot` or `$grill-autopilot` delegates the interview. This host asks, a different product researches answers, and the host records checked decisions. Use `grilling` when the user wants to answer personally. See [GLOSSARY.md](GLOSSARY.md) for role names.

## Always

- The **Proxy** replaces grilling's user turns and closing confirmation. Never ask mid-session or confirm pairing. Only **Escalations** reach the user in one closing batch.
- Interviewer, Proxy and red-team are read-only. Only the host writes target `GLOSSARY.md`, proposed decision records, `docs/grill/YYYY-MM-DD-<topic>.md` and `$RUN` files. Account for consult's automatic session files and Git ignore entry. No code edits, commits, pushes, installs, sends, deploys, DNS changes, payments or deletions. Product changes stay proposals.
- `ledger.json` holds decisions from gated Proxy answers or the user's own Escalation answers only. Never invent or rewrite one. Keep secrets out of prompts and artifacts.
- **Language.** The Interviewer, Proxy and red-team write in English, including your own round questions, so `round-<n>.md`, `answers-<n>.md` and `ledger.json` stay English. Quote the plan and the user's words verbatim. You write what the user reads in Chinese: the Decision Log, the closing Escalation batch and the final report.
- One Proxy call per round plus at most one format repair. `export REVIEW_LOOP_TIMEOUT_MS=600000` (10 minutes). Target under 15 minutes total. Cap at **8 Proxy rounds**, including red-team re-answers and post-answer rounds. A repair or advisory consult consumes no round.

## Start

Batch these checks in **one preflight tool round**.

1. Resolve `grilling` + `domain-modeling` (or self-contained `grill-with-docs`) and `agentic-review-handoff`. Read applicable rules, target `AGENTS.md` / `CLAUDE.md`, glossary and decision records in `docs/`. Missing dependency or restricted writes → [setup](references/setup.md).
2. Work from the absolute repo root `$REPO` for evidence checks. Pick a fresh lowercase kebab-case `$TOPIC` and set `RUN=$REPO/.review-handoff/runtime/grill/$TOPIC`. Use absolute paths for `RL` (handoff's `scripts/review-loop.mjs`), `LEDGER` and `WATCH` (this skill's `scripts/grill-ledger.mjs` and `scripts/grill-watch.mjs`). Substitute placeholders as quoted arguments.
3. Parse `--interviewer <account>` (default this host), `--proxy <account>` or a Proxy named in prose, and `--then plan|goal|loop`. External Interviewer → [interviewer brief](references/interviewer-brief.md). Reject same-product pairs or unsupported roles before launch. Antigravity (agy) and Cursor interview only as hosts. pi only interviews.

**Named Proxy** wins. Claude Code, Codex or Grok → `--peer=<family>`, adding `--peer-command=<account>` for launchers like `cc002`, `codex003`, `grok002`. Only explicit `--proxy agy` uses the [direct agy route](references/setup.md) for every Proxy turn. Never choose or recommend agy automatically.

**Otherwise** read `node "$RL" prefs` once in preflight. Use the first `activeOrder` product excluding the Interviewer (legacy `order` only if absent). None eligible → stop. Never change preferences.

- Pass `--host=<Interviewer product> --skip-host` for `claude`, `codex` or `grok`, `--host=agy --skip-host` for Antigravity, `--host=cursor --skip-host` for Cursor.
- If the Interviewer is pi, take `review-loop prefs` as above and pass `--peer=<product>`. Do not pass `--host=pi`. See [setup](references/setup.md) for pi fallbacks and paused accounts.

State the pairing in one line. In that same tool round start the read-only Watch Page. Use bare products without accounts (e.g. `--interviewer=agy`) and an eligible third product or `none` for red-team.

```bash
node "$WATCH" start --run="$RUN" --topic="$TOPIC" --interviewer=<product:account> --proxy=<product:account> --redteam=<product:account|none>
```

Add `--no-open` for no browser. Share the URL once. Never read, fetch, poll or screenshot the page. Failure to start never blocks the grill. For lifecycle or restart see [setup](references/setup.md).

## Each round

1. Ask the whole frontier (all questions with settled prerequisites) in grilling format: `❓ **Q<n>** - **<title>**: <body>` then `➡️ <recommendation>`. Number across rounds, keeping IDs on re-asks. Empty frontier → close without a Proxy call.
2. Write `$RUN/round-<n>.md`. Fill [proxy-brief.md](references/proxy-brief.md) once with the plan, root, binding rules and first questions. Later send just the current frontier, including unanswered questions. Batch dispatch, save and Gate in one tool turn where possible. For consult use the matching line below. Keep its `recordPath`. Read stderr logs only on failure.

```bash
# First round
node "$RL" consult --repo "$REPO" <pairing flags> --web --raw --question-file "$RUN/round-1.md" 2>"$RUN/proxy-1.log"
# Later rounds
node "$RL" consult --repo "$REPO" --resume <recordPath> --web --raw --question-file "$RUN/round-<n>.md" 2>"$RUN/proxy-<n>.log"
```

3. Save successful `text` (direct agy: `response`) to `$RUN/answers-<n>.md`. Check citation relevance. Set `IDS` from this round's **questions** (e.g. `IDS=Q1,Q2`). Gate every reply including retries. Use its JSON directly.

```bash
node "$LEDGER" check --answers="$RUN/answers-<n>.md" --ledger="$RUN/ledger.json" --round=<n> --ids="$IDS" --out="$RUN/gate-<n>.json"
```

4. Keep valid answers. Carry `missing` questions into the next round with the same IDs. Exit 1 with `reask` → one same-round repair. For partial replies, repairs, `fallbacks`, `contextLost` or errors follow [recovery.md](references/recovery.md). Never resubmit a timeout yourself.
5. Treat `Decided` and `Assumption` as user answers. Leave `Escalation` open, skipping only its dependents. Record resolved terms immediately without implementation details. Offer and write a `proposed` decision record only for a costly, surprising, real trade-off. Follow repo naming and location (default `docs/adr/`).
6. Stop on nonempty Gate `stop` (8 rounds or 2 without new decisions), otherwise recompute the frontier.

## Close

- Latest Gate `totals.hardToReverseDecided` nonempty → [red-team.md](references/red-team.md) once, including any `reopen` round. Otherwise log the skip reason. No rounds → zero counts.
- Write the [Decision Log](references/decision-log-template.md) from the latest ledger, then immediately emit `node "$WATCH" event --run="$RUN" --kind=done --text="<decision log path>"` once, before asking the user.
- Only if Escalations remain, read [escalations.md](references/escalations.md) for the single batch, exact user answers and up to 2 unblocked rounds within the cap. Otherwise ask nothing.
- Report pairing and fallbacks, rounds, stop reason, duration, Decided / Assumption / Escalation counts, red-team result, files, Watch Page availability (URL already shared), skips and `UNVERIFIED` in one short block.
- Only on `--then`, hand the log to `plan` → `writing-plans` as the spec, `goal` → `goal-gate`, or `loop` → `task-completion-loop`. Their own gates apply. No implementation authority carries over.
