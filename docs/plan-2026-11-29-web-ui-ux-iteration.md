# Nika Skills Web UI/UX Iteration

## Background

Visual inspection of `apps/web` across desktop (`1440x900`), mobile (`390x844`), light/dark modes, and Chinese/English locales surfaced key UX friction points:

1. **Below-the-fold scroll ghosting**: In `FilterTransitionItem`, combining `initial={entranceHidden}` (`opacity: 0`) with `whileInView` and stagger delays left rows 19–35 semi-transparent after rapid scrolling.
2. **Host fragmentation & non-runnable placeholders**: Choosing `Claude Code` or `Hermes` in one install panel did not update commands in the Hero, catalog rows, featured cards, or detail pages; the home bottom install panel rendered `--skill <slug>` as a literal placeholder; detail sidebars truncated `--skill <slug>` in a horizontally scrolling box.
3. **2-step discovery & 0-batch workflow**: Finding skills from any page required either focusing a small header input or navigating to `/skills`; previewing a skill's use cases required leaving the list; users could not tick multiple skills to copy one combined install command.
4. **Navigation & switcher friction**: Desktop nav did not highlight the active route; language switching took 2 clicks via a dropdown for just 2 locales; home scenario chips hid 2–3 groups behind a scroll mask on desktop; detail pages lacked code-block copy buttons, mobile TOC, and related skills.

## Goals

- Keep the Nika Skills rubber-hose storybook identity (`DESIGN.md` + `docs/web-ui-clay-contract.md`) and compact density contract while upgrading usability 100x.
- Eliminate the scroll ghosting bug and the `legacy-scan` `.sort()` finding.
- Introduce a reactive site-wide `CatalogWorkbenchProvider` synchronizing active Host (`skills CLI`, `Claude Code`, `Hermes`), global `-g` flag, multi-skill batch selection, `⌘K` Command Palette, and Quick-Peek side drawer.
- Eliminate broken `<slug>` placeholders and truncated sidebar commands across desktop and `390px` mobile.

## Scope

- **In scope**:
  - `apps/web/src/components/motion/filter-transition.tsx`, `apps/web/src/lib/skills.ts`
  - `apps/web/src/config/hosts.ts`, `apps/web/src/lib/skill-install.ts` (+ unit tests)
  - `apps/web/src/components/providers/catalog-workbench-provider.tsx`
  - Layout chrome (`header-nav.tsx`, `locale-switcher.tsx`, `header-search.tsx`, `site-header.tsx`, `site-shell.tsx`)
  - Global overlays (`command-palette.tsx`, `skill-quick-peek.tsx`, `skill-install-tray.tsx`)
  - Home, `/skills`, `/skills/[slug]`, and `/plugins` components & styles
  - Lingui `.po` / `.mjs` translations (`zh` and `en`)
- **Out of scope**:
  - Generated brand token files (`DESIGN.md`, `brand-tokens.css`, `theme-roles.css`, `apps/web/src/styles/brand/*`)
  - Public skill catalog YAML (`apps/web/content/skill-catalog.yaml`) and illustrations

## Proposed Solution

- **Unified Install Engine (`lib/skill-install.ts`)**: Generates host-aware single, batch (`--skill a b` verified on `skills` CLI v1.9.0), all-repo, `-g` global, and "Ask your AI" install commands and prompts.
- **Shared Workbench Context (`catalog-workbench-provider.tsx`)**: Persists Host and `-g` preference plus multi-skill batch picks via `ahooks` `useLocalStorageState` with `useSyncExternalStore` SSR hydration guards.
- **Global `⌘K` Command Palette (`command-palette.tsx`)**: Radix Dialog modal supporting bilingual skill/plugin/scenario search, keyboard navigation, direct copy, batch picking, and Quick Peek.
- **Quick-Peek Drawer & Floating Batch Tray (`skill-quick-peek.tsx`, `skill-install-tray.tsx`)**: Instant right-side preview with prev/next stepping and a compact bottom install bar when 1+ skills are ticked.
- **Detail & Plugins Ergonomics**: Wrapped command blocks in sidebars, copy buttons on Markdown code blocks, collapsible mobile TOC, back-to-top link, related sibling skills, and 1-click "Select all" in the empty `/plugins` command card.

## Risks

- **Design token gate (`pnpm design:check`)**: Any literal hex, `rgb()`, `color-mix()`, Tailwind palette color, or `/NN` opacity utility fails CI. Mitigation: strictly use semantic CSS tokens and run `pnpm design:check`.
- **Wavering ink + `overflow-*` clipping (`docs/web-ui-clay-contract.md`)**: Putting `overflow-hidden` or `overflow-x-auto` directly on `.ink-box` disables the `::before` SVG filter. Mitigation: always place overflow clipping on inner wrappers.
- **Hydration mismatch from `useLocalStorageState`**: Mitigated via `useSyncExternalStore(noopSubscribe, () => true, () => false)` before applying persisted client values.

## Acceptance Criteria

- [ ] `pnpm brand:check`, `pnpm design:check`, `pnpm design:lint` pass with 0 violations.
- [ ] `pnpm --filter @adonis-skills/web run i18n:check` passes with 0 missing translations.
- [ ] `pnpm --filter @adonis-skills/web test`, `pnpm test:scripts`, `pnpm lint`, `pnpm typecheck`, and `pnpm build` pass.
- [ ] `npx modern-web-guidance@latest legacy-scan apps/web/src --json` reports 0 findings.
- [ ] Visual before/after inspection via `ego-browser` confirms crisp rows 1–35 on scroll, zero horizontal overflow at `1440x900` and `390x844`, dark/light fidelity, and full interactive workflows (`⌘K`, host sync, Quick Peek, Batch Tray, detail copy & TOC, plugins select-all).
