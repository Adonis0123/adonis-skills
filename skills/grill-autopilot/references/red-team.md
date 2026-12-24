# Review costly decisions once

Use the latest Gate's `totals.hardToReverseDecided`. Recheck the reserved seat after fallbacks. If no installed, active, web-capable third product remains unused by either role, log the skip and reason.

Write `$RUN/redteam-question.md` in English with only those IDs, their decisions, reasons and evidence. Request exactly one `Q<n>: hold` or `Q<n>: overturn: <why>` line per ID, with the reason in English. Make one fresh advisory consult with web access, **without** `--raw`.

```bash
node "$RL" consult --repo "$REPO" --peer=<product> --web --question-file "$RUN/redteam-question.md"
```

Save the returned `text` to `$RUN/redteam.md`, then record the parsed verdicts even when coverage is incomplete.

```bash
node "$LEDGER" redteam --verdicts="$RUN/redteam.md" --ledger="$RUN/ledger.json"
```

- Keep the first parsed verdict per requested ID. Ignore duplicates and out-of-range IDs (`unknown`). List `unreviewed` IDs in the Decision Log without inferring `hold`. If no verdict parses, the command exits 0 with `ok: true`, unchanged totals and an empty `reopen` list. Close normally. File or consult errors still follow [recovery.md](recovery.md).
- Empty `reopen` → use the returned totals and close normally. At the 8-round cap the ledger escalates overturned IDs itself.
- Nonempty `reopen` → start at `nextRound` with **only** these IDs. Keep each title and ID in the normal question format. Give the overturn reason if supplied. Ask the Proxy to change the decision or keep it and explain why. Resume its session and run the normal Gate. Allow one re-answer per ID plus its usual format repair. Carry only omitted IDs forward. At a Gate stop, unanswered overturns keep their proposals as `UNVERIFIED` Escalations.
- Use the Gate's final classification. A changed decision gets `amended` without a reversal penalty. An unchanged one escalates. Never take the red-team's suggestion as a decision or ask the user on overturn alone. No second red-team pass.
