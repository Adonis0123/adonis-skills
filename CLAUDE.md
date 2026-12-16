# Repository Instructions

- Respond in Chinese unless requested otherwise; use English for code, file names, commands, and commit messages.
- An explicit `commit-push` invocation authorizes committing the selected change set and pushing to the configured upstream, including `main`; inspect branch, upstream, staged diff, and checks first, and never force-push.
- Public skills live in `skills/<slug>/SKILL.md` with Visitor-facing bilingual entries in `apps/web/content/skill-catalog.yaml` (natural Chinese `displayName`; change `featured` only when asked; do not directly edit skills managed in `.export-manifest.json`). Validate and index with `pnpm skills:validate && pnpm skills:index`.
- Web app lives in `apps/web/` (visual spec in `DESIGN.md`; dense catalog layout, verify UI changes with a screenshot at `http://localhost:3000`); verify with `pnpm design:check && pnpm --filter @adonis-skills/web lint && pnpm --filter @adonis-skills/web test && pnpm --filter @adonis-skills/web build` and `pnpm test:scripts`.
