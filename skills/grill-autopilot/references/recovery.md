# Recover a round

## Duplicate, missing or foreign IDs

Run the normal Gate against `$RUN/ledger.json` with `--ids` set to the IDs asked this round. Keep the original reply. On either attempt the Gate ignores foreign IDs and checks only the last block per requested ID. A duplicate cannot erase a `side-effect` or `fact` label.

Put every `missing` question on the next round's to-ask list with its original ID. Pass those IDs to an external Interviewer. Keep their dependents open.

If no requested answer arrived, the round counts as zero new decisions. Observe the normal stop rules. List any questions still unanswered at close as `UNVERIFIED` in the Decision Log. Never invent a decision for them.

## Repair only the rejected blocks

Only Gate exit 1 with a nonempty `reask` permits a repair. Write just those IDs and their `fix` lines to `$RUN/reask-<n>.md`. Resume the same Proxy once. Save its answer text to `$RUN/answers-<n>-retry.md` before checking again. The direct agy route still uses its conversation ID.

```bash
node "$RL" consult --repo "$REPO" --resume <recordPath> --web --raw --question-file "$RUN/reask-<n>.md" 2>>"$RUN/proxy-<n>.log"
node "$LEDGER" check --answers="$RUN/answers-<n>-retry.md" --ledger="$RUN/ledger.json" --round=<n> --attempt=2 --out="$RUN/gate-<n>-retry.json"
```

The Gate checks only pending IDs on retry and ignores answers already accepted this round. On older ledgers without `pending.ids`, pass the IDs from `reask-<n>.md` via `--ids`.

A partial or unparseable repair closes the round (exit 0) and clears `pending`. Keep the accepted answers from both attempts. Use the retry Gate's `totals` and `stop`. Its `missing` list carries omissions from both attempts into the next round. An omitted repair already flagged for Escalation stays an `UNVERIFIED` Escalation instead. Never request a third reply in the same round.

A repair cannot clear a side effect or private fact by relabeling it. A still-incomplete block is an `UNVERIFIED` Assumption unless an Escalation was recognizable (side-effect, fact, OPEN, costly with low confidence, or an unresolved red-team disagreement). Without a new decision, the previous proposal stands as unverified and no reversal is counted.

## Successful fallback or context loss

For `fallbacks` or `contextLost: true`, record the change with `node "$WATCH" event --run="$RUN" --kind=fallback --text="<from> → <to>"`. Use the returned peer and that role's own record. Start its next prompt with a short ledger summary (ID, decision, status) and restore any missing role/format instructions. Keep the normal Gate for the current reply. Exclude all products used by either role from red-team.

## Stop on failure

- Check `ok` as well as exit status. A timeout with no fallback left → `DELIVERY_UNKNOWN`. Only consult may advance configured timeout fallbacks. Never resubmit to the same product or switch accounts in its family.
- Other failures include a missing resume handle when needed, a refused `check` (such as a repair for the wrong round), usage errors and unreadable files. Missing advisory verdicts follow [red-team.md](red-team.md).
- Preserve the session, ledger and evidence. Report the reason and affected IDs, mark incomplete work `UNVERIFIED`, and emit `node "$WATCH" event --run="$RUN" --kind=failed --text="<one line>"`. Stop without emitting `done` or running `--then`. A Watch Page failure alone never blocks the interview.
