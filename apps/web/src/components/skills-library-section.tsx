"use client";

import Image from "next/image";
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
import { PressScale } from "@/components/motion/press-scale";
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
import {
  getIllustrationSrc,
  type CatalogLayout,
  type SkillListItem,
} from "@/lib/skills";

interface SkillsLibrarySectionProps {
  skills: SkillListItem[];
  layout: CatalogLayout;
}

const EMPTY_ILLUSTRATION = "group-review.webp";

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
      className="scroll-mt-24"
    >
      <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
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
          className="search-bar home-search order-3 flex h-10 w-full items-center gap-2 pr-1.5 pl-3 sm:order-2 sm:w-auto sm:flex-1 sm:max-w-[26rem]"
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
            className="h-full min-w-0 flex-1 appearance-none bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
          />
          {query.q ? (
            <button
              type="button"
              onClick={() => {
                setQ("");
                inputRef.current?.focus();
              }}
              className="clay-focus-ring relative flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground"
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
              className="type-mono mr-1 hidden rounded-[6px] bg-muted px-1.5 text-[11px] leading-5 text-muted-foreground sm:inline"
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
            className="clay-focus-ring ink-box ink-box--sm inline-flex h-9 items-center gap-1.5 bg-card px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground hover:[--ink-line:var(--primary)]"
          >
            <span
              className="icon-[lucide--terminal] size-3.5 text-link"
              aria-hidden
            />
            <span className="max-sm:hidden">{activeHostLabel}</span>
          </button>

          <div
            role="group"
            aria-label={t({ id: "skills.view.aria", message: "Layout" })}
            className="ink-box ink-box--sm flex h-9 items-center gap-0.5 bg-card p-0.5"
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
                    "clay-focus-ring grid size-7 place-items-center rounded-[7px] transition-colors pointer-coarse:size-8",
                    selected
                      ? "bg-accent text-accent-foreground"
                      : "text-muted-foreground hover:bg-hover hover:text-foreground",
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
        className="home-chip-scroller -mx-[var(--site-gutter)] mt-2.5 min-w-0 scroll-mt-24 overflow-x-auto px-[var(--site-gutter)] py-1 lg:mx-0 lg:overflow-visible lg:px-0 lg:[mask-image:none]"
      >
        <ul className="flex w-max gap-1.5 pr-8 lg:w-auto lg:flex-wrap lg:pr-0">
          <li>
            <PressScale noLift>
              <button
                type="button"
                aria-pressed={!query.group}
                onClick={() => setGroup(null)}
                className={cx(
                  "scenario-chip home-chip clay-focus-ring",
                  !query.group && "scenario-chip--selected",
                )}
              >
                <span className="art-avatar grid size-[22px] place-items-center text-muted-foreground">
                  <span
                    className="icon-[lucide--layout-grid] size-3"
                    aria-hidden
                  />
                </span>
                <Trans id="home.scenarios.all">All</Trans>
                <span className="type-mono text-[11px] text-muted-foreground">
                  {matched.length}
                </span>
              </button>
            </PressScale>
          </li>

          {layout.groups.map((group) => {
            const selected = query.group === group.id;
            const count = groupCounts.get(group.id) ?? 0;
            return (
              <li key={group.id}>
                <PressScale noLift>
                  <button
                    type="button"
                    aria-pressed={selected}
                    disabled={count === 0 && !selected}
                    onClick={() => setGroup(selected ? null : group.id)}
                    className={cx(
                      "scenario-chip home-chip clay-focus-ring disabled:opacity-50",
                      selected && "scenario-chip--selected",
                    )}
                  >
                    <span className="art-avatar size-[22px]">
                      <Image
                        src={getIllustrationSrc(group.illustration)}
                        alt=""
                        width={1024}
                        height={1024}
                        sizes="22px"
                      />
                    </span>
                    {group.title[locale]}
                    <span className="type-mono text-[11px] text-muted-foreground">
                      {count}
                    </span>
                  </button>
                </PressScale>
              </li>
            );
          })}
        </ul>
      </nav>

      <FilterTransitionGroup id="home-catalog">
        <div className="mt-2.5">
          {resultCount === 0 ? (
            <div className="ink-box ink-box--dashed flex flex-wrap items-center gap-x-5 gap-y-3 bg-card px-4 py-4 md:px-5">
              <span className="art-avatar size-14">
                <Image
                  src={getIllustrationSrc(EMPTY_ILLUSTRATION)}
                  alt=""
                  width={1024}
                  height={1024}
                  sizes="56px"
                />
              </span>
              <div className="min-w-0 flex-1">
                <h3 className="font-heading text-base font-bold text-pretty">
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
                <p className="mt-0.5 text-sm text-pretty text-muted-foreground">
                  <Trans id="home.search.emptyHint.query">
                    Kiki looked everywhere. Try another word, in English or
                    Chinese.
                  </Trans>
                </p>
              </div>
              <PressScale>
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
              </PressScale>
            </div>
          ) : view === "grid" ? (
            <ul
              data-skill-results
              className="grid content-start gap-3.5 sm:grid-cols-2 lg:grid-cols-3"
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

/** The three Featured Skills under the list: a one-row header, then one row of cards. */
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
      className="home-section ink-rule-t"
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
      <StaggerList as="ul" className="grid gap-4 lg:grid-cols-3">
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
