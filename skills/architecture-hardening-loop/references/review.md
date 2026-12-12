# 依赖与复审

## 依赖

用在入口隐藏、缺少依赖或无法执行时。正常路径优先用宿主的嵌套调用。

- `disable-model-invocation: true` 或 `allow_implicit_invocation: false` 限制孤立的自动触发。若宿主仅因此隐藏嵌套入口，显式父编排完整读取该依赖的 `SKILL.md` 和必需 references，在父会话执行声明内的阶段。scanner 止于 Explore + HTML report-only，独立只读 worker 仍然必需。不要求用户再点名或改第三方配置。
- 逐项区分未在 catalog 注入、文件已安装、指令可读和实际可执行。未安装或不可读、宿主无法执行、协议不兼容、所需工具或委派被禁止都不能通过预检。列全已证实的缺口，包括传递依赖。无真实 Reviewer 会话时，说明所选产品和非宿主 adapter/session 哪些不可用。同产品的独立会话仍可按偏好使用。单凭未出现在列表中不能断言未安装。
- 依赖齐备但 scanner 跑不完报告时，保留可复现的失败。若环境或权限阻断，走 `HUMAN_GATE`，否则标 `UNVERIFIED`。不能自行仿造候选结果。

只提示用户缺失的项，不执行安装。`codebase-design` 随第三方 scanner 的来源获取。其余安装命令沿用以下形式。

```bash
npx skills add mattpocock/skills --skill improve-codebase-architecture
npx skills add adonis0123/adonis-skills --skill agentic-review-handoff
npx skills add adonis0123/adonis-skills --skill architecture-hardening-loop
```

## Reviewer 选择

- 选择规则同时用于事前、终态 consult 和修改后的 review。用户点名产品或账号（`codex`、`cc002`、`grok`、`grok002`）时按指定值选，consult 指定 peer，run 指定 `--reviewer`。账号分别加 `--peer-command` / `--reviewer-command`，没要求就不加后备。点名 `agy` 做宿主不等于选它做 consult peer。
- 未指定时只把当前产品传给 `--host`，脚本读保存的偏好。首位负责，余下自动作 `--fallback`。例如宿主 Claude Code 用 `--host=claude`，默认从新的只读 Claude 会话开始，依次后备 Codex 和 Grok。用户说“以后先用 codex”才用 `review-loop prefs --order=codex,claude,grok` 持久化该顺序。其他长期偏好用 `review-loop prefs --order=...`。
- 首位超时不算 `DELIVERY_UNKNOWN`。脚本换人重跑同一轮，不消耗新实施轮。所有后备耗尽才 `HUMAN_GATE`。报告实际 `reviewerFrom` 和 `fallbacks` 中每次换人。协议交付不明、hash mismatch、死锁和预算异常按入口暂停规则处理。

## 复审恢复

先核对同一个 packet 的模式、最新 lifecycle、verdict、未解决的 Fix 和用户决定。仅用户显式选择 `completion=review` 才允许待决和 Decision Closure。能从评审包和命令记录证明的决定无需重问。历史 `PASS_WITH_CONCERNS` 原样保留。

| 现状                                                                                       | 下一步                                                                                                                                        |
| ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `awaiting_user_decision`，用户尚未决定                                                     | `HUMAN_GATE`。即使 concern 只算 Backlog，也只有用户能选 `run --continue` 或 `close --reason accept-concerns`。不代关、不复扫、不完成 Goal。   |
| 用户选 `run --continue`，同一 packet 后续 `PASS` / `NO_FINDINGS`、`archived` 且无 open Fix | 按最新通过结果核对 E2 并恢复原范围复扫。无需 Decision Closure，不重复停门。                                                                   |
| 用户亲自 `close --reason accept-concerns`，有 Decision Closure、`archived` 且无 open Fix   | 记录用户命令与已接受项。保留原 verdict，按 `sourceRound` 取证重算，不能把归档当作当前工作区证明。核对 E2 后恢复原范围复扫，再做终态 consult。 |
| 实际仍有 open Fix 或证据不足                                                               | 继续处理已核实的问题，缺证据按失效规则处理。不能从历史 verdict 或归档状态推断已经完成。                                                       |

默认 `completion=pass` 下，普通 concern 走自动修复续审。若异常出现待决 packet，核对模式和协议，不能将其当作用户已选择 review 或自行接受。
