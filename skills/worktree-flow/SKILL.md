---
name: worktree-flow
description: "Create git worktrees with recorded base/parent, answer whether a branch has landed (squash-aware), sync Orca board status, and safely remove stale worktrees and finished branches. Triggers: 新建 worktree、清理 worktree、分支合进 master 了吗、哪个 worktree 是哪个分支. Not for build caches."
license: MIT
metadata:
  author: adonis
  version: "2.0.0"
---

# Worktree Flow

Keep the number of git worktrees down without losing work. Read [references/glossary.md](references/glossary.md) first and use its terms in reports.

`FLOW=<this skill's directory>/scripts/worktree_flow.py` is the engine (Python 3.9+, standard library only; git 2.38+, older git is refused with a version error). It decides from facts; you show the report, the user chooses, the script removes and checks again before each removal. It is the only way to delete worktrees and branches.

## Hard rules

- Remove only what the script reports as `removable`, and only after the user confirms the list. Exception: the user may explicitly choose hand-removal of a worktree whose `blockers` is exactly `["recent"]`; pass `--allow-recent` only for those paths. This bypasses only the idle threshold, never any other Blocker (`in-use` included), alone or combined with `recent`. The script still re-assesses blockers and checks dirty and non-regenerable ignored files immediately before removal. `remove` without `--yes` is a dry run; pass `--yes` only after confirmation.
- Never use `git worktree remove --force`, `rm -rf` on a worktree, `git branch -D` yourself, or a tool's own delete command (Orca's `worktree rm` also deletes branches). The script uses plain `git worktree remove`; tools such as Orca drop the worktree from their sidebar on their next scan.
- Removing a worktree keeps its branch. Pass `--delete-branch` only when the user asked for it; the script deletes a branch only when its Landing state is `in-default` or `in-parent` (never on a merged Request alone) and checks this again right before deleting. A branch whose commits are not Saved gets an Archive ref (`refs/archive/<date>/<branch>-<sha>`) first; if that cannot be written the branch is kept. Long-lived branches (the default and trunk branch, `main`, `master`, `test`, `prerelease`, ...) are never deleted: `remove --branch` and `abandon` refuse them, and `remove <path> --delete-branch` removes the worktree but keeps the branch with `branchError`.
- "Is it merged?" is answered only with `landed`, never by guessing from commit ancestry: squash and cherry-pick change SHAs.
- Non-regenerable ignored files block removal (`ignored`), because plain `git worktree remove` can silently delete ignored files. Never discard them to make a worktree removable.
- Never commit, stash or discard changes to make a worktree removable. A `dirty` worktree is reported for the user to handle.
- `new`, `ready` and `sync` never commit, merge or push.

## Create a worktree

```bash
python3 "$FLOW" new feat/topic                                   # base: trunk/default branch (local ref)
python3 "$FLOW" new feat/topic-api --parent feat/topic --display-name "Topic › api"
python3 "$FLOW" new feat/someone-pr                              # existing branch (local or only on origin): checked out as is
```

Creates `<repo>/.worktrees/<branch>/` with `git worktree add --no-track -b`, records `branch.<b>.base` (full ref) and `branch.<b>.parent` in git config, then, when Orca runs, shows the repo's external worktrees and sets the display name and parent worktree. It also adds one `/.worktrees/` line to the repository's `info/exclude` (once), so the main worktree's `git status` and `git add -A` ignore the worktrees. An occupied folder or a branch name that clashes with an existing ref path (`feat/a` vs `feat/a/b`) is an error; pick another name, never another folder. Name Sub-branches `feat/<topic>-<part>`.

When the branch already exists, locally or only as `origin/<branch>` (a pull request to look at, work to continue), `new` checks that branch out instead of creating one (an origin-only branch becomes a local branch tracking it); `branch.<b>.base` and `.parent` are written only when `--base` / `--parent` are given. A branch already checked out in another worktree is an error: work there.

Do not open a new worktree when the branch the user names is already checked out somewhere, or the current folder has it: work there.

Worktrees the user creates in Orca's UI live under `~/orca/workspaces/` with Orca's own folder names. That is the second legal location: scan, sync and landed cover them, they are never `dir-mismatch`, and `sync` copies Orca's `baseRef` into `branch.<b>.base` when that key is missing (an existing value is never overwritten; `--dry-run` shows `would-import`).

## Has it landed?

```bash
python3 "$FLOW" landed feat/topic                 # fetches default/test/prerelease first, prints fetch time
python3 "$FLOW" --json landed --no-fetch          # every local branch except mr/* and long-lived ones, no fetch
python3 "$FLOW" ready feat/topic                  # trunk mode: done, waiting for the user to merge
```

Without branch names, `landed` checks every local branch except `mr/*` and long-lived branches (the default and trunk branch, `main`, `master`, `develop`, `dev`, `staging`, `release`, `trunk`, `test`, `prerelease`).

Landing states: `in-progress`, `in-test` (test or prerelease), `in-default`, `in-parent`, `needs-review` (subject-only or partial match, or a revert; a person decides), `stray` (no worktree, landed nowhere). Trunk-mode repositories only use `in-progress`, `in-default` and `stray`, judged against the local trunk branch, and also report `originHas`. The first `in-default` verdict is pinned in `branch.<b>.landed`; only a detected revert clears it.

Repository mode is cached in `git config worktree-flow.mode` (`trunk` only for the user's own origin with no `upstream` remote and no test/prerelease branch; override with that key, trunk branch with `worktree-flow.trunk`). The owner comes from `gh api user` / the cnb.cool user, or `"owner"` in the config file.

## Daily sync

```bash
python3 "$FLOW" sync --root ~/work --root ~/coding --report /tmp/worktree-flow.txt   # add --changes-only: empty report when the overdue list equals the last one sent
zsh <this skill's directory>/scripts/notify.zsh /tmp/worktree-flow.txt   # Feishu card to the configured group chat, else a DM to yourself; empty report sends nothing
```

`sync` fetches default/test/prerelease, maps Landing states onto Orca's board status (`in-progress` → in-progress; `in-test`, an open Request, or trunk `ready` → in-review; `in-default`/`in-parent` → completed), lists branches in test longer than `--overdue-days` (7), and removes Archive refs older than `--archive-days` (30) only if their commit is still Landed in the default branch; only refs shaped `refs/archive/<YYYY-MM-DD>/<branch>-<sha>` are considered, so `refs/archive/abandoned/...` and other tools' refs (e.g. `refs/archive/clone3/...`) are never touched (archives carry no parent, so a Sub-branch's archive waits until its Integration branch lands there). Main worktrees (every one Orca lists, in or outside the roots) are repo homes, not tasks: in-progress while a live terminal, a working agent or Orca activity in the last 2 days shows someone there (activity from a few seconds before to a minute after sync's own status, title or comment write is ignored), else todo. Each main worktree card also gets the repository folder name as its title (only when Orca's title is automatic, empty or the branch name; a title the user set to the branch name by hand therefore counts as automatic) and, when config `ownerTags` is set, the tag of the longest matching folder prefix as its comment (only when the comment is empty); a title or comment the user set is kept, and the last written values live in the same state file under `(primary-labels)`. It skips long-lived branches, never touches unread, and does not overwrite a status the user changed by hand (last written values live in `$XDG_STATE_HOME/worktree-flow/orca-status.json`). `--dry-run` fetches, changes and deletes nothing (no ref, git config, Orca status or state file), but still writes the `--report` file you name; `--report <file>` also writes the Feishu card (schema 2.0, blue header, branches grouped by repository with a link to each branch origin has) to `<file>.json`, tied to the text by its digest; `--no-fetch` skips only the fetch. With `--changes-only` a new overdue list is only recorded as pending; notify.zsh runs `worktree_flow.py ack-reminder --report <file>` after a successful send, which marks it sent (only if the file holds exactly the text sync wrote). A failed send therefore leaves the list pending and the next run reports it again; an empty list counts as sent at once. Run it after a delivery merges into test or master. notify.zsh posts the card to the group chat in config `notify` (below) as that Feishu app; without that config, or when the group post does not return code 0 and an `om_` message id (a timeout included), it DMs you through lark-cli's bot instead (card, then plain text), and exits 1 without acknowledging when both fail. `notify.zsh --dry-run` shows the target, checks that the app can read the chat, checks the DM fallback, and prints the card without sending. The DM needs lark-cli (tested with 1.0.100) and refuses to send unless the stdout of `lark-cli im +messages-send --dry-run` holds `data.api[0].body.receive_id` equal to `data.context.user_open_id`.

## Workflow

1. Scan. With no arguments the script scans the repository of the current folder, or the roots in the config file. The human report starts each repository with a `dir → branch → base → state` table.

   ```bash
   python3 "$FLOW" scan                       # human-readable report
   python3 "$FLOW" --json scan --root ~/code  # first-level repositories under a folder
   python3 "$FLOW" scan --repo . --no-remote  # skip pull/merge request lookups (faster)
   ```

   Every scan first prunes records of worktrees whose folder is gone; `--no-prune` only reports them.

2. Report to the user, grouped by Repository: how many are removable, which are kept and why (each Blocker), which branches could be deleted, Stray branches, `primary-off-default` and `dir-mismatch`. Lead with the removable count.
3. Remove what the user confirms, first as a dry run, then for real:

   ```bash
   python3 "$FLOW" remove <path>...                          # dry run
   python3 "$FLOW" remove <path>... --yes                    # keep branches
   python3 "$FLOW" remove <path>... --delete-branch --yes    # also delete in-default/in-parent branches
   ```

   For an explicitly confirmed recent-only worktree, add `--allow-recent` to both the dry run and the real removal. Keep other paths in a separate invocation without that flag. A path that has become Stale is still allowed; a path that gained another Blocker is refused. Branch deletion rules are unchanged.

   For each deleted branch the result names any Archive ref written; a kept branch has `branchError`.

4. A branch with no worktree left is deleted the same way, by name:

   ```bash
   python3 "$FLOW" remove --branch feat/a feat/b [--repo <repo>]          # dry run
   python3 "$FLOW" remove --branch feat/a feat/b [--repo <repo>] --yes    # delete
   ```

   Only `in-default` / `in-parent` branches go, an Archive ref is written first when the commits are not Saved, and the state is checked again right before deleting. A branch that still has a worktree is refused: remove it by path with `--delete-branch`. Long-lived branches are refused.

5. Unlanded work the user decides to give up goes through `abandon` (dry run unless `--yes`):

   ```bash
   python3 "$FLOW" abandon <worktree-path-or-branch>...                    # dry run
   python3 "$FLOW" abandon <worktree-path-or-branch>... --yes [--include-dirty]
   ```

   It writes `refs/archive/abandoned/<YYYY-MM-DD>/<branch>-<short-sha>` (never expires), removes the worktree, then deletes the branch. A dirty worktree is refused unless `--include-dirty`: then uncommitted tracked changes and untracked files are first saved as a commit on top of the branch tip, built in a throwaway index so the worktree is untouched (`git stash create` would leave untracked files out), stored at `...-dirty-<short-sha>`, and the worktree is removed with `--force`. Non-regenerable ignored files, a locked worktree, the main worktree, a long-lived branch, or in-use (also when the process list cannot be read) always refuse; no flag overrides in-use. Right before the forced removal, dirty and ignored files are read again; new ignored files or an unreadable status refuse. The result lists the refs and restore commands (`git branch <branch> <ref>`; `git -C <worktree> checkout <dirty-ref> -- .`).

   Exit code 1 means at least one path failed; report each `error` as given.

## Configuration

Optional `$XDG_CONFIG_HOME/worktree-flow/config.json` (default `~/.config/worktree-flow/config.json`). Until it exists, the file, state folder and `<name>.*` git config keys under the skill's former name are still read; nothing is written there.

```json
{
  "roots": ["~/code", "~/work"],
  "repos": ["~/notes"],
  "days": 7,
  "orca": true,
  "owner": "your-login"
}
```

- `roots`: scan every first-level folder whose `.git` is a directory. `repos`: extra repositories (a worktree path resolves to its main repository).
- `ownerTags` (optional): folder prefix -> short tag for main worktree cards, longest prefix wins on whole path segments, e.g. `{"~/work": "work", "~/oss": "oss", "~": "home"}`. Without it no comment is written.
- `notify` (optional): `{"chat": "oc_...", "appEnv": "<file>"}` sends the daily reminder to that Feishu group chat. `appEnv` is a file with `FEISHU_APP_ID=` and `FEISHU_APP_SECRET=` lines (optional `FEISHU_DOMAIN=lark`) of an app that is a member of the chat; notify.zsh reads it at run time and never prints or logs the values. Recipients come only from this file, never from options or environment variables. Without `notify`, the reminder is a DM to the lark-cli user. Optional `notify.launchLink`: a command (list, or a string split like a shell) that returns a link opening a coding agent on a repository; on a real send each repository block gets an open_url button "在 Orca 处理" from it. It is run as `<command> --repo <main worktree> --prompt-file <file> --title "<repo> 超期分支" --ttl-days 7 --json` and must print JSON with an http(s) `url`; the prompt file (under `$XDG_STATE_HOME/worktree-flow/prompts/`, cleared after 8 days) asks the agent to check each branch with `landed`, recommend landing or abandoning it, and wait for the user without merging or deleting anything. A missing or failing command only drops the button.
- `days`: idle days before a worktree is Stale (`--days` overrides). `orca: false` (or `--no-orca`) stops reading from and writing to Orca. `owner`: host login(s) treated as you for Repository mode (skips the host lookup).

## How facts are found

- **Activity** never uses the index file: `git status`, editors and Orca refresh it without anyone working. The script runs `git --no-optional-locks status`, so scanning is not Activity.
- **Orca** (optional): when the `orca` CLI is found (`$WORKTREE_FLOW_ORCA`, `PATH`, or the macOS app bundle), `worktree list` gives `isPinned`, `lastActivityAt` and status, and `worktree ps` gives `liveTerminalCount` and agents. On 2026-12-05 `orca worktree set --workspace-status` worked on an external worktree of a repo whose external worktrees are hidden, and setting the value it already had changed no field (`lastActivityAt` was 0 before and after; unread unchanged). Whether a real status change moves `lastActivityAt` or unread is not verified yet; if it does, sync writes would look like Activity. Only `new` and `sync` write to Orca.
- **in-use**: Orca reports a live terminal in the worktree, or `lsof` finds a process whose current folder is inside it. When `lsof` is missing or fails, scan adds a warning, a dry run warns, and `remove --yes` refuses: in-use cannot be ruled out. For the main worktree, scan reports `primary.othersWorking`: Orca agents in state `working` other than `$ORCA_PANE_KEY`.
- **Landing** follows `branch-classify-lib.sh` of ai-video-collection: `equiv` (patch-equivalent; merge commits never are) or `noop` (merging changes nothing, e.g. squash) count as Landed; `subject`/`partial` (commit titles only) mean `needs-review`. Branch-mode targets are `origin/<default>`, `origin/test`, `origin/prerelease`; a Sub-branch is also checked against its local parent. A branch with no own commits since it was created is `in-progress`.
- **Requests** are looked up by the branch's own name (on cnb.cool also `mr/test/<b>`, `mr/master/<b>`, `mr/prerelease/<b>`), never its upstream, through the host CLI chosen from the `origin` URL: `gh` (GitHub), `cnb` (cnb.cool has no branch filter, so it pages through the signed-in user's requests updated since 30 days before the branch's newest commit; other people's branches report `none`), `glab` (GitLab). A missing or failing CLI gives `unknown`. Requests are reported and drive the in-review status; they never decide branch deletion.
- A detached worktree is removable only when its HEAD commit is on some branch, tag or remote ref.

## Prevent the pile-up

Worktrees made for a one-off look at a pull request should live in a temporary folder and be removed with `git worktree remove` when the review ends; `scan` catches the rest.

## JSON facts

Every linked worktree includes `shortHead` (first 7 HEAD characters), `subject` (HEAD commit subject),
`dirtyFiles` (up to 10 paths counted by `dirty`), `ignored` (non-regenerable ignored path count),
`ignoredFiles` (up to 10 such paths), `branchSaved`, `saved`, `landing`, `liveTerminals`, `dirMismatch` and `unpushed`.
Each repository adds `mode`, `primary` (`offDefault`, `liveTerminals`, `othersWorking`), `strayBranches` and `reviewBranches`.
Missing folders use empty strings/lists, zero ignored paths, false `branchSaved`, and null `unpushed`.
`unpushed` counts HEAD commits on no remote-tracking ref, i.e. work that exists only on this machine;
it is null when the repository has no remote refs or the count cannot be read. No fetch is performed.
`branchSaved` is true when every commit of the branch is also on another branch, tag or remote ref
(`git rev-list <branch> --not --exclude=<branch> --branches --tags --remotes` is empty); detached HEAD uses any containing ref.
`saved` is the glossary's Saved: reachable from the default, test or prerelease branch (never the checked branch itself), any non-`mr/*` remote branch (its own included) or an Archive ref.
`branchDeletable` requires removable and a Landing state of `in-default` or `in-parent`.

One status call reads dirty and ignored paths without optional locks. Collapsed ignored directories
count as one path. Any path segment in the following list is regenerable, including collapsed directories:

```text
node_modules dist build out .next .nuxt .output .svelte-kit .turbo .vite .cache
.parcel-cache coverage .nyc_output storybook-static .vercel .wrangler target
__pycache__ .pytest_cache .mypy_cache .ruff_cache .venv venv .tox .gradle
.dart_tool Pods DerivedData .expo .angular generated test-results playwright-report
```

The path prefix `.husky/_/` (husky's hook shims) is also regenerable, as are files named `.DS_Store` or
`next-env.d.ts` or ending in `.log`, `.pyc`, `.tsbuildinfo`. Add more in the config with `"regenerable": ["name", "path/prefix/"]`
(a list; entries containing `/` are path prefixes, a folder ending in `/` or one generated file such as
`packages/prisma/src/enums.ts`; the rest folder names).

Secrets are never regenerable: `.env`, `.env.*`, `id_rsa*`, `id_ed25519*` and files ending in `.pem`, `.key`,
`.p12`, `.pfx`, `.keystore`, `.jks` block removal even inside a regenerable folder. Collapsed regenerable
folders are walked for them (up to 5000 entries), except dependency folders: `node_modules .venv venv Pods
.gradle DerivedData .cache target .git`.

All other ignored paths add the `ignored` Blocker and prevent removal. `remove` checks dirty and ignored
paths again right before `git worktree remove`, after any request lookup, then assesses the worktree once more
with fresh worktree and Orca facts, so a lock, pin or live terminal added meanwhile still refuses.
