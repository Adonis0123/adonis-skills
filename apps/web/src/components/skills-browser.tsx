"use client";

import { type FormEvent, useMemo } from "react";
import { AnimatePresence, m } from "motion/react";
import { Plural, Trans, useLingui } from "@lingui/react/macro";
import { GlassTabs } from "@/components/liquid-glass";
import { PRIMARY_SEARCH_ATTR } from "@/components/layout/header-search";
import { easings } from "@/components/motion/tokens";
import {
  GlassButton,
  GlassDropdownMenu,
  GlassDropdownMenuContent,
  GlassDropdownMenuItem,
  GlassDropdownMenuTrigger,
  GlassInput,
} from "@/components/ui";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { useThemeRevision } from "@/components/providers/theme-provider";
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
import { WORKBENCH_AGENTS } from "@/lib/skill-install";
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
import { type CatalogLayout, type SkillListItem } from "@/lib/skills";

interface SkillsBrowserProps {
  skills: SkillListItem[];
  layout: CatalogLayout;
  requestSkillUrl: string;
}

const sidebarItemClass = (selected: boolean) =>
  cx(
    "scenario-chip clay-focus-ring relative lg:h-9 lg:w-full lg:gap-2 lg:rounded-xl lg:border-transparent lg:px-2.5 lg:text-left",
    selected
      ? "border-tint-border !bg-transparent font-semibold text-accent-foreground hover:!bg-transparent lg:text-accent-foreground"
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
    <ul
      data-skill-results
      className="grid content-start gap-3 sm:grid-cols-2 xl:grid-cols-3"
    >
      {skills.map((skill) => (
        <li key={skill.slug} data-slug={skill.slug} className="min-w-0">
          <SkillCard
            skill={skill}
            featured={featuredSlugs.has(skill.slug)}
            listSlugs={slugs}
          />
        </li>
      ))}
    </ul>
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
  const { agent, setAgent } = useCatalogWorkbench();
  const themeRev = useThemeRevision();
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
    WORKBENCH_AGENTS.find((item) => item.id === agent)?.label ?? "Claude Code";

  const cycleHost = () => {
    const idx = WORKBENCH_AGENTS.findIndex((item) => item.id === agent);
    setAgent(WORKBENCH_AGENTS[(idx + 1) % WORKBENCH_AGENTS.length].id);
  };

  const viewOptions: {
    id: CatalogView;
    label: string;
    icon: React.ReactNode;
  }[] = [
    {
      id: "list",
      label: t({ id: "skills.view.list", message: "List" }),
      icon: (
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M3 5h.01" />
          <path d="M3 12h.01" />
          <path d="M3 19h.01" />
          <path d="M8 5h13" />
          <path d="M8 12h13" />
          <path d="M8 19h13" />
        </svg>
      ),
    },
    {
      id: "grid",
      label: t({ id: "skills.view.grid", message: "Cards" }),
      icon: (
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <rect width="7" height="7" x="3" y="3" rx="1" />
          <rect width="7" height="7" x="14" y="3" rx="1" />
          <rect width="7" height="7" x="14" y="14" rx="1" />
          <rect width="7" height="7" x="3" y="14" rx="1" />
        </svg>
      ),
    },
  ];

  const sortLabels: Record<CatalogSort, string> = {
    group: t({ id: "skills.sort.group", message: "By scenario" }),
    updated: t({ id: "skills.sort.updated", message: "Recently updated" }),
    name: t({ id: "skills.sort.name", message: "A–Z" }),
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    (
      event.currentTarget.querySelector("input") as HTMLInputElement | null
    )?.blur();
  };

  return (
    <>
      <header className="mb-3.5 border-b border-border pb-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-2.5">
            <h1 className="type-display">
              <Trans id="skills.title">All skills</Trans>
            </h1>
            <span className="type-mono text-[13px] text-muted-foreground">
              {totalCount}
            </span>
          </div>
          <p className="mt-1 max-w-2xl text-[13.5px] text-muted-foreground">
            <Trans id="skills.intro">
              {totalCount} skills for task dispatch, code review, Git, browser
              tools, frontend, docs, and media.
            </Trans>
          </p>
        </div>
      </header>
      <p className="sr-only" aria-live="polite">
        <Trans id="skills.search.resultCount">
          {resultCount} of {totalCount} skills shown
        </Trans>
      </p>

      <div className="grid gap-4 lg:grid-cols-[196px_minmax(0,1fr)] lg:gap-5">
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
                  {!query.group && (
                    <m.span
                      layoutId="skills-sidebar-active"
                      aria-hidden="true"
                      transition={{
                        type: "spring",
                        stiffness: 460,
                        damping: 36,
                      }}
                      className="pointer-events-none absolute inset-0 rounded-[inherit] bg-accent"
                    />
                  )}
                  <span
                    className="icon-[lucide--layout-grid] relative z-10 size-4 shrink-0"
                    aria-hidden
                  />
                  <span className="relative z-10 truncate lg:flex-1 lg:text-left">
                    <Trans id="skills.sidebar.all">All</Trans>
                  </span>
                  <span
                    className={cx(
                      "type-mono relative z-10 text-[11.5px]",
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
                      {selected && (
                        <m.span
                          layoutId="skills-sidebar-active"
                          aria-hidden="true"
                          transition={{
                            type: "spring",
                            stiffness: 460,
                            damping: 36,
                          }}
                          className="pointer-events-none absolute inset-0 rounded-[inherit] bg-accent"
                        />
                      )}
                      <span
                        className={cx(
                          getScenarioGroupIcon(group.id),
                          "relative z-10 size-4 shrink-0",
                        )}
                        aria-hidden
                      />
                      <span className="relative z-10 truncate lg:min-w-0 lg:flex-1 lg:text-left">
                        {group.title[locale]}
                      </span>
                      <span
                        className={cx(
                          "type-mono relative z-10 text-[11.5px]",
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

        <div className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2.5">
            <form
              role="search"
              onSubmit={onSubmit}
              className="w-full min-w-[280px] flex-1 lg:max-w-[420px]"
            >
              <GlassInput
                size="md"
                type="search"
                value={query.q}
                onValueChange={(next) => setQ(next)}
                clearLabel={t({
                  id: "skills.search.clear",
                  message: "Clear search",
                })}
                aria-label={t({
                  id: "skills.search.aria",
                  message: "Search skills",
                })}
                placeholder={t({
                  id: "skills.search.placeholder",
                  message: "Filter by task, skill name, or tag…",
                })}
                start={
                  <span
                    className="icon-[lucide--search] size-4 shrink-0 text-muted-foreground"
                    aria-hidden
                  />
                }
                end={
                  <span className="type-mono shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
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
                }
                className="w-full"
                {...{ [PRIMARY_SEARCH_ATTR]: "" }}
              />
            </form>

            <div className="flex flex-wrap items-center gap-2">
              <GlassButton
                type="button"
                size="md"
                onClick={cycleHost}
                aria-label={t({
                  id: "skills.cycleHost.aria",
                  message: `Switch copy command host (current: ${activeHostLabel})`,
                })}
                title={t({
                  id: "skills.cycleHost.title",
                  message: "Switch copy command host",
                })}
              >
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="icon-[lucide--terminal] size-4 text-link"
                    aria-hidden
                  />
                  <span>{activeHostLabel}</span>
                </span>
              </GlassButton>

              <GlassTabs
                key={`skills-view-${themeRev}`}
                aria-label={t({ id: "skills.view.aria", message: "Layout" })}
                size="md"
                value={view}
                onValueChange={(next) => setView(next as CatalogView)}
                className="border border-border bg-muted dark:bg-muted"
                highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
                options={viewOptions.map((option) => ({
                  value: option.id,
                  label: option.label,
                  icon: option.icon,
                }))}
              />

              <GlassDropdownMenu>
                <GlassDropdownMenuTrigger asChild>
                  <GlassButton
                    type="button"
                    size="md"
                    aria-label={t({
                      id: "skills.sort.label",
                      message: "Sort",
                    })}
                    className="group"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <span
                        className="icon-[lucide--arrow-up-down] size-3.5 text-muted-foreground"
                        aria-hidden
                      />
                      <span>{sortLabels[query.sort]}</span>
                      <span
                        className="icon-[lucide--chevron-down] size-3.5 text-muted-foreground transition-transform duration-200 group-data-[state=open]:rotate-180"
                        aria-hidden
                      />
                    </span>
                  </GlassButton>
                </GlassDropdownMenuTrigger>
                <GlassDropdownMenuContent align="end">
                  {CATALOG_SORTS.map((sort) => (
                    <GlassDropdownMenuItem
                      key={sort}
                      onSelect={() => setSort(sort)}
                    >
                      <span
                        className={cx(
                          "icon-[lucide--check] size-3.5",
                          query.sort === sort
                            ? "opacity-100 text-link"
                            : "opacity-0",
                        )}
                        aria-hidden
                      />
                      <span>{sortLabels[sort]}</span>
                    </GlassDropdownMenuItem>
                  ))}
                </GlassDropdownMenuContent>
              </GlassDropdownMenu>
            </div>
          </div>

          <AnimatePresence initial={false}>
            {filtering && (
              <m.div
                key="skills-active-filters"
                initial={{ height: 0, opacity: 0 }}
                animate={{
                  height: "auto",
                  opacity: 1,
                  transition: { duration: 0.2, ease: easings.softOut },
                }}
                exit={{
                  height: 0,
                  opacity: 0,
                  transition: { duration: 0.16, ease: easings.exit },
                }}
                className="overflow-hidden"
              >
                <div className="mb-3 flex flex-wrap items-center gap-1.5 text-[12px] text-muted-foreground">
                  <span className="font-medium">
                    <Trans id="skills.activeFilters.label">Active:</Trans>
                  </span>
                  <AnimatePresence mode="popLayout" initial={false}>
                    {query.q.trim() && (
                      <m.button
                        key="filter-q"
                        layout="position"
                        type="button"
                        initial={{ opacity: 0, scale: 0.88 }}
                        animate={{
                          opacity: 1,
                          scale: 1,
                          transition: {
                            duration: 0.16,
                            ease: easings.softOut,
                          },
                        }}
                        exit={{
                          opacity: 0,
                          scale: 0.88,
                          transition: {
                            duration: 0.12,
                            ease: easings.exit,
                          },
                        }}
                        onClick={() => setQ("")}
                        className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-full border border-border bg-card px-2.5 text-foreground transition-[border-color,background-color,transform] duration-150 hover:border-border-strong active:scale-95"
                      >
                        <span>&quot;{query.q.trim()}&quot;</span>
                        <span className="icon-[lucide--x] size-3" aria-hidden />
                      </m.button>
                    )}
                    {activeGroup && (
                      <m.button
                        key={`filter-group:${activeGroup.id}`}
                        layout="position"
                        type="button"
                        initial={{ opacity: 0, scale: 0.88 }}
                        animate={{
                          opacity: 1,
                          scale: 1,
                          transition: {
                            duration: 0.16,
                            ease: easings.softOut,
                          },
                        }}
                        exit={{
                          opacity: 0,
                          scale: 0.88,
                          transition: {
                            duration: 0.12,
                            ease: easings.exit,
                          },
                        }}
                        onClick={() => setGroup(null)}
                        className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-full border border-border bg-card px-2.5 text-foreground transition-[border-color,background-color,transform] duration-150 hover:border-border-strong active:scale-95"
                      >
                        <span>{activeGroup.title[locale]}</span>
                        <span className="icon-[lucide--x] size-3" aria-hidden />
                      </m.button>
                    )}
                    {query.tags.map((tag) => (
                      <m.button
                        key={`filter-tag:${tag}`}
                        layout="position"
                        type="button"
                        initial={{ opacity: 0, scale: 0.88 }}
                        animate={{
                          opacity: 1,
                          scale: 1,
                          transition: {
                            duration: 0.16,
                            ease: easings.softOut,
                          },
                        }}
                        exit={{
                          opacity: 0,
                          scale: 0.88,
                          transition: {
                            duration: 0.12,
                            ease: easings.exit,
                          },
                        }}
                        onClick={() => toggleTag(tag)}
                        className="clay-focus-ring inline-flex h-6 items-center gap-1 rounded-full border border-tint-border bg-accent px-2.5 text-accent-foreground transition-[border-color,background-color,transform] duration-150 active:scale-95"
                      >
                        <span>{SKILL_TAG_LABELS[tag][locale]}</span>
                        <span className="icon-[lucide--x] size-3" aria-hidden />
                      </m.button>
                    ))}
                  </AnimatePresence>
                  <button
                    type="button"
                    onClick={clear}
                    className="clay-focus-ring ml-1 font-medium text-link underline-offset-4 hover:underline"
                  >
                    <Trans id="skills.activeFilters.clearAll">Clear all</Trans>
                  </button>
                </div>
              </m.div>
            )}
          </AnimatePresence>

          <AnimatePresence initial={false}>
            {activeGroup && resultCount > 0 && (
              <m.div
                key={`group-banner:${activeGroup.id}`}
                initial={{ height: 0, opacity: 0 }}
                animate={{
                  height: "auto",
                  opacity: 1,
                  transition: { duration: 0.22, ease: easings.softOut },
                }}
                exit={{
                  height: 0,
                  opacity: 0,
                  transition: { duration: 0.18, ease: easings.exit },
                }}
                className="overflow-hidden"
              >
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
              </m.div>
            )}
          </AnimatePresence>

          <AnimatePresence mode="wait" initial={false}>
            {resultCount === 0 ? (
              <m.div
                key="skills-empty"
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{
                  opacity: 1,
                  scale: 1,
                  transition: { duration: 0.16, ease: easings.softOut },
                }}
                exit={{
                  opacity: 0,
                  scale: 0.98,
                  transition: { duration: 0.12, ease: easings.exit },
                }}
                className="flex flex-col items-center rounded-[10px] border border-dashed border-border-strong bg-card px-4 py-10 text-center"
              >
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
              </m.div>
            ) : (
              <m.div
                key={`skills-results:${view}:${query.group ?? "all"}:${query.sort}`}
                initial={{ opacity: 0, y: 5 }}
                animate={{
                  opacity: 1,
                  y: 0,
                  transition: { duration: 0.16, ease: easings.softOut },
                }}
                exit={{
                  opacity: 0,
                  y: -3,
                  transition: { duration: 0.12, ease: easings.exit },
                }}
              >
                {sections ? (
                  <div className="grid gap-6">
                    {sections.map((section) => (
                      <section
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
                      </section>
                    ))}
                  </div>
                ) : (
                  <ResultsView
                    view={view}
                    skills={results}
                    featuredSlugs={featuredSlugs}
                  />
                )}
              </m.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
