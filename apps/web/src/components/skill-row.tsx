"use client";

import Image from "next/image";
import { useLingui } from "@lingui/react/macro";
import { useRef } from "react";
import { CopyInstallCommandButton } from "@/components/copy-install-command";
import {
  FilterTransitionItem,
  FilterTransitionList,
} from "@/components/motion/filter-transition";
import { HoverFx } from "@/components/motion/hover-fx";
import { RowHighlight } from "@/components/motion/row-highlight";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { SKILL_TAG_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import type { SkillGroupView } from "@/lib/skill-groups";
import { skillInstallCommandLine } from "@/lib/skill-install";
import { getIllustrationSrc, type SkillListItem } from "@/lib/skills";

export interface SkillRowProps {
  skill: SkillListItem;
  /** Zero-based position in its list; shown as a two-digit number (01, 02, …). */
  index: number;
  /** Ordered slugs of the enclosing list, used by Quick Peek prev/next navigation. */
  listSlugs?: readonly string[];
}

/**
 * Dense catalog row:
 * pick checkbox · number · Display Name, mono slug and summary · tags/command + quick peek · arrow.
 * Fixed 48px height from `md`. Clicking the row opens the detail page; picking, quick-peeking,
 * and copying sit above the stretched link so none triggers navigation.
 */
export function SkillRow({ skill, index, listSlugs }: SkillRowProps) {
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
    <div
      className="list-row skill-row clay-focus-link-ring"
      data-selected={picked || undefined}
    >
      <span aria-hidden className="row-indicator" />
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
          "clay-focus-ring relative z-[2] grid size-5 shrink-0 place-items-center rounded-[5px] border-2 transition-colors",
          'after:absolute after:-inset-2 after:content-[""]',
          picked
            ? "border-ink bg-primary text-primary-foreground"
            : "border-border-strong bg-card text-transparent hover:border-primary hover:text-link",
        )}
      >
        <span
          className={cx(
            picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
            "size-3",
          )}
          aria-hidden
        />
      </button>

      <span aria-hidden className="row-index type-mono hidden md:inline">
        {String(index + 1).padStart(2, "0")}
      </span>

      <div className="skill-row-main">
        <h3 className="skill-row-title type-card-title">
          <LocaleLink
            href={`/skills/${skill.slug}`}
            className="outline-none after:absolute after:inset-0 after:z-[1] after:content-['']"
          >
            {displayName}
          </LocaleLink>
        </h3>
        <span className="skill-row-slug type-mono">{skill.slug}</span>
        <p className="skill-row-summary" title={summary}>
          {summary}
        </p>
      </div>

      <div className="skill-row-mobile-actions">
        <button
          type="button"
          onClick={() => openPeek(skill.slug, listSlugs)}
          aria-label={t({
            id: "skillRow.peek.aria",
            message: `Quick preview ${displayName}`,
          })}
          className="clay-focus-ring relative grid size-7 place-items-center rounded-[7px] border border-border bg-card text-muted-foreground hover:border-primary hover:text-link after:absolute after:-inset-1.5 after:content-['']"
        >
          <span className="icon-[lucide--eye] size-3.5" aria-hidden />
        </button>
        <CopyInstallCommandButton
          variant="outline"
          iconOnlyOnMobile
          command={command}
          label={t({
            id: "skillCard.copy.ariaLabel",
            message: `Copy install command for ${displayName}`,
          })}
        />
      </div>

      <div className="row-reveal">
        <ul
          className="row-meta"
          aria-label={t({ id: "skillCard.tags.aria", message: "Tags" })}
        >
          {catalog.tags.slice(0, 2).map((tag, tagIndex) => (
            <li
              key={tag}
              className={tagIndex === 0 ? "nk-tag" : "nk-tag nk-tag--neutral"}
            >
              {SKILL_TAG_LABELS[tag][locale]}
            </li>
          ))}
        </ul>
        {/* An `fx-surface` only so a copy runs one beam lap round the command (playBeamLapAround). */}
        <div className="row-cmd fx-surface">
          <HoverFx dots={false} />
          <code className="row-cmd-text type-mono" title={command}>
            <span className="text-link" aria-hidden>
              ${" "}
            </span>
            {command}
          </code>
          <button
            type="button"
            onClick={() => openPeek(skill.slug, listSlugs)}
            title={t({ id: "skillRow.peek.title", message: "Quick preview" })}
            aria-label={t({
              id: "skillRow.peek.aria",
              message: `Quick preview ${displayName}`,
            })}
            className="clay-focus-ring grid size-7 shrink-0 place-items-center rounded-[7px] border border-border bg-card text-muted-foreground transition-colors hover:border-primary hover:text-link"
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

      <span aria-hidden className="row-arrow icon-[lucide--arrow-right]" />
    </div>
  );
}

export interface SkillListProps {
  skills: SkillListItem[];
  /** Number shown on the first row minus one (default 0, so rows read 01, 02, …). */
  startIndex?: number;
  className?: string;
}

/**
 * Framed list of SkillRows (hand-drawn `.ink-box`, no `overflow-*`, so the
 * outline keeps its waver) with ONE sliding highlight behind the rows.
 */
export function SkillList({
  skills,
  startIndex = 0,
  className,
}: SkillListProps) {
  const listRef = useRef<HTMLElement>(null);
  const slugs = skills.map((skill) => skill.slug);
  return (
    <div className={cx("skill-list ink-box bg-card", className)}>
      <div className="relative">
        <RowHighlight listRef={listRef} />
        <FilterTransitionList
          as="ul"
          ref={listRef}
          data-skill-results
          className="divide-y divide-border"
        >
          {skills.map((skill, index) => (
            <FilterTransitionItem
              as="li"
              key={skill.slug}
              index={index}
              data-slug={skill.slug}
              className="min-w-0"
            >
              <SkillRow
                skill={skill}
                index={startIndex + index}
                listSlugs={slugs}
              />
            </FilterTransitionItem>
          ))}
        </FilterTransitionList>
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
      <div
        className={cx(
          "flex items-center justify-between gap-3 bg-muted px-3 py-1.5 md:px-4",
          isFirst && "rounded-t-[13px]",
        )}
      >
        <div className="flex min-w-0 items-center gap-2">
          <span className="art-avatar size-5 shrink-0">
            <Image
              src={getIllustrationSrc(section.group.illustration)}
              alt=""
              width={1024}
              height={1024}
              sizes="20px"
            />
          </span>
          <button
            type="button"
            onClick={() => onSelectGroup?.(section.group.id)}
            className="clay-focus-ring rounded-sm text-left text-[13px] font-semibold text-foreground transition-colors hover:text-link"
          >
            {section.group.title[locale]}
          </button>
          <span className="type-mono text-[11px] text-muted-foreground">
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

/**
 * Cohesive home list when unfiltered: renders all scenarios inside one framed
 * `.ink-box` with compact 34px inline group headers separating each scenario,
 * keeping rows dense while scoping RowHighlight strictly to each 48px row.
 */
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
    <div className={cx("skill-list ink-box bg-card", className)}>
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
