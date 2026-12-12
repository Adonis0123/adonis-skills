# Profile identity and connection failures

## Suspected wrong browser, profile or login

Check identity **before** a shared call when the user reports the wrong Chrome. From the installed skill run `zsh scripts/ensure-connection.zsh --check`. This uses the configured safe wrapper without launching Chrome. Read its sanitized result.

- `CHROME_DEV_MCP_CONNECTION=READY` confirms the endpoint's browser and profile. It cannot establish website login or account identity. Use the appropriate readiness mode for real shared tool evidence. If a default signed-in profile is required, ask for an explicit profile decision instead of switching.
- `CHROME_DEV_MCP_CONNECTION=NOT_READY` with `REASON=ENDPOINT_UNAVAILABLE` permits the single recovery in [SKILL.md](../SKILL.md#recover-once). Only this reason lets the helper launch the configured isolated profile. It rechecks identity. After `READY`, run the requested readiness mode once.
- Stop on any other failed identity check, including `WRONG_PROFILE`, `WRONG_BINARY`, `NOT_CHROME`, `LISTENER_COUNT`, `WEBSOCKET_MISMATCH` or `CHECK_FAILED`. Do not run or retry `list_pages`, change host registration or close the browser. Report the reason and a next action such as confirming the configured profile.

For an ordinary task with a readiness error, `--recover` already checks identity. Do not prepend a separate `--check`. If recovery fails, do not spend the retry.

## Contention

`ERROR_CLASS=exclusive_key_busy` means a session holds the browser key. Native tools such as `mcp__chrome-devtools__*` in this session may be the holder. Stop using them. Another agent may also be mid-call. Keep the same key and use only the normal single recovery and retry. If still busy, report `exclusive_key_busy` and suggest retrying after the holder finishes. A transport conflict gives no Console or page evidence.

## Wrapper contract

Keep the exact loopback endpoint, matching loopback WebSocket address, intended binary and listener, and isolated user-data directory or equivalent profile identity in the local safe wrapper. Keep wrapper and launcher paths in local configuration, out of the published skill. The helper prefers the wrapper's stable `CHROME_DEVTOOLS_MCP_SAFE_REASON` marker and supports older text errors. Never use a guessed port or a different endpoint.
