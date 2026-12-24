[English](./README.md) | 中文

# worktree-guard

一个 Claude Code 和 Codex 用的 hook 插件，Grok Build、Antigravity 和 Cursor 用 hook 文件接入。它拦下直接操作 worktree 的命令和强制删分支，让 agent 改用 worktree-flow 技能。

## 遇到的场景

每个任务放进单独的 git worktree，事后想知道它从哪个分支切出、合进去没有。agent 手敲 `git worktree add` 不会记下 base 分支。手敲 `git worktree remove` 或 `git branch -D`，可能丢掉没合入的改动。

## 为什么要用

- 新建 worktree 都走同一个工具，base 和 parent 分支一定会记下。
- 删除也走这个工具，删前会查未提交、未合入和被忽略的文件。
- 只读和安全的命令照常放行：`git worktree list`、`git worktree prune`、`git branch -d`。

它只防误操作，不是沙箱。`eval` 一个变量，或用别的语言写的脚本，照样会执行。其他读不出来的写法也一样。

## 为什么自己做

git 没有在 `git worktree add` 或 `git branch -D` 之前触发的 hook，agent 又最先想到这些命令。Claude Code 还自带 `EnterWorktree` 工具，会在自己的目录建 worktree，也不记 base。规则写在说明文件里，长会话中容易被跳过；拦下并给出指引就跳不过去。

拒绝理由里的 worktree-flow 是本仓库公开的 [`worktree-flow`](../../skills/worktree-flow) 技能。你用别的工具的话，就把理由理解成“改用团队的 worktree 工具”，或者停用本插件。

## 怎么做到的

`Bash` 工具的 `PreToolUse` hook 会在每条命令执行前运行 `scripts/worktree-guard.py`；另一个 matcher 在 Claude Code 的 `EnterWorktree` 工具前运行它。在 Cursor 里它是 `beforeShellExecution` hook。脚本按输入认出是哪个宿主，用该宿主的格式回答。脚本按 shell 的规则拆开命令，逐段检查：

- 按 `;` `&&` `||` `|` `&` 和换行拆分命令。
- `$(...)`、反引号、不带引号的 heredoc 正文也会检查。
- 传给 `bash -c` / `sh -c` / `zsh -c` / `eval` 的字符串同样检查。
- 跳过环境变量赋值和包装命令（`sudo`、`env`、`command`、`xargs`），也跳过 git 的全局选项（`git -C <目录>`、`-c key=value`、`--git-dir`）。
- 不会执行的文本放行，比如 `grep`、`echo`、提交信息、带引号的 heredoc。

任何异常、缺字段或其他工具都放行（exit 0、无输出）。只用标准库，不联网，不调用模型。

## 会拦什么

| 命令                                                          | 结果                                   |
| ------------------------------------------------------------- | -------------------------------------- |
| `git worktree add -b feat/x ../x`                             | 拦下，提示用 worktree-flow 的 `new`    |
| `git worktree remove ../x`、`git branch -D feat/x`            | 拦下，提示用 worktree-flow 的 `remove` |
| `orca worktree rm`                                            | 拦下，提示用 worktree-flow 的 `remove` |
| `EnterWorktree` 工具（Claude Code）                           | 拦下，提示用 worktree-flow 的 `new`    |
| 在 linked worktree 里 `git switch main` / `git checkout main` | 拦下，提示回主 worktree 做             |
| `git worktree list`、`git worktree prune`、`git branch -d`    | 放行                                   |
| 没设标题的 `orca worktree create`                             | 拦下，提示同时设卡片标题               |
| `git worktree move`                                           | 放行                                   |

以下也会拦：

- 任意顺序的 `git branch -d -f`、`-df`、`--delete --force`。
- 经 `orca-dev`、`orca-ide` 或 `$ORCA_CLI_COMMAND` 调用的 `orca worktree rm`。

`git branch -f <分支> <起点>` 只是移动分支，放行。`git worktree move` 也放行。`orca worktree create` 没有标题参数，只有同一条命令里还跑了 `orca worktree set --display-name <标题>` 才放行，否则侧边栏卡片只会显示文件夹名。`EnterWorktree` 照样拦，它和 `git worktree add` 是同一种操作。

linked worktree 检出默认分支（`main`、`master` 或 `origin/HEAD` 指向的分支）后会占住它，主 worktree 就切不回去了。所以在 linked worktree 里运行的 `git switch main`、`git checkout main`、`switch -C main`、`checkout -B main` 会被拦。目录依次取 `git -C <目录>`、同一条命令里前面的 `cd <目录>`、payload 里的 cwd（Cursor 取 `workspace_roots[0]`）、hook 自己的 cwd。取文件（`checkout main -- path`）、`--detach`、`-c/-b <新分支> main`、`origin/main`、别的分支，以及在主 worktree 里运行的命令都放行。

## 被拦下时 agent 会看到

每条理由都以 `[worktree-guard] ` 开头，用英文写，因为读它的是 agent。Cursor 另有一条给用户看的提示（`user_message`），那条是中文。执行 `git worktree add -b x ../x` 时：

```text
[worktree-guard] `git worktree add` bypasses the worktree-flow skill, so the base/parent is not recorded or the pre-removal checks are skipped. To create a worktree, use worktree-flow's `new` subcommand. See the worktree-flow skill docs for usage.
```

删除 worktree 和强制删分支时，理由指向 worktree-flow 的 `remove` 子命令：先空跑，用户确认后加 `--yes`，加 `--delete-branch` 才删已合入的分支。没有 worktree 的分支用 `worktree-flow remove --branch <分支>` 删，放弃没合入的工作用 `worktree-flow abandon`。

## 安装

Claude Code（2.1.292 或更新），一条命令：

```bash
claude plugin install worktree-guard --marketplace Adonis0123/adonis-skills
```

Codex：

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add worktree-guard@adonis-skills
```

Codex 默认跳过没信任的插件 hook。打开 Codex，运行 `/hooks`，信任 worktree-guard 的 hook。脚本改了之后要再确认一次。

Grok Build 和 Antigravity（`agy`）没有插件安装，要写一个 hook 文件指向本仓库克隆里的脚本（`<clone>` 换成克隆路径）。Grok 写成 `~/.grok/hooks/worktree-guard.json`：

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

`agy` 在 `~/.gemini/config/hooks.json` 里加一个 `worktree-guard` 分组：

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

Cursor 在 `~/.cursor/hooks.json` 的 `beforeShellExecution` 下加一条（保留已有条目）。Cursor CLI 也读这个文件（2026.12.02 实测）；`cursor-agent` 实际运行的是 Grok Build 时，用上面的 Grok hook 文件：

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

pi 没有 hook 文件；若要在 pi 里启用，可通过自定义扩展在每次 `bash` 调用前直接运行 `worktree-guard.py`，按 Claude Code 的 PreToolUse JSON 从 stdin 传入命令。

这几个宿主都没有 `EnterWorktree` 工具，只做 shell 命令检查。

需要 `PATH` 上有 `python3`。支持 macOS、Linux 和 WSL，不支持原生 Windows。

## 配置

| 变量               | 含义                                                                   |
| ------------------ | ---------------------------------------------------------------------- |
| `WORKTREE_GUARD=0` | 完全关闭。要设在启动 agent 的环境里；写在 agent 自己的命令前面不算数。 |

## 停用

```bash
claude plugin disable worktree-guard@adonis-skills
```

Codex 里运行 `codex plugin remove worktree-guard@adonis-skills`。也可以在 `~/.codex/config.toml` 的 `[plugins."worktree-guard@adonis-skills"]` 下写 `enabled = false`。

## 限制

- 它静态读命令。藏在变量里交给 `eval` 的命令，或别的语言的一行脚本，照样会执行。
- 只检查 shell 工具和 `EnterWorktree`。编辑器或桌面应用建的 worktree 不在范围内。
- 被拦的命令不会执行，agent 要换别的做法。

## 测试

```bash
zsh plugins/worktree-guard/tests/worktree-guard.test.zsh   # 需要 python3 和 jq
```
