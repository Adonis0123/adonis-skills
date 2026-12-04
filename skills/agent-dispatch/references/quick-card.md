# Run Board Quick Card (Routine Runs)

Read this instead of `run-board.md` (~52 KB) for normal Runs. Open `run-board.md` only for Orca mode, handoffs, billing/quota edge cases, or schema details.

## Skip a Run when

Single writer, one account, no cross-product review, and user did not ask for a Board → use native steps/subagents + `sideby sessions`.

## In Orca

When `orca status --json` reports `result.runtime.reachable: true`, start Claude write Lanes as visible Orca sessions and wait with `orca orchestration check` (`run-board.md` § Orca mode, steps 1-9); Codex, Grok, reviewers, researchers and API-billed Lanes stay headless.

## 6 Core Commands

Define `B() { python3 <skill>/scripts/dispatch_board.py "$@"; }` (never `$B`). `--run <dir>` works before or after any subcommand.

1. `B init --objective "<goal>" --account <acct> --coordinator-session <id>`
2. `B sync --run <dir>` (stdin JSON or `--file <path>`): idempotent batch upsert for `steps`, `lanes`, `waits`, `decisions`, `commits`, `artifacts`, `asks` in one turn (enforces `--owns`, round 1–3, quota/budget, no self-review).
3. `B watch --run <dir> --timeout 600` (background): polls every 15s, **auto-refreshes HTML Board** on changes, exits on event or 10-min cap.
4. `B open --run <dir> [--panel]`: opens live sideby Panel `/runs/<id>` only when local sideby supports it (`app=="sideby"` + `200 text/html`), else falls back to static HTML and states live vs static.
5. `B show --run <dir> --compact-pointer`: ≤3-line post-compaction recovery (~60 tokens, read-only). Lead replies with `B show --line`.
6. `B close --run <dir>` (blocks on unfinished Steps, running Waits, open Asks unless `--force`). Resume a closed Run with `B reopen --id <run_id>` (or `--run <archive_dir>`).

## `sync` JSON Example

```bash
B sync --run "$RUN_DIR" <<'JSON'
{
  "steps": [{"id": "S1", "title": "实现", "state": "working", "note": "已派 B1"}, {"id": "S2", "title": "验收", "state": "queued"}],
  "lanes": [{"id": "B1", "title": "核心模块", "role": "write", "account": "claude:work", "pool": "claude:work", "billing": "subscription", "owns": "src/core/**", "output": "B1.jsonl", "state": "working"}],
  "waits": [{"id": "W1", "title": "CI", "stage": "测试中", "log": "ci.log"}],
  "decisions": [{"what": "方案", "choice": "批量 sync", "why": "省上下文"}],
  "commits": [{"repo": "/repo", "hash": "abc1234", "subject": "feat: ..."}],
  "artifacts": [{"lane": "B1", "path": "/shot.png", "label": "验收图"}],
  "asks": [{"id": "A1", "question": "上线吗？", "recommend": "上", "evidence": "测过", "blocks": "发布"}]
}
JSON
```

Open `asks` update in place or accept `"answer"`; answered `asks` reject edits; `lanes` support `summary_file`/`result_file`; identical replays preserve timestamps.

## Hard Rules That Bite Most

- **NEVER append `2>/dev/null || true`** to `dispatch_board.py`; missing IDs list existing IDs for 1-turn self-correction.
- **NEVER `close` mid-task** before final delivery; keep open across pauses, or `reopen` if resumed.
- **NEVER `Read`** Board HTML, `run.json`, `.jsonl`, or full reports into Coordinator context; read only Worker ≤10-line summaries and delegate screenshots/reports to subagents.
- **Plain words**: 任务 / 外部等待 / 问题 / 账号额度 (not Lane/Wait/Ask); lead replies with `show --line`; send a status line every ≤10 min.
