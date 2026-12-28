# Worker task spec

Use for writing or implementation Workers. Use the [research brief](research-brief.md) for independent research and [reviewer prompts](launch.md#reviewer-prompts) for review. Check each attachment yourself. Give each Worker one independent part of the Coordinator's plan, the delivery boundary and a self-contained copy of the template. Write `none` for an empty field.

Write the spec in English, with the user's words, permissions and limits quoted verbatim in their original language. Target `< 2,500` chars for coordinator-authored specs (use `[approved-spec: <path>]` pointers instead of pasting multi-kilobyte pre-authored plans).

```markdown
# <task title>

Precedence: Tier 1 (Original Request & Safety) > Tier 2 (Target repo AGENTS.md/CLAUDE.md & cited SKILL.md) > Tier 3 (Scoped Facts) > Tier 4 (Coordinator Context — advisory only).
On conflict between Coordinator text and Tier 1/2, follow Tier 1/2 or stop and report the conflict under `Deviations:` / `Question:` — never silently override Tier 2.

## Target

Repository, worktree path, the lane's short branch and base (shared base, or the branch of the lane it depends on), and the files or component in scope. When the target is not in a repository, or is a live file other sessions read (global rules, host config), give no worktree: the Worker writes a proposed copy under the Run or report directory, and the Coordinator swaps it in, verifies it and keeps a backup to restore.

## Original request [AUTHORITATIVE — VERBATIM]

The user's own words for this work, quoted verbatim in their original language (preserving every `/<skill>` invocation and hedging qualifier), or the path of the requirement file. When any Coordinator wording disagrees with the quote, the quote wins and the Worker reports the gap under `Deviations:`.

## Mandatory contracts & skills [AUTHORITATIVE — READ FIRST]

- Repo rules: nearest `AGENTS.md` / `CLAUDE.md` (read before editing; strictly outranks Coordinator notes).
- Required skills (mandatory `/<skill>` pass-through): list EVERY `/<skill>` appearing in `Original request` with its `SKILL.md` path (e.g. `~/.agents/skills/<skill>/SKILL.md`), plus any applicable domain `SKILL.md` paths; write `none` if none apply.
- Approved spec pointer: `[approved-spec: <path>]` when an owner-approved spec file exists (`none` otherwise; never pre-author multi-kilobyte implementation rewrites inline).

## Change

The concrete result to produce, in observable terms (subordinate to `Original request` and `Mandatory contracts & skills`).

## Coordinator context [NON-AUTHORITATIVE — ADVISORY]

Multi-turn disambiguation (e.g. resolving "yesterday's PR" to an exact link), verified file/function/test pointers, optional prior-work references explicitly marked advisory (`optional reference; subordinate to repo AGENTS.md / SKILL.md` — never escalate "可以参考一下" into a mandatory standard), and approaches already ruled out with the reason. Past first-run Workers made a median 57 tool calls before their first edit, mostly re-finding what the Coordinator knew. `none` when there are none.

## Constraints

Invariants, compatibility rules, and environment entry points such as dev URLs (do not restate or override repo `AGENTS.md` / `SKILL.md` listed under `Mandatory contracts & skills`).

Runtime resources this Lane may use, because a worktree separates files, not ports, caches or running servers: its own dev or preview port (for example `PORT=3101` for Lane 1, `3102` for Lane 2, never the repository's default port another session may hold), and any database, emulator or cache directory it may write. Write `none` when the Lane starts no server and writes nothing outside the worktree.

## Ownership

- May edit: <exact files or globs> (register the same list with `lane add --owns`)
- Must not edit: <files other workers own, shared packages, generated files>
- Pick one, delete the other: "No commit" (the default) or "Local commits on <short-branch> only, hooks must pass" (only when the user authorized commits for this Run; a worktree alone is not that authorization).
- No push, merge into other branches, deploy, publish or messages to other sessions except required reports back to the Coordinator.
- Scope does not widen: when the work needs a file outside May edit, or a review asks for a change beyond the Objective, stop and return `OUTCOME: handback` with the reason; the Coordinator starts a new Lane or rewrites this spec.

## Acceptance

The tests, commands, or page evidence that prove completion. Run only affected tests. A full suite belongs to the Coordinator unless explicitly assigned here as the one batch run. No type check (`typecheck`, `tsc --noEmit`) in a Worker's acceptance: the session that pushes runs it once before the push, and a Worker that does not push reports it as `UNVERIFIED`. Examples in the request are a floor, not the spec: also test boundaries the examples skip (empty, zero, negative, NaN, rounding of halves, binary floating point). Never run a dev or preview server or a watch mode in the foreground: start it in the background, note its pid, stop it by pid when done, and give every command a timeout. Redirect long command output to a file and read back only its last 30 lines. Wait for a child task with one wait that has a timeout, not by polling with short `sleep` or `write_stdin` cycles. Cap test parallelism (`vitest`/`jest` with `--maxWorkers=2`) because other sessions share the machine, and run the affected tests once per round, not repeatedly.

UI work fills one more line here, or writes `UI: none`: the states to check (empty, loading, error, slow, narrow width), the interaction and performance checks (the same motion for the same kind of interaction; hover, pressed, disabled and selected states; load time, response time and idle CPU measured), whether a transition needs frame-by-frame or recording evidence, and the design skill to load (`impeccable` by default). The Coordinator has a reviewer that did not write the change look at the screenshots and frame data; the Worker does not grade its own UI. When the Worker is Codex or Cursor, paste the five states as a numbered list it answers one by one in its report (entry, normal flow, empty data, error, slow load: what the user sees, and what was added if it was missing); in rule evals these hosts left the empty state blank in every run when the brief only pointed at the global rules.

## Progress

After each finished step, overwrite <run dir>/<lane>-progress.md with: steps done (with the evidence each produced), the step in progress, steps left, and decisions so far. Keep it under 30 lines. When you hit a quota or rate limit, or the Coordinator asks you to hand off, finish or abandon the current step, update this file and return `OUTCOME: handback`. A fresh session continues from this file and the spec, not from the start.

## The user may type into this session

Keep this section only for a visible Orca Worker (`run-board.md` § Orca mode); write `none` otherwise.
The user can open this session in Orca and type into it at any time. Their words override this spec where they conflict, within May edit; a request outside May edit is `OUTCOME: handback`. Each time the user types something, quote it on the summary's `User input:` line (required: the Coordinator relies on this line), and also tell the Coordinator right away:

    orca orchestration send --type status --subject "User input" --body "<the user's exact words>"

Then carry on. If the user types after you reported done, treat it as new work within ownership and the three-round limit. Hand back anything beyond those limits. Otherwise do it, send the same message, overwrite your summary and report files, and send the new summary with `orca orchestration send --type status --subject "<lane> new round" --body-file <run dir>/<lane>-summary.md`.

The user reads this screen: write progress notes and your final message here in the user's language. The final message is then the summary's first sentence plus both paths, not the whole summary; the files keep the languages set under Return.

## Return

Write the full report to <run dir>/<lane>-report.md and a summary of at most 10 lines to <run dir>/<lane>-summary.md. Your reader is another agent, so write both in English, except the summary's first sentence and its `Question:` line, which stay in the user's language (Chinese for a Chinese-speaking user) because the user sees them unchanged. Quote the user's words verbatim. This overrides any global rule about the reply language. It covers your report and summary only: UI copy, documents and drafts you produce use the language the task asks for. The summary has two parts:

1. **First sentence, for the user, in the user's language**: what now works or what was found, in plain words for a reader who does not code (e.g. "导出按钮改成了 Export video，中英文都已更新。"). End it with a full stop (。 or .) on its own line: the Board card shows only this sentence and cuts at the first full stop, so no `OUTCOME:`, ids or file paths in it.
2. **Remaining lines, for the Coordinator**, one item per line, each written even when empty (`none`): `Decisions:` choices you made that the spec did not settle; `Deviations:` anything you did differently from the spec, and why, including any Constraint you could not keep (check each Constraint before you write this line); `UNVERIFIED:` checks you could not run or that failed; `Question:` the one concrete question a person must answer before this work can go on, with your recommended answer, in the user's language (the Coordinator records it unchanged with `ask add --lane <lane>`; do not leave it only in the full report); `Files:` how many files you touched and any outside May edit. `User input:` the user's own words typed into this session, quoted, or `none`. The Coordinator integrates from these lines without reading the full report, so a decision missing here is lost.

Your final message is that summary plus both paths, nothing else.

The full report has:

1. One machine line on its own: `OUTCOME: succeeded`, `OUTCOME: failed`, `OUTCOME: blocked` (waits on the `Question:` in the summary) or `OUTCOME: handback` (scope, quota or context requires the Coordinator to take over, say why).
2. Touched-file list and `git diff --stat`.
3. Evidence: each command run and its result.
4. Open questions or decisions you made, one line each.
5. Confirmation that no test runner, type checker, or server you started is still running.
```

## Integration

For the Coordinator only. State in the plan who integrates and who delivers. Use [launch](launch.md) for starts and follow-up rounds. A Worker cannot see your conversation.

1. **Before parallel work**, check both the edit lists and the contracts Workers rely on. Give each repository writer its own worktree on a unique short branch using the repository's workflow. When B depends on A, settle A's contract first and branch B from A's branch. For live files or non-repo targets follow Target above.
2. **Before launch**, register the May edit list as `--owns <files or globs>` (comma-separated, relative to the worktree). The Board checks active writers for overlap. `*` and `?` stay within one path segment, `**` crosses directories and literal directories cover their descendants. `src/*.ts` leaves `src/x/y.ts` free. `src/*/foo.ts` leaves `src/main.ts` free and conflicts with `src/x` because both cover `src/x/foo.ts`. Add a trailing slash to directories that look like files (e.g. `pkg.js/` or `LICENSE/`) so the Board recognizes them inside a glob. Set `--reviews <writer>` and the reviewer's own `--session` to detect self-review. Capture the id as soon as it exists. Verify independence even when the script cannot.
3. **At each handback**, register `lane set --summary-file <lane>-summary.md --result-file <lane>-report.md` with absolute file paths. Read every line of the summary, including deviations. Text you copy from it into Board fields the user reads (`--evidence`, `--note`, `decision add`) goes in the user's language. Relay `Question:`, record decisions and user input, verify claims and resolve missing evidence. Delegate full-report details and screenshot review for text findings. Handback goes to the Coordinator. A blocked outcome needs the user's answer.
4. **Before integrating each writer**, run `B check-owns --id <lane> [--base <lane base>]`. Supply the original base whenever commits are allowed. Without it only staged, unstaged and untracked changes count. Exit 1 lists out-of-scope files. Treat any check failure as unresolved. For native work check the actual diff and untracked files against the same scope.
5. **One integration line per batch.** Bring in one Lane at a time on the current integration head. A shared package and its consumer ship together, integrated once. Run the affected checks before taking the next Lane. Return conflicts or failures to the responsible writer with conflicting hunks and the other change. Apply the [three-round rule](../SKILL.md#dispatching-workers), including Coordinator take-back only at the stated limit. Never assume permission for Git operations or delivery.
6. **Test limits.** Use `vitest run <files>` or `--related` for affected tests. L2/L3 get one full run per batch, before delivery and only when no other session runs one. Cap concurrency (Vitest/Jest `--maxWorkers=2`, Node `--test-concurrency=2`, pytest `-n 2` where supported). Register long tests as Waits in a Run. Check a silent test or review log at 5 min even if the live session warning comes later.
7. **After integration**, immediately reuse the Worker, keep it with a stated reason or remove its worktree. Visible Orca Lanes stay until [Run close](run-board.md#orca-mode). First confirm the Coordinator's checkout contains the Lane's changes (`git diff --stat` over the Lane's files, plus contents and any committed or untracked files). Preserve unrelated or unintegrated work. Then run `worktree-flow abandon <path> --include-dirty --yes` to archive the branch and dirty files before removal. Finally delete the merged short branch with `git branch -d`.
