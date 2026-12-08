# Cross-invocation ledger

A single invocation's Candidate Ledger only dedupes within one session. Without a durable copy, every new invocation starts empty: Backlog and Reject decisions are lost, and the scanner re-raises the same fingerprint under a new title or from a neighbouring scope. That is the main source of "the scan always finds something new". The durable ledger fixes this. It lives outside the repository, so it needs no commit and survives worktree removal.

## Location

```bash
<skill-dir>/scripts/scope-state.sh <frozen scope paths...>
# -> {"ledger": "...", "repoKey": "...", "digest": "...", "fileCount": N}
```

- `ledger`: `${AGENT_STATE_DIR:-$HOME/.local/state}/architecture-hardening-loop/ledgers/<repoKey>.md`. `repoKey` comes from the `origin` URL, so every worktree of one repository shares one ledger.
- `digest`: hash of path + blob id for every tracked or untracked (not ignored) file in scope. It does not depend on HEAD, branch, or worktree. Do not swap it for the `review-loop evidence` digest: that one diffs against `baseSha` and changes on every commit.
- `fileCount: 0` means the scope resolved to nothing. Treat it as a scope-resolution failure, not as a clean scope.

The script file lives in `<skill-dir>/scripts/` (next to this skill's `SKILL.md`), so call it by that absolute path. Run it with the target repository as cwd: it locates the repo with `git rev-parse`, so running it from inside the skill folder would hash the skills repo instead. If the file does not exist, start empty and create it on first write. Missing directories are created with `mkdir -p`.

**Sandbox fallback:** some hosts (Codex or Cursor in a workspace-write sandbox) cannot write under `$HOME/.local/state`. If the write fails, keep the in-session ledger and report `Durable ledger: unwritable (<path>)` in the result block. Tell the user they can set `AGENT_STATE_DIR` to a writable folder or allow that path. Do not write the ledger into the repository as a fallback.

## Format

One append-only stream of single lines. Every write appends lines to the end of the file with `>>`. Never insert into the middle, rewrite, or reorder lines: parallel loops in sibling worktrees may append to the same file, and end-of-file appends of single lines do not clobber each other. The latest line for a fingerprint wins.

```text
CANDIDATE | 2026-12-08 | <fingerprint> | Backlog | reconsider: <trigger> | evidence: <one line> | scope: <paths> | round: 1
CANDIDATE | 2026-12-08 | <fingerprint> | Reject | counter-evidence: <one line> | scope: <paths> | round: 1
CANDIDATE | 2026-12-08 | <fingerprint> | Fixed (Architecture|Local) | check: <structural test or lint path, or none> | scope: <paths> | round: 1
RUN | 2026-12-08 | scope: <paths> | digest: <digest> | result: NO_ACTIONABLE_FINDINGS | fixed: 1 | backlog: 3 | rejected: 2
```

Fingerprint = failing invariant or propagation cost + domain owner + proposed Seam or minimal correction, the same definition as the in-session ledger. Write it in domain words, not the scanner's title: the next scanner will phrase it differently.

## When to read and write

1. **Preflight:** read the whole ledger. Carry every candidate line into this session's Candidate Ledger with its disposition and source scope. Fingerprints are matched across scopes, so a Backlog recorded from `packages/a` still counts when the scan of `packages/b` raises the same knowledge split.
2. **Unchanged-scope shortcut:** if a `RUN` line has the same digest as now (with `fileCount > 0`), and its result was `NO_ACTIONABLE_FINDINGS`, there is nothing new to find. Match on digest, not on the scope string: the digest already covers every path in scope, so `packages/core` and `packages/core/**` resolve the same. Return that result, plus the Backlog lines whose trigger has fired. Skip the scan, consult, and review. A trigger that has fired is the only reason to continue, and then only for those items.
   The shortcut applies only when the preflight Goal relation is `none`. With an `exact-same-goal` or `broader-compatible` Goal, completion needs a fresh `review-loop evidence` identity and terminal consult (`references/ownership-and-evidence.md`), which the ledger does not hold. So run the normal path; the ledger still dedupes candidates.
3. **Scanner input:** pass the scanner a short list of known fingerprints (Backlog, Reject, Fixed) as "already decided: report only with new evidence". This saves scanner tokens and keeps the report focused. Still reconcile its output against the ledger, because the scanner may ignore the hint.
4. **After every reconciliation:** append candidate lines whose disposition is new or changed right after each scanner pass, not at the end. A known fingerprint seen again with the same disposition gets no new line: only its count goes into the result block. Many runs never reach the final report (interrupted, budget, quota). A ledger written only at the end loses exactly those runs.
5. **Terminal:** append one `RUN` line with the final digest, recomputed after the last change, and the Result. Write it for `HUMAN_GATE` / `UNVERIFIED` too, but only `NO_ACTIONABLE_FINDINGS` enables the shortcut.

## Reopening

The in-session reopen rules apply unchanged. A Backlog line reopens only when its `reconsider` trigger has happened. A Reject line reopens only on new current harm, invalidated counter-evidence, or a revised ADR. Write the reopening as a new line that cites the trigger.

A user who explicitly names Backlog items to do now overrides the gate for those items only. Record them as `Fixed (user-override)` so the next run does not mistake them for scanner-admitted work.

## What does not go here

- Shape-level, cross-repository lessons belong in the lessons directory (`${AGENT_LESSONS_DIR:-$HOME/.local/state/agent-lessons}/architecture-hardening-loop/`), not in a per-repo ledger.
- A rejection whose reason a future human also needs, such as a deliberate design choice, belongs in the repository's ADR directory. Offer to write it there, because the standalone scanner reads ADRs, not this ledger. Write it only when the user agrees, since it is a repository change.
- No credentials, customer data, or review packet contents. One line of evidence per entry; link paths, not content.
