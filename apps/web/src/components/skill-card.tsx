"use client";

import { useLingui } from "@lingui/react/macro";
import { CopyInstallCommandButton } from "@/components/copy-install-command";
import { HoverFx } from "@/components/motion/hover-fx";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { SKILL_TAG_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import { skillInstallCommandLine } from "@/lib/skill-install";
import type { SkillListItem } from "@/lib/skills";

interface SkillCardProps {
  skill: SkillListItem;
  featured?: boolean;
  listSlugs?: readonly string[];
}

/** Catalog card (DESIGN.md skill-card): Display Name, mono slug, summary, tags, quick peek, batch pick, outline copy. */
export function SkillCard({
  skill,
  featured = false,
  listSlugs,
}: SkillCardProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { host, globalInstall, isSelected, toggleSkill, openPeek } =
    useCatalogWorkbench();
  const { catalog } = skill;
  const summary = locale === "zh" ? catalog.summary_zh : catalog.summary;
  const displayName = catalog.displayName[locale];
  const command = skillInstallCommandLine([skill.slug], host, {
    global: globalInstall,
  });
  const picked = isSelected(skill.slug);

  return (
    <div className="fx-host h-full min-w-0">
      <article className="skill-card fx-surface h-full clay-focus-link-ring">
        <HoverFx />
        <div className="absolute top-3.5 right-3.5 z-[3] flex items-center gap-1.5">
          {featured && (
            <span className="type-mono inline-flex items-center gap-1 text-[10.5px] text-link">
              <span className="icon-[lucide--star] size-3" aria-hidden />
              {t({ id: "skillCard.featured", message: "Featured" })}
            </span>
          )}
          <button
            type="button"
            aria-pressed={picked}
            onClick={() => toggleSkill(skill.slug)}
            aria-label={t({
              id: "skillRow.pick.aria",
              message: `Include ${displayName} in batch install`,
            })}
            title={t({
              id: "skillRow.pick.title",
              message: "Select for batch install",
            })}
            className={cx(
              "clay-focus-ring relative grid size-6 shrink-0 place-items-center rounded-[6px] border-2 transition-colors",
              'after:absolute after:-inset-2 after:content-[""]',
              picked
                ? "border-ink bg-primary text-primary-foreground"
                : "border-border-strong bg-card text-muted-foreground hover:border-primary hover:text-link",
            )}
          >
            <span
              className={cx(
                picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
                "size-3.5",
              )}
              aria-hidden
            />
          </button>
        </div>

        <h4
          className={cx("type-card-title static", featured ? "pr-24" : "pr-9")}
        >
          <LocaleLink
            href={`/skills/${skill.slug}`}
            className="outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-['']"
          >
            {displayName}
          </LocaleLink>
        </h4>
        <p className="type-mono mt-0.5 truncate text-[11.5px] text-muted-foreground">
          {skill.slug}
        </p>

        <p className="mt-2.5 mb-3.5 line-clamp-3 text-[13.5px] leading-[1.55] text-muted-foreground">
          {summary}
        </p>

        <div className="z-[3] mt-auto flex items-end justify-between gap-2">
          <ul
            className="flex min-w-0 flex-wrap gap-1"
            aria-label={t({ id: "skillCard.tags.aria", message: "Tags" })}
          >
            {catalog.tags.slice(0, 2).map((tag, index) => (
              <li
                key={tag}
                className={index === 0 ? "nk-tag" : "nk-tag nk-tag--neutral"}
              >
                {SKILL_TAG_LABELS[tag][locale]}
              </li>
            ))}
          </ul>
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
              className="clay-focus-ring grid size-[30px] place-items-center rounded-[8px] border border-border bg-card text-muted-foreground transition-colors hover:border-primary hover:text-link"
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
