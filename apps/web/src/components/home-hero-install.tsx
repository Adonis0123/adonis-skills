"use client";

import { useRef } from "react";
import { Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { playBeamLap } from "@/components/motion/beam-lap";
import { HoverFx } from "@/components/motion/hover-fx";
import { IconSwap, PressScale } from "@/components/motion/press-scale";
import { useCopyTarget } from "@/components/motion/use-copy-target";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { HOST_INSTALLS } from "@/config/hosts";
import { skillInstallCommands } from "@/lib/skill-install";

/**
 * Hero install workbench: compact Host segmented switch (`skills CLI` / `Claude Code` / `Hermes`)
 * plus a wrap-safe live command box with one clear primary Copy CTA. Synced site-wide.
 */
export function HomeHeroInstall() {
  const { t } = useLingui();
  const { host, setHost, globalInstall, setGlobalInstall } =
    useCatalogWorkbench();
  const { status, copied, failed, copy } = useCopyToClipboard(1600);
  const boxRef = useRef<HTMLDivElement>(null);

  const commands = skillInstallCommands([], host, { global: globalInstall });
  const commandText = commands.join("\n");

  const onCopy = async () => {
    if (await copy(commandText)) {
      playBeamLap(boxRef.current);
    }
  };
  const copyTarget = useCopyTarget(() => void onCopy());

  return (
    <div className="mt-4 max-w-[36rem]">
      <div className="mb-2 flex flex-wrap items-center gap-1.5">
        <div
          role="group"
          aria-label={t({
            id: "home.hero.hostPicker.aria",
            message: "Choose target agent",
          })}
          className="inline-flex flex-wrap items-center gap-1 rounded-[10px] border border-border bg-card p-0.5"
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
                  "clay-focus-ring rounded-[7px] px-2.5 py-1 text-[12.5px] font-medium transition-colors",
                  active
                    ? "bg-accent font-semibold text-accent-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        {host === "skills-cli" && (
          <button
            type="button"
            aria-pressed={globalInstall}
            onClick={() => setGlobalInstall(!globalInstall)}
            title={t({
              id: "home.hero.globalFlag.title",
              message: "Toggle global installation (-g)",
            })}
            className={cx(
              "clay-focus-ring inline-flex h-[30px] items-center gap-1 rounded-[8px] border px-2 font-mono text-[12px] transition-colors",
              globalInstall
                ? "border-primary bg-accent font-semibold text-accent-foreground"
                : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-foreground",
            )}
          >
            <span
              className={cx(
                globalInstall ? "icon-[lucide--check]" : "icon-[lucide--globe]",
                "size-3",
              )}
              aria-hidden
            />
            -g
          </button>
        )}
      </div>

      <div
        ref={boxRef}
        {...copyTarget}
        className={cx(
          "ink-box ink-box--md fx-surface fx-copy flex items-center justify-between gap-3 bg-card p-1.5 pl-3.5 text-foreground shadow-clay-raised",
          failed && "[--ink-line:var(--danger-text)]",
        )}
      >
        <HoverFx />
        <pre className="m-0 min-w-0 flex-1 py-1 font-mono text-[12.5px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere] sm:text-[13px]">
          <code>
            {commands.map((line, index) => (
              <span key={index} className="block">
                <span aria-hidden className="mr-2 select-none text-link">
                  $
                </span>
                {line}
              </span>
            ))}
          </code>
        </pre>

        <PressScale noLift>
          <button
            type="button"
            data-copy-target
            onClick={() => void onCopy()}
            aria-label={t({
              id: "home.hero.copyInstall",
              message: "Copy install command",
            })}
            className={cx(
              "copy-button copy-button--solid clay-focus-ring h-9 shrink-0 px-3.5 text-[13px]",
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
                <Trans id="home.hero.copied">Copied</Trans>
              ) : failed ? (
                <Trans id="home.hero.copyFailed">Failed</Trans>
              ) : (
                <Trans id="home.hero.copy">Copy</Trans>
              )}
            </span>
          </button>
        </PressScale>
      </div>
    </div>
  );
}
