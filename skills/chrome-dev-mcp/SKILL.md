---
name: chrome-dev-mcp
description: "CDP, Console, Network, Lighthouse, heap. UI verification step right after the user or this session changes a web UI or asks to accept or check a page. list_pages proves the connection only, never the change. Do not use it for ordinary navigation, form filling, scraping, or desktop UI unless browser-internal signals or UI-change acceptance are required."
metadata:
  author: adonis
  version: "1.7.0"
---

# Chrome Dev MCP

**When to use** — Inspect live pages via managed chrome-dev-mcp (CDP, Console, Network, Lighthouse, heap) and verify web UI edits across hosts. Not for plain scraping (ego-browser).

Use only the configured `chrome-dev-mcp-cli` for DevTools. Route ordinary signed-in navigation and form filling to the host's native browser skill or capability. Use ego-browser for plain scraping and for pages already open there.

## Start once

If asked only to judge supplied evidence, [assess it](#verify-the-result) without new calls. Run helpers with `zsh` from `<skill-dir>` (`skills/chrome-dev-mcp`). If the browser, profile or login is suspect, check [identity](references/profile-identity.md) first.

| Invocation      | Command                                          | On success                                                                 |
| --------------- | ------------------------------------------------ | -------------------------------------------------------------------------- |
| Any page task   | `zsh scripts/uxc-readiness.zsh --private-result` | Keep the `list_pages` JSON private and use it to pick the numeric `pageId` |
| Connection only | `zsh scripts/uxc-readiness.zsh`                  | For a bare invocation reply only `CHROME_DEV_MCP_READY`                    |

Both run one real `list_pages` (45 s). A page task runs only the private mode, once; do not run the sanitized mode first. On `STATUS=ERROR` [recover once](#recover-once).

- Take `pageId` from this turn's `list_pages`, never from an earlier turn. In `data.content[0].text`, match the URL in `<id>: <title> (<url>) [selected]` by exact host, port and supplied path. Use a unique `[selected]` only for “current tab”. If ambiguous, refresh once, then ask if still unclear.
- Report a missing tab. Use `new_page` only for a known URL requiring no existing login or state. Otherwise ask the user to open it in managed Chrome.
- Pass `pageId=<id>` to every page-scoped call. Ignore `select_page`. Always re-run `list_pages` and match by URL before each batch of writes, after recovery, and after any navigation. The private retry counts as that refresh.

## Direct reads

A question only about Console or Network on an already open page needs just that evidence, not a screenshot. Pick the requested call and replace `3`.

```bash
chrome-dev-mcp-cli list_console_messages pageId=3
chrome-dev-mcp-cli list_network_requests pageId=3 pageSize=20 'resourceTypes:=["fetch","xhr"]'
chrome-dev-mcp-cli --timeout-ms 15000 take_snapshot pageId=3
```

Start Network checks with `list_network_requests` (example filters fetch/XHR). Use the matching status directly. For details pass that entry's `reqid` to `get_network_request pageId=<id> reqid=<reqid>`. Read only needed fields inline. Reserve `responseFilePath=` for large bodies. For [missing bodies](references/operations.md#network-bodies), report status and safe headers, mark the body `UNVERIFIED` and never replay a write.

Use `key=value` or `key:=<json>`, no `call`, `--json` or `--pageId`. For unknowns trust `chrome-dev-mcp-cli <operation> -h`. See [operations](references/operations.md) for navigation, evaluation, traces, Lighthouse or heap.

## Verify the result

`CHROME_DEV_MCP_READY` and `list_pages` prove the connection only. Claim a task `VERIFIED` only after the requested calls succeed (exit 0, `ok=true`, no `data.isError` flag set) and support the claim. Read errors in `data.content[0].text`. On failure or timeout (~90 s total for routine diagnosis), report findings and mark gaps `UNVERIFIED`.

Save artifacts only under `"$(getconf DARWIN_USER_TEMP_DIR)"`. Always pass screenshot `filePath`. Check each file exists before returning paths and a short summary. If the root is missing or denied, stop and mark the file `UNVERIFIED`. Never add `--allow-unrestricted-paths`. For JPEG, copying or path errors see [files](references/operations.md#files).

After web UI edits (改完 UI、截图验收、验收这个页面), this skill is the verification step. For live checks, reload or perform the affected interaction on a fresh `pageId`. Require all three before calling the change done.

- A `take_screenshot` with `filePath` under the runtime temp root shows the resulting UI. Inspect it.
- `list_console_messages` read after the interaction shows new errors, if any. A successful clean read counts.
- Read Network after interaction. The relevant `list_network_requests` entry shows the request the change should have made and its status. When no request is expected (e.g. CSS), a successfully read empty Network list is valid. State both facts. Do not invent or replay a request. An expected request that is absent, or a Network call that fails, leaves the change `UNVERIFIED`.

Name missing evidence and mark the change `UNVERIFIED`. Report observed regressions (e.g. HTTP 503) as failures even if all tools succeeded.

## Shared session

- Never expose page lists, unrelated URLs, titles or content, cookies or tokens. Omit local home prefixes, loopback ports and host config paths in examples and reports.
- UXC serializes calls without a multi-step tab lock. If another agent may own the tab, skip writes as `UNVERIFIED`. Serialize pointer, keyboard, focus and recording across agents.
- Snapshot before element work and after each interaction. Reuse the latter for fresh `uid`s if the DOM is unchanged. Re-read Console and Network after interaction.
- Never scan ports, read `DevToolsActivePort`, remove or replace the exclusive key or stop, restart or kill UXC, Chrome or MCP to recover. No direct `uxc` for page work or recovery. No auto-connect, `npx`, `@latest`, other browser, Playwright, Computer Use or raw CDP fallback.
- Use host-native `chrome-devtools` only when the user explicitly asks for native compatibility and label it.

## Recover once

- For `link_contract_mismatch`, missing CLI or setup errors follow [launcher checks](references/uxc-facade.md#launcher-checks) for the pinned owned UXC.
- For other readiness errors including [`exclusive_key_busy`](references/profile-identity.md#contention), run `zsh scripts/ensure-connection.zsh --recover` once, then repeat the same readiness command once **only if ready**. Stop on identity failure.
- Never loop on retries. Allow one recovery and one retry total. Report one blocking `ERROR_CLASS` or `REASON` and one next action.

## Hosts

Use `/chrome-dev-mcp` in Claude Code, Grok, Antigravity (agy) and Cursor CLI (`cursor-agent`), `$chrome-dev-mcp` in Codex. Preload `chrome-dev-mcp` in Hermes. Never substitute agy's `browser_subagent` for DevTools or shared authenticated Chrome.

- [UXC packaging for Chrome DevTools](references/uxc-facade.md) for installation, runtime chain and isolated parallelism. Skip the generic `uxc-facade` skill for page tasks.
- [Host verification](references/host-verification.md) for discovery, multi-host checks, process counts or native rollback.
- [Maintenance](references/maintenance.md) for authorized runtime, UXC or skill upgrades.
