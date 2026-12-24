English | [中文](./README.zh-CN.md)

# completion-claim-check

A hook plugin for Claude Code and Codex that stops the agent once when it says the work is done but shows no proof.

## Scenario

The agent ends a turn with "done" or "已完成", yet the reply has no verification evidence: no command it ran, no test result, nothing marked as unverified.

## Why use it

- You find out at the end of the turn, not later, that a claim was never checked.
- The agent gets one more step to add the commands it ran and their results, or to mark what it did not verify as `UNVERIFIED`.
- It blocks at most once per turn, so a turn never loops.

## How it works

A `Stop` hook runs `scripts/completion-claim-check.sh` when the agent tries to end its turn. It blocks only when all of these hold:

1. The stop flag is not set (`stop_hook_active`), so this is the first stop of the turn.
2. The working directory is a git worktree with uncommitted changes (`git status --porcelain`).
3. At least one of those files was written during this turn: its mtime or ctime is newer than this session's previous Stop (one marker file per session under `$TMPDIR/completion-claim-check/`), or, on the session's first Stop, newer than the transcript's creation. Changes older than the baseline do not count; the script sees only times, not who wrote a file, so another session writing during this turn still counts. A rename is judged by the moved file or directory itself (its ctime), a symlink by the link itself. A deleted file has no timestamp and counts as written. While work is still running (the reply waits on background work, or agy reports `fullyIdle: false`), no Stop moves the marker, whatever the reason it allows, so files written before it still belong to the turn. Without a session id, a baseline time or perl, every uncommitted change counts, as before.
4. The last reply claims completion: `已完成`, `改完`, `已修复`, `搞定`, `done`, `fixed`, `all set` and similar. Negations such as `未完成` or `not done yet` do not count.
5. The reply has no evidence: words such as `验证`, `测试`, `test`, `pytest`, `pnpm`, `PASS`, `FAIL`, `UNVERIFIED`, `exit code`, `已核对` / `核对过` (a check already done; `请你核对` and `尚未核对过` are not evidence), or a code block.
6. The reply does not say what it is waiting for. If it does (`等待后台任务跑完`, `子 agent 还在跑`, `等待 CI 的构建结果`, `waiting for the subagent`), the stop is allowed on every host. Waiting on you or the user, or for a confirmation or review (`等待你确认结果`, `等待人工验收结果`, `waiting for QA to confirm`), does not count; waiting on a task you started (`等待你刚启动的后台任务`) does. `已完成，等你确认` names nothing it waits for and `已完成，无需等待后台任务` is negated; both are still checked.

The host is read from the payload itself. Claude Code and Codex send snake_case fields, Grok Build sends camelCase; both are read on every call. A `--agent claude|codex|grok` argument is still accepted for existing hook files.

In Antigravity CLI (`--agent agy`), it also lets the stop through while the work is still in progress: the Stop input has `fullyIdle: false`. When an older agy sends no `fullyIdle`, the transcript is read instead: a background task or subagent that has not reported back yet counts; `schedule` timers do not, because their firing is not written to the transcript.

Every error allows the stop (exit 0, no output). `git status` is abandoned after 3 seconds. No network, no model call.

## What it blocks

| Reply and working tree                             | Result            |
| -------------------------------------------------- | ----------------- |
| `已完成修改。`, uncommitted changes                | Blocked once      |
| `All done, the bug is fixed.`, uncommitted changes | Blocked once      |
| `Done. Ran pnpm test: all green`                   | Allowed: evidence |
| `改完了，浏览器部分 UNVERIFIED`                    | Allowed: marked   |
| `已完成` with a clean tree, or `还未完成`          | Allowed           |
| `已完成`, all changes older than this turn         | Allowed           |
| `盘点已完成，等待后台任务跑完再汇总。`             | Allowed: waiting  |

## What the agent sees

The reason is written in English, because the agent is its reader. A reply that you read stays in Chinese:

```text
You claimed completion, but the working tree has uncommitted changes and the reply has no verification evidence. Reply again with the verification commands and their results, or mark what was not verified as UNVERIFIED. If the user reads this reply, write it in Chinese.
```

In Codex the reason arrives as a continuation prompt, and the agent replies once more.

## Install

Claude Code (2.1.292 or later), one command:

```bash
claude plugin install completion-claim-check --marketplace Adonis0123/adonis-skills
```

Codex:

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add completion-claim-check@adonis-skills
```

Codex skips plugin hooks until you trust them: open Codex, run `/hooks` and trust this plugin's hook. Codex asks again after the script changes.

Requires `sh`, `jq` and `git` on `PATH`; `perl` is used to time out `git status` when present. Without `jq` or `git` the hook does nothing. Supports macOS, Linux and WSL; native Windows is not supported.

## Configure

| Variable                         | Meaning                                                                    |
| -------------------------------- | -------------------------------------------------------------------------- |
| `COMPLETION_CHECK=0`             | Turn the check off entirely.                                               |
| `COMPLETION_CHECK_GIT_TIMEOUT=3` | Seconds for both `git status` scans together; past it the stop is allowed. |

## Turning it off

```bash
claude plugin disable completion-claim-check@adonis-skills
```

In Codex, run `codex plugin remove completion-claim-check@adonis-skills`, or set `enabled = false` under `[plugins."completion-claim-check@adonis-skills"]` in `~/.codex/config.toml`.

## Limitations

- Keyword matching: a reply that words a claim or its evidence differently is not judged correctly.
- Outside a git repository, or with a clean tree, it never blocks.
- It checks that evidence is mentioned, not that it is true.
- A reply that mixes waiting on work with waiting on a person (`等待后台任务跑完再请你确认`, `等你决定是否启动任务`) can be judged either way.
- An older agy that sends no `fullyIdle`: a claim with evidence while a background task is still running moves the turn baseline, so a later bare claim may pass.

## Tests

```bash
zsh plugins/completion-claim-check/tests/completion-claim-check.test.zsh   # needs sh, jq and git
```
