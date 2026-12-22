# Run Board quick card

Use the [tier card](../SKILL.md#tier-card) to decide whether to start a Run. Use this page for routine Runs and existing tasks. For commands, state conflicts, Orca or takeover, jump to [run-board](run-board.md).

Set `SKILL_DIR` to this skill's absolute path. Use a shell function (`$B` fails in zsh).

```bash
B() { python3 "$SKILL_DIR/scripts/dispatch_board.py" "$@"; }
```

## Rules for every reply while a Run is open

1. **Status.** Do everything for the user. Lead with the exact output of `B show --run "$RUN_DIR" --line`, then use `B show --run "$RUN_DIR"` for facts. The count includes queued tasks. Explain active work, outside waits, dependencies, shared quota and open questions with recommendations. Say 任务、外部等待、问题、账号额度. Hide paths and commands. Copied or restored file times do not prove recent activity. Rules 7 and 9 override the opening line. After compaction recover first with `B show --run "$RUN_DIR" --compact-pointer` (≤3 lines) or `show`.
2. **Start once.** For a new Run check [Spend](accounts.md#spend). When `orca status --json` reports `result.runtime.reachable: true`, read [Orca mode](run-board.md#orca-mode) before `init` for `--orca-run` and visible Claude writers. Otherwise use `B init --objective "<goal>" --account <acct> --coordinator-session <id>` with any authorized budget. Keep the returned directory as `RUN_DIR`. For an existing Run use its directory. A handoff starts with [run set](run-board.md#handoff). Open once and on request with `B open --run "$RUN_DIR"` (add `--panel` to start sideby too). Report live or static as returned. Failure (including exit 3) → `show` and report in chat. Never claim it opened or give the user a path. Respect dry runs and explicit limits on opening or launching.
3. **Record as you go.** Prefer [sync](#batch-updates) for several changes. Record milestones before work (`step add/set`), choices (`decision add`), outputs (`artifact add`) and actual commits (`commit add`). Register both files via `lane set --summary-file <summary> --result-file <report> --evidence "<checks>"`. Read only the whole ≤10-line summary. Keep streams, reports, indexes, HTML and `run.json` out of context. Never suppress Board errors with `2>/dev/null || true`. Wrong ids produce the valid ids.
4. **Register before starting.** Every Lane (including `--account --pool --billing`, writers' `--owns`, reviewers' `--reviews --session`), every Subagent (`--kind subagent --parent <id|coordinator>`) and every Wait (CI, deploy, build or background shell, including tests, with `--log`). Use `--after` on dependent Lanes or Waits with comma-separated Lane or Wait ids. Check prerequisites before starting. For each resumed stream register `B lane set --run "$RUN_DIR" --id <lane> --round <N> --output <new stream> --note "<reason>"` **first**. Write stdout to that exact file. Follow [launch](launch.md#fix-rounds-and-resumes) for limits and non-streaming sessions.
5. **Questions.** Record each as `ask add --id A1 --question "…" --recommend "…" --evidence "…" --blocks "…"`. For a Worker's `Question:` quote it unchanged and add `--lane <id>`. External messages also need `--outward --recipient "…" --channel "…" --draft "<full text>"`. Ask for every missing fact in the question. Use explicit placeholders such as `待你确认（建议：飞书）` only as suggestions. Never guess or send without approval.
6. **Answers.** Chat replies such as “A1 按推荐” apply once. Resolve the open question and any linked Lane before `B ask answer --run "$RUN_DIR" --id A1 --answer "<exact reply>"`. State the next action. For Worker questions follow [launch](launch.md#fix-rounds-and-resumes) to resolve the session first and relay the concrete answer. No extra approval for a local session you dispatched or the user named. Use Orca reply only for an Orca dispatch. For another local session check `sideby send --help`. Report actual delivery, read or paste-needed status. No receipt → explain what stopped delivery and what comes next. Recording an answer proves no delivery. Panel replies are cross-session messages.
7. **“以后都这样”.** Echo the exact scope and the user's words **before status**. Record `grant add --scope "<scope>" --words "<verbatim>"`. Add `--outward` for deployment, external sends or publishing. Say these grants expire with this Run and never extend to another environment. If scope is unclear, ask once as a numbered question before relying on it.
8. **Watch after dispatch or a question.** Handle already pending work, then run `B watch --run "$RUN_DIR" --timeout 600` in the background (Claude Code `run_in_background`). It checks every 15s and refreshes changed Board content. A new finish, failure, question or silence wakes you. Act immediately, even during an unrelated Ask. A process exit leaves integration pending. Read the summary, verify and record `lane set --state done` or `failed` as appropriate. Re-arm while work remains. Visible Orca uses [check](run-board.md#orca-mode). No Lane with a stream, session or dispatch → use a capped host background wait, including for Waits alone. With no background facility end the turn with the state line and resume on return.
9. **10 min without readable text while waiting.** Send just one line naming what, elapsed time and next action (e.g. “B9 已跑 25 分钟，部署 test 已等 12 分钟，完成后我会验收。”). Use ledger elapsed time or your recorded start, never file times. No details, new questions or Board write for this line. Restart the background wait with the same 600s cap. No foreground `sleep`.
10. **“停”.** `touch "$RUN_DIR/STOP"` blocks new Lanes. Start nothing queued or resumed. [Stop](launch.md#stopping) each running Lane and Wait you can. Mark only confirmed stops as `stopped` via `lane set` or `wait set`. Report what remains running and why. Remove the marker only on explicit resumption.
11. **Finish.** Keep the Run open across pauses. Record [whether dispatch paid off](measure.md#after-every-run) even if closing is blocked. Only at final delivery, after all integration, use `B close --run "$RUN_DIR"`. Check active Lanes yourself. Unfinished Steps, running Waits and open Asks block the command. Report them. `--force` only on explicit request. Resume archived work via `B reopen --id <run_id>` or `B reopen --run <archive_dir>`. For [handoff](run-board.md#handoff) carry the Coordinator Session Reference, Run directory and Orca run id.

## Batch updates

`B sync --run "$RUN_DIR"` accepts JSON on stdin or `--file <path>`. Example for a headless writer, before launch (replace sample values with facts):

```bash
B sync --run "$RUN_DIR" <<'JSON'
{
  "steps": [{"id":"S1","title":"实现","state":"working"},{"id":"S2","title":"验收","state":"queued"}],
  "lanes": [{"id":"B1","title":"核心模块","role":"write","account":"claude:work","pool":"claude:work","billing":"subscription","branch":"feat/core","worktree":"/repo-core","owns":"src/core/**","output":"B1.jsonl","state":"working"}],
  "waits": [{"id":"W1","title":"构建","stage":"准备中","log":"ci.log"}],
  "decisions": [{"what":"分工","options":"按角色或目录","choice":"按目录","why":"目录互不依赖"}]
}
JSON
```

Other arrays are `commits`, `artifacts` and `asks`. Omit unchanged items. Open questions accept updates or `answer`. Answered ones reject edits. Lanes accept `summary_file` and `result_file`. Identical replays preserve timestamps. Relative `output` and `log` resolve under the Run directory. Use absolute paths for worktrees, files and redirections. For just one update use [individual commands](run-board.md#commands).
