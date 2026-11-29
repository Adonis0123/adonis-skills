"use client";

import { useEffect } from "react";
import { useLingui } from "@lingui/react/macro";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";

/** Marks the page's own search input; `/` focuses it when visible in viewport, otherwise opens the palette. */
export const PRIMARY_SEARCH_ATTR = "data-search-primary";

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)
  );
}

function isInViewport(element: HTMLElement): boolean {
  if (element.getClientRects().length === 0) return false;
  const rect = element.getBoundingClientRect();
  return rect.bottom > 64 && rect.top < window.innerHeight - 24;
}

/** Path without the locale prefix, e.g. `/zh/skills` -> `/skills`. */
export function stripLocale(pathname: string): string {
  return pathname.replace(/^\/(?:en|zh)(?=\/|$)/, "") || "/";
}

interface HeaderSearchProps {
  /** Icon-only compact trigger for mobile header bar. */
  compact?: boolean;
  className?: string;
}

/**
 * Global Command Palette trigger & keyboard shortcut controller (`⌘K` / `Ctrl+K` / `/`).
 * Replaces the duplicate header `<input>` so there is only one live search mode per page
 * and instant jump/copy access everywhere.
 */
export function HeaderSearch({
  compact = false,
  className,
}: HeaderSearchProps) {
  const { t } = useLingui();
  const { paletteOpen, setPaletteOpen, openPalette } = useCatalogWorkbench();

  useEffect(() => {
    // Only the non-compact desktop instance registers global shortcuts, or if compact is sole visible.
    if (compact) return;
    const onKeyDown = (event: KeyboardEvent) => {
      const isCmdK =
        (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k";
      if (isCmdK) {
        event.preventDefault();
        setPaletteOpen(!paletteOpen);
        return;
      }

      const isSlash =
        event.key === "/" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        !isTypingTarget(event.target);
      if (!isSlash) return;

      const primary = document.querySelector<HTMLInputElement>(
        `[${PRIMARY_SEARCH_ATTR}]`,
      );
      if (primary && isInViewport(primary)) {
        event.preventDefault();
        primary.focus();
        primary.select();
        return;
      }

      event.preventDefault();
      openPalette();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [compact, openPalette, paletteOpen, setPaletteOpen]);

  if (compact) {
    return (
      <button
        type="button"
        onClick={openPalette}
        aria-label={t({
          id: "siteHeader.search.openPalette",
          message: "Quick search skills and plugins",
        })}
        className={cx(
          "clay-focus-ring clay-button clay-button--secondary site-header-mobile-trigger",
          className,
        )}
      >
        <span className="icon-[lucide--search] size-4" aria-hidden />
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={openPalette}
      aria-label={t({
        id: "siteHeader.search.aria",
        message: "Search skills (⌘K)",
      })}
      className={cx(
        "clay-focus-ring ink-box ink-box--sm inline-flex h-10 w-52 items-center justify-between gap-2 bg-card px-3 text-sm text-muted-foreground transition-colors hover:bg-hover hover:text-foreground hover:[--ink-line:var(--primary)] xl:w-60",
        className,
      )}
    >
      <span className="inline-flex min-w-0 items-center gap-2">
        <span className="icon-[lucide--search] size-4 shrink-0" aria-hidden />
        <span className="truncate">
          {t({
            id: "siteHeader.search.placeholder",
            message: "Search skills",
          })}
        </span>
      </span>
      <kbd className="type-mono shrink-0 rounded-[5px] border border-border bg-muted px-1.5 text-[11px] leading-[18px] text-muted-foreground">
        ⌘K
      </kbd>
    </button>
  );
}
