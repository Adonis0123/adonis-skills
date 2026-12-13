# Host configurations

## Cursor CLI

Use Cursor CLI (`cursor-agent`). If identity is unclear, check `cursor-agent --version`, then `cursor-agent --help` only if needed. If it identifies Grok or another host, use a verified Cursor CLI for this session. Without one, report Cursor runtime `UNVERIFIED`.

Use `$HOME/.cursor/mcp.json` unless the user names a workspace (`.cursor/mcp.json`). Merge the server into `mcpServers`, preserving existing entries such as Figma.

```json
{
  "mcpServers": {
    "kimi-cu": {
      "command": "/Applications/KimiCU.app/Contents/MacOS/kimi-cu",
      "args": ["mcp", "-s", "user"]
    }
  }
}
```

```bash
cursor-agent mcp list
cursor-agent mcp list-tools kimi-cu
```

Expect `kimi-cu: ready` and the installed version's tool set, including `list_apps` and `get_app_state`. If it is disabled or awaiting approval, enable only this server (a register or repair request covers this) and repeat the checks.

```bash
cursor-agent mcp enable kimi-cu
```

Finish with a model-level, read-only smoke test. The response must confirm that it completed both tool calls without reproducing window contents or other private screen data:

```bash
cursor-agent --print --mode ask \
  'Use only kimi-cu. Call list_apps, then call get_app_state with app=com.apple.finder and mode=ax. Do not modify the UI. Report only whether both tool calls completed and the target bundle id; do not repeat window contents.'
```

Report `mcp list` readiness, `mcp list-tools` discovery and completion of both calls separately. A description or printed call leaves runtime `UNVERIFIED`.

## Grok

Register with user scope.

```bash
grok mcp add --scope user kimi-cu -- /Applications/KimiCU.app/Contents/MacOS/kimi-cu mcp -s user
```

Check connectivity, then follow the [read-only checks](../SKILL.md#layered-checks).

```bash
grok mcp doctor kimi-cu
```

## Codex

Register with Codex.

```bash
codex mcp add kimi-cu -- /Applications/KimiCU.app/Contents/MacOS/kimi-cu mcp -s user
```

Inspect registration. Configuration alone cannot prove a live connection. Check the tools in the host and run the [read-only checks](../SKILL.md#layered-checks).

```bash
codex mcp get kimi-cu
```

## Claude Code

Register with user scope.

```bash
claude mcp add --scope user kimi-cu -- /Applications/KimiCU.app/Contents/MacOS/kimi-cu mcp -s user
```

Inspect status. Pending approval or an unchecked server leaves connectivity unverified. Follow the [read-only checks](../SKILL.md#layered-checks).

```bash
claude mcp get kimi-cu
```

## Hermes

Hermes uses its interactive MCP command because it records per-tool approval choices:

```bash
hermes mcp add kimi-cu --command /Applications/KimiCU.app/Contents/MacOS/kimi-cu --args mcp -s user
```

Review tool approval choices when prompted; grant only the tools needed for the authorized task. Do not automatically approve tools added by a later version or enable global `--yolo` mode.

Test after registration or a failed corrected call, including a timeout. Wait for any fuse cooldown to end before testing. Use `mcp__kimi_cu__<tool>` for the [read-only checks](../SKILL.md#layered-checks).

```bash
hermes mcp test kimi-cu
```

## WorkBuddy desktop

Merge this entry into `$HOME/.workbuddy/mcp.json`, preserving other servers:

```json
{
  "mcpServers": {
    "kimi-cu": {
      "type": "stdio",
      "command": "/Applications/KimiCU.app/Contents/MacOS/kimi-cu",
      "args": ["mcp", "-s", "user"]
    }
  }
}
```

Reload WorkBuddy after editing. Do not edit `$HOME/.workbuddy/.mcp.json`; that file is used by WorkBuddy's internal connector proxy.

WorkBuddy desktop and CodeBuddy CLI may load different configs. This isolated CLI smoke tests the named config only. Desktop acceptance still requires real tool calls in WorkBuddy.

```bash
WORKBUDDY_CLI=/Applications/WorkBuddy.app/Contents/Resources/app.asar.unpacked/cli/bin/codebuddy
"$WORKBUDDY_CLI" -p \
  --strict-mcp-config \
  --mcp-config "$HOME/.workbuddy/mcp.json" \
  --permission-mode default \
  --settings '{"permissions":{"allow":["ToolSearch","DeferExecuteTool","mcp__kimi-cu__list_apps","mcp__kimi-cu__get_app_state"]}}' \
  'Use only kimi-cu. Call list_apps, then call get_app_state with app=com.apple.finder and mode=ax. Do not modify the UI. Report only whether both tool calls completed.'
```

WorkBuddy may expose MCP tools through deferred dispatch; the `ToolSearch` and `DeferExecuteTool` allowances above cover that narrowly. Do not switch the whole session to bypass-permissions mode.

Use the host's configured model. If it prints tool markup, cannot discover deferred tools, or hangs, separate that observation from server health; do not assume an adapter defect without a second supported-model check. A model switch is a diagnostic option, not a permanent configuration change.

Official WorkBuddy reference: <https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide>

## Antigravity (agy)

Register `kimi-cu` with the Antigravity CLI, which writes to `~/.gemini/config/mcp_config.json` under `mcpServers` while preserving existing entries:

```bash
agy mcp add kimi-cu -- /Applications/KimiCU.app/Contents/MacOS/kimi-cu mcp -s user
```

If you inspect or update `~/.gemini/config/mcp_config.json` manually, merge only the `kimi-cu` entry under `mcpServers` and never replace the file wholesale, because overwriting drops other configured MCP servers. Do not symlink this file to another host's config.

Check server status.

```bash
agy mcp list
```

If `kimi-cu` is configured but disabled, enable only `kimi-cu` and check status again; a request to register or repair kimi-cu already covers this step.

```bash
agy mcp enable kimi-cu
```

Read both lazy schemas (`list_apps.json`, `get_app_state.json`) under `<appDataDir>/mcp/kimi-cu/` before dispatch via `call_mcp_tool`.

Run a read-only headless smoke using `command agy` (bypassing shell wrappers) in plan mode with streaming JSON output so every `call_mcp_tool` step transition and output is auditable:

```bash
command agy -p 'Use only kimi-cu. Call list_apps, then call get_app_state with app=com.apple.finder and mode=ax. Do not modify the UI. Report only whether both tool calls completed and the target bundle id; do not repeat window contents.' --mode plan --output-format stream-json
```

Report what `agy mcp list` shows about registration and connection. The schema files establish discovery. For runtime, require `result.status == "SUCCESS"` plus a completed `step_update` for **each** requested tool (`step_type: "tool"`, `state: "DONE"`, `tool_info.error == null`, non-empty `tool_info.output`). A final summary alone or one missing call leaves runtime `UNVERIFIED`. Do not retain raw screen output.
