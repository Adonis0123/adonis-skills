# Round limits and recovery

Use on handoff, gate refusal, invalid output or the last round with findings.
Keep the original checkout and budget. Read the validator's current stdout,
including `stop`, `fix` or `errors`, `ledger`, `rounds_used` and `round_budget`.

## Handoff and interruptions

- One ledger per Git checkout, across commits, sessions, handoffs and temporary directories. A new `HEAD` needs a new bundle in the **same checkout**. Never edit `repository`, `base_sha` or the digest, or switch worktrees or clones for a fresh count.
- Building a bundle costs no round. A successful `--check-call` records `started` before execution. Each distinct ID started in the open loop costs one round, including interruptions, drift and extraction failures. A format correction on the same evidence costs no extra round.
- Only validated `NO_FINDINGS` closes the ledger. The closing result reports that loop's counts. The next new evidence starts at three without prior grants. A bundle-only 0/0 makes no ledger change.
- Lost temporary directory or changed code → rebuild with the frozen inputs and a fresh private directory. Report any fixes still unreviewed. If a commit removed them from the diff, identify the intended target before continuing. Do not substitute an empty workspace for review of that commit.
- Recover an interrupted call's existing output if possible. Do not issue a duplicate while delivery is unknown. An unavailable result on unchanged evidence stays `UNVERIFIED`. For a different snapshot, never reuse the previous verdict.

## Gate and validation results

`--check-call` and `--review` are different operations. A refused gate (exit 2)
does not add a round. Do not submit output obtained after refusal. A completed
valid review can report `call_allowed: false` because that ID is now spent.
Use its `verdict` to decide the outcome.

Distinguish drift **during** a review from new work **between** attempts.
After three distinct IDs with missing product fields, or three rounds
with one correction each, a pending fourth ID still goes through the
chained `--check-call`. With no grant it exits 2 at 3/3 and no Reviewer
runs. Follow the gate even after handoff. Never probe just to read the count.

- **First malformed delivery.** Record extraction and JSON errors through `--review --product` against the original, even for missing Grok `structuredOutput`. If evidence is unchanged, the session is recoverable and `call_allowed` is true, gate one same-session format correction. Preserve both outputs.
- **Second invalid result on one ID.** Stop `UNVERIFIED`. No third call even on a fresh ID. Only a recorded user grant can reopen the gate.
- **Snapshot moved.** Never submit a stale verdict or relabel output. Record known malformed deliveries against the original while valid for that checkout. If the validator refuses stale HEAD, keep the started entry. Check the new scope and gate the fresh ID as a new round.
- **Evidence already reviewed.** Use retained validation and output only with current matching evidence and checks. If missing, report `UNVERIFIED`. The ledger alone cannot reconstruct findings or prove coverage.
- **Budget exhausted.** Use the decision below.
- **Other refusals, tampering or corrupt state.** Stop `UNVERIFIED`. Report the path and diagnostic. Never replace, edit, delete or move the ledger.

## Budget decision

Check before fixing the last budgeted `FINDINGS` and again on budget refusal.
Use `sideby unattended status --json` if installed. Treat `"on": true` or a
host declaration that nobody can answer as unattended. This includes
non-interactive `agy -p` / `run_workflow` when questions are refused. Missing
or failing Sideby alone implies no such declaration. A request for defaults
does not authorize extra rounds.

**Present.** Report the remaining findings and unreviewed edits. Ask for a
bounded extension. Without one, stop `HUMAN_GATE`. Record only a positive
number of extra rounds authorized by the user, quoting their actual reply.
A handoff, host auto-reply, placeholder, blank/invisible text, “按推荐继续”
or “都按推荐来” alone is insufficient. A string passing validation is no proof
of authorization. Pass literal values as data, never evaluated shell text.

```bash
python3 "$S/validate_round.py" --bundle "$BUNDLE" \
  --grant-rounds "$EXTRA_ROUNDS" --granted-by "$USER_WORDS"
```

Confirm the grant in stdout before continuing. Budget is 3 plus recorded
grants. A grant on a previously reviewed ID can succeed while that ID is
still ineligible. Do not grant twice. Resume the pending fix if still current,
rebuild, then gate the next real call.

**Unattended.** Even if the host answered a pending question, do not ask,
grant rounds or apply last-round fixes. Report `HUMAN_GATE`. Mark any fixes
already made as unreviewed. Record a single deferred item using only the
known open count, branch (short SHA on detached HEAD) and actual rounds used
from the gate. If Sideby is unavailable or fails, keep it in the report alone.

```bash
sideby unattended defer "$OPEN_COUNT OCR findings open on $BRANCH_OR_SHA after $ROUNDS_USED rounds"
```

Leave code with open findings uncommitted and unmerged in the surrounding
task. Continue only independent work and carry the deferred item into the
final report.

## Storage failures

`validate_round.py` verifies the canonical bundle digest, Git root and HEAD.
It derives `~/.local/state/open-code-review-loop/ledgers/<repository-hash>.json`
from the system account home. No alternate `--history`, `HOME` or
`XDG_STATE_HOME`. The state directory needs write access outside the repo,
an account entry and Python `pwd` and `fcntl` with working file locks
(macOS, Linux or WSL). No unlocked or native Windows fallback.

Keep all `--output` files inside the private round directory, away from the
ledger state directory and its `.tmp`, `.lock` and aliases. Early errors can
go only to stdout. A previous output file may be stale.
