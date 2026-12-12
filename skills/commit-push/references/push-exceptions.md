# Push exceptions

## No upstream yet

Distinguish a new branch from a missing tracking ref (`[gone]`). Never guess `origin`, create a remote or switch branches. Verify the exact remote, push URL, destination branch and outgoing history with the user’s request or repository instructions. Ask if unclear. For a new remote branch, inspect the commits since the verified base. Without a reliable base or target, stop.

Use the same refspec for preflight and delivery. For example, when `origin` and the same branch name are verified, use `git push --dry-run -u --no-follow-tags origin HEAD:refs/heads/<branch>` before a new commit and omit only `--dry-run` for the real push. Without a tracking ref, use the inspected outgoing range instead of `@{u}` or the status ahead count. Verify tracking after success.

## Preflight failed

If the only rejection is a remote-ahead error (`non-fast-forward` or `fetch first`), proceed with the planned commit and one normal real push. Do not pull on a dry-run result. For any other error stop before committing and report `UNVERIFIED: push preflight failed`.

## Real push failed

Only a remote-ahead rejection on the first real attempt qualifies for recovery. Confirm the worktree and index are clean, including untracked files, and the configured upstream still matches the verified push destination. Otherwise stop. Never pull from another branch or retry an SSH, auth, network or hook failure.

1. Run `git pull --rebase` once. On a conflict run `git rebase --abort` for this attempt and stop. Stop on any other error.
2. Check the resulting scope and target. If still expected, retry the same push once and apply the normal success checks. Never loop or create a duplicate commit.

## Failure report

For preflight or real push failures, report the failing command, relevant error line (redacted), remaining ahead count or unknown, and smallest safe next step. Preserve existing commits. No further history changes.
