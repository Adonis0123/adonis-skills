import { Trans } from "@lingui/react/macro";
import { HeaderNav } from "@/components/layout/header-nav";
import { HeaderScrollShadowObserver } from "@/components/layout/header-scroll-shadow-observer";
import { HeaderSearch } from "@/components/layout/header-search";
import { LocaleSwitcher } from "@/components/layout/locale-switcher";
import { MobileHeaderMenu } from "@/components/layout/mobile-header-menu";
import { SiteBrand } from "@/components/layout/site-brand";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { siteLayoutConfig } from "@/config/site-layout";

export function SiteHeader() {
  const { brand } = siteLayoutConfig;

  return (
    <header data-site-header className="safe-area-top-edge sticky top-0 z-40">
      {/* Hidden until keyboard focus; each page puts id="main-content" on its <main>. */}
      {/* Skip links jump instantly; the smooth-scroll provider leaves this one alone. */}
      <a
        href="#main-content"
        data-no-smooth-scroll
        className="clay-focus-ring clay-button clay-button--primary clay-button--sm absolute top-2 left-[var(--site-gutter)] z-50 -translate-y-[200%] opacity-0 focus:translate-y-0 focus:opacity-100"
      >
        <Trans id="siteHeader.skipToContent">Skip to content</Trans>
      </a>
      <HeaderScrollShadowObserver />
      <div className="site-header-surface ink-rule-b bg-background">
        <div className="site-header-inner flex h-16 items-center justify-between gap-4">
          <div className="flex min-w-0 items-center gap-7">
            <SiteBrand variant="header" brand={brand} priority />
            <HeaderNav />
          </div>

          <div className="hidden items-center gap-2 md:flex">
            <HeaderSearch />
            <LocaleSwitcher />
            <ThemeToggle />
          </div>

          <div className="flex items-center gap-2 md:hidden">
            <HeaderSearch compact />
            <MobileHeaderMenu />
          </div>
        </div>
      </div>
    </header>
  );
}
