# Launching, messaging and resuming Workers

Read this before starting any headless Worker, sending a fix round, or resuming a session. Use the `<command>` the probe reports per account (`accounts.md`); through sideby it already ends in `--`, a hand-written accounts-file command may not.

## Headless launch shapes

| Product | One-shot | Next round |
| --- | --- | --- |
| Claude Code | `cd <worktree> && REPLY_LANGUAGE_WORKER=1 <command> -p "$(cat <spec>)" --output-format stream-json --verbose --allowedTools <list> --settings '{"crossSessionInbound":"accept"}' < /dev/null > <lane>.jsonl 2> err.log` | `REPLY_LANGUAGE_WORKER=1 <command> --resume <session_id> -p "<delta>" ...` |
| Codex | `REPLY_LANGUAGE_WORKER=1 <command> exec --json -C <worktree> -s workspace-write -o <out.md> - < <spec> > <lane>.jsonl` | `REPLY_LANGUAGE_WORKER=1 <command> exec resume <session> ...` |
| Grok Build | `REPLY_LANGUAGE_WORKER=1 <command> --cwd <worktree> --prompt-file <spec> --output-format streaming-json --allow <rule> ... > <lane>.jsonl` | same command and prefix, add `--resume <session>` |
| Antigravity | `REPLY_LANGUAGE_WORKER=1 command agy -p "$(cat <spec>)" --output-format json --print-timeout <n>s` (drafting; `accounts.md` § Antigravity (agy)) | same command and prefix, add `--conversation <id>` (not `--continue`) |

Use the established forms above with real paths and restrictive flags. Capture each available event stream under the Run directory. Register its absolute `--output` before starting and redirect to that same file. Apply [Spend](accounts.md#spend) before a start or account change. When Orca is reachable use the [visibility table](run-board.md#orca-mode). Visible sessions and non-streaming CLIs return summaries and reports instead of invented stream events. No Run → use the authorized working or report directory.

**Cursor (`cursor-agent`)** and other CLIs without a verified row above require a successful local `--help` check for non-interactive input, scoped permissions and output before use. Check the product as well. A `cursor-agent` launcher identifying itself as Grok Build cannot supply an independent Cursor review. Never guess flags, reuse another product’s flags or assume stream parsing. Without a safe non-interactive mode use [fallbacks](fallbacks.md). For agy follow [Antigravity](accounts.md#antigravity-agy), including the alias precaution.

## Why each flag is there

- **`REPLY_LANGUAGE_WORKER=1`.** The reader of a headless Worker is another agent, so it reports in English ([Return](task-spec.md)). This turns off the `reply-language` hook, which would otherwise make it rewrite that report in the user's language; it wins over a `REPLY_LANGUAGE` set in a host config, and does nothing where the plugin is not installed. Put it directly before `<command>`, after any `cd … &&`, on the first and every later round: it applies to that one command, and sideby passes it on to the CLI. Never `export` it in your own shell, and leave it off visible Orca Workers and [Side Sessions](side-sessions.md), whose reader is the user.
- **Never wait on a TTY.** Feed only the prompt where required (then EOF), otherwise close stdin. Run in the background and grant the edit/run permissions the worktree needs, or a Worker hangs silently.
- **No foreground process that never exits.** Put this in every Worker spec, since the Worker reads its spec, not this page: never start a dev or preview server or a watch mode in the foreground; when the check needs one, start it in the background, note its pid, stop it by pid when done, and give every single command a timeout. A Worker blocked this way still reads `busy` to sideby; `show` flags it only after its stream has been quiet for `--session-stale-seconds` (default 20 minutes). Observed: a Worker that ran `vite preview` in the foreground sat silent for 77 minutes.
- **Claude permissions.** `--permission-mode acceptEdits` is not enough: Bash (`pnpm install`, git, tests) is denied under `-p` and the Lane stalls. Give the narrowest explicit allow list the Lane needs (`--allowedTools "Edit Write Read Bash(pnpm:*) Bash(git:*)"`; Grok `--allow <rule>`). Blanket modes (Claude `--permission-mode bypassPermissions`, Grok `--always-approve`) need the user's explicit authorization for this Run: a worktree only separates Git working files, it does not stop a command from reaching other paths, and the spec's Ownership is an instruction, not a sandbox.
- **Claude messages.** A `-p` session cannot show the approval dialog, so a message from the Coordinator or another session is held and dropped after five minutes unless the session accepts peer messages. `--settings '{"crossSessionInbound":"accept"}'` turns that on for this one Worker (Claude Code's own recommendation for unattended `-p` workers). Prefer it over `sideby messages inbound accept`, which changes the account's settings for every session.
- **Codex prompt on stdin (`-`).** `-i <image>` takes several values and swallows a prompt written after it, so a prompt given as an argument after `-i` is lost. `-o <file>` writes the final message, which is easier than reading the JSONL stream; use `-s read-only` when nothing may change. Use the existing `-c tools.web_search=true` research setting only where supported and authorized. Confirm search ran from the evidence. Keep writes inside authorized roots. If a writing Worker needs an authorized return directory outside `-C`, add `--add-dir <run dir>` only within scope. For a read-only Worker let the Coordinator capture its output and register the files. `exec resume <session>` keeps the first round's sandbox and directories.
- **Headless sessions load the user's full skills and global instructions**, which can dwarf a small task's cost: use the cheapest eligible product for a required mechanical review within the saved preference and review policy.

## Reading the result

Claude streams JSON events ending in `result` (`session_id`, `result`, `total_cost_usd`, `num_turns`, `is_error`); Codex a JSONL stream whose `item.completed` events carry the messages (the final message is also in `-o`); Grok `streaming-json` events with `text` deltas ending in `end`. Use the event parser and read the entire short summary, technical lines included ([Return](task-spec.md)). Never import the event stream. Register a separate Codex final message only for what it contains. A summary plus paths is not the full report.

## Fix rounds and resumes

Resolve the exact target before answering a question. If `show` lacks the link, filter `B show --run "$RUN_DIR" --json` locally **before** the answer. Match `open_asks[].lane` to `lanes[].id` and keep only the id, session and dispatch. Never load that whole response into the conversation. Do not guess by account or folder. Record the chat answer once. Relay its meaning to the correct Worker. A reply to a pending question alone does not open a fix round.

For a new round apply [the budget and blocker rule](../SKILL.md#dispatching-workers) and [Spend](accounts.md#spend). Send only the original spec path, findings, Coordinator decisions and the required change, in English with the user's words quoted verbatim. Address the blocker class and rerun every earlier reproduction. Never send the writer's whole conversation.

1. **Register first.** For a streamed Lane use `B lane set --id <lane> --round <N> --output <run dir>/<lane>-<N>.jsonl --note "<change>"`. Never reuse a previous file. Redirect the resumed command's stdout to that same absolute file, keeping the original worktree, permissions and output flags. For a visible Lane without a stream record `--round` and `--note` only. Respect the three-round maximum. Set a background [watch](quick-card.md#rules-for-every-reply-while-a-run-is-open) after launch.
2. **Orca dispatch.** Only with a real dispatch id. Relay a question via `orca orchestration reply --id <message id> --body "<answer>"`. New work uses `orca orchestration send --to dispatch:<id> --subject "<subject>" --body-file <file>`. Never substitute sideby for an Orca Worker. See [Orca step 7](run-board.md#orca-mode).
3. **Other running local sessions.** After `sideby send --help` succeeds, use `sideby send <session> "<text>" --json` for a session you dispatched or the user named. Report exactly what the receipt says (delivered, read, paste-needed or failure). A zero exit or stored file alone proves no delivery. If the session is headless, inbound settings do not guarantee an active message channel. If a non-interactive session cannot accept live messages, wait for its turn to finish and resume with the pending delta. A paste-needed receipt alone leaves delivery pending. Never double-send a delivered message.
4. **Finished Worker.** Resume the same session promptly via `REPLY_LANGUAGE_WORKER=1 sideby resume <id> -- -p "<delta>"` (Claude example, verify host argument pass-through first) or the product's Next round shape above with its output and permission flags. Use a verified session id, never a Lane id. If an exercise omits it, show a placeholder. After a long cache gap use a fresh session for small changes with the spec path and delta (one Run, n=1, paid ~$4–5 per resume for 2–5 findings).
5. **Quota, rate limit or long context.** Instead of resuming a spent or oversized session, have it update `<lane>-progress.md` per [Progress](task-spec.md). Start fresh from that file and the spec on an eligible account. Register the next round with `lane set --round <n> --account <account> --output <new stream>`, updating the pool, billing and session as needed. Preserve completed steps.

## Interactive sessions

With a multi-account manager such as sideby, interactive sessions stay the user's to start, with two exceptions. Inside Orca, once the user has authorized dispatch, you open visible Orca sessions on sideby accounts for eligible write Lanes (`run-board.md` § Orca mode); the Lane's name lives in its worktree name, because sideby sets the terminal title to `[<account> · <session label> · <id>]`. Do not overwrite its Session Label. And a Side Session (next section) is opened without asking. Non-interactive `-p` / `exec` runs (`sideby run <ref> -- -p ...`) are fine when the user has authorized dispatch.

## Side Sessions

Only for unrelated work arriving mid-task, follow [Side Sessions](side-sessions.md) for limits, account choice, brief, worktree and launch. Keep it outside the current Run.

## Stopping

Stop processes by pid, never by a command-line pattern: a pattern once stopped another Run's background process and a researcher. For an Orca Worker use `orca orchestration worker-stop --dispatch <id>` with the verified dispatch id. Apply [the stop procedure](quick-card.md#rules-for-every-reply-while-a-run-is-open). In a simulation show the commands only and apply assumed results only to an authorized copy.

## Reviewer prompts

Write the prompt in English, quote the user's words verbatim, and ask for the findings in English whatever global rules say about the reply language.

A reviewer prompt (e.g. for `open-code-review-delegate`) names the range (`<base>..<head>`), a requirement summary, the focus list, 100% file coverage, and "also review the tests and docs OCR excludes". It asks for `BLOCKED / PASS_WITH_CONCERNS / PASS` and tags each finding blocking or non-blocking, introduced by this diff or pre-existing, reproduced or hypothesis ([blocker rule](../SKILL.md#reviewer-choice)). A re-review prompt (round 2+) asks only whether the previous blockers are fixed, including other instances of the same class, and whether the fix diff broke anything; other new findings are non-blocking unless P0/P1. For a merge commit, review the conflict resolution with `git show --remerge-diff <merge>` plus the diff against each parent. Ask for omitted boundaries, empty input, zero, negative values, NaN, halves and binary floating point where relevant. If `exec -s read-only` blocks Vitest temp files, mark the run `UNVERIFIED` and have the Coordinator rerun it.
