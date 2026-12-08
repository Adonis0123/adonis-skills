"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { AnimatePresence, m } from "motion/react";
import { Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { GlassTabs } from "@/components/liquid-glass";
import { IconSwap } from "@/components/motion/press-scale";
import { SectionReveal } from "@/components/motion/section-reveal";
import { easings } from "@/components/motion/tokens";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { useThemeRevision } from "@/components/providers/theme-provider";
import { ScrollableCode } from "@/components/scrollable-code";
import { cx } from "@/components/ui/utils";
import { toast } from "@/components/ui/toast";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { PLUGIN_HOST_LABELS, PLUGIN_TRIGGER_LABELS } from "@/config/plugins";
import { SKILL_TAG_SEARCH_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import { filterByQueryAndTags, sortCatalogSkills } from "@/lib/catalog-query";
import type { PluginItem } from "@/lib/plugin-schema";
import { countByGroup } from "@/lib/skill-groups";
import { WORKBENCH_AGENTS, workbenchInstallCommand } from "@/lib/skill-install";
import type { CatalogLayout, SkillListItem } from "@/lib/skills";

const NARROW_HOST_MQ = "(max-width: 420px)";
const subscribeNarrowHost = (onStoreChange: () => void) => {
  const mql = window.matchMedia(NARROW_HOST_MQ);
  mql.addEventListener("change", onStoreChange);
  return () => mql.removeEventListener("change", onStoreChange);
};
const getNarrowHostSnapshot = () => window.matchMedia(NARROW_HOST_MQ).matches;
const getNarrowHostServer = () => false;

export interface HomeDubWorkbenchProps {
  skills: readonly SkillListItem[];
  layout: CatalogLayout;
  plugins: readonly PluginItem[];
}

export function HomeDubWorkbench({
  skills,
  layout,
  plugins,
}: HomeDubWorkbenchProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const {
    agent,
    setAgent,
    globalInstall,
    selectedSlugs,
    setSelectedSlugs,
    isSelected,
    toggleSkill,
    openPeek,
  } = useCatalogWorkbench();

  const [scenarioGroup, setScenarioGroup] = useState<string | null>(null);
  const [queryText, setQueryText] = useState("");
  const isNarrowHost = useSyncExternalStore(
    subscribeNarrowHost,
    getNarrowHostSnapshot,
    getNarrowHostServer,
  );
  const themeRev = useThemeRevision();

  const { copied: heroCopied, copy: copyHero } = useCopyToClipboard(1600);
  const { copy: copyDirect } = useCopyToClipboard(1500);
  const [copiedRowSlug, setCopiedRowSlug] = useState<string | null>(null);
  const rowCopyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (rowCopyTimerRef.current !== null) {
        window.clearTimeout(rowCopyTimerRef.current);
      }
    };
  }, []);

  const command = useMemo(
    () =>
      workbenchInstallCommand(selectedSlugs, agent, {
        global: globalInstall,
      }),
    [selectedSlugs, agent, globalInstall],
  );

  const groupCounts = useMemo(() => countByGroup(skills), [skills]);

  const sortedAllSkills = useMemo(
    () => sortCatalogSkills(skills, "updated", layout, locale),
    [skills, layout, locale],
  );

  const visibleSkills = useMemo(() => {
    const searched = filterByQueryAndTags(
      sortedAllSkills,
      { q: queryText, tags: [] },
      SKILL_TAG_SEARCH_LABELS,
    );
    return scenarioGroup
      ? searched.filter((item) => item.catalog.group === scenarioGroup)
      : searched;
  }, [sortedAllSkills, queryText, scenarioGroup]);

  const visibleSlugs = useMemo(
    () => visibleSkills.map((item) => item.slug),
    [visibleSkills],
  );

  const onResetSelection = () => {
    setSelectedSlugs([]);
    toast.success(
      locale === "zh"
        ? `已恢复全部 ${skills.length} 项安装命令`
        : `Reset to all ${skills.length} skills`,
    );
  };

  const onCopyHeroCommand = async () => {
    if (await copyHero(command)) {
      toast.success(
        locale === "zh" ? `已复制：${command}` : "Copied install command",
      );
    }
  };

  const onCopySkillRow = async (slug: string) => {
    const cmd = workbenchInstallCommand([slug], agent, {
      global: globalInstall,
    });
    if (await copyDirect(cmd)) {
      setCopiedRowSlug(slug);
      if (rowCopyTimerRef.current !== null) {
        window.clearTimeout(rowCopyTimerRef.current);
      }
      rowCopyTimerRef.current = window.setTimeout(() => {
        setCopiedRowSlug(null);
      }, 1500);
      toast.success(locale === "zh" ? `已复制：${cmd}` : `Copied: ${cmd}`);
    }
  };

  const onToggleSkillItem = (slug: string, name: string) => {
    const wasSelected = isSelected(slug);
    toggleSkill(slug);
    toast.success(
      locale === "zh"
        ? wasSelected
          ? `已移出清单：${name}`
          : `已加入清单：${name}`
        : wasSelected
          ? `Removed ${name}`
          : `Added ${name}`,
    );
  };

  return (
    <div className="flex w-full flex-col">
      {/* Part 1: Compact Pure-White Centered Hero */}
      <section
        aria-labelledby="home-hero-title"
        className="site-frame flex flex-col items-center pt-4 pb-5 text-center"
      >
        <SectionReveal delay={0} className="max-w-[760px]">
          <h1
            id="home-hero-title"
            className="v6-hero-title text-balance [word-break:keep-all]"
          >
            <Trans id="home.hero.title">
              Coding agent skills I use every day
            </Trans>
          </h1>
        </SectionReveal>

        <SectionReveal delay={35} className="mt-2 max-w-[660px]">
          <p className="text-[14.5px] leading-[1.5] text-muted-foreground text-balance [word-break:keep-all] sm:text-[15px]">
            <Trans id="home.hero.subtitle">
              Task dispatch, Git worktree cleanup, cross-model review, and
              browser verification in one install command.
            </Trans>
          </p>
        </SectionReveal>

        {/* Liquid-Glass Host Switcher */}
        <SectionReveal
          delay={70}
          className="mt-3.5 flex max-w-full flex-col items-center"
        >
          <GlassTabs
            key={`hero-host-${themeRev}`}
            aria-label={t({
              id: "home.hero.hostGroupAria",
              message: "Target AI coding agent",
            })}
            size={isNarrowHost ? "sm" : "md"}
            value={agent}
            onValueChange={(next) => setAgent(next)}
            className="max-w-full border border-border bg-muted dark:bg-muted"
            highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
            options={WORKBENCH_AGENTS.map((item) => ({
              value: item.id,
              label: item.label,
            }))}
          />
        </SectionReveal>

        {/* Single-Line White CLI Box */}
        <SectionReveal delay={105} className="mt-2 w-full max-w-[660px]">
          <div className="v6-hero-cli">
            <span aria-hidden="true" className="v6-cli-beam" />
            <span
              className="select-none font-mono text-[13px] font-semibold text-link"
              aria-hidden="true"
            >
              $
            </span>
            <ScrollableCode
              data-testid="hero-cli-command"
              codeClassName="text-left text-[12.5px]"
            >
              <AnimatePresence mode="wait" initial={false}>
                <m.span
                  key={command}
                  initial={{ opacity: 0, y: 3 }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    transition: { duration: 0.14, ease: easings.softOut },
                  }}
                  exit={{
                    opacity: 0,
                    y: -2,
                    transition: { duration: 0.1, ease: easings.exit },
                  }}
                  className="inline-block"
                >
                  {command}
                </m.span>
              </AnimatePresence>
            </ScrollableCode>
            <div className="flex shrink-0 items-center gap-2">
              <AnimatePresence initial={false}>
                {selectedSlugs.length > 0 && (
                  <m.button
                    key="hero-reset-btn"
                    type="button"
                    initial={{ opacity: 0, scale: 0.9 }}
                    animate={{
                      opacity: 1,
                      scale: 1,
                      transition: { duration: 0.16, ease: easings.softOut },
                    }}
                    exit={{
                      opacity: 0,
                      scale: 0.9,
                      transition: { duration: 0.12, ease: easings.exit },
                    }}
                    onClick={onResetSelection}
                    className="clay-focus-ring inline-flex h-[34px] items-center rounded-full border border-border bg-card px-3 text-[12px] font-medium text-muted-foreground transition-[border-color,background-color,color,transform] duration-150 hover:border-border-strong hover:bg-muted hover:text-foreground active:scale-[0.96]"
                  >
                    <Trans id="home.hero.reset">Reset</Trans>
                  </m.button>
                )}
              </AnimatePresence>
              <button
                type="button"
                data-copied={heroCopied || undefined}
                onClick={onCopyHeroCommand}
                className="v6-btn-primary clay-focus-ring px-4"
              >
                <IconSwap
                  swapKey={heroCopied ? "copied" : "idle"}
                  className="size-3.5 shrink-0"
                >
                  <span
                    className={cx(
                      "size-3.5",
                      heroCopied
                        ? "icon-[lucide--check]"
                        : "icon-[lucide--copy]",
                    )}
                    aria-hidden="true"
                  />
                </IconSwap>
                <span className="inline-grid place-items-center">
                  <span
                    aria-hidden={heroCopied || undefined}
                    className={cx(
                      "col-start-1 row-start-1 transition-opacity duration-150",
                      heroCopied ? "opacity-0 select-none" : "opacity-100",
                    )}
                  >
                    <Trans id="home.hero.copy">Copy</Trans>
                  </span>
                  <span
                    aria-hidden={!heroCopied || undefined}
                    className={cx(
                      "col-start-1 row-start-1 transition-opacity duration-150",
                      heroCopied ? "opacity-100" : "opacity-0 select-none",
                    )}
                  >
                    <Trans id="home.hero.copied">Copied</Trans>
                  </span>
                </span>
              </button>
            </div>
          </div>
        </SectionReveal>
      </section>

      {/* Part 2: Direct Natural-Scroll 34-Skill Directory (aligned cleanly to site-frame) */}
      <section
        aria-label={t({
          id: "home.catalog.aria",
          message: "Skills directory",
        })}
        className="site-frame pb-6"
      >
        <SectionReveal delay={140}>
          <div
            data-testid="home-skills-panel"
            className="overflow-hidden rounded-[12px] border border-border bg-card"
          >
            {/* Header Row 1: Search Input + Count / Full Workspace Link */}
            <div className="flex flex-wrap items-center justify-between gap-2.5 px-4 pt-3 pb-2">
              <div className="relative w-full sm:w-[300px]">
                <span
                  className="icon-[lucide--search] pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={queryText}
                  onChange={(e) => setQueryText(e.target.value)}
                  placeholder={t({
                    id: "home.catalog.searchPlaceholder",
                    message: "Search name or keyword...",
                  })}
                  aria-label={t({
                    id: "home.catalog.searchAria",
                    message: "Search skills",
                  })}
                  className="clay-focus-ring h-8 w-full appearance-none rounded-[8px] border border-border bg-muted pr-7 pl-8 text-[12.5px] text-foreground placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
                />
                {queryText ? (
                  <button
                    type="button"
                    onClick={() => setQueryText("")}
                    aria-label={t({
                      id: "home.catalog.clearSearch",
                      message: "Clear search",
                    })}
                    className="absolute top-1/2 right-2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                  >
                    <span
                      className="icon-[lucide--x] size-3.5"
                      aria-hidden="true"
                    />
                  </button>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-3 text-[12.5px]">
                <span className="font-mono text-muted-foreground">
                  <Trans id="home.catalog.countLabel">
                    {visibleSkills.length} / {skills.length} skills
                  </Trans>
                </span>
                <LocaleLink
                  href="/skills"
                  className="clay-focus-link-ring font-medium text-link hover:underline"
                >
                  <Trans id="home.catalog.footerLink">
                    Full filters workspace →
                  </Trans>
                </LocaleLink>
              </div>
            </div>

            {/* Header Row 2: Unclipped Wrapped Scenario Filter Pills */}
            <div
              className="flex flex-wrap items-center gap-1.5 border-b border-border px-4 pb-3"
              role="group"
              aria-label={t({
                id: "home.catalog.groupFilterAria",
                message: "Filter skills by scenario",
              })}
            >
              <button
                type="button"
                onClick={() => setScenarioGroup(null)}
                className={cx(
                  "prism-chip clay-focus-ring inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-[12px] font-medium whitespace-nowrap",
                  scenarioGroup === null
                    ? "border-primary bg-accent text-accent-foreground"
                    : "border-border bg-card text-muted-foreground hover:text-foreground",
                )}
              >
                <span>
                  <Trans id="home.catalog.allGroups">All</Trans>
                </span>
                <span className="font-mono text-[11px]">{skills.length}</span>
              </button>
              {layout.groups.map((group) => {
                const selected = scenarioGroup === group.id;
                const count = groupCounts.get(group.id) ?? 0;
                if (count === 0) return null;
                return (
                  <button
                    key={group.id}
                    type="button"
                    onClick={() => setScenarioGroup(selected ? null : group.id)}
                    className={cx(
                      "prism-chip clay-focus-ring inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-[12px] font-medium whitespace-nowrap",
                      selected
                        ? "border-primary bg-accent text-accent-foreground"
                        : "border-border bg-card text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <span
                      className={cx(
                        getScenarioGroupIcon(group.id),
                        "size-3.5 shrink-0",
                      )}
                      aria-hidden="true"
                    />
                    <span>{group.title[locale]}</span>
                    <span className="font-mono text-[11px]">{count}</span>
                  </button>
                );
              })}
            </div>

            {/* Natural-Scroll Skill List Body (Zero inner scroll box, Zero monogram square) */}
            <AnimatePresence mode="wait" initial={false}>
              {visibleSkills.length === 0 ? (
                <m.div
                  key="home-empty"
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
                  className="flex flex-col items-center justify-center gap-2 py-8 text-center"
                >
                  <p className="text-[13.5px] text-muted-foreground">
                    <Trans id="home.catalog.empty">
                      No skills match the current filter.
                    </Trans>
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      setQueryText("");
                      setScenarioGroup(null);
                    }}
                    className="clay-focus-ring rounded-full border border-border bg-card px-3 py-1 text-[12px] font-medium text-foreground hover:border-border-strong hover:bg-muted"
                  >
                    <Trans id="home.catalog.clearFilter">Clear filters</Trans>
                  </button>
                </m.div>
              ) : (
                <m.div
                  key={`home-list:${scenarioGroup ?? "all"}:${queryText.trim().toLowerCase()}`}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    transition: { duration: 0.16, ease: easings.softOut },
                  }}
                  exit={{
                    opacity: 0,
                    transition: { duration: 0.1, ease: easings.exit },
                  }}
                  className="divide-y divide-border"
                >
                  {visibleSkills.map((skill) => {
                    const picked = isSelected(skill.slug);
                    const rowCopied = copiedRowSlug === skill.slug;
                    const displayName = skill.catalog.displayName[locale];
                    const summary =
                      locale === "zh"
                        ? skill.catalog.summary_zh
                        : skill.catalog.summary;
                    return (
                      <div
                        key={skill.slug}
                        data-skill-row={skill.slug}
                        className="prism-skill-row flex flex-col gap-2 px-4 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                      >
                        <span aria-hidden="true" className="prism-row-beam" />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                            <button
                              type="button"
                              onClick={() => openPeek(skill.slug, visibleSlugs)}
                              className="clay-focus-link-ring text-left text-[14px] font-semibold text-foreground"
                            >
                              <span className="prism-row-title">
                                {displayName}
                              </span>
                            </button>
                            <span className="font-mono text-[11.5px] text-muted-foreground">
                              {skill.slug}
                            </span>
                          </div>
                          <p className="mt-0.5 line-clamp-1 text-[12.5px] leading-[1.45] text-muted-foreground">
                            {summary}
                          </p>
                        </div>

                        <div className="prism-row-actions flex shrink-0 items-center gap-2 self-end sm:self-center">
                          <button
                            type="button"
                            data-picked={picked || undefined}
                            onClick={() =>
                              onToggleSkillItem(skill.slug, displayName)
                            }
                            className="v6-act-btn prism-chip clay-focus-ring"
                          >
                            <IconSwap
                              swapKey={picked ? "picked" : "idle"}
                              className="size-3 shrink-0"
                            >
                              <span
                                className={cx(
                                  "size-3",
                                  picked
                                    ? "icon-[lucide--check]"
                                    : "icon-[lucide--plus]",
                                )}
                                aria-hidden="true"
                              />
                            </IconSwap>
                            <span>
                              {picked ? (
                                <Trans id="home.catalog.inTray">In list</Trans>
                              ) : (
                                <Trans id="home.catalog.add">Add</Trans>
                              )}
                            </span>
                          </button>
                          <button
                            type="button"
                            onClick={() => onCopySkillRow(skill.slug)}
                            aria-label={t({
                              id: "home.catalog.copySkillAria",
                              message: `Copy install command for ${displayName}`,
                            })}
                            className="prism-row-copy prism-chip clay-focus-ring inline-flex h-7 items-center gap-1 rounded-full border border-border bg-card px-2.5 font-mono text-[11.5px] font-medium text-muted-foreground transition-[border-color,background-color,color,transform] duration-150 hover:text-foreground active:scale-[0.96]"
                          >
                            <IconSwap
                              swapKey={rowCopied ? "copied" : "idle"}
                              className="size-3 shrink-0"
                            >
                              <span
                                className={cx(
                                  "size-3",
                                  rowCopied
                                    ? "icon-[lucide--check] text-link"
                                    : "icon-[lucide--copy]",
                                )}
                                aria-hidden="true"
                              />
                            </IconSwap>
                            <span>
                              {rowCopied ? (
                                <Trans id="home.catalog.copied">Copied</Trans>
                              ) : (
                                <Trans id="home.catalog.copy">Copy</Trans>
                              )}
                            </span>
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </m.div>
              )}
            </AnimatePresence>
          </div>
        </SectionReveal>
      </section>

      {/* Part 3: Compact Hook Plugins Strip */}
      <section
        aria-labelledby="home-plugins-heading"
        className="site-frame pb-6"
      >
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
          <h2
            id="home-plugins-heading"
            className="text-[16px] font-semibold tracking-tight text-foreground"
          >
            <Trans id="home.plugins.title">
              Deterministic Hook plugins ({plugins.length})
            </Trans>
          </h2>
          <LocaleLink
            href="/plugins"
            className="clay-focus-link-ring inline-flex items-center gap-1 text-[13px] font-medium text-muted-foreground transition-colors hover:text-foreground"
          >
            <span>
              <Trans id="home.plugins.viewAll">View all plugins</Trans>
            </span>
            <span
              className="icon-[lucide--arrow-right] size-3.5"
              aria-hidden="true"
            />
          </LocaleLink>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {plugins.map((plugin, index) => (
            <m.div
              key={plugin.name}
              initial={{ opacity: 0, y: 10 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.15 }}
              transition={{
                duration: 0.22,
                delay: index * 0.035,
                ease: easings.softOut,
              }}
              className="min-w-0"
            >
              <LocaleLink
                href={`/plugins/${plugin.name}`}
                className="prism-card clay-focus-link-ring group flex h-full flex-col justify-between gap-2.5 rounded-[12px] border border-border bg-card p-3.5"
              >
                <span aria-hidden="true" className="prism-card-beam" />
                <div className="min-w-0">
                  <span className="block truncate font-mono text-[13px] font-semibold text-foreground">
                    {plugin.name}
                  </span>
                  {plugin.triggers[0] ? (
                    <span className="mt-1 inline-block rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                      {PLUGIN_TRIGGER_LABELS[plugin.triggers[0]][locale]}
                    </span>
                  ) : null}
                  <p className="mt-2 line-clamp-2 text-[12.5px] leading-relaxed text-muted-foreground">
                    {plugin.effect[locale]}
                  </p>
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-border pt-2 text-[11.5px] text-muted-foreground">
                  <span className="truncate font-mono">
                    {plugin.hosts
                      .map((host) => PLUGIN_HOST_LABELS[host])
                      .join(" · ")}
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-0.5 font-medium transition-colors group-hover:text-foreground">
                    <Trans id="home.plugins.inspect">Rules</Trans>
                    <span
                      className="icon-[lucide--arrow-up-right] size-3"
                      aria-hidden="true"
                    />
                  </span>
                </div>
              </LocaleLink>
            </m.div>
          ))}
        </div>
      </section>
    </div>
  );
}
