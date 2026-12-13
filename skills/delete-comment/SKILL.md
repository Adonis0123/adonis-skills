---
name: delete-comment
description: "Audit code comments (tautology/stale/excuse/decision/directive), prune noise, move decisions to ADRs, add comment ratchet. 清注释、删注释。Not for writing docstrings."
metadata:
  author: adonis
  version: "1.0.0"
disable-model-invocation: true
---

# Delete Comment

**When to use** — “清理注释”, “注释审计”, “audit the comments” or “clean up the comments”. For “删掉能省多少行”, estimate deletions without editing.

**Audit by default.** For estimates, advice or “先别改代码”, report in chat and stop. No repo writes. For authorized cleanup (“clean up”, “清掉”), apply after classification without asking again.

Never edit another skill. Leave changes unstaged. No `git add`, commit, push, PR or external posting unless explicitly requested.

## Measure

At the target Git root, use this file's directory for `<skill>` and the requested paths or `.` for scope. Exclude all vendor, generated and lockfile paths from measurement and edits. Adapt the patterns below.

Run the initial `report` alongside file discovery. Read its source only for troubleshooting. For audits, read tests and gates without running them. Skip extra `cloc` probes (`--ignored=-` writes a file).

```sh
python3 "<skill>/scripts/comment_ratchet.py" report --top 30 . --exclude '(^|/)vendor/' --exclude '\.gen\.' --exclude '_pb2\.py$' --exclude '(^|/)([^/]+\.lock|package-lock\.json|pnpm-lock\.yaml)$'
```

Only tracked files count. Reuse this scope and exclusions. Explicit `.` overrides paths in `.comment-baseline.json`. Saved exclusions and markers still apply. If measurement fails, report why without editing or guessing. Missing `cloc`? Suggest `brew install cloc` or `apt install cloc`.

## Classify in context

Read ranked files, adjacent code, tests and gate config together, with `report` for small known scopes. Sample each language. For cleanup cover the full scope beyond the top 30. Above ~40 files, use one read-only subagent per directory returning a table if authorized and available, else batch by directory.

Keep and report **exceptions** separately. Protect sole comments in empty blocks (`catch`, `except: pass`), exported JSDoc and runtime docstrings (check codegen, `__doc__`, CLI, OpenAPI and doctests). Keep spec/RFC/ADR headers unless the target is demonstrably wrong or gone.

Classify each remaining comment once, even in exempt blocks. A single `WHY:`, `HACK(`, `ADR-<n>`, built-in directive or `config.extraMarkers` regex exempts a contiguous block. Unmarked docs can still count.

- **Directive** — Preserve legal text and tool instructions verbatim (SPDX, eslint-disable, @ts-expect-error, noqa, type: ignore, pragma: no cover).
- **Stale** — Delete verified contradictions with code/tests and obsolete references to behavior, code, tickets or history.
- **Excuse** — A live shortcut (`TODO`, `FIXME`, hack, temporary, for now, should be). Record before deleting or retain as `HACK(<issue>)` with a removal condition.
- **Decision record** — Keep non-obvious reasons. If deletion risks a bug, classify here. Use one `WHY:` for a short local reason. For long or cross-file decisions, match the same ADR at each site (`0002` → `ADR-0002`).
- **Tautology** — Delete only what restates the code without explaining why.

## Report or apply

- Give scope, `commentLines`, `allowedLines` and `countedLines`. `countedLines` is the upper bound of lines shed, not the estimate: in a well-kept repo most counted lines are decision records or code-coupled docs. Include a table of all five classes plus kept exceptions, with block/line counts and quoted `file:line` examples.
- Give sampled/total files with comments and counted lines (`x/y`). Of the `x` counted lines read, let `d` be removable Tautology, Stale and Excuse **lines**. Estimate `d × y / x`, or give observations only if `x = 0`. Separate exempt deletions and count drops from new markers.
- List proposed ADR titles, one line per issue, and the existing gate for a total-count check (CI needs `cloc`). Under **Not covered** name excluded paths, untracked files, unsampled areas, unknown languages and trailing comments (`cloc` counts those lines as code).

Only for authorized edits, read [references/apply.md](references/apply.md) before writing. It covers debt, ADRs, ratchet setup, CI and verification.
