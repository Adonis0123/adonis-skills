"use client";

import { useLingui } from "@lingui/react/macro";
import { useTheme } from "next-themes";
import { runViewTransition } from "@/components/motion/view-transition";
import { GlassButtonGroupItem } from "@/components/ui/glass-button-group";
import { ClayButton } from "@/components/ui";
import { cx } from "@/components/ui/utils";

interface ThemeToggleProps {
  /** Show the action text next to the icon (mobile sheet). Icon-only otherwise. */
  showLabel?: boolean;
  buttonClassName?: string;
}

function readIsDark(resolvedTheme: string | undefined): boolean {
  if (typeof document !== "undefined") {
    return document.documentElement.classList.contains("dark");
  }
  return resolvedTheme === "dark";
}

function ThemeMorphIcon() {
  return (
    <span
      className="inline-grid size-4 shrink-0 place-items-center"
      aria-hidden="true"
    >
      <span className="icon-[lucide--moon-star] col-start-1 row-start-1 size-4 scale-100 rotate-0 opacity-100 transition-[opacity,rotate,scale,transform] duration-[220ms] ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none dark:scale-75 dark:-rotate-90 dark:opacity-0" />
      <span className="icon-[lucide--sun-medium] col-start-1 row-start-1 size-4 scale-75 rotate-90 opacity-0 transition-[opacity,rotate,scale,transform] duration-[220ms] ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none dark:scale-100 dark:rotate-0 dark:opacity-100" />
    </span>
  );
}

/*
 * Two-state light/dark toggle; both sun and moon share one grid cell for a
 * smooth 220ms rotating crossfade morph, and page switching uses the View
 * Transitions API when available.
 */
export function ThemeToggle({
  showLabel = false,
  buttonClassName,
}: ThemeToggleProps) {
  const { t } = useLingui();
  const { resolvedTheme, setTheme } = useTheme();

  const toDarkLabel = t({
    id: "themeToggle.switchToDark",
    message: "Switch to dark theme",
  });
  const toLightLabel = t({
    id: "themeToggle.switchToLight",
    message: "Switch to light theme",
  });

  const handleToggle = () => {
    const next = readIsDark(resolvedTheme) ? "light" : "dark";
    runViewTransition(() => setTheme(next));
  };

  return (
    <ClayButton
      type="button"
      variant={showLabel ? "secondary" : "outline"}
      size={showLabel ? "sm" : "icon"}
      onClick={handleToggle}
      className={cx(showLabel && "px-3.5 text-xs md:text-sm", buttonClassName)}
    >
      <ThemeMorphIcon />
      <span className={cx("dark:hidden", !showLabel && "sr-only")}>
        {toDarkLabel}
      </span>
      <span className={cx("hidden dark:inline", !showLabel && "dark:sr-only")}>
        {toLightLabel}
      </span>
    </ClayButton>
  );
}

/** Header toolbar-group item for toggling light/dark theme inside a shared GlassButtonGroup. */
export function ThemeToggleGroupItem() {
  const { t } = useLingui();
  const { resolvedTheme, setTheme } = useTheme();

  const toDarkLabel = t({
    id: "themeToggle.switchToDark",
    message: "Switch to dark theme",
  });
  const toLightLabel = t({
    id: "themeToggle.switchToLight",
    message: "Switch to light theme",
  });

  const handleToggle = () => {
    const next = readIsDark(resolvedTheme) ? "light" : "dark";
    runViewTransition(() => setTheme(next));
  };

  return (
    <GlassButtonGroupItem
      onClick={handleToggle}
      className="!px-2.5 text-muted-foreground hover:text-foreground"
    >
      <ThemeMorphIcon />
      <span className="sr-only dark:hidden">{toDarkLabel}</span>
      <span className="hidden dark:inline dark:sr-only">{toLightLabel}</span>
    </GlassButtonGroupItem>
  );
}
