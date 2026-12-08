"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { m } from "motion/react";
import { easings } from "./tokens";

/**
 * Animates height smoothly whenever its content changes size (e.g., switching
 * install tabs or toggling Ask your AI). Uses ResizeObserver on an inner box
 * without applying scale transforms, so GlassTabs geometry stays untouched.
 */
export function AutoHeight({
  children,
  className,
  duration = 0.22,
}: {
  children: ReactNode;
  className?: string;
  duration?: number;
}) {
  const innerRef = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | "auto">("auto");
  const [animating, setAnimating] = useState(false);

  useEffect(() => {
    const node = innerRef.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    let mounted = false;
    const ro = new ResizeObserver((entries) => {
      const next = Math.ceil(
        entries[0]?.contentRect.height ?? node.offsetHeight,
      );
      if (next <= 0) return;
      if (!mounted) {
        mounted = true;
        setHeight(next);
        return;
      }
      setHeight((prev) => (prev === next ? prev : next));
    });
    ro.observe(node);
    return () => ro.disconnect();
  }, []);

  return (
    <m.div
      className={className}
      initial={false}
      animate={{ height }}
      transition={{ duration, ease: easings.softOut }}
      onAnimationStart={() => setAnimating(true)}
      onAnimationComplete={() => setAnimating(false)}
      style={{ overflow: animating ? "hidden" : "visible" }}
    >
      <div ref={innerRef}>{children}</div>
    </m.div>
  );
}
