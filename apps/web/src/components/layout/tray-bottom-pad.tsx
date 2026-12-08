"use client";

import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";

/** Smoothly reserves bottom scroll clearance whenever the fixed Dynamic Island dock is visible. */
export function TrayBottomPad() {
  const { selectedSlugs, trayExpanded } = useCatalogWorkbench();
  const visible = selectedSlugs.length > 0;

  return (
    <div
      aria-hidden="true"
      data-tray-bottom-pad
      className={cx(
        "shrink-0 transition-[height] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] motion-reduce:transition-none",
        !visible ? "h-0" : trayExpanded ? "h-96 sm:h-72" : "h-24",
      )}
    />
  );
}
