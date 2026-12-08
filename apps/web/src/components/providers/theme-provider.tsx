"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";
import { useEffect, useState } from "react";

type AppThemeProviderProps = Readonly<{
  children: React.ReactNode;
}>;

/** Increments in rAF when `<html class>` or `data-theme` changes so GlassTabs/GlassLens repaint cleanly. */
export function useThemeRevision(): number {
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const root = document.documentElement;
    const readSig = () =>
      `${root.classList.contains("dark") ? "dark" : "light"}|${root.getAttribute("data-theme") ?? ""}`;
    let prev = readSig();
    let rafId = 0;

    const observer = new MutationObserver(() => {
      const next = readSig();
      if (next === prev) return;
      prev = next;
      window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        setRevision((v) => v + 1);
      });
    });

    observer.observe(root, {
      attributes: true,
      attributeFilter: ["class", "data-theme"],
    });
    return () => {
      observer.disconnect();
      window.cancelAnimationFrame(rafId);
    };
  }, []);

  return revision;
}

export function ThemeProvider({
  children,
}: AppThemeProviderProps): React.ReactElement {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="light"
      enableSystem={false}
      disableTransitionOnChange
    >
      {children}
    </NextThemesProvider>
  );
}
