# Auto loop contract

Use for scoped evidence, unusual statuses and Reviewer output diagnostics. Normal commands and status actions live in [SKILL.md](../SKILL.md#auto-loop). Run `node "$RL" --help` for the complete CLI grammar without spawning a Reviewer. Do not use the classic lifecycle for auto packets.

## Scope and evidence

A new `run` needs `--host` or `--reviewer`. With neither it fails `REVIEWER_REQUIRED` before contacting a peer. For [selection, aliases and fallbacks](reviewers.md) the script reads preferences. It pins the base SHA before invoking a Reviewer, then freezes a diff per round under `$REPO/.review-handoff/runtime/<packet_id>/evidence/round-N.diff`.

- Only a verified implementer starts with `# Review Handoff`. Use `--intake` on fresh reviewer-initiated runs only. Never pass a caller packet or ID with `--intake`. Round 1 needs one physical H1 matching `review_handoff` or `review_intake`. Later rounds inherit that origin. `mode: auto` marks ownership, never origin.
- `--base` selects the old side. The new side is always the working tree. `--scope` just names the packet. `--paths` accepts comma-separated repository-relative Git paths, trims entries, deduplicates and sorts. A missing filter means the whole diff, including untracked files. Never guess an empty filter or silently broaden a scope containing commas, Git patterns or unrepresentable names.
- For staged files compare `git -C "$REPO" diff --cached -- "$FILE"` to the requested change. Verify `git -C "$REPO" diff --quiet -- "$FILE"` succeeds and `git -C "$REPO" ls-files --others --exclude-standard -- "$FILE"` succeeds with no output for each selected path. Include both sides of a rename. Send only those paths with HEAD as base. If index and working copies differ, `run` cannot isolate the staged hunks. Do not use an ignored `--staged` flag, stage files, stash work or send extra edits. Explain the conflict and get a scope decision. A classic staged review can inspect the index directly.
- New rounds include authorized fixes on the same paths. Never imply they were staged. Check scope drift or new unrelated edits before continuing. A warning over 500 changed lines suggests splitting, without forcing a split.

### Reuse a verdict

Recompute before an outer workflow reuses any successful review. Substitute its returned `evidence.baseSha` and comma-joined `evidence.pathFilter`. Omit `--paths` when that filter is null.

```bash
node "$RL" evidence --repo "$REPO" --base "$BASE_SHA" --paths="$PATHS"
```

Require the right terminal Verdict and exact equality of `baseSha`, normalized `pathFilter` and `digest` (SHA-256 of the frozen UTF-8 diff text). `coveredPaths` is audit metadata. `sourceRound` identifies the last parsed round. Neither participates in equality. Matching HEAD or filenames alone is insufficient. A mismatch, failed run or missing legacy identity requires a new review or `UNVERIFIED`. Never backfill a public identity. Closing a packet returns prior evidence without checking current files.

## Reviewer output

The headless Reviewer reads the frozen evidence and returns stdout only. The visible Fixer owns packet and worktree writes. Adapters enforce Codex read-only sandboxing, Grok tool and MCP restrictions or Claude safe mode and tool restrictions. Do not bypass them. Leave checks that need writes to the Fixer.

- Round 1 requires a Markdown table with all seven columns `ID | Severity | Title | Evidence | Target files | Required fix | Acceptance check`. Use unique IDs, `[blocking]` or `[non-blocking]` and nonempty cells. For no findings keep the full table and one `(none)` row. Encode any pipe inside cells as `&#124;`. A backslash still leaves a literal separator.
- Round 2+ requires `## Prior Findings Reassessment` with `ID | Status | Evidence`, every historical ID exactly once, `resolved` / `partially` / `unresolved` and concrete evidence. Then `## New Findings` with the full seven-column table, new unique blocking IDs only or the empty row. Add a nonempty `## Regression Surface` without extra H1s.
- Reviewers answer in English. The parser still accepts the Chinese headers and tags of older packets (`严重度`, `标题`, `证据`, `状态`, `复核证据`, `[阻塞]`, `[非阻塞]`). New stages are written with the English forms only.
- End with exactly one `## Verdict` followed by the bare verdict token, or one final `Verdict: TOKEN`. The parser may request one complete corrected response via resume. A second parse failure or invalid finding ledger stops the round (`malformed_reviewer_output`). Do not send your own correction or append a partial stage.

## Findings and lifecycle

The CLI tracks `findingCatalog` by stable ID, `openBlocking` and `openConcerns` in `auto-run-state.json`. Reassessment covers every prior finding, even a previously resolved blocker. `partially` remains open. Judge breakage by falsifiable correctness, contract, security or data-loss evidence. Taste cannot block.

| Verdict                | Required open sets          | Script transition                                                                                                 |
| ---------------------- | --------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `PASS` / `NO_FINDINGS` | Both empty                  | Archive after `review_findings` or `re_review`, no new Fix Handoff                                                |
| `BLOCKED`              | At least one blocker        | `blocked`                                                                                                         |
| `PASS_WITH_CONCERNS`   | Concerns only, at least one | Default `pass` → lifecycle `blocked`, status `concerns_require_fix`. Explicit `review` → `awaiting_user_decision` |

On round 1 a blocked lifecycle includes `# Fix Handoff`. Later rounds end at `# Re-review`. For either blocked lifecycle the **last budgeted round** returns `budget_exhausted` immediately. Do not start another fix on that result. For open IDs use the packet's original evidence and acceptance checks even when the JSON only shows short titles.

### Parked concerns

Only act on a specific user decision. Confirm this is an active auto packet parked by `--completion=review`. Check remaining rounds before a new fix.

- **Fix requested** after `re_review` → fix the authorized items, verify, then use `fix-completion` and `run --continue` on the same packet. Never force archive.
- **Fix requested** after first-pass `review_findings` → no Fix Handoff exists. The writer refuses `fix-completion` on that anchor. Verify the authorized edits, report them and the checks separately, then use `run --continue --repo "$REPO" --packet "$PACKET"` directly. Never manufacture a stage or claim it was written. A request for another review alone allows that continuation without edits.
- **Explicit acceptance** → `node "$RL" close --repo "$REPO" --packet "$PACKET" --reason accept-concerns`. Under lock the script requires open non-blocking IDs in the reconciled ledger and no blockers. It appends `# Decision Closure` with IDs, reason, original Verdict and timestamp, updates `decision_closure` / `archived` and moves the packet under its original slug. No Fix Completion, new review or upgrade to PASS.

## Budget handling

Use the JSON report even when the process exits 2. Include `packetPath`, `lastVerdict`, Reviewer evidence and the latest real Fixer conclusion and verification. `positions.fixer.fixRoundsCompleted` counts Fix Completion stages, never Reviewer rounds. It can be zero with `--rounds 1`. No `board` or `summary` command exists.

Only at exhaustion, check `sideby unattended status --json` if available. `on: true` **or** an explicit host statement that nobody is present and questions are refused means unattended. This includes non-interactive `agy -p` / `run_workflow` with that statement. Missing or failing sideby and a non-interactive command alone do not establish absence.

- **Present** — report and ask whether to grant more rounds. On authorization, finish any required fix and Fix Completion before `run --continue`. Add the granted `--rounds +N` or use `--rounds N` for an explicitly authorized absolute ceiling. Stop on deadlock with both positions, without resetting the budget.
- **Unattended** — no questions, additional rounds, fixes, commits or merges of unresolved work. Record one deferred decision with `sideby unattended defer "$SUMMARY"` if available. Write `$SUMMARY` in Chinese, because the user reads it. Include only `unresolved.length`, branch (short SHA if detached), `roundsUsed` and `packet_id` from the packet. Exclude finding text. List the item in the terminal report even if deferral is unavailable or fails. Continue independent work only.

## Consult as code review

`consult` is advisory even with a rubric. It records follow-ups in the same record via `--resume` with a matching `.session.json`. A resumed peer keeps its launcher. A fallback or degraded session may have lost prior context.

- Review words (审查 / 复审 / 评审 / 代码审核 / review / re-review / PASS/FAIL) plus a diff range, `git diff`, 新增提交, new commits or a worktree signal activate a best-effort three-round budget. Ordinary decisions do not count. Without `--raw` the review rubric uses `BLOCKED` / `PASS_WITH_CONCERNS` / `PASS`. Only P0/P1 or a reproduced P2 introduced by this diff on a real user path can block. From round 2 check earlier blockers and fix regressions. Codex uses `high` by default (`REVIEW_REREVIEW_EFFORT` can select `minimal`, `low`, `medium`, `high`, `xhigh` or `default` to preserve configured effort).
- The target combines the real repo root, referenced worktree, branch and question filename prefix before `-review`. The counter uses the higher of count + 1 or a declared round (第 N 轮 / round N / filename `-rN-`). Only answers count. Idle entries expire after 8 hours. Git/state errors can allow a call with a warning. Report that gap.
- `review_round_limit` refuses round 4+ before submission. Apply the presence and deferral rules above with the actual target and known findings, without inventing a packet. Only the user may set `REVIEW_EXTRA_ROUNDS_GRANTED_BY_USER=<n>` for 3 + n. The script records grants used alongside `${XDG_STATE_HOME:-$HOME/.local/state}/agentic-review-handoff/consult-rounds.json` in `consult-rounds.log`.

## Delivery and integrity

`run` reports liveness on stderr immediately and every 30 seconds. `REVIEW_LOOP_TIMEOUT_MS` accepts a positive finite override in milliseconds. User cancellation uses `$REPO/.review-handoff/STOP` or per-packet `runtime/<packet_id>/STOP` under that directory. For uncertainty follow [startup recovery](environment-recovery.md). The adapter may degrade resume to a new session only for a missing ID, unsupported resume or immediate, unambiguous session-not-found rejection.

- The script pins `roundStartPacketHash` before awaiting the Reviewer and checks it before append, including after correction. `packet_hash_mismatch` / `PACKET_HASH_MISMATCH`, `evidence_hash_mismatch` or lock conflict → stop. Do not overwrite a competing writer, reseed hashes or manually edit runtime files.
- On incomplete catalog state the script can replay packet review stages through parsers and ledger checks. Unreadable stages give `STATE_MIGRATION_REQUIRED`. A leftover `pendingStage` gives `STATE_RECOVERY_REQUIRED` without automatic replay. Preserve evidence for explicit recovery.
- Packet Markdown is the audit record. Its update, runtime JSON and archive move are separate operations. A crash can leave them inconsistent. There is no guarantee of crash recovery or exactly-once delivery. See the [evolution gate](protocol-evolution-gate.md) before changing these claims.
