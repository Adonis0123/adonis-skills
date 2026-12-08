"use client";

import Link from "next/link";
import { useState } from "react";
import { m } from "motion/react";
import { Trans, useLingui } from "@lingui/react/macro";
import { type SiteNavItem, siteLayoutConfig } from "@/config/site-layout";
import { LocaleSwitcher } from "@/components/layout/locale-switcher";
import { SiteNavLabel } from "@/components/layout/site-nav-label";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { IconSwap } from "@/components/motion/press-scale";
import { easings } from "@/components/motion/tokens";
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogTitle,
  GlassDialogTrigger,
} from "@/components/ui/dialog";
import { GlassButton } from "@/components/ui/glass-button";
import { LocaleLink } from "@/i18n/locale-link";

function getLinkProps(external?: boolean) {
  if (!external) return {};
  return {
    target: "_blank",
    rel: "noopener noreferrer",
  };
}

export function MobileHeaderMenu() {
  const { headerNav } = siteLayoutConfig;
  const { t } = useLingui();
  const navAria: Partial<Record<SiteNavItem["id"], string>> = {
    github: t({
      id: "siteHeader.nav.github.aria",
      message: "Open the adonis-skills repository on GitHub",
    }),
  };
  const [open, setOpen] = useState(false);

  return (
    <GlassDialog open={open} onOpenChange={setOpen}>
      <GlassDialogTrigger asChild>
        <GlassButton
          type="button"
          size="icon"
          aria-label={
            open
              ? t({
                  id: "siteHeader.menu.close",
                  message: "Close menu",
                })
              : t({
                  id: "siteHeader.menu.open",
                  message: "Open menu",
                })
          }
        >
          <IconSwap
            swapKey={open ? "open" : "closed"}
            rotate
            className="size-4"
          >
            <span
              className={
                open ? "icon-[lucide--x] size-4" : "icon-[lucide--menu] size-4"
              }
              aria-hidden
            />
          </IconSwap>
          <span className="sr-only">
            {open
              ? t({
                  id: "siteHeader.menu.close",
                  message: "Close menu",
                })
              : t({
                  id: "siteHeader.menu.open",
                  message: "Open menu",
                })}
          </span>
        </GlassButton>
      </GlassDialogTrigger>

      <GlassDialogContent className="w-[min(22rem,calc(100%-1.5rem))] gap-4 rounded-[24px] p-5">
        <div className="flex items-center justify-between gap-2">
          <GlassDialogTitle className="kicker text-muted-foreground">
            <Trans id="siteHeader.menu.aria">Site menu</Trans>
          </GlassDialogTitle>

          <GlassDialogClose
            aria-label={t({
              id: "siteHeader.menu.close",
              message: "Close menu",
            })}
            className="size-8 px-0 text-muted-foreground hover:text-foreground"
          >
            <span className="icon-[lucide--x] size-4" aria-hidden />
          </GlassDialogClose>
        </div>

        <nav
          aria-label={t({
            id: "siteHeader.nav.aria",
            message: "Main navigation",
          })}
          className="grid gap-2"
        >
          {headerNav.map((item, index) => {
            const label = <SiteNavLabel id={item.id} />;
            const itemAria = navAria[item.id];
            const itemDelay = index * 0.025;

            if (item.external) {
              return (
                <m.div
                  key={item.id}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    transition: {
                      duration: 0.18,
                      delay: itemDelay,
                      ease: easings.softOut,
                    },
                  }}
                >
                  <GlassButton
                    asChild
                    size="sm"
                    className="w-full justify-between px-4 text-foreground"
                  >
                    <Link
                      href={item.href}
                      aria-label={itemAria}
                      onClick={() => setOpen(false)}
                      {...getLinkProps(item.external)}
                    >
                      <span className="flex w-full items-center justify-between gap-2">
                        <span>{label}</span>
                        <span
                          className="icon-[lucide--external-link] size-3.5"
                          aria-hidden
                        />
                      </span>
                    </Link>
                  </GlassButton>
                </m.div>
              );
            }

            return (
              <m.div
                key={item.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{
                  opacity: 1,
                  y: 0,
                  transition: {
                    duration: 0.18,
                    delay: itemDelay,
                    ease: easings.softOut,
                  },
                }}
              >
                <GlassButton
                  asChild
                  size="sm"
                  className="w-full justify-start px-4 text-foreground"
                >
                  <LocaleLink
                    href={item.href}
                    aria-label={itemAria}
                    onClick={() => setOpen(false)}
                  >
                    {label}
                  </LocaleLink>
                </GlassButton>
              </m.div>
            );
          })}
        </nav>

        <m.div
          initial={{ opacity: 0, y: 6 }}
          animate={{
            opacity: 1,
            y: 0,
            transition: {
              duration: 0.18,
              delay: headerNav.length * 0.025,
              ease: easings.softOut,
            },
          }}
          className="grid gap-2.5 border-t border-border pt-3"
        >
          <LocaleSwitcher triggerClassName="w-full" />
          <ThemeToggle showLabel buttonClassName="w-full justify-between" />
        </m.div>
      </GlassDialogContent>
    </GlassDialog>
  );
}
