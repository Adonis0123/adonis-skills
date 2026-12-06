---
version: alpha
name: Nika Skills
description: Precision developer catalog for coding-agent skills and plugins (Linear × Vercel × Raycast aesthetic). Cool neutral Radix Slate canvas, crisp 1px hairline borders, strict 4px spacing grid, single teal accent, modern sans + IBM Plex Mono typography, geometric brand mark, and zero cartoon illustrations or glass bloat.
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

# Nika Skills Design System

## Overview

**Precision Developer Catalog**（精密开发工具目录，Linear × Vercel × Raycast 路线）.

Nika Skills is a dense, fast, scan-first catalog where engineers browse, filter, inspect, and copy install commands for coding-agent skills and plugins across Claude Code, Codex, Cursor, Antigravity, and Hermes Agent.

- **Quiet chrome, content first**: 90%+ cool neutral surfaces (`neutral` Radix Slate scale) paired with a single disciplined `teal` accent for primary actions, active filters, and selection highlights.
- **Catalog density**: At `1440×900`, the compact hero install bar, search toolbar, scenario filter strip, and the first skill rows all sit comfortably inside the first viewport. Section spacing stays within `24px–32px`, and rows never change height on hover.
- **No illustration or ornament bloat**: Replaces cartoon character illustrations, hand-drawn wobble filters, brush fonts, and WebGL bubble chrome with a crisp geometric `NS` mark, unified 16px Lucide stroke icons, and 1px hairline structure.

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
- **Strict 4px spacing grid**: All margins, paddings, and gaps use multiples of `4px` (`4, 8, 12, 16, 20, 24, 32`).
- **Home vertical rhythm**: Compact sticky 56px header → tight two-column Hero (`≤ 160px` tall: headline + one-line value on left, tabbed CLI install box on right) → unified Skills Catalog (search toolbar + scenario chips + hairline grouped list/card views) → compact Plugins & Host Install reference → quiet single-row footer.
- **Detail vertical rhythm**: Breadcrumb + back link → clean header block (title, slug, summary, tags, quick actions) → two-column desktop split (`minmax(0, 1fr) 300px`: `65–75ch` Markdown reading column on left, sticky install box + TOC on right).
- **Responsive breakpoints**: `960px` collapses Hero and Detail into single column; `720px` tightens container gutter to `16px`, hides non-essential row meta, and keeps secondary actions visible.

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

- Fast, restrained `cubic-bezier(0.2, 0, 0, 1)` transitions within `120ms–200ms`; never `transition: all`.
- **Row hover**: Subtle background tint and inline reveal of the copy-install action inside the fixed-height row—zero layout shift or card bounce.
- **Batch install tray**: Hidden until at least 1 skill is selected; enters cleanly as a compact single-row dock at the bottom without obscuring the main content.
- **Reduced motion**: Every transition and animation collapses cleanly under `@media (prefers-reduced-motion: reduce)`.

## Components

- **Brand Mark (`SiteBrand`)**: Crisp 24×24 geometric `NS` emblem (`--primary` fill + `--primary-foreground` letters) paired with `Nika Skills` in `15px / 600` sans.
- **Header (`SiteHeader`)**: Single 56px sticky bar with brand mark, clean borderless text links (Skills, Plugins, Install, GitHub), compact `⌘K` search trigger, locale toggle, and theme toggle.
- **Hero Install (`HomeHeroInstall`)**: Compact 2-column strip with value headline on left and unified CLI box (`skills CLI / Claude Code / Hermes`, `-g` switch, monospace command, copy button) on right.
- **Skill Row (`SkillRow`)**: Fixed-height hairline row (`checkbox · index · title + slug · summary · tag / hover copy action · arrow`) with zero mid-dot clutter.
- **Skill Card (`SkillCard`)**: Clean 1px bordered card for card-view mode with title, slug, concise 2-line summary, tags, and bottom copy/peek actions.
- **Detail Install & TOC**: Quiet 1px bordered sidebar panels—no nested boxes inside boxes.

## Do's and Don'ts

- **Do** consume only design-system semantic roles (`--background`, `--card`, `--foreground`, `--muted-foreground`, `--border`, `--primary`, `--accent`, `--ring`).
- **Do** keep `1440×900` first viewport showing the Skills toolbar and first rows.
- **Do** use unified 16px Lucide stroke icons (`icon-[lucide--*]`) and `tabular-nums`.
- **Do** verify every change in a real browser across light + dark modes and `1440 / 900 / 390` viewports.
- **Don't** add cartoon illustrations, SVG wobble filters, brush/handwritten fonts, WebGL soap bubbles, gradients, or glowing chrome.
- **Don't** write hex, `rgb()`, `color-mix()`, or Tailwind color palette classes in `apps/web/src/**`.
- **Don't** add hard bottom shadow lines (`0 1px 0 ...`) or hover animations that shift row height.
