"use client";

import * as React from "react";
import { cx } from "./utils";

export type GlassButtonGroupSize = "sm" | "md";

const GlassButtonGroupSizeContext =
  React.createContext<GlassButtonGroupSize>("sm");

export interface GlassButtonGroupProps extends React.HTMLAttributes<HTMLDivElement> {
  size?: GlassButtonGroupSize;
}

const groupSizeClass: Record<GlassButtonGroupSize, string> = {
  sm: "h-8",
  md: "h-10",
};

/** Pill container grouping adjacent optical-glass actions on one height plane. */
export function GlassButtonGroup({
  size = "sm",
  className,
  children,
  ...props
}: GlassButtonGroupProps) {
  return (
    <GlassButtonGroupSizeContext.Provider value={size}>
      <div
        role="group"
        className={cx("glass-group", groupSizeClass[size], className)}
        {...props}
      >
        {children}
      </div>
    </GlassButtonGroupSizeContext.Provider>
  );
}

export interface GlassButtonGroupItemProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  active?: boolean;
  iconOnly?: boolean;
}

const itemHeightClass: Record<GlassButtonGroupSize, string> = {
  sm: "h-[26px] text-[12.5px]",
  md: "h-[34px] text-[13px]",
};

const itemPadClass: Record<GlassButtonGroupSize, string> = {
  sm: "px-2.5",
  md: "px-3.5",
};

const itemIconClass: Record<GlassButtonGroupSize, string> = {
  sm: "w-[28px] px-0",
  md: "w-[34px] px-0",
};

/** Individual segment button inside a `GlassButtonGroup`. */
export const GlassButtonGroupItem = React.forwardRef<
  HTMLButtonElement,
  GlassButtonGroupItemProps
>(function GlassButtonGroupItem(
  { active, iconOnly = false, type = "button", className, children, ...props },
  ref,
) {
  const size = React.useContext(GlassButtonGroupSizeContext);
  const isActive = active ?? props["aria-pressed"] === true;

  return (
    <button
      ref={ref}
      type={type}
      className={cx(
        "clay-focus-ring inline-flex items-center justify-center gap-1.5 rounded-full leading-none whitespace-nowrap select-none transition-[background-color,color,box-shadow,transform] duration-150 active:scale-[0.96] disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:bg-transparent disabled:hover:text-muted-foreground disabled:active:scale-100",
        itemHeightClass[size],
        iconOnly ? itemIconClass[size] : itemPadClass[size],
        isActive
          ? "bg-card font-semibold text-foreground [box-shadow:var(--glass-active-shadow)]"
          : "bg-transparent font-medium text-muted-foreground hover:bg-muted hover:text-foreground",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
});

/** Thin hairline separator between items inside a `GlassButtonGroup`. */
export function GlassButtonGroupSeparator({
  className,
}: {
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cx("mx-0.5 h-3.5 w-px shrink-0 bg-border-strong", className)}
    />
  );
}
