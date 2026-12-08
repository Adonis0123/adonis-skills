"use client";

import {
  type KeyboardEvent,
  type ReactNode,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { AnimatePresence, m } from "motion/react";
import { useLocalStorageState } from "ahooks";
import { Trans, useLingui } from "@lingui/react/macro";
import { CommandBlock, CopyTextBlock } from "@/components/command-block";
import { GlassLens } from "@/components/liquid-glass";
import { AutoHeight } from "@/components/motion/auto-height";
import { IconSwap } from "@/components/motion/press-scale";
import { easings } from "@/components/motion/tokens";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { useThemeRevision } from "@/components/providers/theme-provider";
import { GlassButton } from "@/components/ui/glass-button";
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
  const themeRev = useThemeRevision();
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
        role="tablist"
        aria-label={ariaLabel}
        data-glass-host=""
        // Four or more tabs wrap to two rows when the container (not the viewport) is narrow,
        // so a sidebar install card never truncates product names.
        className={cx(
          "relative isolate grid gap-1 rounded-[14px] border border-border bg-muted dark:bg-muted p-1",
          tabs.length > 3 ? "grid-cols-2 @lg:grid-cols-4" : "grid-cols-3",
        )}
        onKeyDown={onKeyDown}
      >
        <GlassLens key={`install-lens-${themeRev}`} value={activeId} />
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
                "clay-focus-ring relative flex min-h-9 min-w-0 flex-col items-center justify-center rounded-[10px] px-2 py-1 text-center transition-colors duration-150 [[data-glass-moving]_&]:transition-none sm:px-2.5",
                selected
                  ? "font-semibold text-foreground [[data-glass-traveling]_&]:text-muted-foreground"
                  : "font-medium text-muted-foreground hover:text-foreground",
              )}
            >
              {selected && (
                <span
                  aria-hidden
                  data-glass-highlight=""
                  className="absolute inset-0 rounded-[10px] border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)] [[data-glass-moving]_&]:opacity-0"
                />
              )}
              <span className="relative z-20 max-w-full truncate text-[13px]">
                {tab.label}
              </span>
              {tab.subtitle && (
                <span
                  data-tab-subtitle=""
                  className="relative z-20 hidden max-w-full truncate text-[11px] leading-4 text-muted-foreground sm:block"
                >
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
        <AutoHeight duration={0.22}>
          <AnimatePresence mode="wait" initial={false}>
            <m.div
              key={active.id}
              initial={{ opacity: 0, y: 4 }}
              animate={{
                opacity: 1,
                y: 0,
                transition: { duration: 0.16, ease: easings.softOut },
              }}
              exit={{
                opacity: 0,
                y: -2,
                transition: { duration: 0.1, ease: easings.exit },
              }}
            >
              {children(active.id)}
            </m.div>
          </AnimatePresence>
        </AutoHeight>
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
                <GlassButton
                  type="button"
                  size="sm"
                  variant={globalInstall ? "accent" : "default"}
                  aria-pressed={globalInstall}
                  onClick={() => setGlobalInstall(!globalInstall)}
                  className="shrink-0 px-3 font-mono text-[12px]"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <IconSwap
                      swapKey={globalInstall ? "global" : "local"}
                      className="size-3"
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
                    </IconSwap>
                    <span>-g</span>
                    <span className="font-sans">
                      {t({ id: "install.globalToggle", message: "Global" })}
                    </span>
                  </span>
                </GlassButton>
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
