---
name: architecture-hardening-loop
description: "Run bounded architecture scan-triage-fix-review-rescan loop on explicit code scope until no evidence-backed DDD/cohesion fixes remain."
metadata:
  author: adonis
  version: "1.12.0"
disable-model-invocation: true
---

# Architecture Hardening Loop

**When to use** — “架构加固”、“把架构问题修干净”、“scan-fix-review 直到没有可修项”、“review 完再扫”或“在指定模块里自主加固”。范围可由 commit、附件或工作区改动指定。

在同一范围内扫描、筛选、最小修复、独立复审再复扫。**无可修项即停**，允许零个架构改动。调用授权范围内的选择、修改和验证，不含提交或发布。保留用户已有改动。

## 先选路径

- **自主加固**。给出范围或可解析线索就走第 1 步。普通工程判断不反复询问。
- **不启动循环**。只读诊断或报告、一次性 review、无同范围复扫的 review-fix-re-review、设计讨论、完整 plan/spec 定稿、既定方案实施或全计划交付，转对应流程。
- **借名调用**。删减或合并测试、按清单批量改名走普通任务，列清单和计数或覆盖门槛。找 bug 走代码审查。说明五项准入只筛架构候选，套用会多跑扫描和 consult。
- **只读行为验收**。只推演，遵守禁写、禁调工具要求。若题述已进入某阶段却省略前序凭据，可注明前提给条件式示例。另列实跑缺证或未执行项为 `UNVERIFIED`，不能假定已知失败或漂移已解决。

## 1. 冻结范围，检查能否直接返回

1. 确认 Git 仓库根和工作区状态。按用户给的目录、模块、包或文件集冻结范围和排除项。涉及附件、引用、Source Control、commit hash/列表/range、完整标题、`最近 N 个 commit` 或未提交改动，先读 [范围解析](references/scope-resolution.md)。用只读 Git 核对并回显结果，唯一非空就继续。缺范围、歧义或空集时说明尝试和原因，只问一个最小消歧问题即停。无线索不读参考，不默认全仓或按热点猜。
2. 以下只读预检可与契约和台账准备并行。**扫描前**核实能力、写权限和 Goal 归属。用户点名本 Loop（slash、`$skill`、技能名）或 `workflow-gate` 指定它为 `Runtime skill`，即授权声明内的嵌套调用。
   - `improve-codebase-architecture` → `codebase-design` + 独立只读 exploration worker。Antigravity（`agy`）用 `invoke_subagent(TypeName="research", ...)` 只读沙箱或 `run_workflow`。
   - `agentic-review-handoff` → 至少一个符合偏好的真实 Reviewer adapter，能创建或恢复独立 consult/review 会话并返回可核对结果。同产品也须与写手分开会话。
   - 各依赖须已安装、可读、可执行。入口隐藏、执行失败或缺依赖时读 [依赖](references/review.md#依赖)。仅因隐式触发策略隐藏入口，由父会话完整读取依赖指令和必需参考后执行。确实不可用时列全缺失链，返回 `MISSING_DEPENDENCIES` 即停，不代装、不仿写。
   - 启动前披露协议写入 `.review-handoff/**` 和首次可能给 `$GIT_COMMON_DIR/info/exclude` 补的 `/.review-handoff/`。计入写边界，排除在代码范围外。确需写而用户禁止时 `HUMAN_GATE`。
   - 仅当用户明确要求 Goal、存在 active Goal 或可核对的 parent contract 时，使用 `goal-gate`，按 [Goal 归属与宿主](references/ownership-and-evidence.md) 只读核对。冲突或归属不明在扫描前 `HUMAN_GATE`。无这些信号时记关系 `none`、`Goal: not-created`，不检查 `goal-gate`。点名本 Loop 不授权新建 Goal。
3. 写下固定的 `Hardening Contract`。列明 `Scope / Exclusions`（允许读改的路径）、`Scope provenance`（原始选择和核对结果）、`Failure invariants`（可观察行为，未知填 `none observed`）、`Decision constraints`（项目规则、有效 ADR 和每个 Deferred 的重开条件）、`Write boundary`（源码、测试、临时报告、评审包、台账与经验）、`Round budget`（默认最多 3 个实施轮次）。
4. 在目标仓库用绝对路径运行 `<skill-dir>/scripts/scope-state.sh <冻结范围>`。`fileCount: 0` 按空集处理。读 `ledger` 全文。若返回 `legacyLedger`，先读并报告旧路径，核实归属后才用旧记录。两处都无记录才从空开始。按 fingerprint 跨范围带入历史处置，最后一行生效。首次写入、缺 `ORIGIN` 标记、换键、读写异常或重开候选时读 [跨调用台账](references/ledger.md)。
5. `fileCount > 0`、范围 `digest` 匹配任一次 `NO_ACTIONABLE_FINDINGS` 的 `RUN` 且 Goal 关系为 `none` 时，先检查本范围未结 Fix、待决 packet、新证据及重开条件。若有，只对相关项继续，待决包先按 [复审恢复](references/review.md#复审恢复) 处理。否则返回原结论和各 Backlog 的未触发条件。记 `unchanged-scope`，跳过扫描、consult 和 review。只比较范围内容，HEAD 前进不影响判断，不用评审摘要代替。

## 2. 收集候选

- 每次扫描前选定本次 `scanEvidence`。首轮用 `review-loop evidence` 对当前 HEAD 和冻结路径取 E1。记录 `baseSha, pathFilter, digest, coveredPaths, sourceRound`，无评审轮次可填 `sourceRound: null`。修后用第 4 步核对的 E2。
- 本会话刚生成的同范围 standalone 报告，若生成后范围内无编辑或 Git 变化，直接复用作首扫，仍记录 E1。无法证实报告新鲜就正常扫描。
- 首次列出 `${AGENT_LESSONS_DIR:-$HOME/.local/state/agent-lessons}/architecture-hardening-loop/`。只读 cue 匹配的经验，与台账已决 fingerprint、仓库实际 ADR 目录一起提示 scanner。目录用 `find . -path ./node_modules -prune -o -type d -name adr -print` 查找。已决项只报新证据，经验不能替代当前代码证据。
- 发给 scanner、worker 和 Reviewer 的提示词用英文写，并要求对方用英文回复（如 `Respond in English`）。用户原话、授权和限制逐字引用，不翻译。对用户的汇报和提问仍用中文。
- 需要扫描时，传冻结范围做 `Explore + HTML`，只取候选报告（report-only）。停在报告，不问用户选哪项，不进入 `grilling` 或 `domain-modeling`。复扫只需标题、证据、拟议 Seam，无法跳过渲染则接受原输出，不额外等待或加轮。报告失败不得当作零 Fix。

## 3. 对账与准入

先核对 `Candidate Ledger`。`Fingerprint` = 失败不变量或传播成本 + 领域 owner + 拟议 Seam 或最小修正。换名、换文件、跨范围或修后暴露的同根细节都先查重。无新证据不重开。处置不变只计重复数，不追加行、不占实施轮。仅对新增或重开的项做以下判断。

| 分类             | 入选条件                                                                                                                      |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Architecture Fix | 五项全过，深化 Module、缩小 Interface 或把知识放回正确 Seam。                                                                 |
| Local Fix        | 有效架构扫描中顺带发现的可复现 bug。过第 1、4、5 项，证明 Interface 不变，只改现有 Implementation，不新增 Module 或 Adapter。 |
| Backlog          | 问题真实，但收益低、超范围、依赖未来需求、ADR 条件未到或暂不能安全验证。写明条件，触发才重开，点名例外见下文。                |
| Reject           | 缺证据、纯风格、重复抽象、假设性扩展或违反有效决策。记录反证。仅在反证失效、ADR 修订或有新伤害时重开。                        |

1. **当前伤害**。可观察失败、已发生的理解或修改传播成本、测试困难、知识泄漏或可证伪不变量。文件长、参数多、批量改名、移动、未提交迁移、变更数及 `Strong / Worth exploring / Speculative` 评级本身都不算。
2. **真实复杂度或变化**。有第二消费者、重复生命周期或调用顺序、知识已分叉，或单一调用方已协调多项状态、分支或顺序。只有拟议可替换的 Seam / Port 必须有两个合理 Adapter（如 production + test）。未来供应商不算。
3. **删除测试**。假想移除拟议 Module，状态、分支、顺序或知识会回流 owner、调用方或测试。若复杂度随之消失，拒绝纯转发层。说明小接口隐藏的复杂度（Depth）、修改集中在哪里（Locality）和复用收益（Leverage）。
4. **决策允许**。遵守有效 ADR，证明启动条件已发生。
5. **复杂度净降**。减少调用方必须知道的事实。语义或事务不同，不靠 `mode`、policy flag、Provider、cache、registry、bus 或配置层强行合并。

- 每个 Fix 写全 `Evidence`（路径、测试、运行结果或传播路径）、`Impact`、`Minimal change` 和 `Verification`。没有当前伤害的相似代码不能单凭重复升为 Fix。不要因报告更长、Reviewer 更强势或同一建议重复就抬高优先级。
- 记首次发现、处置、证据或反证、`Reconsider when`、来源范围和最后核验轮次。新增或改变处置立即用 `>>` 追加单行 `CANDIDATE`，禁止重写台账。未解 Fix 带入下一轮，不能因漏报而丢失。
- “全部做一下”“都修了”仍只做范围内的 Fix。此时开工前用一两句报 Fix 数、预计轮数、Backlog 数与触发条件，不等确认。用户看过条件又点名某条 Backlog 才按 [明确点名](references/ledger.md#重开和明确点名) 处理。

### 所有分支共用的 Reviewer

通过 `agentic-review-handoff` 发起。未点名时，`review-loop consult` 和 `review-loop run` 的选人参数只传 `--host=<当前产品>`（`claude/codex/grok/agy/cursor/pi`）。脚本按偏好选择，默认 `claude,codex,grok`，不跳过宿主。超时自动换下一位重跑同轮，耗尽才停。用户点名产品或账号、指定长期偏好、遇到超时或异常时读 [Reviewer 选择](references/review.md#reviewer-选择)。`agy` 作为 consult peer 仅限用户点名。

## 4. 有 Fix 就修一批，无 Fix 直接去终态复核

1. **事前 consult**。提供范围、契约、台账、分类、最小方案与验证。用证据处理分歧。Reviewer 新提的问题同样准入。仍有 Fix 才按第 1 步核对的 Goal 归属继续。若无则去终态复核。每轮只做一个最小内聚批次，每行改动须对应范围内已确认的 Fix。
2. **修改和验证**。行为改变补回归测试，纯结构变化用现有或最小测试证明公共行为不变。先针对性验证，再按影响面与项目规则跑测试、typecheck、build。已有同类 `Fixed` 时按 [第二次同类修复](references/ledger.md#第二次同类修复) 补结构检查，首例不加。
3. **独立复审**。若显式 `completion=review`、有待决 packet 或需恢复历史评审，先读 [复审恢复](references/review.md#复审恢复)。`BLOCKED` 只修经核实的发现。默认 `completion=pass` 时，`PASS_WITH_CONCERNS` / `concerns_require_fix` 的范围内问题按普通 Fix 处理。记录 Fix Completion 并自动续审，不二次询问，不自动接受或改写 verdict。
4. **核实复审结果**。等 `PASS` / `NO_FINDINGS` 或显式 review 模式下用户合法归档的 Decision Closure。评审包无 open Fix 且不再待决，才用 `run` / `close` 的 evidence。核实覆盖冻结范围，按原 `baseSha + pathFilter` 重算一致，记为 E2。否则按 [证据失效](references/ownership-and-evidence.md#证据失效) 恢复。
5. **同范围复扫**。本批验证通过且评审已按上一步结束，追加 `Fixed (Architecture)`、`Fixed (Local)` 或 `Fixed (user-override)`，注明 `check: <路径或 none>`。用 E2 回第 2 步，复审和复扫不能并行。

## 5. 终态复核

无 Fix 默认做一次终态 Reviewer consult。仅凭“全是重复项”不能跳过。

- 首轮必做，记 `zero-fix-first-pass`。
- 修后复扫仅在以下条件全满足时复用本轮 verdict，省去这次 consult，记 `duplicate-only`。复审为 `PASS` / `NO_FINDINGS`，复扫无新 fingerprint、无重开项，所有处置已在本轮事前 consult 或 review 中核对。
- 其他复扫都做，记 `post-fix-rescan-zero`。包括用户接受 concerns、缺少任一复用证明的情况。

终态复核只检查分类。若发现 Fix，回到准入和第 4 步。否则即使复用了 verdict，也要以本次扫描前的 `baseSha + pathFilter` 重跑 `review-loop evidence`。只比较 `baseSha + pathFilter + digest`，`coveredPaths` 仅供审计。复扫只比 E2，不能回退 E1。缺字段、重算失败或漂移时按 [证据失效](references/ownership-and-evidence.md#证据失效) 重审或同范围重扫，做不到记 `UNVERIFIED`。

证据匹配、必要验证通过、没有未处理的 Fix 或待决 packet，且改过代码时最终复审覆盖同一 Evidence id，立即返回 `NO_ACTIONABLE_FINDINGS`。不为清空 Backlog 或求安心再扫一次。仅按已核对的 Goal 完成权和宿主规则处理终态。

## 暂停与结果（每次调用）

遇到以下任一情况，在动作前暂停并返回 `HUMAN_GATE`。给出证据、已尝试内容和**唯一**需用户决定的问题。必需命令未跑标 `UNVERIFIED`。

- 破坏性或不可逆操作、生产数据、认证、计费、外部发布、必须扩大范围。
- 同一 Fix 连续两次实施或验证失败，或实施预算用完仍有 Fix。
- 依赖、凭证或环境阻止验证，显式 review 模式待用户决定，交付状态不明、协议 hash mismatch、死锁或评审预算耗尽。

包括中断、额度耗尽和提前返回，每次都交结果块。报告前在台账末尾追加一行 `RUN`，列日期、scope、digest、result、fixed、backlog、rejected。范围摘要在最后一次变更后重算。禁写、无法定位或写入失败时说明，不伪造。所有记录排除凭证、私有数据和评审包正文。若有新经验或 Reject 对维护者有长期价值，按 [经验与记录边界](references/ledger.md#经验与记录边界) 最多写一条经验，提议的 ADR 须用户同意才写。

```text
Architecture Hardening Result
- Scope: <最终文件集、原始定位与 commit/working-tree provenance>
- Hardening Contract: <上述六项>
- Iterations: <已完成实施轮数>
- Result: NO_ACTIONABLE_FINDINGS | HUMAN_GATE | MISSING_DEPENDENCIES | UNVERIFIED
- Architecture Fixed: <Module / Interface / Seam 与验证，或 none>
- Local Fixed: <Implementation 修复与验证，或 none>
- Backlog: <数量、逐项触发条件，未触发不算没做完>
- Rejected: <项目与理由，或 none>
- Candidate Ledger: <fingerprint、处置、重开条件>
- Durable ledger: <路径、带入数、追加数、跳过重复数或无法写入原因>
- Stop reason: <上述原因或 human-gate / missing-dependencies / evidence-drift / 实际中断原因>
- Reviewer evidence: <reviewerFrom、fallbacks、consult、最终 verdict、packet、lifecycle、用户决定或复用依据，未复审填 review not-run>
- Evidence id: <baseSha + pathFilter + digest，另列 coveredPaths 和 sourceRound，未取证注明>
- Verification: <实际命令和结果，或 UNVERIFIED>
- Lessons: <读取、新写或更新项和证据，或 none 及原因>
- Goal: <completed | active-checkpoint | not-created | deferred-conflict>
```
