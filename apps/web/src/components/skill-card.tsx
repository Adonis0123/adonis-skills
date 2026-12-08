"use client";

import { useLingui } from "@lingui/react/macro";
import { CopyInstallCommandButton } from "@/components/copy-install-command";
import { IconSwap } from "@/components/motion/press-scale";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import { workbenchInstallCommand } from "@/lib/skill-install";
import type { SkillListItem } from "@/lib/skills";

interface SkillCardProps {
  skill: SkillListItem;
  featured?: boolean;
  listSlugs?: readonly string[];
}

/** Precision 1px-bordered catalog card: title, mono slug, 2-line summary, tags, and bottom actions. */
export function SkillCard({
  skill,
  featured = false,
  listSlugs,
}: SkillCardProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { agent, globalInstall, layout, isSelected, toggleSkill, openPeek } =
    useCatalogWorkbench();
  const { catalog } = skill;
  const summary = locale === "zh" ? catalog.summary_zh : catalog.summary;
  const displayName = catalog.displayName[locale];
  const groupTitle =
    layout.groups.find((group) => group.id === catalog.group)?.title[locale] ??
    "";
  const command = workbenchInstallCommand([skill.slug], agent, {
    global: globalInstall,
  });
  const picked = isSelected(skill.slug);

  return (
    <div className="fx-host h-full min-w-0">
      <article
        className={cx(
          "skill-card prism-card h-full clay-focus-link-ring rounded-[14px] border-border bg-card",
          picked && "border-primary",
        )}
      >
        <span aria-hidden="true" className="prism-card-beam" />
        <div className="mb-1.5 flex items-start justify-between gap-2">
          <h4 className="type-card-title static min-w-0 flex-1">
            <LocaleLink
              href={`/skills/${skill.slug}`}
              className="outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-['']"
            >
              {displayName}
            </LocaleLink>
          </h4>

          <div className="relative z-[3] flex shrink-0 items-center gap-1.5">
            {featured && (
              <span className="nk-tag">
                <span className="icon-[lucide--star] size-3" aria-hidden />
                {t({ id: "skillCard.featured", message: "Featured" })}
              </span>
            )}
            <button
              type="button"
              aria-pressed={picked}
              data-picked={picked || undefined}
              onClick={() => toggleSkill(skill.slug)}
              aria-label={t({
                id: "skillRow.pick.aria",
                message: `Include ${displayName} in batch install`,
              })}
              className="v6-act-btn prism-chip clay-focus-ring h-7 px-2.5 text-[11.5px]"
            >
              <IconSwap
                swapKey={picked ? "picked" : "idle"}
                className="size-3 shrink-0"
              >
                <span
                  className={cx(
                    "size-3",
                    picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
                  )}
                  aria-hidden="true"
                />
              </IconSwap>
            </button>
          </div>
        </div>
        <p className="type-mono truncate text-[12px] text-muted-foreground">
          {skill.slug}
        </p>

        <p className="mt-2 mb-3 line-clamp-2 text-[13px] leading-[1.55] text-muted-foreground">
          {summary}
        </p>

        <div className="z-[3] mt-auto flex items-center justify-between gap-2">
          <span className="truncate text-[13px] text-muted-foreground">
            {groupTitle}
          </span>
          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => openPeek(skill.slug, listSlugs)}
              title={t({
                id: "skillRow.peek.title",
                message: "Quick preview",
              })}
              aria-label={t({
                id: "skillRow.peek.aria",
                message: `Quick preview ${displayName}`,
              })}
              className="prism-chip clay-focus-ring grid size-8 place-items-center rounded-full border border-border bg-card text-muted-foreground hover:text-foreground"
            >
              <span className="icon-[lucide--eye] size-3.5" aria-hidden />
            </button>
            <CopyInstallCommandButton
              variant="outline"
              command={command}
              label={t({
                id: "skillCard.copy.ariaLabel",
                message: `Copy install command for ${displayName}`,
              })}
            />
          </div>
        </div>
      </article>
    </div>
  );
}
