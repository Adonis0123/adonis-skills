# Research brief

## One independent round

1. Before anyone answers, state the adoption rule below. For visual work plan mockups before implementation. Inspect every input (including dialogs that may hide the subject of a screenshot).
2. Use two independent researchers. Use three only for an expensive-to-reverse decision, since headless sessions load all skills. Prefer different allowed products from the probe (e.g. Codex, Grok Build, fresh Claude). Otherwise use fresh sessions of one product. Isolated read-only subagents are fine.
3. Give everyone the **same file**. For a design question assign different angles separately in the Role instruction only. One covers procedure (flow, tools, failure handling, context cost), another domain practice. Never include your conclusion or another researcher's answer. Dispatch in parallel for one round. No edits or tests.
4. Merge in a table with finding, proposed fix, supporting researchers and evidence. Act on agreement by two, or one finding backed by first-hand evidence you verified (source opened or reproduction checked). For unsettled taste questions ask the user with your recommendation, evidence and what it blocks.
5. Get an image-capable product to draw mockups from agreed visual findings within the user's permissions. Implement from those mockups only if implementation is requested. Choose L1/L2 after synthesis and say which findings changed your earlier plan.

## Shared template

One file in English, given unchanged to every researcher, with the user's words quoted verbatim. Every field is required; write `none` rather than deleting a field.

```markdown
# <question in one line>

## Role and rules

You are an independent <designer / engineer / analyst>. Others answer this same brief separately. A finding is used when two of you share it, or when one of you backs it with first-hand evidence the coordinator can check (a source URL, a reproduction), so give your own judgment with evidence. Read-only: do not edit any repository file.

## Context

The product, its users, and the rule the result must serve (for example "beginners never have to stop and think"). Repository path and the files worth reading.

## Inputs

Screenshots, logs or data, each with a path and what it shows. (The coordinator has looked at every one.)

## Questions

Numbered. Each asks for one recommendation, the alternatives rejected and why, and a confidence (high / medium / low).

## Evidence

At least N real sources with URLs (for design: GitHub projects of the same kind and well-known products). Mark anything not verified UNVERIFIED.

## Output

Write in English, whatever global rules say about the reply language: the reader is another agent. Quote the user's words and UI copy verbatim. Format, word limit, ranking (P0 / P1 / P2 with effort S / M / L), and what is out of scope (for example new backend features).
```
