"use client";

import * as React from "react";
import { cx } from "./utils";

export interface GlassInputProps extends Omit<
  React.InputHTMLAttributes<HTMLInputElement>,
  "size" | "value"
> {
  size?: "sm" | "md";
  value?: string;
  onValueChange?: (value: string) => void;
  clearLabel?: string;
  start?: React.ReactNode;
  end?: React.ReactNode;
}

const wrapperSizeClass = {
  sm: "h-8 px-3",
  md: "h-10 px-3.5",
} as const;

/** Pill-shaped optical glass search/input field with start/end slots and clear button. */
export const GlassInput = React.forwardRef<HTMLInputElement, GlassInputProps>(
  function GlassInput(
    {
      size = "md",
      value = "",
      onValueChange,
      onChange,
      clearLabel = "Clear",
      start,
      end,
      className,
      ...inputProps
    },
    ref,
  ) {
    return (
      <div className={cx("glass-input", wrapperSizeClass[size], className)}>
        {start}
        <input
          ref={ref}
          value={value}
          onChange={(event) => {
            onChange?.(event);
            onValueChange?.(event.target.value);
          }}
          className="min-w-0 flex-1 appearance-none border-0 bg-transparent text-[13.5px] leading-none text-foreground outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
          {...inputProps}
        />
        {value ? (
          <button
            type="button"
            aria-label={clearLabel}
            onClick={() => onValueChange?.("")}
            className="clay-focus-ring grid size-6 shrink-0 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <span className="icon-[lucide--x] size-3.5" aria-hidden />
          </button>
        ) : (
          end
        )}
      </div>
    );
  },
);
