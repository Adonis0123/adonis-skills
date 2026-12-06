# Glossary

Vocabulary for git worktrees and when they may be removed. Use these terms exactly in reports; avoid the listed synonyms.

**Repository**:
A git repository, identified by its main worktree (the folder whose `.git` is a directory).
_Avoid_: project, repo folder

**Worktree**:
An extra checkout of a Repository (a git linked worktree). It belongs to its Repository and is never a Repository of its own.
_Avoid_: sub-project, branch folder, clone

**Activity**:
The newest of: the last commit, the last checkout or commit recorded in the worktree's HEAD log, the modification time of any uncommitted file, and the last activity a tool (Orca) recorded. Opening a folder or running `git status` is not Activity.
_Avoid_: last used, last opened

**Stale worktree**:
A Worktree with no Activity for the threshold (default 7 days), no uncommitted changes or non-regenerable ignored files, not locked, not pinned in a tool, and whose HEAD is reachable from some ref. Only Stale worktrees are removed by default. For explicit hand-removal, `--allow-recent` also permits a Worktree whose only Blocker is `recent`; it does not make that Worktree Stale. All other Blockers, re-checks before removal, and branch deletion rules still apply.
_Avoid_: expired, dead, abandoned

**Blocker**:
A reason a Worktree is kept: `main`, `locked`, `missing`, `unreadable`, `dirty`, `ignored` (non-regenerable ignored paths), `pinned`, `unsaved-head` (detached HEAD on no ref), `recent`, `in-use` (another agent is working in it, or a process runs inside it; nothing overrides this).
_Avoid_: error, warning

**Request**:
The pull or merge request for a Worktree's branch on its host (GitHub, cnb.cool, GitLab), with state `open`, `merged`, `closed`, `none` (no request) or `unknown` (the host could not be asked).
_Avoid_: PR status, MR status

**Prune**:
Dropping git's record of a Worktree whose folder no longer exists. It never touches a folder that exists, so it runs on every scan.
_Avoid_: cleanup, gc

**Landed**:
A branch is Landed in a target branch when every change it carries is already in that target, whether it arrived by merge, squash or cherry-pick. Landing is judged by content, not by commit ancestry.
_Avoid_: merged (when you mean content), done

**Landing state**:
Where a branch's changes stand: `in-progress` (Landed nowhere), `in-test` (Landed in a pre-default branch such as test or prerelease, but not in the default branch; it can move back when such a branch is reset), `in-default` (Landed in the default branch, e.g. `master` or `main`), `in-parent` (a Sub-branch Landed in its Integration branch), `needs-review` (the evidence conflicts, e.g. a revert or a partial match; a person decides), or `stray` (no Worktree left and Landed nowhere). A branch is finished when it is `in-default`, or `in-parent` for a Sub-branch. A Repository without pre-default branches skips `in-test`.
_Avoid_: merge status, finished/unfinished

**Integration branch**:
The one branch that gathers every Sub-branch of a single requirement split across several agents, and is the only one of them that goes on to the test and default branches. Another person's commits enter it only when the user names them.
_Avoid_: summary branch, collection branch, epic branch

**Sub-branch**:
A branch cut from an Integration branch for one piece of that requirement. It is finished when it is `in-parent`.
_Avoid_: child branch, feature fragment

**Stray branch**:
A branch in `stray` Landing state: its Worktree is gone but its changes are Landed nowhere.
_Avoid_: orphan branch, lost branch

**Archive ref**:
A ref under `refs/archive/<date>/<branch>-<short-sha>` written just before a branch is deleted, so its commits stay reachable. After 30 days it is removed only if its commit is still Landed in the default branch (a Sub-branch's archive expires once its Integration branch has landed there); the Archive ref of an abandoned branch never expires. Work given up on purpose (`abandon`) is archived under `refs/archive/abandoned/<date>/<branch>-<short-sha>` (uncommitted changes as `<branch>-dirty-<short-sha>`), which never expires either.
_Avoid_: backup branch, snapshot

**Saved**:
A commit is Saved when a ref other than its local branch still reaches it: the default, test or prerelease branch, any non-`mr/*` remote branch (the branch's own remote-tracking branch included), or an Archive ref. A `mr/*` remote branch never counts, because CI deletes it.
_Avoid_: backed up, pushed

**Repository mode**:
How a Repository delivers work. `trunk`: the user's own repository with no test or prerelease branch; small work happens on the default branch in the main worktree, and a Worktree is opened only for parallel or experimental work. `branch`: every task gets its own Worktree and lands through branches. When in doubt a Repository is `branch`.
_Avoid_: workflow type, repo style
