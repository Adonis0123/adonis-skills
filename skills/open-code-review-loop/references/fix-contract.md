# Fixer delivery and verification

Use the external section only for an authorized external workspace Fixer.
For an ambiguous or ineffective repair by any Fixer, jump to **Failures**.

## External workspace Fixer

Use the isolated `REPO` frozen before round 1 and a separate session with the
[selected adapter](adapter-contracts.md). A whole-workspace sandbox and a
later diff cannot enforce paths on the user's original checkout.

Send only verified `Fix` rows, IDs, target paths, required repairs, acceptance
checks, current evidence ID and write boundary. Require the Fixer to re-read
current code, make the smallest coherent edit and then return exactly one
[fix-schema.json](fix-schema.json) object. No Markdown or extra fields.
Include all assigned IDs exactly once, a nonempty summary and unique canonical
repo-relative paths. `FIXED` requires null `block_reason`. `BLOCKED` requires
a concrete reason. Never grant Git or external actions.

Capture the raw result with the product's envelope rules and **Fixer** schema.
For a known delivery, extract once and validate against the actual assignment.
Build the Bash array `FINDING_ARGS` with one `--finding-id "$ID"` pair per row.

```bash
python3 "$S/extract_product_output.py" --product "$FIXER_PRODUCT" \
  --input "$ROUND_DIR/raw-fix.json" --output "$ROUND_DIR/fix.json" &&
  python3 "$S/validate_fix_result.py" --fix "$ROUND_DIR/fix.json" \
    --evidence-id "$CURRENT_EVIDENCE_ID" "${FINDING_ARGS[@]}" \
    --output "$ROUND_DIR/fix-validation.json"
```

Return to host verification in SKILL.md even after a failed command. Derive
changes from the actual Git baseline. Never trust `FIXED`, `changed_paths`,
summaries or claimed tests. Reopen cited code before accepting a repair.

## Failures

- **Missing Git baseline or diff.** Stop `UNVERIFIED` with mutation unknown. Never invent files, hunks, lack of change or test results.
- **Timeout, disconnect, nonzero exit or truncated delivery after possible writes.** Inspect Git. If mutation is observed, report `UNVERIFIED: DELIVERY_UNKNOWN_WITH_MUTATION` and the actual diff. Otherwise report `UNVERIFIED` with what is known. Never retry or reset.
- **Known delivery, malformed report.** Check for writes first. Request at most one same-session format correction without replaying edits. A second failure → `UNVERIFIED`.
- **Delivered `FIXED`, unchanged Git/evidence and finding still reproduces.** Classify as `FIXER_NO_MUTATION`. Allow one correction in the same Fixer session. If still ineffective, stop `UNVERIFIED`. Do not send unchanged evidence to the Reviewer.
- **`BLOCKED` or disagreement.** Report `HUMAN_GATE` for a needed decision and `UNVERIFIED` for missing verification.
