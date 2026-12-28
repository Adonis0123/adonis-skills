# Glossary

Vocabulary for git worktrees and when they may be removed. Use these terms exactly in reports; avoid the listed synonyms.

**Repository**:
A git repository, identified by its main worktree (the folder whose `.git` is a directory).
_Avoid_: project, repo folder

**Worktree**:
An extra checkout of a Repository (a git linked worktree). It belongs to its Repository and is never a Repository of its own.
_Avoid_: sub-project, branch folder, clone

**Activity**:
The latest of the commit time, the worktree's HEAD log modification time, modification times of up to 200 uncommitted paths and the last activity Orca recorded. Opening a folder or running `git status` is not Activity.
_Avoid_: last used, last opened

**Stale worktree**:
A Worktree with no Blocker at assessment time, including no Activity for the threshold (default 7 days). Explicitly allowing hand-removal of a recent Worktree does not make it Stale.
_Avoid_: expired, dead, abandoned

**Blocker**:
A reason to keep a Worktree during ordinary cleanup. Values are `main`, `locked`, `missing`, `unreadable`, `dirty`, `ignored` (non-regenerable ignored paths), `pinned`, `unsaved-head` (detached HEAD on no ref), `recent` and `in-use` (an Orca live terminal or a process with its current directory inside). Nothing overrides `in-use`.
_Avoid_: error, warning

**Request**:
The pull or merge request for a Worktree's branch on its host (GitHub, cnb.cool, GitLab), with state `open`, `merged`, `closed`, `none` (no request) or `unknown` (the host could not be asked).
_Avoid_: PR status, MR status

**Prune**:
Dropping Git's record of a Worktree whose folder no longer exists. A default scan prunes these records. With `--no-prune` the scan only lists candidates.
_Avoid_: cleanup, gc

**Landed**:
A branch is Landed in a target branch when every change it carries is already in that target, whether it arrived by merge, squash or cherry-pick. Landing is judged by content, not by commit ancestry.
_Avoid_: merged (when you mean content), done

**Landing state**:
Where a branch's changes stand. `in-progress` includes branches with no own commits. `in-test` means Landed in test or prerelease and can change after a reset. `in-default` means Landed in the default target, `in-parent` in the local or origin copy of the Integration branch. `needs-review` means a person must resolve conflicting evidence. `stray` means no Worktree and no Landing. `unknown` indicates missing evidence such as a missing branch or target. A branch is finished when it is `in-default`, or `in-parent` for a Sub-branch.
_Avoid_: merge status, finished/unfinished

**Landing branch**:
The branch a branch is merged back into when it is done, recorded as `branch.<b>.parent` in git config, which is the authority. The Orca card nesting mirrors it. It answers "where does this go", while the base answers "what did it start from", and the two may differ. It is the default branch unless recorded otherwise. A branch that only collects work for testing is never one.
_Avoid_: parent commit, upstream, base

**Integration branch**:
The one branch that gathers every Sub-branch of a single requirement split across several agents, and is the only one of them that goes on to the test and default branches. Another person's commits enter it only when the user names them.
_Avoid_: summary branch, collection branch, epic branch

**Sub-branch**:
A branch whose Landing branch is an Integration branch, for one piece of or fix to that requirement. It is finished when it is `in-parent`.
_Avoid_: child branch, feature fragment

**Stray branch**:
A branch in `stray` Landing state: its Worktree is gone but its changes are Landed nowhere.
_Avoid_: orphan branch, lost branch

**Archive ref**:
A ref keeping commits reachable after branch deletion. Regular deletion archives commits that are not Saved under `refs/archive/<date>/<branch>-<short-sha>`. Expiry requires both age (over 30 days by default) and Landing in the default target. Refs under `refs/archive/abandoned/`, including separate dirty commits, never expire.
_Avoid_: backup branch, snapshot

**Saved**:
A commit is Saved when another qualifying ref reaches it. The default, trunk, test or prerelease branch, any non-`mr/*` remote branch (including its own remote-tracking branch) or an Archive ref qualifies. The local branch itself does not count. CI deletes `mr/*` remote branches, so those never count.
_Avoid_: backed up, pushed

**Repository mode**:
How a Repository delivers work. In `trunk` mode small changes normally happen on the local trunk in the main worktree. In `branch` mode each task gets its own Worktree and lands through branches. When in doubt a Repository is `branch`. See [mode detection](facts.md#配置与仓库模式).
_Avoid_: workflow type, repo style
