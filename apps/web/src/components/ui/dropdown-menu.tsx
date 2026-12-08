// code-inspector-disable
"use client";

import * as React from "react";
import * as DropdownMenuPrimitive from "@radix-ui/react-dropdown-menu";
import { cx } from "./utils";

export const GlassDropdownMenu = DropdownMenuPrimitive.Root;
export const GlassDropdownMenuTrigger = DropdownMenuPrimitive.Trigger;

export const GlassDropdownMenuContent = React.forwardRef<
  React.ComponentRef<typeof DropdownMenuPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DropdownMenuPrimitive.Content>
>(function GlassDropdownMenuContent(
  { className, sideOffset = 8, ...props },
  ref,
) {
  return (
    <DropdownMenuPrimitive.Portal>
      <DropdownMenuPrimitive.Content
        ref={ref}
        sideOffset={sideOffset}
        className={cx(
          "v6-dropdown-pop z-50 min-w-[10.5rem] origin-[var(--radix-dropdown-menu-content-transform-origin)] overflow-hidden rounded-[18px] border border-[var(--glass-line-hover)] bg-transparent p-1.5 text-popover-foreground [background-image:var(--glass-drawer-bg)] [box-shadow:var(--glass-floating-shadow)] backdrop-blur-[24px] backdrop-saturate-[180%] outline-none",
          className,
        )}
        {...props}
      />
    </DropdownMenuPrimitive.Portal>
  );
});

export const GlassDropdownMenuItem = React.forwardRef<
  React.ComponentRef<typeof DropdownMenuPrimitive.Item>,
  React.ComponentPropsWithoutRef<typeof DropdownMenuPrimitive.Item>
>(function GlassDropdownMenuItem({ className, ...props }, ref) {
  return (
    <DropdownMenuPrimitive.Item
      ref={ref}
      className={cx(
        "clay-focus-ring relative flex cursor-pointer items-center gap-2 rounded-[12px] px-3 py-2 text-[13px] font-medium text-foreground outline-none select-none transition-colors data-[highlighted]:bg-accent data-[highlighted]:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-45",
        className,
      )}
      {...props}
    />
  );
});
