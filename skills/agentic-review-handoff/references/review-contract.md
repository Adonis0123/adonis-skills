# Deep review contract

Use [classic findings](packet-anatomy.md#review-findings) for the evidence, severity, feedback and Verdict format. Auto reviewers follow the [auto output schema](auto-loop-contract.md#reviewer-output). Apply the following questions to the requested Git scope, without starting an architecture scanner.

## Deep Review Lens

Use only when triggered by the user or by architectural/cross-module risk.

### First Principles

- Goal: what outcome must this change achieve?
- Constraints: what must not change?
- Invariants: what behavior or data contract must remain true?
- Evidence: what proves each claim?
- Assumptions: what is inferred but not verified?
- Failure modes: under what concrete scenario does this break?

### DDD

- Is the domain language consistent with existing docs and code?
- Does the change belong in the current bounded context?
- Are domain rules owned by the module closest to the domain concept?
- Are cross-context mappings explicit?
- Is the design avoiding tactical DDD objects without real invariants?

### Cohesion and Coupling

- Change locality: how many modules must change for one rule change?
- Dependency direction: does low-level code know high-level UI/business details?
- Rule ownership: is a business rule duplicated?
- Hidden coupling: does behavior depend on timing, naming, global state, or side effects?
- Interface size: does the API expose more than callers need?

### Source-Driven Check

- Use official or primary sources for version-sensitive APIs, library behavior, browser/framework constraints, payments, security, and external platforms.
- Apply the same `Source:` tags defined in [classic findings](packet-anatomy.md#review-findings).
- Only invoke source-driven research when the question depends on external/library/platform behavior. For purely internal architecture or domain-rule questions, source-driven check adds noise — skip it.
