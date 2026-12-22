# 扫描证据

## 扫描 JSON

| 字段                                             | 用法                                                                                                                                                                                                                      |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mode`、`modeReason`、`primary`                  | 主目录看 `path`、`branch`（游离时为空）、`offDefault`、`liveTerminals`、`othersWorking`。最后一项统计除 `$ORCA_PANE_KEY` 外处于 working 的 agent。                                                                        |
| `strayBranches`、`reviewBranches`                | 无 Worktree 且分别为 `stray`、`needs-review` 的分支。要查其他已无目录的分支用 `landed`。                                                                                                                                  |
| `shortHead`、`subject`、`landing`、`dirMismatch` | HEAD 前 7 位、标题、合入状态、路径结尾与分支名是否不符。Orca 工作区不会标记不符，游离时 `dirMismatch` 为 null。                                                                                                           |
| `dirty`、`ignored`                               | 未提交路径数、不可再生成的忽略路径数。折叠目录通常计一条。一次 `git --no-optional-locks status` 读取。`dirtyFiles`、`ignoredFiles` 各最多取 10 条。                                                                       |
| `branchSaved`                                    | 另一分支、标签或远端引用是否包含分支的全部提交。游离 HEAD 则看是否有引用包含它。                                                                                                                                          |
| `saved`                                          | 更严格的 Saved。默认、trunk、test、prerelease（不含自身本地分支）、非 `mr/*` 远端分支或 Archive ref 可保住提交。只有 CI 临时 `mr/*` 时，`branchSaved=true` 仍可有 `saved=false`。没有合入记录可用时不能反向推断数据丢失。 |
| `unpushed`                                       | 本地已知远端跟踪引用都不含的 HEAD 提交数。无远端引用或不可读时为 null。它不触发 fetch，0 也不等于 Saved。                                                                                                                 |
| `branchDeletable`                                | 扫描时需有分支、`removable` 且 `landing` 为 `in-default` / `in-parent`。字段不授予删除权限。                                                                                                                              |

目录缺失时短提交号和标题为空，文件样本为空，忽略数为 0，`branchSaved=false`，`unpushed=null`。以 `missing` 或 `unreadable` 为准，不把空值当作检查通过。

## 活动、占用和 Request

- Activity 取最后提交、工作树 HEAD 日志、未提交路径修改时间（最多前 200 条）和 Orca 活动中的最新值。打开目录、扫描或刷新 index 都不算活动。
- 可选 Orca CLI 按 `$WORKTREE_FLOW_ORCA`（兼容 `$WORKTREE_TIDY_ORCA`）、PATH、macOS App 包查找。`worktree list` 给出 `isPinned`、`lastActivityAt` 和状态。`worktree ps` 补充活跃终端和 agent。CLI 已装但列表失败会告警，未装则没有 Orca 证据。只有 `new`、`sync` 写 Orca。
- 关联目录的 `in-use` 取决于 Orca 活跃终端或 `lsof` 列出的进程当前目录在该路径内（含子目录）。`lsof` 返回 1 仍可能读到进程。缺失、失败或没有可解析的进程时，看扫描警告和预演的 `warning`，真正移除目录会拒绝。没有观测到不等于确认空闲。
- 按分支自身名称查 Request，不按 upstream。GitHub 用 `gh`，GitLab 用 `glab`，cnb.cool 用 `cnb`，另查 `mr/{test,master,prerelease}/<b>`。cnb 能取到登录名时按本人过滤，最多 20 页，每页 100 条。扫描按所查分支中最早的最新提交往前 30 天取更新窗口，按路径连删时用该分支，sync 不传时间窗口。每个 cnb 来源取最新，合并候选时依次优先 open、merged、closed。未匹配为 none，查询失败或跳过通常为 unknown。都不能据此判定合入。

## 忽略文件与配置扩展

路径段命中下列名称时，脚本视为可再生成，包含折叠目录。

```text
node_modules dist build out .next .nuxt .output .svelte-kit .turbo .vite .cache
.parcel-cache coverage .nyc_output storybook-static .vercel .wrangler target
__pycache__ .pytest_cache .mypy_cache .ruff_cache .venv venv .tox .gradle
.dart_tool Pods DerivedData .expo .angular generated test-results playwright-report
```

另含 `.husky/_/` 前缀、`.DS_Store`、`next-env.d.ts` 和后缀 `.log`、`.pyc`、`.tsbuildinfo`。配置 `"regenerable": ["name", "path/prefix/", "packages/prisma/src/enums.ts"]` 必须是列表。无斜杠按目录名，有斜杠按路径前缀匹配，写文件名也按前缀匹配。

检测到 `.env`、`.env.*`、`id_rsa*`、`id_ed25519*` 或后缀 `.pem`、`.key`、`.p12`、`.pfx`、`.keystore`、`.jks` 时，即使在可再生成目录中也阻止移除。折叠目录的额外检查有边界，约 5000 项或发现 10 个匹配就停，不遍历 `node_modules .venv venv Pods .gradle DerivedData .cache target .git`。已知有不可丢失的文件时保留目录，不因扫描没列出就删。
