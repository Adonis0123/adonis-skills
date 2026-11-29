# Goal Gate Examples

High fit authorizes the work under a transcript contract; native Goal mutation still needs explicit Goal authorization or an already-authorized continuation. Medium fit stays on `suggest`; a tripped safety gate drops to `suggest` or `defer`.

## Grok tooling: implicit work adopts without native Goal

User: "I'm in Grok Build. The session has `update_goal`. No goal is active. Work through PLAN.md and don't stop until `pnpm test` passes and `pnpm build` succeeds."

High fit, gate clear, but the user did not request native Goal state. Adopt the contract and continue; do not emit `/goal`, do not call `update_goal` while inactive, and do not claim product Goal is Active.

```text
Goal Gate
- Decision: suggest
- Runtime: grok-tooling
- Goal fit: high
- Objective: Implement every task in PLAN.md until the named validation commands pass.
- Done condition: All PLAN.md tasks are implemented, `pnpm test` passes, and `pnpm build` succeeds.
- Verification: Surface changed files, the test/build commands, and their exit status.
- Constraints: Stay within PLAN.md scope; do not push or commit unless asked.
- Execution strategy: Before implementation, assess plan-task independence, shared context, write overlap, and separate verification; use subagents only when beneficial and keep final integration with the main agent.
- Checkpoints: Report in transcript only while the product Goal is inactive.
- Stop or ask when: PLAN.md is ambiguous, validation needs unavailable credentials, or a destructive action is required.
- Prompt: none
- Next: adopt goal and continue
```

## Grok tooling: explicit Goal request waits for user /goal

User: "I'm in Grok Build. The session has `update_goal`. No goal is active. Set a durable goal and work through PLAN.md until `pnpm test` passes and `pnpm build` succeeds."

High fit, gate clear, and the user explicitly requested native Goal state. Grok has no `create_goal` — durable mode is inactive until the user pastes `/goal`. Emit the contract + copy-ready slash command, set `Next: wait for user /goal`, and **stop**. Do not start PLAN.md work and do not call `update_goal` yet.

```text
Goal Gate
- Decision: set-now
- Runtime: grok-tooling
- Goal fit: high
- Objective: Implement every task in PLAN.md until the named validation commands pass.
- Done condition: All PLAN.md tasks are implemented, `pnpm test` passes, and `pnpm build` succeeds.
- Verification: Surface changed files, the test/build commands, and their exit status.
- Constraints: Stay within PLAN.md scope; do not push or commit unless asked.
- Execution strategy: Before implementation, assess plan-task independence, shared context, write overlap, and separate verification; use subagents only when beneficial and keep final integration with the main agent.
- Checkpoints: After goal is Active, report after each PLAN.md milestone via `update_goal` message.
- Stop or ask when: PLAN.md is ambiguous, validation needs unavailable credentials, or a destructive action is required.
- Prompt: see Recommended /goal below
- Next: wait for user /goal
```

```text
/goal Implement every task in PLAN.md without stopping until pnpm test passes and pnpm build succeeds. Execution strategy: assess dependencies, shared context, write overlap, and independent verification before using subagents; keep final integration with the main agent. Surface each checkpoint with commands and exit codes. Pause for credentials, production data, or destructive actions.
```

One-line truth for the user: `/goal-gate` drafted this contract; paste the `/goal` line above (or say "soft only / no native goal") to continue. Do not call `create_goal` or `get_goal`. After the user activates, work under Active goal and call `update_goal` with checkpoint `message` values; call `completed: true` only after verification evidence proves the done condition; call `blocked_reason` only when genuinely stuck.

## Grok tooling: set-now after user activates /goal

User follows the previous turn by pasting the recommended `/goal …` (or `/goal status` shows Active).

Now work the contract. Checkpoints use `update_goal` messages; completion uses `completed: true` only with surfaced evidence. If `update_goal` returns `Goal is not Active`, stop and re-request `/goal` activation — do not retry complete.

## Grok tooling: soft-adopt exception (user declines native goal)

User: "I'm in Grok. Just do PLAN.md until tests pass — no /goal, soft only."

```text
Goal Gate
- Decision: set-now
- Runtime: grok-tooling
- Goal fit: high
- Objective: Implement every task in PLAN.md until the named validation commands pass.
- Done condition: All PLAN.md tasks are implemented, `pnpm test` passes, and `pnpm build` succeeds.
- Verification: Surface changed files, the test/build commands, and their exit status.
- Constraints: Stay within PLAN.md scope; soft-adopt only — no durable Grok goal.
- Execution strategy: Assess plan-task independence before subagents; main agent keeps final integration.
- Checkpoints: Report in transcript only (no update_goal while inactive).
- Stop or ask when: PLAN.md is ambiguous or a destructive action is required.
- Prompt: none (user declined durable /goal)
- Next: adopt goal and continue
```

Never call `update_goal` while inactive, even on soft-adopt.

## Grok slash: copy-ready Chinese prompt

User: "帮我写一个 Grok /goal，我想做一个本地待办 App，先给能直接复制的版本。"

```text
Goal Gate
- Decision: suggest
- Runtime: grok-slash
- Goal fit: high
- Objective: Build a first-version local personal todo app MVP.
- Done condition: The local app runs and the core add/list/complete todo workflow is proven with runtime evidence.
- Verification: Surface project commands, local run output, and browser evidence for the workflow.
- Constraints: No accounts, paid services, production deploy, or cloud sync.
- Execution strategy: Assess decomposability before implementation; keep final integration with the main agent.
- Checkpoints: Report after inspection, first runnable workflow, and final verification.
- Stop or ask when: Credentials, deployment, or product-scope decisions are required.
- Prompt: see Recommended /goal below
- Next: provide prompt
```

```text
推荐执行版（中文，可直接复制）
/goal 创建第一版本地待办 App MVP；先读取项目已有命令和约束，若无现有项目则创建最小本地 Web 应用，实现添加、列表、完成/取消完成待办的核心流程。
验证：运行项目最小相关检查，启动本地应用，在浏览器走通新增、列表、完成待办，并用命令输出或截图作为证据。
约束：不接入账号、云同步、付费服务或生产部署。
边界：只写入新项目目录，或只修改与待办核心流程直接相关的文件。
执行编排：开始前评估依赖、共享上下文、写入冲突与独立验证能力再决定是否用 subagent；主 agent 负责最终集成验证。
迭代策略：先做可运行核心流程，最多 3 轮聚焦改进。
完成条件：本地核心待办流程可运行且验证证据已展示。
暂停条件：需要凭证、付费、生产部署或产品范围决策时暂停。

默认选择理由：本地 MVP 最快验证核心流程，并避开账号与云端风险。
```

Note: `/goal` in Grok is available when the goal feature is enabled and `update_goal` is in the toolset. Management: `/goal status` | `pause` | `resume` | `clear`.

## Grok tooling: active goal already present

User: "I'm in Grok. A goal is already active for the search-indexing refactor. Set a new goal to finish the pagination rewrite."

```text
Goal Gate
- Decision: defer
- Runtime: grok-tooling
- Goal fit: high
- Objective: Finish the pagination rewrite with validation evidence.
- Done condition: Pagination rewrite complete and agreed checks pass.
- Verification: Surface active-goal status, proposed objective, and validation output once approved.
- Constraints: Do not clear, complete, or replace the active goal without user approval.
- Execution strategy: n/a until the active-goal decision is resolved.
- Checkpoints: n/a
- Stop or ask when: A goal is already active.
- Prompt: none
- Next: ask approval
```

Ask whether to continue the active goal, mark it complete via `update_goal` only if truly done, `/goal pause|resume|clear`, or replace after clear. Do not call `update_goal(completed=true)` on the wrong objective.

## Codex slash: vague Chinese app prompt

User: "帮我写一个 Codex /goal，我想做一个本地记账 App，先给能直接复制的版本。"

The user wants a prompt, not immediate execution. Use conservative defaults and make the first `/goal` copy-ready.

```text
Goal Gate
- Decision: suggest
- Runtime: codex-slash
- Goal fit: high
- Objective: Build a first-version local personal budgeting app MVP.
- Done condition: The local app runs and the core add/view/edit transaction workflow is proven with runtime evidence.
- Verification: Surface discovered project commands, local run output, screenshots or browser evidence for the workflow, and any skipped checks.
- Constraints: No account system, paid services, production deployment, bank integration, or real financial advice.
- Execution strategy: Assess decomposability before implementation; delegate only bounded, independently verifiable work and keep final integration with the main agent.
- Checkpoints: Report after project inspection, first runnable workflow, and final verification.
- Stop or ask when: Credentials, bank APIs, deployment, regulated financial advice, or unclear data ownership is required.
- Prompt: see Recommended /goal below
- Next: provide prompt
```

```text
推荐执行版（中文，可直接复制）
/goal 创建第一版本地个人记账 App MVP，先读取项目已有命令和约束；如果没有现有项目，就创建最小本地 Web 应用，实现添加、查看、编辑和删除一笔收支记录的核心流程。
验证：运行项目提供的最小相关检查，启动本地应用，在浏览器中完整走通新增、查看、编辑、删除收支记录流程，并用命令输出、日志或截图作为证据。
约束：不接入真实银行、支付、账号系统、云同步、生产部署或金融建议；不保存真实敏感财务数据。
边界：只写入新项目目录，或只修改现有项目中与记账核心流程直接相关的文件。
执行编排：开始实现前结合任务复杂度、依赖、共享上下文、写入冲突和独立验证能力判断是否使用 subagent；主 agent 负责审查结果和最终集成验证，不适合或不支持时退化为单 agent。
迭代策略：先做可运行核心流程，再根据检查结果和浏览器证据做最多 3 轮聚焦改进；同一错误连续失败 2 次后换日志、控制台或文档证据来源。
完成条件：本地核心记账流程可运行，验证证据已展示，检查通过或缺失配置已明确说明。
暂停条件：需要真实银行接口、账号凭证、付费服务、生产部署、法律/金融判断、敏感真实数据或产品范围决策时暂停。

默认选择理由：先做本地 MVP 能最快验证核心记账流程，同时避开账号、银行接口和生产数据风险。
```

## Codex tooling: implicit work adopts without native Goal

User: "I'm in Codex with goal tooling. No goal is active. Work through PLAN.md and don't stop until `pnpm test` passes and `pnpm build` succeeds."

High fit and the safety gate is clear, but the user did not request native Goal state. Adopt the contract and continue; do not call `create_goal` or claim product Goal is Active.

```text
Goal Gate
- Decision: suggest
- Runtime: codex-tooling
- Goal fit: high
- Objective: Implement every task in PLAN.md until the named validation commands pass.
- Done condition: All PLAN.md tasks are implemented, `pnpm test` passes, and `pnpm build` succeeds.
- Verification: Surface changed files, the test/build commands, and their exit status.
- Constraints: Stay within PLAN.md scope; do not push or commit unless asked.
- Execution strategy: Before implementation, assess plan-task independence, shared context, write overlap, and separate verification; use installed subagent orchestration only when it helps, with the main agent retaining final integration responsibility.
- Checkpoints: Report after each PLAN.md milestone in the transcript.
- Stop or ask when: PLAN.md is ambiguous, validation needs unavailable credentials, or a destructive action is required.
- Prompt: none
- Next: adopt goal and continue
```

## Codex tooling: explicit set-now

User: "Set a goal to finish PLAN.md and keep going until validation passes."

Here the user explicitly authorizes native Goal creation, so the runtime action differs from the implicit-work example.

```text
Goal Gate
- Decision: set-now
- Runtime: codex-tooling
- Goal fit: high
- Objective: Implement PLAN.md until the required validation commands pass.
- Done condition: Every PLAN.md acceptance criterion is implemented and the named validation commands exit 0.
- Verification: Surface changed files, validation commands, exit status, and any skipped checks.
- Constraints: Follow PLAN.md scope; do not push or commit unless explicitly asked.
- Execution strategy: Assess single-agent versus delegated execution from plan dependencies and write boundaries; parallelize only independent non-conflicting tasks and keep final verification with the main agent.
- Checkpoints: Report after each plan milestone.
- Stop or ask when: PLAN.md is ambiguous, validation requires unavailable credentials, or a destructive action is needed.
- Prompt: none
- Next: create goal
```

## Codex tooling: safety gate holds (auth)

User: "Migrate our auth module from server sessions to JWT across the Node backend. Set this up to run to completion."

High fit and tooling is available, but auth work trips the safety gate, so do not auto-create the goal — ask first.

```text
Goal Gate
- Decision: suggest
- Runtime: codex-tooling
- Goal fit: high
- Objective: Migrate auth from server sessions to JWT while preserving behavior.
- Done condition: Migration complete, auth tests pass, and no unrelated files change.
- Verification: Surface git diff summary plus the exact auth test command and passing output.
- Constraints: Auth-sensitive change — keep scope tight; do not weaken token validation or session handling without review.
- Execution strategy: Decide only after approval; keep security-sensitive integration under main-agent control and delegate only bounded work that inherits all auth constraints and receives independent review.
- Checkpoints: Report after each migration slice.
- Stop or ask when: Auth behavior would change in a way that needs review, or tests fail for an unclear reason.
- Prompt: none
- Next: ask approval
```

Auth, billing, production-data, schema, and other irreversible work stays behind explicit approval even at high fit. Do not call `create_goal` until the user approves.

## Codex tooling: active goal already present

User: "Set a new goal for this refactor."

`get_goal` shows another goal is active.

```text
Goal Gate
- Decision: defer
- Runtime: codex-tooling
- Goal fit: high
- Objective: Refactor the requested module while preserving behavior.
- Done condition: Refactor complete and validation passes.
- Verification: Surface active goal status, the proposed objective, and validation output once approved.
- Constraints: Do not replace or mutate the active goal without user approval.
- Execution strategy: n/a until the active-goal decision is resolved.
- Checkpoints: n/a
- Stop or ask when: A goal is already active.
- Prompt: none
- Next: ask approval
```

Ask whether to continue, complete, block, clear, or replace the active goal before any goal mutation.

## Claude Code slash: auto-adopt

User: "I'm in Claude Code. Implement docs/PLAN.md and keep going until `pnpm test` passes and the app builds. I'm stepping away — finish it and show me the evidence."

High fit, gate clear, but Claude Code has no goal API. So adopt the contract and keep working. The user did not ask for a reusable prompt, so `Prompt: none`; the block is the contract.

```text
Goal Gate
- Decision: set-now
- Runtime: claude-code-slash
- Goal fit: high
- Objective: Implement docs/PLAN.md.
- Done condition: All acceptance criteria hold, the app builds, and `pnpm test` passes.
- Verification: Surface acceptance-criteria mapping, test/build commands, exit codes, and screenshots of each UI acceptance item if UI changed.
- Constraints: Follow the plan; do not broaden scope; do not push.
- Execution strategy: Assess plan-task independence before implementation; use subagents only for bounded independently verifiable tasks, and keep review, conflict resolution, and final integration verification with the main agent.
- Checkpoints: Report after each acceptance-criteria group.
- Stop or ask when: The plan conflicts with code reality, a destructive operation is needed, or verification cannot run.
- Prompt: none
- Next: adopt goal and continue
```

Claude Code goal evaluators judge from surfaced conversation evidence, so the agent must print the commands and results it wants evaluated as it works.

## Antigravity (`agy-slash`): active session transcript auto-adopt (no native `/goal`)

User: "I'm in an active Antigravity (agy CLI) session with no active `/goal`. Implement docs/PLAN.md and keep going until `pnpm test` and `pnpm build` pass (no need to set a native `/goal`). Do not commit or push."

Antigravity has no agent-callable `create_goal` / `get_goal` / `update_goal` tool, and the user did not ask to activate a native host `/goal`. Self-adopt the contract in the transcript with `Prompt: none` (reporting clearly that completion relies on surfaced transcript verification rather than a host `/goal` stop hook):

```text
Goal Gate
- Decision: suggest
- Runtime: agy-slash
- Goal fit: high
- Objective: Implement every in-scope task in docs/PLAN.md until `pnpm test` and `pnpm build` pass.
- Done condition: All PLAN.md acceptance criteria hold, `pnpm test` passes, and `pnpm build` succeeds in the working tree.
- Verification: Surface the PLAN.md task map, changed files, test/build commands, exit status, and any skipped checks in the transcript.
- Constraints: Stay within PLAN.md scope; do not commit or push; do not invent goal APIs or claim native host `/goal` state; if AGY Plan Mode blocks edits until `exit_plan_mode`, state that constraint instead of claiming writes ran.
- Execution strategy: Assess dependencies, shared context, write overlap, and independent verification before delegating; keep final review and integration verification with the main agent.
- Checkpoints: Report progress and surfaced command results after each PLAN.md milestone.
- Stop or ask when: PLAN.md conflicts with code reality, AGY Plan Mode blocks required edits until `exit_plan_mode`, credentials or destructive work are needed, or verification cannot run.
- Prompt: none
- Next: adopt goal and continue
```

When a user in Antigravity with **no active `/goal`** explicitly asks to start/install a native Goal (instead of plain execution), emit `Decision: set-now`, `Next: wait for user /goal`, and a copyable `/goal ...` prompt compatible with `scripts/lint-goal-prompt.py`, then stop so the user can submit `/goal`. Conversely, when continuing an **already active** `/goal` covering the same objective or a compatible-contained checkpoint, emit `Decision: set-now`, `Next: continue active goal`, `Prompt: none`, never re-emit `/goal`, and surface verification evidence in the transcript for Antigravity's built-in goal stop hook.

## Antigravity (`agy-slash`): prompt-only Chinese `/goal` draft

User: "帮我写一个 Antigravity（agy）可用的 /goal，我想做一个本地待办 App，先给能直接复制的版本，不要现在开始写代码。"

The user wants a copy-ready Antigravity `/goal` prompt without starting execution yet, so use `Decision: suggest`, `Runtime: agy-slash`, and `Next: provide prompt`:

```text
Goal Gate
- Decision: suggest
- Runtime: agy-slash
- Goal fit: high
- Objective: Build a first-version local personal todo app MVP.
- Done condition: The local app runs and the core add/list/toggle todo workflow is proven with runtime evidence.
- Verification: Surface discovered project commands, local run output, and browser or screenshot evidence for the core workflow.
- Constraints: No accounts, paid services, cloud sync, or production deployment; do not start implementation now.
- Execution strategy: Assess task dependencies, shared state, write overlap, and independent verification before using subagents; keep final integration verification with the main agent, or fall back to one agent.
- Checkpoints: Report after project inspection, first runnable workflow, and final verification.
- Stop or ask when: Credentials, paid services, production deploy, or product-scope decisions are required.
- Prompt: see Recommended /goal below
- Next: provide prompt
```

```text
推荐执行版（中文，可直接复制）
/goal 创建第一版本地个人待办 App MVP；先读取项目已有命令和约束，若无现有项目则创建最小本地 Web 应用，实现新增、列表、切换完成和删除待办的核心流程。
验证：运行项目最小相关检查，启动本地应用，在浏览器走通新增、列表、切换完成和删除待办流程，并用命令输出、日志或截图作为证据展示在对话中。
约束：不接入账号体系、云同步、付费服务或生产部署，不更改无关现有配置。
边界：只写入新项目目录，或只修改与待办核心流程直接相关的文件。
执行编排：开始实现前评估任务依赖、共享上下文、写入冲突和独立验证能力后再决定是否使用 subagent；主 agent 保留结果审查与最终集成验证责任，不支持或不适合时退化为单 agent。
迭代策略：先做可运行核心流程，基于检查与浏览器证据做最多 3 轮聚焦改进；同一错误连续失败 2 次后换日志或文档证据来源。
完成条件：本地核心待办流程可运行，验证证据已在对话中展示，相关检查通过或缺失项已明确说明。
暂停条件：需要账号凭证、付费服务、生产部署或产品范围决策时暂停。

默认选择理由：本地 MVP 能最快验证核心待办流程，并避开账号与云端风险。
```

Note: Paste `/goal ...` into the `agy` CLI TUI or Antigravity App composer. Antigravity verifies completion with its built-in stop hook and deliverable audit from surfaced transcript evidence, and starting a new `/goal` cancels any previous active goal in that conversation.

## Antigravity (`agy-slash`): explicit native `/goal` request waits for user

User: "I'm in Antigravity (`agy` CLI) with no active `/goal`. Start a native `/goal` to implement docs/PLAN.md until `pnpm test` and `pnpm build` pass. Do not commit or push."

Antigravity has no `create_goal` tool and no `--goal` CLI flag — native goal mode (stop hook + deliverable audit) activates only when the user submits `/goal`. Emit the block and the copy-ready `/goal` right below it, set `Next: wait for user /goal`, and **stop** without starting implementation.

```text
Goal Gate
- Decision: set-now
- Runtime: agy-slash
- Goal fit: high
- Objective: Implement every in-scope task in docs/PLAN.md until `pnpm test` and `pnpm build` pass.
- Done condition: All docs/PLAN.md acceptance criteria hold, `pnpm test` passes, and `pnpm build` succeeds in the working tree.
- Verification: Surface the PLAN.md deliverable checklist, changed files, test/build commands, and exit status in the transcript for Antigravity's deliverable audit.
- Constraints: Stay within docs/PLAN.md scope; do not commit or push; do not invent goal APIs or `--goal` CLI flags.
- Execution strategy: Assess dependencies, shared context, write overlap, and independent verification before delegating to subagents; keep final review and integration verification with the main agent.
- Checkpoints: Report progress and command output after each docs/PLAN.md milestone (or pair `/schedule` if periodic updates are wanted).
- Stop or ask when: PLAN.md conflicts with code reality, AGY Plan Mode blocks edits until `exit_plan_mode`, credentials or destructive work are needed, or verification cannot run.
- Prompt: see Recommended /goal below
- Next: wait for user /goal
```

```text
/goal Implement every in-scope task in docs/PLAN.md until pnpm test and pnpm build pass in the working tree.
Verification: Run pnpm test and pnpm build after changes, and surface the PLAN.md deliverable map, changed files, commands, and exit codes in the conversation.
Constraints: Stay within docs/PLAN.md scope; do not commit, push, or change unrelated files.
Boundaries: Only edit files referenced by docs/PLAN.md; never touch secrets, CI, or deployment config.
Execution strategy: Before implementation, assess dependencies, shared context, write overlap, and independent verification to decide whether subagents help; keep the main agent accountable for review and final integration verification, falling back to single-agent execution when needed.
Iteration policy: At most 3 focused fix rounds per failure; after 2 failures on the same error, inspect logs or code before retrying.
Stop when: Every docs/PLAN.md deliverable is mapped to passing pnpm test and pnpm build evidence in the transcript.
Pause if: PLAN.md is ambiguous, AGY Plan Mode blocks required edits, or credentials, production data, or destructive actions are required.
```

One-line truth for the user: `/goal-gate` drafted the contract; paste the `/goal` above into the `agy` prompt to activate Antigravity's native goal mode (or reply "soft only / no native goal" to proceed without the host stop hook).

## Antigravity (`agy-slash`): active goal already present

User: "In this Antigravity session a `/goal` for search indexing is already active. Start a new `/goal` for pagination now."

Never emit a new `/goal` silently when an Active Goal exists, because starting a new `/goal` cancels the previous active goal in that conversation. Emit `Decision: defer`, `Runtime: agy-slash`, `Next: ask approval`, `Prompt: none`, and ask whether to continue the active goal, cancel it first, or replace it with a new `/goal`.

```text
Goal Gate
- Decision: defer
- Runtime: agy-slash
- Goal fit: high
- Objective: Complete the pagination work with verified checks.
- Done condition: Pagination changes complete and agreed checks pass with surfaced evidence.
- Verification: Surface active-goal decision, changed files, and validation output once approved.
- Constraints: Do not emit a replacement `/goal` silently while the search-indexing goal is still active.
- Execution strategy: n/a until the active-goal decision is resolved.
- Checkpoints: n/a
- Stop or ask when: An Antigravity `/goal` is already active in this conversation.
- Prompt: none
- Next: ask approval
```

Ask whether to continue the search-indexing goal, tell the agent to stop/cancel it first, or submit a new `/goal` knowing it cancels the active one.

## Cursor CLI: auto-adopt in the current chat

User: "I'm in Cursor CLI Agent mode. Implement docs/PLAN.md and keep going until `pnpm test` and `pnpm build` pass. Do not commit or push."

Cursor CLI has no verified product `/goal` or goal API. Explicit Cursor intent wins even when the selected model is Grok or Claude. High fit and a clear safety gate still use `set-now`, but activation is a soft adoption in the current chat:

```text
Goal Gate
- Decision: set-now
- Runtime: cursor-cli
- Goal fit: high
- Objective: Implement every in-scope task in docs/PLAN.md until the named validation commands pass.
- Done condition: Every PLAN.md acceptance criterion is implemented, `pnpm test` passes, and `pnpm build` succeeds.
- Verification: Surface the PLAN.md task map, changed files, commands, exit codes, and relevant logs.
- Constraints: Stay within PLAN.md scope; do not commit or push; do not claim product Goal activation.
- Execution strategy: Assess dependencies, shared state, write overlap, and independent verification before delegation; keep final integration with the main agent.
- Checkpoints: Report after plan inspection, each milestone, and final validation in this chat.
- Stop or ask when: The plan is missing or ambiguous, credentials or destructive work are required, or verification cannot run.
- Prompt: none
- Next: adopt goal and continue
```

Continue the work immediately. Do not emit `/goal`, ask the user to paste a prompt back, or call `get_goal`, `create_goal`, or `update_goal`. The contract is durable only through the Cursor chat transcript.

## Cursor CLI: resume the adopted contract

User resumes the same chat with an installed CLI option: `cursor-agent --resume [chatId]` selects a chat and uses the supplied ID when present, `cursor-agent --continue` or `cursor-agent resume` restores the most recent chat, and `cursor-agent ls` opens chat selection. Then they ask to continue the unfinished PLAN.md work.

```text
Goal Gate
- Decision: set-now
- Runtime: cursor-cli
- Goal fit: high
- Objective: Continue the exact PLAN.md contract already present in this chat.
- Done condition: The prior contract's full done condition is proven.
- Verification: Continue surfacing checkpoint and terminal evidence in this chat.
- Constraints: Preserve the prior scope and write boundaries; do not claim a product Goal is Active.
- Execution strategy: Continue the prior strategy; reassess only if code or task dependencies changed.
- Checkpoints: Continue the prior checkpoint cadence.
- Stop or ask when: The resumed transcript lacks the contract, the requested objective conflicts, or a prior pause condition fires.
- Prompt: none
- Next: continue adopted goal
```

Chat resume restores conversation context; it does not create or restore product goal state. Do not draft a second contract when the exact one is already in the resumed transcript.

## Cursor CLI: prompt only

User: "Write a Cursor CLI goal prompt for docs/design.md. I want to review it before running."

Use `Decision: suggest`, `Runtime: cursor-cli`, and `Next: provide prompt`. Provide a complete plain prompt with verification, constraints, boundaries, execution strategy, iteration, done, and pause conditions. Do **not** prefix it with `/goal`; Cursor's `/` skill invocation is not product goal activation.

## Claude Code slash: prompt only (user wants to review)

User: "Generate a Claude Code /goal prompt for implementing docs/design.md. I want to review it before running."

The user asked to review first, so hand back the prompt instead of adopting it.

```text
Goal Gate
- Decision: suggest
- Runtime: claude-code-slash
- Goal fit: high
- Objective: Implement docs/design.md.
- Done condition: All acceptance criteria hold, the app builds, and the specified tests pass.
- Verification: Surface acceptance-criteria mapping, test/build commands, exit codes, and screenshots of each UI acceptance item if UI changed.
- Constraints: Follow the design doc; do not broaden scope; do not push.
- Execution strategy: Assess whether the plan contains bounded independently verifiable tasks; delegate only when useful and keep the main agent responsible for synthesis and final verification.
- Checkpoints: Report after each acceptance-criteria group.
- Stop or ask when: The doc conflicts with code, a destructive operation is needed, or verification cannot run.
- Prompt: /goal Implement docs/design.md without stopping until every acceptance criterion is satisfied, the app builds, and the tests pass. Execution strategy: Before implementation, assess dependencies, shared context, write overlap, and independent verification to decide whether subagents help; keep the main agent responsible for synthesis and final verification. After each checkpoint, report what changed, what evidence was produced, what remains, and whether the done condition is met. Stop and ask if the doc conflicts with the code, verification is blocked, or a destructive action would be required.
- Next: provide prompt
```

## Codex slash: prompt for reuse

User: "Give me a Codex /goal prompt to improve `prompts/support-agent.md` until `pnpm eval:prompt -- --suite support-agent` reaches at least 0.92."

```text
Goal Gate
- Decision: suggest
- Runtime: codex-slash
- Goal fit: high
- Objective: Improve prompts/support-agent.md until the support-agent eval reaches at least 0.92.
- Done condition: `pnpm eval:prompt -- --suite support-agent` reaches 0.92, or further changes require product guidance.
- Verification: Surface each eval command, score, failing cases reviewed, and final diff summary.
- Constraints: Keep prompt edits minimal and do not change eval fixtures unless explicitly approved.
- Execution strategy: Delegate independent eval analysis only when it reduces context pressure; keep prompt edits serialized and final score/diff verification with the main agent.
- Checkpoints: Report after each eval run.
- Stop or ask when: The target cannot be reached without changing policy, product behavior, or eval fixtures.
- Prompt: see Recommended /goal below
- Next: provide prompt
```

```text
/goal Optimize prompts/support-agent.md until `pnpm eval:prompt -- --suite support-agent` reaches at least 0.92.
Verification: Run `pnpm eval:prompt -- --suite support-agent` after each focused change; surface the score, failing cases reviewed, and final diff summary.
Constraints: Keep prompt edits minimal; do not change eval fixtures, product behavior, or policy unless explicitly approved.
Boundaries: Write only prompts/support-agent.md; treat eval fixtures and runner code as read-only.
Execution strategy: Assess whether independent read-only eval analysis would reduce context pressure; delegate only when it does, serialize prompt edits, and keep final score/diff verification with the main agent.
Iteration policy: Run at most 5 focused edit/eval rounds; after two rounds with no score improvement, inspect failure clusters and change the hypothesis before retrying.
Stop when: The eval score reaches at least 0.92 with surfaced evidence, or no in-boundary prompt change can improve the remaining failures.
Pause if: Reaching the target requires changing policy, product behavior, eval fixtures, credentials, or another file outside the write boundary.
```

The user asked for a prompt to copy, so this stays `suggest` even at high fit.

## Unknown runtime

User: "I might run this in another coding agent. Make the goal portable."

```text
Goal Gate
- Decision: suggest
- Runtime: unknown
- Goal fit: medium
- Objective: Complete the requested refactor with behavior preserved.
- Done condition: Refactor is complete and the agreed validation signal passes.
- Verification: Surface changed files, validation command output, and behavior-parity notes.
- Constraints: No public API changes; no unrelated formatting churn.
- Execution strategy: Assess delegation only if the runtime supports it; otherwise use one agent, and in all cases keep scope review and final behavior-parity verification with the main agent.
- Checkpoints: Report after each logical slice.
- Stop or ask when: The runtime lacks required tools, validation is unavailable, or scope expands.
- Prompt: Complete the refactor until the agreed validation signal passes. Execution strategy: Assess whether delegation helps only when the runtime supports it; otherwise use one agent, while keeping final scope and behavior-parity verification with the main agent. Keep changes scoped, surface each verification result, and stop for ambiguity, unavailable tools, or scope expansion.
- Next: ask approval
```

Capabilities are uncertain, so do not auto-execute even if fit were high.

## Workflow gate already ran

Existing block says `Route: Architecture`, `Runtime skill: architecture-hardening-loop`, `scope=multi-module`, `user-intent=implement`, and `get_goal` shows no active goal.

Scoped `architecture-hardening-loop` plus implement intent is a strong goal-fit signal for a transcript contract, but it does not by itself authorize native Goal creation. With the safety gate clear, adopt and continue unless the user or parent workflow explicitly requested Goal state.

```text
Goal Gate
- Decision: suggest
- Runtime: codex-tooling
- Goal fit: high
- Objective: Complete the multi-module implementation selected by workflow-gate.
- Done condition: All planned modules are implemented and their validation commands pass.
- Verification: Surface per-module validation output and final git diff summary.
- Constraints: Preserve the workflow-gate route; do not broaden scope beyond the plan.
- Execution strategy: Assess bounded-context independence, dependency order, shared state, and write overlap; delegate or parallelize only non-conflicting work and keep aggregate verification with the main agent.
- Checkpoints: Report after each module or bounded context.
- Stop or ask when: The plan proves wrong, modules conflict, or validation is blocked.
- Prompt: none
- Next: adopt goal and continue
```

`workflow-gate` is a signal, not a prerequisite. Do not rerun it unless the user is asking for route selection rather than goal selection.
