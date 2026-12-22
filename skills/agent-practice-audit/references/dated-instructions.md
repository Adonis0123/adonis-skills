# Dated instructions: examples and how to judge them

Read this for the unscored `dated_instructions` extra in audit mode, or when the user asks which lines in their instruction files or skills are leftovers from older models. Checked against the linked official pages on 2026-12-22.

A leftover is a line that made up for something an older model did badly. Newer models follow plain wording closely, so the line now causes extra tool calls, extra checking, early stops or choppy writing. Length alone is not a reason to cut a line, and an audit that confirms nothing changes nothing.

`config-scan.json` lists candidates as `dated_signals` (instruction files) and `skill_signals` (installed skills): pattern, count and the first three line numbers. It never holds the text. Open each line before calling it dated.

## Examples

"Before" lines are the vendor's own wording or a direct example of what it describes. "Said about" names the models the page covers; do not carry a finding to another model without a test.

| Signal                   | Before                                                                                   | After                                                                                                                        | Why                                                                              | Said about                                                   |
| ------------------------ | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| `emphasis`               | `CRITICAL: You MUST use this tool when...`                                               | `Use this tool when...`; a rule that cannot bend becomes a hook or deny rule                                                 | The model over-applies the rule                                                  | Current Claude models [1][2]                                 |
| `tool_push`              | `If in doubt, use [tool]`                                                                | Delete, or `Use [tool] when it would improve X`                                                                              | Overtriggering                                                                   | Current Claude models [2][3]                                 |
| `effort_booster`         | `Be thorough. Do not be lazy.`                                                           | Delete; set effort instead. Keep a check the model can run                                                                   | Models continue through agreed work without it                                   | Current Claude models [1][3]                                 |
| `think_scaffold`         | `Think step by step`, `think harder`, `<scratchpad>`                                     | Delete; set effort                                                                                                           | Prompt text does not raise effort; a scratchpad writes the reasoning out twice   | Current Claude models [1][3]; GPT-5.6 for `think harder` [6] |
| `self_check`             | `Double-check your work`                                                                 | Delete, or name the check: `Run pnpm test and fix failures`                                                                  | Over-verification                                                                | Claude Opus 5; re-test on Opus 5.5 [3][10]                   |
| (none)                   | Repeated reminders to run tests                                                          | Say which changes need tests and which do not                                                                                | The model tests on its own, so reminders add unneeded tests                      | GPT-6 Astra [4]                                              |
| `update_cadence`         | `Summarize progress every 3 tool calls`                                                  | Say when an update is useful                                                                                                 | The schedule replaces judgment about what is worth reporting                     | Claude Opus 5.6 [7]                                          |
| `word_cap`               | `Keep final responses to ≤100 words`                                                     | Say what the reader needs; keep a limit a real channel imposes                                                               | Together with other prompt changes, it hurt coding quality                       | Claude Sonnet 4.6, Opus 4.6 and 4.7 [8]                      |
| `terse_grammar`          | `Sacrifice grammar for concision`                                                        | Delete                                                                                                                       | The writing becomes hard to follow                                               | Claude Opus 5.6 [9]                                          |
| `read_before_every_edit` | `Before every edit, read architecture.md, database.md, and deployment.md.`               | `Use architecture.md for service boundaries, database.md for schema changes, and deployment.md when preparing a deployment.` | Burns context and slows work                                                     | GPT-6 Astra [4]                                              |
| (none)                   | A skill description: `Use when working with databases, queries, models, or persistence.` | `Use when adding or changing a migration, or reviewing its rollout.`                                                         | The broad trigger fires on anything near a database                              | GPT-6 Astra [4]                                              |
| (none)                   | Strong "ask me first" lines written to hold back an older model                          | State once which actions need approval; let known-safe steps proceed                                                         | The model stops where the user wanted it to continue                             | GPT-6 Astra [4]; GPT-5.6 [5]                                 |
| (none)                   | Long step-by-step recipes for judgment tasks                                             | Goal, constraints and how to verify; keep steps where order matters                                                          | Overly specific guidance can now hinder results                                  | GPT-6 Astra [4]; current Claude models [3]                   |
| (none)                   | Architecture and file layout described in `CLAUDE.md`                                    | Delete what the repository already shows                                                                                     | The model reads the repository itself                                            | Current Claude models [1]                                    |
| (none)                   | `Always include a summary and next steps` in an app that needs a one-line status         | Delete                                                                                                                       | Conflicts with the wanted output                                                 | GPT-6.3 [11]                                                 |
| (none)                   | `In code: default to writing no comments.`                                               | `Write code that reads like the surrounding code: match its comment density, naming, and idiom.`                             | The strong rule was not always true; the model can judge from the code around it | Claude Opus 5 and Fable 5 [12]                               |
| `retired_model`          | Workarounds that name a model no longer in use                                           | Remove and re-test                                                                                                           | Nobody owns the removal, so patches pile up                                      | Current Claude models [3]                                    |

Opposite needs exist too: Opus 5.6 may start calling tools before it tells the user its plan, and the vendor's fix is to add a line, not remove one [9]. A skill shared by several models keeps what the weaker ones need. Name the model with every finding.

## Keep

- Facts and reasons only the author knows, and commands the repository does not show.
- Approval for destructive, external, paid or irreversible actions, and security, privacy and business limits.
- Exact steps for fragile operations, output formats an application parses, and limits a real system imposes.
- A prohibition whose failure still happens on the current model, with its reason beside it.
- Checks the model can run. `Run pnpm test` is a check; `be careful` is not.
- The user's stated taste, such as tone or sentence length. Report the vendor's warning once and leave the choice to the user.

## Measured effects

- Anthropic removed over 80% of Claude Code's system prompt for models like Opus 5 and Fable 5, with no measurable loss on its coding evaluations; scores were not published [12].
- On a support-desk benchmark of 44 tickets, a line telling Opus 5.5 to look an order up again after a refund or escalation raised cost per ticket by about 23% with no gain [13].
- In the same benchmark, eight planted anti-patterns were audited one at a time: cost per ticket fell about 23% and accuracy rose about 0.8 points. The authors call this illustrative, because they planted the patterns [13].

These numbers show the direction, not the saving to expect in another setup.

## How to remove

1. Record a baseline: the same real tasks, on the current model, at the effort used day to day.
2. Remove one group of related lines at a time [11].
3. Re-run the same tasks. Restore the group if results get worse.
4. Write down the model, the date and the result, so the next model switch starts from evidence.

For a line-by-line review with a proposed diff, hand over to an official tool when the host has one: `/doctor prompt-audit` in Claude Code (the user types it), or `prompt-audit` in Anthropic's `claude-api` skill. This skill reports candidates and never edits the files.

## Sources

1. https://code.claude.com/docs/en/best-practices ("What you can stop doing")
2. https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices
3. https://github.com/anthropics/skills/blob/main/skills/claude-api/shared/prompt-audit.md
4. https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra
5. https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6
6. https://developers.openai.com/api/docs/guides/latest-model/gpt-5.6
7. https://platform.claude.com/docs/en/models/opus-5-6/migration-guide
8. https://www.anthropic.com/engineering/april-23-postmortem
9. https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6
10. https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5
11. https://developers.openai.com/api/docs/guides/latest-model
12. https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/
13. https://claude.dev/blog/unhobbling-agent-harnesses/
