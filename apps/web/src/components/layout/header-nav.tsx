"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useLingui } from "@lingui/react/macro";
import { stripLocale } from "@/components/layout/header-search";
import { SiteNavLabel } from "@/components/layout/site-nav-label";
import { cx } from "@/components/ui/utils";
import { siteLayoutConfig } from "@/config/site-layout";
import { LocaleLink } from "@/i18n/locale-link";

const baseNavClass =
  "clay-focus-ring inline-flex h-8 items-center gap-1 rounded-[6px] px-2.5 text-[13.5px] font-medium whitespace-nowrap transition-colors";

export function HeaderNav() {
  const { t } = useLingui();
  const pathname = usePathname() || "/";
  const route = stripLocale(pathname);

  return (
    <nav
      aria-label={t({
        id: "siteHeader.nav.aria",
        message: "Main navigation",
      })}
      className="hidden items-center gap-1 md:flex"
    >
      {siteLayoutConfig.headerNav.map((item) => {
        if (item.external) {
          return (
            <Link
              key={item.id}
              href={item.href}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={t({
                id: "siteHeader.nav.github.aria",
                message: "Open the adonis-skills repository on GitHub",
              })}
              className={cx(
                baseNavClass,
                "text-muted-foreground hover:bg-nav-hover hover:text-foreground",
              )}
            >
              <SiteNavLabel id={item.id} />
              <span
                className="icon-[lucide--arrow-up-right] size-3.5"
                aria-hidden
              />
            </Link>
          );
        }

        const isActive =
          (item.id === "skills" &&
            (route === "/skills" || route.startsWith("/skills/"))) ||
          (item.id === "plugins" &&
            (route === "/plugins" || route.startsWith("/plugins/")));

        return (
          <LocaleLink
            key={item.id}
            href={item.href}
            aria-current={isActive ? "page" : undefined}
            className={cx(
              baseNavClass,
              isActive
                ? "bg-nav-active font-semibold text-nav-active-foreground"
                : "text-muted-foreground hover:bg-nav-hover hover:text-foreground",
            )}
          >
            <SiteNavLabel id={item.id} />
          </LocaleLink>
        );
      })}
    </nav>
  );
}
