"use client";

import * as React from "react";
import { cx } from "./utils";

export type GlassButtonVariant = "default" | "tinted" | "accent" | "danger";
export type GlassButtonSize = "sm" | "md" | "lg" | "icon";

const variantClassMap: Record<GlassButtonVariant, string> = {
  default: "",
  tinted: "glass-pill--tinted",
  accent: "glass-pill--accent",
  danger: "glass-pill--danger",
};

const sizeClassMap: Record<GlassButtonSize, string> = {
  sm: "h-8 px-3.5 text-[13px]",
  md: "h-10 px-4 text-[13.5px]",
  lg: "h-12 px-5 text-[14px]",
  icon: "size-8 px-0 text-[13px]",
};

export interface GlassButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: GlassButtonVariant;
  size?: GlassButtonSize;
  asChild?: boolean;
}

/** Pure-CSS Optical Liquid Glass pill button with optional `asChild` delegation. */
export const GlassButton = React.forwardRef<
  HTMLButtonElement,
  GlassButtonProps
>(function GlassButton(
  {
    variant = "default",
    size = "sm",
    asChild = false,
    className,
    children,
    type = "button",
    ...props
  },
  ref,
) {
  const classes = cx(
    "clay-focus-ring glass-pill",
    sizeClassMap[size],
    variantClassMap[variant],
    className,
  );

  if (asChild) {
    const validChildren = React.Children.toArray(children).filter(
      (node): node is React.ReactElement<Record<string, unknown>> =>
        React.isValidElement(node) &&
        (node.type as { name?: string })?.name !== "CodeInspectorEmptyElement",
    );
    if (validChildren.length === 1) {
      const child = validChildren[0];
      const childClassName =
        typeof child.props.className === "string"
          ? child.props.className
          : undefined;
      const childOnClick =
        typeof child.props.onClick === "function"
          ? (child.props.onClick as React.MouseEventHandler<HTMLElement>)
          : undefined;
      const propOnClick = props.onClick as
        | React.MouseEventHandler<HTMLElement>
        | undefined;

      return React.cloneElement(child, {
        ...props,
        className: cx(classes, childClassName),
        onClick:
          propOnClick || childOnClick
            ? (event: React.MouseEvent<HTMLElement>) => {
                propOnClick?.(event);
                childOnClick?.(event);
              }
            : undefined,
      });
    }
  }

  return (
    <button ref={ref} type={type} className={classes} {...props}>
      {children}
    </button>
  );
});
