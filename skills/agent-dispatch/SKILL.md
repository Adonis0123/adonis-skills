---
name: agent-dispatch
description: "Pick the lightest agent setup for coding, review, drafting or design research: do it yourself, fan out 2-3 workers across local CLIs and accounts (Claude Code, Codex, Grok, Cursor), run a scoped architecture loop or brief independent researchers. Choose a cross-model reviewer and track dispatched work on a Run Board. Use when work may need delegation (dispatch, parallelize, run several agents or accounts, get another AI's review or independent design opinions, or check dispatched work). 中文触发：派活、并行、多开几个 agent、分给多个账号 / codex / grok、找另一个 AI 审、多方意见、派出的任务进行到哪了。Not for trivial edits, a single diff review (agentic-review-handoff) or the session list (sideby sessions). Inside another named workflow, only size its workers. 单看本机会话或 Orca 图标不触发。"
license: MIT
compatibility: "Needs Python 3.9+ and git. Optional, detected at runtime with a fallback when missing (references/fallbacks.md): other agent CLIs (Codex, Grok, Antigravity, Cursor), a multi-account manager (sideby), Orca."
metadata:
  author: adonis
  version: "1.17.1"
---

# Agent Dispatch

**When to use** — “要不要多开几个 agent”、查询派出的任务进度、回复工人问题。

One Coordinator plans, acts, integrates and reports. Choose the lightest setup. For a plan or dry run, describe actions without starting work. Follow explicit simulation steps on copies only.

## Route first

- **New work** → use the tier card below. A plain typo, explanation, one diff review (`agentic-review-handoff`) or Orca icon question needs no dispatch. If asked _how to dispatch_ even a tiny edit, give its tier.
- **Work already dispatched** → keep the same Run. Read [quick-card](references/quick-card.md) for status, opening the Board, answers, grants, stopping or closing. After compaction recover with `show --compact-pointer` or `show` before acting. For a change of Coordinator follow [Handoff](references/run-board.md#handoff) before other ledger commands. Never re-plan a status query.
- **All sessions on the machine** → no Run. Use `sideby sessions --json` if available (exit 0, schemaVersion 1, valid `sessions` and `problems` arrays per `scripts/sideby_cli.py`). Explain in plain words, including gaps. Missing, malformed or timed out → `claude agents` / Orca sidebar.
- **Another request mid-task** → keep clarifications, wider scope and questions answerable from context here. If it shares no files, needs no unlanded result and has its own acceptance check, use [Side Sessions](references/side-sessions.md) immediately. No new Lane, work here or permission question. Name the independence criteria. Respect the open limit. Tell the user where it is in one sentence and return.

When installed, `workflow-gate` decides the kind of work first. Within a named workflow only size its workers and defer to its runtime. `task-completion-loop` owns its peers and reviews, so never add a second loop. For a `goal-gate` Goal, dispatch and review normally, report each batch as a checkpoint and never complete, replace or clear the Goal.

## Tier card

**L0 Direct** — Read-only checks, or a copy, layout, style, static asset or single-file edit with no behavior change. Give a recommendation for a small taste call. Do it yourself here, no worktree, Worker, review or suite. Page evidence where applicable. Target ~10 min (3–4 rounds). Skip the probe. Explicit Research, Writing or scoped architecture takes precedence over this shortcut.

**Before any higher tier**, including Research and Writing, run `python3 scripts/probe_agents.py` relative to this skill once per session. Use a supplied probe snapshot in simulations. Apply named restrictions (`AGENT_DISPATCH_ALLOW`) and requested concurrency (`AGENT_DISPATCH_SESSIONS_PER_POOL`) **before** probing. Read [accounts](references/accounts.md) first for restrictions, 多开, unfamiliar products, account selection, billing or missing capacity. Refresh on a change of constraints or capacity. Use only eligible probe results. Check ambiguous product identities before counting independent reviewers. Report discrepancies and `allow_unmatched`. Probe failure → one product and one pool within restrictions.

**L1 Single** — One connected behavior change, usually one module and ≤5 files, or a contract still being decided. Write it yourself, run only affected tests and get one independent review, unless the user's own rules exempt this change from review. Target 30–45 min. Dispatch one writer only for a crowded context (already auto-compacted or unrelated work occupies about half the window), a needed capability of another product or a nearly spent quota pool. Name the reason.

**L2 Fan-out** — Split independent work by context, never job title. Require disjoint writable files **and** no unsettled type, schema, API or config dependency. One writer lands the contract first, then split independent consumers. Otherwise stay L1. Use one worktree per repository writer. Respect `available_slots` by pool and `max_parallel_workers` overall (default cap 3, zero means sequential). Start ready work on a busy eligible account with room and quota. No idle wait. Name shared rate limits. Per batch use `agentic-review-handoff` or `open-code-review-loop` and the test limits below.

**L3 Arch** — Only for structural problems in a user-given scope, as a separate effort. `architecture-hardening-loop` implements with its own review. `improve-codebase-architecture` diagnoses only when installed and explicitly invoked. Use L2 test limits.

**Research** — An open direction, “优秀软件怎么做” or several independent opinions, even if the user also wants implementation. Follow [research-brief](references/research-brief.md) before starting. One shared brief, 2–3 independent read-only researchers across products when possible, one parallel round, no tests. Merge findings, get mockups for visual work, then choose L1/L2 if implementing.

**Writing** — Article, proposal, weekly report or retrospective. Write it yourself after the code it describes lands, since you hold the implementation context. Only on request or with a crowded context as defined for L1, use the first eligible `drafting_agents` option ([accounts § Antigravity](references/accounts.md#antigravity-agy)). Check every fact, number, path and command against sources. Run the repository's doc check for in-repo files.

Move up one tier only on evidence (another package, behavior beyond scope). Re-evaluate overlaps immediately. Collapse shared work to one writer, release unneeded workers and re-split only when independent. Finish and verify L0/L1 without waiting for a batch.

## One coordinator

For a new plan, give one line after capability checks and before acting. Use the literal tier name for Research or Writing. Include the reason for a Run, any fallback and `reviewerFrom` when applicable. Use the user’s budget only. Resolve [API permissions and missing figures](references/accounts.md#spend) before spending.

`Dispatch: L<n> — <decisive reason>; workers <n>; reviewer <who>; target <time>; billing <subscription | api: $N from the user | api: no budget (user gave none)>`

- **Run or native** — Decide in order. A requested Board or tracked Asks → Run. Otherwise L0, self-written L1 including its one review, or a session message alone → no Run. Work one account can handle natively → use [native tools](references/fallbacks.md#one-product-or-pool) (Claude Code subagents, `claude agents` or Agent Teams) and say why. Otherwise use a Run for dispatched L1 writers, L2, L3, Research and managed work across products or pools.
- **All tasks** — Decide delegated reversible choices and record what, options, choice and why. Show them at milestones and at the end. Destructive, production, billing, auth and external actions need user authorization. Every question, even without a Run, gets a number, recommendation, evidence and what it blocks. For outward messages include recipient, channel and full draft. Ask for each missing fact in that question. Never invent recipients or send without approval. Local session replies follow [launch](references/launch.md#fix-rounds-and-resumes).
- **Reporting** — Report at milestones only (selection, batch integration, user blockers and completion), plus direct replies and the waiting line below. Separate active work, outside waits and numbered questions. Use plain words (任务、外部等待、问题、账号额度). While waiting in the background, after 10 min without readable text send one line with what, elapsed time and next action. Re-arm with a 10-minute cap, even without a Run. Never use foreground `sleep`.
- **Every Run** — Read [quick-card](references/quick-card.md) before `init` or continuing. It covers every reply, `sync`, watch, receipts and stop. Read [run-board](references/run-board.md) for Orca mode, handoffs, state conflicts or command/schema details. The ledger is the only Run state. Never read Board HTML, `run.json` or the session index into context. See [glossary](GLOSSARY.md) for terms.

## Reviewer choice

Respect product/account restrictions and the owning workflow first. Verify availability (`open-code-review-*` also needs `ocr`).

1. If installed, defer to `agentic-review-handoff`. Honor a named reviewer. Otherwise pass `--host=<Coordinator product>` (e.g. `--host=claude`, also `codex`, `grok`, `agy` or `cursor`) for saved `review-loop prefs` and timeout fallbacks. Report `reviewerFrom` and actual fallbacks. Never override a user restriction.
2. Without it prefer a different product, then a fresh same-product session, then a non-writing Coordinator. A different-product Coordinator running `open-code-review-delegate` counts.
3. For every route, never review your own diff. Use a different pool when available. For a single-product restriction use a fresh session on another allowed account when available, never the Coordinator. For a single account, missing tools, native-only work or no background waits see [fallbacks](references/fallbacks.md). Disclose the fallback. Never silently relax an explicit requirement.

Ask for `BLOCKED / PASS_WITH_CONCERNS / PASS` and boundary cases beyond the examples. P0/P1 blocks. P2 blocks only when reproduced, introduced by this diff and on a real user path. Only blockers start a fix round. Put the rest in backlog, including pre-existing issues, contrived timing, unverified host assumptions and style. Use [launch § Reviewer prompts](references/launch.md#reviewer-prompts) for review scope, merge commits, sandbox limits and re-review.

## Dispatching workers

- Read [task-spec](references/task-spec.md) for writer prompts, Return summaries and integration. Use the Research brief for researchers and Reviewer prompts for reviewers. Check attached inputs. Give each Worker a self-contained piece of your plan. State who integrates and delivers. No Worker commits unless explicitly authorized in both the request and spec, then only locally on its own short branch with hooks passing. Never push, merge elsewhere, deploy or publish.
- Before starting a Lane or fix round follow [accounts § Spend](references/accounts.md#spend). Separate subscription quota from authorized API money. Use [launch](references/launch.md) before headless starts, messages, resumes and stops. Never wait on a TTY. Blanket permissions require explicit authorization for this Run. Say that worktrees separate Git files, not permissions.
- **Three rounds per Lane or review target** including wrappers and `review-loop consult`. First run plus at most two fixes. Fix each blocker class, rerun all earlier reproductions and limit re-review to prior blockers and regressions from the fix. At round 3 report any open P0/P1 to the user and never merge it. Take back only a clear few-line fix with deterministic checks. Rerun them, integrate and disclose no further review. Otherwise rewrite a genuinely changed spec as a new Lane or report the blocker to the user. The ledger rejects round 4. `consult` needs a user grant to exceed its limit. Never reset a budget by renaming the target.
- Read each whole ≤10-line summary, including decisions, deviations and `UNVERIFIED`. Keep raw streams and full reports out of context. Delegate screenshots and report details for text answers. At the Worker context limit (150k tokens by default) finish the step, save progress and hand off fresh per [context-budget](references/context-budget.md).
- Check ownership and integrate one writer at a time per [task-spec § Integration](references/task-spec.md#integration). Workers test affected files by default. For L2/L3 run one full suite per batch before delivery, capped and only when no other session runs one. If a review or test is silent 5 min, check its log before waiting longer.

## Completion accounting

Confirm no leftover runners, type checkers or servers you or Workers started. Reuse, retain with reason or safely archive integrated worktrees per [task-spec § Integration](references/task-spec.md#integration). Integration gives no delivery authority. Hand off to the repository's delivery/ship flow within authorization. Without one, leave local changes uncommitted unless the user explicitly requested a local commit. Never assume a main-branch change, push, tag or deploy.

Before closing any Run read [measure](references/measure.md#after-every-run). At final delivery start the report with the chosen dispatch line. Give writer, reviewer and fallback, outcome, evidence, decisions, Standing Grants, whether dispatch paid off and any remaining numbered questions.
