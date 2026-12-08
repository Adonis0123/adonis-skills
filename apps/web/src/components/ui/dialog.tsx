// code-inspector-disable
"use client";

import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { cx } from "./utils";

export const GlassDialog = DialogPrimitive.Root;
export const GlassDialogTrigger = DialogPrimitive.Trigger;
export const GlassDialogTitle = DialogPrimitive.Title;
export const GlassDialogDescription = DialogPrimitive.Description;

export interface GlassDialogContentProps extends React.ComponentPropsWithoutRef<
  typeof DialogPrimitive.Content
> {
  placement?: "center" | "top";
}

export const GlassDialogContent = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Content>,
  GlassDialogContentProps
>(function GlassDialogContent(
  { className, children, placement = "center", ...props },
  ref,
) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="v6-overlay-fade fixed inset-0 z-50 bg-overlay backdrop-blur-[4px]" />
      <DialogPrimitive.Content
        ref={ref}
        className={cx(
          "glass-panel v6-dialog-pop fixed left-1/2 z-50 flex w-[min(94vw,40rem)] -translate-x-1/2 flex-col rounded-[22px] outline-none",
          placement === "top"
            ? "top-[6vh] sm:top-[10vh]"
            : "top-1/2 -translate-y-1/2",
          className,
        )}
        {...props}
      >
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
});

export const GlassDrawerContent = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content>
>(function GlassDrawerContent({ className, children, ...props }, ref) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="v6-overlay-fade fixed inset-0 z-50 bg-overlay backdrop-blur-[6px]" />
      <DialogPrimitive.Content
        ref={ref}
        className={cx("v6-drawer", className)}
        {...props}
      >
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
});

export const GlassDialogClose = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Close>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Close>
>(function GlassDialogClose({ className, asChild, ...props }, ref) {
  return (
    <DialogPrimitive.Close
      ref={ref}
      asChild={asChild}
      className={
        asChild
          ? className
          : cx(
              "clay-focus-ring glass-pill h-8 px-3 text-[12px] font-medium text-muted-foreground hover:text-foreground",
              className,
            )
      }
      {...props}
    />
  );
});
