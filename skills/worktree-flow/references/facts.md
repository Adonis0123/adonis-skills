# 扫描与合入证据

## 选择仓库与参数

```bash
python3 "$FLOW" scan
python3 "$FLOW" --json scan --root ~/code
python3 "$FLOW" scan --repo . --no-remote
python3 "$FLOW" --json landed --no-fetch
```

- `scan` 和 `sync` 都可重复传 `--root` 或 `--repo`。前者只找第一层下 `.git` 是目录的仓库，后者会从关联目录解析回主目录，按实际路径去重。显式范围替代配置中的 `roots` 和 `repos`。无匹配时报错，别擅自扩大范围。
- 人读的扫描表是 `dir → branch → base → state`。没有起点记作 `base unknown`。人读输出可能略去空仓库、顶层 `warnings` 和单项 `warning`。需要完整字段时用全局 `--json`。主目录只在 `primary`，不在待清理列表。看字段与忽略规则时读 [扫描证据](scan.md)。`--no-prune` 下 `pruned` 是待清记录，目录仍列为 `missing`，也不写模式或合入固定值。
- 查指定分支可以用 `python3 "$FLOW" --json landed --repo . feat/a feat/b`。它查本地分支的内容，默认 fetch 的是目标分支，不会把同名远端功能分支变成本地分支。目标包括 default、trunk 和已有 origin 跟踪引用的 test、prerelease。`--no-fetch` 的时间来自 `FETCH_HEAD`，不证明这些目标都更新过。

## 配置与仓库模式

可选配置 `$XDG_CONFIG_HOME/worktree-flow/config.json`，默认 `~/.config/worktree-flow/config.json`。全局 `--config <file>` 指定其他文件。各自的新文件或键缺失时，默认配置文件、状态文件和 Git 的 `worktree-flow.*` 键分别回读旧名 `worktree-tidy`，只写新名。

```json
{
  "roots": ["~/code", "~/work"],
  "repos": ["~/notes"],
  "days": 7,
  "orca": true,
  "owner": "your-login"
}
```

- `days` 是 Stale worktree 的闲置天数，默认 7。全局 `--days` 可覆盖。不要靠调低天数绕过 `recent`。`orca: false` 或全局 `--no-orca` 关闭对 Orca 的读写，不能用来绕过占用或固定状态。
- 优先用 `git config worktree-flow.mode` 的 `branch` 或 `trunk`。自动判定要求 origin 归本人、无 upstream 且本地和 origin 均无 test/prerelease 才选 trunk。`owner` 可给登录名或列表，省去 `gh api user`、`cnb` 或 `glab` 的登录名查询。明确结论可缓存，未知按 branch，不缓存。可通过 `worktree-flow.trunk` 指定主干。
- 默认目标按 origin HEAD、本地 main/master、主目录当前分支的顺序解析。branch 模式优先 `origin/<default>`、`origin/test`、`origin/prerelease`，没有相应跟踪引用时可退到本地分支。切勿把本地结果当成线上证明。

## Landing state 怎么读

脚本沿用 `branch-classify-lib.sh` 的判据，无须另跑脚本。读每个分支的 `state`、`why`、`targets`、`reverted` 和 `pinned`，不要把单个匹配替代最终状态。

| 证据                         | 能说明什么                                                                                                                                                                     |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `equiv` / `noop`             | 前者是目标已包含或补丁等价，后者是试合并不会改变目标内容，常见于 squash。单看非合并提交会漏掉合并冲突的解决内容。                                                              |
| `subject` / `partial`        | 只有标题全部或部分匹配。不能据此删分支。branch 模式没有更强证据时通常为 `needs-review`。                                                                                       |
| `reverted`                   | 默认目标检测到回退会清合入固定值（允许写入时），branch 模式报 `needs-review`。test 被重置时 `in-test` 也可能消失。脚本只在默认和预发布目标做回退检测，父分支不能据此排除回退。 |
| `branch.<b>.landed`          | 首个 `in-default` 可记录目标提交。只有它仍在当前目标历史里且分支仍符合该次结果，才能沿用。新提交、缺失历史或回退可能改变结论。                                                 |
| `parent`                     | branch 模式额外比较本地 Integration branch。父分支已合入与默认分支已合入分开报告。                                                                                             |
| `no own commits` / `unknown` | 无自身提交可保持 `in-progress`，即使没有 Worktree。缺分支或目标可返回 `unknown`，命令仍可能退出 0。                                                                            |

trunk 的常规结果只有 `in-progress`、`in-default` 和 `stray`。有疑点看 `targets` 和 `reverted`，不等 `needs-review`。有对应远端目标时才可能有 `originHas`。它反映匹配结果，不能覆盖抓取错误或回退证据。
