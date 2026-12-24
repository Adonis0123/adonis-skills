# Reviewer accounts and preferences

## Launchers

Use an existing executable on PATH or a function defined in the interactive shell's `.zshrc` or `.bashrc`. Aliases, profile-only definitions and fish functions do not resolve through the adapter. Supply a bare name, never shell code, flags, a path or a literal `00x` pattern. The launcher must preserve the adapter's read-only controls.

| Account example | Auto flag pair                                 | Consult flag pair                      |
| --------------- | ---------------------------------------------- | -------------------------------------- |
| `grok002`       | `--reviewer=grok --reviewer-command=grok002`   | `--peer=grok --peer-command=grok002`   |
| `codex003`      | `--reviewer=codex --reviewer-command=codex003` | `--peer=codex --peer-command=codex003` |
| `cc002`         | `--reviewer=claude --reviewer-command=cc002`   | `--peer=claude --peer-command=cc002`   |

`cc` followed by a number or separator and `claude` launchers belong to Claude. `pi` launchers are for explicit pi consults. A mismatched or unknown family fails validation. Keep the account in its launcher. Never extract credentials, change accounts on failure or add permission-widening flags.

## Preferences

Use `node "$RL" prefs` to inspect the preference only when asked or diagnosing selection. Save lasting requests ("prefer codex", "以后先用 claude", "不要让宿主审自己") with the matching option. "Review this one with grok" is a one-off. Do not save it.

```bash
node "$RL" prefs --order=codex,claude,grok
node "$RL" prefs --skip-host=true
node "$RL" prefs --reset
```

- Config file `${XDG_CONFIG_HOME:-$HOME/.config}/agentic-review-handoff/config.json` stores `order` and `skipHost`. Updates keep omitted fields. Reset only on request. `REVIEW_LOOP_REVIEWERS=codex,claude` overrides order for one shell. Report malformed config or no eligible candidate instead of silently resetting it.
- `--host` uses the first eligible product and the rest for timeout fallback. `activeOrder` excludes families paused with `sideby disable claude` or equivalent. `skipHost: true` also removes the host. `consult --skip-host` does this for one call. The default permits a fresh read-only session of the same product. Parent workflows including `architecture-hardening-loop` and `task-completion-loop` follow this selection.
- `antigravity` maps to `agy` and `cursor-cli` to `cursor`. Neither these nor `pi` belong in the preference order or `--reviewer`. They never remove a reviewer via `skipHost`. `reviewerFrom` on a preference-selected fresh run describes the source, normalized host and **unfiltered** order. Use actual progress, packet and switch records for the product used. Consult reports `peer`.
- A paused plain subscription cannot start a new review or consult. A user-selected compatible API launcher such as `cc-ds` can still work. Do not run `sideby enable claude` or change the user's config to resolve this.

## Continuation

`run --continue` inherits the current Reviewer, launcher and unused fallbacks. After a timeout switch, continue without extra flags. Switching products drops the previous launcher. Do not reuse another account's session.

Only the initial invocation of a round or consult may advance on `timedOut: true`. Each configured fallback starts a new session on the same round. Report every `{from, to, reason}`. A real timeout never proves non-delivery.

Change products/accounts only on explicit instruction, using the flag pairs above. For a manual product change or an older packet rejected for a repeated primary, pass only unused authorized alternates (`--fallback=grok` or `--fallback=` for none). Never edit state, retry a timed-out product or restart the budget.

## Direct Grok

Discover the requested `grok` or numbered launcher (e.g. `grok003`) in its defining shell. Prefer an existing executable for that name. From the subject repository, prepare one prompt file in English with the question or exact diff and scope. Ask for an English reply with read-only findings with severity, evidence and locations, or a position with reasons and risks. No implementation.

Set `GROK_COMMAND` to the verified bare name and `PROMPT_FILE` to the absolute prompt path. Choose the executable or shell function form, once.

```bash
"$GROK_COMMAND" --prompt-file "$PROMPT_FILE" --output-format json \
  --tools read_file,grep,list_dir --disallowed-tools search_tool,use_tool \
  --deny MCPTool --permission-mode dontAsk --no-subagents --disable-web-search

# For a function defined in zsh (use bash if defined there)
GROK_COMMAND="$GROK_COMMAND" PROMPT_FILE="$PROMPT_FILE" zsh -ic '"$GROK_COMMAND" --prompt-file "$PROMPT_FILE" --output-format json --tools read_file,grep,list_dir --disallowed-tools search_tool,use_tool --deny MCPTool --permission-mode dontAsk --no-subagents --disable-web-search'
```

Never interpolate prompt text into shell code. Keep the existing sandbox. These are tool restrictions including MCP bridge denial. They do not force OS isolation. Separate CLI JSON from shell startup/logout noise without rewriting user startup files.

Verify the answer against the requested evidence. Keep the launcher and returned session ID for follow-up via `-r <session-id>` with the same controls. Direct sessions are outside `review-loop sessions`. Do not create an orchestration script or claim frozen evidence or loop guarantees. Apply only separately authorized fixes in the visible session. Follow [startup recovery](environment-recovery.md) on failure.
