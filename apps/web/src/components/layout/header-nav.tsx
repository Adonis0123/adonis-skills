"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useLingui } from "@lingui/react/macro";
import { stripLocale } from "@/components/layout/header-search";
import { SiteNavLabel } from "@/components/layout/site-nav-label";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { siteLayoutConfig } from "@/config/site-layout";
import { LocaleLink } from "@/i18n/locale-link";

const baseNavClass =
  "clay-focus-ring inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[13px] font-medium whitespace-nowrap transition-[background-color,color,transform] duration-150 active:scale-95 motion-reduce:transform-none";

export function HeaderNav() {
  const { t } = useLingui();
  const pathname = usePathname() || "/";
  const route = stripLocale(pathname);
  const { skills, plugins } = useCatalogWorkbench();

  const countByNavId: Partial<Record<string, number>> = {
    skills: skills.length || undefined,
    plugins: plugins.length || undefined,
  };

  return (
    <nav
      aria-label={t({
        id: "siteHeader.nav.aria",
        message: "Main navigation",
      })}
      className="hidden items-center gap-1 text-foreground min-[860px]:inline-flex"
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
          (item.id === "home" && route === "/") ||
          (item.id === "skills" &&
            (route === "/skills" || route.startsWith("/skills/"))) ||
          (item.id === "plugins" &&
            (route === "/plugins" || route.startsWith("/plugins/")));
        const count = countByNavId[item.id];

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
            {typeof count === "number" && (
              <span className="font-mono text-[11px] text-muted-foreground">
                {count}
              </span>
            )}
          </LocaleLink>
        );
      })}
    </nav>
  );
}
