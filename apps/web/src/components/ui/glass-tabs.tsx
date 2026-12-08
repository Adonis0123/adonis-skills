"use client";

import { type KeyboardEvent, type ReactNode, useRef } from "react";
import { cx } from "./utils";

export interface GlassTabOption<T extends string> {
  value: T;
  label: ReactNode;
  icon?: ReactNode;
  "aria-label"?: string;
}

export interface GlassTabsProps<T extends string> {
  options: readonly GlassTabOption<T>[];
  value: T | null;
  onValueChange: (value: T) => void;
  "aria-label": string;
  size?: "sm" | "md";
  className?: string;
}

const containerSizeClass = {
  sm: "h-8 p-[3px]",
  md: "h-10 p-1",
} as const;

const tabSizeClass = {
  sm: "h-[26px] px-3 text-[12.5px] gap-1.5 [&_svg]:size-3.5",
  md: "h-8 px-3.5 text-[13px] gap-1.5 [&_svg]:size-4",
} as const;

/** Segmented pill tabs with crisp resting surface and keyboard arrow support. */
export function GlassTabs<T extends string>({
  options,
  value,
  onValueChange,
  size = "md",
  className,
  ...aria
}: GlassTabsProps<T>) {
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (options.length === 0) return;
    const last = options.length - 1;
    const nextIndex = {
      ArrowRight: selectedIndex === last ? 0 : selectedIndex + 1,
      ArrowLeft: selectedIndex === 0 ? last : selectedIndex - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (nextIndex === undefined) return;
    event.preventDefault();
    const target = options[nextIndex];
    onValueChange(target.value);
    itemRefs.current[nextIndex]?.focus();
  };

  return (
    <div
      role="radiogroup"
      aria-label={aria["aria-label"]}
      onKeyDown={onKeyDown}
      className={cx(
        "inline-flex items-center gap-0.5 rounded-full bg-muted",
        containerSizeClass[size],
        className,
      )}
    >
      {options.map((option, index) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            ref={(node) => {
              itemRefs.current[index] = node;
            }}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-label={option["aria-label"]}
            tabIndex={selected ? 0 : -1}
            onClick={() => onValueChange(option.value)}
            className={cx(
              "clay-focus-ring inline-flex cursor-pointer items-center justify-center rounded-full leading-none whitespace-nowrap select-none transition-[background-color,color,box-shadow] duration-150",
              tabSizeClass[size],
              selected
                ? "bg-card font-semibold text-foreground [box-shadow:var(--glass-active-shadow)]"
                : "bg-transparent font-medium text-muted-foreground hover:text-foreground",
            )}
          >
            {option.icon && (
              <span className="flex shrink-0">{option.icon}</span>
            )}
            {option.label !== undefined &&
              option.label !== null &&
              option.label !== "" && <span>{option.label}</span>}
          </button>
        );
      })}
    </div>
  );
}
