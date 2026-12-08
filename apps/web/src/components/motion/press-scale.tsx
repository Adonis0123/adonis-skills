"use client";

import {
  AnimatePresence,
  m,
  usePresence,
  type HTMLMotionProps,
} from "motion/react";
import { useEffect, useState, type ReactNode, type Ref } from "react";
import { durations, easings, offsets, springs } from "./tokens";

/**
 * Micro-interactions for buttons and chips. Transforms only, so layout flow
 * never changes and focus-visible outlines (drawn outside the box) are not
 * clipped. Hover only fires for mouse pointers (motion filters touch).
 * Reduced motion: global `MotionConfig reducedMotion="user"` turns transforms off.
 */

/** Spread onto any existing `m.*` element. */
export const pressMotionProps = {
  whileHover: { y: offsets.hoverLift },
  whileTap: { scale: offsets.tapScale, y: 0 },
  transition: springs.press,
} as const satisfies Pick<
  HTMLMotionProps<"button">,
  "whileHover" | "whileTap" | "transition"
>;

export interface PressScaleProps {
  children: ReactNode;
  className?: string;
  /** "inline" (default) wraps a single button/chip; "block" for full-width buttons. */
  display?: "inline" | "block";
  /** Disable hover lift (e.g. chips inside a dense row). Tap scale stays. */
  noLift?: boolean;
  ref?: Ref<HTMLSpanElement>;
}

/**
 * Wraps an existing interactive element (ClayButton, chip, link) so it lifts
 * on hover and compresses on tap. The wrapper is a span, so the child keeps
 * its own semantics, focus ring and click handling.
 */
export function PressScale({
  children,
  className,
  display = "inline",
  ref,
}: PressScaleProps) {
  return (
    <m.span
      ref={ref}
      // `.press-scale` lets custom.css switch off the child's own CSS hover/press transforms.
      className={className ? `press-scale ${className}` : "press-scale"}
      style={{ display: display === "block" ? "flex" : "inline-flex" }}
      // motion adds tabIndex=0 to elements with whileTap; the child is the real
      // focus target, so keep the wrapper out of the tab order.
      tabIndex={-1}
      whileTap={pressMotionProps.whileTap}
      transition={{ duration: durations.fast, ease: easings.standard }}
    >
      {children}
    </m.span>
  );
}

const ICON_EXIT_FALLBACK_MS = 200;

function IconSwapLayer({
  children,
  animateEnter,
  rotate,
}: {
  children: ReactNode;
  animateEnter: boolean;
  rotate: boolean;
}) {
  const [isPresent, safeToRemove] = usePresence();

  useEffect(() => {
    if (isPresent) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      safeToRemove();
      return;
    }
    const timer = window.setTimeout(safeToRemove, ICON_EXIT_FALLBACK_MS);
    return () => window.clearTimeout(timer);
  }, [isPresent, safeToRemove]);

  const animClass = !isPresent
    ? rotate
      ? "v6-icon-rotate-exit"
      : "v6-icon-exit"
    : animateEnter
      ? rotate
        ? "v6-icon-rotate-enter"
        : "v6-icon-enter"
      : undefined;

  return (
    <span
      data-icon-state={isPresent ? "enter" : "exit"}
      onAnimationEnd={(event) => {
        if (!isPresent && event.target === event.currentTarget) {
          safeToRemove();
        }
      }}
      className={animClass}
      style={{ gridArea: "1 / 1", display: "inline-flex" }}
    >
      {children}
    </span>
  );
}

export interface IconSwapProps {
  /** Changing this key swaps the icon (e.g. "idle" -> "done" after copying). */
  swapKey: string;
  children: ReactNode;
  className?: string;
  /** Add subtle rotation during crossfade (e.g. menu <-> close). */
  rotate?: boolean;
}

/**
 * Cross-fades between icons with CSS `forwards` keyframes + `usePresence()`.
 * Holds `opacity: 0` cleanly until unmount (no WAAPI last-frame flash-back),
 * while inline-grid stacking keeps button width completely stable.
 */
export function IconSwap({
  swapKey,
  children,
  className,
  rotate = false,
}: IconSwapProps) {
  const [prevKey, setPrevKey] = useState(swapKey);
  const [hasSwapped, setHasSwapped] = useState(false);

  if (swapKey !== prevKey) {
    setPrevKey(swapKey);
    if (!hasSwapped) setHasSwapped(true);
  }

  return (
    <span
      className={className}
      style={{ display: "inline-grid", placeItems: "center" }}
      aria-hidden="true"
    >
      <AnimatePresence initial={false}>
        <IconSwapLayer key={swapKey} animateEnter={hasSwapped} rotate={rotate}>
          {children}
        </IconSwapLayer>
      </AnimatePresence>
    </span>
  );
}
