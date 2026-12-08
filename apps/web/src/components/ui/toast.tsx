"use client";

import { useLingui } from "@lingui/react/macro";
import { AnimatePresence, usePresence } from "motion/react";
import { useEffect, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { cx } from "./utils";

interface ToastEntry {
  id: number;
  message: string;
  tone: "success" | "error" | "info";
}

const TOAST_TTL_MS = 2200;
const TOAST_EXIT_FALLBACK_MS = 220;
const EMPTY_TOASTS: readonly ToastEntry[] = [];
const noopSubscribe = () => () => {};

let nextToastId = 1;
let entries: ToastEntry[] = [];
let dismissTimer: number | null = null;
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

function dismissToast(id: number) {
  const next = entries.filter((entry) => entry.id !== id);
  if (next.length === entries.length) return;
  entries = next;
  emit();
}

function pushToast(message: string, tone: ToastEntry["tone"]) {
  if (typeof window === "undefined") return;
  if (dismissTimer !== null) {
    window.clearTimeout(dismissTimer);
    dismissTimer = null;
  }
  const id = nextToastId++;
  entries = [{ id, message, tone }];
  emit();
  dismissTimer = window.setTimeout(() => {
    dismissTimer = null;
    dismissToast(id);
  }, TOAST_TTL_MS);
}

export const toast = {
  success: (message: string) => pushToast(message, "success"),
  error: (message: string) => pushToast(message, "error"),
  info: (message: string) => pushToast(message, "info"),
};

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getSnapshot(): readonly ToastEntry[] {
  return entries;
}

function getServerSnapshot(): readonly ToastEntry[] {
  return EMPTY_TOASTS;
}

/**
 * Single toast item driven by CSS `forwards` keyframes + `usePresence()`.
 * Keeping the motion wrapper separate from `.glass-pill` avoids CSS transition
 * conflict, and `forwards` holds `opacity: 0` cleanly until unmount.
 */
function ToastItem({ item }: { item: ToastEntry }) {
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
    const timer = window.setTimeout(safeToRemove, TOAST_EXIT_FALLBACK_MS);
    return () => window.clearTimeout(timer);
  }, [isPresent, safeToRemove]);

  return (
    <div
      role="status"
      data-toast-state={isPresent ? "enter" : "exit"}
      onAnimationEnd={(event) => {
        if (!isPresent && event.target === event.currentTarget) {
          safeToRemove();
        }
      }}
      className={cx(
        "col-start-1 row-start-1 max-w-full transition-none",
        isPresent ? "v6-toast-enter" : "v6-toast-exit pointer-events-none",
      )}
    >
      <div
        className={cx(
          "glass-pill pointer-events-auto h-9 max-w-full px-3.5 text-[13px] font-medium text-foreground [background-image:var(--glass-drawer-bg)] [box-shadow:var(--glass-ring),var(--glass-floating-shadow)] backdrop-blur-[24px] backdrop-saturate-[180%]",
          item.tone === "error" && "glass-pill--danger",
        )}
      >
        <span
          className={cx(
            {
              success: "icon-[lucide--check] text-link",
              error: "icon-[lucide--circle-alert] text-danger-text",
              info: "icon-[lucide--info] text-link",
            }[item.tone],
            "size-4 shrink-0",
          )}
          aria-hidden
        />
        <span className="min-w-0 truncate">{item.message}</span>
      </div>
    </div>
  );
}

/** Persistent Portal optical-glass toast anchored top-center with smooth enter & zero-flash exit. */
export function OpticalToaster({
  "aria-label": ariaLabel,
}: {
  "aria-label"?: string;
}) {
  const { t } = useLingui();
  const mounted = useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );
  const active = useSyncExternalStore(
    subscribe,
    getSnapshot,
    getServerSnapshot,
  );

  if (!mounted || typeof document === "undefined") return null;

  return createPortal(
    <div
      role="region"
      aria-live="polite"
      aria-label={
        ariaLabel ?? t({ id: "toaster.ariaLabel", message: "Notifications" })
      }
      className="pointer-events-none fixed top-[68px] left-1/2 z-[70] grid w-[min(calc(100vw-32px),380px)] -translate-x-1/2 justify-items-center"
    >
      <AnimatePresence initial={false}>
        {active.map((item) => (
          <ToastItem key={item.id} item={item} />
        ))}
      </AnimatePresence>
    </div>,
    document.body,
  );
}

export const GlassToaster = OpticalToaster;
