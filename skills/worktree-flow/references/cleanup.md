# 清理参数、存档与恢复

## 按用户确认的对象预演

先按入口扫描和报告。下面是独立的命令形式。将占位符替换为真实值，路径逐个引用。建议在脚本路径后加全局 `--json` 查看警告和逐项结果。不要把预演与执行串在一起。

| 用户确认的范围           | 预演命令                                                        | 可执行的条件                                                                                         |
| ------------------------ | --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| 只删目录                 | `python3 "$FLOW" remove <path>...`                              | 脚本允许移除，默认保留分支。                                                                         |
| 同时删目录与分支         | `python3 "$FLOW" remove <path>... --delete-branch`              | 分开看 `wouldRemove`、`wouldDeleteBranch`、`wouldArchive`。目录可删不保证分支可删。                  |
| 只删已无工作树的本地分支 | `python3 "$FLOW" remove --branch feat/a feat/b [--repo <repo>]` | 必须没有目录占用。若仍检出且用户要求保留目录，就停，不改用路径删除。已明确同意两者都删时才走上一行。 |

**仅在确切清单和操作范围已确认后**，按原预演参数加 `--yes`。不要把只删目录、连删分支、仅删分支的授权混用。用户只确认一部分就只执行那部分。

```bash
python3 "$FLOW" remove <path>... --yes
python3 "$FLOW" remove <path>... --delete-branch --yes
python3 "$FLOW" remove --branch feat/a feat/b [--repo <repo>] --yes
```

- 只有明确点选、唯一 Blocker 为 `recent` 的路径才用 `--allow-recent`。预演和执行都加，和普通路径分批。复查变成 Stale worktree 仍允许，增加任何其他 Blocker 都拒绝。它不放宽删分支条件。
- 临时 PR 同样按路径走 `remove`。脚本在请求查询后重读 dirty、ignored、进程、工作树锁和 Orca 状态。普通移除不用强制参数。Orca 会在后续扫描中更新侧栏。
- 常规删分支只认 `in-default` / `in-parent`。脚本在实际删分支前再次判定，但不会刷新远端。需要核实线上状态时先用 `landed`。目录已删也可能因状态改变而保留分支。
- 默认分支、配置的 trunk 和 `main master develop dev staging release trunk test prerelease` 都是长期分支。`remove --branch` 和 `abandon` 拒绝，按路径加 `--delete-branch` 可只删目录，报 `branchError`。
- 未 Saved 的分支先写 `refs/archive/<YYYY-MM-DD>/<branch>-<short-sha>`。写不成就保留分支。报告 `archive`、`removed`、`branchDeleted` 和 `branchError`，勿凭退出码推断全部成功。无人使用的游离 HEAD 仍须有包含它的引用。

## 放弃与恢复

仅当用户明确决定放弃未合入的工作时用 `abandon`。它会连分支一起删，不要求已合入。普通清理被拒不能改走放弃。现存目录优先解释为路径，按分支名操作时核实返回的 Repository、分支和路径，避免同名误选。

```bash
python3 "$FLOW" abandon <worktree-path-or-branch>...
```

1. 先预演。主目录、长期分支、游离 HEAD、锁定、使用中或占用不可知、状态不可读、不可再生成的 ignored 文件都不能用参数绕过。该命令不按普通清理的 `recent` 和 `pinned` 筛选，不能把这些标记当成自动保护。
2. `dirty` 默认拒绝。只有用户明确同意将未提交的改动和未跟踪文件一起永久存档、强制移除目录时，才在预演和执行中加 `--include-dirty`。告知用户脚本在临时 index 中把当前文件内容建成 HEAD 上的存档提交，不改原 index。它不保留单独的暂存版本或忽略文件。若暂存区有独有内容、发现敏感文件或有人仍在编辑，停下报告。不能用手工 commit 或 stash 替代。
3. 核对 `wouldArchive`、`wouldSnapshotDirty`、`wouldRemoveWorktree`、`wouldDeleteBranch`，只对已确认范围执行 `python3 "$FLOW" abandon <worktree-path-or-branch>... --yes [--include-dirty]`。脚本先写分支存档，重查文件状态，需要时再写改动存档，然后移除目录、删除分支。新增不可再生成的 ignored 文件或状态不可读时拒绝。
4. 报告每项 `error`、已完成的部分和实际写成的存档。分支在 `refs/archive/abandoned/<YYYY-MM-DD>/<branch>-<short-sha>`，有改动时另有 `<branch>-dirty-<short-sha>`，两者永不过期。给出脚本返回的 `restore`（如 `git branch <branch> <ref>`、`git -C <worktree> checkout <dirty-ref> -- .`），不要自行执行。预演中的引用是计划，不承诺已经写入。
