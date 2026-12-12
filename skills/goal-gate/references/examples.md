# Worked examples

## One plan, different actions

“Work through PLAN.md until pnpm test and pnpm build pass.” In Codex with Goal tools, a clear scope, no active Goal and no request to set one, start work after this block:

```text
Goal Gate
- Decision: suggest
- Runtime: codex-tooling
- Goal fit: high
- Objective: Implement every PLAN.md item in the working tree.
- Done condition: All items verified, pnpm test and pnpm build both exit 0.
- Verification: Map items to changed files and checks. Show commands, results and any required page evidence.
- Constraints: Only PLAN.md work. No commit, push or deployment.
- Execution strategy: Assess dependencies, shared state, overlapping writes and separate checks. Work solo unless independent tasks justify delegation. Main agent reviews, resolves conflicts and verifies integration.
- Checkpoints: Report after each milestone and the final run.
- Stop or ask when: The plan conflicts with observed behavior, proof is unavailable or an unapproved risky step is required.
- Prompt: none
- Next: adopt goal and continue
```

Only the differences for the same plan are shown here. Use the complete block in a response.

- **Codex**. “$goal-gate 确认，可以开始做了” after agreement → `set-now / create goal`. Check current state first. A scoped Architecture hardening route alone retains the implicit case above.
- **Grok**. Task only with `update_goal` → `grok-tooling`, same implicit decision. “Soft only” changes it to `set-now` without changing Next. For explicit activation use the handoff below. After verified activation, continue the same Goal and report checkpoint messages.
- **Claude Code**. “I'm stepping away. Finish it.” → `claude-code-slash`, `set-now`, start and surface evidence in chat. No prompt to paste back.
- **Antigravity**. Work alone → `agy-slash`, `suggest`. “Use goal-gate to implement” or “不要原生 goal” → `set-now`. All three adopt in chat. Only user activation establishes an active Goal and audit hook. For an already active matching Goal, continue with proof for its audit.
- **Cursor CLI**. Even with a Grok model → `cursor-cli`, `set-now`. On resuming that exact chat and contract use `continue adopted goal`, with the same test and build requirements. For review only, return plain text and explain chat continuity.
- **Unknown host**. “Make the contract portable” → `suggest / provide prompt` as plain text. “Run it in this unidentified agent” → `suggest / ask approval`. Do not guess a command.

## When to hold

- “Migrate sessions to JWT.” The impact on login and token validation lacks approval. Use `defer / ask approval`, propose checking behavior parity and auth tests. Already-approved temporary parser tests can run within their isolated scope.
- “Start pagination now” while search indexing is active → `defer / ask approval`, `Prompt: none`. Ask how to handle indexing. Never mark it done to free the slot. In agy explain that replacement cancels it.
- The authorized release Goal includes core hardening **and** a later audit. Finishing core → `set-now / continue active goal`. Report the checkpoint without dropping the audit or closing the parent.

## Grok Build native handoff

“Set a durable goal for PLAN.md.” With inactive Grok tooling, use `set-now / wait for user /goal` and point to the draft.

```text
/goal Implement all PLAN.md items with passing pnpm test and pnpm build in the working tree.
Verification: Run both commands and show exit codes, changed files and each item's evidence in chat.
Constraints: Preserve behavior outside the plan. Do not commit or push.
Boundaries: Edit only implementation and tests required by PLAN.md. Leave credentials and deployment files alone.
Execution strategy: Assess dependencies, shared state, overlapping writes and independent checks before using subagents. Default to one agent. The main agent reviews and verifies integration.
Iteration policy: Report each milestone. After two identical failures inspect new logs before a third and final attempt.
Stop when: Every item is proven and both commands exit 0.
Pause if: Scope conflicts, credentials, production access, destructive changes or exhausted retries prevent progress.
```

Submit the command with the Goal feature enabled and `update_goal` available, or choose soft-only work.

## Grok Chinese draft

“帮我写一个 Grok /goal，我想做一个本地待办 App，先给能直接复制的版本。” Use `grok-slash`, `suggest / provide prompt`.

推荐执行版（中文，可直接复制）

```text
/goal 在本地待办应用实现新增、列出、完成和取消完成，逐项验证操作结果。
验证：读取项目命令，运行测试并启动应用，在浏览器逐项操作，展示结果和截图。
约束：不接入账号、云同步或付费服务，不部署。
边界：只改待办核心流程和相关测试。新项目只写本地项目目录。
执行编排：评估依赖、共享状态、写入冲突与独立验证成本。默认单 agent。确有独立任务才分派，主 agent 负责复核和集成验证。
迭代策略：逐项报告。最多修正三轮，同一错误两次后查日志再试。
完成条件：四项操作均符合预期，测试通过并展示了证据。
暂停条件：需要凭据、付费、实际部署、扩大范围或三轮后仍失败。
```

默认选择理由：先用本地数据验收四项操作，无需申请账号。Grok 需启用目标功能，并能使用 `update_goal`。

## Codex Chinese draft

“帮我写一个 Codex /goal，我想做一个本地记账 App，先给能直接复制的版本。” Use `codex-slash`, `suggest / provide prompt`.

推荐执行版（中文，可直接复制）

```text
/goal 在本地记账应用中用虚构数据走通新增、查看、编辑和删除一笔收支记录的流程。
验证：先查项目命令，运行相关测试并启动应用，用浏览器逐项操作，展示命令结果和截图。
约束：不保存真实财务数据，不接银行、支付、云同步或账号，不部署。
边界：只写本地项目的记账功能及其测试，不改公共配置。
执行编排：评估任务复杂度、依赖、共享状态、写入冲突与独立验证能力，仅分派互不干扰的工作。主 agent 负责审查并验证集成，条件不足时用单 agent。
迭代策略：每轮展示失败项和修改依据，最多三轮。同一错误连续两次后先查控制台或日志。
完成条件：四项操作都有对应结果，所需测试全部通过且证据已展示。
暂停条件：需要真实数据、凭据、金融判断、付费或部署，或缺少必需验证条件、超过重试上限。
```

默认选择理由：虚构记录可以验证完整流程，也能避免接触真实账目。

## Claude Code design review

“Write a /goal for docs/design.md with at most five rounds. I will review it first.” Use `claude-code-slash`, `suggest / provide prompt`.

```text
/goal Implement every docs/design.md acceptance item with passing project tests, build and page checks shown in this conversation.
Verification: Discover and run the project's test and build commands. Show results and screenshots for each affected page state.
Constraints: Preserve unrelated behavior. No commit, push or deploy.
Boundaries: Only edit the components and tests implementing docs/design.md.
Execution strategy: Assess dependencies, shared components, write conflicts and separate verification before using subagents. Work solo when coupled. The main agent reviews and verifies integration.
Iteration policy: Report each group of checks. Limit fixes to five rounds. On repeated failure inspect new browser or test evidence.
Stop when: Each item has passing evidence including tests, build and page checks.
Pause if: The spec conflicts with observed behavior, a required check is unavailable, or five rounds fail.
```

## Codex score target

For a reusable Codex prompt, use `codex-slash`, `suggest / provide prompt`. A score plateau is a pause, never a passing score.

```text
/goal Improve prompts/support-agent.md until pnpm eval:prompt -- --suite support-agent scores at least 0.92 without changing fixtures.
Verification: Run the named command after each focused change. Show scores, failing cases and the final diff.
Constraints: Preserve policy and product behavior.
Boundaries: Write only prompts/support-agent.md. Treat fixtures and the runner as read-only.
Execution strategy: Assess whether independent read-only analysis warrants subagents. Serialize edits to the shared prompt. The main agent reviews results and verifies the final score, working solo if needed.
Iteration policy: Try at most five rounds. After two flat scores examine failure clusters and revise the hypothesis.
Stop when: The verified score reaches 0.92 or higher with the fixtures unchanged.
Pause if: No in-scope fix remains, five rounds fail, or improvement needs a policy, fixture or permission change.
```

## Antigravity Chinese draft

“帮我写一个 Antigravity（agy）可用的 /goal，我想做一个本地待办 App，先给能直接复制的版本，不要现在开始写代码。” Use `agy-slash`, `suggest / provide prompt`.

推荐执行版（中文，可直接复制）

```text
/goal 在本地待办应用中实现新增、列出、切换完成和删除，逐项展示验收证据。
验证：先查已有脚本，运行检查并启动应用，在浏览器走通四项操作，展示截图、修改文件和命令退出码。
约束：不接账号、云服务或付费接口，不发布。
边界：只改本地待办流程和相关测试，不动其他配置。
执行编排：评估依赖、共享数据、写入范围和独立检查。只有互不影响的工作才分派，否则用单 agent。主 agent 负责审查和集成验证。
迭代策略：每项完成后报告。最多三轮，同一错误连续两次后先查日志。
完成条件：四项操作及相关检查均已通过，证据逐项展示在对话中。
暂停条件：需要凭据、部署、付费、扩大范围或三轮仍未通过。
```

默认选择理由：本地应用便于逐项复查。把命令粘贴到 `agy` 交互界面或 Antigravity App 输入框。新目标会取消这段对话中已有的目标。

## Antigravity native handoff

“Start a native /goal. Do not commit or push.” With no active Goal use `agy-slash`, `set-now / wait for user /goal`.

```text
/goal Implement every docs/PLAN.md item with passing pnpm test and pnpm build and show the evidence in this conversation.
Verification: Run both commands. Report each deliverable, changed files, exit codes and relevant page evidence.
Constraints: Do not commit, push or deploy.
Boundaries: Only edit files needed by docs/PLAN.md. Leave credentials and unrelated configuration untouched.
Execution strategy: Assess dependencies, shared state, write overlap and separate checks before using subagents. Fall back to one agent. The main agent reviews and verifies integration.
Iteration policy: Report each milestone. Try up to three focused fixes per failure, changing evidence source after two identical errors.
Stop when: Every deliverable is proven and both commands exit 0.
Pause if: Plan Mode prevents writes, approval is needed, a required check is unavailable or the retry limit is reached.
```

Submitting this in the `agy` CLI TUI or App composer activates the audit and cancels any previous Goal in that conversation. Submit it or choose soft-only work.

## Portable sequential migration

For an explicitly requested portable `/goal`, use `unknown`, `suggest / provide prompt`. Supply text for compatible hosts only.

```text
/goal Validate a sequential SQLite migration on a disposable local copy, proving rollback at every version.
Verification: Inspect project migration commands. Run each upgrade, rollback and re-apply in order. Show schema and data checks for each version.
Constraints: No production access, real user data or irreversible operations on originals.
Boundaries: Edit only the scoped migration files and local rollback tests. Use a disposable test database.
Execution strategy: Assess shared files, serial version dependencies and coupled rollback checks. The main agent is responsible for running and verifying each step in order. Use one agent unless isolated read-only research helps.
Iteration policy: Report per version. On a failed rollback inspect the log and retry once on a clean copy.
Stop when: All versions have recorded passing upgrade, rollback and re-apply checks.
Pause if: Ordering is unclear, the copy is unsafe, a rollback still fails or production access is required.
```
