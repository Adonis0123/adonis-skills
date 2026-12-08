"use client";

import { useRouter } from "next/navigation";
import { AnimatePresence, m } from "motion/react";
import {
  type KeyboardEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { easings } from "@/components/motion/tokens";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogTitle,
} from "@/components/ui/dialog";
import { GlassButton } from "@/components/ui/glass-button";
import { GlassTabs } from "@/components/liquid-glass";
import { useThemeRevision } from "@/components/providers/theme-provider";
import { toast } from "@/components/ui/toast";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { PLUGIN_CATEGORY_LABELS } from "@/config/plugins";
import { SKILL_TAG_SEARCH_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { withLocalePath } from "@/i18n/href";
import {
  claudeInstallCommand,
  codexInstallCommand,
} from "@/lib/plugin-install";
import { pluginMarketplace } from "@/lib/plugins-meta";
import { WORKBENCH_AGENTS, workbenchInstallCommand } from "@/lib/skill-install";
import { searchSkills } from "@/lib/skill-search";

type PaletteScope = "all" | "skills" | "plugins";

type PaletteEntry =
  | {
      kind: "skill";
      id: string;
      slug: string;
      title: string;
      subtitle: string;
      href: string;
      command: string;
      badge?: string;
    }
  | {
      kind: "plugin";
      id: string;
      name: string;
      title: string;
      subtitle: string;
      href: string;
      command: string;
      badge?: string;
    }
  | {
      kind: "group";
      id: string;
      groupId: string;
      title: string;
      subtitle: string;
      badge?: string;
      href: string;
    };

export function CommandPalette() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const themeRev = useThemeRevision();
  const router = useRouter();
  const {
    skills,
    layout,
    plugins,
    agent,
    setAgent,
    globalInstall,
    setGlobalInstall,
    isSelected,
    toggleSkill,
    paletteOpen,
    setPaletteOpen,
    openPeek,
  } = useCatalogWorkbench();

  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<PaletteScope>("all");
  const [activeIndex, setActiveIndex] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [prevOpen, setPrevOpen] = useState(paletteOpen);
  const { copy } = useCopyToClipboard(1500);
  const inputRef = useRef<HTMLInputElement>(null);
  const itemRefs = useRef<Array<HTMLDivElement | null>>([]);
  const copiedTimerRef = useRef<number | null>(null);

  // Reset search state on next open so the 150ms closing animation never flashes cleared results.
  if (paletteOpen !== prevOpen) {
    setPrevOpen(paletteOpen);
    if (paletteOpen) {
      setQuery("");
      setScope("all");
      setActiveIndex(0);
    }
  }

  useEffect(() => {
    return () => {
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current);
      }
    };
  }, []);

  const resetAndClose = useCallback(() => {
    setPaletteOpen(false);
  }, [setPaletteOpen]);

  const featuredBadgeBySlug = useMemo(
    () =>
      new Map(
        layout.featured.map((entry) => [entry.slug, entry.badge[locale]]),
      ),
    [layout.featured, locale],
  );

  const skillCountsByGroup = useMemo(() => {
    const counts = new Map<string, number>();
    for (const skill of skills) {
      counts.set(
        skill.catalog.group,
        (counts.get(skill.catalog.group) ?? 0) + 1,
      );
    }
    return counts;
  }, [skills]);

  const pluginCommandFor = useCallback(
    (plugin: (typeof plugins)[number]) => {
      if (agent === "claude") {
        return (
          claudeInstallCommand([plugin], pluginMarketplace) ??
          `claude plugin install ${plugin.name} --marketplace ${pluginMarketplace.source}`
        );
      }
      return (
        codexInstallCommand([plugin], pluginMarketplace) ??
        claudeInstallCommand([plugin], pluginMarketplace) ??
        ""
      );
    },
    [agent],
  );

  const entries = useMemo<PaletteEntry[]>(() => {
    const q = query.trim().toLowerCase();
    const out: PaletteEntry[] = [];

    if (!q) {
      if (scope === "all" || scope === "skills") {
        for (const entry of layout.featured) {
          const skill = skills.find((item) => item.slug === entry.slug);
          if (!skill) continue;
          out.push({
            kind: "skill",
            id: `skill:${skill.slug}`,
            slug: skill.slug,
            title: skill.catalog.displayName[locale],
            subtitle:
              locale === "zh"
                ? skill.catalog.summary_zh
                : skill.catalog.summary,
            href: withLocalePath(`/skills/${skill.slug}`, locale),
            command: workbenchInstallCommand([skill.slug], agent, {
              global: globalInstall,
            }),
            badge: entry.badge[locale],
          });
        }
      }

      if (scope === "all" || scope === "plugins") {
        for (const plugin of plugins) {
          out.push({
            kind: "plugin",
            id: `plugin:${plugin.name}`,
            name: plugin.name,
            title: plugin.name,
            subtitle: plugin.effect[locale],
            href: withLocalePath(`/plugins/${plugin.name}`, locale),
            command: pluginCommandFor(plugin),
            badge: plugin.category
              ? PLUGIN_CATEGORY_LABELS[plugin.category].title[locale]
              : undefined,
          });
        }
      }

      if (scope === "all") {
        for (const group of layout.groups) {
          const count = skillCountsByGroup.get(group.id) ?? 0;
          out.push({
            kind: "group",
            id: `group:${group.id}`,
            groupId: group.id,
            title: group.title[locale],
            subtitle: group.summary[locale],
            badge: String(count),
            href: withLocalePath(`/skills?group=${group.id}`, locale),
          });
        }
      } else if (scope === "skills") {
        for (const skill of skills) {
          if (featuredBadgeBySlug.has(skill.slug)) continue;
          out.push({
            kind: "skill",
            id: `skill:${skill.slug}`,
            slug: skill.slug,
            title: skill.catalog.displayName[locale],
            subtitle:
              locale === "zh"
                ? skill.catalog.summary_zh
                : skill.catalog.summary,
            href: withLocalePath(`/skills/${skill.slug}`, locale),
            command: workbenchInstallCommand([skill.slug], agent, {
              global: globalInstall,
            }),
          });
        }
      }
      return out;
    }

    if (scope === "all" || scope === "skills") {
      const matchedSkills = searchSkills(
        skills,
        query,
        SKILL_TAG_SEARCH_LABELS,
      );
      for (const skill of matchedSkills.slice(
        0,
        scope === "skills" ? 24 : 12,
      )) {
        out.push({
          kind: "skill",
          id: `skill:${skill.slug}`,
          slug: skill.slug,
          title: skill.catalog.displayName[locale],
          subtitle:
            locale === "zh" ? skill.catalog.summary_zh : skill.catalog.summary,
          href: withLocalePath(`/skills/${skill.slug}`, locale),
          command: workbenchInstallCommand([skill.slug], agent, {
            global: globalInstall,
          }),
          badge: featuredBadgeBySlug.get(skill.slug),
        });
      }
    }

    if (scope === "all" || scope === "plugins") {
      for (const plugin of plugins) {
        const haystack = [
          plugin.name,
          plugin.effect.en,
          plugin.effect.zh,
          plugin.scenario.en,
          plugin.scenario.zh,
          plugin.category
            ? `${PLUGIN_CATEGORY_LABELS[plugin.category].title.en} ${PLUGIN_CATEGORY_LABELS[plugin.category].title.zh}`
            : "",
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) continue;
        out.push({
          kind: "plugin",
          id: `plugin:${plugin.name}`,
          name: plugin.name,
          title: plugin.name,
          subtitle: plugin.effect[locale],
          href: withLocalePath(`/plugins/${plugin.name}`, locale),
          command: pluginCommandFor(plugin),
          badge: plugin.category
            ? PLUGIN_CATEGORY_LABELS[plugin.category].title[locale]
            : undefined,
        });
      }
    }

    if (scope === "all") {
      for (const group of layout.groups) {
        const haystack = [
          group.id,
          group.title.en,
          group.title.zh,
          group.summary.en,
          group.summary.zh,
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) continue;
        const count = skillCountsByGroup.get(group.id) ?? 0;
        out.push({
          kind: "group",
          id: `group:${group.id}`,
          groupId: group.id,
          title: group.title[locale],
          subtitle: group.summary[locale],
          badge: String(count),
          href: withLocalePath(`/skills?group=${group.id}`, locale),
        });
      }
    }

    return out;
  }, [
    featuredBadgeBySlug,
    globalInstall,
    agent,
    layout.featured,
    layout.groups,
    locale,
    pluginCommandFor,
    plugins,
    query,
    scope,
    skillCountsByGroup,
    skills,
  ]);

  const safeActiveIndex =
    entries.length === 0 ? -1 : Math.min(activeIndex, entries.length - 1);

  useEffect(() => {
    if (!paletteOpen || safeActiveIndex < 0) return;
    itemRefs.current[safeActiveIndex]?.scrollIntoView({
      block: "nearest",
    });
  }, [paletteOpen, safeActiveIndex]);

  const navigateEntry = useCallback(
    (entry: PaletteEntry) => {
      resetAndClose();
      router.push(entry.href);
    },
    [resetAndClose, router],
  );

  const peekEntry = useCallback(
    (slug: string) => {
      const skillSlugs = entries
        .filter(
          (item): item is Extract<PaletteEntry, { kind: "skill" }> =>
            item.kind === "skill",
        )
        .map((item) => item.slug);
      resetAndClose();
      openPeek(slug, skillSlugs);
    },
    [entries, openPeek, resetAndClose],
  );

  const copyEntryCommand = useCallback(
    async (entry: Extract<PaletteEntry, { kind: "skill" | "plugin" }>) => {
      if (!entry.command) return;
      if (await copy(entry.command)) {
        if (copiedTimerRef.current !== null) {
          window.clearTimeout(copiedTimerRef.current);
        }
        setCopiedId(entry.id);
        toast.success(
          t({
            id: "toast.commandCopied",
            message: "Install command copied",
          }),
        );
        copiedTimerRef.current = window.setTimeout(() => {
          copiedTimerRef.current = null;
          setCopiedId((prev) => (prev === entry.id ? null : prev));
        }, 1400);
      }
    },
    [copy, t],
  );

  const onInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (entries.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % entries.length);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + entries.length) % entries.length);
      return;
    }
    if (event.key === "Enter" && safeActiveIndex >= 0) {
      event.preventDefault();
      const target = entries[safeActiveIndex];
      if (event.shiftKey && target.kind === "skill") {
        peekEntry(target.slug);
        return;
      }
      if (target.kind === "skill" && !event.metaKey && !event.ctrlKey) {
        const wasPicked = isSelected(target.slug);
        toggleSkill(target.slug);
        toast.success(
          locale === "zh"
            ? wasPicked
              ? `已移出清单：${target.title}`
              : `已加入清单：${target.title}`
            : wasPicked
              ? `Removed ${target.title}`
              : `Added ${target.title}`,
        );
        return;
      }
      navigateEntry(target);
    }
  };

  useEffect(() => {
    if (!paletteOpen || safeActiveIndex < 0) return;
    const onGlobalKey = (event: globalThis.KeyboardEvent) => {
      if (
        event.key.toLowerCase() === "c" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        document.activeElement !== inputRef.current
      ) {
        const target = entries[safeActiveIndex];
        if (target && (target.kind === "skill" || target.kind === "plugin")) {
          event.preventDefault();
          void copyEntryCommand(target);
        }
      }
    };
    window.addEventListener("keydown", onGlobalKey);
    return () => window.removeEventListener("keydown", onGlobalKey);
  }, [copyEntryCommand, entries, paletteOpen, safeActiveIndex]);

  const scopeOptions: Array<{ id: PaletteScope; label: string }> = [
    { id: "all", label: t({ id: "palette.scope.all", message: "All" }) },
    {
      id: "skills",
      label: t({ id: "palette.scope.skills", message: "Skills" }),
    },
    {
      id: "plugins",
      label: t({ id: "palette.scope.plugins", message: "Plugins" }),
    },
  ];

  const skillEntries = entries.filter(
    (entry): entry is Extract<PaletteEntry, { kind: "skill" }> =>
      entry.kind === "skill",
  );
  const splitSkillsSections = !query.trim() && scope === "skills";
  const featuredSkillEntries = splitSkillsSections
    ? skillEntries.filter((entry) => featuredBadgeBySlug.has(entry.slug))
    : skillEntries;
  const otherSkillEntries = splitSkillsSections
    ? skillEntries.filter((entry) => !featuredBadgeBySlug.has(entry.slug))
    : [];
  const pluginEntries = entries.filter(
    (entry): entry is Extract<PaletteEntry, { kind: "plugin" }> =>
      entry.kind === "plugin",
  );
  const groupEntries = entries.filter(
    (entry): entry is Extract<PaletteEntry, { kind: "group" }> =>
      entry.kind === "group",
  );
  const activeEntry = safeActiveIndex >= 0 ? entries[safeActiveIndex] : null;
  const activeIsSkill =
    scope === "skills" ||
    (scope === "all" && (!activeEntry || activeEntry.kind === "skill"));

  const flatIndexById = useMemo(() => {
    const map = new Map<string, number>();
    entries.forEach((entry, index) => map.set(entry.id, index));
    return map;
  }, [entries]);

  const renderEntry = (entry: PaletteEntry) => {
    const index = flatIndexById.get(entry.id) ?? -1;
    const isActive = index === safeActiveIndex;
    const picked = entry.kind === "skill" && isSelected(entry.slug);
    const isCopied = copiedId === entry.id;

    return (
      <div
        key={entry.id}
        role="option"
        aria-selected={isActive}
        ref={(node) => {
          if (index >= 0) itemRefs.current[index] = node;
        }}
        data-active={isActive || undefined}
        onMouseEnter={() => {
          if (index >= 0) setActiveIndex(index);
        }}
        className={cx(
          "group relative flex min-w-0 items-center gap-2.5 rounded-xl px-2.5 py-2 transition-colors",
          isActive ? "bg-selected text-foreground" : "hover:bg-muted",
        )}
      >
        {entry.kind === "group" ? (
          <span
            className={cx(
              getScenarioGroupIcon(entry.groupId),
              "size-4 shrink-0 text-link",
            )}
            aria-hidden
          />
        ) : null}

        <button
          type="button"
          onClick={() => navigateEntry(entry)}
          className="clay-focus-ring flex min-w-0 flex-1 flex-col items-start text-left outline-none"
        >
          <span className="flex w-full min-w-0 items-baseline gap-2">
            <span className="truncate text-[14px] font-semibold text-foreground">
              {entry.title}
            </span>
            {entry.kind === "skill" && (
              <span className="type-mono hidden truncate text-xs text-muted-foreground sm:inline">
                {entry.slug}
              </span>
            )}
            {entry.badge && (
              <span className="nk-tag shrink-0">{entry.badge}</span>
            )}
          </span>
          <span className="w-full truncate text-[12.5px] text-muted-foreground">
            {entry.subtitle}
          </span>
        </button>

        {entry.kind === "skill" && (
          <div className="relative z-[2] flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                toggleSkill(entry.slug);
              }}
              aria-pressed={picked}
              aria-label={t({
                id: "palette.pickSkill.aria",
                message: `Toggle ${entry.title} in batch install`,
              })}
              className={cx(
                "clay-focus-ring grid size-7 place-items-center rounded-full border transition-[background-color,border-color,color,transform] duration-150 active:scale-95 motion-reduce:transform-none",
                picked
                  ? "border-primary bg-accent text-accent-foreground"
                  : "border-border bg-card text-muted-foreground hover:border-border-strong hover:bg-muted hover:text-foreground",
              )}
            >
              <span
                className={cx(
                  picked
                    ? "icon-[lucide--check] prism-check-pop"
                    : "icon-[lucide--plus]",
                  "size-3.5",
                )}
                aria-hidden
              />
            </button>
            <button
              type="button"
              onClick={() => peekEntry(entry.slug)}
              title={t({ id: "palette.quickPeek", message: "Quick peek" })}
              aria-label={t({
                id: "palette.quickPeek.aria",
                message: `Quick peek ${entry.title}`,
              })}
              className="clay-focus-ring grid size-7 place-items-center rounded-full text-muted-foreground transition-[background-color,border-color,color,transform] duration-150 hover:bg-card hover:text-foreground active:scale-95 motion-reduce:transform-none"
            >
              <span className="icon-[lucide--eye] size-3.5" aria-hidden />
            </button>
            <button
              type="button"
              onClick={() => void copyEntryCommand(entry)}
              title={entry.command}
              aria-label={t({
                id: "palette.copyCommand.aria",
                message: `Copy install command for ${entry.title}`,
              })}
              className={cx(
                "clay-focus-ring inline-flex h-7 items-center gap-1 rounded-full border px-2.5 text-[12px] font-medium transition-[background-color,border-color,color,transform] duration-150 active:scale-95 motion-reduce:transform-none",
                isCopied
                  ? "border-primary bg-accent text-accent-foreground"
                  : "border-border bg-card text-foreground hover:border-primary hover:text-link",
              )}
            >
              <span
                className={cx(
                  isCopied ? "icon-[lucide--check]" : "icon-[lucide--copy]",
                  "size-3",
                )}
                aria-hidden
              />
              <span className="max-sm:hidden">
                {isCopied
                  ? t({ id: "palette.copied", message: "Copied" })
                  : t({ id: "palette.copy", message: "Copy" })}
              </span>
            </button>
          </div>
        )}

        {entry.kind === "plugin" && entry.command && (
          <button
            type="button"
            onClick={() => void copyEntryCommand(entry)}
            title={entry.command}
            aria-label={t({
              id: "palette.copyCommand.aria",
              message: `Copy install command for ${entry.title}`,
            })}
            className={cx(
              "clay-focus-ring relative z-[2] inline-flex h-7 shrink-0 items-center gap-1 rounded-full border px-2.5 text-[12px] font-medium transition-[background-color,border-color,color,transform] duration-150 active:scale-95 motion-reduce:transform-none",
              isCopied
                ? "border-primary bg-accent text-accent-foreground"
                : "border-border bg-card text-foreground hover:border-primary hover:text-link",
            )}
          >
            <span
              className={cx(
                isCopied ? "icon-[lucide--check]" : "icon-[lucide--copy]",
                "size-3",
              )}
              aria-hidden
            />
            <span className="max-sm:hidden">
              {isCopied
                ? t({ id: "palette.copied", message: "Copied" })
                : t({ id: "palette.copy", message: "Copy" })}
            </span>
          </button>
        )}

        {entry.kind === "group" && (
          <span
            className="icon-[lucide--arrow-right] size-4 shrink-0 text-muted-foreground"
            aria-hidden
          />
        )}
      </div>
    );
  };

  return (
    <GlassDialog
      open={paletteOpen}
      onOpenChange={(open) => {
        if (!open) resetAndClose();
        else setPaletteOpen(true);
      }}
    >
      <GlassDialogContent
        placement="top"
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          inputRef.current?.focus();
        }}
        className="flex max-h-[82vh] w-[min(94vw,42rem)] flex-col gap-0 rounded-[24px] p-0"
      >
        <GlassDialogTitle className="sr-only">
          <Trans id="palette.dialog.title">Quick search and install</Trans>
        </GlassDialogTitle>
        <GlassDialogDescription className="sr-only">
          <Trans id="palette.dialog.desc">
            Search skills, plugins, and scenarios in English or Chinese, switch
            target host, or copy install commands directly.
          </Trans>
        </GlassDialogDescription>

        <div className="flex min-h-0 w-full min-w-0 flex-1 flex-col">
          <div className="flex items-center gap-2 border-b border-border px-3 py-3 sm:gap-2.5 sm:px-4">
            <span
              className="icon-[lucide--search] size-4 shrink-0 text-muted-foreground sm:size-5"
              aria-hidden
            />
            <input
              ref={inputRef}
              type="search"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={onInputKeyDown}
              aria-label={t({
                id: "palette.input.aria",
                message: "Search skills, plugins, or scenarios",
              })}
              placeholder={t({
                id: "palette.input.placeholder",
                message: "Search tasks, skills, or plugins…",
              })}
              className="min-w-0 flex-1 appearance-none bg-transparent pr-2 text-[14px] text-foreground outline-none placeholder:text-muted-foreground sm:text-base [&::-webkit-search-cancel-button]:hidden"
            />
            {query && (
              <GlassButton
                type="button"
                size="icon"
                onClick={() => {
                  setQuery("");
                  setActiveIndex(0);
                  inputRef.current?.focus();
                }}
                aria-label={t({
                  id: "palette.clearQuery",
                  message: "Clear search",
                })}
                className="shrink-0 text-muted-foreground hover:text-foreground"
              >
                <span className="icon-[lucide--x] size-4" aria-hidden />
              </GlassButton>
            )}
            <GlassDialogClose
              aria-label={t({
                id: "palette.close",
                message: "Close search",
              })}
              className="shrink-0 font-mono text-[11px]"
            >
              Esc
            </GlassDialogClose>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2">
            <GlassTabs
              key={`palette-scope-${themeRev}`}
              size="sm"
              aria-label={t({
                id: "palette.scope.aria",
                message: "Filter result type",
              })}
              value={scope}
              onValueChange={(next) => {
                setScope(next);
                setActiveIndex(0);
              }}
              className="border border-border bg-muted dark:bg-muted"
              highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
              options={scopeOptions.map((option) => ({
                value: option.id,
                label: option.label,
              }))}
            />

            <div className="flex flex-wrap items-center gap-2">
              <GlassTabs
                key={`palette-host-${themeRev}`}
                size="sm"
                aria-label={t({
                  id: "palette.host.aria",
                  message: "Target agent for copy",
                })}
                value={agent}
                onValueChange={setAgent}
                className="border border-border bg-muted dark:bg-muted"
                highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
                options={WORKBENCH_AGENTS.map((item) => ({
                  value: item.id,
                  label: item.label,
                }))}
              />
              <GlassButton
                type="button"
                size="sm"
                variant={globalInstall ? "accent" : "default"}
                aria-pressed={globalInstall}
                onClick={() => setGlobalInstall(!globalInstall)}
                className="px-3 font-mono text-[11.5px]"
              >
                -g
              </GlassButton>
            </div>
          </div>

          <div className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto p-2 [scrollbar-width:thin]">
            <AnimatePresence mode="wait" initial={false}>
              {entries.length === 0 ? (
                <m.div
                  key={`empty:${scope}`}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    transition: { duration: 0.14, ease: easings.softOut },
                  }}
                  exit={{
                    opacity: 0,
                    transition: { duration: 0.1, ease: easings.exit },
                  }}
                  className="flex flex-col items-center gap-2 py-10 text-center"
                >
                  <p className="text-sm font-semibold text-foreground">
                    <Trans id="palette.empty.title">
                      Nothing matched &quot;{query}&quot;
                    </Trans>
                  </p>
                  <p className="text-xs text-muted-foreground">
                    <Trans id="palette.empty.hint">
                      Try another keyword in English or Chinese, or switch scope
                      to All.
                    </Trans>
                  </p>
                </m.div>
              ) : (
                <m.div
                  key={`list:${scope}`}
                  role="listbox"
                  aria-label={t({
                    id: "palette.results.aria",
                    message: "Search results",
                  })}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{
                    opacity: 1,
                    y: 0,
                    transition: { duration: 0.14, ease: easings.softOut },
                  }}
                  exit={{
                    opacity: 0,
                    transition: { duration: 0.1, ease: easings.exit },
                  }}
                  className="flex min-w-0 flex-col gap-3 p-1"
                >
                  {featuredSkillEntries.length > 0 && (
                    <section aria-label="Skills" className="min-w-0">
                      <p className="mb-1 px-2 text-xs font-semibold text-muted-foreground">
                        {query.trim() ? (
                          <Trans id="palette.section.skills">Skills</Trans>
                        ) : (
                          <Trans id="palette.section.featuredSkills">
                            Featured skills
                          </Trans>
                        )}
                      </p>
                      <div className="flex min-w-0 flex-col gap-0.5">
                        {featuredSkillEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}

                  {otherSkillEntries.length > 0 && (
                    <section aria-label="All skills" className="min-w-0">
                      <p className="mb-1 px-2 text-xs font-semibold text-muted-foreground">
                        <Trans id="palette.section.allSkills">All skills</Trans>
                      </p>
                      <div className="flex min-w-0 flex-col gap-0.5">
                        {otherSkillEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}

                  {pluginEntries.length > 0 && (
                    <section aria-label="Plugins" className="min-w-0">
                      <p className="mb-1 px-2 text-xs font-semibold text-muted-foreground">
                        <Trans id="palette.section.plugins">Plugins</Trans>
                      </p>
                      <div className="flex min-w-0 flex-col gap-0.5">
                        {pluginEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}

                  {groupEntries.length > 0 && (
                    <section aria-label="Scenarios" className="min-w-0">
                      <p className="mb-1 px-2 text-xs font-semibold text-muted-foreground">
                        <Trans id="palette.section.scenarios">Scenarios</Trans>
                      </p>
                      <div className="flex min-w-0 flex-col gap-0.5">
                        {groupEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}
                </m.div>
              )}
            </AnimatePresence>
          </div>

          <div className="hidden flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-[11.5px] text-muted-foreground sm:flex">
            <div className="flex flex-wrap items-center gap-3">
              <span>
                <kbd className="rounded border border-border bg-card px-1 font-mono text-[10.5px]">
                  ↑↓
                </kbd>{" "}
                <Trans id="palette.hint.navigate">Navigate</Trans>
              </span>
              <span>
                <kbd className="rounded border border-border bg-card px-1 font-mono text-[10.5px]">
                  Enter
                </kbd>{" "}
                {activeIsSkill
                  ? locale === "zh"
                    ? "加入清单"
                    : "Add to batch"
                  : locale === "zh"
                    ? "打开详情"
                    : "Open details"}
              </span>
              {scope !== "plugins" && activeIsSkill && (
                <span>
                  <kbd className="rounded border border-border bg-card px-1 font-mono text-[10.5px]">
                    Shift+Enter
                  </kbd>{" "}
                  <Trans id="palette.hint.peek">Quick peek</Trans>
                </span>
              )}
            </div>
            <span>
              <Trans id="palette.hint.hostSync">
                Copy uses the active host above
              </Trans>
            </span>
          </div>
        </div>
      </GlassDialogContent>
    </GlassDialog>
  );
}
