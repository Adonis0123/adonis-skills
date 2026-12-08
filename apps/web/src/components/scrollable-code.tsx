"use client";

import { type ReactNode, useCallback, useEffect, useRef } from "react";
import { cx } from "@/components/ui/utils";

interface ScrollableCodeProps {
  children: ReactNode;
  className?: string;
  codeClassName?: string;
  "data-testid"?: string;
}

/**
 * Horizontally scrollable inline command container that adds a subtle 22px
 * edge fade only while text overflows that edge, preventing hard mid-letter clipping.
 */
export function ScrollableCode({
  children,
  className,
  codeClassName,
  "data-testid": dataTestId,
}: ScrollableCodeProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  const measure = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const overflowing = el.scrollWidth - el.clientWidth > 1;
    const left = overflowing && el.scrollLeft > 1;
    const right =
      overflowing && el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
    if (left) el.dataset.fadeLeft = "true";
    else delete el.dataset.fadeLeft;
    if (right) el.dataset.fadeRight = "true";
    else delete el.dataset.fadeRight;
  }, []);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, [measure, children]);

  return (
    <div
      ref={scrollRef}
      onScroll={measure}
      className={cx(
        "code-fade-scroll min-w-0 flex-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
        className,
      )}
    >
      <code
        data-testid={dataTestId}
        className={cx(
          "block w-max min-w-full font-mono whitespace-nowrap text-foreground",
          codeClassName,
        )}
      >
        {children}
      </code>
    </div>
  );
}
