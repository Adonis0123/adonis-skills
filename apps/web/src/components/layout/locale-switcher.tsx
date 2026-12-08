"use client";

import { useTransition } from "react";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useLingui } from "@lingui/react/macro";
import { IconSwap } from "@/components/motion/press-scale";
import { runViewTransition } from "@/components/motion/view-transition";
import { GlassButtonGroupItem } from "@/components/ui/glass-button-group";
import { GlassButton } from "@/components/ui/glass-button";
import { cx } from "@/components/ui/utils";
import {
  type AppLocale,
  LOCALE_COOKIE_MAX_AGE,
  LOCALE_COOKIE_NAME,
  resolveLocaleValue,
} from "@/i18n/config";
import { replaceLocalePath } from "@/i18n/href";

interface LocaleSwitcherProps {
  className?: string;
  triggerClassName?: string;
  /** Kept for compatibility with MobileHeaderMenu props. */
  contentClassName?: string;
  contentAlign?: "start" | "center" | "end";
}

const localeLabelMap: Record<AppLocale, string> = {
  en: "English",
  zh: "简体中文",
};

const shortLabelMap: Record<AppLocale, string> = {
  en: "EN",
  zh: "中",
};

/** Target URL for switching locale: swaps the path prefix, keeps query and hash. */
export function buildLocaleSwitchHref(
  pathname: string,
  search: string,
  hash: string,
  locale: AppLocale,
): string {
  const basePath = replaceLocalePath(pathname || "/", locale);
  const queryString = search.startsWith("?") ? search.slice(1) : search;
  return `${basePath}${queryString ? `?${queryString}` : ""}${hash}`;
}

/** Cookie the proxy reads so an unprefixed URL stops redirecting by Accept-Language. */
export function buildLocaleCookie(locale: AppLocale): string {
  return `${LOCALE_COOKIE_NAME}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE}; samesite=lax`;
}

/** One-click bilingual switcher (no dropdown menu detour). */
export function LocaleSwitcher({
  className,
  triggerClassName,
}: LocaleSwitcherProps) {
  const { t } = useLingui();
  const params = useParams();
  const pathname = usePathname();
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  const currentLocale = resolveLocaleValue(
    params?.lang as string | string[] | undefined,
  );
  const nextLocale: AppLocale = currentLocale === "zh" ? "en" : "zh";
  const currentLabel = localeLabelMap[currentLocale];
  const nextLabel = localeLabelMap[nextLocale];

  const switchTo = (targetLocale: AppLocale) => {
    if (targetLocale === currentLocale || isPending) return;
    const search = typeof window === "undefined" ? "" : window.location.search;
    const hash = typeof window === "undefined" ? "" : window.location.hash;
    const targetHref = buildLocaleSwitchHref(
      pathname || "/",
      search,
      hash,
      targetLocale,
    );
    // Write before navigating, or the proxy would bounce `/` back to /zh for Chinese browsers.
    document.cookie = buildLocaleCookie(targetLocale);

    runViewTransition(() => {
      startTransition(() => {
        router.replace(targetHref);
      });
    });
  };

  if (triggerClassName) {
    return (
      <div className={cx("relative inline-flex items-center", className)}>
        <GlassButton
          type="button"
          size="sm"
          disabled={isPending}
          onClick={() => switchTo(nextLocale)}
          aria-label={t({
            id: "localeSwitcher.switchTo.aria",
            message: `Switch language to ${nextLabel} (current: ${currentLabel})`,
          })}
          className={cx(
            "justify-between gap-2 px-3.5 text-left text-xs text-foreground md:text-sm",
            triggerClassName,
          )}
        >
          <span className="flex w-full items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2">
              <span
                className="icon-[lucide--globe] size-3.5 shrink-0 text-muted-foreground"
                aria-hidden
              />
              <span>{currentLabel}</span>
            </span>
            <span className="type-mono text-[11px] text-link">
              → {nextLabel}
            </span>
          </span>
        </GlassButton>
      </div>
    );
  }

  return (
    <div className={cx("relative inline-flex items-center", className)}>
      <GlassButton
        type="button"
        size="sm"
        disabled={isPending}
        onClick={() => switchTo(nextLocale)}
        aria-label={t({
          id: "localeSwitcher.switchTo.aria",
          message: `Switch language to ${nextLabel} (current: ${currentLabel})`,
        })}
        title={t({
          id: "localeSwitcher.switchTo.title",
          message: `Switch to ${nextLabel}`,
        })}
        className="gap-1.5 px-3 text-xs text-muted-foreground hover:text-foreground"
      >
        <span
          className="icon-[lucide--globe] size-4 shrink-0 text-muted-foreground"
          aria-hidden
        />
        <span
          aria-hidden
          className="inline-flex items-center gap-0.5 rounded-[4px] bg-muted p-0.5 font-sans text-[11px] font-semibold"
        >
          {(["zh", "en"] as const).map((loc) => {
            const active = loc === currentLocale;
            return (
              <span
                key={loc}
                className={cx(
                  "rounded-[4px] px-1.5 py-0.5 leading-none transition-colors",
                  active ? "bg-card text-foreground" : "text-muted-foreground",
                )}
              >
                {shortLabelMap[loc]}
              </span>
            );
          })}
        </span>
      </GlassButton>
    </div>
  );
}

/** Header toolbar-group item for switching language inside a shared GlassButtonGroup. */
export function LocaleSwitcherGroupItem() {
  const { t } = useLingui();
  const params = useParams();
  const pathname = usePathname();
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  const currentLocale = resolveLocaleValue(
    params?.lang as string | string[] | undefined,
  );
  const nextLocale: AppLocale = currentLocale === "zh" ? "en" : "zh";
  const currentLabel = localeLabelMap[currentLocale];
  const nextLabel = localeLabelMap[nextLocale];

  const switchTo = () => {
    if (isPending) return;
    const search = typeof window === "undefined" ? "" : window.location.search;
    const hash = typeof window === "undefined" ? "" : window.location.hash;
    const targetHref = buildLocaleSwitchHref(
      pathname || "/",
      search,
      hash,
      nextLocale,
    );
    document.cookie = buildLocaleCookie(nextLocale);
    runViewTransition(() => {
      startTransition(() => {
        router.replace(targetHref);
      });
    });
  };

  return (
    <GlassButtonGroupItem
      disabled={isPending}
      onClick={switchTo}
      aria-label={t({
        id: "localeSwitcher.switchTo.aria",
        message: `Switch language to ${nextLabel} (current: ${currentLabel})`,
      })}
      title={t({
        id: "localeSwitcher.switchTo.title",
        message: `Switch to ${nextLabel}`,
      })}
      className="px-2.5 text-xs text-muted-foreground hover:text-foreground"
    >
      <span
        className="icon-[lucide--globe] size-3.5 shrink-0 text-muted-foreground"
        aria-hidden
      />
      <IconSwap
        swapKey={currentLocale}
        className="min-w-[1.2rem] font-mono text-[11.5px] font-semibold text-foreground"
      >
        <span>{shortLabelMap[currentLocale]}</span>
      </IconSwap>
    </GlassButtonGroupItem>
  );
}
