# Run Board

Detailed commands and state reference. See [glossary](../GLOSSARY.md) for terms. Jump to [commands](#commands), [Lane states](#lane-states), [Orca mode](#orca-mode), [handoff](#handoff), [session index](#sideby-sessions-messages-and-the-session-index) or [results](#results-and-decisions).

## Rules for every reply while a Run is open

Read [quick-card rules 1–11](quick-card.md#rules-for-every-reply-while-a-run-is-open) before starting or taking over. They apply until close, including rule 9's 10-minute progress line. The Coordinator runs the commands. The user answers in chat. For live session status and messaging use sideby's 会话 page or `sideby sessions --json`.

## Three views, one ledger

| View         | When                                                          | What it shows                                                                                                                                                                                                                              |
| ------------ | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| sideby Panel | `sideby` on PATH                                              | Live: every session, busy / idle / needs-you, copy and "Send to it". `B open --panel` runs `sideby ui --background` for the user.                                                                                                          |
| Orca sidebar | `orca status --json` reports `result.runtime.reachable: true` | Live: one worktree per visible write Lane, nested under the Coordinator; open its tab to watch the Worker or type into it (§ Orca mode).                                                                                                   |
| Board        | always                                                        | Milestone report: objective, milestones, Lane cards with their summaries and full reports, decisions, outputs, commits, open Asks, Standing Grants. Updated at milestones and when watch detects changed content. An open tab re-reads it. |

The Coordinator writes the ledger through `scripts/dispatch_board.py`, which serializes each read/modify/write with a per-Run lock. Workers never write it; their activity is read from their event streams (and from Orca liveness when the Lane has a `--dispatch` id) and printed by `show`.

## Ledger location

- Inside Git: `<coordinator toplevel>/.agent-dispatch/runs/<run-id>/run.json`. The script adds `/.agent-dispatch/` to `$GIT_COMMON_DIR/info/exclude` (never `.gitignore`), so it stays out of `git status` in every worktree.
- `<state>` below is `AGENT_DISPATCH_STATE_DIR`, else `$XDG_STATE_HOME/agent-dispatch`, else `~/.local/state/agent-dispatch`. Outside Git the Run lives at `<state>/runs/<run-id>/`.
- The Board lives at `<state>/boards/<run-id>.html`, never inside a repository, so editors and agent sessions working in the repo never see it change. Its path stays valid after `close`, which leaves the final report there. Beside it: `<run-id>.<lane>.report.html` (full reports). Writing a board deletes leftovers of the retired live Board: `<run-id>.alive.js` beside it and `serve.json` in the Run directory.
- A Run started by an older version may still have `<repo>/.agent-dispatch/boards/<run-id>.html`. The first write replaces it once with a static page pointing to the new location and never touches it again; nothing new is written into the repository's `boards/`.
- Closed Runs move to `archive/<run-id>/`; a Run id is 1-64 letters, digits, `.`, `_` or `-` and is never reused on this machine, even in another repository (Boards are named by Run id alone). Every Run is registered in `<state>/runs.json` for `show --all`.
- Writes go to a temp file and are renamed into place, so the Board never reads half a file.

## Commands

Define `B` as [on the quick card](quick-card.md). For existing Runs pass `--run <dir>` before or after the subcommand or set `AGENT_DISPATCH_RUN`. With a single active Run in the repo neither is needed. `init` creates a new directory and prints it. The examples are independent command forms. Replace placeholders, omit optional brackets and pass actual values. For several updates use [sync](quick-card.md#batch-updates).

```bash
B init --objective "<what this Run delivers>" --account <coordinator account> --coordinator-session <session id> [--budget-usd 20] [--quota-stop-percent 80] [--context-handoff-tokens 150000] [--session-stale-seconds 1200] [--orca-run <orca run id>]
B run set --budget-usd 30           # API money: only after the user agreed to spend more
B lane add --id B9 --title "B9 卡片" --role write --account claude:work --pool claude:work --billing subscription \
  --branch feat/b9 --worktree <worktree> --owns "packages/web/src/b9/**" --output <run dir>/B9.jsonl [--dispatch <orca dispatch id>] [--session <session id>] --state working
B lane add --id R-B9 --title "B9 审" --role review --reviews B9 --account codex:work --pool codex:work --billing subscription --session <review session> --output <run dir>/R-B9.jsonl --state working
B lane add --id S1 --kind subagent --parent coordinator --title "S1 查 catalog" --state working
B lane set --id B9 --state done --note "本地集成并验证了 3 个文件"
B step add --id M1 --title "会话总表" --state working --note "正常流程已完成"
B step set --id M1 --state done
B check-owns --id B9 --base main   # before integrating: exit 1 lists files B9 changed outside --owns
B lane set --id B9 --summary-file <B9-summary.md> --result-file <B9-report.md> --evidence "单元测试通过；页面已检查" --files src/a.ts,src/b.ts
B lane set --id B9 --result "完成会话总表" --commits "abc123 实现会话总表" --cost 1.25
B lane set --id B9 --round 2 --output <run dir>/B9-2.jsonl --note "修复复审发现的问题"   # before resuming; files round 1
B watch --timeout 600            # run in the background: exits when a Lane ends, fails, needs the user or goes silent; 600 is rule 9's cap (the script's own default is 3600)
B decision add --what "看板形式" --choice "静态汇报页" --why "实时状态由 sideby 面板负责" --options "本地服务实时刷新"
B artifact add --lane B9 --path <screenshot.png> --label "浅色预览"
B commit add --repo <repository> --hash <commit hash> --subject "feat: add session list"
B wait add --id deploy-test --title "部署 test" --log <log path> --stage "server 已好，web 构建中"
B wait set --id deploy-test --state done
B lane add --id J1 --title "联调" --role write --state queued --after deploy-test,R-B9 --owns "src/j1/**" --billing subscription --account <ref> --pool <pool>
B ask add --id A1 [--lane B9] --question "..." --recommend "..." --evidence "<file + diff, or quote>" --blocks "<what waits on it>"
B ask add --id A2 --outward --question "发群消息吗？" --recommend "发" --evidence "..." --blocks "..." \
  --recipient "<person or group>" --channel "飞书" --draft "<full text>"
B ask answer --id A1 --answer "<user's reply>"
B grant add --scope "部署到 test，同样流程" --words "以后都按照推荐的来" --outward
B sync [--file <path>]           # idempotently batch-upsert steps/lanes/waits/decisions/commits/artifacts/asks from JSON (file or stdin); open Asks update in place, answered Asks reject edits, identical replays preserve timestamps
B open [--panel]                 # open the Board once: opens the live sideby Panel at /runs/<id> on the loopback port SIDEBY_PANEL_PORT (default 17420) only when local sideby supports it (/api/health app=="sideby" + HEAD 200 text/html), else falls back to static HTML and explicitly states live vs static; exit 3 = not opened
B show --line                    # the Run state line for the top of a reply; never writes files
B show --compact-pointer         # <=3-line post-compaction recovery pointer (~60 tokens); read-only
B show --all                     # every active Run on this machine
B close [--force]                # archive; leaves the final report at the Board path; refuses while Steps are unfinished, a Wait runs, or an Ask is open
B reopen --id <run_id>           # restore an archived Run back to runs/, rewriting paths, registry, session-index and Board HTML (also accepts --run <archive_dir_or_run_id>)
```

Roles: `write`, `review`, `research`, `draft`. Lane states in the ledger: `queued`, `working`, `needs-you`, `done`, `failed`, `stopped`; `show` and the Board derive one derived state per Lane (§ Lane states). An Ask that relays a Worker's `Question:` names that Lane with `--lane`. Wait states: `running`, `done`, `failed`, `stopped`. Relative `--output` / `--log` paths, given on the command line or in a hand-made ledger, resolve against the Run directory, not the shell's current directory. `show` names the page once it exists; `show --line` never prints a path, so it leads a reply as is (`show --json` carries the path as `board`).

`init`, `lane add`, `wait add`, `grant add`, `sync`, and `reopen` publish the static Board before the session index (using live `sessions` and `orca` state). Milestone commands also refresh it: `step add/set`, `lane set` with `--state`, `--note`, `--title`, `--round`, `--result(-file)`, `--summary(-file)`, `--evidence`, `--files`, `--commits`, or `--cost`, `wait set` with `--state`, `--stage`, `--note`, `--title`, or `--log`, `decision add`, `artifact add`, `commit add`, `ask add/answer`, and `close`. Explicit `open` refreshes before opening, and `watch` auto-refreshes the Board HTML on each tick (when the Run is active and derived content changes) without mutating `run.json`. `show` never writes, including the deprecated compatibility flag `--html`. Other ledger commands save the ledger and rebuild the index; they recreate a missing Board before publishing. Unchanged content leaves the file untouched, using its fingerprint. `--after` lists Lane or Wait ids; the Board shows the ones not yet `done` as "等：…".

`STOP` prevents `lane add` and the next Board update shows what is still running. The Coordinator must [stop the work](quick-card.md#rules-for-every-reply-while-a-run-is-open). The marker does not kill a process or cancel a pipeline.

## Lane states

`show`, `watch` and the Board derive one state per Lane, from what `dispatch_board.py` reads: the ledger, open Asks, the sideby session status, the stream's end, Orca liveness and the report's `OUTCOME:` line (`task-spec.md` Return). Read the table top-down; the first matching row wins.

| #   | State (label)                                        | Condition                                                                                                                                                                                                                                                                                            | Coordinator's next move                                                                                                                                                                                                       |
| --- | ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | `done` / `failed` / `stopped` (完成 / 失败 / 已停止) | The ledger says so (`lane set --state`)                                                                                                                                                                                                                                                              | none                                                                                                                                                                                                                          |
| 2   | `needs-you` (等你回答)                               | An open Ask for this Lane (`ask add --lane`); or the ledger or the sideby session says `needs-you`; or the report says `OUTCOME: blocked` and no Ask for this Lane was answered since its round began                                                                                                | relay the `Question:` as an Ask; wait for the answer                                                                                                                                                                          |
| 3   | `attention` (待主控 AI 处理)                         | The stream ended in an error; or the Orca window exited; or the report says `OUTCOME: failed`, `handback`, or `blocked` after its Ask was answered                                                                                                                                                   | read the summary; fix, rewrite the spec, or resume with the answer                                                                                                                                                            |
| 4   | `finished` (待主控 AI 汇总)                          | The stream ended; or the report says `OUTCOME: succeeded`                                                                                                                                                                                                                                            | read the summary, integrate, `lane set --state done`                                                                                                                                                                          |
| 5   | `queued` (排队)                                      | The ledger says `queued`; or a Lane or Wait in its `--after` is not `done`                                                                                                                                                                                                                           | start it once what it waits on is done                                                                                                                                                                                        |
| 6   | `stale` (久无动静)                                   | No usable sideby status (none or `unknown`) and nothing new for 5 minutes (`STALE_SECONDS`; stream, else Orca, else ledger time); or sideby still reports the session (`busy`, `idle`) and its output stream has been quiet for 20 minutes (`SESSION_STALE_SECONDS`, `init --session-stale-seconds`) | read its log before waiting longer; a Worker held by a foreground process that never exits (a dev or preview server, a watch mode) stays `busy`: stop that process by pid, and the Worker's command returns and it carries on |
| 7   | `working` (进行中)                                   | Everything else                                                                                                                                                                                                                                                                                      | keep a `watch --timeout 600` running                                                                                                                                                                                          |

- A `busy` session means the Worker runs now, so the readings from an ended turn (the report's `OUTCOME:`, a stream end, an exited Orca window) do not count; an open Ask or a ledger `needs-you` still does.
- `handback` sits in row 3, not row 2: the spec sends it to the Coordinator, which rewrites the spec or starts a new Lane, and asks the user only when that needs a decision.
- `watch` wakes on rows 2, 3, 4 and 6. The Board shows row 6 as 进行中: silence is live state, which belongs to `show` and the Panel.
- The Board's 需要你吗 tile counts open Asks plus `needs-you` Lanes with no open Ask of their own, so a Worker's question recorded with `ask add --lane` counts once.

## What the Coordinator reads

See [quick-card](quick-card.md) for status and [context-budget](context-budget.md) for recovery. The `show --line` task count includes queued and pending Lanes. Explain which are waiting. For a specific detail filter `show --json` locally to the needed fields. The full JSON contains results. It omits the raw `run` field. Activity ages use file modification times, so on copied or restored ledgers treat those ages as unknown.

## Rules the Board enforces or exposes

- It rejects overlapping active writers with `--owns` and a review in the reviewed writer's recorded session. A shared pool only raises a warning. See [ownership and integration](task-spec.md#integration) for the required fields and the separate `check-owns` step.
- It refuses round 4. For a stream-based round the previous result moves to history and a new stream is required. Follow [launch](launch.md#fix-rounds-and-resumes). Eligible billing and context limits are in [Spend](accounts.md#spend) and [context-budget](context-budget.md).
- Dependencies are displayed. The Coordinator must enforce start order, cancellation, delivery receipts, actual integration and authorization. A successful ledger command alone does not establish any of these.

## Worker event streams

For these streaming Workers write stdout to `<run dir>/<lane>.jsonl` and register `--output`. For other CLIs use the [launch guidance](launch.md#headless-launch-shapes).

| Product     | Flags                                          | What the Board reads                                                                                                                                                                                                           |
| ----------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Claude Code | `-p ... --output-format stream-json --verbose` | `assistant` tool_use / text; `Task`/`Agent` tool_use as Subagents; `result` (cost, `is_error`)                                                                                                                                 |
| Codex       | `exec --json -o <final.md>`                    | `item.*` with `command_execution`, `agent_message`, `file_change`; `turn.completed` / `turn.failed`. An item of type `error` is a warning, not a failure. Older versions used `item_type` / `assistant_message`; both are read |
| Grok Build  | `--output-format streaming-json`               | `tool_call` (`toolName`, `rawInput`), `text` deltas, `spawn_subagent`, `end` (`stopReason`)                                                                                                                                    |

Shapes verified on 2026-10-19 with Claude Code 2.1.301, codex-cli 0.163.0 and Grok Build; re-check after a CLI upgrade if activity shows `-`.

## Orca mode

Use it whenever `orca status --json` reports `result.runtime.reachable: true`: eligible write Lanes become visible sessions nested under the Coordinator’s worktree so the user can watch or type into them. Verified with Orca CLI 1.4.287 and sideby (2026-12-02/03); read the commands' `--help` before the first use, it wins over this page.

Which Lanes are visible:

| Lane                                            | Where it runs                                                                                                                                                                                  |
| ----------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Subscription write Lane on Claude               | Visible Orca session (steps below)                                                                                                                                                             |
| Subscription write Lane on Codex                | Headless by default: Codex stops at a hooks review prompt in every new worktree until a person answers it. Visible only when the user says they are at the computer to answer it               |
| Write Lane on Grok                              | Headless: started through sideby in an Orca terminal, Grok stopped at its sign-in screen                                                                                                       |
| Reviewer (`agentic-review-handoff`), researcher | Headless and read-only, as now: a review is worth having because it does not share the writer's or the user's context; the user takes issue with a finding by telling the Coordinator (an Ask) |
| API-billed Lane (regardless of budget)          | Headless: a visible session writes no `.jsonl`, so the ledger cannot read its cost or its context size                                                                                         |

Other products stay headless subject to [launch](launch.md). A visible session starts with the user's own default permission mode (`permissions.defaultMode` in their settings). With `bypassPermissions` it asks nothing. Name that mode in the dispatch line (e.g. `visible Lanes: bypass from user settings`). A worktree does not isolate permissions. Run `check-owns` before integrating.

Steps, per Run and per Lane (`B` as in § Commands):

1. Once per Run: `orca orchestration run-create --objective "<objective>" --json`, and pass its `run.id` to `B init --orca-run` (without it the ledger cannot read Orca's activity).
2. Register the Lane first, so a failed start is still visible: `B lane add --id <lane> --role write --state queued --account <ref> --pool <pool> --owns <globs> --billing subscription`. Choose via [accounts](accounts.md#spend).
3. Create the Lane's worktree nested under the Coordinator's: `orca worktree create --repo path:<repo> --name lane-<lane id>-<slug> --parent-worktree path:<coordinator worktree> --json` → `.result.worktree.path`, and in the same command `orca worktree set --worktree path:<path> --display-name "<lane title>" --json` (the title says what the Lane does, in the user's language, not the slug; the worktree-guard hook denies a create without it), then `B lane set --id <lane> --worktree <path> --branch <branch>`. Add `--base-branch <branch>` for a Lane that builds on another Lane's commits and `--setup skip` when the repository's setup hook is not needed. The display name is what the user sees in the sidebar: the terminal title is overwritten by sideby with `[<account> · <session label> · <id>]`, so do not rename the terminal.
4. Start the agent in the worktree's own first terminal, never in one made by `orca terminal create --command` (2 of 3 such tabs became orphaned background handles): `H=$(orca terminal list --worktree path:<path> --json | jq -r '.result.terminals[0].handle')`, `orca terminal send --terminal "$H" --enter --text '<the probe command for the account, e.g. sideby run claude:003 -->' --json`, then `orca terminal wait --terminal "$H" --for tui-idle --timeout-ms 90000 --json`.
5. Hand it the task spec (written from `task-spec.md`, including its § The user may type into this session): `orca orchestration worker-start --run <orca run> --terminal "$H" --spec-file <spec> --task-title "<lane id> <short title>" --keep-open --json` (`--keep-open`: a finished Worker is otherwise released on its own, and step 9 keeps it), then `B lane set --id <lane> --state working --dispatch <dispatchId>`. A start that exits 1 (`failed` or `outcome_unknown`): `B lane set --id <lane> --state failed --note <failedStage>`. A start that succeeds but is followed by an `escalation` from `check` (the agent shows a prompt only a person can answer, such as a sign-in or hooks review screen): relay it to the user as an Ask naming the worktree.
6. Wait in the background: `orca orchestration check --run <orca run> --wait --types "worker_done,status,escalation,question" --timeout-ms 600000 --json` (10 minutes, so rule 9 can fire; no `--ack` is needed on Orca 1.4.287). Run a `B watch --timeout 600` beside it only while headless Lanes are open too. The user may type into a Worker's tab; you learn of it two ways (2026-12-03 trial): the summary's `User input:` line, which is the reliable one (a Worker told mid-task applied the input and reported it there, but sent no live message), and a `status` message with subject `User input`, which a Worker sent when typed to after it had finished. Record each with `B decision add` and check whether it changes what the Lane may edit or what integration expects.
7. Talk to a Worker: answer its `question` with `orca orchestration reply --id <message id> --body "<answer>"` after recording it as an Ask; send a fix round or other new instruction with `orca orchestration send --to dispatch:<id> --subject "<subject>" --body-file <file>`, after `B lane set --id <lane> --round <n> --note "<reason>"` for a new round. A finished Worker takes it as new work in the same tab and reports the result as a `status` message carrying its rewritten summary (`task-spec.md` § The user may type into this session), not as a second `worker_done`: treat it as the result of the round you already opened when you sent the instruction; only when the user typed the new work into the tab themselves, record that round now within the same three-round limit (`B lane set --id <lane> --round <n> --note "<reason>"`). Rerun step 9's checks before integrating it.
8. A Worker that hit its quota may be moved to another account in the same terminal by sideby's Auto Handoff; the ledger's account and session then go stale. Re-check `sideby sessions --json` using the handoff identity and Lane worktree. A folder alone is not proof. Verify restrictions, quota and billing again. Update `B lane set --id <lane> --account <ref> --session <id>` with the current pool and billing.
9. After an accepted `worker_done` follow [integration](task-spec.md#integration), including `B check-owns --id <lane>` with `--base <lane base>` for committed work. After integration and checks use `B lane set --id <lane> --state done`. Keep the tab and worktree until the Run closes. Before removal rerun `check-owns` and confirm the Coordinator's checkout contains the Lane's changes. Then run `orca orchestration worker-release --dispatch <id>` and `worktree-flow abandon <path> --include-dirty --yes` (preview without `--yes` first). The latter archives the branch and uncommitted files under `refs/archive/abandoned/` and refuses removal while the worktree is in use. Verify `worker-list --run <orca run> --terminal-state reclaimable --json` lists none at the end.

Retrying a failed Dispatch: `orca orchestration worker-start --retry-of <dispatch id> --task <task id> ...` mints a new Dispatch and fences out a late report from the old one; register it as the next round.

## Without Orca, or without background waits

Use [headless launch](launch.md) and [quick-card rules 8–9](quick-card.md#rules-for-every-reply-while-a-run-is-open). The host's background mechanism may be `run_in_background` or Monitor. Existing pending events do not wake a new watch.

## Handoff

A sideby handoff brief includes the Coordinator Session Reference from `sideby sessions copy <coordinator-session-id> --as reference --json` when available. Append `Run directory: <run dir>` to that reference so the receiving Coordinator can find the ledger. If unavailable, name the Coordinator account and session id explicitly. The brief names the Run directory and, in Orca mode, the Orca run id. The next Coordinator sets `AGENT_DISPATCH_RUN` (and `orca orchestration run-use <id>`) and continues the same Run; it does not start a new one. Its first ledger command is `run set --account <its account> --coordinator-session <its session id>`, so the ledger, the Board and the session index name who coordinates now.

Then it recovers the Lanes before dispatching anything new:

1. Run `show` and, when available, `sideby sessions --json`. For each Lane in row 6 or 7 of § Lane states (`stale`, `working`), check whether its session is still `busy` and whether its output stream has ended. If a session lookup fails, verify liveness through Orca or the tracked process before assuming it is gone.
2. A Lane whose Worker is gone (no live session, stream not ended) is resumed as a new round (`lane set --round N --output <new stream>`, resume shapes in `launch.md`), and the message starts with this recovery note: "The Coordinator changed while you worked. Check the worktree, `git log` and the state of each Wait before you continue; do not repeat a deploy, publish or external send that already happened. Finish the original spec and report as it says." At round 3 apply [the take-back and escalation limits](../SKILL.md#dispatching-workers). Never open round 4.
3. Lanes in rows 1 and 2 (ended, or waiting on a person) stay as they are; rows 3 and 4 are handled as usual. Recheck row 5 dependencies before starting queued work.

## sideby sessions, messages and the session index

`sideby sessions --json` must exit 0 with `schemaVersion: 1`, a valid `sessions` array and `problems` array; each command looks it up at most once, with a 10-second timeout. Missing commands, timeouts and malformed responses fall back to stream/Orca behavior. A matched session supplies its Label and status for `show`; `needs-you` means "等你回答". `idle` plus a successful ended stream reads "待主控 AI 汇总"; it does not mark integration done or unblock dependencies. `busy` overrides an old ended stream. The 5-minute silence warning (`STALE_SECONDS`) applies only without a usable session status; while sideby reports the session, only an output stream quiet for `--session-stale-seconds` (default 1200) counts as silence.

Register `lane add/set --session <id>`; `show` can derive a session id from the current stream but never persists it. A ledger save can learn stream ids. Session ids are the join key; never match a Worker by account alone. A visible Orca Lane has the folder `lane-<lane id>-<slug>` and its display name as the card title; sideby sets its terminal title to `[<account> · <session label> · <id>]`. Do not rename the terminal or reset the Session Label.

For Worker questions, delivery receipts and follow-ups use [launch](launch.md#fix-rounds-and-resumes). The user can also send from the Panel. To reach another Run's Coordinator use `sideby send <coordinator_session> "<text>" --json` with the verified Coordinator Session Reference from the handoff. Claude Code's own `ListAgents` / `SendMessage` see only same-account sessions. Sideby follows Auto Handoff. Never select a recipient by folder or repository name. If no session matches, check `sideby sessions --json` and ask for the missing identity.

Record your own session at `init --coordinator-session <id>` (or later `run set --coordinator-session <id>`); without one, `init` tries once to find a non-guessed Live Session whose pid is a process ancestor, never a guess by account.

A ledger save learns stream session ids under the ledger lock, atomically saves `run.json`, and rebuilds `<state>/session-index.json` from all active ledgers, under `<state>/index.lock`, so sideby can show which Run and task a session belongs to:

```json
{
  "schemaVersion": 1,
  "revision": 7,
  "generatedAt": "2026-10-20T08:00:00Z",
  "sessions": {
    "<session id>": {
      "entries": [
        {
          "run": "<run id>",
          "runTitle": "<objective>",
          "lane": "B9",
          "laneTitle": "B9 卡片",
          "role": "coordinator|write|review|research|draft|worker|subagent",
          "board": "<board path>",
          "url": "file://<board path>#lane-B9"
        }
      ]
    }
  }
}
```

The portable contract fixture is [session-index.json](../fixtures/session-index.json); `<board>` and `<url>` are replaced by the consumer's state location. Both projects can use it without sharing a runtime library.

The Coordinator's own entry has `lane: null`. A session serving several Runs has several entries. `revision` rises only when the content changes; closed Runs drop out on the next rebuild. No token or server address is in it. Rebuilding removes the legacy `<state>/sessions.json` only after successful publication (or when the current index already matches). Ledger and index writes are individually atomic, not a cross-file transaction.

## Results and decisions

Record milestones before starting, then update them as they progress (`queued`, `working`, `done`, `blocked`). Record decisions, artifacts and actual commits when they happen, rather than reconstructing them at the end. These are optional additive ledger arrays (`steps`, `decisions`, `artifacts`, `commits`); old ledgers need no migration.

Each Lane card shows one plain sentence under “做出了什么” (the first sentence of the summary) and, when a full report exists, a visible 「查看完整报告」 link. `--summary` / `--summary-file` store the Worker's short summary; the card's 详情 shows at most 12 lines of it. `--result` / `--result-file` store the full report; files are read at once and stored, so they survive cleanup. Each pair is mutually exclusive. Without a summary, the opening of the report up to its first heading or table stands in (old ledgers need no migration). Without an explicit result, a Claude stream-json final `result` string or a plain-text Codex `-o` file registered as `--output` supplies the report (plain-file reads capped at 64 KiB). If `--output` is a Codex event stream, register its separate `-o` file with `--result-file`; the Board does not guess filenames.

The full report opens as its own page, `<run-id>.<lane>.report.html` beside the Board, rewritten only when the report changes. Summaries and reports render as Markdown (tables, headings, lists, code, links) with markdown-it 15.0.3, vendored in `scripts/vendor/` and inlined, so no network is used. Raw HTML is never rendered (`html: false`), links and images allow only `http`, `https`, `mailto` and relative URLs, and the output passes a tag and attribute allow-list; anything rejected is shown as escaped plain text, which is also what a page without JavaScript shows. All other ledger text is escaped plain text.

`--evidence` and `--commits` accept multiline text; `--files` accepts comma-separated paths; `--cost` records dollars, otherwise the stream cost is shown. When files are omitted and the worktree exists, `git status --short` supplies current staged, unstaged and untracked paths; it cannot reconstruct files from already committed rounds, so record those with `--files`. Each `lane set --round N --note ...` appends a timestamped history entry and also updates the current note. Raising `--round` files the previous round (its summary, result, stream, session, cost and tokens) into history as "第 N 轮结果" and resets the Lane to `working`; a Lane with an event stream must name a new `--output` for the new round. Costs add up across rounds on different sessions; a Claude resume on the same session reports a cumulative cost, so it is not added twice. Codex streams carry tokens, not dollars: the card's technical details show them, and the session id comes from `thread.started`. `show` names any `*.jsonl` in the Run directory that no Lane registered, and warns when the Run has Lanes but no milestones. Finished Lanes start collapsed with their first result line visible.

Artifacts belong to a registered Lane. Raster images appear as thumbnails linking to their full size; other files are links. URLs are encoded relative to the actual Board file, and missing files are marked "（文件已被移走或删除）". `commit add` records an existing commit; it does not run Git commit.

## The report page

The static report uses the 880 px single-column layout: three summary tiles (需要你吗 / 在做 / 时间 · 花费, each with a short value and one clamped secondary line whose full text is in its title), milestones, active work, produced results, decisions and collapsed ended work. No task-count percentage is shown; empty technical and result fields are omitted. Each Lane has one full-width 详情 row control (chevron, label, 44 px target, hover and focus states) containing the summary, facts and technical fields. Ask evidence starts at two lines and expands through a native disclosure. Costs include only reported values and state coverage; unknown costs are never zero.

Times are shown, never counted: the header says "MM-DD HH:MM 更新", the time its content last changed; running Lanes say "开始于 MM-DD HH:MM", ended ones "用时 N 分钟" (from `ended_at`; old records use `updated_at`). Silence flags are live state, so they appear in `show` and the Panel, not on the report. When `sideby` is on PATH, one line under the title says "看谁在做什么、给某个 AI 发消息：打开 sideby 面板的「会话」页"; the page carries no Panel URL or token.

The page has two copy buttons at most: 复制推荐答复 on each open Ask (copies "A1：按推荐办") and 复制本次进度给 AI in the footer (objective, milestones, Lane result summaries, open Asks, decisions and the ledger's data time; no credentials, URLs or raw commands). Clipboard failure reveals selectable text. Its scripts are the inlined Markdown renderer, the copy handler, and one browser reload of this same file every 5 s. That reload does not fetch, open a socket, or send the page into the coordinator's conversation. There is no meta refresh. Before each reload, and when the viewer leaves for a report, the page saves which disclosures are open, edited form values, focus and scroll in `sessionStorage` per Board file, and restores them after loading; it skips a reload while a field has focus or text is selected. Only elements with an `id` are kept, so every `<details>` or input added to the page needs a stable `id`. Links, including report links, artifacts and Markdown links, open in the same tab: Orca's browser refuses popups, and each report page links back to the Board.

A card's one sentence skips the report's `OUTCOME:` line; when that line is all there is, it reads 已完成, 没做完, 卡住了，等你决定 or 超出范围，交回给主控. Commits show the repository's folder name and hash; the full path is the tooltip.

## Verification

With `S=<this skill>/scripts`, run `python3 -m unittest discover -s $S -p 'test_*.py'` and `for t in $S/test_*.js; do node $t; done`. For per-file TAP diagnostics use `node --test <file>` from `scripts/`. All subprocess runners are fake, and every test class extends `scripts/isolated_case.py`, which points `AGENT_DISPATCH_STATE_DIR`, `HOME` and `XDG_STATE_HOME` at a temp dir and fails a test that resolves the state dir inside the real home. They cover the Lane state table row by row with its precedence, initial publication and milestone updates, that unchanged content writes nothing, that no server or socket code is left, that the page never fetches and opens no popup, that open sections, typed text and scroll survive the reload, the session index rebuild, copies, timing and escaped old ledgers. These checks do not replace a browser look at the page. UNVERIFIED by them: real sideby discovery and send, and model behavior on the eval cases.
