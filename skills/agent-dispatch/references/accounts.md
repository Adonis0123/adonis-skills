# Accounts, pools and the probe

Read before probing if the user names accounts or products, asks for 多开 or limits concurrency. Otherwise use this page to interpret capacity, choose an account, check spend or launch agy.

## Restricting accounts

Set limits **before** `python3 scripts/probe_agents.py` (from this skill). Reuse the session's result until constraints or availability change. In a simulation use the supplied snapshot.

- `AGENT_DISPATCH_ALLOW` accepts comma-separated ids (`claude:work`), product names or short commands (`cc001`, from `sideby config get aliases` or the file's `aliases`). A nonempty environment list overrides file `allow`. Keep restrictions in force for launch, fallback, review, resume, handoff and Side Sessions. Report discrepancies and `allow_unmatched` in one line. Never treat an unmatched name as permission to broaden the list.
- 多开 can use the default 3 sessions per pool. For a requested limit set `AGENT_DISPATCH_SESSIONS_PER_POOL` (1 for one per pool) or the file's `sessions_per_pool`. An **explicit** value above 1 also lifts the default batch cap of 3. Never raise a cap merely because a login is busy.
- Use the actual `products`, `accounts`, `pool` and account `command` returned. File entries and sideby entries are combined, deduplicated by command within a product. PATH only fills missing products. PATH alone proves neither product identity nor login or billing. If two launchers resolve to the same executable, or a wrapper reports an unexpected product, check the actual allowed launcher’s identity via local help before counting separate products or pools. A mismatched launcher cannot satisfy a named product. The file is `$AGENT_DISPATCH_ACCOUNTS`, else `$XDG_CONFIG_HOME/agent-dispatch/accounts.json`, else `~/.config/agent-dispatch/accounts.json`.
- The sideby adapter skips disabled accounts, missing hosts, logged-out entries and API accounts. Paused families (`sideby disable <family>`, e.g. `sideby disable claude`) suppress PATH fallback. Do not lift a pause (`sideby enable claude`) without authorization or bypass it with a file entry. Explicitly requested API accounts such as `proxy.env` need an authorized file entry and [Spend](#spend). Do not copy secrets.
- `code_products` are coding candidates. `drafting_agents` lists drafting products. The default agy entry is `antigravity`, separate from coding capacity. Read `fallback` for gaps. On probe failure use [fallbacks](fallbacks.md) for one product and one pool. Start no unverified or disallowed account.

## Pools bound quota, not concurrency

One login can have two names (e.g. `claude:main` and `claude:001`). Read actual pool ids. `quota_pools` counts them. Sessions in a pool share a rate limit. Explain that trade-off in the plan.

- `busy_sessions` reserves distinct busy user sessions per coding pool. The protocol cannot identify interactive sessions. Only list this Run's known sessions in `AGENT_DISPATCH_OWNED_SESSIONS`. The Coordinator (`AGENT_DISPATCH_COORDINATOR_SESSION`, else `CLAUDE_CODE_SESSION_ID`, else `CODEX_THREAD_ID`) is already excluded.
- Use `available_slots` per pool and `max_parallel_workers` overall. The latter already reserves one Coordinator slot and caps the batch unless overridden. Do not subtract it twice. Account for your own active workers and any incomplete occupancy report. With old snapshots missing slot counts, honor their stated ceiling and check current occupancy before real starts.
- A busy account with room and quota takes a ready headless Lane immediately. When full or at the quota line, switch without asking to the eligible account of that product with the most quota left. Name it in the next status. Never silently use a full pool. If none qualify wait for a slot or quota reset.

## Spend

Before starting each Lane or round, check the account's billing kind (`sideby quota <account> --json` when available). Register `--billing`, `--account` and `--pool` in a Run. A missing billing kind counts as API for accounting. A dollar budget makes the field mandatory for new Lanes. No check stops already running work. Finish, integrate and keep it.

- **Subscription.** For new work and account changes keep every general quota window below 80% (`init --quota-stop-percent`). The ledger checks the highest unnamed `usedPercent` (e.g. 5h, 7d). Check a named model limit separately for that model. A same-account subscription fix is exempt from the ledger threshold. An actual quota stop still needs [fresh handoff](launch.md#fix-rounds-and-resumes).
- **Picking a replacement.** With nonempty `allow` compare only listed accounts via `sideby quota <ref> --json`. Pick the lowest maximum and use its own `<command>` (`sideby run <ref> --`). Never use `sideby next` with an allow-list. Only with empty `allow` may `sideby next <family> --dry-run --json` pick one. Check it against the probe and permissions. Without sideby use an allowed account and say quota is unknown.
- **API.** Real charges require authorization. Pass `init --budget-usd` only for a figure the user supplied. With permission but no amount, ask once with a numbered estimate and recommendation. If unattended, run without a budget and disclose that in the dispatch line. Neither case authorizes spending by itself. At the budget start no new API Lane or API fix round. Move to an allowed subscription or ask with the spend so far before raising via `run set --budget-usd <dollars>`.
- **Accounting.** Use `show --line` for totals with a budget and [measure](measure.md#after-every-run) otherwise. Subscription dollars are 折算, never deducted from the API budget. Claude resumes report cumulative session cost. Never add those rounds yourself. For Codex, Grok and other streams without dollars, record known per-round cost with `lane set --cost`. Unknown is never zero.

## Antigravity (agy)

This is the one place that defines when and how to call agy; other skills link here instead of repeating it.

- **Roles.** Writing is its main strength. It may also give a DecisionConsult second opinion, make a scoped edit, or verify a front-end page in the browser. It is not the default coding Worker or the default code reviewer.
- **When.** Only when the user names agy or a drafting agent, or the Coordinator's context is crowded (Writing tier). Otherwise no agent calls agy on its own.
- **Call.** `REPLY_LANGUAGE_WORKER=1 command agy -p "<prompt>" --output-format json [--mode plan --sandbox | --mode accept-edits] [--effort …] --print-timeout <n>s`. `command` skips the zsh alias that adds `--dangerously-skip-permissions`. Plan mode needs `--sandbox` plus `"toolPermission": "proceed-in-sandbox"` in agy's `settings.json`: without both, the first shell command outside the allow list is denied and the run ends with a half-finished reply (agy 1.5.32). For this one-shot JSON form supply the prompt as the `-p` argument, as tested on agy 1.5.14. A separate streaming input mode on newer releases is not interchangeable. The JSON result carries `status` (`SUCCESS` / `ERROR`), `response`, `conversation_id` and, with `--json-schema`, `structured_output`.
- **Quota.** A 429, "Individual quota reached" or weekly limit means agy is out. When available and authorized, draft with cursor-cli on Gemini 3.8 Flash High or a DeepSeek-backed Claude Code account. Verify the actual product, model and billing first. If neither is allowed and ready, the Coordinator writes. A named product requirement still takes precedence.

## Accounts file

`pool` groups accounts sharing quota; a missing `pool` gets its own pool; `id` defaults to `command`; optional `aliases` maps short names to ids; env vars override `allow` and `sessions_per_pool`.

```json
{
  "allow": ["personal", "work"],
  "sessions_per_pool": 3,
  "accounts": [
    {
      "id": "personal",
      "product": "claude",
      "command": "claude",
      "pool": "personal"
    },
    {
      "id": "work",
      "product": "claude",
      "command": "CLAUDE_CONFIG_DIR=~/.claude-work claude",
      "pool": "work"
    }
  ]
}
```

## sideby as the session layer

Detect each subcommand separately (`--help` exits 0). `sideby sessions --json` lists live sessions (`needs-you`, `busy`, `idle`, `unknown`). `sideby sessions copy <id> --as reference --json` passes a session reference to another AI. For `sideby send <session> "<text>" --json` and product fallbacks see [launch](launch.md#fix-rounds-and-resumes).
