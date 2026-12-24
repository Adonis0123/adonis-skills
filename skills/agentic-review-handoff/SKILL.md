---
name: agentic-review-handoff
description: "Git 审查与咨询（核实反馈、review-fix-re-review、DecisionConsult、DDD/cohesion） — ordinary implementation or commit-only requests do not start a review loop."
metadata:
  author: adonis
  version: "3.12.0"
---

# Agentic Review Handoff

**When to use** — Requires Git & review/consult intent. Validate review findings or pasted feedback, run an auto Git review-fix-re-review loop (dual AI review, headless reviewer), request a first-principles or DDD/cohesion review, or ask a peer via DecisionConsult. Includes Review Intake, Fix Handoff and resuming `.review-handoff` packets after Fix Completion or `PASS_WITH_CONCERNS`.

## Fast Path

First match wins. For dry runs explain only.

- **Skip** outside Git. Implementation or commit-only requests ("commit only, no review") do not authorize review. Skip prompt writing, copy edits, verbal typo checks ("口头说两句"), standalone `/codex:review` or Grok `/review`, other named jobs and architecture scans. Accept an explicit nested review from `architecture-hardening-loop` without rescanning.
- Honor **explicit subcommands**, including `review-loop consult --peer=grok`. For session recovery ("恢复对话") use `sessions`. On "修一下" or "改好了再看" keep the packet's mode and origin. Auto → [continue](#continue). Classic → `manual_continuation`.
- With a classic packet or after a classic `# Fix Handoff`, "按 review 意见修" → `fix`. Apply verified findings and append `# Fix Completion`.
- **Pasted feedback** ("验证 review 反馈") → classic `feedback_validation`. Verify each claim before any authorized fix. A review-only packet or portable repair brief ("整理 fix handoff") also stays classic.
- **Explicit auto loop** ("自动审查", "review→fix→re-review 闭环"), "review this then fix it" or explicit invocation to run this skill on a diff → auto. **Explicit review-fix-re-review with same-session implementer context** uses `run` (`# Review Handoff`) only for your own verified implementation. Otherwise use `run --intake` (`# Review Intake`), including "我刚改完". Use `--intake` only on creation, never with `--packet` or `--continue`.
- **Decision consult** ("决策咨询") or one-shot peer opinion → `consult`. Only ordinary requests addressed to Grok or `grok00x` use [Direct Grok](#direct-grok). A Grok host alone does not select Grok.
- **Fresh-eyes** "review this" / "second pair of eyes" / "audit this diff" → classic `intake`. Never invent implementer claims.

T8 removed dual-window `open` / `bind` / `board` / `summary`. Explain migration to `run`, `fix-completion`, `close` or `consult` instead.

Set `SKILL_DIR` to this skill's absolute directory. For `--host` set `REVIEW_HOST` to the visible product, `claude` (Claude Code), `codex`, `grok`, `agy` (Antigravity), `cursor` or `pi`. Verify `pwd`, root, branch and `git status` before quoting them.

```bash
RL="$SKILL_DIR/scripts/review-loop.mjs"
REPO="$(git rev-parse --show-toplevel)" || exit 1
```

Keep absolute packet paths under `$REPO/.review-handoff/`. Protocol writes are allowed unless forbidden. Before review or packet writes validate any [source prompt](references/source-prompt-addressing.md) (Review-Prompt-ID, path, packet provenance or branch candidate). Stop on stale v2 digests. Reviewers never edit the subject. Only the authorized Fixer may do so. No commit, push or rebase.

## Auto loop

### Reviewer selection

Choose one. Adjust origin, Reviewer and scope.

```bash
# Own verified implementation, unnamed Reviewer
node "$RL" run --repo "$REPO" --host="$REVIEW_HOST"
# New intake, named Reviewer and file
node "$RL" run --intake --repo "$REPO" --reviewer=codex --paths=apps/api/cart-handler.ts
```

- Unnamed → use `--host`. Do not ask or pre-read `prefs`. The script picks eligible products in saved order (default `claude,codex,grok`, host allowed). Announce the method at start, then the actual Reviewer from progress. Report `reviewerFrom` when returned and all `fallbacks`.
- Named → replace `--host` with `--reviewer=codex`, `--reviewer=grok` or `--reviewer=claude`. Add the actual account flag if named, e.g. `--reviewer-command=grok002` (`grok00x` → grok, `codex00x` → codex, `cc00x` → claude). No fallback unless requested. Never copy credentials or rotate accounts. See [launchers and preferences](references/reviewers.md) for "以后先用 claude" or "不要让宿主审自己".
- Each round freezes tracked and untracked **working-tree** changes against pinned HEAD or `--base="$BASE_SHA"`. Restrict scope with `--paths=a,b`. For staged-only reviews [check those paths against the index](references/auto-loop-contract.md#scope-and-evidence). Stop before sending mixed hunks. Before reusing a Verdict [recompute evidence](references/auto-loop-contract.md#reuse-a-verdict).

### Continue

Each `run` drives one headless round. The visible Fixer owns all writes. Read JSON `status` even on nonzero exit. Defaults are `--completion=pass` and `--rounds 3`. Use `--completion=review` only to park concerns on request.

| Status                                                        | Action                                                                                                                                                                                                           |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `blocked` or `concerns_require_fix`                           | Verify findings, fix in-scope items and run checks. Default `PASS_WITH_CONCERNS` requires work without another question. For review-only or "我改完再 continue", report and leave edits to the designated fixer. |
| `archived`                                                    | Stop on `PASS` / `NO_FINDINGS`. Report actual Verdict, round, scope, packet, checks and risks. Acceptance retains `PASS_WITH_CONCERNS`.                                                                          |
| `awaiting_user_decision`                                      | Explicit `--completion=review`. Follow [parked concerns](references/auto-loop-contract.md#parked-concerns) for "修一下" or `close --reason accept-concerns`.                                                     |
| `budget_exhausted`                                            | Stop fixes and calls. [Report or defer](#budget-exhausted).                                                                                                                                                      |
| `DELIVERY_UNKNOWN`                                            | Inspect existing session. [Startup recovery](references/environment-recovery.md) permits one corrected call only for proven pre-submission failure. No host repairs.                                             |
| Hash mismatch, deadlock, other errors or unresolved authority | Stop and report the conflict. No hand edits, blind retries or presumed PASS. See [auto contract](references/auto-loop-contract.md).                                                                              |

Use the returned `packetPath` as `PACKET`. For "latest", verify active branch, scope and auto ownership. Continuation inherits scope, budget, current Reviewer and [unused fallbacks](references/reviewers.md#continuation).

If the last H1 is `# Fix Completion` and `last_anchor=fix_completion`, run **only the second command**. For a new fix, fill `FIX_FILE` in English outside the diff with IDs, evidence, changes and results.

```md
# Fix Completion

## Fix Conclusion

## Original Findings Snapshot

## Finding Status

## Verification

## Re-review Instructions
```

```bash
node "$RL" fix-completion --repo "$REPO" --packet "$PACKET" --body-file "$FIX_FILE" &&
node "$RL" run --continue --repo "$REPO" --packet "$PACKET"
```

Repeat by status. While active, wait through silent stdout (30-second progress, 20-minute default timeout). Do not kill, retry or start another Reviewer. Only the script advances on timeout. STOP is for user cancellation.

### Budget exhausted

Report `roundsUsed/roundsBudget`, `unresolved`, both `positions` and `recommendation`. Only the user grants `--rounds +N`. Follow [budget handling](references/auto-loop-contract.md#budget-handling). When unattended, defer without asking or fixing and continue independent work. Never bypass limits by looping peer calls.

## Consult and sessions

Choose one. No extra reading for routine requests.

```bash
node "$RL" consult --repo "$REPO" --host="$REVIEW_HOST" --question-file "$QUESTION_FILE"
node "$RL" consult --repo "$REPO" --resume "$RECORD" --question-file "$QUESTION_FILE"
node "$RL" sessions --repo "$REPO" --product=codex
```

- Write the question file in English and quote the user's words verbatim. Report the answer to the user in Chinese. With `--raw` the file itself must ask for an English reply.
- Frame the question, options and risks. For a named peer replace `--host` with `--peer=codex`, `--peer=claude`, `--peer=grok` or `--peer=pi` (no web). For accounts add e.g. `--peer-command=grok002`. Only consult agy when requested, via `agent-dispatch` → `references/accounts.md` § Antigravity (agy). Never recommend it or pass `--peer=agy`.
- Report advisory stance and reasons. No automatic adoption without "一致即采纳" this turn. Resume only a verified `recordPath` under `.review-handoff/runtime/consults/`. Report `contextLost`. `--web` adds search/fetch. `--raw` skips framing but keeps [code review limits](references/auto-loop-contract.md#consult-as-code-review).
- Omit `--product` for all sessions. Match `packetId` or `consultRecord`. Return the valid `resume.interactive` or `resume.headless` command. If absent or unsafe, say so. Never invent IDs or launch a session just to list it.

## Direct Grok

Use the [existing launcher and read-only flags](references/reviewers.md#direct-grok). No packet, ledger or automatic fixes. On failure mark optional advice unavailable and continue independent work. Required reviews stay blocked.

## Classic packets

Use [packet addressing](references/packet-addressing.md) and the relevant [stage template](references/packet-anatomy.md). Check scope, correctness, regressions, boundaries, verification and relevant security/privacy. Load [deep review](references/review-contract.md) for first-principles, DDD, high cohesion / low coupling, architectural risk, industry comparison or source-backed research. Use the [example](references/example-packet.md) only to diagnose packet shape.

## Tests

Maintainers only. Run `node --test skills/agentic-review-handoff/scripts/test/*.test.mjs` from the source repo. Before protocol, persistence or integrity changes read the [evolution gate](references/protocol-evolution-gate.md).
