[English](./README.md) | 中文

# kill-guard

一个 Claude Code 和 Codex 用的 hook 插件，Grok Build、Antigravity 和 Cursor 用 hook 文件接入。它拦下按进程名、命令行匹配或端口来停进程的命令，让 agent 改为按 pid 停自己起的进程。

## 遇到的场景

你同时开着几个项目、几个 worktree 或几个 agent 会话，各自跑着 dev 服务。agent 想重启自己的服务时，会顺手敲 `pkill -f "next dev"` 或 `lsof -ti :3000 | xargs kill`。前一条会停掉这台电脑上所有的 Next.js dev 服务。后一条还会停掉正开着这个页面的浏览器。

## 为什么要用

- 按 pid 停照常放行，agent 能停自己起的进程。
- 按名字停被拦时，理由写明各宿主的停止工具：Claude Code 用 `TaskStop`，Grok 用 `kill_command_or_subagent`，Codex 用 `write_stdin` 发 Ctrl-C。也写了 pidfile 的做法。按端口停被拦时，理由给出只停监听者的写法和核对目录的方法。
- 按端口停只放行限定监听者（`-sTCP:LISTEN`）的写法，浏览器等客户端不受影响。

它只防误操作，不是沙箱。`eval` 一个变量，或用别的语言写的脚本，照样会执行。其他读不出来的写法也一样。

## 为什么自己做

agent 最先想到的就是 `pkill -f <名字>`，而这个匹配会命中远比它想的多的进程。公开的事故有两起：

- `pkill -f "next-server"` 停掉了兄弟项目的 dev 服务（[anthropics/claude-code#90070](https://github.com/anthropics/claude-code/issues/90070)）。
- 按镜像名停进程，结束了一个跑了 20 分钟的训练任务（[#34754](https://github.com/anthropics/claude-code/issues/34754)）。

匹配串还可能命中 agent 自己的 shell。规则写在说明文件里，在一个宿主上管住了，在别的宿主上没管住；拦下并给出指引，各宿主都管得住。

[destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard) 有一个默认不开的进程规则包，思路相近：按匹配停进程的拦，记录过的 pid 放行。本插件沿用这个划分，用的是本仓库几个守卫共用的 shell 解析器，并按各宿主的格式回答。

## 怎么做到的

`Bash` 工具的 `PreToolUse` hook 会在每条命令执行前运行 `scripts/kill-guard.py`。在 Cursor 里它是 `beforeShellExecution` hook。脚本按输入认出是哪个宿主，用该宿主的格式回答。脚本按 shell 的规则拆开命令，逐段检查：

- 按 `;` `&&` `||` `|` `&` 和换行拆分命令。
- `$(...)`、反引号、不带引号的 heredoc 正文也会检查。
- 传给 `bash -c` / `sh -c` / `zsh -c` / `eval` 的字符串同样检查。
- 跳过环境变量赋值和包装命令（`sudo`、`env`、`nohup`、`timeout`、`xargs`）。
- 遇到 `kill` 时，追查 pid 从哪来：`$(...)` 参数、管道进 `xargs kill`，或同一条命令前面赋过值的变量（`P=$(pgrep ...)`、`for p in $(pgrep ...)`）。
- 不会执行的文本放行，比如 `grep`、`echo`、提交信息、带引号的 heredoc。

任何异常、缺字段或其他工具都放行（exit 0、无输出）。只用标准库，不联网，不调用模型。

## 会拦什么

| 命令                                                              | 结果                                   |
| ----------------------------------------------------------------- | -------------------------------------- |
| `pkill -f "next dev"`、`pkill -x node`、`killall node`            | 拦下，提示按 pid 停                    |
| `kill $(pgrep -f vite)`、`ps aux \| grep vite \| … \| xargs kill` | 拦下，提示按 pid 停                    |
| `lsof -ti :3000 \| xargs kill`、`kill $(lsof -ti tcp:3000)`       | 拦下，提示加 `-sTCP:LISTEN` 并核对目录 |
| `fuser -k 3000/tcp`、`npx kill-port 3000`                         | 拦下，提示加 `-sTCP:LISTEN` 并核对目录 |
| `kill -9 -1`                                                      | 拦下，它会给所有进程发信号             |
| `kill 1234`、`kill $!`、`kill %1`、`kill $(cat app.pid)`          | 放行                                   |
| `pkill -P 1234`、`pkill -F app.pid`、`kill -0 $P`                 | 放行                                   |
| `kill $(lsof -tiTCP:3000 -sTCP:LISTEN)`                           | 放行，只停监听者                       |
| `pgrep -fl vite`、`lsof -iTCP:3000`、`killall Dock`               | 放行                                   |

`killall` 只放行系统会自动重启的 macOS 界面进程：`Dock`、`SystemUIServer`、`Finder`、`ControlCenter`、`cfprefsd`。只列信号名的 `killall -l` 也放行。`ps -o ppid= -p <pid>` 是查一个已知 pid，不算按名字找。

## 被拦下时 agent 会看到

每条理由都以 `[kill-guard] ` 开头，用英文写，因为读它的是 agent。Cursor 另有一条给用户看的提示（`user_message`），那条是中文。执行 `pkill -f vite` 时：

```text
[kill-guard] `pkill -f vite` stops processes by matching a process name or command line, so it can also stop other projects, other agent sessions and even your own shell. Stop it by pid: record the pid when you start a service (with the host's background task, or `cmd > <log> 2>&1 & echo $! > <pidfile>`), and stop it with the host's stop tool (Claude Code: TaskStop; Codex: send Ctrl-C to that session with write_stdin; Grok: kill_command_or_subagent; Cursor: the PID its background command returned; agy: a pidfile) or `kill $(cat <pidfile>)`. If you do not know the pid, first run `pgrep -fl <name>` on its own to list candidates, confirm which one you started this time, then run `kill <pid>` as a separate command.
```

按端口停被拦时，理由会提示三点：

- 用 `kill $(lsof -nP -tiTCP:<端口> -sTCP:LISTEN)`，只停监听者。
- 停之前用 `lsof -a -p <pid> -d cwd` 核对它的工作目录。
- 端口被别的项目占着，就换一个端口。

## 安装

Claude Code（2.1.292 或更新），一条命令：

```bash
claude plugin install kill-guard --marketplace Adonis0123/adonis-skills
```

Codex：

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add kill-guard@adonis-skills
```

Codex 要先信任插件 hook 才会运行：打开 Codex，运行 `/hooks`，信任 kill-guard 的 hook。脚本改动后 Codex 会再问一次。

Grok Build 和 Antigravity（`agy`）没有插件安装，用 hook 文件指向本仓库克隆里的脚本（把 `<clone>` 换成克隆路径）。Grok 写成 `~/.grok/hooks/kill-guard.json`：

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

`agy` 在 `~/.gemini/config/hooks.json` 里加一个 `kill-guard` 分组：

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

Cursor 在 `~/.cursor/hooks.json` 的 `beforeShellExecution` 下加一项（保留已有的项）。Cursor CLI 读同一个文件；如果你机器上的 `cursor-agent` 实际运行的是 Grok Build，改用上面的 Grok hook 文件：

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

pi 没有 hook 文件。用 pi 的话，在自定义扩展里于每次 `bash` 调用前运行 `kill-guard.py`，从 stdin 传入 Claude Code 格式的 PreToolUse JSON。

需要 `PATH` 上有 `python3`。支持 macOS、Linux 和 WSL，不支持原生 Windows。

## 配置

| 变量           | 含义                                                                       |
| -------------- | -------------------------------------------------------------------------- |
| `KILL_GUARD=0` | 完全关闭。要设在启动 agent 的环境里；写在 agent 自己命令前面的前缀不算数。 |

## 停用

```bash
claude plugin disable kill-guard@adonis-skills
```

Codex 运行 `codex plugin remove kill-guard@adonis-skills`，或在 `~/.codex/config.toml` 的 `[plugins."kill-guard@adonis-skills"]` 下设 `enabled = false`。

## 限制

- 只做静态读取，以下写法照样会执行：
  - 藏在 `eval` 变量、脚本文件或别的语言单行脚本里的停进程命令。
  - `P` 来自前一条命令时的 `kill $P`。
  - 经输入重定向（`done < <(pgrep x)`、`<<< "$(pgrep x)"`）、数组（`pids=($(pgrep x))`）、`xargs … sh -c 'kill …'`、`env -S` 传进来的 pid。
  - 包名前带了需要取值的启动器选项（`npx --loglevel silent kill-port`；`npx -y kill-port` 会被拦）。
  - 在 `-p` 之外还加了别的筛选条件的 `ps`（`ps -a -p 1234`）。
  - 整组输出接管道（`(lsof -ti :3000 || true) | xargs kill`、`… done | xargs kill`）、带取值的 `xargs` 组合选项（`xargs -rn 1 kill`）、默认值里的查询（`${PID:-$(pgrep x)}`、`${PID:-$FOUND}`），以及用 `--` 或双引号写的 `trap` 动作。
    作者本机 Claude Code 跑过的 190,148 条命令里，这些写法一次都没出现过。
- 只停监听者的写法（`kill $(lsof -tiTCP:3000 -sTCP:LISTEN)`）会放行，即使那个端口属于别的 worktree。理由里要求 agent 核对目录，hook 本身做不到。给每个 worktree 分配不同端口可以避免冲突。
- `killall` 只放行 macOS 界面进程和 `killall -l`，其余一律拦下，用户亲自要求的也一样。
- 被拦下的命令不会执行，agent 要换一种做法。

## 测试

```bash
zsh plugins/kill-guard/tests/kill-guard.test.zsh   # 需要 python3 和 jq
```
