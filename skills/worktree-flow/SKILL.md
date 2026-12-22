---
name: worktree-flow
description: "Create git worktrees with recorded base/parent, answer whether a branch has landed (squash-aware), sync Orca board status, and safely remove stale worktrees and finished branches. Triggers: 新建 worktree、清理 worktree、分支合进 master 了吗、哪个 worktree 是哪个分支. Not for build caches."
license: MIT
metadata:
  author: adonis
  version: "2.0.0"
---

# Worktree Flow

**When to use** — 开 worktree、临时 PR worktree、分支合没合、删除 worktree 或分支、放弃未合入的分支、同步 Orca 看板。

先读 [术语表](references/glossary.md)，报告用表中的英文原词。在目标仓库运行。各宿主都把 `FLOW` 设为已加载技能中 [scripts/worktree_flow.py](scripts/worktree_flow.py) 的绝对路径，与命令放在同一 shell。需要 Python 3.9+（仅标准库）和 Git 2.38+。

## 按任务选一条

| 用户要做什么                                 | 第一步                                                                                                                                                                    |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 查当前仓目录、分支、起点或仓库模式           | `python3 "$FLOW" --json scan --no-remote --repo . --no-prune`。读 `repos[].mode`、`primary` 和 `worktrees[]` 的 `path → branch → base → landing`，不查 Request 或清记录。 |
| 新任务、接着做或临时看 PR                    | 已检出就复用。需要新目录时按「新建或复用」核对分支，再用 `new`。                                                                                                          |
| “Is it merged?”、查是否进主干、test 或父分支 | 只用 `python3 "$FLOW" --json landed feat/a feat/b`。替换成实际本地分支名，同仓一次查完。                                                                                  |
| 清理或只删分支                               | `python3 "$FLOW" scan` 默认扫描配置的全部范围，未配置范围时扫当前仓。按下方「清理」报告，需完整字段时在 `scan` 前加 `--json`。只看清单、不清记录时加 `--no-prune`。       |
| 明确放弃未合入的工作                         | 读 [放弃与恢复](references/cleanup.md#放弃与恢复)，先预演 `abandon`。不要从普通清理自动转入。                                                                             |
| trunk 任务完成，等用户合入                   | `python3 "$FLOW" ready feat/topic` 只记标记，下次同步才改看板。                                                                                                           |
| 看板预演、交付后同步、超期或主目录提醒       | 按下方「同步」选 `sync`。发送提醒是单独操作。                                                                                                                             |

## 所有任务

- 全局参数 `--json`、`--config`、`--days`、`--no-orca` 放子命令前。`scan` / `sync` 不传 `--repo` 和 `--root` 时优先用配置的全部范围，未配置才用当前仓。多仓或更改配置时读 [范围、配置与旧名兼容](references/facts.md)。
- 默认 `scan` 会 Prune（清除已消失目录的 Git 记录），不 fetch。`--no-remote` 只跳过请求查询，仍可能查仓库归属。`landed --no-fetch` 也可能写 Git 配置。严格禁止任何写入时，连试合并都可能写 Git 对象，只用已有证据，不足则标 `UNVERIFIED`。
- 默认分支（含 `main`、`master`、origin HEAD 和配置的 trunk）只在主目录检出，发版、快进、pull 也在那里做。遇到 worktree-guard 拒绝在关联目录执行 `git switch main` / `git checkout main`，不得绕过。`new`、`ready`、`sync` 都不提交、合并或推送。
- 报告警告和失败原因，隐去敏感信息。

## 新建或复用

- 一个 Worktree 只做一件事，不在关联目录换分支。只是接着做，点名分支已在当前或其他目录检出，就直接在那里工作。用户在 Orca 建的 `~/orca/workspaces/` 目录也合法。
- Repository mode 不明时用上表的查询。分支交付（`branch`）每个新任务开 Worktree。主干直改（`trunk`）的小改用主目录的主干。有其他人工作（`primary.othersWorking`）、主目录已偏离、并行、试验或长任务就另开，不打断原会话。若需暂存，主目录只按路径操作。
- **看 PR 先核对来源和目标提交。** 要用 `new` 检出已有分支，先确认本地有该分支或匹配的 `origin/<branch>` 跟踪引用。`new` 不 fetch，两者都缺时会新建同名分支。先取得匹配的引用，缺证据或权限就停。已有本地分支优先，只有远端跟踪引用时会建立跟踪它的本地分支。已有分支只记录显式给的 `--base` / `--parent`，不改提交。

```bash
python3 "$FLOW" new feat/topic --display-name "主题 › 要做的事"
python3 "$FLOW" new feat/topic-api --parent feat/topic --display-name "主题 › 接口"
python3 "$FLOW" new feat/someone-pr --display-name "看 PR › 改了什么"
```

三行分别是新分支、Sub-branch 和已有分支。新分支从 `--base`、本地 `--parent`、本地 trunk/default 依次选起点，用 `--no-track`，记录完整 `branch.<b>.base` 和给定的 `.parent`。Sub-branch 用 `feat/<topic>-<part>`，父分支必须在本地。拆分任务时仅 Integration branch 走交付，不擅自带入他人提交。

只用 `new` 创建 `<repo>/.worktrees/<branch>/`，临时 PR 也一样。目录占用或 `feat/a` 与 `feat/a/b` 冲突时，新任务改名，指定分支则报冲突。不要换目录、裸跑 `git worktree add` 或用宿主另建。脚本尝试在 `info/exclude` 添加一次 `/.worktrees/`，有 Orca 时显示外部目录并同步给定的显示名和父目录。看返回路径和警告，别因看板失败重复建。

有 Orca 时 `--display-name` 必填，写用户一眼能懂的任务短标题。缺了，或只是分支名、目录名、不含空格的英文连字符词（`lane-x-y`、`re-render`），`new` 会报错且什么都不建，补上标题重跑。`new` 还会在卡片备注写「对话在 <工作区> › <标签>」，因为 Orca 按终端打开的位置归类对话，也没有移动终端的命令。`sync` 末尾的 `untitled card` 行是漏网的卡片，照行内命令补标题。

## 判断合入

`python3 "$FLOW" landed feat/topic` 可看单条。核对 `target`、`preDefault`、分支和 `fetch` 的成功标志、时间与错误。默认定向抓取主干和已知的 test/prerelease。抓取失败或 `--no-fetch` 只报本地证据，不能证明远端现状。实际目标是 main 就不能据此说进了 master。不可用提交祖先、Request 或看板代判，squash 和 cherry-pick 会改变提交号。

- `in-default` 已进默认目标。trunk 按本地主干判，远端另看可选的 `originHas`。`in-parent` 只说明进本地集成分支。`in-test` 指进 test 或 prerelease。
- `in-progress` 含尚无自身提交。`stray` 表示目录已无、还没合入。`needs-review`、回退或证据冲突交人判断。`unknown` 不下结论。
- 不指定名称时查全部本地分支，跳过 `mr/*` 和长期分支。判读回退、固定结果或排查模式时读 [仓库与合入证据](references/facts.md)。

## 清理

只用脚本删除。禁止手动 `git worktree remove`（含 `--force`）、`rm -rf`、`git branch -D` 或工具自带删除命令。Orca 的 `worktree rm` 会连分支一起删。不得为清理而提交、stash、丢弃改动或移除不可再生成的忽略文件。

1. 先报可移除数，按 Repository 列目录、分支、起点和 Landing state，逐项列保留的 Blocker、可删分支、Stray branch、`reviewBranches`、`primary-off-default`、`dir-mismatch`。只有解释 Saved、Activity、异常字段、忽略规则、进程或主机警告时才读 [扫描证据](references/scan.md)。
2. 普通清理只选 `removable=true` 的 Stale worktree（默认闲置至少 7 天且无其他阻碍）。用 `python3 "$FLOW" --json remove "/path/to/worktree"` 预演，替换为实际路径，默认留分支。**只有用户确认的清单才能按相同范围加 `--yes`**。脚本会再检查。使用中（`in-use`）或进程状态不可知时不删目录，不能绕过。
3. 只有用户明确点选且 `blockers` 恰为 `["recent"]` 时，才单独一批在预演和执行都加 `--allow-recent`。连删分支须明确要求，只有 `in-default` / `in-parent` 才能常规删分支，长期分支永不删。涉及例外或分支删除时，先读 [清理参数、存档与恢复](references/cleanup.md)。
4. 分开报告目录和分支结果、存档及每个 `error`。退出 1 有项目失败，退出 0 仍要看 `branchError`，可能只删了目录。

## 同步

- 仅预演用 `python3 "$FLOW" sync --repo . --dry-run`。不留报告就不传 `--report`。交付合入 test 或 master 后跑一次 `python3 "$FLOW" sync --repo .`。实际同步会更新看板、导入缺失起点并清理到期且仍已合入的存档，不删目录或分支，不发消息。
- 即使指定单仓，也会处理 Orca 列出的所有主目录。限制写入范围、每日同步、生成报告、查状态映射、归属、主目录偏离或存档到期时读 [同步与配置](references/sync.md)。通知、重试、确认送达或按钮任务先读 [飞书提醒](references/notify.md)，未经授权不发。

## 每次收尾

- 报完工前（含合并、发版后）检查主目录，报告当前分支。本会话若将它切离主分支，在主目录切回。被占用、有未提交改动或切回失败就停下报告，不用 `git checkout --detach origin/main` 绕过。
- 本会话开的目录经 `landed` 确认为 `in-default` / `in-parent` 时，展示 `remove` 预演并请用户确认。其余说明还剩什么。临时评审也按同一清理规则处理。
