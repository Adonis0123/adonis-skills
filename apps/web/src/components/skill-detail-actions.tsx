"use client";

import { useEffect, useState } from "react";
import { Trans } from "@lingui/react/macro";
import { IconSwap } from "@/components/motion/press-scale";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { GlassButton } from "@/components/ui/glass-button";
import { cx } from "@/components/ui/utils";

/** Compact batch toggle placed in the skill detail install panel. */
export function SkillDetailBatchButton({ slug }: { slug: string }) {
  const { isSelected, toggleSkill } = useCatalogWorkbench();
  const picked = isSelected(slug);

  return (
    <GlassButton
      type="button"
      size="md"
      variant={picked ? "accent" : "default"}
      aria-pressed={picked}
      onClick={() => toggleSkill(slug)}
      className="mt-3 w-full"
    >
      <span className="inline-flex items-center gap-1.5">
        <IconSwap swapKey={picked ? "picked" : "idle"} className="size-4">
          <span
            className={cx(
              picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
              "size-4",
            )}
            aria-hidden
          />
        </IconSwap>
        {picked ? (
          <Trans id="skillDetail.batch.added">Added to batch install</Trans>
        ) : (
          <Trans id="skillDetail.batch.add">Add to batch install</Trans>
        )}
      </span>
    </GlassButton>
  );
}

/** Subtle 2px reading progress bar pinned at the top edge on long detail pages. */
export function ReadingProgressBar() {
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const doc = document.documentElement;
      const total = doc.scrollHeight - window.innerHeight;
      if (total <= 120) {
        setProgress(0);
        return;
      }
      setProgress(Math.min(1, Math.max(0, window.scrollY / total)));
    };
    const schedule = () => {
      if (frame === 0) frame = window.requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      if (frame !== 0) window.cancelAnimationFrame(frame);
    };
  }, []);

  const visible = progress > 0.01;

  return (
    <div
      aria-hidden
      data-visible={visible ? "true" : "false"}
      className={cx(
        "pointer-events-none fixed inset-x-0 top-0 z-50 h-[2px] bg-transparent transition-opacity duration-150 motion-reduce:transition-none",
        visible ? "opacity-100" : "opacity-0",
      )}
    >
      <div
        className="h-full origin-left bg-primary transition-transform duration-75 motion-reduce:transition-none"
        style={{ transform: `scaleX(${progress})` }}
      />
    </div>
  );
}
