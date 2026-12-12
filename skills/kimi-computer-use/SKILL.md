---
name: kimi-computer-use
description: "Install, register, diagnose, or upgrade Kimi Computer Use (kimi-cu) MCP for Cursor CLI, Grok, Antigravity (agy), WorkBuddy, Claude Code, Codex, or Hermes. Fix kimi-cu tool-call errors like 'no target app' or 'mode must be full, image, or ax'. Look at and verify a running macOS app UI through kimi-cu, e.g. checking whether a window matches a design. Not for general desktop automation, messaging, or purchasing, and not a replacement for a host's native Computer Use."
metadata:
  author: adonis
  version: "0.4.0"
---

# Kimi Computer Use

**When to use** — Check KimiCU.app health, permissions or reconnection. Use Kimi to compare a running macOS window with a design.

`kimi-cu` is a shared local macOS service. For UI checks or argument errors skip setup. For offline exercises describe steps only.

- Codex desktop/cross-app work uses native tools unless Kimi is requested or needed as fallback. WorkBuddy uses native browser, desktop and cross-app tools unless unavailable or insufficient.
- DOM, Console, Network, and Performance belong to Chrome DevTools MCP, not `kimi-cu`. In `agy` use `chrome-dev-mcp`, `ego-browser` or the AGY browser subagent for web UI. Reserve Kimi for native windows or explicit Kimi checks.
- Never bypass TCC, Gatekeeper, authentication, password, Touch ID or CAPTCHA prompts. Ask the user to handle required Kimi login and macOS Privacy & Security toggles.
- Inspect first. Confirm before sending messages, buying, deleting, publishing, changing account settings or any consequential UI action. Serialize pointer/keyboard actions across hosts. Take the smallest authorized action and verify each mutation with a fresh `get_app_state`.
- Never probe `kimi-cu` with `--help`. It has no help command. Unknown subcommands print `unknown command`, unknown flags are ignored and `upgrade` runs immediately.
- Never mass-kill `kimi-cu`. Hosts have separate MCP children and a shared PPID 1 service. Reconnect only the affected host.

In `agy`, read `<appDataDir>/mcp/kimi-cu/<tool>.json` before each lazy tool's first `call_mcp_tool(ServerName="kimi-cu", ToolName="<tool>", Arguments=...)`. Hermes uses `mcp__kimi_cu__get_app_state`.

## Inspect a running window

1. Call `get_app_state` directly with a known bundle ID (`app="com.google.Chrome"`) or integer `pid`. Never pass a display name (`Google Chrome`), product name or title as `app`. Use `list_apps` only for unknown or stale targets. Clarify remaining ambiguity.
2. Stay read-only. Use `mode="ax"` first for text and accessibility. For layout or pixels use `image` or `full`.
3. For “用 kimi 看一下当前桌面上的设置窗口是不是按稿子做的”, compare the observed window with the design and report differences. If either is missing, mark the comparison `UNVERIFIED`.

Require your own successful `get_app_state` on the target. A UI check with zero `kimi-cu` tool calls is `UNVERIFIED`. Hosts can list tools while the model never emits a call. Lists, code, memory and designs cannot prove screen state.

## Argument errors and client fuses

For `no target app` or `mode must be full, image, or ax`, fix the target or mode above. `som` and `vision` belong to Hermes `computer_use`. Neither error proves service or permission health. Do not restart or reinstall.

Hermes `MCP server 'kimi-cu' is unreachable after 3 consecutive failures` indicates a client fuse. Attribute it to bad arguments only when the preceding failed calls show those errors, otherwise keep the cause unresolved. Do not infer permission health from the fuse message.

Wait out any cooldown before you retry the read-only `get_app_state` call. Stop only after the corrected call completes successfully. This proves that call alone. If the retry cannot run, report runtime verification as `UNVERIFIED`. If the corrected call still fails, continue the layered checks below. A corrected timeout counts as failure. Check service and permissions now, deferring host tests and MCP calls until cooldown ends.

## Health and setup

For health or setup run all three together. For layered diagnosis run the first two.

```bash
/Applications/KimiCU.app/Contents/MacOS/kimi-cu service-status
/Applications/KimiCU.app/Contents/MacOS/kimi-cu xpc-ping
defaults read /Applications/KimiCU.app/Contents/Info CFBundleShortVersionString
```

Read `accessibility=` and `screenRecording=` only from `xpc-ping`'s `permissionStatus`. Missing values stay `UNVERIFIED` even if host diagnostics pass.

- For a missing or new app read [Install](references/maintenance.md#install) for the official Kimi Code plugin and signature checks. Health checks authorize no changes.
- For “帮我把 Kimi Computer Use 装到 Cursor CLI 上” or other registrations, read only that [host's section](references/host-configs.md). Keep shared rules here. Merge only `kimi-cu` into native configs without cross-host symlinks. All use stdio `/Applications/KimiCU.app/Contents/MacOS/kimi-cu mcp -s user`.
- For upgrades read [maintenance.md](references/maintenance.md) before acting. Follow pre/post checks, fresh-session proof and recovery from `Transport closed`. For skill distribution alone read its last section on source, copies and session loading.

## Layered checks

1. For failures check service and permissions above, then the affected host's [status or test command](references/host-configs.md). After registration start at host status. Reuse current results.
2. Check discovery against the live schema, including `list_apps` and `get_app_state`. Tool count alone proves nothing.
3. For each host smoke, call `list_apps` then `get_app_state(app=com.apple.finder, mode=ax)` read-only. Report connection, discovery and completed model calls separately. Mark untested layers or printed calls `UNVERIFIED`. Omit window contents.
4. If connected and discovered but the model fails, try one other officially supported model before blaming the adapter. Keep working configs intact.
