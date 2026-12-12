# Apply a comment cleanup

Limit comment edits to the selected paths. Use the repo's docs and gate locations for the supporting files below. Respect stricter user limits. If they prevent recording a debt or decision, keep the source comment and report the gap.

## Preserve context before deleting

- For each Excuse being removed, append one line to `docs/comment-debt.md` with the file, original line/symbol, problem and removal condition. Use the repo's tracker instead only with explicit posting permission. Keep the comment if recording fails.
- Move the full decision into the repo's ADR directory using its next number (e.g. `docs/adr/0002-...md` after `0001`). Use `domain-modeling` if installed. Leave the matching reference at each affected site in scope.
- Apply the remaining classifications without duplicating existing markers.

## Install the ratchet

Check the repo's existing gate and `scripts/comment-ratchet.py` for a ratchet. Reuse it in place even if it differs from the bundled version. Copy the bundled [comment_ratchet.py](../scripts/comment_ratchet.py) to an unused repo path only if no ratchet exists.

For a **new** baseline only, run `snapshot` with the report's paths and exclusions. If the script is in scope, also exclude its exact path. Otherwise its docstrings can break the check as soon as Git tracks it. Adapt this whole-repo example to the measured scope and actual script path.

```sh
python3 scripts/comment-ratchet.py snapshot . --exclude '(^|/)vendor/' --exclude '\.gen\.' --exclude '_pb2\.py$' --exclude '(^|/)([^/]+\.lock|package-lock\.json|pnpm-lock\.yaml)$' --exclude '^scripts/comment-ratchet\.py$'
python3 scripts/comment-ratchet.py check
```

- For an existing baseline, preserve its coverage and never raise it. Use `check --tighten` to save a drop for the same scope. Flag incompatible scope or exclusions instead of overwriting another check.
- `check` takes **no paths**. It reads `.comment-baseline.json` and fails on growth of the scoped total. Files listed are clues. Moves within scope pass when the total stays flat.
- Wire `check` once into an existing `package.json` script, pre-commit (`pass_filenames: false`), lefthook or CI step. If CI already calls a gate such as `npm run lint`, extend that script so local and CI checks agree. Do not add a hook framework.
- For direct or indirect CI runs, ensure the job has Python and installs `cloc` before the gate (e.g. `apt-get install -y cloc` on Ubuntu).

## Verify the result

Rerun the same report. Give all three before/after counts separately from actual deletions. Run the repo's tests or build for edited files, including relevant codegen, docstring and empty-block checks.

Report all three gate exit codes.

1. Run `check` on the cleaned tree (0).
2. Add an isolated, unmarked full-line comment in an **already tracked**, in-scope file recognized by `cloc`. Separate it from marked blocks with a blank line. Run `check` again (1 for count growth).
3. Even on error, undo only the probe and verify `check` returns 0 again. A missing dependency, bad invocation or unavailable probe file leaves the proof unverified.
