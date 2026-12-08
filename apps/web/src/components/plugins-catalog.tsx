"use client";

import {
  type ReactNode,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from "react";
import { AnimatePresence, m } from "motion/react";
import { Trans, useLingui } from "@lingui/react/macro";
import { GlassTabs } from "@/components/liquid-glass";
import { GlassButton } from "@/components/ui/glass-button";
import {
  FilterTransitionItem,
  FilterTransitionList,
} from "@/components/motion/filter-transition";
import { flashLine, flyTo } from "@/components/motion/fly-to";
import { RowHighlight } from "@/components/motion/row-highlight";
import { easings } from "@/components/motion/tokens";
import { PluginRow, type PluginCardData } from "@/components/plugin-card";
import { PluginInstallPanel } from "@/components/plugin-install-panel";
import { useThemeRevision } from "@/components/providers/theme-provider";
import { useCatalogQuery } from "@/components/use-catalog-filters";
import { cx } from "@/components/ui/utils";
import { PLUGIN_CATEGORY_LABELS } from "@/config/plugins";
import { resolveLocaleValue } from "@/i18n/config";
import { bulkFlightDelays } from "@/lib/flight-path";
import type { PluginMarketplace } from "@/lib/plugin-install";
import {
  PLUGIN_CATEGORIES,
  type PluginCategory,
  groupPluginsByCategory,
} from "@/lib/plugin-schema";
import {
  addedNames,
  applySelectAll,
  getSelectAllState,
  type SelectAllState,
  togglePluginSelection,
} from "@/lib/plugin-selection";

interface PluginsCatalogProps {
  plugins: PluginCardData[];
  marketplace: PluginMarketplace;
  /** Shown under the list in the left column (the install box stays stuck beside it on desktop). */
  children?: ReactNode;
}

type PluginCategoryFilter = "all" | PluginCategory;

/**
 * Tri-state "select all" for the rows the filter shows: a visually hidden
 * native checkbox (`indeterminate` set as a DOM property, so assistive tech
 * reads "mixed") drawn like the row check boxes.
 */
function SelectAllCheckbox({
  state,
  count,
  onToggle,
}: {
  state: SelectAllState;
  count: number;
  onToggle: (origin: HTMLElement | null) => void;
}) {
  const { t } = useLingui();
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const markRef = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (inputRef.current) inputRef.current.indeterminate = state === "some";
  }, [state]);

  return (
    <label
      htmlFor={id}
      data-state={state}
      className="plugin-select-all inline-flex h-8 shrink-0 cursor-pointer items-center gap-2 rounded-[8px] px-1.5 text-sm select-none"
    >
      <input
        ref={inputRef}
        id={id}
        type="checkbox"
        className="plugin-select sr-only"
        checked={state === "all"}
        disabled={count === 0}
        onChange={() => onToggle(markRef.current)}
        aria-label={t({
          id: "plugins.selectAll.aria",
          message: `Select all ${count} shown`,
        })}
      />
      <span ref={markRef} aria-hidden className="plugin-check">
        <span
          className={cx(
            state === "some" ? "icon-[lucide--minus]" : "icon-[lucide--check]",
            "size-3.5",
          )}
        />
      </span>
      <span aria-hidden>
        <Trans id="plugins.selectAll">Select all</Trans>
      </span>
    </label>
  );
}

/** The new plugin's word in the install command (`name`, or `name@marketplace` for Codex), if on screen. */
function findCommandWord(
  root: HTMLElement | null,
  name: string,
): HTMLElement | null {
  if (!root || root.getClientRects().length === 0) return null;
  for (const word of root.querySelectorAll<HTMLElement>("pre code span")) {
    const text = word.textContent ?? "";
    if (text === name || text.startsWith(`${name}@`)) {
      const rect = word.getBoundingClientRect();
      return rect.width > 0 && rect.bottom > 0 && rect.top < window.innerHeight
        ? word
        : null;
    }
  }
  return null;
}

/**
 * Plugin rows on the left, the install command on the right (after
 * coco-skills' PluginsCatalog). The list is one framed `.ink-box`: a header
 * row (title and count; category chips through `?group=`, as on /skills;
 * tri-state "select all" for the rows shown), then one selectable row per
 * plugin with the list's one sliding highlight behind. The install box
 * sticks beside the list and whatever follows it (`children`) from `lg`, its
 * top on the list's top; below `lg` it follows the list. Nothing is ticked
 * at first. Ticking a plugin flies a pill with its name onto its word in the
 * new command (fly-to.ts), which then flashes; reduced motion skips the
 * flight and the line just appears.
 */
export function PluginsCatalog({
  plugins,
  marketplace,
  children,
}: PluginsCatalogProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const themeRev = useThemeRevision();
  const { query, setGroup } = useCatalogQuery(PLUGIN_CATEGORIES);
  const catalogNames = useMemo(
    () => plugins.map((plugin) => plugin.name),
    [plugins],
  );
  const [selected, setSelected] = useState<string[]>([]);
  const asideRef = useRef<HTMLElement>(null);
  const countRef = useRef<HTMLSpanElement>(null);
  const listRef = useRef<HTMLElement>(null);

  const groups = useMemo(() => groupPluginsByCategory(plugins), [plugins]);
  const activeCategory = query.group as PluginCategory | null;
  const visible = activeCategory
    ? plugins.filter((plugin) => plugin.category === activeCategory)
    : plugins;
  const visibleNames = visible.map((plugin) => plugin.name);
  const selectedSet = new Set(selected);
  const selectedPlugins = plugins.filter((plugin) =>
    selectedSet.has(plugin.name),
  );
  const selectAll = getSelectAllState(selected, visibleNames);

  /** Each added plugin (the first few of a bulk add) flies onto its word in the new command, or onto the count. */
  const launchFlights = (origin: HTMLElement | null, added: string[]) => {
    if (!origin?.isConnected) return;
    bulkFlightDelays(added.length).forEach((delayMs, index) => {
      const name = added[index];
      const word = findCommandWord(asideRef.current, name);
      const target = word ?? countRef.current;
      if (!target) return;
      void flyTo(origin, target, name, { delayMs, onLine: !!word }).then(
        (landed) => {
          if (landed && word?.isConnected) flashLine(word, word.closest("pre"));
        },
      );
    });
  };

  const commit = (next: string[], origin: HTMLElement | null) => {
    const added = addedNames(selected, next);
    setSelected(next);
    // The new command only exists once React has committed it: measure on the next frame.
    if (added.length > 0)
      requestAnimationFrame(() => launchFlights(origin, added));
  };

  const count = selected.length;
  const total = plugins.length;

  return (
    <section
      aria-labelledby="plugins-list-heading"
      className="grid items-start gap-(--page-space-y) lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-x-8"
    >
      <div className="min-w-0 overflow-hidden rounded-[14px] border border-border bg-card lg:col-start-1 lg:row-start-1">
        <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-border px-4 py-2">
          <div className="flex min-w-0 items-baseline gap-2">
            <h2 id="plugins-list-heading" className="type-h3 leading-tight">
              <Trans id="plugins.list.heading">Pick plugins</Trans>
            </h2>
            <span className="type-mono text-[12px] text-muted-foreground">
              {total}
            </span>
          </div>
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <GlassTabs<PluginCategoryFilter>
              key={`plugins-cat-${themeRev}`}
              aria-label={t({
                id: "plugins.filter.aria",
                message: "Filter by category",
              })}
              size="sm"
              value={activeCategory ?? "all"}
              onValueChange={(next) =>
                setGroup(next === "all" ? null : (next as PluginCategory))
              }
              className="max-w-full border border-border bg-muted dark:bg-muted"
              highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
              options={[
                {
                  value: "all",
                  label: <Trans id="plugins.filter.all">All</Trans>,
                },
                ...groups
                  .filter((group) => group.category)
                  .map((group) => {
                    const category = group.category as PluginCategory;
                    return {
                      value: category,
                      label: (
                        <span className="inline-flex items-center gap-1.5">
                          <span>
                            {PLUGIN_CATEGORY_LABELS[category].title[locale]}
                          </span>
                          <span className="type-mono text-[11px]">
                            {group.plugins.length}
                          </span>
                        </span>
                      ),
                    };
                  }),
              ]}
            />
            <SelectAllCheckbox
              state={selectAll}
              count={visibleNames.length}
              onToggle={(origin) =>
                commit(
                  applySelectAll(selected, visibleNames, catalogNames),
                  origin,
                )
              }
            />
          </div>
        </div>

        <div className="relative">
          <RowHighlight listRef={listRef} />
          <FilterTransitionList
            ref={listRef}
            as="ul"
            className="divide-y divide-border"
          >
            {visible.map((plugin, index) => (
              <FilterTransitionItem
                key={plugin.name}
                as="li"
                index={index}
                className="min-w-0"
              >
                <PluginRow
                  plugin={plugin}
                  selected={selectedSet.has(plugin.name)}
                  onToggle={(name, origin) =>
                    commit(
                      togglePluginSelection(selected, name, catalogNames),
                      origin,
                    )
                  }
                />
              </FilterTransitionItem>
            ))}
          </FilterTransitionList>
        </div>
      </div>

      <aside
        ref={asideRef}
        aria-labelledby="install"
        className="min-w-0 lg:sticky lg:top-[72px] lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start lg:max-h-[calc(100dvh-88px)] lg:overflow-y-auto lg:[scrollbar-width:thin]"
      >
        <div className="rounded-[14px] border border-border bg-card">
          <div className="flex min-h-12 items-center justify-between gap-3 border-b border-border px-4 py-2">
            <div className="flex min-w-0 items-baseline gap-2">
              <h2
                id="install"
                className="type-h3 shrink-0 scroll-mt-20 leading-tight"
              >
                <Trans id="plugins.install.title">Install command</Trans>
              </h2>
              <span
                ref={countRef}
                aria-live="polite"
                className="truncate text-xs text-muted-foreground"
              >
                {count === 0 ? (
                  <Trans id="plugins.install.none">None selected</Trans>
                ) : (
                  <Trans id="plugins.install.count">
                    {count} of {total} selected
                  </Trans>
                )}
              </span>
            </div>
            <AnimatePresence initial={false}>
              {count > 0 && (
                <m.button
                  key="plugins-clear-btn"
                  type="button"
                  initial={{ opacity: 0, scale: 0.92 }}
                  animate={{
                    opacity: 1,
                    scale: 1,
                    transition: { duration: 0.16, ease: easings.softOut },
                  }}
                  exit={{
                    opacity: 0,
                    scale: 0.92,
                    transition: { duration: 0.12, ease: easings.exit },
                  }}
                  onClick={() => setSelected([])}
                  className="clay-focus-ring shrink-0 rounded-[4px] px-2 py-1 text-[12.5px] font-medium text-link underline-offset-4 hover:underline"
                >
                  <Trans id="plugins.install.clear">Clear</Trans>
                </m.button>
              )}
            </AnimatePresence>
          </div>
          <div className="p-4">
            <PluginInstallPanel
              plugins={selectedPlugins}
              marketplace={marketplace}
              catalog
            />
            <AnimatePresence initial={false}>
              {count === 0 && visibleNames.length > 0 && (
                <m.div
                  key="plugins-select-all-quick"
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
                  <GlassButton
                    type="button"
                    size="sm"
                    variant="default"
                    onClick={(event) =>
                      commit(
                        applySelectAll(selected, visibleNames, catalogNames),
                        event.currentTarget,
                      )
                    }
                    className="mt-3 w-full text-xs text-foreground hover:text-link"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <span
                        className="icon-[lucide--check-check] size-3.5 text-link"
                        aria-hidden
                      />
                      <span>
                        <Trans id="plugins.install.selectAllQuick">
                          Select all ({visibleNames.length})
                        </Trans>
                      </span>
                    </span>
                  </GlassButton>
                </m.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </aside>

      {children && (
        <div className="grid min-w-0 gap-(--page-space-y) lg:col-start-1 lg:row-start-2">
          {children}
        </div>
      )}
    </section>
  );
}
