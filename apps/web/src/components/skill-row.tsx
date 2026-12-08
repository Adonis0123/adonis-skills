"use client";

import { useLingui } from "@lingui/react/macro";
import { useRef } from "react";
import { CopyInstallCommandButton } from "@/components/copy-install-command";
import { IconSwap } from "@/components/motion/press-scale";
import { RowHighlight } from "@/components/motion/row-highlight";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import type { SkillGroupView } from "@/lib/skill-groups";
import { workbenchInstallCommand } from "@/lib/skill-install";
import { type SkillListItem } from "@/lib/skills";

export interface SkillRowProps {
  skill: SkillListItem;
  /** Zero-based position in its list; shown as a two-digit number (01, 02, …). */
  index: number;
  /** Ordered slugs of the enclosing list, used by Quick Peek prev/next navigation. */
  listSlugs?: readonly string[];
}

/**
 * Breathing two-line catalog row inside a plain 20px-radius container:
 * Line 1: Title + mono slug | Right: quiet group name + peek + pill copy button.
 * Line 2: Full-width concise summary without awkward Chinese orphan wraps. Zero hover shift.
 */
export function SkillRow({ skill, listSlugs }: SkillRowProps) {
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
    <div
      className="list-row skill-row prism-skill-row group/row clay-focus-link-ring flex flex-col items-start gap-2.5 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:gap-5 sm:px-5"
      data-selected={picked || undefined}
    >
      <span aria-hidden="true" className="prism-row-beam" />
      <span aria-hidden className="row-indicator" />

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
          <h3 className="text-[14.5px] leading-[1.35] font-semibold text-foreground">
            <LocaleLink
              href={`/skills/${skill.slug}`}
              className="outline-none after:absolute after:inset-0 after:z-[1] after:content-['']"
            >
              <span className="prism-row-title">{displayName}</span>
            </LocaleLink>
          </h3>
          <span className="type-mono text-[12px] text-muted-foreground">
            {skill.slug}
          </span>
        </div>
        <p
          className="mt-1 line-clamp-2 text-[13px] leading-[1.5] text-muted-foreground [text-wrap:pretty]"
          title={summary}
        >
          {summary}
        </p>
      </div>

      <div className="relative z-[2] flex w-full shrink-0 items-center justify-between gap-2.5 sm:w-auto sm:justify-end">
        {groupTitle && (
          <span className="hidden text-[12px] text-muted-foreground md:inline">
            {groupTitle}
          </span>
        )}
        <div className="prism-row-actions flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => openPeek(skill.slug, listSlugs)}
            title={t({ id: "skillRow.peek.title", message: "Quick preview" })}
            aria-label={t({
              id: "skillRow.peek.aria",
              message: `Quick preview ${displayName}`,
            })}
            className="prism-chip clay-focus-ring grid size-7 place-items-center rounded-full border border-border bg-card text-muted-foreground hover:text-foreground"
          >
            <span className="icon-[lucide--eye] size-3.5" aria-hidden />
          </button>
          <button
            type="button"
            aria-pressed={picked}
            data-picked={picked || undefined}
            onClick={() => toggleSkill(skill.slug)}
            aria-label={t({
              id: "skillRow.pick.aria",
              message: `Include ${displayName} in batch install`,
            })}
            className="v6-act-btn prism-chip clay-focus-ring"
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
            <span>
              {picked
                ? locale === "zh"
                  ? "已在清单"
                  : "Added"
                : locale === "zh"
                  ? "加入清单"
                  : "Add"}
            </span>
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
    </div>
  );
}

export interface SkillListProps {
  skills: SkillListItem[];
  startIndex?: number;
  className?: string;
}

/** Hairline framed list of SkillRows with one sliding selection backdrop. */
export function SkillList({
  skills,
  startIndex = 0,
  className,
}: SkillListProps) {
  const listRef = useRef<HTMLElement>(null);
  const slugs = skills.map((skill) => skill.slug);
  return (
    <div
      className={cx(
        "skill-list overflow-hidden rounded-[14px] border border-border bg-card",
        className,
      )}
    >
      <div className="relative">
        <RowHighlight listRef={listRef} />
        <ul
          ref={listRef as never}
          data-skill-results
          className="divide-y divide-border"
        >
          {skills.map((skill, index) => (
            <li key={skill.slug} data-slug={skill.slug} className="min-w-0">
              <SkillRow
                skill={skill}
                index={startIndex + index}
                listSlugs={slugs}
              />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export interface GroupedSkillListProps {
  sections: SkillGroupView[];
  onSelectGroup?: (groupId: string) => void;
  className?: string;
}

function GroupedSectionRows({
  section,
  isFirst,
  indexBySlug,
  allSlugs,
  locale,
  onSelectGroup,
}: {
  section: SkillGroupView;
  isFirst: boolean;
  indexBySlug: ReadonlyMap<string, number>;
  allSlugs: readonly string[];
  locale: "en" | "zh";
  onSelectGroup?: (groupId: string) => void;
}) {
  const sectionRef = useRef<HTMLElement>(null);
  return (
    <li className={cx("min-w-0", !isFirst && "border-t border-border")}>
      <div className="flex items-center justify-between gap-3 bg-muted px-4 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <span
            className={cx(
              getScenarioGroupIcon(section.group.id),
              "size-4 shrink-0 text-muted-foreground",
            )}
            aria-hidden
          />
          <button
            type="button"
            onClick={() => onSelectGroup?.(section.group.id)}
            className="clay-focus-ring rounded-[4px] text-left text-[13px] font-semibold text-foreground transition-colors hover:text-link"
          >
            {section.group.title[locale]}
          </button>
          <span className="type-mono text-[12px] text-muted-foreground">
            {section.skills.length}
          </span>
        </div>
        <p className="hidden min-w-0 truncate text-[12px] text-muted-foreground md:block">
          {section.group.summary[locale]}
        </p>
      </div>
      <div className="relative">
        <RowHighlight listRef={sectionRef} />
        <ul
          ref={sectionRef as never}
          className="divide-y divide-border border-t border-border"
        >
          {section.skills.map((skill) => {
            const globalIndex = indexBySlug.get(skill.slug) ?? 0;
            return (
              <li key={skill.slug} data-slug={skill.slug} className="min-w-0">
                <SkillRow
                  skill={skill}
                  index={globalIndex}
                  listSlugs={allSlugs}
                />
              </li>
            );
          })}
        </ul>
      </div>
    </li>
  );
}

/** Cohesive home list when unfiltered: unified 1px-bordered table across scenario groups. */
export function GroupedSkillList({
  sections,
  onSelectGroup,
  className,
}: GroupedSkillListProps) {
  const { i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const allSlugs = sections.flatMap((section) =>
    section.skills.map((skill) => skill.slug),
  );
  const indexBySlug = new Map(allSlugs.map((slug, index) => [slug, index]));

  return (
    <div
      className={cx(
        "skill-list overflow-hidden rounded-[14px] border border-border bg-card",
        className,
      )}
    >
      <ul data-skill-results>
        {sections.map((section, sectionIndex) => (
          <GroupedSectionRows
            key={section.group.id}
            section={section}
            isFirst={sectionIndex === 0}
            indexBySlug={indexBySlug}
            allSlugs={allSlugs}
            locale={locale}
            onSelectGroup={onSelectGroup}
          />
        ))}
      </ul>
    </div>
  );
}
