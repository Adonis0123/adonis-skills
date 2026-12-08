"use client";

import { useMemo, useRef, useState, useSyncExternalStore } from "react";
import { AnimatePresence, m } from "motion/react";
import { Plural, Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { GlassTabs } from "@/components/liquid-glass";
import { AutoHeight } from "@/components/motion/auto-height";
import { IconSwap } from "@/components/motion/press-scale";
import { easings } from "@/components/motion/tokens";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { useThemeRevision } from "@/components/providers/theme-provider";
import { ScrollableCode } from "@/components/scrollable-code";
import { GlassButton } from "@/components/ui/glass-button";
import { toast } from "@/components/ui/toast";
import { cx } from "@/components/ui/utils";
import { resolveLocaleValue } from "@/i18n/config";
import {
  buildSkillInstallPrompt,
  WORKBENCH_AGENTS,
  workbenchInstallCommand,
} from "@/lib/skill-install";

const MOBILE_DOCK_MQ = "(max-width: 639px)";
const subscribeMobileDock = (onStoreChange: () => void) => {
  const mql = window.matchMedia(MOBILE_DOCK_MQ);
  mql.addEventListener("change", onStoreChange);
  return () => mql.removeEventListener("change", onStoreChange);
};
const getMobileDockSnapshot = () => window.matchMedia(MOBILE_DOCK_MQ).matches;
const getMobileDockServer = () => false;

/**
 * Sticky Frosted-Glass Dynamic Island Batch Dock.
 * Animates smoothly on 0<->1 mount/exit, collapsed<->expanded height & radius,
 * chip add/remove/expand, -g width reveal, and command text crossfade.
 * Never applies scale or layout distortion to ancestors of GlassTabs.
 */
export function SkillInstallTray() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const {
    skills,
    agent,
    setAgent,
    safetyHooksMode,
    globalInstall,
    setGlobalInstall,
    selectedSlugs,
    removeSkill,
    clearSkills,
    trayExpanded,
    setTrayExpanded,
  } = useCatalogWorkbench();
  const expanded = trayExpanded;
  const [showAllChips, setShowAllChips] = useState(false);
  const [askAiMode, setAskAiMode] = useState(false);
  const isMobile = useSyncExternalStore(
    subscribeMobileDock,
    getMobileDockSnapshot,
    getMobileDockServer,
  );
  const trayRef = useRef<HTMLDivElement>(null);
  const { status, copied, failed, copy } = useCopyToClipboard(1600);
  const themeRev = useThemeRevision();

  const skillBySlug = useMemo(
    () => new Map(skills.map((item) => [item.slug, item])),
    [skills],
  );

  const hasOverflowChips = selectedSlugs.length > 6;
  const visibleChips =
    showAllChips || !hasOverflowChips
      ? selectedSlugs
      : selectedSlugs.slice(0, 6);

  const command =
    selectedSlugs.length > 0
      ? askAiMode
        ? buildSkillInstallPrompt(selectedSlugs, locale, {
            global: globalInstall,
          })
        : workbenchInstallCommand(selectedSlugs, agent, {
            global: globalInstall,
            safetyHooks: safetyHooksMode,
          })
      : "";
  const commandKey = askAiMode
    ? `ask-ai:${selectedSlugs.length}:${globalInstall}`
    : `${agent}:${globalInstall}:${command}`;

  const onCopy = async () => {
    if (!command) return;
    if (await copy(command)) {
      toast.success(
        askAiMode
          ? t({
              id: "toast.promptCopied",
              message: "Install prompt copied",
            })
          : locale === "zh"
            ? `已复制批量命令（${selectedSlugs.length} 项）`
            : "Install command copied",
      );
    }
  };

  const targetRadius = expanded ? (isMobile ? 20 : 24) : 25;

  return (
    <AnimatePresence>
      {selectedSlugs.length > 0 && (
        <m.aside
          key="v6-install-dock"
          id="v6-install-dock"
          aria-label={t({
            id: "installTray.aria",
            message: "Batch install tray",
          })}
          initial={{ y: 18, opacity: 0 }}
          animate={{
            y: 0,
            opacity: 1,
            transition: { type: "spring", stiffness: 420, damping: 32 },
          }}
          exit={{
            y: 16,
            opacity: 0,
            transition: { duration: 0.18, ease: easings.exit },
          }}
          className="pointer-events-none fixed inset-x-0 bottom-3.5 z-40 px-3 sm:px-6"
        >
          <m.div
            ref={trayRef}
            data-expanded={expanded ? "true" : undefined}
            initial={false}
            animate={{ borderRadius: targetRadius }}
            transition={{
              duration: expanded ? 0.24 : 0.2,
              ease: expanded ? easings.softOut : easings.exit,
            }}
            className="glass-dock pointer-events-auto mx-auto w-[min(calc(100vw-24px),760px)] max-w-full overflow-hidden px-3 py-2"
          >
            <div className="flex min-w-0 items-center gap-2">
              <span className="nk-tag shrink-0 overflow-hidden font-mono text-[12px]">
                <AnimatePresence mode="wait" initial={false}>
                  <m.span
                    key={selectedSlugs.length}
                    initial={{ opacity: 0, y: 5 }}
                    animate={{
                      opacity: 1,
                      y: 0,
                      transition: { duration: 0.16, ease: easings.softOut },
                    }}
                    exit={{
                      opacity: 0,
                      y: -5,
                      transition: { duration: 0.11, ease: easings.exit },
                    }}
                    className="inline-flex"
                  >
                    <Plural
                      id="installTray.count"
                      value={selectedSlugs.length}
                      one="# skill"
                      other="# skills"
                    />
                  </m.span>
                </AnimatePresence>
              </span>

              <div
                data-testid="tray-collapsed-bar"
                aria-hidden={expanded || undefined}
                className={cx(
                  "flex min-w-0 flex-1 items-center justify-end gap-2 overflow-hidden transition-opacity motion-reduce:transition-none sm:justify-between",
                  expanded
                    ? "pointer-events-none opacity-0 duration-[80ms] ease-[cubic-bezier(0.4,0,1,1)]"
                    : "opacity-100 delay-[40ms] duration-[160ms] ease-[cubic-bezier(0.22,1,0.36,1)]",
                )}
              >
                <ScrollableCode
                  className="hidden sm:block"
                  codeClassName="text-xs"
                >
                  {askAiMode ? (
                    <Trans id="installTray.promptPreview">
                      Copy ready-to-paste prompt for {selectedSlugs.length}{" "}
                      skills
                    </Trans>
                  ) : (
                    <>
                      <span className="text-link" aria-hidden="true">
                        ${" "}
                      </span>
                      {command}
                    </>
                  )}
                </ScrollableCode>

                <GlassButton
                  type="button"
                  size="sm"
                  tabIndex={expanded ? -1 : 0}
                  variant={failed ? "danger" : "tinted"}
                  data-copied={copied || undefined}
                  onClick={() => void onCopy()}
                  className="shrink-0 gap-1.5 px-3.5 text-xs font-semibold"
                >
                  <IconSwap swapKey={status} className="size-3.5 shrink-0">
                    <span
                      className={cx(
                        {
                          idle: "icon-[lucide--copy]",
                          copied: "icon-[lucide--check]",
                          failed: "icon-[lucide--circle-alert]",
                        }[status],
                        "size-3.5",
                      )}
                      aria-hidden="true"
                    />
                  </IconSwap>
                  {copied ? (
                    <Trans id="installTray.copied">Copied</Trans>
                  ) : failed ? (
                    <Trans id="installTray.failed">Failed</Trans>
                  ) : (
                    <Trans id="installTray.copyCommand">Copy command</Trans>
                  )}
                </GlassButton>
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <GlassButton
                  type="button"
                  size="sm"
                  onClick={() => setTrayExpanded(!expanded)}
                  aria-expanded={expanded}
                  aria-label={
                    expanded
                      ? t({
                          id: "installTray.collapseAria",
                          message: "Hide batch tray details",
                        })
                      : t({
                          id: "installTray.expandAria",
                          message: "Show batch tray details",
                        })
                  }
                  className="px-2.5 text-xs text-muted-foreground hover:text-foreground"
                >
                  <m.span
                    data-testid="tray-chevron"
                    className="icon-[lucide--chevron-up] size-3.5"
                    initial={false}
                    animate={{ rotate: expanded ? 180 : 0 }}
                    transition={{ duration: 0.2, ease: easings.softOut }}
                    aria-hidden="true"
                  />
                </GlassButton>
                <GlassButton
                  type="button"
                  size="sm"
                  onClick={clearSkills}
                  className="px-3 text-xs text-muted-foreground hover:text-foreground"
                >
                  <Trans id="installTray.clear">Clear</Trans>
                </GlassButton>
              </div>
            </div>

            <AnimatePresence initial={false}>
              {expanded && (
                <m.div
                  key="tray-expanded-body"
                  data-testid="tray-expanded-body"
                  initial={{ height: 0, opacity: 0 }}
                  animate={{
                    height: "auto",
                    opacity: 1,
                    transition: { duration: 0.24, ease: easings.softOut },
                  }}
                  exit={{
                    height: 0,
                    opacity: 0,
                    transition: { duration: 0.2, ease: easings.exit },
                  }}
                  className="overflow-hidden"
                >
                  <div className="pt-2.5">
                    <div className="grid min-w-0 gap-2.5 border-t border-[var(--glass-line)] pt-2.5">
                      <AutoHeight duration={0.2}>
                        <div
                          className={cx(
                            "flex min-w-0 flex-wrap items-center gap-1.5",
                            showAllChips &&
                              "max-h-[120px] overflow-y-auto pr-1 [scrollbar-width:thin]",
                          )}
                        >
                          <AnimatePresence mode="popLayout" initial={false}>
                            {visibleChips.map((slug) => {
                              const skill = skillBySlug.get(slug);
                              const label = skill
                                ? skill.catalog.displayName[locale]
                                : slug;
                              return (
                                <m.button
                                  key={slug}
                                  layout="position"
                                  type="button"
                                  data-tray-chip={slug}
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
                                      duration: 0.14,
                                      ease: easings.exit,
                                    },
                                  }}
                                  onClick={() => removeSkill(slug)}
                                  title={t({
                                    id: "installTray.removeSkill",
                                    message: `Remove ${label}`,
                                  })}
                                  className="clay-focus-ring inline-flex h-7 max-w-full items-center gap-1 rounded-full border border-[var(--glass-line)] bg-[var(--glass-well-bg)] px-2.5 text-xs text-foreground transition-colors hover:border-danger-text hover:text-danger-text"
                                >
                                  <span className="max-w-[9rem] truncate">
                                    {label}
                                  </span>
                                  <span
                                    className="icon-[lucide--x] size-3 shrink-0"
                                    aria-hidden="true"
                                  />
                                </m.button>
                              );
                            })}
                          </AnimatePresence>
                          {hasOverflowChips && (
                            <button
                              type="button"
                              aria-expanded={showAllChips}
                              onClick={() => setShowAllChips((prev) => !prev)}
                              className="clay-focus-ring inline-flex h-7 shrink-0 items-center rounded-full border border-border bg-card px-2.5 font-mono text-xs font-medium text-link transition-colors hover:border-border-strong hover:bg-muted"
                            >
                              {showAllChips
                                ? locale === "zh"
                                  ? "收起"
                                  : "Less"
                                : `+${selectedSlugs.length - 6}`}
                            </button>
                          )}
                        </div>
                      </AutoHeight>

                      <div className="flex min-w-0 items-center gap-2">
                        <div className="min-w-0 flex-1 overflow-x-auto py-0.5 sm:flex-initial [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                          <GlassTabs
                            key={`tray-host-${themeRev}`}
                            size="sm"
                            aria-label={t({
                              id: "installTray.hostAria",
                              message: "Target host",
                            })}
                            value={askAiMode ? "ask-ai" : agent}
                            onValueChange={(value) => {
                              if (value === "ask-ai") {
                                setAskAiMode(true);
                              } else {
                                setAskAiMode(false);
                                setAgent(value);
                              }
                            }}
                            className="border border-border bg-muted dark:bg-muted"
                            highlightClassName="border border-border bg-card dark:bg-active [box-shadow:var(--glass-active-shadow)]"
                            options={[
                              ...WORKBENCH_AGENTS.map((item) => ({
                                value: item.id,
                                label: item.label,
                              })),
                              {
                                value: "ask-ai" as const,
                                label: t({
                                  id: "installTray.askAi",
                                  message: "Ask your AI",
                                }),
                              },
                            ]}
                          />
                        </div>
                        <AnimatePresence initial={false}>
                          {!askAiMode && (
                            <m.div
                              key="tray-global-flag"
                              initial={{ width: 0, opacity: 0 }}
                              animate={{
                                width: "auto",
                                opacity: 1,
                                transition: {
                                  duration: 0.18,
                                  ease: easings.softOut,
                                },
                              }}
                              exit={{
                                width: 0,
                                opacity: 0,
                                transition: {
                                  duration: 0.14,
                                  ease: easings.exit,
                                },
                              }}
                              className="shrink-0 overflow-hidden"
                            >
                              <GlassButton
                                type="button"
                                size="sm"
                                variant={globalInstall ? "accent" : "default"}
                                aria-pressed={globalInstall}
                                onClick={() => setGlobalInstall(!globalInstall)}
                                className="shrink-0 px-3 font-mono text-xs"
                              >
                                -g
                              </GlassButton>
                            </m.div>
                          )}
                        </AnimatePresence>
                      </div>

                      <div className="flex min-w-0 items-center gap-2 rounded-full border border-[var(--glass-line)] bg-[var(--glass-well-bg)] py-1 pr-1 pl-3.5 sm:pl-4">
                        <ScrollableCode codeClassName="text-xs">
                          <AnimatePresence mode="wait" initial={false}>
                            <m.span
                              key={commandKey}
                              initial={{ opacity: 0, y: 3 }}
                              animate={{
                                opacity: 1,
                                y: 0,
                                transition: {
                                  duration: 0.14,
                                  ease: easings.softOut,
                                },
                              }}
                              exit={{
                                opacity: 0,
                                y: -2,
                                transition: {
                                  duration: 0.1,
                                  ease: easings.exit,
                                },
                              }}
                              className="inline-block"
                            >
                              {askAiMode ? (
                                <Trans id="installTray.promptPreview">
                                  Copy ready-to-paste prompt for{" "}
                                  {selectedSlugs.length} skills
                                </Trans>
                              ) : (
                                <>
                                  <span
                                    className="text-link"
                                    aria-hidden="true"
                                  >
                                    ${" "}
                                  </span>
                                  {command}
                                </>
                              )}
                            </m.span>
                          </AnimatePresence>
                        </ScrollableCode>
                        <GlassButton
                          type="button"
                          size="sm"
                          variant={failed ? "danger" : "tinted"}
                          data-copied={copied || undefined}
                          onClick={() => void onCopy()}
                          className="shrink-0 gap-1.5 px-3.5 text-xs font-semibold"
                        >
                          <IconSwap
                            swapKey={status}
                            className="size-3.5 shrink-0"
                          >
                            <span
                              className={cx(
                                {
                                  idle: "icon-[lucide--copy]",
                                  copied: "icon-[lucide--check]",
                                  failed: "icon-[lucide--circle-alert]",
                                }[status],
                                "size-3.5",
                              )}
                              aria-hidden="true"
                            />
                          </IconSwap>
                          {copied ? (
                            <Trans id="installTray.copied">Copied</Trans>
                          ) : failed ? (
                            <Trans id="installTray.failed">Failed</Trans>
                          ) : askAiMode ? (
                            <Trans id="installTray.copyPrompt">
                              Copy prompt
                            </Trans>
                          ) : (
                            <Trans id="installTray.copyCommand">
                              Copy command
                            </Trans>
                          )}
                        </GlassButton>
                      </div>
                    </div>
                  </div>
                </m.div>
              )}
            </AnimatePresence>
          </m.div>
        </m.aside>
      )}
    </AnimatePresence>
  );
}
