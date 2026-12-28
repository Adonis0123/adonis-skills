# Fallbacks when tools are missing

Keep the tier unless a prerequisite for the split fails. Name any fallback in the dispatch line and final report. Always respect user restrictions, permissions and the owning workflow. No fallback expands the account list, spends money or authorizes a second review loop.

## One product or pool

- On one account prefer native tools when there is no request for a Board or tracked Asks. On Claude Code use subagents for summary-only side tasks, `claude agents` (agent view) for background sessions the user follows, or experimental Agent Teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`) for a shared task list and peer messaging. [Agent Teams guidance](https://code.claude.com/docs/en/agent-teams) suggests first considering lighter tools, starting with 3–5 teammates and assigning separate files. This does not raise the probe's writer ceiling.
- On Codex, Grok, agy or Cursor use available native capabilities, never assume Claude-specific features. Without usable native delegation use a single writer, or the verified [headless route](launch.md#headless-launch-shapes) for independent pieces. Single-pool parallelism shares one rate limit. Respect `sessions_per_pool`, `available_slots` and `max_parallel_workers`. Keep separate worktrees even when L2 runs sequentially. A still-changing contract always stays with one writer.
- With only one product, give an independent **fresh session** only the spec, diff and acceptance checks. Exclude the writer's conversation and reasoning. Use another allowed account if available. If there is only one, disclose the same-account fallback. With an explicit different-account or different-product requirement that cannot be met, report the gap and ask before relaxing it. Never use the writer or, under a one-product restriction, the Coordinator as reviewer.

## Missing tools

| Missing | Action |
| --- | --- |
| `agentic-review-handoff` | Follow [reviewer choice](../SKILL.md#reviewer-choice). Respect any parent workflow's own reviewer. |
| `ocr` or `open-code-review-*` | When the owning workflow permits manual review, give the independent reviewer the spec and `git diff <base>...` plus relevant uncommitted and new files. Ask for `file:line — problem — evidence` and the standard three-way verdict. Verify every finding before fixing. Disclose any required review that could not run. |
| `architecture-hardening-loop` | Use L1/L2 only for an explicit list of structural changes the user approved in the named scope. |
| Writing skills in a drafter | Include the key rules in its prompt or let the Coordinator write. |
| Eligible drafting agent | Coordinator writes with available writing skills. |
| sideby | Use file or PATH accounts from the probe. Quota is unknown. No Panel, `sessions` or `send`. Use `show` for a Run, `claude agents` or the Orca sidebar for available sessions. Message only Orca Workers and resume headless ones by product. Without Unattended Mode turn a deferral into a numbered question. |
| Orca or visible sessions | Use [headless](launch.md) Workers. Observe via sideby's Panel or the Board. Relay extra user input in the next round. See [Orca mode](run-board.md#orca-mode) for Codex and Grok limitations. |
| Host background waits | End the turn with `show --line` for a Run. Resume when the user returns. Never poll in the foreground. |
