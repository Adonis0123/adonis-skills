---
name: github-repo-launch
description: "Take a personal GitHub repo public, audit public repos for missing metadata or security settings, or fill in topics, description, homepage, license, README (including copy-paste AI install prompt), and secret scanning. Use whenever the user asks to open source a repo, make a private repo public, audit public repos, add GitHub topics/description/license, or harden repo security after publishing. Triggers: 公开仓库, 仓库转公开, 开源这个仓库, 补 topics / GitHub 标签, 盘点公开仓, 检查开源仓库配置. Not for publishing packages to registries (npm, PyPI, crates.io), desktop app signing/notarization releases, or mirroring private files into an existing public repo."
license: MIT
metadata:
  author: adonis
  version: "1.0.0"
---

# GitHub Repo Launch

Going public cannot be undone: forks, clones, and third-party caches survive a switch back to private, and GitHub Actions logs become readable. Complete every check in Steps 1 and 2 before changing visibility.

Scope boundary: this skill covers making a GitHub repository public, auditing public repositories, and configuring repository metadata and security. It does not cover publishing packages to registries (npm, PyPI, crates.io), signing or notarizing desktop app releases, or mirroring private skills/files into another public repository.

`scripts/audit.py` is relative to this file. It uses only the Python 3.9+ standard library and a logged-in `gh` CLI, and performs read-only checks.

```bash
python3 scripts/audit.py                    # all own public repos (no forks, no archived)
python3 scripts/audit.py --repo <name>      # one repo, private ones too
python3 scripts/audit.py --check-zh-readme  # also flag missing README.zh-CN.md under consider
python3 scripts/audit.py --json
```

Gap tiers: `must` items need fixing before or right after launch, `consider` items depend on repository type, and `unknown` means the GitHub API call failed (for example, missing admin scope or a transient error). Never report `unknown` as fine or as missing, because you do not know its actual state. Lockfiles are checked only at the repository root.

**Only filling in gaps on existing public repos?** Run the audit, then jump to Step 4.

## 1. Scan before publishing

1. Scan the full history of everything that will become public:
   `gitleaks git --redact --log-opts="--remotes=origin" .` (if no remote exists yet, pass the target branch name).
   Always compare its `commits scanned` number with `git rev-list --no-merges --count --remotes=origin` (or the branch). A bad ref or empty range prints `0 commits scanned` and still reports `no leaks found`, which would hide real history leaks.
2. Search for absolute home paths, company names, internal hosts or IDs, private project names, and customer data across committed files (`git grep <text> origin/<branch>`), uncommitted changes that will be pushed, and full history (`git log -S<text> --oneline`). Test fixtures and sample configs count. Show the owner every author email (`git log --format=%ae | sort -u`), since commit metadata becomes public too.
3. If the remote already exists, inspect everything else that becomes visible on publish: Actions logs and artifacts, issues, pull requests, wiki pages, and prior releases.
4. If a real secret was ever committed, revoke or rotate it first. For a repository that was never public, publish from a fresh repository with a clean history, because rewriting history does not purge clones, forks, or caches.

## 2. Files

- **`README.md` (required):** Lead with one paragraph saying what the project is and who it is for, followed by installation and one runnable example to copy. When targeting multilingual readers, pair `README.md` with `README.zh-CN.md` (or another locale README) linked to each other under the title, and pass `--check-zh-readme` to `scripts/audit.py` when enforcing bilingual pairing.
- **Install with AI (for installable repos: CLIs, tools, apps, bots, skills, plugins, templates):** Place a one-click copyable fenced `text` prompt alongside manual install steps in `README.md` (and any paired locale README) so users can paste it into Claude Code, Codex, Grok, Antigravity, Cursor, or Orca to install automatically. The prompt must:
  - Use the real `https://github.com/<owner>/<repo>` URL (no leftover `<owner>` placeholders) and stay host-neutral (no vendor-only commands).
  - Follow the official install path safely: use `--dry-run` or a non-destructive preview where supported, never overwrite existing user config or secrets silently, and clean up any temporary clone.
  - End with a verification check and tell the agent to report any manual auth or setup steps instead of guessing credentials.
  - Skip this block for non-installable repositories (pure notes, specs, or archives).
- **`LICENSE`:** Hold only the standard license text. Extra terms inside `LICENSE` break GitHub's SPDX recognition; put extra notes in `README.md`. MIT is a common default; let the owner choose. Keep the `license` field in `package.json`, `pyproject.toml`, or `Cargo.toml` consistent.
- **Fresh-clone verification:** Follow the README in a fresh clone to confirm it works without local files on this machine and every install command, CLI flag, and URL matches the published repository. If it requires a private repository or internal service, stop and ask whether to make it standalone first or state the limitation in the README's first paragraph.
- **Audit semantics & generated repos:** `scripts/audit.py` reads GitHub rather than the local working tree, so newly added files count only after pushing, and it checks README presence rather than language. For generated repositories, update the generator so the next run does not delete added files.

## 3. Ask, then publish

Draft the description, topics, and homepage using Step 4. Show the owner one consolidated pre-publish package: scan results (including commit count comparison and author emails), files to add, license choice, proposed metadata, and the exact visibility command.

Wait for an explicit yes to publishing. Approval of the files or metadata alone is not approval to publish, because switching a repository to public cannot be reversed.

After explicit approval: commit and push the prepared files, rerun Step 1 if anything changed, then publish:

```bash
gh repo edit <owner>/<repo> --visibility public --accept-visibility-change-consequences
```

## 4. Metadata

GitHub repository search indexes only name, description, and topics by default, so these fields determine discoverability.

- **Description:** One clear sentence stating what the repo does and for whom; no slogans or hype.
- **Topics:** 3 to 10 accurate topics (lowercase letters, digits, hyphens; at most 50 characters each and 20 total). Verify each topic has real usage before proposing it:
  `gh api -X GET search/repositories -f q="topic:<topic>" -f per_page=1 --jq .total_count` (rate limit: 30 searches/minute).
- **Homepage:** A live site, docs page, or package page; leave empty otherwise.
- **Social preview:** 1280x640 PNG, JPG, or GIF under 1 MB. GitHub documents no upload API for it, so hand the owner the image file and the repository Settings link when the repo is worth sharing.

Present all planned metadata changes across repos in one batch, wait for a single approval, back up existing values to `before.json` so edits remain reversible, then write:

```bash
gh repo list <owner> --visibility public --source --limit 200 --json name,description,homepageUrl,repositoryTopics > before.json
gh repo edit <owner>/<repo> --description "..." --add-topic a,b,c --homepage <url>
```

## 5. Security settings

`scripts/audit.py` skips public-only security checks while a repository is private, and turning a repo public does not guarantee protections are enabled. Run the audit again right after publishing and act on what it reports.

```bash
gh repo edit <owner>/<repo> --enable-secret-scanning
gh repo edit <owner>/<repo> --enable-secret-scanning-push-protection   # enable secret scanning first
gh api -X PUT repos/<owner>/<repo>/private-vulnerability-reporting
gh api -X PUT repos/<owner>/<repo>/vulnerability-alerts                 # repos with a root dependency lockfile
```

Enable secret scanning before push protection because GitHub rejects push protection until secret scanning is active.

`SECURITY.md`, `CONTRIBUTING.md`, and issue templates can live once in a public `<owner>/.github` repository and apply across repos without local copies (README and LICENSE cannot). Skip Code of Conduct and Funding files until outside contributors exist; chasing a 100% GitHub community profile score adds unnecessary boilerplate.

## 6. Verify

Run `python3 scripts/audit.py --repo <owner>/<repo>` again (adding `--check-zh-readme` if enforcing bilingual READMEs) and report any remaining `must`, `consider`, or `unknown` items directly from its output. Confirm public reachability logged out, for example with `curl -sI https://github.com/<owner>/<repo>`, to verify the repository page is accessible. Handle downstream package or desktop release workflows separately after the public repository itself is verified.
