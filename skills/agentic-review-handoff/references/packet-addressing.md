# Classic packet addressing

Apply this procedure to classic stages. Auto packets belong to `review-loop run`, including their archive, locks and recovery. Never use classic repair rules on them.

## Select before writing

1. Use the absolute Git root `REPO` from [SKILL.md](../SKILL.md#auto-loop). All protocol paths live under `$REPO/.review-handoff/`. An explicit packet path or `--packet` wins. Resolve it before reading, reject paths outside the real active/archive trees, and never treat `prompts/` as packets.
2. Reuse `scripts/review-loop/repositories.mjs` for the current identity, folder and active candidates. This read-only lookup handles detached HEAD, legacy names and tie-breaking. Skip listing when the target is already known.

```bash
node --input-type=module - "$RL" "$REPO" <<'JS'
import { pathToFileURL } from 'node:url'
const [, , cli, root] = process.argv
const api = await import(new URL('./review-loop/repositories.mjs', pathToFileURL(cli)))
const branch = api.resolveBranch(root)
console.log(JSON.stringify({ branch, slug: api.branchSlug(branch),
  newestFirst: api.listActivePackets(root, branch).reverse() }))
JS
```

3. Match the exact branch and requested scope. For an unspecified target consider the newest active packet first. If several could match and the user did not request the latest, resolve the ambiguity before writing. Read the selected file in full. Use `validatePacketPath(root, branch, packet, {activeOnly:true})` for writes. Check the physical last H1 against `last_anchor`, the Verdict and the table below.
4. Continue only `mode: classic` with **no** `runtime/<packet_id>/auto-run-state.json`. Runtime state overrides a conflicting label. `loop: on` without classic mode or a seed created by `run` belongs to auto. If the newest is auto-owned, create a separate classic packet for a fresh classic request. For `manual_continuation` with no valid classic target, request its exact path or refuse. Never relabel, silently skip to an older loop or substitute a fresh review for continuation.
5. Resolve any [source prompt](source-prompt-addressing.md) before creating or changing a packet. On a stale or conflicting prompt leave the packet untouched.

The branch identity is case-sensitive, or `detached:<full SHA>`. `branchSlug` makes a readable prefix plus `--` and 12 SHA-256 characters. Lookup reads both v2 and legacy folders, matches exact frontmatter `branch` and sorts by filename, preferring v2 on ties. Never attach legacy `branch: HEAD` to a detached SHA. Keep existing IDs and folders stable across writes.

## Create a classic packet

`classic-append` requires an **existing** active classic packet. `createPacketFile` seeds an auto loop with `loop: on`. Do not use either to create a classic packet.

- After selection and provenance checks, use `ensureReviewHandoffLayout(REPO)` from the same module for layout and Git common-dir exclusion. It is best effort. Before the first packet verify `git -C "$REPO" rev-parse --git-common-dir` (relative results resolve from `REPO`). Its `info/exclude` must have a whole line `/.review-handoff/` or legacy `.review-handoff/`. Append the canonical line once if missing. Never edit `.gitignore`. Verify protocol files stay out of `git status --short`. Auto and consult bootstrap this themselves.
- Create `active/<branch_slug>/` and `archive/<branch_slug>/` as needed under the protocol root. Choose `YYYY-MM-DD_HH-mm-<scope_slug>.md` using local minutes and 1–3 lowercase kebab-case words (at most 24 characters). For a collision in active, archive or runtime, add `-02`, `-03` etc. Create exclusively, never truncate. Keep `packet_id` equal to the exact folder and filename stem.
- Initialize with the frontmatter and exactly one real origin from [packet anatomy](packet-anatomy.md#origin). Keep `mode: classic` and one `classic_reason` (`intake`, `feedback_validation`, `manual_continuation`) on every rewrite. Preserve existing provenance and creation time.

## Append and verify

One writer at a time. Re-read user edits before writing. Stop on contention. Classic has no auto hash guard. Use an absolute `BODY_FILE` outside the diff with only the next H1 group. Append at EOF, with one atomic frontmatter update per stage. Set `ANCHOR` to the final H1 in snake_case without a `(round N)` suffix. Look up `LIFECYCLE` below.

```bash
node "$RL" classic-append --repo "$REPO" --packet "$PACKET" \
  --body-file "$BODY_FILE" --anchor "$ANCHOR" --lifecycle "$LIFECYCLE"
```

The command verifies disk bytes and updates `updated`, `last_anchor` and `lifecycle_state`. It does **not** choose a stage, increment `round` or move the file. Verify the physical H1 and table postconditions. On write error inspect disk before doing anything else.

### Classic transitions

| Last H1 anchor                      | Verdict or condition              | Lifecycle and next step                                                                                                                  |
| ----------------------------------- | --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `review_intake` or `review_handoff` | No findings stage yet             | `in_progress`. Inspect the requested diff, using the index for staged scope.                                                             |
| `review_findings`                   | `BLOCKED` or `PASS_WITH_CONCERNS` | Append Findings and `# Fix Handoff` together. End at `fix_handoff`, `in_progress`. Stop for a portable brief unless a fix was requested. |
| `fix_handoff`                       | Fix authorized                    | Append `# Fix Completion` after verification, `fix_completion` / `in_progress`.                                                          |
| `fix_completion`                    | Ready for review                  | Reassess the fix in `# Re-review`.                                                                                                       |
| `re_review`                         | `BLOCKED`                         | `blocked`, next authorized fix starts round N+1.                                                                                         |
| `re_review`                         | `PASS_WITH_CONCERNS`              | `awaiting_user_decision`. "fix it" / "修一下" / "改吧" resumes on this packet at N+1. Never use auto `close` on classic.                 |
| `review_findings` or `re_review`    | `PASS` or `NO_FINDINGS`           | `archived`. Skip Fix Handoff and any fix. Reviewer moves the file to `archive/<same packet_id>.md`.                                      |

Keep all other states in `active/`. Classic `blocked` and `awaiting_user_decision` require `re_review`. A completed re-review cannot remain `in_progress`. An incomplete Findings section without Verdict is not clearance to fix or archive.

### Later rounds and archives

- First Fix Completion and Re-review are round 1. For a **new** fix after Re-review, use the same guarded classic selection above and the exported `appendStageAtEof(packetPath, {sectionMarkdown, lastAnchor: "fix_completion", lifecycleState: "in_progress", extra: {round: String(nextRound)}})` in place of `classic-append` for that write only. This keeps round and body together. Require `nextRound = Number(meta.frontmatter.round) + 1` and matching round suffixes. Re-review uses the normal command at that round.
- On a terminal Verdict the reviewer uses `archivePacket(packetPath)` only after checking the destination is free. Fixers never archive. Respect explicit user moves. On an unambiguous missed lifecycle action, repair the derived metadata with `rewriteFrontmatter` and complete any pending move. Do not guess when stages, location or user intent conflict.
- "Go back to packet X" for an archived classic review creates a new active copy with a fresh filename **and corresponding new ID**, retaining the prior history and next round. Preserve the archive unchanged. Never write in place or duplicate an old ID under a new filename.
- Branch change → resolve again. Leave the old packet on its branch. For a requested fix branch, create a distinct classic packet referencing the original ID in `scope`. A cross-branch symlink or direct rename would fail branch or identity checks.
