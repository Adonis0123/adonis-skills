"use client";

import { useRef, useState } from "react";
import { Plural, Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { playBeamLap } from "@/components/motion/beam-lap";
import { IconSwap } from "@/components/motion/press-scale";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { HOST_INSTALLS } from "@/config/hosts";
import { resolveLocaleValue } from "@/i18n/config";
import {
  buildSkillInstallPrompt,
  skillInstallCommandLine,
} from "@/lib/skill-install";

/**
 * Floating multi-skill batch install tray. Appears only when 1+ skills are picked
 * from lists, cards, Quick Peek, or Command Palette; stays completely out of the
 * way otherwise.
 */
export function SkillInstallTray() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const {
    skills,
    host,
    setHost,
    globalInstall,
    setGlobalInstall,
    selectedSlugs,
    removeSkill,
    clearSkills,
  } = useCatalogWorkbench();
  const [expanded, setExpanded] = useState(false);
  const [askAiMode, setAskAiMode] = useState(false);
  const trayRef = useRef<HTMLDivElement>(null);
  const { status, copied, failed, copy } = useCopyToClipboard(1600);

  if (selectedSlugs.length === 0) return null;

  const skillBySlug = new Map(skills.map((item) => [item.slug, item]));
  const command = askAiMode
    ? buildSkillInstallPrompt(selectedSlugs, locale, { global: globalInstall })
    : skillInstallCommandLine(selectedSlugs, host, { global: globalInstall });

  const onCopy = async () => {
    if (await copy(command)) {
      playBeamLap(trayRef.current);
    }
  };

  return (
    <aside
      aria-label={t({
        id: "installTray.aria",
        message: "Batch install tray",
      })}
      className="pointer-events-none fixed inset-x-0 bottom-3 z-40 px-3 sm:bottom-4 sm:px-6"
    >
      <div
        ref={trayRef}
        className="pointer-events-auto mx-auto max-w-[56rem] rounded-[10px] border border-border-strong bg-popover p-2.5 shadow-clay-floating"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <span className="featured-number h-7 shrink-0 px-2.5 text-xs">
              <Plural
                id="installTray.count"
                value={selectedSlugs.length}
                one="# skill"
                other="# skills"
              />
            </span>
            {expanded ? (
              <div className="flex flex-wrap items-center gap-1">
                {selectedSlugs.slice(0, 6).map((slug) => {
                  const skill = skillBySlug.get(slug);
                  const label = skill
                    ? skill.catalog.displayName[locale]
                    : slug;
                  return (
                    <button
                      key={slug}
                      type="button"
                      onClick={() => removeSkill(slug)}
                      title={t({
                        id: "installTray.removeSkill",
                        message: `Remove ${label}`,
                      })}
                      className="clay-focus-ring inline-flex h-7 items-center gap-1 rounded-[6px] border border-border bg-card px-2 text-xs text-foreground transition-colors hover:border-danger-text hover:text-danger-text"
                    >
                      <span className="max-w-[8rem] truncate">{label}</span>
                      <span className="icon-[lucide--x] size-3" aria-hidden />
                    </button>
                  );
                })}
                {selectedSlugs.length > 6 && (
                  <span className="type-mono text-xs text-muted-foreground">
                    +{selectedSlugs.length - 6}
                  </span>
                )}
              </div>
            ) : (
              <code className="hidden min-w-0 flex-1 truncate rounded-[6px] border border-border bg-background px-2.5 py-1 font-mono text-xs text-foreground sm:block">
                {askAiMode ? (
                  <Trans id="installTray.promptPreview">
                    Copy ready-to-paste prompt for {selectedSlugs.length} skills
                  </Trans>
                ) : (
                  <>
                    <span className="text-link" aria-hidden>
                      ${" "}
                    </span>
                    {command}
                  </>
                )}
              </code>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {!expanded && (
              <button
                type="button"
                onClick={() => void onCopy()}
                className={cx(
                  "copy-button copy-button--solid clay-focus-ring h-7 shrink-0 px-2.5 text-xs",
                  failed && "copy-button--failed",
                )}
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
                  />
                </IconSwap>
                <span>
                  {copied ? (
                    <Trans id="installTray.copied">Copied</Trans>
                  ) : failed ? (
                    <Trans id="installTray.failed">Failed</Trans>
                  ) : (
                    <Trans id="installTray.copyCommand">Copy command</Trans>
                  )}
                </span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              aria-expanded={expanded}
              className="clay-focus-ring inline-flex h-7 items-center gap-1 rounded-[6px] border border-border bg-card px-2 text-xs text-muted-foreground transition-colors hover:border-border-strong hover:text-foreground"
            >
              <span
                className={cx(
                  expanded
                    ? "icon-[lucide--chevron-down]"
                    : "icon-[lucide--chevron-up]",
                  "size-3.5",
                )}
                aria-hidden
              />
              <span className="max-sm:sr-only">
                {expanded ? (
                  <Trans id="installTray.collapse">Hide</Trans>
                ) : (
                  <Trans id="installTray.expand">Show</Trans>
                )}
              </span>
            </button>
            <button
              type="button"
              onClick={clearSkills}
              className="clay-focus-ring h-7 rounded-[6px] px-2 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            >
              <Trans id="installTray.clear">Clear</Trans>
            </button>
          </div>
        </div>

        {expanded && (
          <div className="mt-2.5 grid gap-2 border-t border-border pt-2.5">
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <div className="flex flex-wrap items-center gap-1">
                {HOST_INSTALLS.map((item) => {
                  const active = !askAiMode && host === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => {
                        setAskAiMode(false);
                        setHost(item.id);
                      }}
                      className={cx(
                        "clay-focus-ring h-7 rounded-[6px] border px-2.5 text-xs font-medium transition-colors",
                        active
                          ? "border-tint-border bg-tint font-semibold text-link"
                          : "border-transparent bg-card text-muted-foreground hover:border-border hover:text-foreground",
                      )}
                    >
                      {item.label}
                    </button>
                  );
                })}
                <button
                  type="button"
                  aria-pressed={askAiMode}
                  onClick={() => setAskAiMode(true)}
                  className={cx(
                    "clay-focus-ring h-7 rounded-[6px] border px-2.5 text-xs font-medium transition-colors",
                    askAiMode
                      ? "border-tint-border bg-tint font-semibold text-link"
                      : "border-transparent bg-card text-muted-foreground hover:border-border hover:text-foreground",
                  )}
                >
                  <Trans id="installTray.askAi">Ask your AI</Trans>
                </button>
                {!askAiMode && host === "skills-cli" && (
                  <button
                    type="button"
                    aria-pressed={globalInstall}
                    onClick={() => setGlobalInstall(!globalInstall)}
                    className={cx(
                      "clay-focus-ring h-7 rounded-[6px] border px-2 font-mono text-xs transition-colors",
                      globalInstall
                        ? "border-tint-border bg-tint font-semibold text-link"
                        : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
                    )}
                  >
                    -g
                  </button>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2 rounded-[8px] border border-border bg-background px-3 py-1.5">
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-foreground">
                {askAiMode ? (
                  <Trans id="installTray.promptPreview">
                    Copy ready-to-paste prompt for {selectedSlugs.length} skills
                  </Trans>
                ) : (
                  <>
                    <span className="text-link" aria-hidden>
                      ${" "}
                    </span>
                    {command}
                  </>
                )}
              </code>
              <button
                type="button"
                onClick={() => void onCopy()}
                className={cx(
                  "copy-button copy-button--solid clay-focus-ring h-8 shrink-0 px-3 text-xs",
                  failed && "copy-button--failed",
                )}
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
                  />
                </IconSwap>
                <span>
                  {copied ? (
                    <Trans id="installTray.copied">Copied</Trans>
                  ) : failed ? (
                    <Trans id="installTray.failed">Failed</Trans>
                  ) : askAiMode ? (
                    <Trans id="installTray.copyPrompt">Copy prompt</Trans>
                  ) : (
                    <Trans id="installTray.copyCommand">Copy command</Trans>
                  )}
                </span>
              </button>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
