---
name: goal-gate
description: "Gate whether a coding task needs a durable, verifiable goal contract. Review, draft, start, continue or close it for Codex, Grok, Claude Code, Antigravity (agy), Cursor CLI and others. Use for goal requests (设个 goal, 写一个 /goal, 用 goal 管起来) or long autonomous work with one checkable outcome. Skip one-offs, backlogs, OKRs, reminders and token-budget-only edits."
metadata:
  author: adonis
  version: "2.5.0"
---

# Goal Gate

**“Finish PLAN.md until tests and build pass.”** For authorized high-fit work with runnable checks, no safety hold and no existing Goal or Goal instructions, emit one block and start this turn.

- `Next: adopt goal and continue`, `Prompt: none`. Use `Decision: suggest` on Codex/Grok tooling and agy, `set-now` on Claude Code, Cursor CLI and Codex/Grok slash.
- Skip Goal calls, prompt drafting and approval rounds. A chat contract never activates product Goal mode.

Reuse injected instructions and current evidence. Native changes need explicit authority. Read at most one targeted reference per action.

## Runtime

Use the first match per requested destination. Target beats current host, host beats model. Never borrow another host's tools or fields.

- Cursor CLI / `cursor-agent` → `cursor-cli` wins over Grok/Claude models and ambient Goal tools, including `get_goal` and `create_goal`.
- Antigravity CLI/App/IDE/extensions → `agy-slash`. Claude Code → `claude-code-slash`.
- Codex or Grok prompt-only requests, even with tools → `codex-slash` or `grok-slash`. Same for these hosts without Goal tools.
- `get_goal`, `create_goal` or status-only `update_goal` → `codex-tooling`. Grok Build's `update_goal` (`message`, `completed`, `blocked_reason`) → `grok-tooling`. Default a lone `update_goal` to Grok only when neither host nor schema contradicts it. Confirm capabilities before calling.
- Portable drafts or no reliable host/tool evidence → `unknown`.

## Exceptions in order

Stop at the first decision. Fit never grants permission. Use `high` for one independently achievable multi-step outcome with evidence and pause conditions, `medium` for loose but bounded cleanup, `low` for one-offs (e.g. a single-file edit following a known convention) or no durable end state.

1. **Workflow**. Reuse any Workflow Gate without rerunning or changing it. Route question or unresolved `Route: Challenge` → `defer / route elsewhere`. Keep pending `grilling` low until the thesis/spec is confirmed, then reassess. Diagnose-only `Route: Architecture` without a Goal request → `none / continue without goal`, low, stop after the report. Scoped `architecture-hardening-loop`, long `systematic-debugging` and broad `verification-before-completion` raise fit. Direct, small Light and Review-Handoff lower it.
2. **Text only** → `suggest / provide prompt`. Follow [drafting and validation](references/copy-ready-goals.md). Lint slash drafts only. Cursor gets plain text. An explicitly requested portable `/goal` is text for compatible hosts only. For fit advice alone give only a recommendation (`suggest / ask approval` before activation, `none / continue without goal` if low). Neither intent permits state lookup or task execution.
3. **Safety hold** → `defer / ask approval`. Check effects against authorized paths and environment. Goal intent alone never approves auth changes, billing, production data access, destructive or irreversible actions, or breaking schema changes. Allow safe read-only diagnosis and approved isolated tests. Default low-risk details. Hold new execution for unresolved scope, impossible verification or Ask/Plan restrictions except agy Plan Mode. Name the gap. Continue independent safe work or report an existing blocker.
4. **Ownership**. Before Codex creation or management use one fresh `get_goal` result when available. Match objective, frozen scope, full Done and owner. A contained checkpoint needs parent authorization, scope and Done covering it. Report its progress only. The parent owner retains closure. A failed state read, conflict, uncertain ownership or unfinished Goal blocking creation (even paused or blocked) → `defer / ask approval`, no replacement prompt. Ask how to proceed (continue, complete with proof, block, pause, clear or replace as supported). A new agy `/goal` cancels the current one.
5. **Authorized match**. For completion, blocking, pause or recovery check [runtime actions](references/runtime-actions.md). Use `set-now / report via update_goal` only when supported and due. Otherwise `set-now / continue active goal`, never restart. Report Codex progress in chat, Active Grok progress via `message`. For the exact contract in a resumed Cursor chat use `set-now / continue adopted goal`. See runtime actions for resume options.
6. **New work**. Low → `none / continue without goal`. Unknown execution host → `suggest / ask approval` with a portable contract only. Medium → `suggest / provide prompt`. Give a concise draft and continue authorized work unless the caller requires a pause. High follows the opening default unless explicitly directed below.

High-fit agy tasks with no active or requested native Goal keep `adopt goal and continue` and `Prompt: none` in Plan Mode. If edits require `exit_plan_mode`, state the limit. Never make or claim blocked edits.

## Explicit high-fit execution

Use `set-now`. A native opt-out (“soft only”, “不要原生 goal”) always selects `adopt goal and continue`. Creation requires a direct Goal request, an affirmative `$goal-gate` / `/goal-gate` execution invocation or an authorized Goal-owning parent.

- Codex tooling → `create goal` only after `get_goal` confirms no unfinished Goal. Call `create_goal` with objective and checks, then work. Omit `token_budget` unless requested. If creation is unavailable or fails, report the limitation without retrying blindly.
- Grok tooling or **explicit native** agy `/goal` → `wait for user /goal`. Put the [copy-ready /goal](references/copy-ready-goals.md) directly below the block, explain submission or soft opt-out and stop. No implementation or claim of activation.
- agy task via goal-gate alone, Cursor CLI, Claude Code and Codex slash → `adopt goal and continue`. Grok slash → `provide prompt` unless direct work is also authorized. If native activation is required but unavailable, explain the limit and offer a supported handoff without starting substitute work.

## Output and proof

Emit one concise block per target, then follow Next. Use `n/a` where inapplicable. Default to `Prompt: none` unless drafting or handing off.

```text
Goal Gate
- Decision: <none | suggest | set-now | defer>
- Runtime: <selected runtime>
- Goal fit: <low | medium | high>
- Objective: <source and outcome>
- Done condition: <all acceptance items and checks>
- Verification: <how to show evidence per item>
- Constraints: <behavior, allowed writes and exclusions>
- Execution strategy: <single-agent, delegated or parallel and why>
- Checkpoints: <when to report what>
- Stop or ask when: <risk, ambiguity, blocker or requested limit>
- Prompt: <none | see Recommended /goal below | plain text pointer>
- Next: <exact action above>
```

- Preserve the user's plan, spec, PRD, issue or Figma items and stated precedence. Confirm any exclusion or reinterpretation. Discover unfamiliar domain rules first. Keep changes in the working tree. Include commit, push, MR, deployment or messaging only when requested.
- Assess complexity, dependencies, shared state, write overlap and independent checks. Delegate only bounded independent work when authorized, supported and useful. Otherwise work solo. The main agent passes constraints, reviews results, resolves conflicts and verifies integration.
- For unattended runs, follow [progress and stop rules](references/runtime-actions.md#unattended-work). Cap automatic continuations at 2–3 per stalled task.
- On every run, show changed files, commands and exit codes. Check required pages, devices or designs directly. Map **every** Done item to fresh evidence or `UNVERIFIED` with a reason. Say “done” only when evidence proves every item passed. Summaries and skipped checks never count.

[Examples](references/examples.md) are optional.
