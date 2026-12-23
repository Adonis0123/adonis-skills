English | [中文](./README.zh-CN.md)

# adonis-skills

Agent-agnostic skills for coding agents: review loops, workflow gates, MCP setup, Git delivery, and local environment audits. Install them into Claude Code, Codex, Cursor, Antigravity (`agy`), Hermes, or any agent that reads `SKILL.md`.

**Live site**: <https://adonis-skills.vercel.app/>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/overview-dark.svg">
  <img alt="Self-authored skills live in a private source, pass an allowlist export and privacy scan, land in adonis-skills as skills/&lt;name&gt;/SKILL.md, then install into Claude Code, npx skills hosts, and Hermes." src="./docs/assets/overview-light.svg">
</picture>

## Quick Start

| Host                                                                                                          | Install                                                                                                                                                                                |
| ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Codex, Cursor, Antigravity (`.agents/skills`), others ([`skills` CLI](https://github.com/vercel-labs/skills)) | `npx skills add adonis0123/adonis-skills --skill <name>` (add `-g` for a global install, `--list` to list skills; Antigravity also reads `~/.gemini/config/skills/` and `skills.json`) |
| Claude Code                                                                                                   | `/plugin marketplace add Adonis0123/adonis-skills` then `/plugin install adonis-skills@adonis-skills`                                                                                  |
| Hermes Agent                                                                                                  | `hermes skills install adonis0123/adonis-skills/skills/<name>` (one skill; `hermes skills tap add adonis0123/adonis-skills` adds the whole repo as a skill source)                     |

Examples:

```bash
npx skills add adonis0123/adonis-skills --skill workflow-gate
npx skills add adonis0123/adonis-skills --skill chrome-dev-mcp -g
npx skills add adonis0123/adonis-skills --list
```

## Hook Plugins

Six hook plugins ship in the same marketplace. Each installs on its own, so pick only what you want:

| Plugin                                                                 | Category                        | Hosts              | What it does                                                                                                                                                                                                                              |
| ---------------------------------------------------------------------- | ------------------------------- | ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`delete-guard`](./plugins/delete-guard/README.md)                     | Safety (`safety`)               | Claude Code, Codex | PreToolUse hook that denies shell commands deleting files an agent cannot get back (recursive `rm`, `find -delete`, `git reset --hard`) outside temp directories, and points the agent to the trash.                                      |
| [`worktree-guard`](./plugins/worktree-guard/README.md)                 | Safety (`safety`)               | Claude Code, Codex | PreToolUse hook that denies raw worktree commands (`git worktree add/remove`, `git branch -D`, `orca worktree rm`) and Claude Code's `EnterWorktree` tool, and points the agent to the worktree-flow skill.                               |
| [`kill-guard`](./plugins/kill-guard/README.md)                         | Safety (`safety`)               | Claude Code, Codex | PreToolUse hook that denies stopping processes by name, pattern or port (`pkill`, `killall`, pgrep-fed `kill`, `lsof \| xargs kill` without `-sTCP:LISTEN`, `fuser -k`), and points the agent to stopping the process it started, by pid. |
| [`bash-prompt-guard`](./plugins/bash-prompt-guard/README.md)           | Unattended runs (`unattended`)  | Claude Code        | PreToolUse hook that denies Bash commands Claude Code's permission check cannot parse, so unattended runs do not stall on a confirmation prompt.                                                                                          |
| [`reply-language`](./plugins/reply-language/README.md)                 | Reply quality (`reply-quality`) | Claude Code, Codex | Stop and PostToolUse hooks that keep user-facing replies in your language, from `REPLY_LANGUAGE`, Claude Code's `language` setting or the system language (first release: Chinese, `zh`).                                                 |
| [`completion-claim-check`](./plugins/completion-claim-check/README.md) | Reply quality (`reply-quality`) | Claude Code, Codex | Stop hook that blocks once when the agent says the work is done, the git working tree is dirty and the reply shows no verification evidence.                                                                                              |

Claude Code (2.1.292 or later), one command per plugin:

```bash
claude plugin install delete-guard --marketplace Adonis0123/adonis-skills
```

Codex:

```bash
codex plugin marketplace add Adonis0123/adonis-skills
codex plugin add delete-guard@adonis-skills
```

Then run `/hooks` in Codex and trust the plugin's hooks; Codex skips untrusted plugin hooks. Turn a plugin off in Claude Code with `claude plugin disable <name>@adonis-skills`.

Each plugin's README covers what it blocks, configuration and limits. They support macOS, Linux and WSL; native Windows is not supported.

## Skills

| Skill                                                                           | What it is for                                                                                                                                                          |
| ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Review and completion loops**                                                 |                                                                                                                                                                         |
| [`agentic-review-handoff`](./skills/agentic-review-handoff)                     | Validate pasted review findings, run a same-session review-fix-re-review loop with a headless reviewer, or resume review-loop packets.                                  |
| [`open-code-review-loop`](./skills/open-code-review-loop)                       | Bounded open-code-review delegation loop until current evidence shows no findings.                                                                                      |
| [`review-prompt-composer`](./skills/review-prompt-composer)                     | Compose one copy-ready prompt for another agent to review changes in the same working tree.                                                                             |
| [`architecture-hardening-loop`](./skills/architecture-hardening-loop)           | Scan, triage, fix, review, and rescan a code scope until no evidence-backed architecture fix remains.                                                                   |
| [`task-completion-loop`](./skills/task-completion-loop)                         | Finish a named plan or bounded coding task through ledger, Goal, proof, review, and final audit.                                                                        |
| **Workflow routing**                                                            |                                                                                                                                                                         |
| [`workflow-gate`](./skills/workflow-gate)                                       | Pick the right workflow or skill when route choice matters.                                                                                                             |
| [`goal-gate`](./skills/goal-gate)                                               | Decide whether a task needs a durable, verifiable Goal contract, then draft, start, or close it.                                                                        |
| **Git delivery**                                                                |                                                                                                                                                                         |
| [`commit`](./skills/commit)                                                     | Emoji Conventional Commit messages, or focused local commits.                                                                                                           |
| [`commit-push`](./skills/commit-push)                                           | Commit and push one inspected change set with verified remote delivery.                                                                                                 |
| [`branch-creator`](./skills/branch-creator)                                     | Create safe feature or hotfix branches with concise names.                                                                                                              |
| [`github-repo-launch`](./skills/github-repo-launch)                             | Take a personal GitHub repo public safely, add AI-install README prompts and metadata, or audit public repos for security gaps.                                         |
| **MCP and tool setup**                                                          |                                                                                                                                                                         |
| [`chrome-dev-mcp`](./skills/chrome-dev-mcp)                                     | Set up, recover, and prove a Chrome DevTools MCP connection across agent hosts.                                                                                         |
| [`figma-mcp`](./skills/figma-mcp)                                               | Install, authenticate, and verify the official Figma MCP server per host.                                                                                               |
| [`kimi-computer-use`](./skills/kimi-computer-use)                               | Install, register, or diagnose the Kimi Computer Use MCP.                                                                                                               |
| [`ardot-mcp`](./skills/ardot-mcp)                                               | Package Ardot MCP through UXC and complete its OAuth setup.                                                                                                             |
| [`grokbot-dispatch`](./skills/grokbot-dispatch)                                 | Send public-web research to a cloud Grok Bot by webhook and read the reply from the app's local cache; each request id sends once.                                      |
| [`uxc-facade`](./skills/uxc-facade)                                             | Package MCP, OpenAPI, GraphQL, gRPC, or JSON-RPC interfaces as a stable UXC CLI facade.                                                                                 |
| **Web and frontend**                                                            |                                                                                                                                                                         |
| [`web-performance-audit`](./skills/web-performance-audit)                       | Read-only, evidence-led runtime performance audit of a real web app.                                                                                                    |
| [`local-web-surface`](./skills/local-web-surface)                               | Build a persistent macOS local web surface on a stable `*.localhost` URL.                                                                                               |
| [`code-inspector-init`](./skills/code-inspector-init)                           | Set up click-to-source IDE navigation with code-inspector-plugin.                                                                                                       |
| [`lingui-workflow`](./skills/lingui-workflow)                                   | Day-to-day Lingui extract, check, compile, and catalog commands.                                                                                                        |
| **Repository setup and writing**                                                |                                                                                                                                                                         |
| [`agent-symlink-init`](./skills/agent-symlink-init)                             | Link `.claude/skills` to `.agents/skills` and `AGENTS.md` to `CLAUDE.md` (covering Codex and Antigravity `agy` natively).                                               |
| [`code-plugin-architecture`](./skills/code-plugin-architecture)                 | Design or review plugin registries and extension points.                                                                                                                |
| [`decision-first-technical-writing`](./skills/decision-first-technical-writing) | Write or review technical design docs that lead with decisions.                                                                                                         |
| [`weekly-report`](./skills/weekly-report)                                       | Weekly reports from Git history across one or more repositories.                                                                                                        |
| **Local environment**                                                           |                                                                                                                                                                         |
| [`agent-practice-audit`](./skills/agent-practice-audit)                         | Score your coding-agent usage from local session logs against verified official practices; local report with trends.                                                    |
| [`dev-environment-roi-audit`](./skills/dev-environment-roi-audit)               | Audit MCP servers, skills, and instruction files with real logs; keep, narrow, or remove by ROI.                                                                        |
| [`agent-skill-evaluation`](./skills/agent-skill-evaluation)                     | Trial agent skills before installing: run candidates on the same real task in a temp directory, score them, then keep, try or install.                                  |
| [`disk-tidy`](./skills/disk-tidy)                                               | Find what filled a developer Mac's disk, rank caches and app data by risk, and clean only what you approve.                                                             |
| [`file-tidy`](./skills/file-tidy)                                               | Sort Desktop, Downloads and home files into one numbered `~/Files` Root with verified, reversible moves.                                                                |
| [`worktree-flow`](./skills/worktree-flow)                                       | Open worktrees with a recorded base, check whether a branch has landed (squash-aware), sync Orca status, and safely remove finished worktrees and branches you confirm. |

## Recommended Third-Party Skills

These skills are maintained elsewhere and are not copied into this repository. Install them from their own repositories.

| Repository (license)                                                                   | Skill                           | What it is for                                                          | Install                                                                                                                  |
| -------------------------------------------------------------------------------------- | ------------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| [larksuite/cli](https://github.com/larksuite/cli) (MIT)                                | `lark-im`                       | Send and search Feishu/Lark messages and chats.                         | `npx skills add larksuite/cli --skill lark-im`                                                                           |
|                                                                                        | `lark-doc`                      | Read, create, and edit Feishu/Lark docs.                                | `npx skills add larksuite/cli --skill lark-doc`                                                                          |
|                                                                                        | `lark-shared`                   | Shared auth and conventions for the other `lark-*` skills.              | `npx skills add larksuite/cli --skill lark-shared`                                                                       |
|                                                                                        | `lark-base`                     | Work with Feishu/Lark Base tables and records.                          | `npx skills add larksuite/cli --skill lark-base`                                                                         |
|                                                                                        | `lark-contact`                  | Resolve people by name, email, or open_id.                              | `npx skills add larksuite/cli --skill lark-contact`                                                                      |
|                                                                                        | `lark-wiki`                     | Browse and manage Feishu/Lark wiki spaces.                              | `npx skills add larksuite/cli --skill lark-wiki`                                                                         |
| [mattpocock/skills](https://github.com/mattpocock/skills) (MIT)                        | `grilling`                      | Stress-test a plan by being questioned hard.                            | `npx skills add mattpocock/skills --skill grilling`                                                                      |
|                                                                                        | `domain-modeling`               | Sharpen domain terms, `CONTEXT.md`, and ADRs.                           | `npx skills add mattpocock/skills --skill domain-modeling`                                                               |
|                                                                                        | `codebase-design`               | Shared vocabulary for designing deep modules.                           | `npx skills add mattpocock/skills --skill codebase-design`                                                               |
|                                                                                        | `improve-codebase-architecture` | Find module-deepening opportunities and report them.                    | `npx skills add mattpocock/skills --skill improve-codebase-architecture`                                                 |
| [obra/superpowers](https://github.com/obra/superpowers) (MIT)                          | `systematic-debugging`          | Root-cause bugs before proposing fixes.                                 | `npx skills add obra/superpowers --skill systematic-debugging`                                                           |
|                                                                                        | `writing-plans`                 | Turn a spec into a step-by-step implementation plan.                    | `npx skills add obra/superpowers --skill writing-plans`                                                                  |
| [cursor/plugins](https://github.com/cursor/plugins) pstack (MIT)                       | `tdd`                           | Add a failing test only when asked or when a cheap test exists.         | `npx skills add https://github.com/cursor/plugins/tree/main/harness/pstack/claude-code/skills --skill tdd`               |
|                                                                                        | `technical-writing`             | Diátaxis structure, sentence rules, one-minute PR briefs.               | `npx skills add https://github.com/cursor/plugins/tree/main/harness/pstack/claude-code/skills --skill technical-writing` |
|                                                                                        | `blast-radius`                  | Find what a change breaks beyond the diff and prove it by running code. | `npx skills add https://github.com/cursor/plugins/tree/main/harness/pstack/claude-code/skills --skill blast-radius`      |
|                                                                                        | `correct`                       | Turn repeated agent mistakes into checks that fail on past errors.      | `npx skills add https://github.com/cursor/plugins/tree/main/harness/pstack/claude-code/skills --skill correct`           |
|                                                                                        | `why`                           | Explain a design from commits and PR history, not by guessing.          | `npx skills add https://github.com/cursor/plugins/tree/main/harness/pstack/claude-code/skills --skill why`               |
| [MrGeDiao/shuorenhua](https://github.com/MrGeDiao/shuorenhua) (MIT)                    | `shuorenhua`                    | Edit Chinese or English prose to remove AI-sounding phrasing.           | `npx skills add MrGeDiao/shuorenhua --skill shuorenhua`                                                                  |
| [citrolabs/ego-lite](https://github.com/citrolabs/ego-lite) (MIT)                      | `ego-browser`                   | Drive a logged-in browser for agent tasks and QA.                       | `npx skills add citrolabs/ego-lite --skill ego-browser`                                                                  |
| [vercel-labs/skills](https://github.com/vercel-labs/skills) (MIT)                      | `find-skills`                   | Discover and install skills from the open ecosystem.                    | `npx skills add vercel-labs/skills --skill find-skills`                                                                  |
| [anthropics/skills](https://github.com/anthropics/skills) (Apache-2.0, per skill)      | `skill-creator`                 | Create, test, and improve skills.                                       | `npx skills add anthropics/skills --skill skill-creator`                                                                 |
| [alibaba/open-code-review](https://github.com/alibaba/open-code-review) (Apache-2.0)   | `open-code-review-delegate`     | Let the host agent run the review while OCR selects files and rules.    | `npx skills add alibaba/open-code-review --skill open-code-review-delegate`                                              |
| [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser) (Apache-2.0) | `agent-browser`                 | Browser automation CLI for agents.                                      | `npx skills add vercel-labs/agent-browser --skill agent-browser`                                                         |

## How It Works

```mermaid
flowchart LR
  src["Private source<br/>(single copy of each skill)"] --> exp["Allowlist export<br/>+ privacy scan"]
  exp -->|"one fresh commit"| repo["adonis-skills<br/>skills/&lt;name&gt;/SKILL.md"]
  repo --> ci["CI: skills:validate,<br/>skills:index, gitleaks"]
  repo --> cc["Claude Code<br/>plugin marketplace"]
  repo --> npx["npx skills<br/>Codex, Cursor, Antigravity, others"]
  repo --> hm["Hermes<br/>skills tap"]
  repo --> web["Web catalog<br/>adonis-skills.vercel.app"]
```

- Some skills (`agent-dispatch`, `agent-skill-evaluation`, `dev-environment-roi-audit`; listed in `.export-manifest.json`) are exported from a private source. Machine- or company-specific details stay in `references/local-*.md` files that are never exported.
- Third-party skills are only linked, never vendored.
- Every skill is a directory `skills/<name>/` with a `SKILL.md` whose frontmatter `name` equals the directory name.

## For AI Agents

- Read [`AGENTS.md`](./AGENTS.md) for repository rules, commands, and skill authoring conventions.
- [`llms.txt`](./llms.txt) gives a short map of this repository.
- Install one skill: `npx skills add adonis0123/adonis-skills --skill <name>`; list them with `--list`.

## Related

- [Adonis0123/hermes-kit](https://github.com/Adonis0123/hermes-kit): Hermes plugins and Hermes-only skills.
- [Adonis0123/npm-release-guide](https://github.com/Adonis0123/npm-release-guide): `npm-publish-guide` and `npm-version-guide` skills plus a bilingual guide for publishing npm packages without getting stuck on two-factor prompts and for picking the next version. Install them from that repo; they are not copied here.

## Develop This Repository

This repository is a `pnpm + Turborepo + Next.js 16` monorepo. Goals:

- Make skills directly installable via `npx skills add`
- Provide a web UI that presents skill metadata and install commands
- Keep room for future evolution (more skills, optional npm publishing)

Layout:

```txt
.
├── .claude-plugin/marketplace.json   # Claude Code marketplace manifest
├── apps/web/                          # Next.js 16 web catalog
├── skills/<name>/SKILL.md             # public skills (indexed by the web app)
├── plugins/<name>/                    # hook plugins, each installable on its own
├── .agents/skills/                    # internal tooling skills (not indexed)
├── scripts/
│   ├── generate-skills-index.mjs      # skills index generation
│   └── validate-skills.mjs            # skills structure validation
├── turbo.json
├── pnpm-workspace.yaml
└── .github/workflows/                 # ci.yml, privacy-scan.yml
```

Local development:

```bash
pnpm install
pnpm skills:validate
pnpm skills:index
pnpm dev
```

Open `http://localhost:3000` in your browser.

If the repository owner changes:

1. Set `NEXT_PUBLIC_SKILLS_REPO=<new-owner>/adonis-skills` (for example in `.env.local`)
2. Restart `pnpm dev` (or redeploy) to apply the new value

### Command Cheatsheet (What Each Command Does)

The table below explains each script in `package.json`.

| Command                                          | Actual Execution                                                               | Meaning / When to Use                                                                                                                                                                                                                                                                                         |
| ------------------------------------------------ | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pnpm dev`                                       | `turbo run dev --filter=@adonis-skills/web`                                    | Starts web site development mode (`apps/web` only). Use for daily local UI debugging.                                                                                                                                                                                                                         |
| `pnpm build`                                     | `turbo run build`                                                              | Runs monorepo build tasks. Use before submitting changes when you want to ensure the repo builds.                                                                                                                                                                                                             |
| `pnpm lint`                                      | `turbo run lint`                                                               | Runs code style/lint checks. Use after TS/JS changes.                                                                                                                                                                                                                                                         |
| `pnpm typecheck`                                 | `turbo run typecheck`                                                          | Runs TypeScript type checks. Use after type/API changes.                                                                                                                                                                                                                                                      |
| `pnpm skills:new`                                | `node --experimental-strip-types ./scripts/create-skill.ts`                    | Interactive entrypoint to create a new skill. Automatically does: init -> quick validate -> full validate -> index refresh.                                                                                                                                                                                   |
| `pnpm skills:finalize -- <skill-path>`           | `node --experimental-strip-types ./scripts/finalize-skill.ts`                  | Standard finalize flow for an existing/copied skill under `skills/*`: `quick-validate` -> `validate` -> `index`. Supports relative and absolute paths.                                                                                                                                                        |
| `pnpm skills:finalize:new [-- --dry-run]`        | `node --experimental-strip-types ./scripts/finalize-new-skills.ts`             | Explicit prepare-and-stage mode: detects newly added skills only when `skills/<slug>/SKILL.md` is `A` or `??`, runs finalize per slug, then stages related files (`skills/<slug>` and changed skills indexes). If nothing new is found, it reports that state and exits without creating or staging anything. |
| `pnpm skills:init <skill-name> --path skills`    | `python3 ./.agents/skills/repo-skill-creator/scripts/init_skill.py`            | Initializes only skill directory/template content (manual mode). Use when you do not want the full automated flow.                                                                                                                                                                                            |
| `pnpm skills:quick-validate skills/<skill-name>` | `python3 ./.agents/skills/repo-skill-creator/scripts/quick_validate.py`        | Validates a single skill (especially frontmatter validity). Use as fast local check after editing one skill.                                                                                                                                                                                                  |
| `pnpm skills:openai-yaml <skill-dir>`            | `python3 ./.agents/skills/repo-skill-creator/scripts/generate_openai_yaml.py`  | Generates `agents/openai.yaml` for a skill (OpenAI skill interface metadata). Use when interface metadata is needed.                                                                                                                                                                                          |
| `pnpm skills:validate`                           | `turbo run skills:validate --filter=@adonis-skills/web`                        | Repository-wide skills validation. Required before commit/CI.                                                                                                                                                                                                                                                 |
| `pnpm skills:index`                              | `turbo run skills:index --filter=@adonis-skills/web`                           | Regenerates `apps/web/src/generated/skills-index-lite.json`, `skills-detail-index.json`, and `skills-catalog-layout.json`. Run after adding/updating skills so web data stays fresh.                                                                                                                          |
| `pnpm skills:install:local`                      | `node --experimental-strip-types ./scripts/install-local-skills.ts`            | Installs skills from `skills/` into local `.agents/skills` (supports interactive selection, `--all`, `--skill`). Use for local agent testing.                                                                                                                                                                 |
| `pnpm skills:test:local`                         | `node --experimental-strip-types ./scripts/install-local-skills.ts --sync-llm` | Installs locally into `.agents/skills` (read by Codex, Cursor, and Antigravity `agy`), then ensures `.claude/skills` points at `.agents/skills` for Claude Code too.                                                                                                                                          |

Notes:

- Default repository validation (no skill path): `skills:validate`
- Most common flow for new skills: `skills:new` -> `skills:validate` -> `skills:index`
- Most common manual flow: `skills:init` (or copy manually) -> `skills:finalize -- <skill-path>`

### New Skill Standard Flow (SOP)

Prepare-and-stage mode (use only when you already added/copied a skill under `skills/*` and want those new files staged):

```bash
pnpm skills:finalize:new
```

Dry-run preview:

```bash
pnpm skills:finalize:new -- --dry-run
```

Recommended quick path:

```bash
pnpm skills:new
```

By default it interactively collects `name`, `description`, optional resource directories, then runs:

1. Initialize skill directory (default path: `skills/`)
2. Single-skill quick validation (`skills:quick-validate`)
3. Repository-wide validation (`skills:validate`)
4. Index regeneration (`skills:index`)

Non-interactive creation example:

```bash
pnpm skills:new -- --name demo-skill --description "Used to demonstrate the new skill workflow" --resources scripts,references --non-interactive
```

Manual mode (initialize or copy first, then finalize):

```bash
pnpm skills:init <skill-name> --path skills --resources scripts,references
pnpm skills:finalize -- skills/<skill-name>
```

Finalize only (no re-initialization needed):

```bash
# Relative path
pnpm skills:finalize -- skills/code-inspector-init

# Absolute path (trailing / is handled automatically)
pnpm skills:finalize -- "$REPO_ROOT/skills/code-inspector-init/"

# Preview commands only; do not execute
pnpm skills:finalize -- --dry-run skills/code-inspector-init
```

### Local Interactive Install and Testing

This repository supports installing skills from `skills/` into `.agents/skills`. `.claude/skills` should be a symlink to `.agents/skills` for local Claude/Codex runtime testing.

```bash
# Default: enter interactive menu (select + checkbox)
pnpm skills:install:local

# Interactive install, then ensure the .claude/skills symlink
pnpm skills:test:local
```

Interactive menu flow:

1. Choose `Install selected skills` / `Install all skills` / `Exit`
2. If choosing selected install, go into multi-select list (space to check)
3. Confirm and execute install

Non-interactive mode is also supported:

```bash
# Install one skill (repeat --skill if needed)
pnpm skills:install:local -- --no-interactive --skill weekly-report

# Install all
pnpm skills:install:local -- --no-interactive --all

# Install then ensure the local runtime symlink
pnpm skills:test:local -- --no-interactive --skill weekly-report
```

Notes:

- Install command uses `npx skills add ./skills -a codex ...` under the hood, target directory is `.agents/skills` (natively discovered by Codex, Cursor, and Antigravity `agy`)
- `skills:test:local` runs the same install flow with `--sync-llm`, which verifies or creates `.claude/skills -> ../.agents/skills`

### CI

GitHub Actions runs:

- `pnpm install --frozen-lockfile`
- `pnpm skills:validate`
- `pnpm skills:index`, then `git diff --exit-code -- apps/web/src/generated`
- `pnpm brand:check`
- `pnpm design:check`
- `pnpm design:lint`
- `pnpm --filter @adonis-skills/web test`
- `pnpm test:scripts`
- `pnpm --filter @adonis-skills/web run i18n -- --compile --strict`
- `pnpm test:web-offline-font-build`
- `pnpm turbo run lint typecheck build --filter=@adonis-skills/web`
- `plugins` job: `claude plugin validate --strict` on the marketplace and each `plugins/*` (the missing-`version` warning is allowed, because plugins leave `version` out so installs follow each commit), then every `plugins/*/tests/*.test.zsh`

What each step validates:

- `install`: lockfile-consistent dependency install
- `skills:validate`: frontmatter/schema validity for `skills/*`
- `skills:index`: regenerates `apps/web/src/generated/skills-index-lite.json`, `skills-detail-index.json`, and `skills-catalog-layout.json`; the step after it fails when the committed index is stale
- `brand:check`: the generated brand CSS still matches the `adonis-brand` snapshot (writes nothing)
- `design:check`: `apps/web/src` uses semantic color roles only
- `design:lint`: lints the root `DESIGN.md`
- `@adonis-skills/web test`: the site's unit tests
- `test:scripts`: the repository script tests listed in `package.json` (`scripts/__tests__/`); tests shipped inside individual skills are not run
- `Prepare i18n Catalogs`: compiles `src/locales/**/*.po` into `*.mjs` and regenerates `src/i18n/catalog-manifest.ts`
- `test:web-offline-font-build`: the production build does not need Google Fonts
- `lint/typecheck/build`: code quality, TS correctness, and production buildability

Why the i18n step is required:

- compiled Lingui catalogs (`src/locales/**/*.mjs`) are intentionally ignored by git.
- `src/i18n/catalog-manifest.ts` imports those `.mjs` files.
- without pre-compiling catalogs in CI, `typecheck` can fail with `TS2307` ("Cannot find module .../src/locales/.../\*.mjs").

Common failure categories:

- dependency/install issue (`pnpm install`)
- skills validation failure (`pnpm skills:validate`)
- i18n compile/translation strict check failure (`Prepare i18n Catalogs`)
- TypeScript module/type errors (`typecheck`)

Troubleshooting rule:

- if you see `TS2307` paths pointing to `src/locales/**/*.mjs`, run `pnpm --filter @adonis-skills/web run i18n -- --compile` first, then rerun typecheck.

Failures block merge to keep the main branch deployable.

A separate `privacy-scan` workflow runs gitleaks with [`.gitleaks.toml`](./.gitleaks.toml) (default secret rules plus generic local-path, hostname, and loopback-port rules) on every push and pull request.

### Vercel Deployment (Automatic)

Recommended Vercel settings for this repository:

- Install Command: `pnpm install --frozen-lockfile`
- Build Command: `pnpm turbo run build --filter=@adonis-skills/web`
- Output: default Next.js output (no manual override)

After main branch updates, Vercel deploys automatically. If a bad release appears, revert to the previous green commit on GitHub.

### Future Plan

V1 supports GitHub installation flow only. Later we can add npm publishing (including GitHub Action release and rollback strategy).

## License

[MIT](./LICENSE). Third-party skills listed above keep their own licenses.
