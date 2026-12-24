# Classic packet templates

Use [packet addressing](packet-addressing.md) for selection, writes and lifecycle. Use only the current stage below. For a one-file, one-finding review keep the sections to a line each. Still write the packet and apply the Verdict. Write new prose in stages in English because another agent reads it. Leave the user's words and cells copied from earlier stages exactly as they are. Report to the user in Chinese.

## Origin

An example of an initial classic packet on `feat/payment`, without a source prompt. Substitute current values, both timestamps in UTC, and the exact scope. With [validated provenance](source-prompt-addressing.md) include its complete group.

```md
---
packet_id: feat-payment--9e3d246a4f8a/2026-05-15_14-30-refactor-checkout
branch: feat/payment
scope: refactor-checkout
created: 2026-05-15T14:30:12Z
updated: 2026-05-15T14:30:12Z
last_anchor: review_intake
lifecycle_state: in_progress
round: 1
mode: classic
classic_reason: intake
---

# Review Intake

## Scope reviewed

- Scope type, repository, branch and files inspected.

## Verification

- Commands, tools and results observed this session.

## Inferred Goal

- Label each inference "inferred from diff" or "inferred from commit message".
```

Only for a verified implementer initiating a manual handoff, replace the Intake with `# Review Handoff` and set `last_anchor: review_handoff`. Reviewers cannot assert the implementer's intent. Fill these H2s from first-hand knowledge.

| H2                     | Contents                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------- |
| Goal                   | User request, intended behavior, non-goals                                            |
| Review Scope           | Staged, working tree, branch, docs or specific files, with repo and branch            |
| Implementation Summary | Changes, main paths, affected data/API contracts, flags and environment assumptions   |
| Verification           | Commands, passes, failures, pre-existing failures and skipped checks with reasons     |
| Reviewer Focus         | Highest risks and boundaries, security, privacy, payment, migration and compatibility |
| Open Questions         | Confirmed and unverified assumptions, decisions still open                            |

## Review Findings

Inspect the stated scope. Keep evidence and any later fixes in separate stages. Order findings by severity. Cite the smallest function or symbol and explain why if lines are unavailable. Separate generated artifact drift from source defects.

```md
# Review Findings

## Scope reviewed

Restate the exact scope so this section stands alone.

## Verification

Commands, observed results and skipped or blocked checks.

## Findings

- [P1] Title
  File: path:line
  Evidence: concrete observation
  Source: verified from code
  Impact: reproducible failure scenario
  Suggested fix: smallest safe change

## Verdict

BLOCKED
```

- P0 covers data loss, security, broken production paths or unrecoverable release blockers. P1 covers likely user-visible bugs, contract violations, serious regressions or high-confidence missing guards. P2 covers edge cases, concrete maintenance costs or missing risky-path tests. P3 covers low-risk cleanup and clarity. Taste is `Preference`, never a bug.
- Every non-preference finding needs one `Source:` tag. Use `verified from code`, `verified from docs` (name the source) or `verified from test output` only for evidence read or run this session. Use `inferred from prompt` for pasted-only claims and `HYPOTHESIS` for unverified impact. Omit unsupported hunches.
- External API, SDK, platform or browser behavior needs current-session documentation. Without it use `HYPOTHESIS` and downgrade severity one level or mark severity contingent on a doc check. Apply the same downgrade or explicit contingency to P0/P1 hypotheses pending inspection. Documentation alone does not verify runtime behavior.
- Use one Verdict. `BLOCKED` requires a P0/P1 needing repair. `PASS_WITH_CONCERNS` covers nonblocking P2/P3 or verification gaps. `PASS` means relevant checks passed without meaningful issues. `NO_FINDINGS` records a clean formal review. If clean, write "No findings", actual checks and residual risks. Unrun required checks are `UNVERIFIED`.

### Feedback validation

For `feedback_validation` treat pasted claims as defect reports. Test each against current evidence. Include this table in Findings before the Verdict. Only validated parts are actionable. Applying them requires fix authorization, e.g. "validate this pasted feedback and apply the valid parts".

```md
## Feedback Validation

| Claim          | Verdict                                        | Evidence                    | Action                                 |
| -------------- | ---------------------------------------------- | --------------------------- | -------------------------------------- |
| Original claim | valid / partially valid / invalid / hypothesis | path:line or command output | fix / no action / needs human decision |
```

## Fix Handoff

"Give this back to the implementer", "send context to the fixing AI" or "stop at Fix Handoff and wait for a human fixer" requests a portable brief. For first-pass `BLOCKED` or `PASS_WITH_CONCERNS`, the same reviewer appends this with Findings. Make each row sufficient for a fixer with repo access. If only a verification gap remains, describe the missing check without inventing a defect.

```md
# Fix Handoff

## Scope

Repository, branch/diff, affected files and non-goals.

## Validated Findings To Fix

| ID  | Severity | Verdict | Original finding | Evidence             | Target files/lines | Required fix         | Acceptance check  |
| --- | -------- | ------- | ---------------- | -------------------- | ------------------ | -------------------- | ----------------- |
| F1  | P1       | valid   | exact finding    | path:line or command | file:line          | smallest safe change | observable result |

## Feedback Not To Fix

| Claim | Why rejected / downgraded                        | Evidence           |
| ----- | ------------------------------------------------ | ------------------ |
| ...   | invalid / hypothesis / preference / out of scope | location or reason |

## Constraints

Fix only verified items within scope. Preserve unrelated behavior. Defer unrelated work.

## Verification Required

Commands, runtime checks and docs/tests to update.

## Required Fix Agent Output

Append Fix Completion starting with Fix Conclusion.
```

Define whether an externally visible contract change (status, error, field or response shape) is allowed in Scope. Resolve unclear changes with the reviewer and obtain any required user decision before changing the contract.

## Fix Completion

After a classic handoff, "fix according to this packet", "apply only these validated findings", "fix it", "apply the valid feedback", "修改吧", "改吧", "修一下", "按这个改", "按 review 意见修", "修改之后给出结论", "修完给结论" or "改完给我结论" authorizes the corresponding fix. For combined validation and repair, finish Findings and the conditional handoff first. Skip the fix on a clean Verdict. Defer unrelated requests such as "rewrite this function".

```md
# Fix Completion

## Fix Conclusion

Overall status, files changed, unchanged items and why, verification and re-review focus.

## Fix Scope

Repository, branch/diff, files and finding IDs addressed.

## Original Findings Snapshot

Copy the eight-column handoff rows verbatim.

## Finding Status

| Finding ID | Claimed status                                                       | Files changed | Verification          |
| ---------- | -------------------------------------------------------------------- | ------------- | --------------------- |
| F1         | resolved / partially resolved / not resolved / not changed / blocked | paths         | result or skip reason |

## Changes Made

Minimal edits by finding.

## Verification

Commands, results and blocked checks.

## Deferred Out-of-Scope

Title, file:line and reason for each new out-of-scope issue.

## Re-review Instructions

Reassess the snapshot against current code. Check nearby regressions and any changed scope or architecture.
```

The first eight snapshot columns must diff to zero against the original handoff, including severity, order and exact cell contents. Put clarification in Fix Conclusion or append one ninth `Notes` column. On later rounds state whether the snapshot covers all original rows or only open ones. Reference new fix-induced findings by their re-review evidence, without changing the original rows.

## Re-review

"Fixed, review again", "改好了再看" or trailing `# Fix Completion` calls for scoped reassessment. Independently compare each original finding with the code. The fixer's claimed status is not proof. Report undeclared contract changes as new findings. Broaden regression checks only when scope or architecture changed.

```md
# Re-review

## Scope

Fixes and prior finding IDs reviewed.

## Verification

Commands run, results, skipped and blocked checks.

## Prior Findings Reassessment

| Finding ID | Original finding       | Verdict                                                  | Evidence            | Notes   |
| ---------- | ---------------------- | -------------------------------------------------------- | ------------------- | ------- |
| F1         | verbatim from snapshot | resolved / partially resolved / not resolved / regressed | path:line or output | details |

## New Findings

Fix-induced issues in the Review Findings format, or none.

## Regression Surface

What was checked and what remains unverified.

## Verdict

PASS
```

For round N ≥ 2 use `# Fix Completion (round N)` and `# Re-review (round N)`. Preserve all prior text. Apply [classic transitions](packet-addressing.md#classic-transitions) after each Verdict.
