# Runtime exceptions

Use the matching section for state changes, recovery or interruption. Keep the contract, boundaries and owner selected in SKILL.md. Describe a proposed or failed call accurately. Report a native change only after the host confirms it.

## Codex tooling

A fresh getter result may be reused for the same decision. Recheck after a state change, a race or a conflicting result. An absent getter, an error or a refused creation cannot establish an empty slot. A paused or blocked Goal is still unfinished. Do not create over it, clear it or fake completion. For a status-only session use verified current state for management, never assume creation is available.

Use the advertised `update_goal` schema only. With a matching, owned Goal and authority, choose `set-now / report via update_goal` for one supported transition:

- **Complete**. Surface evidence for the full objective before sending `status: "complete"`. If budgeted, report the final token usage returned by the tool.
- **Blocked**. Send `status: "blocked"` when the **same** blocker prevents all meaningful progress for **at least three consecutive Goal turns**, including the original turn. Exhaust safe alternatives. Name what must change. Reset the count on progress, a changed blocker or resuming a blocked run. Retries inside one turn do not count. Difficulty, an ordinary question, incomplete work or low budget alone never qualify.
- **Pause**. Only if the live schema offers it and the user explicitly requests a pause, send `status: "paused"`, report the returned state and stop. Respect budget limits and a later request to resume. Do not infer a pause or send resume, budget or usage states.

Otherwise leave status alone and surface progress in chat. A two-status schema cannot pause. If an operation is unavailable, explain the limitation and identify the supported user action. Never send Grok fields.

## Grok Build

Only a user-submitted `/goal` activates the product Goal. Confirm from the session, the user's explicit confirmation or `/goal status`. Pasting text for review gives no activation evidence. No `get_goal` or `create_goal`.

While Active, use `update_goal` with:

- `message` for a checkpoint, including a contained checkpoint.
- `completed: true` and a short evidence-bearing `message` after the owner proves the whole Goal.
- `blocked_reason` only when genuinely stuck on approval, credentials or repeated failure, with no remaining safe work.

Use `set-now / report via update_goal` for the latter two. Never send Codex status fields. On `Goal is not Active`, stop updates immediately. For a still-requested native Goal with no conflicting state, return the copy-ready command and wait for activation. Never retry completion against an inactive session. If the user opts out, continue in chat. For management, mention `/goal status`, `/goal pause`, `/goal resume` or `/goal clear` only as supported and relevant.

## Claude Code, Codex slash and Antigravity

For an already active slash Goal, continue in place. Surface proof in the conversation. Do not send another command to report progress. A [Claude Code condition](https://code.claude.com/docs/en/goal.md) must stand on its own because the evaluator sees the condition and conversation. A bare “去做吧”, “continue” or “do it” supplies no check.

[Antigravity](https://antigravity.google/docs/commands/goal.md) uses its stop hook and deliverable audit only after user activation. It has no agent-callable Goal API or `--goal` flag. State when to pause because there is no built-in iteration cap. Normal permissions, artifact review and waiting for helpers still apply. Show changed files, commands, exit status and any visual checks for each deliverable. The user can cancel by asking to stop. For planning before activation, `/plan` or `/grill-me` may help. Mention `/tasks` for running work or `/schedule` for requested check-ins only when available.

## Cursor CLI

Use the exact contract in the resumed transcript. If the chat is new, draft afresh from the available scope. If asked to resume but the contract is missing, recover it before inferring prior scope or progress. Ask/Plan modes can restrict writes.

For interruption questions, explain the documented options. `cursor-agent --resume [chatId]` selects a chat, using the supplied ID when present. `cursor-agent --continue` or `cursor-agent resume` returns to the latest chat. `cursor-agent ls` opens chat selection. These recover context only. Check installed help before promising local availability, especially if a command resolves to another product. A slash skill invocation is not Goal activation.

## Unattended work

Maintain an evidence checklist in the transcript, an available task tool or an authorized file. Put status and the next tool call in the same message. If work remains after a text-only turn, continue or have the parent name open items. Do not stop for a milestone, a long turn or a nonblocking question. Collect background and delegated results before closing.

Honor the user's retry and notification limits. On repeated failure, name the exact blocker and change the evidence source. Limit automatic nudges to two or three on the same stalled task before review. This limit applies to stalled nudges, not productive checkpoints or Codex's separate blocked-turn count. Continue independent safe work. Stop when nothing can move, an explicit limit is reached or a protected decision is needed.
