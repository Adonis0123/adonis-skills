# Product adapters

Read **Shared controls** and only the selected product section. The Bash
examples prepare first-call Reviewer arguments for the gate in SKILL.md.
Use installed help for the exact flags, model, sandbox profiles and resume
syntax. Recheck after product, version or configuration changes.

## Shared controls

- Check `sideby disable --json` (`config.families`) or just `disabled.families` in `$HOME/.config/sideby/config.json` when available. Omit paused subscription adapters from automatic selection and recommendations. Family pauses do not disable `proxy.env` API launchers. Do not change subscriptions or silently switch accounts.
- Verify the resolved executable (`CLI`) with `--version` and `--help`. An alias or shim may launch another product. Use a verified executable for the requested product or stop. Verify any requested model without substituting or hard-coding one.
- Require non-interactive, read-only controls and denied prompts (`dontAsk` or equivalent). Prompt instructions alone are insufficient. Record active hooks, plugins and MCPs. Disable them per call where supported. Their presence or an imperfect OS sandbox alone does not require confirmation. Failure to apply required isolation stops the call.
- Require a result the validator can decode. Prefer a native schema. For a product without that option, include the schema in the prompt and require strict JSON. Never scrape prose. The Reviewer validator extracts the **raw** envelope using `--product`. Only use the standalone extractor to inspect a validated payload if needed or for [external fixes](fix-contract.md).
- Key sessions by repo, loop ID, role and canonical product ID. Record version, sanitized invocation, actual session ID, output path and exit code. No credentials, environment dumps or unnamed latest-session resumes. Resume only if the same controls can be enforced.
- Have the host enforce the per-call deadline with an exact process-group timer. A quiet process is still running until the deadline. On expiry terminate only that group, preserve partial output and report timeout. No automatic retry on timeout, disconnect, empty output or unknown delivery.

Work in `"$REPO"`. Set private paths before composing each prompt. Use fresh
files for corrections and keep earlier outputs. Put the bounded instructions,
[Reviewer contract](review-contract.md) and complete frozen bundle in
`$PROMPT_FILE` (mode 0600) unless the adapter specifies file access instead.
Avoid secrets and whole bundles in argv. Check the prepared input and command
before the gate. Send only the verified Fixer assignment to an external writer.

```bash
SCHEMA="$SKILL_DIR/references/review-schema.json"
PROMPT_FILE="$ROUND_DIR/prompt.txt"
REVIEW_STDIN="$PROMPT_FILE"
REVIEW_STDOUT="$ROUND_DIR/raw-review.json"
```

For the host's before/after check, use the builder's existing Git fingerprint
(HEAD, tracked binary diff, untracked names and contents) plus the local branch
and staged state. Exclude upstream counts because a fetch can change them.
An evidence ID alone misses changes outside the selected files. Capture both
checks outside the repo and compare on **every** exit. A failed capture leaves
verification incomplete. This Bash function prints a comparable snapshot.

```bash
review_subject_identity() {
  python3 -IB -c '
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from build_review_bundle import repository_snapshot
print(repository_snapshot(Path(sys.argv[2]))["fingerprint"])
' "$S" "$REPO" &&
    git -C "$REPO" rev-parse --symbolic-full-name HEAD &&
    git -C "$REPO" --no-optional-locks status --porcelain=v2 --untracked-files=all
}
```

## Codex

Check `codex exec --help`. Keep global approval settings before `exec` when
required. Capture the thread ID from JSONL for `--session-id`. Only
`--output-last-message` holds the review object. Never feed the event stream
to the validator.

```bash
REVIEW_STDOUT="$ROUND_DIR/events.jsonl"
REVIEW_CMD=("$CLI" -a never -C "$REPO" exec -s read-only --json
  --output-schema "$SCHEMA" --output-last-message "$ROUND_DIR/raw-review.json" -)
```

If sandboxed tests need caches or temporary directories, let the host run
them and supply evidence. Use a separate `workspace-write` session only in
the authorized isolated checkout for external fixes. Never use
`--skip-git-repo-check` or `--dangerously-bypass-approvals-and-sandbox`.

## Claude Code

Check `claude -p --help`. Safe mode may omit repo instructions, so include
required rules in the prompt. `--allowedTools` alone adds permissions and
does not restrict the available tools. Capture JSON stdout with
`structured_output` and `session_id`. Ignore the human-readable `result`.

```bash
REVIEW_CMD=("$CLI" -p --safe-mode --tools Read,Grep,Glob
  --allowedTools Read,Grep,Glob
  --disallowedTools Write,Edit,MultiEdit,NotebookEdit,Bash,Agent
  --permission-mode dontAsk --output-format json --json-schema "$(cat "$SCHEMA")")
```

For an external Fixer allow only `Read,Grep,Glob,Edit,Write` in a separate
session. Keep Bash and Agent disabled and let the host run checks. Claude
has no OS-level path sandbox. Require the isolated target. Never use
`--dangerously-skip-permissions`.

## Grok Build

Check `grok --help` and inspect `grok inspect --json` for loaded hooks and
plugins. A user hook warning alone differs from a failed sandbox. Confirm
read-only enforcement, narrow tools and disable MCP, subagents, memory and
web. The private prompt file must contain the bundle bytes. Grok cannot rely
on reading an outside path through its sandbox. Do not expand the sandbox.
Capture `structuredOutput` and `sessionId` in JSON stdout. Ignore `text`,
which may contain progress or concatenated attempts.

```bash
REVIEW_STDIN=/dev/null
REVIEW_CMD=("$CLI" --cwd "$REPO" --prompt-file "$PROMPT_FILE"
  --sandbox read-only --permission-mode dontAsk
  --tools read_file,grep,list_dir --disallowed-tools Agent --no-subagents
  --no-memory --disable-web-search --deny 'MCPTool(*)'
  --output-format json --json-schema "$(cat "$SCHEMA")")
```

For an external Fixer use a distinct `workspace` session with `acceptEdits`
and only `read_file,grep,list_dir,search_replace` inside the isolated target.
Keep shell, MCP, subagents, web and memory disabled. Never default to
`--always-approve`.

## Cursor CLI

Resolve `cursor-agent` or `cursor-cli` and verify it actually identifies as
Cursor. Check user, project and managed hooks, MCPs and permissions.
Prefer no MCPs or an existing policy denying `Mcp(*)`, shell and writes.
Never edit settings for preflight. Verify read-only access in sandboxed ask
(default) or plan mode. Confirm this version consumes the schema and full
bundle via stdin. If ignored, return `HUMAN_GATE`. Never fall back to
`--add-dir`, `--trust` or a whole-bundle argument. Cursor's `result` must decode
as one JSON object without surrounding prose. The envelope carries `session_id`.

```bash
REVIEW_CMD=("$CLI" --print --mode ask --sandbox enabled
  --output-format json --workspace "$REPO")
```

This stdin shape was exercised with Cursor Agent `2026.08.11-e8db854`.

Chat resume alone proves neither goal state nor snapshot identity. Do not
default to `--force` or `--yolo`. Only an explicitly authorized Cursor Fixer
in the isolated checkout may use `--force --sandbox enabled` after verifying
denials for shell, MCP, web, Git metadata writes and paths outside the
authorized boundary. Otherwise return `HUMAN_GATE`. Never use `--trust`,
`--approve-mcps` or disable the sandbox.

## agy (Antigravity)

External `agy -p` is an explicitly named Reviewer only. The visible host
uses the native Fixer path in SKILL.md. Confirm `--mode plan`, `--sandbox`,
JSON output and schema support. Require `status=SUCCESS`, `structured_output`
and use `conversation_id` if present. Ignore `response` plan prose.

For argument-only prompts, verify read access through `--add-dir` first.
Set `INPUT_DIR` to a private directory containing only the bundle and
instructions. Also expose the skill references. Set `BOUNDED_PROMPT` to short,
non-secret instructions naming the exact files to read. If access cannot
be established return `HUMAN_GATE`. Never put the whole bundle in argv.

```bash
REVIEW_STDIN=/dev/null
REVIEW_CMD=("$CLI" -p "$BOUNDED_PROMPT" --mode plan --sandbox
  --add-dir "$INPUT_DIR" --add-dir "$SKILL_DIR/references"
  --output-format json --json-schema "$SCHEMA" --print-timeout 540s)
```

Use a CLI timeout shorter than the host deadline when supported. Treat
`--conversation` recovery as unverified until confirmed for this version.

## Historical compatibility evidence

Isolated fixtures exercised Reviewer → separate Fixer → resumed Reviewer on
2026-08-16 with Codex 0.147.0, Claude Code 2.1.224, Grok Build 1.0.4 and
Cursor Agent 2026.08.11-e8db854. All reached validated `NO_FINDINGS` on
refreshed evidence with passing host tests. The host caught a Grok no-op.
On 2026-11-23 agy 1.5.14 read a file-backed prompt via `-p` and `--add-dir`,
found two seeded defects in about 32 seconds and passed full coverage
without mutation. Only the Reviewer was tested for agy. These results do
not verify other versions or replace capability checks.
