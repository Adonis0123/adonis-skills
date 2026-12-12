# App and skill maintenance

## Install

If KimiCU.app is missing, point to the official plugin. For an authorized install, update Kimi Code, open `Plugins`, choose `official` and install `Kimi Computer Use`. Never use a reposted script or binary. After installation run the [routine check](../SKILL.md#health-and-setup) and both signature checks below before host setup.

```bash
codesign --verify --deep --strict /Applications/KimiCU.app
spctl --assess --type execute -vv /Applications/KimiCU.app
```

Reserve these checks for installation and upgrades. If verification fails, report the failing layer and keep evidence for official recovery. Do not bypass Gatekeeper or reinstall a healthy service for a host connection issue.

## Upgrade the app

1. Record the [routine check](../SKILL.md#health-and-setup) and [signature checks](#install) before upgrading. Identify the actual skill source and intended host entrypoints. Preserve existing edits.
2. Use the signed app's official upgrade command:

   ```bash
   /Applications/KimiCU.app/Contents/MacOS/kimi-cu upgrade </dev/null
   ```

   Record the installed and latest versions it prints. EOF prevents an unattended prompt from hanging and grants no consent. Leave login and permission prompts to the user.

3. Repeat both sets of checks after the upgrade. Compare the bundle version, signature, Gatekeeper, service registration and `xpc-ping` permissions with the baseline.

## Prove the new session

1. Open a fresh MCP session with the registered command. Compare the `initialize` server version with the installed bundle version. Discover the live tool schema, then complete `list_apps` and `get_app_state(app=com.apple.finder, mode=ax)`.
2. Treat `Transport closed` on an old connection after upgrade (including existing Antigravity (`agy`) sessions) as a reason to reconnect the affected host session, not to rewrite working registrations (such as `~/.gemini/config/mcp_config.json`) or bypass permissions.
3. A standalone stdio check proves that server session only. For each host in the requested acceptance scope, distinguish skill discovery, MCP connection, tool discovery, completed model tool calls and old-session recovery. Use [host-configs.md](host-configs.md) only for the relevant host. Mark untested layers `UNVERIFIED`.
4. Preserve each host's preferred model and native defaults during explicit Kimi checks.

## Distribute the skill and record results

For skill-only changes, skip the app upgrade. Maintain `adonis-skills/skills/kimi-computer-use/`. When skill content changes, run `pnpm skills:finalize -- skills/kimi-computer-use` from the source repository. After source validation, synchronize intended host entrypoints, compare installed file contents and run the installation manager's source-classification check when applicable. A readable symlink does not prove an existing session loaded the new instructions.

Save a bounded report outside public skill source with old/new versions, rule hashes, host/model when known, verification outcomes, changed files and recovery needs. Do not retain app inventories, window contents or credentials. Reuse an existing authorized updater when present. Do not create another schedule or infer host acceptance from a successful scheduled run. Commit or push only when requested.
