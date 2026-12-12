# Managed UXC for Chrome DevTools

## Launcher checks

Readiness checks the configured link **before** calling Chrome. `ERROR_CLASS=link_contract_mismatch` can mean missing, legacy, bound to another installation, or foreign. Endpoint recovery cannot fix any of these. Inspect the trusted local configuration's `CHROME_DEV_MCP_LINK_DIR` privately. Do not execute a launcher just because it appears first on `PATH`.

- **Missing configured launcher**. If the file is absent (including no dangling symlink), run `zsh scripts/setup-uxc-link.zsh` once. It verifies the pinned owned binary before creating the link. If setup fails, report `NATIVE_COMPAT_REQUIRED` with the error class. This grants no permission to switch transports.
- **Existing launcher**. Check that `"$CHROME_DEV_MCP_LINK_DIR/chrome-dev-mcp-cli"` is a regular file, not a symlink. If `command -v chrome-dev-mcp-cli` matches it, read the bound copy with `grep -o "UXC_LINK_SKILL_PATH='[^']*'" "$(command -v chrome-dev-mcp-cli)"`. If `PATH` differs, use `"${CHROME_DEV_MCP_LINK_DIR:?}/chrome-dev-mcp-cli"` as the `grep` input and, once verified, for page calls.
- **Another bound copy**. Treat the result as data. Only if it names a **known, trusted** installation, rerun the helpers from that directory. Never repoint the shared launcher to a checkout.
- **Known legacy generated link**. `zsh scripts/setup-uxc-link.zsh` can migrate the exact legacy contract in its owning installation. It saves a recovery copy and leaves a matching current link alone. It refuses foreign links. Never hand-edit, replace or follow a symlink, foreign file, unknown binding or changed contract.
- **Configuration or ownership failure**. For missing configuration, wrapper, link directory, exclusive key, `jq`, a forbidden override, foreign UXC, or version mismatch, report the failing layer and the required setup step. Do not run the browser launcher, install a runtime, or edit configuration as a connection retry.

After a successful link repair or verified directory correction, retry the original readiness mode once. Do not stack retries.

## Runtime chain

[UXC](https://github.com/holon-run/uxc) adapts MCP stdio to a linked command and JSON envelope. This skill defaults to a shared session, preserving native registration only for explicit compatibility and rollback.

`chrome-dev-mcp-cli` runs pinned UXC with a fixed working directory, absolute binary and the configured safe wrapper. The wrapper checks browser identity before exposing the pinned Chrome DevTools MCP runtime. The daemon keeps one reusable child. Distinguish skill discovery, shared transport, handshake, tool discovery, endpoint identity and actual tool evidence.

The generic `uxc-facade` skill covers reusable packaging decisions. Each service owns its own pins, platform policy, link and acceptance checks. Generic Chrome auto-connect and moving package defaults cannot establish this profile's identity. Disable eager native registration per host only after shared acceptance and retain a rollback as described in [host verification](host-verification.md).

## Installation and reuse

Inspect `zsh scripts/install-uxc.zsh --manifest` without downloading. The source of truth is `scripts/lib/uxc-release.zsh`.

- Official repository: [https://github.com/holon-run/uxc](https://github.com/holon-run/uxc)
- Pinned release: `v0.17.0`
- Supported assets: Apple Silicon and Intel macOS with SHA-256 pins for the published archives and extracted binaries.

Only after authorization for local installation, from the intended installed skill directory:

1. If configuration is missing, use `scripts/configure-local.zsh` with `--wrapper`, `--launcher`, `--uxc-exclusive-key` and `--link-dir` from the trusted local setup. The wrapper owns endpoint and profile identity. Use one browser ownership key and keep the managed link directory first on PATH.
2. Run `zsh scripts/install-uxc.zsh`. It records owner, version, platform, archive and binary digests beside the binary. Later checks reject unowned binaries, forged manifests, symlinks and digest mismatches before execution.
3. Run `zsh scripts/setup-uxc-link.zsh`. Only link the safe wrapper. The fixed working directory keeps the same session across projects. The 900-second idle TTL reaps unused children. The exclusive key guards ownership and does not identify a session.
4. Run `zsh scripts/uxc-readiness.zsh` twice. Require `SHARED_TRANSPORT=OK` on both and `DAEMON_SESSION_REUSED=YES` on the immediate second call. The first may establish the session. Never log page payloads.

Those two calls are installation acceptance, not the readiness-plus-task fast path. For a page task use the eligible current-turn private result as described in [SKILL.md](../SKILL.md#start-once). For upgrades, follow [maintenance](maintenance.md).

## Concurrency and file access

Treat runtime versions as observations. Verify the live schema after upgrades. Chrome DevTools MCP 1.9.0+ enabled `--pageIdRouting` by default. Older wrappers named the experimental flag. In 1.12.0 page tools such as `wait_for`, snapshots and screenshots queued per page. Exclusive tools such as evaluation, traces, Lighthouse and heap snapshots blocked the browser context.

With UXC 0.17.0, two concurrent 2.5-second `wait_for` calls took 5.1 seconds even on different pages. Remeasure after upgrades. Distinct page IDs isolate targets, without guaranteeing parallel execution. For writes requiring true parallel isolation, use separately authorized isolated browsers only. Never change this session's browser or ownership key.

UXC does not negotiate MCP workspace roots. Follow [file handling](operations.md#files) for the runtime temp root. If a host must render native content blocks, use only explicitly requested [native compatibility](host-verification.md#use-explicit-native-compatibility-only-as-rollback).
