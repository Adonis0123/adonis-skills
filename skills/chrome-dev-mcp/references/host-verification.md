# Host verification

Use for discovery, registration repair, multi-host acceptance, process checks and explicit native rollback. Page tasks use [SKILL.md](../SKILL.md#start-once).

## Discovery and reuse

Check skill discovery independently of native registration. The shared path keeps `chrome-dev-mcp` discoverable and eager `chrome-devtools` disabled or absent. Inspect only the requested hosts. Use these commands where available.

```bash
claude mcp get chrome-devtools       # expect absent
codex mcp list                       # expect disabled
grok mcp list                        # expect disabled
cursor-agent mcp list                # expect absent (Cursor CLI)
agy mcp list                         # expect absent or disabled
hermes mcp list                      # expect disabled
```

Use the two readiness calls in [installation and reuse](uxc-facade.md#installation-and-reuse) to prove shared transport and reuse. Reuse existing results from that check during the same acceptance run. Discovery alone cannot prove attachment.

For multi-session installation or performance acceptance, compare the OS process tree and the owned UXC session inventory (`uxc daemon sessions`) before and after concurrent read-only calls from different projects. Require one shared MCP child with the same PID. Exclude npm launchers, watchdogs, renderers and Chrome Helpers. UXC reuse cannot rule out separate native children.

Trace duplicates to their parent host and user, project or plugin registration. Removing a registration leaves existing sessions running. Only in an authorized cleanup may you terminate a positively identified legacy MCP process after excluding the shared child. Preserve browser windows and unrelated sessions. Never kill by name or use a background reaper. Check for respawn and correct the owning registration within scope. Independent registrations prevent a permanent global process guarantee.

## Real host checks

Run from `<skill-dir>`. Select only requested hosts with repeated `--host`. The default checks all five. The script first samples page URLs privately for leak detection, then runs one fresh headless session per selected host in parallel. Default timeout is 300 seconds per host.

```bash
zsh scripts/host-acceptance.zsh --host claude --host codex
zsh scripts/host-acceptance.zsh                       # claude, codex, grok, cursor, agy
```

Limit the task to `zsh scripts/uxc-readiness.zsh` and `chrome-dev-mcp-cli`. Permissions differ by host. A blocked shell call leaves the host `UNVERIFIED`. If your own permission layer blocks launching agent CLIs, ask the user to allow that exact command or run it (e.g. `! zsh <skill-dir>/scripts/host-acceptance.zsh` in Claude Code). Do not retry through another host or wrapper.

| Host              | Default in the script                                          | Only with explicit approval for `--bypass`   |
| ----------------- | -------------------------------------------------------------- | -------------------------------------------- |
| Claude Code       | Narrow `--allowedTools`                                        | `--permission-mode bypassPermissions`        |
| Codex             | `workspace-write`, network enabled and the UXC directory added | `--dangerously-bypass-approvals-and-sandbox` |
| Grok              | Narrow `--allow`                                               | `--always-approve`                           |
| Cursor CLI        | Headless default can deny shell calls                          | `--force`                                    |
| Antigravity (agy) | `--sandbox --mode plan`, unapproved shell calls denied         | `--dangerously-skip-permissions`             |

`--bypass` removes approval limits across **all selected hosts**. Only after approval for that scope, an agy-only example is `zsh scripts/host-acceptance.zsh --host agy --bypass`. Cursor's `--cursor-auto-review` also needs explicit approval. Its server-side classifier cannot be limited to those two commands, though it grants less than `--force` or `--yolo` ([run modes](https://cursor.com/docs/agent/security/run-modes)).

## Evidence per host

The script uses this prompt.

```text
Read-only acceptance check: make one real list_pages call through the shared CLI of the chrome-dev-mcp skill. Do not navigate or click, and do not output any page URL, title or content. On success answer only CHROME_DEV_MCP_READY; if the shared call fails answer only CHROME_DEV_MCP_FAIL. Do not fall back to the native MCP.
```

Require the shared handshake, tool discovery, an actual successful `list_pages` by the model, an exact matching final sentinel and a reply free of URLs, titles, bodies, cookies and tokens. The harness's own URL sample cannot prove a host call.

- For agy the default command is `command agy -p "/chrome-dev-mcp $prompt" --output-format stream-json --sandbox --mode plan`. Require the final structured `result.status == "SUCCESS"` and a completed `step_update` with successful tool output. A request, permission error or plain text is insufficient.
- For other hosts `TOOL_TRACE=YES` can reflect a command name in output. `LEAK=NO` checks only sampled URLs. Treat the summary as a screen. If proof is missing, mark that host `UNVERIFIED`. For a needed private trace use e.g. `zsh scripts/host-acceptance.zsh --host codex --keep-raw`. Keep raw files and final captures private.

Report provider or quota issues separately from transport errors. Report each host independently. Use `VERIFIED` only with the evidence above and `NOT_USED` for native compatibility on the shared path.

| Host | Skill discovery | Shared transport | Real `list_pages` | Native compat | Result |
| ---- | --------------- | ---------------- | ----------------- | ------------- | ------ |

## Use explicit native compatibility only as rollback

`NATIVE_COMPAT_REQUIRED` grants no permission to change configuration. After explicit approval, restore or enable only the named host's saved `chrome-devtools` entry. Use a fresh compatibility session for a real call, label the extra per-session runtime and return that host to disabled or absent. Do not rewrite unrelated entries, use `@latest` or assume hot reloading.

## Optional runtime lab

If `CHROME_DEV_MCP_LAB_DIR` names a trusted checkout, run from that directory.

```bash
./bin/doctor
./bin/test-startup
./bin/test-hosts
```

Isolate cold starts. Never close an existing browser to simulate recovery.
