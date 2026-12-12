---
name: open-code-review-loop
description: "Run bounded OCR-delegation review-fix-re-review loop until NO_FINDINGS across codex/claude/grok/cursor. Not for one-shot review (open-code-review-delegate)."
metadata:
  author: adonis
  version: "1.9.0"
disable-model-invocation: true
---

# Open Code Review Loop

**When to use** — “修复并复核直到通过”, “反复 review 到 validated clean”, “重新审到 clean”, “复审到零 findings” or “审到干净”. Use `ocr delegate` on Git changes. Use an external `agy` Reviewer only by request.

## Route before tools

Use for a Git **fix + independent re-review** loop or its continuation.
`ocr delegate` (open-code-review) selects files and resolves rules. Only the
read-only Reviewer returns `NO_FINDINGS`. The host verifies it and owns the result.

- Packet protocol, `.review-handoff`, `review-loop run` or Grok consult → `agentic-review-handoff`.
- Named path + architecture scan-fix-rescan → `architecture-hardening-loop`.
- One OCR pass → `open-code-review-delegate`. Skip other one-shot or read-only reviews, fixes alone, non-Git work and publication.
- On redirect, do not start OCR, copy the other protocol or claim `CLEAN`.
- Respect planning, explanation and read-only limits. For [handoffs or interruptions](references/rounds.md), resume at the known step in the same checkout.

Explicit invocation for the full loop authorizes reversible local fixes. No
start or scope reconfirmation. Never commit, push, merge, rebase, deploy,
message others, reset changes or assume authority for destructive or
security-sensitive decisions.

## Build the scope first

1. Set `REPO` to the current Git root. Stop outside Git. Missing `ocr` (known `which ocr` failure or builder exit 3) → `MISSING_DEPENDENCIES` immediately. No installation, substitutes, contracts or Reviewer.
2. Default to workspace changes and native host fixes. For an external workspace Fixer, verify a user-authorized isolated checkout with the intended snapshot. Freeze it as the only `REPO` before round 1. Missing isolation or external `agy` Fixer → `HUMAN_GATE`. No worktree creation or patch transfer.
3. Set `SKILL_DIR` to this skill's directory. Keep each round private and outside the repo. Add supplied options once inside the Bash function.

```bash
S="$SKILL_DIR/scripts"
build_review_evidence() {
  python3 "$S/build_review_bundle.py" --repo "$REPO" --output "$1"
}
ROUND_DIR="$(mktemp -d)" &&
  BUNDLE="$ROUND_DIR/bundle.json" &&
  build_review_evidence "$BUNDLE"
```

Preserve `--exclude` (repeatable), `--rule` and `--background-file` (preferred
for long or sensitive input) or `--background`. Use `--allow-excluded-reason`
only for exact reasons the user accepted. Historical `--commit` or paired
`--from-ref` and `--to-ref` (OCR `--from/--to`) are read-only. Pin the resolved
refs for rebuilds and skip all Fixer setup.

Use the builder's **stdout**. It runs preview and grouped rule selection.
Other build failures → `UNVERIFIED`. Never hand-edit or commit a bundle.

- Any `unaccepted_excluded_files` → `UNVERIFIED: INCOMPLETE_COVERAGE`, even with zero selected. Keep all raw exclusions. `default_path` and `user_exclude` are accepted automatically. Missing reasons, binary and other unsupported types block by default.
- Summary `reviewable_files` **already includes** supplemental files. In the bundle, combine `reviewable_files` and `supplemental_reviewable_files`. Only `unsupported_ext` Markdown (`.md`, `.mdx`) is promoted, even if that reason was accepted.
- Zero `ocr_reviewable_files`, supplemental and unaccepted → `CLEAN 0/0` for this scope. Skip product selection, references, gate and AI. This cannot close a ledger or clear earlier unreviewed fixes.

Run relevant tests as host verification even when excluded. Tests never add
reviewed files. Failed or stale required checks prevent `CLEAN`.

## Select once for nonempty scope

Honor assigned roles. One unqualified product is Reviewer. Use separate
sessions even for the same product. A visible Claude Code, Codex, Grok Build,
Cursor or Antigravity (`agy`) host fixes directly with native tools.

- Check [shared controls and the selected adapter](references/adapter-contracts.md) once per configuration. Verify pause state, product identity and capability before recommending or invoking a CLI. Missing required binary → `MISSING_DEPENDENCIES`. Incompatible named product or no safe choice → `HUMAN_GATE`.
- No Reviewer named → recommend an installed, capable non-host product from `codex`, `claude-code`, `grok-build`, `cursor-cli`. With defaults requested or questions unavailable/refused, take and record that choice. Otherwise ask once with the host question tool (`ask_question` on interactive agy). The user may choose the host product.
- Only automatic choices may fall back to the next eligible product at preflight. Record the fallback. Never recommend or auto-select external `agy`.

Freeze the `OCR Review Contract` before round 1. Record repo, target, loop ID,
roles, sessions, scope, accepted exclusions, writable source/test paths,
background, checks, prohibited actions and limits. Default to 10 minutes per
call and **3 rounds** plus recorded user grants. Keep all calls in the loop.

## Review one snapshot

Give the Reviewer the contract, complete bundle including `evidence_id` and
background, nearby read-only context and [review instructions](references/review-contract.md).
Pass [the schema](references/review-schema.json) by path or file content.
No separate schema read is needed in the host's context.

1. Set `REVIEWER_PRODUCT` to the canonical ID. Prepare the adapter's Bash array, private input and deadline. Freeze Git identity. Immediately before **each** real call, including corrections, chain the gate with `&&`. It records `started` on success. Never use it to query the count. Omit `--history`.

   ```bash
   python3 "$S/validate_round.py" --check-call --bundle "$BUNDLE" &&
     "${REVIEW_CMD[@]}" < "$REVIEW_STDIN" > "$REVIEW_STDOUT"
   ```

   On refusal, do not call. Follow [the gate result](references/rounds.md).

2. Recheck Git identity immediately on exit, including failure. Mutation → `UNVERIFIED: REVIEWER_MUTATED_SUBJECT`. Report actual diff, no retry or reset. Timeout or ambiguous delivery → `UNVERIFIED`. The round stays used.
3. Run `build_review_evidence "$ROUND_DIR/recheck.json"` **before recording a verdict**. Compare `evidence_id`. If different, discard the verdict, log `evidence-drift` and [handle the new snapshot](references/rounds.md). Repeated drift → `UNVERIFIED`.
4. For matching evidence, submit the raw envelope once, including malformed or missing product fields. The validator handles extraction and identity. Append `--session-id` for a trusted ID outside the envelope. Use fresh output paths per attempt.

   ```bash
   python3 "$S/validate_round.py" --bundle "$BUNDLE" \
     --review "$ROUND_DIR/raw-review.json" --product "$REVIEWER_PRODUCT" \
     --output "$ROUND_DIR/validation.json"
   ```

Check exit code and stdout. For [malformed output](references/rounds.md),
gate at most one same-session format correction on unchanged evidence.
A second failure blocks even a fresh ID. Actual missing coverage →
`UNVERIFIED: INCOMPLETE_COVERAGE`.

## Decide from the validated result

Use validation for counts. Read `findings` and `block_reason` from the
validated product payload. Never infer them from counts.

- `BLOCKED` can be valid. Report its reason as `UNVERIFIED` or `HUMAN_GATE` for a real decision. No fix.
- `NO_FINDINGS` → `CLEAN` only with `valid` and `clean` true, unchanged evidence, 100% combined coverage, zero skipped, zero unaccepted exclusions and current passing checks.
- `FINDINGS` → historical fix requests stop at `HUMAN_GATE`. For workspace findings at `rounds_used == round_budget`, follow [the budget decision](references/rounds.md) **before fixing**. Without a grant stop at `HUMAN_GATE`. When unattended, defer once without asking or editing.

### Repair verified workspace findings with a round left

1. Reopen cited code and verify each issue independently. Record `Reject` with counter-evidence. Route `Human decision`, unresolved disagreement or no verified edit to `HUMAN_GATE`. Never edit to silence a false positive.
2. For `Fix` rows only, record actual pre-fix Git state. The host re-reads current code and makes the smallest coherent repair in bounds. Only an [external Fixer](references/fix-contract.md) needs a [Fixer schema](references/fix-schema.json), extraction and validation.
3. Compare actual status, diff and untracked content against the baseline. Out-of-scope writes → `HUMAN_GATE`. For no change, lost delivery or missing diff, use [Fixer failures](references/fix-contract.md) first.
4. Any source/test edit invalidates previous evidence, checks and verdict. Run host acceptance checks on the new state. Failed or stale checks → `UNVERIFIED`. Rebuild and re-review. Resume the exact Reviewer if reliable, else give a fresh read-only session the findings record and new bundle. Never re-review unchanged validated evidence.

## Report

Return `OCR Review Loop Result` with the state and exact stop point, repo/target,
scope and exclusions, roles and session recovery, rounds used/budget, grants
and user words, ledger path, final evidence ID, reviewed/combined, skipped
and unaccepted counts, fixed/rejected/open findings, deferred decision and
location, verification and Git/external actions (none). Mark unavailable
evidence explicitly. For `CLEAN` include the final validation and matching IDs
or the three zero counts from the builder. Never imply approval otherwise.
