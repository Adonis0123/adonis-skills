# Reviewer Startup Failures

Keep review work separate from host maintenance. Capture the launcher error and
report the unavailable reviewer once. Do not move/delete Docker sockets, start
services, change account configuration, or ask the user to do those things as a
routine review step. Host repair is a separate task.

| Evidence                                                            | Action                                                                                                                                                                                                                                           |
| ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| STOP or user cancellation                                           | Stop. Never relaunch.                                                                                                                                                                                                                            |
| Ambiguous submission, timeout, empty response or dropped connection | Inspect the existing session and diagnostics. Never resubmit on speculation. Silence, a fast exit, socket keywords and model text do not prove non-delivery. Only the script can use a [configured timeout fallback](reviewers.md#continuation). |
| Launcher evidence proves failure before submission                  | Correct only an invocation-local argument error within authorization. Retry at most once with the same packet, account, evidence, controls and budget. If no such correction exists or a retry already failed, preserve the diagnostic and stop. |
| A prior intervention left a backup and the old path is occupied     | Preserve both the backup and the live replacement. Report the restoration conflict separately from the review result. Never overwrite a socket or claim cleanup succeeded.                                                                       |

Optional advisory consult: continue independent work and report the missing peer
opinion. Required review: report blocked/UNVERIFIED. Never invent a verdict or
silently substitute an account/product. Report configured fallback switches.
An unresolved `DELIVERY_UNKNOWN` ends the attempt.
