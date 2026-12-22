# Keep the Coordinator's context small

One measured Run (n=1, [re-measure](measure.md)) spent about half its total on the Coordinator. Context reached ~600k tokens, with screenshots the largest item. More writers can shorten coding, while integration, reviews, deploys and reporting grow with each handoff. Two merges broke when a new required field reached consumers too late. Treat these as observations, not timing guarantees.

Split only for parallel time, a clean context, a capability or another pool. The Coordinator who plans carries it out. A Worker gets a self-contained piece. Background reading: [Building agents: When to fold subagents into your main agent loop](https://claude.com/resources/articles/building-agents-when-to-fold-subagents-into-your-main-agent-loop) (2026-10-22).

## Recover and hand off

- Use the [quick card](quick-card.md) and batch updates with `sync`. The ledger is the only Run state. Let the host compact automatically. Never ask the user to run `/compact`. Recover with `show --compact-pointer` (≤3 lines) or `show` before acting. A SessionStart hook matching `compact` can supply that reminder. For a different Coordinator follow [handoff](run-board.md#handoff) first.
- Read the whole [short summary](task-spec.md#integration). Use subagents for details and screenshots. Inspect the final image yourself when the user will see it. Keep changing files out of context. Claude Code can re-inject a diff after each change to a file it read. An inline Markdown renderer makes the Board especially large.
- At the Worker context threshold (`init --context-handoff-tokens`, default 150000, flagged by `show` for supported streams), let it finish its step and write its <30-line progress file. Continue in a fresh session from that file and the original spec. For other fixes and quota stops use [launch](launch.md#fix-rounds-and-resumes).
- Keep the [review order and round limit](../SKILL.md#reviewer-choice). Within those constraints use cheaper models for required mechanical reviews and cross-product review for logic and security. Pure L0 needs no review. Check [Spend](accounts.md#spend) before launch and [stop by pid](launch.md#stopping).
