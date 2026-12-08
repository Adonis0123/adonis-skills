"use client";

import {
  type MouseEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { useLingui } from "@lingui/react/macro";
import { toast } from "@/components/ui/toast";
import { playBeamLapAround } from "@/components/motion/beam-lap";
import { HoverFx } from "@/components/motion/hover-fx";
import { IconSwap } from "@/components/motion/press-scale";
import { useCopyTarget } from "@/components/motion/use-copy-target";
import { cx } from "@/components/ui/utils";
import { type ClipboardDeps, copyTextToClipboard } from "@/lib/clipboard";

export { type ClipboardDeps, copyTextToClipboard };

const COPIED_RESET_MS = 2000;

export type CopyStatus = "idle" | "copied" | "failed";

/** Clipboard copy with a transient `copied` / `failed` status that resets after 2s. */
export function useCopyToClipboard(resetMs = COPIED_RESET_MS) {
  const [status, setStatus] = useState<CopyStatus>("idle");
  const timerRef = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timerRef.current), []);

  const reset = useCallback(() => {
    window.clearTimeout(timerRef.current);
    setStatus("idle");
  }, []);

  const copy = useCallback(
    async (text: string) => {
      const ok = await copyTextToClipboard(text);
      window.clearTimeout(timerRef.current);
      setStatus(ok ? "copied" : "failed");
      timerRef.current = window.setTimeout(() => setStatus("idle"), resetMs);
      return ok;
    },
    [resetMs],
  );

  return {
    status,
    copied: status === "copied",
    failed: status === "failed",
    copy,
    reset,
  };
}

interface CopyInstallCommandButtonProps {
  command: string;
  /** `solid`: leaf primary fill (featured cards). `outline`: quiet card button. */
  variant?: "solid" | "outline";
  /** Hide the visible label below the `sm` breakpoint; the aria-label still names the action. */
  iconOnlyOnMobile?: boolean;
  preventLinkNavigation?: boolean;
  /** Accessible name, e.g. "Copy install command for Commit Writer". */
  label?: string;
  /** The keyboard button of a whole-box copy target (CopyCommandBox), which clicks it. */
  copyTarget?: boolean;
  className?: string;
}

/** Copy button with a short visible label ("Copy" / "Copied") and a live announcement. */
export function CopyInstallCommandButton({
  command,
  variant = "solid",
  iconOnlyOnMobile = false,
  preventLinkNavigation = false,
  label,
  copyTarget = false,
  className,
}: CopyInstallCommandButtonProps) {
  const { t } = useLingui();
  const { status, copied, failed, copy } = useCopyToClipboard();

  const onCopy = (event: MouseEvent<HTMLButtonElement>) => {
    if (preventLinkNavigation) {
      event.preventDefault();
      event.stopPropagation();
    }
    const button = event.currentTarget;
    // Success runs one lap of the beam round the card or box around the button, if it has one.
    void copy(command).then((ok) => {
      if (ok) {
        playBeamLapAround(button);
        toast.success(
          t({
            id: "toast.commandCopied",
            message: "Install command copied",
          }),
        );
      }
    });
  };

  const iconClass = {
    idle: "icon-[lucide--copy]",
    copied: "icon-[lucide--check]",
    failed: "icon-[lucide--circle-alert]",
  }[status];

  // All three labels share one grid cell so the button keeps the widest label's width.
  const labelClass = (visible: boolean) =>
    cx(
      "col-start-1 row-start-1 transition-opacity duration-150",
      visible ? "opacity-100" : "opacity-0",
    );

  return (
    <>
      <button
        type="button"
        data-copy-target={copyTarget || undefined}
        onClick={onCopy}
        aria-label={
          label ?? t({ id: "copyCommand.aria.copy", message: "Copy command" })
        }
        className={cx(
          "copy-button clay-focus-ring",
          variant === "solid"
            ? "copy-button--solid"
            : "copy-button--outline prism-chip",
          failed && "copy-button--failed",
          className,
        )}
      >
        {/* Copy -> check pops in place; the box keeps its size so the label never shifts. */}
        <IconSwap swapKey={status} className="size-3.5 shrink-0">
          <span
            className={cx(iconClass, copied && "prism-check-pop", "size-3.5")}
          />
        </IconSwap>
        <span
          className={cx(
            "grid justify-items-start",
            iconOnlyOnMobile && "max-sm:hidden",
          )}
          aria-hidden
        >
          <span className={labelClass(status === "idle")}>
            {t({ id: "copyCommand.label.copy", message: "Copy" })}
          </span>
          <span className={labelClass(copied)}>
            {t({ id: "copyCommand.label.copied", message: "Copied" })}
          </span>
          <span className={labelClass(failed)}>
            {t({ id: "copyCommand.label.failed", message: "Failed" })}
          </span>
        </span>
      </button>
      <span className="sr-only" aria-live="polite">
        {copied && t({ id: "copyCommand.live.copied", message: "Copied" })}
        {failed &&
          t({
            id: "copyCommand.live.failed",
            message: "Copy failed. Select the command and copy it manually.",
          })}
      </span>
    </>
  );
}

/** Clicks the box's own copy button (`[data-copy-target]`), which owns the copy, its label, live region and lap. */
export function clickCopyTarget(
  box: Pick<ParentNode, "querySelector"> | null | undefined,
) {
  box?.querySelector<HTMLButtonElement>("[data-copy-target]")?.click();
}

/**
 * Makes a box with a `CopyInstallCommandButton copyTarget` inside a whole-box
 * copy target (useCopyTarget): a click anywhere on it presses that button,
 * unless text in it is selected; the button stays for the keyboard. Hover
 * shows the beam and dots (effects-hover.css); the button's success plays the
 * lap round this box (`playBeamLapAround`).
 */
export function CopyCommandBox({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const onCopy = useCallback(() => clickCopyTarget(boxRef.current), []);
  const copyTarget = useCopyTarget(onCopy);

  return (
    <div
      ref={boxRef}
      {...copyTarget}
      className={cx("fx-surface fx-copy", className)}
    >
      <HoverFx />
      {children}
    </div>
  );
}
