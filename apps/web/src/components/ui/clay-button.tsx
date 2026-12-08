"use client";

import * as React from "react";
import {
  GlassButton,
  type GlassButtonProps,
  type GlassButtonVariant,
} from "./glass-button";

export type ClayButtonVariant =
  | "primary"
  | "secondary"
  | "blue"
  | "ghost"
  | "outline";
export type ClayButtonSize = "sm" | "md" | "lg" | "icon";

const variantMap: Record<ClayButtonVariant, GlassButtonVariant> = {
  primary: "tinted",
  blue: "tinted",
  secondary: "default",
  outline: "default",
  ghost: "default",
};

export interface ClayButtonProps extends Omit<
  GlassButtonProps,
  "size" | "variant"
> {
  asChild?: boolean;
  variant?: ClayButtonVariant;
  size?: ClayButtonSize;
}

export const ClayButton = React.forwardRef<HTMLButtonElement, ClayButtonProps>(
  function ClayButton(
    { variant = "primary", size = "md", asChild = false, children, ...props },
    ref,
  ) {
    return (
      <GlassButton
        ref={ref}
        asChild={asChild}
        variant={variantMap[variant]}
        size={size}
        {...props}
      >
        {children}
      </GlassButton>
    );
  },
);
