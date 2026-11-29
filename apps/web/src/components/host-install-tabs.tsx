"use client";

import {
  type KeyboardEvent,
  type ReactNode,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useLocalStorageState } from "ahooks";
import { Trans, useLingui } from "@lingui/react/macro";
import { CommandBlock, CopyTextBlock } from "@/components/command-block";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { DEFAULT_HOST_ID, HOST_INSTALLS, type HostId } from "@/config/hosts";
import { resolveLocaleValue } from "@/i18n/config";
import {
  buildSkillInstallPrompt,
  skillInstallCommands,
  type SkillInstallTabId,
} from "@/lib/skill-install";

interface HostInstallTabsProps {
  slug?: string;
  /** Multiple selected slugs; overrides `slug` when non-empty. */
  slugs?: readonly string[];
  /** Wrap commands inside a CopyTextBlock instead of horizontally scrolling (best in narrow sidebars). */
  wrap?: boolean;
  /** Include the 4th "Ask your AI" prompt tab (default true). */
  includeAskAi?: boolean;
  className?: string;
}

function HostHint({ id }: { id: SkillInstallTabId }) {
  switch (id) {
    case "claude-code":
      return (
        <Trans id="install.hint.claudeCode">
          Run this in Claude Code. The plugin installs the whole collection at
          once.
        </Trans>
      );
    case "hermes":
      return (
        <Trans id="install.hint.hermes">
          Run this in Hermes Agent to install this skill.
        </Trans>
      );
    case "ask-ai":
      return (
        <Trans id="install.hint.askAi">
          Paste this into your coding agent; it picks and runs the command for
          its host.
        </Trans>
      );
    default:
      return (
        <Trans id="install.hint.skillsCli">
          Use this for Codex, Cursor, Antigravity, or any agent the skills CLI
          supports.
        </Trans>
      );
  }
}

const noopSubscribe = () => () => {};

export interface InstallTab<Id extends string> {
  id: Id;
  /** Product names shown on the tab; not translated. */
  label: string;
  /** Second line on the tab, hidden on phones. */
  subtitle?: string;
}

interface InstallTabsProps<Id extends string> {
  tabs: readonly InstallTab<Id>[];
  defaultId: Id;
  /** localStorage key that remembers the visitor's last tab. */
  storageKey: string;
  /** Optional controlled value; overrides `storageKey` when passed. */
  value?: Id;
  onValueChange?: (id: Id) => void;
  ariaLabel: string;
  children: (activeId: Id) => ReactNode;
  className?: string;
}

/** ARIA tabs with a sliding pill; remembers the last tab per `storageKey` or accepts a controlled value. Shared by skill and plugin installs. */
export function InstallTabs<Id extends string>({
  tabs,
  defaultId,
  storageKey,
  value,
  onValueChange,
  ariaLabel,
  children,
  className,
}: InstallTabsProps<Id>) {
  const baseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [storedId, setStoredId] = useLocalStorageState<Id>(storageKey, {
    defaultValue: defaultId,
  });
  // False during SSR and hydration, true afterwards: the stored tab is applied only after hydration,
  // so server HTML and the first client render agree.
  const hydrated = useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );
  const resolvedCandidate = value !== undefined ? value : storedId;
  const activeId =
    hydrated && tabs.some((tab) => tab.id === resolvedCandidate)
      ? (resolvedCandidate as Id)
      : defaultId;
  const selectTab = (nextId: Id) => {
    if (onValueChange) onValueChange(nextId);
    if (value === undefined) setStoredId(nextId);
  };
  const activeIndex = Math.max(
    0,
    tabs.findIndex((tab) => tab.id === activeId),
  );
  const active = tabs[activeIndex];
  const tablistRef = useRef<HTMLDivElement>(null);
  // Measured position of the selected tab; null until the first client measure.
  const [indicator, setIndicator] = useState<{
    left: number;
    top: number;
    width: number;
    height: number;
  } | null>(null);
  // Enable the slide transition only after the first paint, so the pill never animates in.
  const [animate, setAnimate] = useState(false);

  useLayoutEffect(() => {
    const list = tablistRef.current;
    if (!list) return;
    const measure = () => {
      const tab = tabRefs.current[activeIndex];
      if (!tab) return;
      const next = {
        left: tab.offsetLeft,
        top: tab.offsetTop,
        width: tab.offsetWidth,
        height: tab.offsetHeight,
      };
      setIndicator((prev) =>
        prev &&
        prev.left === next.left &&
        prev.top === next.top &&
        prev.width === next.width &&
        prev.height === next.height
          ? prev
          : next,
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  }, [activeIndex]);

  useLayoutEffect(() => {
    if (!hydrated || !indicator || animate) return;
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, [hydrated, indicator, animate]);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const last = tabs.length - 1;
    const next = {
      ArrowRight: activeIndex === last ? 0 : activeIndex + 1,
      ArrowLeft: activeIndex === 0 ? last : activeIndex - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectTab(tabs[next].id);
    tabRefs.current[next]?.focus();
  };

  return (
    <div className={cx("@container", className)}>
      <div
        ref={tablistRef}
        role="tablist"
        aria-label={ariaLabel}
        // Four or more tabs wrap to two rows when the container (not the viewport) is narrow,
        // so a sidebar install card never truncates product names.
        className={cx(
          "ink-box ink-box--md relative grid gap-1 bg-muted p-1",
          tabs.length > 3 ? "grid-cols-2 @lg:grid-cols-4" : "grid-cols-3",
        )}
        onKeyDown={onKeyDown}
      >
        {indicator && (
          <span
            aria-hidden
            className={cx(
              // Neutral pill: the page keeps its one accent for the primary button and tags.
              "ink-box ink-box--sm absolute top-0 left-0 bg-card shadow-clay-raised motion-reduce:transition-none",
              animate &&
                "transition-[transform,width,height] duration-200 ease-out",
            )}
            style={{
              transform: `translate(${indicator.left}px, ${indicator.top}px)`,
              width: indicator.width,
              height: indicator.height,
            }}
          />
        )}
        {tabs.map((tab, index) => {
          const selected = tab.id === activeId;
          return (
            <button
              key={tab.id}
              ref={(node) => {
                tabRefs.current[index] = node;
              }}
              id={`${baseId}-tab-${tab.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${baseId}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => selectTab(tab.id)}
              className={cx(
                "clay-focus-ring relative flex min-h-11 min-w-0 flex-col items-center justify-center rounded-[10px] px-1 py-1 text-center transition-colors duration-200 sm:px-3",
                selected
                  ? cx(
                      "text-foreground",
                      !indicator && "ink-box ink-box--sm bg-card",
                    )
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              <span className="hand-label max-w-full truncate text-[15px] font-bold sm:text-base">
                {tab.label}
              </span>
              {tab.subtitle && (
                <span className="hidden max-w-full truncate text-[11px] leading-4 text-muted-foreground sm:block">
                  {tab.subtitle}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div
        id={`${baseId}-panel`}
        role="tabpanel"
        aria-labelledby={`${baseId}-tab-${active.id}`}
        className="mt-3"
      >
        {children(active.id)}
      </div>
    </div>
  );
}

/** Install commands per Host, synced across the site through CatalogWorkbenchProvider. */
export function HostInstallTabs({
  slug,
  slugs,
  wrap = false,
  includeAskAi = true,
  className,
}: HostInstallTabsProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { host, setHost, globalInstall, setGlobalInstall } =
    useCatalogWorkbench();
  const [askAiActive, setAskAiActive] = useState(false);

  const activeTab: SkillInstallTabId =
    includeAskAi && askAiActive ? "ask-ai" : host;
  const resolvedSlugs = slugs ?? (slug ? [slug] : []);

  const tabs: InstallTab<SkillInstallTabId>[] = [
    ...HOST_INSTALLS.map((item) => ({
      id: item.id as SkillInstallTabId,
      label: item.label,
      subtitle: item.subtitle,
    })),
    ...(includeAskAi
      ? [
          {
            id: "ask-ai" as const,
            label: t({ id: "install.tab.askAi", message: "Ask your AI" }),
            subtitle: t({
              id: "install.tab.askAi.sub",
              message: "One prompt, any host",
            }),
          },
        ]
      : []),
  ];

  const handleTabChange = (nextId: SkillInstallTabId) => {
    if (nextId === "ask-ai") {
      setAskAiActive(true);
      return;
    }
    setAskAiActive(false);
    setHost(nextId as HostId);
  };

  return (
    <InstallTabs<SkillInstallTabId>
      tabs={tabs}
      defaultId={DEFAULT_HOST_ID}
      storageKey="nika-skills:host"
      value={activeTab}
      onValueChange={handleTabChange}
      ariaLabel={t({
        id: "install.tabs.aria",
        message: "Choose target agent",
      })}
      className={className}
    >
      {(activeId) => {
        if (activeId === "ask-ai") {
          const prompt = buildSkillInstallPrompt(resolvedSlugs, locale, {
            global: globalInstall,
          });
          return (
            <>
              <p className="mb-2 text-[13px] leading-5 text-pretty text-muted-foreground">
                <HostHint id="ask-ai" />
              </p>
              <CopyTextBlock
                key={`ask-ai:${prompt}`}
                kind="prompt"
                text={prompt}
                label={t({
                  id: "install.copy.askAi.aria",
                  message: "Copy the AI install prompt",
                })}
              />
            </>
          );
        }

        const hostId = activeId as HostId;
        const activeHost =
          HOST_INSTALLS.find((item) => item.id === hostId) ?? HOST_INSTALLS[0];
        const commands = skillInstallCommands(resolvedSlugs, hostId, {
          global: globalInstall,
        });
        const hostLabel = activeHost.label;
        const copyLabel = t({
          id: "install.copy.aria",
          message: `Copy the ${hostLabel} install command`,
        });

        return (
          <>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="min-w-0 flex-1 text-[13px] leading-5 text-pretty text-muted-foreground">
                <HostHint id={activeId} />
              </p>
              {hostId === "skills-cli" && (
                <button
                  type="button"
                  aria-pressed={globalInstall}
                  onClick={() => setGlobalInstall(!globalInstall)}
                  className={cx(
                    "clay-focus-ring inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full border px-2.5 font-mono text-[12px] transition-colors",
                    globalInstall
                      ? "border-primary bg-accent font-semibold text-accent-foreground"
                      : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
                  )}
                >
                  <span
                    className={cx(
                      globalInstall
                        ? "icon-[lucide--check]"
                        : "icon-[lucide--globe]",
                      "size-3",
                    )}
                    aria-hidden
                  />
                  <span>-g</span>
                  <span className="font-sans">
                    {t({ id: "install.globalToggle", message: "Global" })}
                  </span>
                </button>
              )}
            </div>
            {wrap ? (
              <CopyTextBlock
                key={`${hostId}:${commands.join("\n")}`}
                text={commands.join("\n")}
                label={copyLabel}
              />
            ) : (
              <CommandBlock
                key={`${hostId}:${commands.join("\n")}`}
                commands={commands}
                label={copyLabel}
              />
            )}
          </>
        );
      }}
    </InstallTabs>
  );
}
