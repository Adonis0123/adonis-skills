---
version: alpha
name: adonis-skills
description: Refined, practical light-first catalog for coding-agent skills and hook plugins. Tinted cool-neutral canvas with subtle Mintlify/Zed atmospheric depth and brand teal accent, compact host-aware CLI install header, direct searchable and filterable skill and hook directory, and pure-CSS optical frosted glass for floating chrome (sticky header, Quick-Peek drawer, ⌘K command palette, Dynamic Island dock) with WebGL2 liquid-glass scoped strictly to the 6 approved segmented GlassTabs switchers and full bidirectional motion.
# colors: injected by adonis-skills `pnpm brand:sync` from design-system/tokens.json (theme picked by
#   projects/skills/theme.json designSystem.accent). Light roles keep their name; dark roles get a `-dark` suffix. Never write hex here.
typography:
  display:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 32px
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: -0.025em
  h2:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 24px
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: -0.02em
  h3:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: 0
  card-title:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 14px
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: 0
  body:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.65
  body-sm:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  button:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1
  mono:
    fontFamily: '"IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace'
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.5
  wordmark:
    fontFamily: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Helvetica Neue", sans-serif
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1
    letterSpacing: 0
rounded:
  sm: 4px
  md: 6px
  lg: 8px
  xl: 12px
  2xl: 16px
  panel: 20px
  dock: 24px
  pill: 9999px
spacing:
  1: 4px
  2: 8px
  3: 12px
  4: 16px
  5: 20px
  6: 24px
  8: 32px
  10: 40px
  12: 48px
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
    rounded: "{rounded.lg}"
    height: 32px
    padding: 0 16px
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    height: 32px
    padding: 0 12px
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.card-foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    padding: 16px
  panel:
    backgroundColor: "{colors.card}"
    textColor: "{colors.card-foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.panel}"
    padding: 16px
  command-box:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.foreground}"
    typography: "{typography.mono}"
    rounded: "{rounded.lg}"
    padding: 12px 16px
  search-bar:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    height: 36px
    padding: 0 12px
  badge:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.muted-foreground}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: 2px 8px
  badge-accent:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-foreground}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: 2px 8px
---

# adonis-skills Design System

## Overview

**Refined Developer Catalog · Mintlify × Zed Light Craft + Turso Dark Optical Depth**（细腻开发工具目录 · 冷灰微氛围 × 品牌青绿）。

`adonis-skills` puts utility first on a calm light-first canvas (`defaultTheme="light"`, with a matching optical dark mode toggle) powered exclusively by `adonis-brand` (`design-system/tokens.json`, accent `teal`):

- **Deliberate surface craft — zero sterile raw-white templates, zero muddy smog**: Light mode steps across three cool-neutral luminance levels (`--background` → `--card` → `--muted`) with an ultra-subtle top teal atmospheric breath (`--page-tint`) and crisp 1px hairlines (Mintlify / Zed craft, avoiding both 2/5 stark raw-white wireframes and heavy colored blobs). Dark mode pairs deep obsidian surfaces with a restrained top optical teal lift and crisp hairline separation (Turso / Raycast craft, never flat dead pitch black).
- **Focused 2-part homepage**:
  1. **Compact Centered Hero (`<= 210px` on desktop)**: 1-line display headline, 1-line subtitle, segmented host switcher (`GlassTabs`, one of the 6 approved WebGL2 exceptions), and single-line pill CLI install bar (`rounded-full`, homepage showcase catalog exception) with the WCAG AA solid `teal` Copy pill CTA (`>= 4.5:1` contrast, `box-shadow: none`, fixed width lock for `0px` jump).
  2. **Direct Natural-Scroll Skills & Hooks Directory**: Search input + single non-truncated scenario filter strip → crisp 2-line skill rows (leading directly with Title + mono slug; zero `CD/AD/WF` monogram squares, zero `01/02` decorative prefixes, zero nested scroll boxes) with Quick-Peek drawer, `+ Add to stack`, and 1-click Copy → compact Hook Plugins strip right below.
- **Pure-CSS Optical Glass + 6 处 WebGL2 `GlassTabs` 分段切换器特例（2026-12-09 拍板）**：
  - 6 处分段切换器（`HomeDubWorkbench` / `host-install-tabs` / `command-palette` / `skill-install-tray` / `skills-browser` / `plugins-catalog`）保留 WebGL2 `GlassTabs`（`@/components/liquid-glass`）。
  - 其余所有悬浮顶栏（sticky header）、Quick-Peek 抽屉、`⌘K` 命令面板、动态岛批量坞（Dynamic Island dock）均使用纯 CSS 光学毛玻璃，由语义令牌驱动（`--glass-bg`、`--glass-border`、`--glass-blur`、`--glass-shadow`）。
  - 严禁在白卡、内容区或悬浮顶栏放 WebGL `GlassButton`/`GlassButtonGroup`，严禁毛玻璃叠加毛玻璃。

## Colors

All colors come exclusively from `adonis-brand` (`design-system/tokens.json`, accent `teal`) via semantic CSS custom properties generated into `apps/web/src/styles/theme-roles.css`. Application components and page styles must never write raw hex values, `rgb()`, or Tailwind palette colors.

| Semantic Role | CSS Token | Purpose |
| --- | --- | --- |
| Page Canvas | `--background` | Top-level cool neutral canvas (light and dark 3-step ladder) |
| Top Atmosphere | `--page-tint` | Subtle top vertical teal breath fading cleanly into `--background` |
| Card Surface | `--card` | Skill rows container, cards, install box, popovers |
| Quiet Well | `--muted` | Command wells, inactive segmented track, keycaps, section headers |
| Primary Text | `--foreground` | Headings, skill names, body copy (`>= 13:1` contrast) |
| Secondary Text | `--muted-foreground` | Descriptions, metadata, counts, slugs (`>= 4.5:1` contrast) |
| Hairline Border | `--border` / `--border-strong` | 1px card frames, dividers, interactive hover borders |
| Primary Accent | `--primary` / `--primary-hover` / `--primary-active` / `--primary-foreground` | Copy install CTA, selected checkmarks, brand mark (`>= 4.5:1` AA in both modes) |
| Soft Neutral Secondary | `--secondary` / `--secondary-foreground` | Secondary actions on calm tinted neutral surface (never dead all-black) |
| Soft Accent | `--accent` / `--accent-foreground` | Active scenario chip, active nav item, selected row tint |
| Focus Ring | `--ring` / `--ring-halo` | Visible `:focus-visible` keyboard ring (`>= 3:1`) |
| Optical Glass | `--glass-bg` / `--glass-border` / `--glass-blur` / `--glass-shadow` | Floating sticky bar, `⌘K`, Quick-Peek drawer, Dynamic Island dock |
| Harmonized Charts | `--chart-1` .. `--chart-5` | Cool teal/sky/emerald/slate spectrum; zero mustard yellow or harsh orange |

## Typography

- **Interface sans**: System geometric sans paired with self-hosted `@fontsource-variable/noto-sans-sc` (`--font-sans`). Zero handwritten (`Kalam`) or brush (`Ma Shan Zheng`) fonts, zero `font-style: italic` in UI chrome.
- **Monospace**: Self-hosted `@fontsource/ibm-plex-mono` (`--font-mono`) for slugs, CLI commands, keycaps, and index numbers.
- **Weight ceiling (`600`) & tabular numerals**: Headings cap at `600`, buttons/active nav at `500`, body at `400`. Global `font-variant-numeric: tabular-nums` aligns counts and metadata.
- **Tracking discipline**: Tight negative tracking (`--tracking-display: -0.025em`, `--tracking-heading: -0.02em`) applies strictly to headings `>= 22px`; card titles (`14px–16px`) and body copy stay at `0` tracking.

## Layout

- **Centered container**: `max-width: 1200px`, horizontal padding `24px` desktop / `16px` mobile (`--space-6` / `--space-4`), `html, body { overflow-x: clip; }`.
- **Tight above-the-fold geometry**: Keep Header → Hero `<= 24px`, Hero bottom → Directory top `<= 28px`, total Hero height `<= 210px` on desktop so `>= 5` skill rows sit visibly above the fold at `1440×900`, and section vertical padding within `16px–24px`. Never wrap cards in outer double-bezel gray frames.
- **Responsive breakpoints**: `960px` collapses Detail into single column (`65–75ch` Markdown column); `760px` stacks Hero & controls cleanly; `600px` tightens gutter to `16px`, collapses nav into frosted mobile menu, and wraps Dynamic Island dock with zero horizontal overflow (`scrollWidth === clientWidth`).

## Elevation & Depth

Single-elevation rule — declare elevation ONCE (border OR shadow, never stack a hard `1px` border with a blurry drop shadow):

1. **Level 0 — Canvas (`--background` + `--page-tint`)**: Page backdrop with subtle top atmosphere.
2. **Level 1 — Quiet Well (`--muted`)**: Command boxes, keycaps, segmented tracks.
3. **Level 2 — Surface (`--card` + `1px solid var(--border)`)**: Catalog containers, cards, install panels (border only, zero shadow).
4. **Level 3 — Floating Chrome & Overlays (`--popover` or `--glass-bg`)**: Light mode uses soft neutral elevation (`--shadow-popover` / `--glass-shadow`, `--overlay-border: transparent`); dark mode uses surface step + crisp `1px solid var(--overlay-border)` hairline (`--shadow-popover: none`).

## Shapes

Concentric radii synced 1:1 with `design-system/tokens.json` (`innerRadius = max(4px, outerRadius - padding)`):

- **Floating Docks & Multi-Row Install Containers**: `24px` (`--radius-dock`); inner concentric command well `16px` (`--radius-2xl`) or `12px` (`--radius-xl`).
- **Multi-Row Expanded Panels & Catalog Shells**: `20px` (`--radius-panel`, NEVER `9999px`) with `overflow: hidden`.
- **Cards, Dialogs & Popovers**: `12px` (`--radius-xl`).
- **Regular Buttons, Inputs & Command Wells**: `8px` (`--radius-lg`, small controls `6px` `--radius-md`).
- **Badges, Keycaps & Checkboxes**: `4px` (`--radius-sm`).
- **Single-Line Pills & 首页胶囊特例（2026-12-09 拍板）**: `9999px` (`--radius-pill` / `rounded-full`) for single-line sticky header capsule, segmented pill switchers, filter chips, status dots, plus the approved showcase catalog exception — 首页主 CTA 按钮与 CLI 框保留胶囊圆角（`rounded-full`）；多行展开面板与普通控件仍严格守 `20px`/`24px` 与 `8px` 体系。

## Motion

- **Unified Bidirectional Physical Motion (`motion/react` v12 `LazyMotion` + `<MotionConfig reducedMotion="user">`)**:
  - Fast, crisp, interruptible curves aligned with `design-system/tokens.json`: `--duration-fast` (`120ms`), `--duration-exit` (`150ms`), `--duration-base` (`160ms`), `--duration-enter` (`200ms`), `--duration-slow` (`240ms`), `--ease-out` (`cubic-bezier(0.22, 1, 0.36, 1)`), `--ease-in` (`cubic-bezier(0.4, 0, 1, 1)`), inward press `:active { transform: scale(0.97) }`. Never `transition: all`, never sluggish bounce.
  - **100% Bidirectional Enter + Exit**: Dynamic Island `0 <-> 1` appear/dismiss and collapsed `<->` expanded morph, Quick-Peek Drawer slide in/out + directional prev/next paging, `⌘K` enter/exit, Toast enter/exit, Dropdown open/close, Mobile menu open/close, and controlled accordions (`grid-template-rows: 0fr <-> 1fr`, never raw snapping `<details>`). Exit transitions use `forwards` / `usePresence()` to prevent last-frame opacity bounce-back.
  - **Calm Perimeter Linear Velocity**: Any 360° orbiting hover accent (`offset-path: border-box`, built strictly from `--primary`, `--chart-1`, `--chart-2`) derives duration from container perimeter at **`170–280 px/s`** and gates behind `@media (hover: hover) and (pointer: fine)`.
  - **Reduced Motion**: Every transform, orbiting loop, `motion/react` spring, and `startViewTransition` collapses cleanly under `@media (prefers-reduced-motion: reduce)` with zero elements stuck at `opacity: 0`.

## Components

- **Brand Mark (`SiteBrand`)**: Crisp 24×24 geometric terminal-block mark (`--primary` fill + `--primary-foreground` glyph) paired with `adonis-skills` in `16px / 600` sans.
- **Header (`SiteHeader`)**: Compact sticky frosted floating header (`52px`, pure-CSS `--glass-bg` + `--glass-blur`) holding mark + wordmark on left, centered nav links, and unified pure-CSS controls (`Stack N`, `⌘K`, `Locale | Theme`) at one uniform height (`32px`); 严禁在顶栏放置 WebGL `GlassButton`/`GlassButtonGroup`。
- **Hero Workbench (`HomeDubWorkbench`)**: Centered Hero workbench (`max-width: 720px`) with the approved WebGL2 `GlassTabs` (`@/components/liquid-glass`) host switcher on top and a single-line pill CLI install bar + solid AA `teal` pill main CTA button (`rounded-full` 首页展示目录特例) below.
- **Skill Row (`SkillRow`) & Skill Card (`SkillCard`)**: Quiet 2-line hairline row inside a `20px`-radius `--card` container (`Title + mono slug + quiet category / + Add & Copy buttons · concise summary`), zero `CD/AD/WF` monogram squares, zero `01/02` numbering.
- **Overlays (`⌘K`, Quick-Peek Drawer, Dynamic Island Dock, Toast)**: Frosted `--glass-bg` floating surfaces obeying the single-elevation rule, bidirectional enter/exit animations, and strict z-index clearance so Toast never collides with dialogs or the bottom dock.

## Do's and Don'ts

- **Do** consume only `adonis-brand` semantic tokens (`--background`, `--card`, `--muted`, `--foreground`, `--muted-foreground`, `--border`, `--primary`, `--secondary`, `--accent`, `--ring`, `--glass-*`, `--radius-*`, `--duration-*`, `--ease-*`) across `apps/web/src/**`.
- **Do** scope WebGL2 `GlassTabs` (`@/components/liquid-glass`) strictly to the 6 approved segmented switchers (`HomeDubWorkbench` / `host-install-tabs` / `command-palette` / `skill-install-tray` / `skills-browser` / `plugins-catalog`), use pure-CSS optical glass for all other floating chrome (sticky header, drawer, `⌘K`, Dynamic Island dock), and keep plain surfaces on content cards.
- **Do** keep `1440×900` first viewport showing Hero (`<= 210px`), toolbar, scenario strip, and `>= 5` real skill rows.
- **Do** use one unified Lucide linear icon family (`16px`, `1.5px` stroke) and `tabular-nums`.
- **Don't** regress light mode into stark raw-white templates or dark mode into flat pitch-black voids.
- **Don't** mix clashing yellow/orange chart colors, pure-black monochrome buttons, `700–900` weights, handwritten/brush fonts, or emoji UI icons.
- **Don't** place WebGL `GlassButton`/`GlassButtonGroup` on white cards or the sticky header, don't use `rounded-full` on multi-row expanded panels (`20px`/`24px`) or regular controls (`8px`, only the homepage main CTA + CLI bar and single-line pills keep `rounded-full`), and don't stack `1px` border + blurry shadow on the same element.
- **Don't** ship 0ms unmount exits, raw snapping `<details>`, or `transition: all`.
