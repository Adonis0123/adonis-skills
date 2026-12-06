"use client";

import { useEffect, useState } from "react";
import { Trans } from "@lingui/react/macro";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";

/** Compact batch toggle placed in the skill detail install panel. */
export function SkillDetailBatchButton({ slug }: { slug: string }) {
  const { isSelected, toggleSkill } = useCatalogWorkbench();
  const picked = isSelected(slug);

  return (
    <button
      type="button"
      aria-pressed={picked}
      onClick={() => toggleSkill(slug)}
      className={cx(
        "clay-focus-ring mt-3 inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-[8px] border text-[13px] font-medium transition-colors",
        picked
          ? "border-tint-border bg-accent font-semibold text-accent-foreground"
          : "border-border bg-card text-foreground hover:border-border-strong hover:text-link",
      )}
    >
      <span
        className={cx(
          picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
          "size-4",
        )}
        aria-hidden
      />
      {picked ? (
        <Trans id="skillDetail.batch.added">Added to batch install</Trans>
      ) : (
        <Trans id="skillDetail.batch.add">Add to batch install</Trans>
      )}
    </button>
  );
}

/** Subtle 2px reading progress bar pinned under the sticky header on long skill pages. */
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

  if (progress <= 0.01) return null;

  return (
    <div
      aria-hidden
      className="pointer-events-none fixed top-[56px] right-0 left-0 z-30 h-[2px] bg-transparent"
    >
      <div
        className="h-full origin-left bg-primary transition-transform duration-75 motion-reduce:transition-none"
        style={{ transform: `scaleX(${progress})` }}
      />
    </div>
  );
}
