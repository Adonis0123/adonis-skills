# Decision Log

Use the target repo's `docs/grill/YYYY-MM-DD-<topic>.md`. Match question text from round files by ID. Copy decisions, reasons and verdicts from `ledger.json`, including the latest Proxy re-answer or explicit user answer. Never substitute the red-team's proposal. Mark missing required fields or unsupported citations `UNVERIFIED`. With no questions, record the empty frontier and zero counts.

Write the log in Chinese, because the user reads it. The round files and ledger are English, so translate questions, decisions, reasons and verdicts faithfully, adding and softening nothing. Leave `ledger.json` untranslated. Keep the template's headings and field labels, IDs, status words, code, paths, URLs and the user's own words as they are.

```markdown
# Grill: <topic>

- Date: YYYY-MM-DD
- Pairing: Interviewer <product/account>, Proxy <product/account>, Red-team <product/account or skipped with reason>
- Rounds: <n>, stopped because <frontier empty or Gate stop>
- Duration: <minutes>
- Status: proposed (nothing implemented)

## Plan

<original request, verbatim except secrets>

## Decisions

| ID  | Question | Decision | Status  | Reversibility | Evidence      |
| --- | -------- | -------- | ------- | ------------- | ------------- |
| Q1  | ...      | ...      | Decided | easy          | <URL or path> |

## Reasons

### Q1 — <title>

- Reason: ...
- Revisit if: ...
- Red-team: <verdict or unreviewed if requested but missing>

## Escalations

<question, Proxy recommendation, why held, user answer if supplied>

## Assumptions

<each default the user may overturn>

## Glossary and decision records

- Terms added to GLOSSARY.md: ...
- Decision records written (status proposed): ...
```

Repeat per ID. Use the exact status `Decided`, `Assumption` or `Escalation`. Copy `redteam` and `amended.from` where present: `hold`, `overturn: <why> → re-answered, was: <old decision>` or `overturn: <why> → escalated`. If both amended and escalated, show both.
