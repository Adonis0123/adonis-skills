# Worker task spec

Copy this template into one file per worker. Every field is required; write `none` rather than deleting a field.

```markdown
# <task title>

## Target

Repository, worktree path, the lane's short branch and base (shared base, or the branch of the lane it depends on), and the files or component in scope. When the target is not in a repository, or is a live file other sessions read (global rules, host config), give no worktree: the Worker writes a proposed copy under the Run or report directory, and the Coordinator swaps it in, verifies it and keeps a backup to restore.

## Change

The concrete result to produce, in observable terms.

## Original request

The user's own words for this work, quoted, or the path of the requirement file. The Coordinator's wording above is a retelling; when it disagrees with the quote, the quote wins and the Worker reports the gap under `Deviations:`.

## Ruled out

Approaches already tried or rejected, with the reason, and facts already checked, so the Worker does not redo them: include the entry files, functions and tests the Coordinator already located, with paths. Past first-run Workers made a median 57 tool calls before their first edit, mostly re-finding what the Coordinator knew. `none` when there are none.

## Constraints

Invariants, compatibility rules, repository instructions to read first (nearest AGENTS.md / CLAUDE.md), and environment entry points such as dev URLs.

Runtime resources this Lane may use, because a worktree separates files, not ports, caches or running servers: its own dev or preview port (for example `PORT=3101` for Lane 1, `3102` for Lane 2, never the repository's default port another session may hold), and any database, emulator or cache directory it may write. Write `none` when the Lane starts no server and writes nothing outside the worktree.

## Ownership

- May edit: <exact files or globs> (register the same list with `lane add --owns`)
- Must not edit: <files other workers own, shared packages, generated files>
- Pick one, delete the other: "No commit" (the default) or "Local commits on <short-branch> only, hooks must pass" (only when the user authorized commits for this Run; a worktree alone is not that authorization).
- No push, merge into other branches, deploy, publish, or messages to other sessions.
- Scope does not widen: when the work needs a file outside May edit, or a review asks for a change beyond the Objective, stop and return `OUTCOME: handback` with the reason; the Coordinator starts a new Lane or rewrites this spec.

## Acceptance

The tests, commands, or page evidence that prove completion. Run only affected tests; no full suite unless listed here. No type check (`typecheck`, `tsc --noEmit`) in a Worker's acceptance: the session that pushes runs it once before the push, and a Worker that does not push reports it as `UNVERIFIED`. Examples in the request are a floor, not the spec: also test boundaries the examples skip (empty, zero, negative, NaN, rounding of halves, binary floating point). Never run a dev or preview server or a watch mode in the foreground: start it in the background, note its pid, stop it by pid when done, and give every command a timeout. Redirect long command output to a file and read back only its last 30 lines. Wait for a child task with one wait that has a timeout, not by polling with short `sleep` or `write_stdin` cycles.

## Progress

After each finished step, overwrite <run dir>/<lane>-progress.md with: steps done (with the evidence each produced), the step in progress, steps left, and decisions so far. Keep it under 30 lines. When you hit a quota or rate limit, or the Coordinator asks you to hand off, finish or abandon the current step, update this file and return `OUTCOME: handback`. A fresh session continues from this file and the spec, not from the start.

## The user may type into this session

Keep this section only for a visible Orca Worker (`run-board.md` § Orca mode); write `none` otherwise.
The user can open this session in Orca and type into it at any time. Their words override this spec where they conflict, within May edit; a request outside May edit is `OUTCOME: handback`. Each time the user types something, quote it on the summary's `User input:` line (required: the Coordinator relies on this line), and also tell the Coordinator right away:

    orca orchestration send --type status --subject "User input" --body "<the user's exact words>"

Then carry on. If the user types after you reported done, treat it as new work: do it, send the same message, overwrite your summary and report files, and send the new summary with `orca orchestration send --type status --subject "<lane> new round" --body-file <run dir>/<lane>-summary.md`.

## Return

Write the full report to <run dir>/<lane>-report.md and a summary of at most 10 lines to <run dir>/<lane>-summary.md, in the user's language (Chinese for a Chinese-speaking user). The summary has two parts:

1. **First sentence, for the user**: what now works or what was found, in plain words for a reader who does not code (e.g. "导出按钮改成了 Export video，中英文都已更新。"). End it with a full stop (。 or .) on its own line: the Board card shows only this sentence and cuts at the first full stop, so no `OUTCOME:`, ids or file paths in it.
2. **Remaining lines, for the Coordinator**, one item per line, each written even when empty (`none`): `Decisions:` choices you made that the spec did not settle; `Deviations:` anything you did differently from the spec, and why, including any Constraint you could not keep (check each Constraint before you write this line); `UNVERIFIED:` checks you could not run or that failed; `Question:` the one concrete question a person must answer before this work can go on, with your recommended answer (the Coordinator records it unchanged with `ask add --lane <lane>`; do not leave it only in the full report); `Files:` how many files you touched and any outside May edit. `User input:` the user's own words typed into this session, quoted, or `none`. The Coordinator integrates from these lines without reading the full report, so a decision missing here is lost.

Your final message is that summary plus both paths, nothing else.

The full report has:

1. One machine line on its own: `OUTCOME: succeeded`, `OUTCOME: failed`, `OUTCOME: blocked` (waits on the `Question:` in the summary) or `OUTCOME: handback` (the work is beyond this spec's scope; say why).
2. Touched-file list and `git diff --stat`.
3. Evidence: each command run and its result.
4. Open questions or decisions you made, one line each.
5. Confirmation that no test runner, type checker, or server you started is still running.
```

Keep the spec self-contained: the worker cannot see the coordinator's conversation. For a follow-up round, resume the writer's session and send only the delta (review findings, the coordinator's decisions, what to change) plus the original spec path.

Register both files with `lane set --summary-file <lane>-summary.md --result-file <lane>-report.md`. The Coordinator reads the whole summary (both parts), not the full report; the full report goes to the Board's report page, or to a subagent when a detail must be checked (see `context-budget.md`).
