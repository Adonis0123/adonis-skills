import { Trans } from "@lingui/react/macro";
import { LocaleSwitcherGroupItem } from "@/components/layout/locale-switcher";
import { HeaderNav } from "@/components/layout/header-nav";
import { HeaderScrollShadowObserver } from "@/components/layout/header-scroll-shadow-observer";
import { HeaderSearch } from "@/components/layout/header-search";
import { HeaderStackPill } from "@/components/layout/header-stack-pill";
import { MobileHeaderMenu } from "@/components/layout/mobile-header-menu";
import { SiteBrand } from "@/components/layout/site-brand";
import { ThemeToggleGroupItem } from "@/components/layout/theme-toggle";
import {
  GlassButtonGroup,
  GlassButtonGroupSeparator,
} from "@/components/ui/glass-button-group";
import { siteLayoutConfig } from "@/config/site-layout";

export function SiteHeader() {
  const { brand } = siteLayoutConfig;

  return (
    <header
      data-site-header
      className="v6-header-mask safe-area-top-edge sticky top-0 z-40 pt-2 pb-1"
    >
      <a
        href="#main-content"
        data-no-smooth-scroll
        className="clay-focus-ring clay-button clay-button--primary clay-button--sm absolute top-2 left-[var(--site-gutter)] z-50 -translate-y-[200%] opacity-0 focus:translate-y-0 focus:opacity-100"
      >
        <Trans id="siteHeader.skipToContent">Skip to content</Trans>
      </a>
      <HeaderScrollShadowObserver />
      <div className="site-frame">
        <div className="v6-header-capsule flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-4">
            <SiteBrand variant="header" brand={brand} priority />
            <HeaderNav />
          </div>

          <div className="hidden shrink-0 items-center gap-2 min-[860px]:flex">
            <HeaderStackPill />
            <HeaderSearch />
            <GlassButtonGroup size="sm">
              <LocaleSwitcherGroupItem />
              <GlassButtonGroupSeparator />
              <ThemeToggleGroupItem />
            </GlassButtonGroup>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 min-[860px]:hidden">
            <HeaderStackPill />
            <HeaderSearch compact />
            <MobileHeaderMenu />
          </div>
        </div>
      </div>
    </header>
  );
}
