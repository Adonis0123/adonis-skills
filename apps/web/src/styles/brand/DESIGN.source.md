---
version: alpha
name: adonis-skills
description: Ultra-clean, simple, practical light-first catalog for coding-agent skills and hook plugins. Pure bright white canvas with zero colored background fog, compact single-line host-aware CLI install header in the brand teal accent, direct searchable & filterable 34-skill list and 5-hook strip (zero fake terminal demos, zero 2-letter monogram filler squares, zero nested scroll boxes), and pure-CSS translucent white frosted glass reserved strictly for floating overlays (sticky pill header, slide-over Quick-Peek drawer, ⌘K command palette, and Dynamic Island batch dock), with a clean dark-mode toggle.
# colors: injected by adonis-skills `pnpm brand:sync` from design-system/tokens.json (theme picked by
#   projects/skills/theme.json designSystem.accent). Light roles keep their name; dark roles get a `-dark` suffix. Never write hex here.
typography:
  display:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 32px
    fontWeight: 600
    lineHeight: 1.22
    letterSpacing: -0.025em
  h2:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 22px
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: -0.02em
  h3:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: 0
  card-title:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 15px
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: 0
  body-lg:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.6
  body:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.6
  body-sm:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  button:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1
  mono:
    fontFamily: IBM Plex Mono, ui-monospace, SFMono-Regular, Menlo, monospace
    fontSize: 12.5px
    fontWeight: 400
    lineHeight: 1.55
  wordmark:
    fontFamily: -apple-system, BlinkMacSystemFont, Inter, Noto Sans SC, sans-serif
    fontSize: 15px
    fontWeight: 600
    lineHeight: 1
    letterSpacing: -0.015em
rounded:
  xs: 4px
  sm: 6px
  md: 8px
  lg: 10px
  xl: 12px
  full: 9999px
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 20px
  2xl: 24px
  gutter-mobile: 16px
  gutter-desktop: 24px
  content-max: 1200px
  section-mobile: 24px
  section-desktop: 32px
  card-gap: 12px
  card-padding: 16px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    height: 36px
    padding: 0 16px
  button-secondary:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    height: 36px
    padding: 0 14px
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.card-foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: 16px
  command-box:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.foreground}"
    typography: "{typography.mono}"
    rounded: "{rounded.md}"
    padding: 12px 16px
  search-bar:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: 36px
    padding: 0 12px
  badge:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.muted-foreground}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.xs}"
    padding: 2px 8px
  badge-accent:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-foreground}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.xs}"
    padding: 2px 8px
---

# adonis-skills Design System

## Overview

**Simple & Practical Pure-White + Teal Workbench**（简单实用 · 纯净白底 × 品牌青绿，Dub × Mintlify 路线）.

`adonis-skills` puts utility first on a clean, glare-free pure-white light canvas (`defaultTheme="light"`, with a matching dark mode toggle) paired exclusively with the `adonis-brand` `teal` accent (`#0E8C88` / `#2BA5A0`).

- **Pure white top canvas, zero colored background fog**: Top hero sits on pure bright neutral (`--card` / `#FFFFFF` feel) with ultra-faint architectural grid lines fading cleanly to white—zero cyan/mint smog blobs and zero colored card hover stains.
- **Simple, focused 2-part homepage (radical subtraction)**:
  1. **Compact Centered Hero**: 1-line crisp headline, 1-line subtitle, compact 4-host switcher (`Claude Code / Codex / Cursor / Antigravity`), and single-line CLI install bar with the solid `teal` Copy button—no decorative eyebrow pill, no redundant preset buttons.
  2. **Direct Natural-Scroll Skills & Hooks Directory**: Clean search + single non-truncated scenario filter strip → flat crisp white 34-skill list (leading directly with Title + mono slug—zero `CD/AD/WF` monogram squares, zero nested scroll box) with Quick-Peek drawer, `+ Add to stack`, and 1-click Copy → compact 5-item Hook Plugins list right below. Zero fake terminal animations or toy simulators.
- **Strict component & geometry consistency across every route and overlay (NO glass-on-glass puffy buttons)**:
  - **100% of segmented switchers** (Hero 4-host switcher, `⌘K` filter & host tabs, `/skills` List/Grid toggle, `/skills/[slug]` & `/plugins` install tabs, `/plugins` category tabs, and expanded Dynamic Island host tabs) use `liquidglass.onemorethink.dev` `GlassTabs` / `GlassLens` keyed by `useThemeRevision()`—crisp flat pill at rest, genuine refractive liquid-glass lens in motion.
  - **NEVER use WebGL2 `GlassButton` / `GlassButtonGroup` inside white surfaces or inside the frosted header** (they render puffy 3D beveled gray pillow shadows at rest and cause blinding fluorescent neon-cyan over-saturation on click). All header controls (`Stack N`, `Search ⌘K`, `Locale | Theme`), Quick-Peek `< | >`, and primary copy CTAs (`Copy`, `Copy command`) use crisp flat `rounded-full` CSS pills (clean `1px` `--border` or eye-comfort deep solid brand `teal` `#007d79` → `#006e6b` `6.10:1` contrast, `box-shadow: none`, `inline-grid` width lock for `0px` jump) paired with inward `:active { transform: scale(0.96) }` feedback.
  - **100% of secondary action pills** across Home, `/skills`, `/plugins`, `⌘K`, Quick-Peek, and Detail use uniform `rounded-full` capsules—never mixing `7px` or `10px` square buttons next to `rounded-full` pills.
  - **Clean 360° orbiting hover motion at calm speed (zero box-in-box)**: Flat hairline skill rows use a subtle neutral surface lift + transparent-track `offset-path: border-box` 360° orbiting cool teal-to-sky comet (`7.5s linear infinite`, zero static inner box, `0px` row-height delta), paired with calm `8.5s` on the Hero CLI bar and `6.0s` on `/skills` & Hook cards (`~170–280 px/s` visual velocity so motion never distracts from reading).

## Colors

All colors come exclusively from `adonis-brand` (`design-system/tokens.json`, accent `teal`) via semantic CSS variables in `apps/web/src/styles/theme-roles.css`. Components and page CSS must never write raw `#hex`, `rgb()`, `color-mix()`, opacity modifiers, or Tailwind palette classes.

| Semantic Role | CSS Token | Purpose |
| --- | --- | --- |
| Page Canvas | `--background` | Top-level neutral canvas (light `#F9F9FB`, dark `#111113`) |
| Card Surface | `--card` | Skill rows container, cards, install box, header, popovers |
| Quiet Surface | `--muted` | Command wells, inactive pills, keycaps, section headers |
| Primary Text | `--foreground` | Headings, skill names, body copy (`≥ 13:1` contrast) |
| Secondary Text | `--muted-foreground` | Descriptions, metadata, counts, slugs (`≥ 4.5:1` contrast) |
| Hairline Border | `--border` | 1px card frames, row dividers, section rules |
| Strong Border | `--border-strong` | Interactive controls, hover borders, focused surfaces |
| Primary Accent | `--primary` / `--primary-foreground` | Copy install action, selected checkmarks, brand mark |
| Soft Accent | `--accent` / `--accent-foreground` | Active scenario chip, active nav item, selected row tint |
| Focus Ring | `--ring` / `--ring-halo` | Visible 2px `:focus-visible` keyboard outline on every control |

## Typography

- **Interface sans**: System geometric sans paired with self-hosted `@fontsource-variable/noto-sans-sc` (`-apple-system, BlinkMacSystemFont, "Noto Sans SC Variable", sans-serif`). No handwritten (`Kalam`) or brush (`Ma Shan Zheng`) fonts.
- **Monospace**: Self-hosted `@fontsource/ibm-plex-mono` for slugs, CLI commands, keycaps, and index numbers.
- **Weights & numerals**: Ceiling weight `600` (no heavy `700–900` shouty headings). Global `font-variant-numeric: tabular-nums` aligns skill indexes, counts, and metadata cleanly.
- **Tracking**: Tight negative tracking (`-0.02em` to `-0.025em`) applies only to `22px–32px` page headings; card titles (`15px–16px`) and body copy stay at `0` tracking for crisp Chinese and Latin readability.

## Layout

- **Centered container**: `max-width: 1200px`, horizontal padding `24px` desktop / `16px` mobile, `html, body { overflow-x: clip; }`.
- **Strict tight-spacing ceiling (no oversized margins/paddings)**: Never stack double vertical padding between adjacent sections (`pb-16` + `pt-12`). Keep Header → Hero `≤ 24px` (`pt-5`/`pt-6`), Hero bottom → Directory top `≤ 28px`, total Hero height `≤ 210px` on desktop (so `≥ 5` skill rows sit visibly above the fold at `1440×900`), and section padding strictly within `16px–24px` (`py-4`–`py-6`). Align Header, Directory, Hook Plugins, and Footer to the exact same `max-w-[1200px]` (`px-6` desktop / `px-4` mobile) with zero outer double-bezel wrapper padding.
- **Home vertical rhythm (Radical Simplicity — Pure-White + Teal)**:
  1. Sticky floating translucent white glass capsule header (`52px`, `rounded-full`, brand mark + nav + live `清单 N` badge + `⌘K` + locale + theme toggle).
  2. Compact centered Hero on pure white (`--card`, zero eyebrow badge, zero preset button wall, zero colored ambient fog): 1-line headline, 1-line subtitle, compact 4-host switcher, single-line CLI install box with solid `teal` Copy button.
  3. Direct natural-scroll Skills directory inside a calm recessed section (`--muted` band framing a crisp white bordered panel, NO inner fixed-height scroll container, NO fake terminal/Hook simulator tabs): Row 1 = clean search input + count/link; Row 2 = wrapping or full-width non-truncated scenario filter pills; Body = crisp white 2-line skill rows (Title + mono slug + concise summary on left; `+ 加入清单` + `复制` on right; zero `CD/AD/WF` letter squares).
  4. Compact 5-item Hook Plugins section + quiet single-row footer (`Adonis @Adonis0123`) + sticky frosted Dynamic Island batch dock (shown only when 1+ skills are selected).
- **`/skills` dedicated workbench rhythm**: Clean pure-white header with search pill + ONE scenario filter rail on left (`188px`, zero duplicate top tag-chip wall!) + right crisp white bordered 34-skill list/card browser with host selector, view toggle, sort dropdown, Quick-Peek drawer, and batch selection synced with the Dynamic Island dock.
- **Detail & `/plugins` vertical rhythm**: Breadcrumb + back link (zero `01` decorative prefix) → clean pure-white header block → two-column desktop split (`minmax(0, 1fr) 300px`: `65–75ch` Markdown reading column on left, sticky white bordered install panel with high-contrast light/dark active tabs + TOC on right).
- **Responsive breakpoints**: `960px` collapses Detail into single column; `760px` stacks Hero & stage tabs cleanly (`minmax(0, 1fr)`, zero overflow); `600px` tightens gutter to `16px`, collapses nav into frosted mobile menu, and wraps Dynamic Island dock cleanly.

## Elevation & Depth

Hierarchy relies on **tonal surface steps and 1px hairline borders**, never heavy drop shadows or bottom highlight bars:

1. **Level 0 — Canvas (`--background`)**: Page backdrop.
2. **Level 1 — Quiet Well (`--muted`)**: Command boxes, keycaps, group headers.
3. **Level 2 — Surface (`--card`)**: Catalog containers, cards, sticky header, install panel.
4. **Level 3 — Floating Overlay (`--popover`)**: Command palette (`⌘K`), dropdown menus, quick-peek drawer, and floating batch install bar (soft neutral shadow only, zero hard `0 1px 0` lines).

## Shapes

Clean concentric radii across every surface (no distorted hand-drawn ellipses):

- **Cards & Containers**: `10px` (`--radius-lg`) for grouped lists, cards, command palette, and drawers.
- **Controls & Inputs**: `8px` (`--radius-md`) for buttons, search inputs, command wells, and filter chips.
- **Tags, Keycaps & Badges**: `4px–6px` (`--radius-xs` / `--radius-sm`).
- **Checkboxes / Dots**: `4px` for checkboxes, `9999px` only for true status dots.

## Motion

- **Unified Physical Motion System (`motion/react` v12 `LazyMotion` `domMax` + `<MotionConfig reducedMotion="user">`)**:
  - Fast, crisp, interruptible springs (`stiffness: 420–460, damping: 32–36, mass: 0.8`) and clean curves (`cubic-bezier(0.22, 1, 0.36, 1)` enter `160–240ms`, `cubic-bezier(0.4, 0, 1, 1)` exit `130–200ms`, `:active { transform: scale(0.96) }`); never `transition: all`, never sluggish bounce.
  - **Every stateful reveal/dismiss is bidirectional (enter AND exit)**: Dynamic Island `0 ↔ 1` appear/dismiss, collapsed ↔ expanded height/radius/chevron-rotate morph, `+N` chip list expand/collapse, chip add/remove (`popLayout`), Quick-Peek Drawer slide in/out + directional prev/next paging, `⌘K` enter/exit (`opacity + translateY`, never scaling `GlassTabs` ancestors), top-centered Toast drop-in/exit, Sort dropdown open/close, Mobile menu open/close, and controlled accordions (`MobileTocNav`, `ManageDisclosure` via `grid-template-rows: 0fr ↔ 1fr`, never raw snapping `<details>`).
  - **Page choreography & sliding indicators**: Lightweight above-the-fold `.section-reveal` stagger (`0/35/70/105/140ms`), below-the-fold `whileInView` (`once: true`) subtle fades (`y: 10px → 0`), sliding `layoutId` active pill on `/skills` sidebar & smooth sliding active bar on Detail TOC, smooth height transition when switching install host tabs (including `Ask AI`), `IconSwap` on copy/stack/theme/locale toggles, and `document.startViewTransition` cross-fade on theme/locale changes (graceful fallback).
- **Calm 360° Cool Teal-to-Sky Orbiting Comet (zero interior background stain, zero yellow/orange)**:
  - Hero CLI bar carries a calm `2px` 360° orbiting teal-to-sky comet (`offset-path: border-box`, `8.5s linear infinite`) built strictly from cool semantic tokens (`--primary`, `--chart-1`, `--chart-2`; never `--chart-4` yellow or `--chart-5` orange; dark mode head softened to `#89c7c3`).
  - Skill rows reveal a transparent-track `2px` 360° orbiting comet on hover (`7.5s linear infinite`, `border: 0`, `mask-composite: exclude`, pure white/neutral interior untouched, zero static box-in-box) + `3px` title nudge with `0px` row-height change, gated behind `@media (hover: hover) and (pointer: fine)`.
  - `/skills` cards and Hook plugin cards run the same 360° orbiting comet on hover at `6.0s linear infinite` so perimeter linear velocity stays calm (`~170–280 px/s`) across all container widths; Copy icons morph smoothly into a drawn checkmark without shifting width.
- **Dynamic Island batch dock**: Hidden until at least 1 skill is selected; enters/exits cleanly as a compact frosted pill dock (`25px` radius) and smoothly morphs height/radius (`24px` desktop / `20px` mobile) when expanded without obscuring initial Hero content or overlapping the footer (`TrayBottomPad`).
- **Reduced motion**: Every orbiting comet (`offset-path`), `motion/react` spring/transition (`MotionConfig reducedMotion="user"`), `GlassTabs` lens, `startViewTransition`, and CSS transform collapses cleanly under `@media (prefers-reduced-motion: reduce)`.

## Components

- **Brand Mark (`SiteBrand`)**: Crisp 24×24 geometric terminal-block mark (`--primary-hover` fill + `--primary-foreground` glyph, synced with `icon.svg`, `favicon.ico`, `apple-icon.png`, and OG cards) paired with `adonis-skills` in `15px / 600` sans.
- **Header (`SiteHeader`)**: Borderless 68px sticky bar bleeding into the top atmosphere glow (with clean frosted separation on scroll), featuring `adonis-skills` mark + wordmark on left, centered floating `rounded-full` glass nav island (`Skills`, `Plugins`, `Install`, `GitHub ↗`), and matched `32px`/`36px` `rounded-full` glass pill controls (`⌘K` search pill + `Locale | Theme` `GlassButtonGroup`, zero `rounded-[8px]` overrides and zero extra CSS `border`).
- **Hero Install (`HomeHeroInstall`)**: Centered concentric `24px`-radius Liquid Glass install dock (`max-width: 720px`) below the centered display headline. Top row holds `GlassTabs` (`skills CLI / Claude Code / Hermes`) + matched `-g` pill toggle; bottom concentric command well (`rounded-[18px]`) displays the full untruncated monospace command with a tinted teal `rounded-full` `GlassButton` copy action.
- **Catalog Controls & Overlays**: Every glass control uses pure CSS `.glass-pill` / `.glass-group` (`rounded-full`, `backdrop-filter: blur(18px) saturate(160%)`, `--glass-surface` + `--glass-ring`, primary CTA uses `bg-primary-hover text-primary-foreground` + `--glass-tinted-ring`), strictly ONE height per row (`32px` in header, `40px` in catalog toolbar), and ZERO extra `border border-border` or WebGL2 canvases (`canvasCount === 0`). Scenario filter uses a clean underline tab strip (no bordered chip wall). Radix Dialog powers `⌘K`, mobile menu, and Quick Peek with luminous frosted glass surfaces; a lightweight pure-CSS toast provides copy feedback.
- **Skill Row (`SkillRow`)**: Breathing 2-line plain hairline row inside a `20px`-radius plain `--card` surface (`checkbox · Title + mono slug + quiet category / copy pill · second line full-width concise summary without awkward Chinese orphan wraps`). Zero decorative `01/02` prefixes, zero cramped single-line tag walls, zero per-row canvas.
- **Skill Card (`SkillCard`)**: Clean `20px`-radius 1px bordered plain card for card-view mode with title, slug, 2-line summary, quiet category label, and bottom copy/peek pill actions.
- **Detail Install & TOC**: Quiet `20px`-radius 1px bordered sidebar panels with clean pill/segmented host tabs (active tab text always high-contrast `text-foreground`), pill copy button, and clean optical-glass pill batch button—no decorative `01` breadcrumb numbers, no boxy badge walls.

## Do's and Don'ts

- **Do** consume only design-system semantic roles (`--background`, `--card`, `--foreground`, `--muted-foreground`, `--border`, `--primary`, `--accent`, `--ring`, and the `--glass-*` tokens in `shadcn-theme.css`) across all of `apps/web/src/**`.
- **Do** follow "Optical glass on controls, plain panels": luminous pearl-white glass pills in light mode and obsidian glass pills in dark mode, with zero WebGL2 canvas or muddy gray shadows.
- **Do** keep `1440×900` first viewport showing the Hero install dock, catalog toolbar, scenario bar, and first breathing skill rows, with `canvasCount === 0`.
- **Do** use unified 16px Lucide stroke icons (`icon-[lucide--*]`) and `tabular-nums`.
- **Do** verify every change in a real browser across light + dark modes and `1440 / 900 / 390` viewports.
- **Don't** create oversized vertical or horizontal margins (`> 32px` empty gaps between Header, Hero, and Directory, or outer gray double-bezel wrappers around cards).
- **Don't** add decorative 2-letter monogram squares (`CD`, `AD`, `WF`, etc.) or `01/02` index numbers beside skill rows—every row leads directly with the title and monospace slug.
- **Don't** add WebGL2 glass shaders, beta UI SDKs, cartoon illustrations, SVG wobble filters, brush/handwritten fonts, or glowing neon chrome.
- **Don't** write hex, `rgb()`, `color-mix()` (outside `shadcn-theme.css` shadow/glass tint formulas), or Tailwind color palette classes in `apps/web/src/**`.
- **Don't** add hard bottom shadow lines (`0 1px 0 ...`) or hover animations that shift row height.
