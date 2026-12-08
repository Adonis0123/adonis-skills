"use client";

import { useEffect, useId, useRef, useState } from "react";
import { AnimatePresence, m } from "motion/react";
import { easings } from "@/components/motion/tokens";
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

/** Table of contents with a smooth shared sliding active indicator and animated Back to top control. */
export function TocNav({
  title,
  backToTopLabel,
  entries,
  className,
}: TocNavProps) {
  const [activeId, setActiveId] = useState<string | null>(null);
  const [showTop, setShowTop] = useState(false);
  const listRef = useRef<HTMLOListElement>(null);
  const indicatorRef = useRef<HTMLSpanElement>(null);
  const linkRefs = useRef<Map<string, HTMLAnchorElement>>(new Map());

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

  useEffect(() => {
    const list = listRef.current;
    const indicator = indicatorRef.current;
    const link = activeId ? linkRefs.current.get(activeId) : null;
    if (!list || !indicator) return;

    if (!link) {
      indicator.style.opacity = "0";
      return;
    }

    indicator.style.opacity = "1";
    indicator.style.transform = `translate3d(0, ${link.offsetTop}px, 0)`;
    indicator.style.height = `${link.offsetHeight}px`;

    if (list.scrollHeight > list.clientHeight) {
      const listRect = list.getBoundingClientRect();
      const linkRect = link.getBoundingClientRect();
      if (linkRect.top < listRect.top || linkRect.bottom > listRect.bottom) {
        link.scrollIntoView({ block: "nearest" });
      }
    }
  }, [activeId, entries]);

  return (
    <nav
      aria-labelledby="toc-title"
      className={cx("hidden min-h-0 flex-col lg:flex", className)}
    >
      <div className="mb-2.5 flex shrink-0 items-center justify-between gap-2">
        <h2
          id="toc-title"
          className="text-xs font-semibold text-muted-foreground"
        >
          {title}
        </h2>
        <AnimatePresence initial={false}>
          {showTop && (
            <m.button
              key="toc-back-to-top"
              type="button"
              initial={{ opacity: 0, y: 4 }}
              animate={{
                opacity: 1,
                y: 0,
                transition: { duration: 0.16, ease: easings.softOut },
              }}
              exit={{
                opacity: 0,
                y: 4,
                transition: { duration: 0.12, ease: easings.exit },
              }}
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
            </m.button>
          )}
        </AnimatePresence>
      </div>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <ol
          ref={listRef}
          className="relative min-h-0 flex-1 space-y-0.5 overflow-y-auto border-l border-border pr-2 pb-5 text-sm [scrollbar-width:thin]"
        >
          <span
            ref={indicatorRef}
            aria-hidden="true"
            data-toc-indicator
            className="pointer-events-none absolute top-0 -left-px z-10 w-[2px] rounded-full bg-primary opacity-0 transition-[transform,height,opacity] duration-[220ms] ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none"
          />
          {entries.map((entry) => {
            const active = entry.id === activeId;
            return (
              <li key={entry.id}>
                <a
                  ref={(node) => {
                    if (node) linkRefs.current.set(entry.id, node);
                    else linkRefs.current.delete(entry.id);
                  }}
                  href={`#${entry.id}`}
                  aria-current={active ? "location" : undefined}
                  className={cx(
                    "clay-focus-ring -ml-px block rounded-r-md border-l-2 border-transparent py-1 leading-snug transition-colors",
                    entry.level >= 3 ? "pl-6" : "pl-3",
                    active
                      ? "font-semibold text-foreground"
                      : "text-muted-foreground hover:border-border hover:text-foreground",
                  )}
                >
                  {entry.label}
                </a>
              </li>
            );
          })}
        </ol>
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-linear-to-t from-[var(--page-canvas)] to-transparent"
        />
      </div>
    </nav>
  );
}

/** Compact controlled collapsible TOC for phones and tablets (< lg) with smooth 0fr<->1fr accordion motion. */
export function MobileTocNav({
  title,
  entries,
}: {
  title: React.ReactNode;
  entries: TocEntry[];
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  if (entries.length <= 1) return null;

  return (
    <div className="rounded-[8px] border border-border bg-card lg:hidden">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((prev) => !prev)}
        className="clay-focus-ring flex w-full cursor-pointer items-center justify-between gap-3 rounded-[8px] px-3.5 py-2.5 text-[13px] font-semibold text-foreground"
      >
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
            "icon-[lucide--chevron-down] size-4 text-muted-foreground transition-transform duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
            open && "rotate-180",
          )}
          aria-hidden
        />
      </button>
      <div
        id={panelId}
        data-open={open ? "true" : "false"}
        aria-hidden={!open}
        className="smooth-accordion-grid"
      >
        <div className="smooth-accordion-inner">
          <ol className="space-y-1 border-t border-border px-4 py-3 text-sm">
            {entries.map((entry) => (
              <li key={entry.id}>
                <a
                  href={`#${entry.id}`}
                  tabIndex={open ? 0 : -1}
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
        </div>
      </div>
    </div>
  );
}
