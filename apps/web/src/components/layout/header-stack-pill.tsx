"use client";

import { useState } from "react";
import { AnimatePresence, m } from "motion/react";
import { useLingui } from "@lingui/react/macro";
import { easings } from "@/components/motion/tokens";
import { GlassButton } from "@/components/ui/glass-button";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { resolveLocaleValue } from "@/i18n/config";

export function HeaderStackPill() {
  const { i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { selectedSlugs, trayExpanded, toggleTrayExpanded } =
    useCatalogWorkbench();
  const count = selectedSlugs.length;
  const [prevCount, setPrevCount] = useState(count);
  const [dir, setDir] = useState<1 | -1>(1);

  if (count !== prevCount) {
    if (count > 0 && prevCount > 0) {
      setDir(count > prevCount ? 1 : -1);
    }
    setPrevCount(count);
  }

  return (
    <AnimatePresence initial={false}>
      {count > 0 && (
        <m.div
          key="header-stack-pill"
          initial={{ opacity: 0, scale: 0.88 }}
          animate={{
            opacity: 1,
            scale: 1,
            transition: { duration: 0.18, ease: easings.softOut },
          }}
          exit={{
            opacity: 0,
            scale: 0.88,
            transition: { duration: 0.14, ease: easings.exit },
          }}
          className="inline-flex shrink-0"
        >
          <GlassButton
            type="button"
            size="sm"
            variant="accent"
            aria-expanded={trayExpanded}
            aria-controls="v6-install-dock"
            onClick={toggleTrayExpanded}
            aria-label={
              locale === "zh"
                ? `查看已选清单（${count} 项）`
                : `Inspect install stack (${count} selected)`
            }
            className="gap-1 px-3 font-mono text-[12px] font-semibold"
          >
            <span>{locale === "zh" ? "清单" : "Stack"}</span>
            <span className="relative inline-flex overflow-hidden">
              <AnimatePresence mode="wait" initial={false} custom={dir}>
                <m.span
                  key={count}
                  custom={dir}
                  variants={{
                    enter: (d: number) => ({ opacity: 0, y: d * 6 }),
                    center: {
                      opacity: 1,
                      y: 0,
                      transition: { duration: 0.16, ease: easings.softOut },
                    },
                    exit: (d: number) => ({
                      opacity: 0,
                      y: d * -6,
                      transition: { duration: 0.11, ease: easings.exit },
                    }),
                  }}
                  initial="enter"
                  animate="center"
                  exit="exit"
                  className="inline-block"
                >
                  {count}
                </m.span>
              </AnimatePresence>
            </span>
          </GlassButton>
        </m.div>
      )}
    </AnimatePresence>
  );
}
