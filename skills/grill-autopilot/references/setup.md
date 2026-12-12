# Setup exceptions

## Missing skills or restricted writes

A `grill-with-docs` wrapper needs both skills it calls. Without a Skill tool, read their installed instructions directly. If missing, stop and show only the relevant command(s). Never run them.

- Interview rules → `npx skills add mattpocock/skills --skill grill-with-docs --skill grilling --skill domain-modeling`
- Handoff → `npx skills add adonis0123/adonis-skills --skill agentic-review-handoff`

Handoff initializes `.review-handoff/`, can append an ignore rule in Git's `info/exclude`, and stores records and session sidecars in `.review-handoff/runtime/consults/`. If these writes are forbidden, stop and explain before calling it. Never edit those files manually or relax permissions.

## pi Interviewer or paused accounts

pi lacks web search. For its default Proxy, append the remaining active products in order as `--fallback=<product,product>` to the explicit peer route. Omit the flag if none remain.

An empty `activeOrder` means no eligible subscription. On legacy versions subtract `disabledFamilies` from `order`. Respect pauses (`sideby disable claude`, user resumes with `sideby enable claude`). Explicit API launchers like `cc-ds` remain usable.

## Explicit Antigravity Proxy

Only when named as Proxy, follow `agent-dispatch` → `references/accounts.md` § Antigravity (agy). Never pass agy as a consult peer.

Pass the round or repair prompt as one quoted argument to `command agy -p "<prompt>" --output-format json --mode plan --print-timeout 600s`. Keep the successful `conversation_id`. For later prompts use `command agy -p ... --conversation <id>` with the same JSON, plan and timeout options. Redirect stderr to the matching Proxy log. Missing resume ID when needed or an error → [recovery.md](recovery.md).

## Watch Page lifecycle

`scripts/grill-watch.mjs` serves `assets/watch.html` on 127.0.0.1 from named run files and `watch.json`. Silent `event` calls append to `events.jsonl`. Without a connected tab, it exits after 15 quiet minutes following done/failed or 45 while live. Maximum life is 4 hours.

The same start command reuses a healthy server's URL. For a new interview pick a fresh topic suffix if the run directory or today's log exists.
