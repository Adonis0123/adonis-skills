"use client";

import { useRef } from "react";
import { Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { playBeamLap } from "@/components/motion/beam-lap";
import { IconSwap } from "@/components/motion/press-scale";
import { useCopyTarget } from "@/components/motion/use-copy-target";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { HOST_INSTALLS } from "@/config/hosts";
import { skillInstallCommands } from "@/lib/skill-install";

/**
 * Compact Hero install workbench: right column in the <=160px precision header strip.
 * Segmented host tabs (`skills CLI` / `Claude Code` / `Hermes`) + `-g` flag + 1-click copy.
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
    <div className="min-w-0 rounded-[10px] border border-border bg-card p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div
          role="group"
          aria-label={t({
            id: "home.hero.hostPicker.aria",
            message: "Choose target agent",
          })}
          className="inline-flex flex-wrap items-center gap-0.5 rounded-[6px] border border-border bg-muted p-0.5"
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
                  "clay-focus-ring rounded-[4px] px-2 py-1 text-[12px] font-medium transition-colors",
                  active
                    ? "bg-card font-semibold text-foreground"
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
              "clay-focus-ring inline-flex h-6 items-center gap-1 rounded-[6px] border px-2 font-mono text-[11.5px] transition-colors",
              globalInstall
                ? "border-tint-border bg-accent font-semibold text-accent-foreground"
                : "border-border bg-muted text-muted-foreground hover:border-border-strong hover:text-foreground",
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
          "fx-surface fx-copy flex items-center justify-between gap-2 rounded-[8px] border border-border bg-muted px-3 py-1.5 text-foreground",
          failed && "border-danger-text",
        )}
      >
        <pre className="m-0 min-w-0 flex-1 overflow-x-auto py-0.5 font-mono text-[12.5px] leading-5 whitespace-nowrap [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          <code>
            {commands.map((line, index) => (
              <span key={index} className="block">
                <span aria-hidden className="mr-1.5 select-none text-link">
                  $
                </span>
                {line}
              </span>
            ))}
          </code>
        </pre>

        <button
          type="button"
          data-copy-target
          onClick={() => void onCopy()}
          aria-label={t({
            id: "home.hero.copyInstall",
            message: "Copy install command",
          })}
          className={cx(
            "copy-button copy-button--solid clay-focus-ring shrink-0",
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
      </div>
    </div>
  );
}
