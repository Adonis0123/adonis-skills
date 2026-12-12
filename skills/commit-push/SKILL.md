---
name: commit-push
description: "Commit and push one inspected change set to non-CNB remotes with emoji Conventional Commit. Excludes cnb.cool (coco-commit-push-mr), PR/MR, force-push, tags."
metadata:
  author: adonis
---

# Commit Push

**When to use** — “commit push”, “submit and push”, “提交并推送”, “提交并 push 当前分支” or “提交推送”. For “push my committed change” or “推送已有提交”, push existing commits only.

`$commit-push`, `/commit-push` or a clear commit-and-push request authorizes one focused commit and a normal push to the verified current upstream. Do not reconfirm protected branches, including `main` and `master`.

- **Explain, plan or report only** — use supplied facts. Run nothing.
- **Push existing commits only** — preserve pending edits. Never stage or commit.
- **Explicit local-only override** — if asked to use this skill to commit without pushing, skip target, history, preflight and push. Report why. Route ordinary local commits or drafts to `commit`.

Never force-push, even on request. Stop for PR/MR, merge, standalone rebase, tag, release, deployment, landing or QA work. Never expose secrets or silently unstage or untrack files.

## Inspect

Run `git status --short --branch --ahead-behind -uall`. Stop outside a repo, on detached HEAD, conflicts or unfinished Git operations. If checks or hooks change scope or target, recheck before the next write.

For a new commit with an existing staged diff, use **only the index**. If mixed, broader than requested or different from the named scope, stop before any mutation. Ask the user to choose or split it. Preserve unstaged edits, including other hunks of the same file.

For delivery, verify branch, upstream and exactly one push URL. Reuse current evidence or inspect `git remote get-url --push --all <remote>` with credentials redacted. For `cnb.cool`, defer to `coco-commit-push-mr` or stop if unavailable. Stop on ambiguous or unexpected targets and `[gone]`. For first pushes without tracking or any push error use [push exceptions](references/push-exceptions.md).

Check **every outgoing commit**, even before a new commit. Reuse current inspection or review `git log -p '@{u}..HEAD'` when ahead. Stop for unrelated, unapproved or sensitive history. For push-only or a clean tree, jump to **Push** if ahead, otherwise report nothing to push.

## Commit

1. Use [Ignore vs Commit](references/ignore-gate.md) before staging or for suspect staged paths. Screen names, then inspect the entire `git diff --cached --stat -p`. If you find secrets, real env files, private data, accidental artifacts or scope drift, stop and ask how to isolate safe changes.
2. Run the smallest relevant project checks or reuse current results. Code review alone cannot verify behavior. Stop on failure. Explain skipped or blocked checks before committing.
3. For delivery, run `git push --dry-run` with the exact push arguments below. On error follow the preflight failure rules. A dry-run never proves delivery.
4. Use the staged diff for an English `<emoji> <type>(optional-scope): <subject>`. Pass literal stdin without paths. Stop if the commit fails. For local-only, report and finish.

```sh
git commit -F - <<'EOF'
🐛 fix(parser): handle empty input
EOF
```

Use ✨ feat, 🐛 fix, 📝 docs, 🎨 style, ♻️ refactor, ⚡️ perf, ✅ test, 🏗️ build, 👷 ci or 🔧 chore.

## Push

Pin the verified upstream branch, even if named differently. Push once with `git push --no-follow-tags <remote> HEAD:refs/heads/<upstream-branch>`. On failure follow the push exceptions.

After success run `git status --short --branch --ahead-behind -uall && git log -1 --oneline`. Delivery requires **real push exit 0** and **the expected live upstream with no local commits ahead**. Otherwise report `UNVERIFIED`.

Report hash and subject, branch and target, check commands and outcomes (including index generation if run), skip reasons, remaining files, risks and ignore actions.
