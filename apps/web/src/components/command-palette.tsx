"use client";

import * as Dialog from "@radix-ui/react-dialog";
import Image from "next/image";
import { useRouter } from "next/navigation";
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
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { HOST_INSTALLS } from "@/config/hosts";
import { PLUGIN_CATEGORY_LABELS } from "@/config/plugins";
import { SKILL_TAG_SEARCH_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { withLocalePath } from "@/i18n/href";
import {
  claudeInstallCommand,
  codexInstallCommand,
} from "@/lib/plugin-install";
import { pluginMarketplace } from "@/lib/plugins-meta";
import { skillInstallCommandLine } from "@/lib/skill-install";
import { searchSkills } from "@/lib/skill-search";
import { getIllustrationSrc } from "@/lib/skills";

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
      illustration: string;
      href: string;
    };

export function CommandPalette() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const router = useRouter();
  const {
    skills,
    layout,
    plugins,
    host,
    setHost,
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
  const { copy } = useCopyToClipboard(1500);
  const inputRef = useRef<HTMLInputElement>(null);
  const itemRefs = useRef<Array<HTMLDivElement | null>>([]);
  const copiedTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current);
      }
    };
  }, []);

  const resetAndClose = useCallback(() => {
    setPaletteOpen(false);
    setQuery("");
    setScope("all");
    setActiveIndex(0);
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
      if (host === "claude-code") {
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
    [host],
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
            command: skillInstallCommandLine([skill.slug], host, {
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
            subtitle: `${count} · ${group.summary[locale]}`,
            illustration: group.illustration,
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
            command: skillInstallCommandLine([skill.slug], host, {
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
          command: skillInstallCommandLine([skill.slug], host, {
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
          subtitle: `${count} · ${group.summary[locale]}`,
          illustration: group.illustration,
          href: withLocalePath(`/skills?group=${group.id}`, locale),
        });
      }
    }

    return out;
  }, [
    featuredBadgeBySlug,
    globalInstall,
    host,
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
        copiedTimerRef.current = window.setTimeout(() => {
          copiedTimerRef.current = null;
          setCopiedId((prev) => (prev === entry.id ? null : prev));
        }, 1400);
      }
    },
    [copy],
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
      navigateEntry(target);
    }
  };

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
  const pluginEntries = entries.filter(
    (entry): entry is Extract<PaletteEntry, { kind: "plugin" }> =>
      entry.kind === "plugin",
  );
  const groupEntries = entries.filter(
    (entry): entry is Extract<PaletteEntry, { kind: "group" }> =>
      entry.kind === "group",
  );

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
        ref={(node) => {
          if (index >= 0) itemRefs.current[index] = node;
        }}
        data-active={isActive || undefined}
        onMouseEnter={() => {
          if (index >= 0) setActiveIndex(index);
        }}
        className={cx(
          "group relative flex items-center gap-2.5 rounded-[10px] px-2.5 py-2 transition-colors",
          isActive ? "bg-selected text-foreground" : "hover:bg-muted",
        )}
      >
        {entry.kind === "group" ? (
          <span className="art-avatar size-7 shrink-0">
            <Image
              src={getIllustrationSrc(entry.illustration)}
              alt=""
              width={1024}
              height={1024}
              sizes="28px"
            />
          </span>
        ) : entry.kind === "plugin" ? (
          <span className="grid size-7 shrink-0 place-items-center rounded-[8px] bg-muted text-link">
            <span className="icon-[lucide--blocks] size-4" aria-hidden />
          </span>
        ) : (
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
              "clay-focus-ring relative z-[2] grid size-6 shrink-0 place-items-center rounded-[6px] border-2 transition-colors",
              picked
                ? "border-ink bg-primary text-primary-foreground"
                : "border-border-strong bg-card text-transparent hover:border-primary hover:text-link",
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
        )}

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
              <span className="type-mono hidden truncate text-[11.5px] text-muted-foreground sm:inline">
                {entry.slug}
              </span>
            )}
            {entry.kind !== "group" && entry.badge && (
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
              onClick={() => peekEntry(entry.slug)}
              title={t({ id: "palette.quickPeek", message: "Quick peek" })}
              aria-label={t({
                id: "palette.quickPeek.aria",
                message: `Quick peek ${entry.title}`,
              })}
              className="clay-focus-ring grid size-7 place-items-center rounded-[7px] text-muted-foreground transition-colors hover:bg-card hover:text-foreground"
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
                "clay-focus-ring inline-flex h-7 items-center gap-1 rounded-[7px] border px-2 text-[12px] font-medium transition-colors",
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
              "clay-focus-ring relative z-[2] inline-flex h-7 shrink-0 items-center gap-1 rounded-[7px] border px-2 text-[12px] font-medium transition-colors",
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
    <Dialog.Root
      open={paletteOpen}
      onOpenChange={(open) => {
        if (!open) resetAndClose();
        else setPaletteOpen(true);
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-overlay backdrop-blur-[2px]" />
        <Dialog.Content
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            inputRef.current?.focus();
          }}
          className="fixed top-[10vh] left-1/2 z-50 w-[min(94vw,42rem)] -translate-x-1/2 outline-none"
        >
          <Dialog.Title className="sr-only">
            <Trans id="palette.dialog.title">Quick search and install</Trans>
          </Dialog.Title>
          <Dialog.Description className="sr-only">
            <Trans id="palette.dialog.desc">
              Search skills, plugins, and scenarios in English or Chinese,
              switch target host, or copy install commands directly.
            </Trans>
          </Dialog.Description>

          <div className="ink-box ink-box--xl bg-card shadow-clay-floating">
            <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
              <span
                className="icon-[lucide--search] size-5 shrink-0 text-muted-foreground"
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
                  message: "Search by task, skill, or plugin in EN / 中文…",
                })}
                className="min-w-0 flex-1 appearance-none bg-transparent text-base text-foreground outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => {
                    setQuery("");
                    setActiveIndex(0);
                    inputRef.current?.focus();
                  }}
                  aria-label={t({
                    id: "palette.clearQuery",
                    message: "Clear search",
                  })}
                  className="clay-focus-ring grid size-7 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  <span className="icon-[lucide--x] size-4" aria-hidden />
                </button>
              )}
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label={t({
                    id: "palette.close",
                    message: "Close search",
                  })}
                  className="clay-focus-ring rounded-[6px] border border-border bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground hover:text-foreground"
                >
                  Esc
                </button>
              </Dialog.Close>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-background px-4 py-2">
              <div
                role="tablist"
                aria-label={t({
                  id: "palette.scope.aria",
                  message: "Filter result type",
                })}
                className="inline-flex items-center gap-1"
              >
                {scopeOptions.map((option) => {
                  const active = scope === option.id;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => {
                        setScope(option.id);
                        setActiveIndex(0);
                      }}
                      className={cx(
                        "clay-focus-ring rounded-full px-2.5 py-1 text-xs font-medium transition-colors",
                        active
                          ? "bg-accent text-accent-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground",
                      )}
                    >
                      {option.label}
                    </button>
                  );
                })}
              </div>

              <div
                role="group"
                aria-label={t({
                  id: "palette.host.aria",
                  message: "Target agent for copy",
                })}
                className="flex flex-wrap items-center gap-1"
              >
                {HOST_INSTALLS.map((item) => {
                  const active = host === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setHost(item.id)}
                      className={cx(
                        "clay-focus-ring rounded-full px-2 py-0.5 text-[11.5px] font-medium transition-colors",
                        active
                          ? "bg-primary text-primary-foreground"
                          : "bg-card text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {item.label}
                    </button>
                  );
                })}
                {host === "skills-cli" && (
                  <button
                    type="button"
                    aria-pressed={globalInstall}
                    onClick={() => setGlobalInstall(!globalInstall)}
                    className={cx(
                      "clay-focus-ring rounded-full border px-2 py-0.5 font-mono text-[11px] transition-colors",
                      globalInstall
                        ? "border-primary bg-accent font-semibold text-accent-foreground"
                        : "border-border bg-card text-muted-foreground hover:text-foreground",
                    )}
                  >
                    -g
                  </button>
                )}
              </div>
            </div>

            <div className="max-h-[54vh] overflow-y-auto p-2 [scrollbar-width:thin]">
              {entries.length === 0 ? (
                <div className="flex flex-col items-center gap-2 py-10 text-center">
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
                </div>
              ) : (
                <div className="grid gap-3 p-1">
                  {skillEntries.length > 0 && (
                    <section aria-label="Skills">
                      <p className="mb-1 px-2 text-xs font-bold text-muted-foreground">
                        {query.trim() ? (
                          <Trans id="palette.section.skills">Skills</Trans>
                        ) : (
                          <Trans id="palette.section.featuredSkills">
                            Featured skills
                          </Trans>
                        )}
                      </p>
                      <div className="grid gap-0.5">
                        {skillEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}

                  {pluginEntries.length > 0 && (
                    <section aria-label="Plugins">
                      <p className="mb-1 px-2 text-xs font-bold text-muted-foreground">
                        <Trans id="palette.section.plugins">Plugins</Trans>
                      </p>
                      <div className="grid gap-0.5">
                        {pluginEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}

                  {groupEntries.length > 0 && (
                    <section aria-label="Scenarios">
                      <p className="mb-1 px-2 text-xs font-bold text-muted-foreground">
                        <Trans id="palette.section.scenarios">Scenarios</Trans>
                      </p>
                      <div className="grid gap-0.5">
                        {groupEntries.map(renderEntry)}
                      </div>
                    </section>
                  )}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-background px-4 py-2 text-[11.5px] text-muted-foreground">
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
                  <Trans id="palette.hint.open">Open</Trans>
                </span>
                <span className="max-sm:hidden">
                  <kbd className="rounded border border-border bg-card px-1 font-mono text-[10.5px]">
                    Shift+Enter
                  </kbd>{" "}
                  <Trans id="palette.hint.peek">Quick peek</Trans>
                </span>
              </div>
              <span>
                <Trans id="palette.hint.hostSync">
                  Copy uses the active host above
                </Trans>
              </span>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
