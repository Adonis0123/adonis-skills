"use client";

import { useEffect, useState } from "react";
import { cx } from "@/components/ui/utils";

export interface TocEntry {
  id: string;
  label: string;
  /** 2 = top level, 3 = nested. */
  level: number;
}

interface TocNavProps {
  title: React.ReactNode;
  backToTopLabel?: React.ReactNode;
  entries: TocEntry[];
  /** The parent owns stickiness and height; the list scrolls inside the space left. */
  className?: string;
}

/** Headings count as passed once their top crosses this line: the sticky header plus scroll-mt-28 (112px) and a little slack. */
export const TOC_ACTIVE_OFFSET_PX = 120;

export interface TocHeadingPosition {
  id: string;
  /** Distance from the viewport top, as getBoundingClientRect().top. */
  top: number;
}

/**
 * Picks the current section: the last heading whose top has crossed `threshold`.
 * Before any heading crosses it the first one is current; at the page bottom the last one is,
 * since short trailing sections can never reach the line.
 */
export function resolveActiveTocId(
  headings: TocHeadingPosition[],
  threshold: number,
  atBottom: boolean,
): string | null {
  if (headings.length === 0) return null;
  if (atBottom) return headings[headings.length - 1].id;

  let activeId = headings[0].id;
  for (const heading of headings) {
    if (heading.top > threshold) break;
    activeId = heading.id;
  }
  return activeId;
}

/** Table of contents that marks the section currently in view (aria-current) and shows a Back to top control after scrolling. */
export function TocNav({
  title,
  backToTopLabel,
  entries,
  className,
}: TocNavProps) {
  const [activeId, setActiveId] = useState<string | null>(null);
  const [showTop, setShowTop] = useState(false);

  useEffect(() => {
    const targets = entries
      .map((entry) => document.getElementById(entry.id))
      .filter((node): node is HTMLElement => node !== null);
    if (targets.length === 0) return;

    let frame = 0;
    const update = () => {
      frame = 0;
      const root = document.documentElement;
      const atBottom =
        window.scrollY > 0 &&
        window.innerHeight + window.scrollY >= root.scrollHeight - 2;
      const headings = targets.map((target) => ({
        id: target.id,
        top: target.getBoundingClientRect().top,
      }));
      setActiveId(resolveActiveTocId(headings, TOC_ACTIVE_OFFSET_PX, atBottom));
      setShowTop(window.scrollY > 400);
    };
    const schedule = () => {
      if (frame === 0) frame = window.requestAnimationFrame(update);
    };

    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      if (frame !== 0) window.cancelAnimationFrame(frame);
    };
  }, [entries]);

  return (
    <nav
      aria-labelledby="toc-title"
      className={cx("hidden min-h-0 flex-col lg:flex", className)}
    >
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <h2
          id="toc-title"
          className="text-xs font-semibold text-muted-foreground"
        >
          {title}
        </h2>
        {showTop && (
          <button
            type="button"
            onClick={() => {
              const reduced = window.matchMedia(
                "(prefers-reduced-motion: reduce)",
              ).matches;
              window.scrollTo({
                top: 0,
                behavior: reduced ? "auto" : "smooth",
              });
            }}
            className="clay-focus-ring inline-flex items-center gap-1 rounded-sm text-xs font-medium text-link underline-offset-4 hover:underline"
          >
            <span className="icon-[lucide--arrow-up] size-3" aria-hidden />
            {backToTopLabel ?? "Top"}
          </button>
        )}
      </div>
      <ol className="min-h-0 flex-1 space-y-0.5 overflow-y-auto border-l border-border pr-2 text-sm [scrollbar-width:thin]">
        {entries.map((entry) => {
          const active = entry.id === activeId;
          return (
            <li key={entry.id}>
              <a
                href={`#${entry.id}`}
                aria-current={active ? "location" : undefined}
                className={cx(
                  "clay-focus-ring -ml-px block rounded-r-md border-l-2 py-1 leading-snug transition-colors",
                  entry.level >= 3 ? "pl-6" : "pl-3",
                  active
                    ? "border-primary font-semibold text-foreground"
                    : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
                )}
              >
                {entry.label}
              </a>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** Compact collapsible TOC for phones and tablets (< lg). */
export function MobileTocNav({
  title,
  entries,
}: {
  title: React.ReactNode;
  entries: TocEntry[];
}) {
  const [open, setOpen] = useState(false);

  if (entries.length <= 1) return null;

  return (
    <details
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
      className="rounded-[8px] border border-border bg-card lg:hidden"
    >
      <summary className="clay-focus-ring flex cursor-pointer list-none items-center justify-between gap-3 rounded-[8px] px-3.5 py-2.5 text-[13px] font-semibold text-foreground [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          <span
            className="icon-[lucide--list-tree] size-4 text-link"
            aria-hidden
          />
          <span>{title}</span>
          <span className="type-mono text-xs text-muted-foreground">
            {entries.length}
          </span>
        </span>
        <span
          className={cx(
            "icon-[lucide--chevron-down] size-4 text-muted-foreground transition-transform duration-200",
            open && "rotate-180",
          )}
          aria-hidden
        />
      </summary>
      <ol className="space-y-1 border-t border-border px-4 py-3 text-sm">
        {entries.map((entry) => (
          <li key={entry.id}>
            <a
              href={`#${entry.id}`}
              onClick={() => setOpen(false)}
              className={cx(
                "clay-focus-ring block rounded-md py-1 text-muted-foreground hover:text-link",
                entry.level >= 3 && "pl-4 text-[13px]",
              )}
            >
              {entry.label}
            </a>
          </li>
        ))}
      </ol>
    </details>
  );
}
