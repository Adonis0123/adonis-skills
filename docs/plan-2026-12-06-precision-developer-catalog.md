# Precision Developer Catalog Redesign Plan (`apps/web`)

- Date: 2026-12-06
- Direction: Direction A — Precision Developer Catalog (`Linear × Vercel × Raycast`)

## Background

The owner and `ui support` retired both the rubber-hose cartoon aesthetic and the ReactDrops soap-bubble layer, syncing the updated `DESIGN.md`, `apps/web/src/styles/brand-tokens.css`, and `apps/web/src/styles/theme-roles.css` (`neutral` Radix Slate + `teal` accent).

## Goals

1. Remove handwritten/brush fonts (`@fontsource/kalam`, `@fontsource/ma-shan-zheng`), SVG wobble filters (`<InkFilters />`, `#ink-wobble*`), legacy `--ink`/`--wash`/`--mustard`/`--tomato`/`--dusty` roles, paper grain, and cartoon illustrations from `apps/web/src/**`.
2. Ship a fast, crisp 1px-hairline catalog across Home, `/skills`, `/skills/[slug]`, `/plugins`, `/plugins/[slug]`, `⌘K` Command Palette, Quick Peek drawer, and batch install bar using only `theme-roles.css` semantic tokens and unified 16px Lucide stroke icons.
3. Ensure WCAG AA contrast `>= 4.5:1` across light and dark themes (using `--primary-hover` / `--primary-active` for solid teal buttons with white text), strict 4px spacing grid, weight ceiling `600`, global `tabular-nums`, zero negative tracking on small text (`<= 16px`), zero card hover bounce/scale, and zero nested boxes.
4. Keep `1440×900` first viewport dense: `56px` sticky header, `<= 160px` two-column hero install workbench, catalog search toolbar, scenario filter bar, and the first 6+ skill rows visible above the fold.

## Scope

- `apps/web/src/styles/{shadcn-theme,custom,effects-hover,effects-rows,effects-layout,effects-plugins,effects-copy,effects-detail}.css`
- `apps/web/src/config/{group-icons,site-layout}.ts`
- `apps/web/src/app/{icon.svg,[lang]/layout.tsx,[lang]/page.tsx,[lang]/not-found.tsx,[lang]/skills/[slug]/page.tsx,[lang]/plugins/page.tsx,[lang]/plugins/[slug]/page.tsx}`
- `apps/web/src/lib/{og-card.tsx,og-palette.test.ts,skill-markdown.tsx}`
- `apps/web/src/components/**`
- `docs/web-ui-clay-contract.md`

## Risks & Mitigations

- **Primary teal contrast**: `--primary` (`#0e8c88`) vs `#ffffff` is `4.10:1` (`< 4.5:1`), whereas `--primary-hover` (`#007d79`) is `4.99:1` and `--primary-active` (`#006e6b`) is `6.10:1`. All white-on-teal solid buttons and the geometric `NS` mark rest on `--primary-hover` and deepen to `--primary-active`.
- **Lingui `--strict`**: Preserve existing `<Trans id="...">` and `t({ id: "..." })` IDs whenever possible, removing only UI `·` mid-dot separators from JSX strings rather than modifying `.po` catalogs unless needed.
- **OG image palette test**: `og-palette.test.ts` checked the retired `ink` role; update both `og-card.tsx` and `og-palette.test.ts` to use `border` and self-hosted `@fontsource/ibm-plex-mono`.

## Acceptance Criteria

- `pnpm design:check` exits `0` (`0` violations)
- `pnpm design:lint` reports `0` errors
- `pnpm --filter @adonis-skills/web test` passes all test suites
- `pnpm --filter @adonis-skills/web lint` passes with `0` errors/warnings
- `pnpm --filter @adonis-skills/web build` compiles static pages + Lingui `--strict` cleanly
- Live `ego-browser` audit across light/dark and `1440×900`, `900×800`, `390×844` confirms `overflowX === 0`, `56px` header, `<= 160px` hero, `>= 4.5:1` contrast, zero cartoon `<img>` renders, and working interactive controls.
