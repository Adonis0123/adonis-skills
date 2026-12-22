# 同步与配置

## 范围与预演

```bash
python3 "$FLOW" sync --repo . --dry-run
python3 "$FLOW" sync --root ~/work --root ~/coding --report /tmp/worktree-flow.txt
```

第一条只预演。第二条是实际多仓同步示例，按授权范围替换根目录和报告路径。需要核对各仓 `fetch`、`offTrunk`、`baseImported` 和 `primaries` 时用全局 `--json`。不要在无需报告时添加 `--report`。

- `--dry-run` 不 fetch，不更改引用、Git 配置、Orca 看板和状态文件。仍会查可用的主机和 Orca 信息，指定 `--report` 仍会写文本和配套的 `.json`。`--no-fetch` 只跳过抓取，其余写入照常发生。
- `--repo` / `--root` 限定分支、关联目录、存档与提醒。启用 Orca 时，主目录卡片另按 Orca 列出的**全部**主目录处理，含范围外的仓库。仅预演本仓时只解读本仓结果。若要求真实同步只改本仓而其他主目录也会修改，先报告范围差异，不越权写入。
- 实际同步尝试抓取目标。检查每个仓库的 `fetch`，失败仍可能按本地记录继续。CLI 退出成功不能证明抓取成功。配置入口和仓库选取见 [扫描与配置](facts.md#配置与仓库模式)。

## Orca 状态

脚本跳过长期任务分支和 `mr/*`，为关联目录导入存在的 `refs/heads/` 或 `refs/remotes/` 格式的 Orca `baseRef`。仅填缺失的 `branch.<b>.base`，不覆盖已有值。预演显示 `would-import`。

| 关联目录的判据，按顺序匹配                                                       | 看板状态      |
| -------------------------------------------------------------------------------- | ------------- |
| `in-default` 或 `in-parent`                                                      | `completed`   |
| `in-test`，或 branch 模式有 open Request，或 trunk 的 `in-progress` 已标 `ready` | `in-review`   |
| 其余 `in-progress`                                                               | `in-progress` |
| 其他                                                                             | 保持原状      |

- 主目录是仓库入口。有活跃终端、其他 working agent 或 2 天内 Orca 活动时为 `in-progress`，否则为 `todo`。上次实际写状态、标题或评论前 5 秒至后 60 秒内的活动忽略。未写入时不更新这个时间。
- 首次设置时，标题为空、自动生成或恰为分支名才改成仓库目录名。手填但恰为分支名也算自动。评论为空且配置了 `ownerTags` 时填归属标签。例如 `{"~/work":"work","~/oss":"oss","~":"home"}`，按完整路径段取最长匹配。
- 状态、标题和评论若与上次写入不同，保留用户改动。首次遇到已有非默认状态也不强改。上次值保存在 `$XDG_STATE_HOME/worktree-flow/orca-status.json`（默认 `~/.local/state/worktree-flow/orca-status.json`），标题和评论在 `(primary-labels)` 下。脚本不直接写 unread。Orca 实际改状态是否联动活动时间或未读数尚未核实。

## 主目录偏离与超期

- 主目录偏离 `worktree-flow.home` 指定的分支或默认的 trunk 时，`offTrunk` 列出原分支或游离 HEAD、要回的分支、占用目录和已跟踪文件的改动。含 `upstream` 或 `fork` 远端时默认跳过这项，显式设置 home 才检查。`dirty=false` 不排除未跟踪文件。
- `in-test` 超过 `--overdue-days`（默认 7）会提醒。快速前进或 squash 等情形可能只有估算时间，`exact=false` 要写“约”。即使没有超期分支，主目录偏离也能触发提醒。处理按钮任务和发送规则见 [飞书提醒](notify.md)。
- `--changes-only` 比较上次已送达的仓库与分支集合，也包含偏离的主目录和分支（游离时用短提交号）。集合相同则提醒为空。新集合只记 pending，空集合立即算已送达，预演不保存。递增的天数不单独触发提醒。

## 存档到期

只处理超过 `--archive-days`（默认 30）的 `refs/archive/<YYYY-MM-DD>/<branch>-<short-sha>`。按存档提交重新判定，仍在默认目标才可删。存档没有父分支记录，Sub-branch 即使曾进 Integration branch 也须等改动进默认目标。保留未合入、未到期、`refs/archive/abandoned/...` 和 `refs/archive/clone3/...` 等其他形状。预演看 `wouldRemove`，实际看 `removed`。
