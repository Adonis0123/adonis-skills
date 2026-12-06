"use client";

import { type FormEvent, useMemo, useRef } from "react";
import { Plural, Trans, useLingui } from "@lingui/react/macro";
import { PRIMARY_SEARCH_ATTR } from "@/components/layout/header-search";
import {
  FilterTransitionBlock,
  FilterTransitionGroup,
  FilterTransitionItem,
  FilterTransitionList,
} from "@/components/motion/filter-transition";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { SkillCard } from "@/components/skill-card";
import { SkillList } from "@/components/skill-row";
import {
  type CatalogView,
  useCatalogQuery,
  useCatalogView,
} from "@/components/use-catalog-filters";
import { ClayButton } from "@/components/ui";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { HOST_INSTALLS } from "@/config/hosts";
import { SKILL_TAG_LABELS, SKILL_TAG_SEARCH_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import {
  applyCatalogQuery,
  type CatalogSort,
  CATALOG_SORTS,
  filterByQueryAndTags,
  isCatalogQueryActive,
} from "@/lib/catalog-query";
import { countByGroup, groupSkills } from "@/lib/skill-groups";
import { SKILL_TAGS } from "@/lib/skill-schema";
import { type CatalogLayout, type SkillListItem } from "@/lib/skills";

interface SkillsBrowserProps {
  skills: SkillListItem[];
  layout: CatalogLayout;
  requestSkillUrl: string;
}

const sidebarItemClass = (selected: boolean) =>
  cx(
    "scenario-chip clay-focus-ring lg:h-9 lg:w-full lg:gap-2 lg:rounded-[6px] lg:border-transparent lg:px-2.5 lg:text-left",
    selected
      ? "scenario-chip--selected lg:bg-accent lg:text-accent-foreground"
      : "lg:bg-transparent lg:text-muted-foreground lg:hover:bg-nav-hover lg:hover:text-foreground",
  );

function ResultsGrid({
  skills,
  featuredSlugs,
}: {
  skills: SkillListItem[];
  featuredSlugs: ReadonlySet<string>;
}) {
  const slugs = skills.map((skill) => skill.slug);
  return (
    <FilterTransitionList
      as="ul"
      data-skill-results
      className="grid content-start gap-3 sm:grid-cols-2 xl:grid-cols-3"
    >
      {skills.map((skill, index) => (
        <FilterTransitionItem
          as="li"
          key={skill.slug}
          index={index}
          data-slug={skill.slug}
          className="min-w-0"
        >
          <SkillCard
            skill={skill}
            featured={featuredSlugs.has(skill.slug)}
            listSlugs={slugs}
          />
        </FilterTransitionItem>
      ))}
    </FilterTransitionList>
  );
}

function ResultsView({
  view,
  skills,
  featuredSlugs,
}: {
  view: CatalogView;
  skills: SkillListItem[];
  featuredSlugs: ReadonlySet<string>;
}) {
  return view === "list" ? (
    <SkillList skills={skills} />
  ) : (
    <ResultsGrid skills={skills} featuredSlugs={featuredSlugs} />
  );
}

/** Full /skills catalog: search, scenario sidebar, tag chips, host switch, and view toggle. */
export function SkillsBrowser({
  skills,
  layout,
  requestSkillUrl,
}: SkillsBrowserProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { host, setHost } = useCatalogWorkbench();
  const inputRef = useRef<HTMLInputElement>(null);
  const groupIds = useMemo(
    () => layout.groups.map((group) => group.id),
    [layout.groups],
  );
  const { query, deferredQuery, setQ, setGroup, toggleTag, setSort, clear } =
    useCatalogQuery(groupIds);
  const [view, setView] = useCatalogView();

  const featuredSlugs = useMemo(
    () => new Set(layout.featured.map((entry) => entry.slug)),
    [layout.featured],
  );

  const matched = useMemo(
    () => filterByQueryAndTags(skills, deferredQuery, SKILL_TAG_SEARCH_LABELS),
    [skills, deferredQuery],
  );
  const groupCounts = useMemo(() => countByGroup(matched), [matched]);

  const tagCounts = useMemo(() => {
    const base = filterByQueryAndTags(
      skills,
      { q: deferredQuery.q, tags: [] },
      SKILL_TAG_SEARCH_LABELS,
    ).filter((skill) =>
      query.group ? skill.catalog.group === query.group : true,
    );
    const counts = new Map<string, number>();
    for (const skill of base) {
      for (const tag of skill.catalog.tags) {
        counts.set(tag, (counts.get(tag) ?? 0) + 1);
      }
    }
    return counts;
  }, [skills, deferredQuery.q, query.group]);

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
  const activeGroup = layout.groups.find((group) => group.id === query.group);
  const sections =
    !activeGroup && query.sort === "group"
      ? groupSkills(results, layout)
      : null;
  const filtering = isCatalogQueryActive(query);
  const resultCount = results.length;
  const totalCount = skills.length;

  const activeHostLabel =
    HOST_INSTALLS.find((item) => item.id === host)?.label ?? "skills CLI";

  const cycleHost = () => {
    const idx = HOST_INSTALLS.findIndex((item) => item.id === host);
    setHost(HOST_INSTALLS[(idx + 1) % HOST_INSTALLS.length].id);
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

  const sortLabels: Record<CatalogSort, string> = {
    group: t({ id: "skills.sort.group", message: "By scenario" }),
    updated: t({ id: "skills.sort.updated", message: "Recently updated" }),
    name: t({ id: "skills.sort.name", message: "A–Z" }),
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    inputRef.current?.blur();
  };

  return (
    <>
      <header className="mb-4">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="type-display">
            <Trans id="skills.title">All skills</Trans>
          </h1>
          <span className="type-mono text-[12px] text-muted-foreground">
            <Plural
              id="skills.header.count"
              value={totalCount}
              one="# skill"
              other="# skills"
            />
          </span>
        </div>
        <p className="mt-1.5 max-w-2xl text-[14px] text-muted-foreground">
          <Trans id="skills.intro">
            {totalCount} skills for Claude Code, Codex, Cursor, Antigravity, and
            Hermes Agent. Pick a scenario, narrow by tag, or just search.
          </Trans>
        </p>
      </header>

      <form
        role="search"
        onSubmit={onSubmit}
        className="search-bar flex h-10 items-center gap-2.5 pr-2 pl-3"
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
          aria-label={t({ id: "skills.search.aria", message: "Search skills" })}
          placeholder={t({
            id: "skills.search.placeholder",
            message: "Search by task, name or tag, in English or 中文",
          })}
          className="h-full min-w-0 flex-1 appearance-none bg-transparent text-[14px] text-foreground outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        {query.q && (
          <button
            type="button"
            onClick={() => {
              setQ("");
              inputRef.current?.focus();
            }}
            className="clay-focus-ring relative flex size-7 shrink-0 items-center justify-center rounded-[6px] text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label={t({
              id: "skills.search.clear",
              message: "Clear search",
            })}
          >
            <span className="icon-[lucide--x] size-4" aria-hidden />
          </button>
        )}
        <span className="type-mono shrink-0 rounded-[4px] bg-muted px-2 py-1 text-[12px] text-muted-foreground">
          {filtering ? (
            <Trans id="skills.search.countFiltered">
              {resultCount} / {totalCount}
            </Trans>
          ) : (
            <Plural
              id="skills.search.count"
              value={totalCount}
              one="# skill"
              other="# skills"
            />
          )}
        </span>
      </form>
      <p className="sr-only" aria-live="polite">
        <Trans id="skills.search.resultCount">
          {resultCount} of {totalCount} skills shown
        </Trans>
      </p>

      <div className="mt-5 grid gap-5 lg:grid-cols-[224px_minmax(0,1fr)] lg:gap-8">
        <aside className="min-w-0 lg:sticky lg:top-20 lg:self-start">
          <p className="mb-2 hidden px-2.5 text-[12px] font-semibold text-muted-foreground lg:block">
            <Trans id="skills.sidebar.title">Scenarios</Trans>
          </p>
          <nav
            aria-label={t({
              id: "skills.sidebar.aria",
              message: "Filter by scenario",
            })}
            className="-mx-[var(--site-gutter)] overflow-x-auto px-[var(--site-gutter)] py-0.5 [scrollbar-width:none] lg:mx-0 lg:overflow-visible lg:px-0 [&::-webkit-scrollbar]:hidden"
          >
            <ul className="flex w-max gap-1.5 pr-8 lg:w-auto lg:flex-col lg:gap-0.5 lg:pr-0">
              <li>
                <button
                  type="button"
                  aria-pressed={!query.group}
                  onClick={() => setGroup(null)}
                  className={sidebarItemClass(!query.group)}
                >
                  <span
                    className="icon-[lucide--layout-grid] size-4 shrink-0"
                    aria-hidden
                  />
                  <span className="truncate lg:flex-1 lg:text-left">
                    <Trans id="skills.sidebar.all">All</Trans>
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
                return (
                  <li key={group.id}>
                    <button
                      type="button"
                      aria-pressed={selected}
                      onClick={() => setGroup(selected ? null : group.id)}
                      className={sidebarItemClass(selected)}
                    >
                      <span
                        className={cx(
                          getScenarioGroupIcon(group.id),
                          "size-4 shrink-0",
                        )}
                        aria-hidden
                      />
                      <span className="truncate lg:min-w-0 lg:flex-1 lg:text-left">
                        {group.title[locale]}
                      </span>
                      <span
                        className={cx(
                          "type-mono text-[11.5px]",
                          selected
                            ? "text-accent-foreground"
                            : "text-muted-foreground",
                        )}
                      >
                        {groupCounts.get(group.id) ?? 0}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </nav>
        </aside>

        <FilterTransitionGroup id="skills-results">
          <div className="min-w-0">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2.5">
              <div
                role="group"
                aria-label={t({
                  id: "skills.tags.aria",
                  message: "Filter by tag",
                })}
                className="flex flex-wrap gap-1.5"
              >
                {SKILL_TAGS.map((tag) => {
                  const selected = query.tags.includes(tag);
                  const count = tagCounts.get(tag) ?? 0;
                  return (
                    <button
                      key={tag}
                      type="button"
                      aria-pressed={selected}
                      disabled={count === 0 && !selected}
                      onClick={() => toggleTag(tag)}
                      className={cx(
                        "clay-focus-ring inline-flex h-8 items-center gap-1.5 rounded-[6px] border px-2.5 text-[12.5px] font-medium transition-colors disabled:opacity-45",
                        selected
                          ? "border-tint-border bg-accent font-semibold text-accent-foreground"
                          : "border-border bg-card text-foreground hover:border-border-strong hover:text-link",
                      )}
                    >
                      {selected && (
                        <span
                          className="icon-[lucide--check] size-3.5"
                          aria-hidden
                        />
                      )}
                      <span>{SKILL_TAG_LABELS[tag][locale]}</span>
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
                  );
                })}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={cycleHost}
                  title={t({
                    id: "skills.cycleHost.title",
                    message: "Switch copy command host",
                  })}
                  className="clay-focus-ring inline-flex h-9 items-center gap-1.5 rounded-[8px] border border-border bg-card px-2.5 text-[12.5px] font-medium text-muted-foreground transition-colors hover:border-border-strong hover:text-foreground"
                >
                  <span
                    className="icon-[lucide--terminal] size-4 text-link"
                    aria-hidden
                  />
                  <span>{activeHostLabel}</span>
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
                        <span
                          className={cx(option.icon, "size-4")}
                          aria-hidden
                        />
                      </button>
                    );
                  })}
                </div>

                <label className="flex items-center gap-2 text-[13px] text-muted-foreground">
                  <Trans id="skills.sort.label">Sort</Trans>
                  <span className="relative">
                    <select
                      value={query.sort}
                      onChange={(event) =>
                        setSort(event.target.value as CatalogSort)
                      }
                      className="clay-focus-ring h-9 appearance-none rounded-[8px] border border-border bg-card pr-8 pl-2.5 text-[13px] font-medium text-foreground"
                    >
                      {CATALOG_SORTS.map((sort) => (
                        <option key={sort} value={sort}>
                          {sortLabels[sort]}
                        </option>
                      ))}
                    </select>
                    <span
                      className="icon-[lucide--chevron-down] pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2"
                      aria-hidden
                    />
                  </span>
                </label>
              </div>
            </div>

            {filtering && (
              <div className="mb-3 flex flex-wrap items-center gap-1.5 text-[12px] text-muted-foreground">
                <span className="font-medium">
                  <Trans id="skills.activeFilters.label">Active:</Trans>
                </span>
                {query.q.trim() && (
                  <button
                    type="button"
                    onClick={() => setQ("")}
                    className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-[4px] border border-border bg-card px-2 text-foreground hover:border-border-strong"
                  >
                    <span>&quot;{query.q.trim()}&quot;</span>
                    <span className="icon-[lucide--x] size-3" aria-hidden />
                  </button>
                )}
                {activeGroup && (
                  <button
                    type="button"
                    onClick={() => setGroup(null)}
                    className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-[4px] border border-border bg-card px-2 text-foreground hover:border-border-strong"
                  >
                    <span>{activeGroup.title[locale]}</span>
                    <span className="icon-[lucide--x] size-3" aria-hidden />
                  </button>
                )}
                {query.tags.map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    onClick={() => toggleTag(tag)}
                    className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-[4px] border border-tint-border bg-accent px-2 text-accent-foreground"
                  >
                    <span>{SKILL_TAG_LABELS[tag][locale]}</span>
                    <span className="icon-[lucide--x] size-3" aria-hidden />
                  </button>
                ))}
                <button
                  type="button"
                  onClick={clear}
                  className="clay-focus-ring ml-1 font-medium text-link underline-offset-4 hover:underline"
                >
                  <Trans id="skills.activeFilters.clearAll">Clear all</Trans>
                </button>
              </div>
            )}

            {activeGroup && resultCount > 0 && (
              <div className="mb-4 flex items-start gap-3 rounded-[10px] border border-border bg-card p-4">
                <span className="grid size-8 shrink-0 place-items-center rounded-[8px] border border-border bg-muted text-link">
                  <span
                    className={cx(
                      getScenarioGroupIcon(activeGroup.id),
                      "size-4",
                    )}
                    aria-hidden
                  />
                </span>
                <div className="min-w-0">
                  <h2 className="type-h3">{activeGroup.title[locale]}</h2>
                  <p className="mt-1 text-[13.5px] leading-[1.55] text-muted-foreground">
                    {activeGroup.summary[locale]}
                  </p>
                </div>
              </div>
            )}

            {resultCount === 0 ? (
              <div className="flex flex-col items-center rounded-[10px] border border-dashed border-border-strong bg-card px-4 py-10 text-center">
                <span className="mb-3 grid size-10 place-items-center rounded-[8px] border border-border bg-muted text-muted-foreground">
                  <span
                    className="icon-[lucide--search-x] size-5"
                    aria-hidden
                  />
                </span>
                <h2 className="type-h3">
                  <Trans id="skills.empty.title">Nothing found</Trans>
                </h2>
                <p className="mt-1.5 max-w-md text-[13.5px] text-pretty text-muted-foreground">
                  {locale === "zh"
                    ? "未找到匹配的技能，试试其他关键词或减少筛选条件，也可以在 GitHub 提交需求。"
                    : "No matching skills found. Try another keyword, fewer filters, or request one on GitHub."}
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  <ClayButton size="sm" onClick={clear}>
                    <span
                      className="icon-[lucide--rotate-ccw] size-4"
                      aria-hidden
                    />
                    <Trans id="skills.empty.clear">Clear filters</Trans>
                  </ClayButton>
                  <ClayButton asChild variant="secondary" size="sm">
                    <a
                      href={requestSkillUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <span
                        className="icon-[lucide--github] size-4"
                        aria-hidden
                      />
                      <Trans id="skills.empty.request">
                        Request a skill on GitHub
                      </Trans>
                    </a>
                  </ClayButton>
                </div>
              </div>
            ) : sections ? (
              <div className="grid gap-6">
                {sections.map((section) => (
                  <FilterTransitionBlock
                    as="section"
                    key={section.group.id}
                    aria-labelledby={`skills-group-${section.group.id}`}
                  >
                    <div className="mb-2 flex items-center gap-2">
                      <span
                        className={cx(
                          getScenarioGroupIcon(section.group.id),
                          "size-4 shrink-0 text-muted-foreground",
                        )}
                        aria-hidden
                      />
                      <h2
                        id={`skills-group-${section.group.id}`}
                        className="text-[15px] leading-tight font-semibold text-foreground"
                      >
                        {section.group.title[locale]}
                      </h2>
                      <span className="type-mono text-[12px] text-muted-foreground">
                        {section.skills.length}
                      </span>
                    </div>
                    <ResultsView
                      view={view}
                      skills={section.skills}
                      featuredSlugs={featuredSlugs}
                    />
                  </FilterTransitionBlock>
                ))}
              </div>
            ) : (
              <ResultsView
                view={view}
                skills={results}
                featuredSlugs={featuredSlugs}
              />
            )}
          </div>
        </FilterTransitionGroup>
      </div>
    </>
  );
}
