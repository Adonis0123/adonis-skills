"use client";

import {
  type FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Plural, Trans, useLingui } from "@lingui/react/macro";
import { FeaturedSkillCard } from "@/components/featured-skill-card";
import { PRIMARY_SEARCH_ATTR } from "@/components/layout/header-search";
import { FilterTransitionGroup } from "@/components/motion/filter-transition";
import { StaggerItem, StaggerList } from "@/components/motion/stagger";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { SkillCard } from "@/components/skill-card";
import { GroupedSkillList, SkillList } from "@/components/skill-row";
import {
  type CatalogView,
  useCatalogQuery,
  useCatalogView,
} from "@/components/use-catalog-filters";
import { ClayButton } from "@/components/ui";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { HOST_INSTALLS } from "@/config/hosts";
import { SKILL_TAG_SEARCH_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import {
  applyCatalogQuery,
  filterByQueryAndTags,
  isCatalogQueryActive,
} from "@/lib/catalog-query";
import {
  countByGroup,
  getFeaturedSkills,
  groupSkills,
} from "@/lib/skill-groups";
import { type CatalogLayout, type SkillListItem } from "@/lib/skills";

interface SkillsLibrarySectionProps {
  skills: SkillListItem[];
  layout: CatalogLayout;
}

function useScrollEdges() {
  const ref = useRef<HTMLElement>(null);
  const [edges, setEdges] = useState({ start: false, end: true });
  const measure = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const start = el.scrollLeft > 1;
    const end = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
    setEdges((prev) =>
      prev.start === start && prev.end === end ? prev : { start, end },
    );
  }, []);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, [measure]);
  return { ref, edges, measure };
}

export function SkillsLibrarySection({
  skills,
  layout,
}: SkillsLibrarySectionProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { host, setHost } = useCatalogWorkbench();
  const inputRef = useRef<HTMLInputElement>(null);
  const {
    ref: chipRef,
    edges: chipEdges,
    measure: measureChips,
  } = useScrollEdges();
  const groupIds = useMemo(
    () => layout.groups.map((group) => group.id),
    [layout.groups],
  );
  const { query, deferredQuery, setQ, setGroup, clear } =
    useCatalogQuery(groupIds);
  const [view, setView] = useCatalogView();

  const featuredSlugs = useMemo(
    () => new Set(layout.featured.map((entry) => entry.slug)),
    [layout.featured],
  );

  // Chip counts follow the search but not the chip itself.
  const matched = useMemo(
    () => filterByQueryAndTags(skills, deferredQuery, SKILL_TAG_SEARCH_LABELS),
    [skills, deferredQuery],
  );
  const groupCounts = useMemo(() => countByGroup(matched), [matched]);
  const results = useMemo(
    () =>
      applyCatalogQuery(
        skills,
        deferredQuery,
        layout,
        SKILL_TAG_SEARCH_LABELS,
        locale,
      ),
    [skills, deferredQuery, layout, locale],
  );
  const groupedSections = useMemo(
    () => groupSkills(results, layout),
    [results, layout],
  );
  const filtering = isCatalogQueryActive(query);
  const resultCount = results.length;
  const totalCount = skills.length;
  const resultSlugs = useMemo(
    () => results.map((item) => item.slug),
    [results],
  );

  const activeHostLabel =
    HOST_INSTALLS.find((item) => item.id === host)?.label ?? "skills CLI";

  const cycleHost = () => {
    const idx = HOST_INSTALLS.findIndex((item) => item.id === host);
    const next = HOST_INSTALLS[(idx + 1) % HOST_INSTALLS.length];
    setHost(next.id);
  };

  const viewOptions: { id: CatalogView; icon: string; label: string }[] = [
    {
      id: "list",
      icon: "icon-[lucide--list]",
      label: t({ id: "skills.view.list", message: "List" }),
    },
    {
      id: "grid",
      icon: "icon-[lucide--layout-grid]",
      label: t({ id: "skills.view.grid", message: "Cards" }),
    },
  ];

  // Typing filters in place; Enter only closes the keyboard on phones.
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    inputRef.current?.blur();
  };

  return (
    <section
      id="skills"
      aria-labelledby="skills-title"
      className="scroll-mt-20"
    >
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex shrink-0 items-baseline gap-2">
          <h2 id="skills-title" className="type-h3 whitespace-nowrap">
            <Plural
              id="home.search.count"
              value={totalCount}
              one="# skill"
              other="# skills"
            />
          </h2>
          {filtering && (
            <span className="type-mono text-[12px] text-link">
              <Trans id="home.search.countFiltered">
                {resultCount} / {totalCount}
              </Trans>
            </span>
          )}
        </div>

        <form
          role="search"
          onSubmit={onSubmit}
          className="search-bar order-3 flex h-9 w-full items-center gap-2 pr-1.5 pl-3 sm:order-2 sm:w-auto sm:flex-1 sm:max-w-[26rem]"
        >
          <span
            className="icon-[lucide--search] size-4 shrink-0 text-muted-foreground"
            aria-hidden
          />
          <input
            ref={inputRef}
            {...{ [PRIMARY_SEARCH_ATTR]: "" }}
            type="search"
            value={query.q}
            onChange={(event) => setQ(event.target.value)}
            aria-label={t({
              id: "home.search.input.aria",
              message: "Search skills",
            })}
            placeholder={t({
              id: "home.search.placeholder.compact",
              message: 'Filter by task, e.g. "review", "commit", "figma"…',
            })}
            className="h-full min-w-0 flex-1 appearance-none bg-transparent text-sm text-foreground outline-none [&::-webkit-search-cancel-button]:hidden"
          />
          {query.q ? (
            <button
              type="button"
              onClick={() => {
                setQ("");
                inputRef.current?.focus();
              }}
              className="clay-focus-ring relative flex size-7 shrink-0 items-center justify-center rounded-[6px] text-muted-foreground hover:bg-muted hover:text-foreground"
              aria-label={t({
                id: "home.search.clear",
                message: "Clear search",
              })}
            >
              <span className="icon-[lucide--x] size-4" aria-hidden />
            </button>
          ) : (
            <kbd
              aria-hidden
              className="type-mono hidden rounded-[4px] border border-border bg-muted px-1.5 text-[11px] leading-[18px] text-muted-foreground sm:inline"
            >
              /
            </kbd>
          )}
        </form>

        <div className="order-2 ml-auto flex items-center gap-2 sm:order-3">
          <button
            type="button"
            onClick={cycleHost}
            title={t({
              id: "home.catalog.cycleHost.title",
              message: "Switch copy command host",
            })}
            aria-label={t({
              id: "home.catalog.cycleHost.aria",
              message: `Copy target: ${activeHostLabel}. Click to switch.`,
            })}
            className="clay-focus-ring inline-flex h-9 items-center gap-1.5 rounded-[8px] border border-border bg-card px-2.5 text-[12.5px] font-medium text-muted-foreground transition-colors hover:border-border-strong hover:text-foreground"
          >
            <span
              className="icon-[lucide--terminal] size-4 text-link"
              aria-hidden
            />
            <span className="max-sm:hidden">{activeHostLabel}</span>
          </button>

          <div
            role="group"
            aria-label={t({ id: "skills.view.aria", message: "Layout" })}
            className="flex h-9 items-center gap-0.5 rounded-[8px] border border-border bg-muted p-0.5"
          >
            {viewOptions.map((option) => {
              const selected = view === option.id;
              return (
                <button
                  key={option.id}
                  type="button"
                  aria-pressed={selected}
                  aria-label={option.label}
                  title={option.label}
                  onClick={() => setView(option.id)}
                  className={cx(
                    "clay-focus-ring grid size-7 place-items-center rounded-[6px] transition-colors pointer-coarse:size-8",
                    selected
                      ? "bg-card text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <span className={cx(option.icon, "size-4")} aria-hidden />
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <p className="sr-only" aria-live="polite">
        <Trans id="home.search.resultCount">
          {resultCount} of {totalCount} skills shown
        </Trans>
      </p>

      <nav
        id="scenarios"
        aria-label={t({
          id: "home.scenarios.filter.aria",
          message: "Filter by scenario",
        })}
        ref={chipRef}
        onScroll={measureChips}
        data-fade-start={chipEdges.start || undefined}
        data-fade-end={chipEdges.end || undefined}
        className="home-chip-scroller -mx-[var(--site-gutter)] mt-3 min-w-0 scroll-mt-20 overflow-x-auto px-[var(--site-gutter)] py-0.5 md:mx-0 md:overflow-visible md:px-0 md:[mask-image:none]"
      >
        <ul className="flex w-max gap-1.5 pr-8 md:w-auto md:flex-wrap md:pr-0">
          <li>
            <button
              type="button"
              aria-pressed={!query.group}
              onClick={() => setGroup(null)}
              className={cx(
                "scenario-chip home-chip clay-focus-ring",
                !query.group && "scenario-chip--selected",
              )}
            >
              <span
                className="icon-[lucide--layout-grid] size-4 shrink-0"
                aria-hidden
              />
              <span>
                <Trans id="home.scenarios.all">All</Trans>
              </span>
              <span
                className={cx(
                  "type-mono text-[11.5px]",
                  !query.group
                    ? "text-accent-foreground"
                    : "text-muted-foreground",
                )}
              >
                {matched.length}
              </span>
            </button>
          </li>

          {layout.groups.map((group) => {
            const selected = query.group === group.id;
            const count = groupCounts.get(group.id) ?? 0;
            return (
              <li key={group.id}>
                <button
                  type="button"
                  aria-pressed={selected}
                  disabled={count === 0 && !selected}
                  onClick={() => setGroup(selected ? null : group.id)}
                  className={cx(
                    "scenario-chip home-chip clay-focus-ring",
                    selected && "scenario-chip--selected",
                  )}
                >
                  <span
                    className={cx(
                      getScenarioGroupIcon(group.id),
                      "size-4 shrink-0",
                    )}
                    aria-hidden
                  />
                  <span>{group.title[locale]}</span>
                  <span
                    className={cx(
                      "type-mono text-[11.5px]",
                      selected
                        ? "text-accent-foreground"
                        : "text-muted-foreground",
                    )}
                  >
                    {count}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      <FilterTransitionGroup id="home-catalog">
        <div className="mt-3">
          {resultCount === 0 ? (
            <div className="flex flex-wrap items-center gap-4 rounded-[10px] border border-dashed border-border-strong bg-card p-5">
              <span className="grid size-9 shrink-0 place-items-center rounded-[8px] border border-border bg-muted text-muted-foreground">
                <span className="icon-[lucide--search-x] size-4" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <h3 className="text-[15px] font-semibold text-foreground text-pretty">
                  {query.q.trim() ? (
                    <Trans id="home.search.emptyTitle.query">
                      No skills match &quot;{query.q}&quot;
                    </Trans>
                  ) : (
                    <Trans id="home.search.emptyTitle">
                      No matching skills
                    </Trans>
                  )}
                </h3>
                <p className="mt-0.5 text-[13px] text-pretty text-muted-foreground">
                  {locale === "zh"
                    ? "未找到匹配的技能，试试其他中英文关键词。"
                    : "Try another keyword in English or Chinese."}
                </p>
              </div>
              <ClayButton size="sm" onClick={clear}>
                <span
                  className="icon-[lucide--rotate-ccw] size-4"
                  aria-hidden
                />
                {query.group || query.tags.length > 0 ? (
                  <Trans id="home.search.clearFilters">Clear filters</Trans>
                ) : (
                  <Trans id="home.search.clearSearch">Clear search</Trans>
                )}
              </ClayButton>
            </div>
          ) : view === "grid" ? (
            <ul
              data-skill-results
              className="grid content-start gap-3 sm:grid-cols-2 lg:grid-cols-3"
            >
              {results.map((skill) => (
                <li key={skill.slug} data-slug={skill.slug} className="min-w-0">
                  <SkillCard
                    skill={skill}
                    featured={featuredSlugs.has(skill.slug)}
                    listSlugs={resultSlugs}
                  />
                </li>
              ))}
            </ul>
          ) : !filtering ? (
            <GroupedSkillList
              sections={groupedSections}
              onSelectGroup={(groupId) => setGroup(groupId)}
            />
          ) : (
            <SkillList skills={results} />
          )}
        </div>
      </FilterTransitionGroup>
    </section>
  );
}

/** The three Featured Skills under the list: one-row header and a crisp 3-card row. */
export function FeaturedSkillsSection({
  skills,
  layout,
}: SkillsLibrarySectionProps) {
  const featured = useMemo(
    () => getFeaturedSkills(skills, layout.featured),
    [skills, layout.featured],
  );
  if (featured.length === 0) return null;

  return (
    <section
      aria-labelledby="featured-title"
      className="home-section border-t border-border"
    >
      <div className="home-section-head">
        <h2 id="featured-title" className="type-h3">
          <Trans id="home.featured.title">
            Three skills worth installing first
          </Trans>
        </h2>
        <p className="text-sm text-muted-foreground">
          <Trans id="home.featured.intro">
            One line to install, works the same in every agent.
          </Trans>
        </p>
      </div>
      <StaggerList as="ul" className="grid gap-3 lg:grid-cols-3">
        {featured.map((view, index) => (
          <StaggerItem
            as="li"
            key={view.skill.slug}
            index={index}
            className="min-w-0"
          >
            <FeaturedSkillCard view={view} index={index} />
          </StaggerItem>
        ))}
      </StaggerList>
    </section>
  );
}
