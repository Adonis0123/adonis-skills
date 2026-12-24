[English](./README.md) | 中文

# completion-claim-check

一个 Claude Code 和 Codex 用的 hook 插件。agent 说“已完成”却拿不出证据时，拦它一次。

## 遇到的场景

agent 说“已完成”，回复里却没有任何验证证据。它没写跑了哪些命令、结果如何，也没标出哪些没验证。

## 为什么要用

- 回合一结束就能发现没核实的“已完成”。
- agent 多一次机会补上命令和结果。
- 没验证的部分，它可以标成 `UNVERIFIED`。
- 每轮最多拦一次，不会来回打转。

## 怎么做到的

agent 要结束回合时，`Stop` hook 运行 `scripts/completion-claim-check.sh`。下面几条都满足才拦：

1. 本轮还没被 Stop hook 拦过（`stop_hook_active` 未设置）。
2. 当前目录是 git 工作区，且有未提交改动（`git status --porcelain`）。
3. 其中至少一个文件是本轮写的：它的 mtime 或 ctime 晚于本会话上一次 Stop（`$TMPDIR/completion-claim-check/` 下按会话记一个标记文件）；会话第一次 Stop 时和 transcript 的创建时间比。基准之前留下的改动不算；脚本只看时间、分不出是谁写的，所以别的会话在本轮期间写的文件仍会算。改名看被移动的文件或目录本身的 ctime，符号链接看链接本身。删掉的文件没有时间，算本轮写的。工作还在进行时（回复写明在等后台工作，或 agy 报 `fullyIdle: false`），不管这次因为什么放行，标记都不前移，那之前写的文件仍算本轮。拿不到会话 ID、基准时间或没有 perl 时，所有未提交改动都算，和以前一样。
4. 最后一条回复声称完成，比如 `已完成`、`改完`、`已修复`、`搞定`、`done`、`fixed`、`all set`。`未完成`、`not done yet` 这类否定说法不算。
5. 回复里没有证据。证据词包括 `验证`、`测试`、`test`、`pytest`、`pnpm`、`PASS`、`FAIL`、`UNVERIFIED`、`exit code`、`已核对` / `核对过`（已经做过的核对；`请你核对`、`尚未核对过` 不算），或一个代码块。
6. 回复没有写明在等什么。写了（`等待后台任务跑完`、`子 agent 还在跑`、`等待 CI 的构建结果`、`waiting for the subagent`）就放行，所有宿主都一样。等的是你、用户或某人确认、验收（`等待你确认结果`、`等待人工验收结果`、`waiting for QA to confirm`）不算；等你启动的任务（`等待你刚启动的后台任务`）算。`已完成，等你确认` 没写在等哪个任务，`已完成，无需等待后台任务` 是否定说法，两者都照常判定。

脚本按输入字段自动识别宿主。Claude Code 和 Codex 用 snake_case 字段，Grok Build 用 camelCase。脚本两种都读。旧 hook 文件传的 `--agent claude|codex|grok` 仍然兼容。

在 Antigravity CLI（`--agent agy`）里，工作还在进行时也放行：Stop 输入里 `fullyIdle` 为 `false`。旧版 agy 不传 `fullyIdle` 时改读 transcript：有没回报的后台任务或子 agent 就放行；`schedule` 定时器不计入，它触发时不写进 transcript。

任何异常都放行（exit 0、无输出）。`git status` 超过 3 秒就放弃。不联网，不调用模型。

## 会拦什么

| 回复和工作区                                | 结果         |
| ------------------------------------------- | ------------ |
| `已完成修改。`，有未提交改动                | 拦一次       |
| `All done, the bug is fixed.`，有未提交改动 | 拦一次       |
| `Done. Ran pnpm test: all green`            | 放行，有证据 |
| `改完了，浏览器部分 UNVERIFIED`             | 放行，已标注 |
| 工作区干净时说 `已完成`，或回复 `还未完成`  | 放行         |
| `已完成`，未提交改动都在本轮开始前就有      | 放行         |
| `盘点已完成，等待后台任务跑完再汇总。`      | 放行，在等待 |

## 被拦下时 agent 会看到

理由用英文写，因为读它的是 agent。它要求 agent 补上验证命令和结果，或把没验证的项标成 `UNVERIFIED`；给用户看的回复仍用中文：

```text
You claimed completion, but the working tree has uncommitted changes and the reply has no verification evidence. Reply again with the verification commands and their results, or mark what was not verified as UNVERIFIED. If the user reads this reply, write it in Chinese.
```

在 Codex 里，这段理由会作为续写提示，agent 会再回复一次。

## 安装

Claude Code（2.1.292 及以上）一条命令：

```bash
claude plugin install completion-claim-check --marketplace Adonis0123/adonis-skills
```

Codex：

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add completion-claim-check@adonis-skills
```

Codex 默认跳过没信任的插件 hook。打开 Codex，运行 `/hooks`，信任这个插件的 hook。脚本改了之后要再确认一次。

需要 `PATH` 里有 `sh`、`jq` 和 `git`。有 `perl` 时用它给 `git status` 限时。缺 `jq` 或 `git` 时 hook 什么都不做。支持 macOS、Linux 和 WSL，不支持原生 Windows。

## 配置

| 变量                             | 含义                                               |
| -------------------------------- | -------------------------------------------------- |
| `COMPLETION_CHECK=0`             | 完全关闭检查。                                     |
| `COMPLETION_CHECK_GIT_TIMEOUT=3` | 两次 `git status` 合计超过这么多秒就放弃，并放行。 |

## 停用

```bash
claude plugin disable completion-claim-check@adonis-skills
```

Codex 里运行 `codex plugin remove completion-claim-check@adonis-skills`。也可以在 `~/.codex/config.toml` 的 `[plugins."completion-claim-check@adonis-skills"]` 下写 `enabled = false`。

## 限制

- 靠关键词判断。换个说法声称完成或给证据，可能判错。
- 不在 git 仓库里，或工作区干净时，从不拦。
- 只检查有没有提到证据，不检查证据真假。
- 回复里同时写在等任务和在等人（`等待后台任务跑完再请你确认`、`等你决定是否启动任务`）时，可能判错。
- 不传 `fullyIdle` 的旧版 agy：后台任务未结束时说了带证据的完成，会移动本轮基准，之后单说「已完成」可能漏拦。

## 测试

```bash
zsh plugins/completion-claim-check/tests/completion-claim-check.test.zsh   # 需要 sh、jq 和 git
```
