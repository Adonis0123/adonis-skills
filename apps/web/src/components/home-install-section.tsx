"use client";

import { useState } from "react";
import { Trans, useLingui } from "@lingui/react/macro";
import { HostInstallTabs } from "@/components/host-install-tabs";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { resolveLocaleValue } from "@/i18n/config";
import type { SkillListItem } from "@/lib/skills";

interface HomeInstallSectionProps {
  featuredSkills: SkillListItem[];
}

export function HomeInstallSection({
  featuredSkills,
}: HomeInstallSectionProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { selectedSlugs } = useCatalogWorkbench();
  const [target, setTarget] = useState<string>("all");

  // If user selected batch skills and hasn't pinned a specific featured target, highlight batch option easily.
  const effectiveTarget =
    target === "batch" && selectedSlugs.length === 0 ? "all" : target;

  const targetSlugs: string[] =
    effectiveTarget === "all"
      ? []
      : effectiveTarget === "batch"
        ? selectedSlugs
        : [effectiveTarget];

  return (
    <div>
      <div
        role="group"
        aria-label={t({
          id: "home.install.targetAria",
          message: "Choose what to install",
        })}
        className="mb-3 flex flex-wrap items-center gap-1.5"
      >
        <button
          type="button"
          aria-pressed={effectiveTarget === "all"}
          onClick={() => setTarget("all")}
          className={cx(
            "clay-focus-ring rounded-[6px] border px-2.5 py-1 text-[13px] font-medium transition-colors",
            effectiveTarget === "all"
              ? "border-tint-border bg-accent font-semibold text-accent-foreground"
              : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
          )}
        >
          <Trans id="home.install.targetAll">All skills (interactive)</Trans>
        </button>

        {selectedSlugs.length > 0 && (
          <button
            type="button"
            aria-pressed={effectiveTarget === "batch"}
            onClick={() => setTarget("batch")}
            className={cx(
              "clay-focus-ring inline-flex items-center gap-1 rounded-[6px] border px-2.5 py-1 text-[13px] font-medium transition-colors",
              effectiveTarget === "batch"
                ? "border-tint-border bg-accent font-semibold text-accent-foreground"
                : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
            )}
          >
            <Trans id="home.install.targetBatch">
              Your batch ({selectedSlugs.length})
            </Trans>
          </button>
        )}

        {featuredSkills.map((skill) => {
          const active = effectiveTarget === skill.slug;
          return (
            <button
              key={skill.slug}
              type="button"
              aria-pressed={active}
              onClick={() => setTarget(skill.slug)}
              className={cx(
                "clay-focus-ring rounded-[6px] border px-2.5 py-1 text-[13px] font-medium transition-colors",
                active
                  ? "border-tint-border bg-accent font-semibold text-accent-foreground"
                  : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
              )}
            >
              {skill.catalog.displayName[locale]}
            </button>
          );
        })}
      </div>

      <HostInstallTabs slugs={targetSlugs} wrap />
    </div>
  );
}
