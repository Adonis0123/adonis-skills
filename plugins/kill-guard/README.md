English | [中文](./README.zh-CN.md)

# kill-guard

A hook plugin for Claude Code and Codex (Grok Build, Antigravity and Cursor through a hook file) that denies shell commands which stop processes by name, pattern or port, and points the agent to stopping the process it started, by pid.

## Scenario

You run several projects, worktrees or agent sessions side by side, each with its own dev server. An agent that wants to restart its own server runs `pkill -f "next dev"` or `lsof -ti :3000 | xargs kill`. The first stops every Next.js dev server on the machine. The second also stops the browser that has the page open.

## Why use it

- Stopping by pid still runs, so an agent can stop what it started.
- When a stop by name is denied, the reason names the stop tool of each host (Claude Code `TaskStop`, Grok `kill_command_or_subagent`, Codex `write_stdin` with Ctrl-C) and the pid-file pattern. When a stop by port is denied, it gives the listener-only command and the cwd check.
- Port-based stops are allowed only for the listener (`-sTCP:LISTEN`), which leaves browsers and other clients alone.

It guards against accidents only. It is not a sandbox: `eval` of a variable, a script in another language, and anything else it cannot read statically still run.

## Why we built it

Agents reach for `pkill -f <name>` first, and the pattern matches far more than they mean. Public reports include a `pkill -f "next-server"` that stopped a sibling project's dev server ([anthropics/claude-code#90070](https://github.com/anthropics/claude-code/issues/90070)) and a kill by image name that ended a 20-minute training run ([#34754](https://github.com/anthropics/claude-code/issues/34754)). A pattern can also match the agent's own shell. A rule in an instructions file reduced this on one host but not on others; a deny with a pointer applies to all of them.

[destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard) has a similar opt-in process pack. This plugin follows the same split (pattern kills denied, recorded pids allowed), uses the shell parser the other guards in this repository share, and answers each host in its own format.

## How it works

A `PreToolUse` hook on the `Bash` tool runs `scripts/kill-guard.py` before every shell command. In Cursor it runs as a `beforeShellExecution` hook. The script tells the hosts apart by their input and answers in each one's format. The script parses the command the way a shell would and checks each part:

- `;` `&&` `||` `|` `&` and newlines split commands; `$(...)`, backticks, unquoted heredoc bodies and the string given to `bash -c` / `sh -c` / `zsh -c` / `eval` are checked too.
- Env assignments and wrappers (`sudo`, `env`, `nohup`, `timeout`, `xargs`) are skipped.
- For `kill`, it follows where the pids come from: a `$(...)` argument, a pipe into `xargs kill`, or a variable set earlier in the same command (`P=$(pgrep ...)`, `for p in $(pgrep ...)`).
- Text that is not run (`grep`, `echo`, a commit message, a quoted heredoc) passes.

Every error, missing field or other tool allows the call (exit 0, no output). Standard library only, no network, no model call.

## What it blocks

| Command                                                           | Result                                    |
| ----------------------------------------------------------------- | ----------------------------------------- |
| `pkill -f "next dev"`, `pkill -x node`, `killall node`            | Denied: stop by pid                       |
| `kill $(pgrep -f vite)`, `ps aux \| grep vite \| … \| xargs kill` | Denied: stop by pid                       |
| `lsof -ti :3000 \| xargs kill`, `kill $(lsof -ti tcp:3000)`       | Denied: add `-sTCP:LISTEN`, check the cwd |
| `fuser -k 3000/tcp`, `npx kill-port 3000`                         | Denied: add `-sTCP:LISTEN`, check the cwd |
| `kill -9 -1`                                                      | Denied: signals every process             |
| `kill 1234`, `kill $!`, `kill %1`, `kill $(cat app.pid)`          | Allowed                                   |
| `pkill -P 1234`, `pkill -F app.pid`, `kill -0 $P`                 | Allowed                                   |
| `kill $(lsof -tiTCP:3000 -sTCP:LISTEN)`                           | Allowed: the listener only                |
| `pgrep -fl vite`, `lsof -iTCP:3000`, `killall Dock`               | Allowed                                   |

`killall` passes only for macOS UI processes that the system restarts on its own (`Dock`, `SystemUIServer`, `Finder`, `ControlCenter`, `cfprefsd`), and for `killall -l`, which only lists signal names. `ps -o ppid= -p <pid>` counts as a lookup of a known pid, not a search by name.

## What the agent sees

Every reason opens with `[kill-guard] ` and is written in English, because the agent is its reader. Cursor also shows you a message of its own (`user_message`); that one is in Chinese. For `pkill -f vite`:

```text
[kill-guard] `pkill -f vite` stops processes by matching a process name or command line, so it can also stop other projects, other agent sessions and even your own shell. Stop it by pid: record the pid when you start a service (with the host's background task, or `cmd > <log> 2>&1 & echo $! > <pidfile>`), and stop it with the host's stop tool (Claude Code: TaskStop; Codex: send Ctrl-C to that session with write_stdin; Grok: kill_command_or_subagent; Cursor: the PID its background command returned; agy: a pidfile) or `kill $(cat <pidfile>)`. If you do not know the pid, first run `pgrep -fl <name>` on its own to list candidates, confirm which one you started this time, then run `kill <pid>` as a separate command.
```

For a port-based stop the reason says to stop only the listener with `kill $(lsof -nP -tiTCP:<port> -sTCP:LISTEN)`, to check its working directory with `lsof -a -p <pid> -d cwd` first, and to pick another port when another project holds it.

## Install

Claude Code (2.1.292 or later), one command:

```bash
claude plugin install kill-guard --marketplace Adonis0123/adonis-skills
```

Codex:

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add kill-guard@adonis-skills
```

Codex skips plugin hooks until you trust them: open Codex, run `/hooks` and trust kill-guard's hook. Codex asks again after the script changes.

Grok Build and Antigravity (`agy`) have no plugin install; point a hook file at the script in a clone of this repository (replace `<clone>` with its path). Grok, as `~/.grok/hooks/kill-guard.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"<clone>/plugins/kill-guard/scripts/kill-guard.py\"",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

`agy`, as a `kill-guard` group in `~/.gemini/config/hooks.json`:

```json
{
  "kill-guard": {
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"<clone>/plugins/kill-guard/scripts/kill-guard.py\"",
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

Cursor, as an entry under `beforeShellExecution` in `~/.cursor/hooks.json` (keep the entries already there). The Cursor CLI reads the same file; where `cursor-agent` runs Grok Build instead, use the Grok hook file above:

```json
{
  "version": 1,
  "hooks": {
    "beforeShellExecution": [
      {
        "command": "python3 \"<clone>/plugins/kill-guard/scripts/kill-guard.py\"",
        "timeout": 5
      }
    ]
  }
}
```

pi has no hook file. If you run pi, invoke `kill-guard.py` from a custom extension before each `bash` call, passing Claude Code's PreToolUse JSON on stdin.

Requires `python3` on `PATH`. Supports macOS, Linux and WSL; native Windows is not supported.

## Configure

| Variable       | Meaning                                                                                                                           |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `KILL_GUARD=0` | Turn the guard off entirely. Set it in the environment that starts the agent; a prefix on the agent's own command does not count. |

## Turning it off

```bash
claude plugin disable kill-guard@adonis-skills
```

In Codex, run `codex plugin remove kill-guard@adonis-skills`, or set `enabled = false` under `[plugins."kill-guard@adonis-skills"]` in `~/.codex/config.toml`.

## Limitations

- It reads commands statically. These still run:
  - a kill hidden in a variable passed to `eval`, in a script file, or in another language's one-liner;
  - `kill $P` when `P` comes from an earlier command;
  - pids fed through an input redirect (`done < <(pgrep x)`, `<<< "$(pgrep x)"`), an array (`pids=($(pgrep x))`), `xargs … sh -c 'kill …'`, `env -S`, or a runner option that takes a value before the package name (`npx --loglevel silent kill-port`; `npx -y kill-port` is denied);
  - a `ps` listing that adds other selectors to `-p` (`ps -a -p 1234`);
  - a group whose output is piped as a whole (`(lsof -ti :3000 || true) | xargs kill`, `… done | xargs kill`), `xargs` option groups that take a value (`xargs -rn 1 kill`), a lookup inside a default (`${PID:-$(pgrep x)}`, `${PID:-$FOUND}`), and a `trap` action written with `--` or in double quotes.
    None of these shapes appeared in 190,148 commands Claude Code ran on the author's machine.
- A listener-only stop (`kill $(lsof -tiTCP:3000 -sTCP:LISTEN)`) passes even when another worktree owns that port; the reason asks the agent to check the cwd, but the hook cannot. Giving each worktree its own port avoids the clash.
- `killall` of a macOS UI process, or `killall -l`, passes; any other `killall` is denied, including one the user asked for.
- A denied command is not run; the agent has to pick another way.

## Tests

```bash
zsh plugins/kill-guard/tests/kill-guard.test.zsh   # needs python3 and jq
```
