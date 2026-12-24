English | [中文](./README.zh-CN.md)

# worktree-guard

A hook plugin for Claude Code and Codex (Grok Build, Antigravity and Cursor through a hook file) that denies raw worktree commands and force branch deletes, and points the agent to the worktree-flow skill instead.

## Scenario

You keep each task in its own git worktree and want to know later which branch each one came from and whether it has landed. An agent that runs `git worktree add` by hand records no base branch, and one that runs `git worktree remove` or `git branch -D` can throw away work that was never merged.

## Why use it

- Every new worktree goes through one tool, so its base and parent branch are always recorded.
- Removal goes through the same tool, which checks for uncommitted, unmerged or ignored files before it deletes anything.
- Read-only and safe commands (`git worktree list`, `git worktree prune`, `git branch -d`) still run.

It guards against accidents only. It is not a sandbox: `eval` of a variable, a script in another language, and anything else it cannot read statically still run.

## Why we built it

Git has no hook that runs before `git worktree add` or `git branch -D`, and agents reach for those commands first. Claude Code also has a built-in `EnterWorktree` tool that creates worktrees in its own location without recording a base. Rules in an instructions file are easy to skip in a long session; a deny with a pointer is not.

The pointer names the worktree-flow skill, published in this repository as [`worktree-flow`](../../skills/worktree-flow). If you use another tool, read the deny reason as "use your team's worktree tool" or turn the plugin off.

## How it works

A `PreToolUse` hook on the `Bash` tool runs `scripts/worktree-guard.py` before every shell command; a second matcher runs it before Claude Code's `EnterWorktree` tool. In Cursor it runs as a `beforeShellExecution` hook. The script tells the hosts apart by their input and answers in each one's format. The script parses the command the way a shell would and checks each part:

- `;` `&&` `||` `|` `&` and newlines split commands; `$(...)`, backticks, unquoted heredoc bodies and the string given to `bash -c` / `sh -c` / `zsh -c` / `eval` are checked too.
- Env assignments and wrappers (`sudo`, `env`, `command`, `xargs`) are skipped, and git's global options (`git -C <dir>`, `-c key=value`, `--git-dir`) are read past.
- Text that is not run (`grep`, `echo`, a commit message, a quoted heredoc) passes.

Every error, missing field or other tool allows the call (exit 0, no output). Standard library only, no network, no model call.

## What it blocks

| Command                                                      | Result                                   |
| ------------------------------------------------------------ | ---------------------------------------- |
| `git worktree add -b feat/x ../x`                            | Denied: points to worktree-flow `new`    |
| `git worktree remove ../x`, `git branch -D feat/x`           | Denied: points to worktree-flow `remove` |
| `orca worktree rm`                                           | Denied: points to worktree-flow `remove` |
| `EnterWorktree` tool (Claude Code)                           | Denied: points to worktree-flow `new`    |
| `git switch main` / `git checkout main` in a linked worktree | Denied: do it in the main worktree       |
| `git worktree list`, `git worktree prune`, `git branch -d`   | Allowed                                  |
| `orca worktree create` without a title                       | Denied: set the card title too           |
| `git worktree move`                                          | Allowed                                  |

Also denied: `git branch -d -f` / `-df` / `--delete --force` in any order, and `orca worktree rm` through `orca-dev`, `orca-ide` or `$ORCA_CLI_COMMAND`. `git branch -f <name> <start>` (moves a branch) is allowed. `orca worktree create` has no title option, so it is allowed only when the same command then runs `orca worktree set --display-name <title>`; otherwise the board card would show the folder name. `git worktree move` is allowed; `EnterWorktree` is denied because it does the same as `git worktree add`.

A linked worktree that checks out the default branch (`main`, `master`, or what `origin/HEAD` names) holds it, and the main worktree can no longer switch back to it. So `git switch main`, `git checkout main`, `switch -C main` and `checkout -B main` are denied when they run in a linked worktree. The folder comes from `git -C <dir>`, a `cd <dir>` earlier in the same command, the payload's cwd (Cursor: `workspace_roots[0]`), or the hook's own cwd. Taking files (`checkout main -- path`), `--detach`, `-c/-b <new> main`, `origin/main`, other branches, and anything in the main worktree are allowed.

## What the agent sees

Every reason opens with `[worktree-guard] ` and is written in English, because the agent is its reader. Cursor also shows you a message of its own (`user_message`); that one is in Chinese. For `git worktree add -b x ../x`:

```text
[worktree-guard] `git worktree add` bypasses the worktree-flow skill, so the base/parent is not recorded or the pre-removal checks are skipped. To create a worktree, use worktree-flow's `new` subcommand. See the worktree-flow skill docs for usage.
```

For removal and force branch deletes the reason points to worktree-flow's `remove` subcommand: a dry run first, `--yes` after the user confirms, and `--delete-branch` to also delete merged branches. A branch without a worktree is deleted with `worktree-flow remove --branch <branch>`, and unmerged work is dropped with `worktree-flow abandon`.

## Install

Claude Code (2.1.292 or later), one command:

```bash
claude plugin install worktree-guard --marketplace Adonis0123/adonis-skills
```

Codex:

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add worktree-guard@adonis-skills
```

Codex skips plugin hooks until you trust them: open Codex, run `/hooks` and trust worktree-guard's hook. Codex asks again after the script changes.

Grok Build and Antigravity (`agy`) have no plugin install; point a hook file at the script in a clone of this repository (replace `<clone>` with its path). Grok, as `~/.grok/hooks/worktree-guard.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"<clone>/plugins/worktree-guard/scripts/worktree-guard.py\"",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

`agy`, as a `worktree-guard` group in `~/.gemini/config/hooks.json`:

```json
{
  "worktree-guard": {
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"<clone>/plugins/worktree-guard/scripts/worktree-guard.py\"",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

Cursor, as an entry under `beforeShellExecution` in `~/.cursor/hooks.json` (keep the entries already there). The Cursor CLI reads the same file (tested with 2026.12.02); where `cursor-agent` runs Grok Build instead, use the Grok hook file above:

```json
{
  "version": 1,
  "hooks": {
    "beforeShellExecution": [
      {
        "command": "python3 \"<clone>/plugins/worktree-guard/scripts/worktree-guard.py\"",
        "timeout": 5
      }
    ]
  }
}
```

pi has no hook file. If you run pi, invoke `worktree-guard.py` from a custom extension before each `bash` call, passing Claude Code's PreToolUse JSON on stdin.

None of these hosts has an `EnterWorktree` tool, so only the shell check applies there.

Requires `python3` on `PATH`. Supports macOS, Linux and WSL; native Windows is not supported.

## Configure

| Variable           | Meaning                                                                                                                           |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| `WORKTREE_GUARD=0` | Turn the guard off entirely. Set it in the environment that starts the agent; a prefix on the agent's own command does not count. |

## Turning it off

```bash
claude plugin disable worktree-guard@adonis-skills
```

In Codex, run `codex plugin remove worktree-guard@adonis-skills`, or set `enabled = false` under `[plugins."worktree-guard@adonis-skills"]` in `~/.codex/config.toml`.

## Limitations

- It reads commands statically. A command hidden in a variable passed to `eval`, or in another language's one-liner, still runs.
- It checks only the shell tool and `EnterWorktree`. Worktrees created by an editor or a desktop app are not covered.
- A denied command is not run; the agent has to pick another way.

## Tests

```bash
zsh plugins/worktree-guard/tests/worktree-guard.test.zsh   # needs python3 and jq
```
