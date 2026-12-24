---
name: review-prompt-composer
description: "Compose one repository-local, copy-ready Markdown prompt for another team or AI agent to review Git changes in the same working tree. Use for prompt-only requests covering committed ranges, staged, unstaged tracked, untracked, or all uncommitted changes when the reviewer can read the same repository and index. Persist under $repo_root/.review-handoff/prompts/ with branch-aware naming, 24-hour expiration, strict scope evidence, and a Review-Prompt-ID. Do not execute the review, run tests, modify reviewed code, commit, stage, stash, push, send the prompt, duplicate code, or use when the receiver lacks working-tree access. Use agentic-review-handoff to execute reviews, validate returned feedback, or run review-fix-re-review loops."
metadata:
  author: adonis
  version: "2.2.0"
---

# Review Prompt Composer

Generate one authoritative Markdown review prompt inside the current repository. Treat the shared working tree as the only source of reviewed code; never duplicate changes into delivery artifacts.

## Workflow

### 1. Resolve repository identity and scope

Run:

```bash
git rev-parse --show-toplevel
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git status --short
```

Map the request to exactly one scope:

| User intent                           | Canonical scope   | Includes                                   | Excludes                 |
| ------------------------------------- | ----------------- | ------------------------------------------ | ------------------------ |
| current/local/all uncommitted changes | `all-uncommitted` | staged + unstaged tracked + untracked      | nothing                  |
| staged only                           | `staged-only`     | index changes                              | unstaged + untracked     |
| unstaged only                         | `unstaged-only`   | tracked working tree relative to index     | staged + untracked       |
| untracked only                        | `untracked-only`  | `git ls-files --others --exclude-standard` | tracked changes          |
| branch or commits                     | `ref-range`       | resolved requested refs                    | other working-tree state |

Use the user's explicit scope without another confirmation. Ask only when different interpretations materially change the reviewed files. Do not fold untracked files into `unstaged-only`.

This skill requires the receiver to read the same repository and working tree. If that premise is false, stop because the requested delivery mode is unsupported.

### 2. Collect scope evidence

Use read-only evidence:

| Scope             | Commands                                                                                                                   |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `all-uncommitted` | `git diff --cached --stat`, `git diff --cached`, `git diff --stat`, `git diff`, `git ls-files --others --exclude-standard` |
| `staged-only`     | `git diff --cached --stat`, `git diff --cached --name-status`, `git diff --cached`                                         |
| `unstaged-only`   | `git diff --stat`, `git diff --name-status`, `git diff`                                                                    |
| `untracked-only`  | `git ls-files --others --exclude-standard`, then read each in-scope file                                                   |
| branch range      | `git log --oneline "$base".."$head"`, `git diff --find-renames "$base"..."$head" --stat`, full diff                        |
| commits           | `git show --find-renames --stat "$sha"` and full show for every resolved SHA                                               |

Untracked nested Git repositories and other non-file, non-symlink entries are unsupported: the writer and freshness check stop with a relative-path error. Define a separate explicit review scope for a nested repository; do not silently omit it or recursively read its contents. This does not affect scopes such as `staged-only` that exclude untracked entries.

If the selected scope is empty, stop without writing a prompt. Build an evidence-backed inventory with repository-relative paths, Git status, and concrete changes. Include rename, delete, binary, mode, and public-contract changes; do not invent intent.

### 3. Gate sensitive prompt content

Before writing repository paths, summaries, logs, remotes, or background into the prompt, inspect the material for credentials, private keys, tokens, cookies, `.env` values, credential-bearing URLs, internal addresses, personal data, and other content the receiver should not receive.

- Never print a suspected secret value.
- Report only the repository-relative path and risk type.
- Redact only when review completeness remains intact.
- Stop when safe redaction would invalidate the review.

Shared-worktree access does not weaken this gate.

### 4. Define falsifiable objectives and checks

Write the central claim as a target the reviewer must try to disprove. Label only user-supplied intent as `User-stated target to verify`, quoting the user's own words verbatim; do not add inferred guarantees to that claim. Put additional evidence-based hypotheses and safety checks under review focus, clearly as reviewer checks. If diff evidence conflicts with the claim, report the conflict before composing the prompt.

Read applicable `AGENTS.md`, repository docs, package scripts, and CI configuration to find exact test, lint, typecheck, or build commands. Record commands and observable expected results; do not run them or claim they pass. Omit the checks section when reliable commands cannot be established, and state why.

### 5. Compose the prompt body

Create this body with actual evidence. Write it in English, because another agent reads it. Include `{{REVIEW_PROMPT_ID}}`, `{{SCOPE_DIGEST}}`, and `{{VERIFY_COMMAND}}` exactly once each; the writer replaces them atomically.

Summarize changes in prose with repository-relative paths; do not paste source code or diff blocks into the prompt. The reviewer must read the current working tree through the scope checks above. Keep every user-included path in scope throughout the prompt. Discuss change-grouping concerns separately; do not ask the reviewer to exclude or reclassify explicitly included files as out of scope.

````markdown
# Review task: <repository and change summary>

## Workspace and scope

Repository: `<absolute repository root>`
Branch: `<actual branch>`
Starting HEAD: `<actual SHA>`
Review scope: `<canonical scope>`
Explicitly excluded: <actual exclusions>
Status when generated:

```text
<exact git status --short output>
```

Scope digest when generated: `{{SCOPE_DIGEST}}`

Before reviewing, run the writer's read-only freshness check:

```bash
{{VERIFY_COMMAND}}
```

Continue only if it returns `status: fresh`. `legacy_prompt_has_no_scope_digest`, a changed HEAD or branch, and `scope_digest_mismatch` all mean this prompt is stale. Then run:

```bash
git rev-parse --show-toplevel
git rev-parse HEAD
git status --short
```

If the repository or HEAD differs, stop and report that the prompt is stale. The full `git status` is context only, not a separate freshness gate: if the only changes are in paths this prompt explicitly excludes, and the writer's `--verify-prompt` returns `status: fresh` for the selected canonical scope, the prompt is still usable. Stop if a status change alters scope membership or in-scope content, or if the verifier returns anything other than fresh. Whether or not the status paths match, read the complete current in-scope diff and untracked content and check it item by item; `scope_digest` is the authority on whether the selected scope is still current.

## Claims to test

**User-stated target to verify: <falsifiable invariant>. Actively look for counterexamples.**

## Change list

1. `<repository-relative path>` — <Git status and evidence-backed change>

## Review focus

- <counterexample and regression focus>
- <boundary, security, compatibility, or public-contract risks>

## Output

Respond in English. The first line of the review must return this exactly:

Review-Prompt-ID: `{{REVIEW_PROMPT_ID}}`

1. Give the overall verdict: PASS / PASS_WITH_CONCERNS / BLOCKED.
2. List findings by severity, with repository-relative paths and line numbers or diff hunks as evidence.
3. Mark the result of checking each item in the change list.
4. Give the actual result of every check command; if one was not run, say why.
````

Only when step 4 establishes reliable repository commands, insert this section before output requirements:

````markdown
## Check commands

```bash
<exact repository-defined commands>
```

Expected: <observable result; never claim it already passed>.
````

Otherwise omit the checks heading entirely and state the reason under review focus. Do not leave any other placeholder in the final body.

### 6. Persist through the writer

Locate this skill's directory, save the composed body to a repository-external temporary UTF-8 file with an available file-writing tool, then run:

```bash
python3 <skill-directory>/scripts/write_review_prompt.py \
  --repo "$repo_root" \
  --scope all-uncommitted \
  --body-file "$temporary_body"
```

`ref-range` 还必须传已解析的 `--base "$base_sha" --target "$target_sha"`；其他 scope 不传这两个参数。writer 按 scope 计算 canonical SHA-256：tracked/staged diff 使用 Git binary diff，相关 untracked 文件用 NUL-safe 路径、类型、mode 与原始内容 framing。禁止另写近似算法。

Use the canonical scope from step 1. The script:

- ensures `$GIT_COMMON_DIR/info/exclude` contains `/.review-handoff/` without duplicates;
- archives expired prompts for the current branch without deleting them;
- writes under `.review-handoff/prompts/active/<branch_slug>/`;
- derives prompt `branch_slug` by lowercasing, replacing `/` and `\` with `-`, replacing remaining non-`[a-z0-9._-]` runs with `-`, and trimming punctuation;
- uses local `YYYY-MM-DD_HH-mm-<scope_slug>.md` names with collision suffixes;
- writes UTC `created_at` and `expires_at` values with a 24-hour lifetime;
- replaces the prompt ID token and verifies the artifact stays ignored;
- replaces the digest / verify-command tokens, writes `format_version: 2` plus `scope_digest` / resolved range metadata, and provides a read-only `--verify-prompt` command using the same algorithm;
- fails before final output on malformed bodies or high-confidence sensitive content.

Read the JSON result, delete the temporary body, then read the final prompt file completely. Verify its path, ID, scope, HEAD, expiration, required headings, and absence of unresolved tokens before reporting success.

### 7. Return the artifact

Do not duplicate the full prompt in chat. Return only:

- a clickable absolute path to the authoritative Markdown file;
- `prompt_id`, canonical scope, `scope_digest`, and expiration;
- a short instruction to open and copy the file to the reviewer;
- any non-destructive archive warnings from the writer.

When feedback returns, invoke `agentic-review-handoff`; it can resolve the echoed `Review-Prompt-ID` and validate findings against current code.

## Guardrails

- Write only the prompt artifact and the repository-local exclude entry needed to hide `.review-handoff/`.
- Never modify reviewed source, tests, configs, index, HEAD, tracked ignore files, or repository configuration.
- Never run checks, commit, stage, unstage, stash, push, or send the prompt.
- Never overwrite an active or archived prompt; create a collision suffix.
- Never delete expired or malformed prompts automatically.
- Never assume a prompt summary proves a reviewer finding.
- Never treat matching HEAD and status paths as content freshness. Require `--verify-prompt` to return `fresh`, then reconcile the current full scope diff with the inventory.
