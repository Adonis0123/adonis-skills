"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, m } from "motion/react";
import { Trans, useLingui } from "@lingui/react/macro";
import { useCopyToClipboard } from "@/components/copy-install-command";
import { IconSwap } from "@/components/motion/press-scale";
import { easings } from "@/components/motion/tokens";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { ScrollableCode } from "@/components/scrollable-code";
import type { SkillListItem } from "@/lib/skills";
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogDescription,
  GlassDialogTitle,
  GlassDrawerContent,
} from "@/components/ui/dialog";
import {
  GlassButtonGroup,
  GlassButtonGroupItem,
  GlassButtonGroupSeparator,
} from "@/components/ui/glass-button-group";
import { toast } from "@/components/ui/toast";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { SKILL_TAG_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import { WORKBENCH_AGENTS, workbenchInstallCommand } from "@/lib/skill-install";

export function SkillQuickPeek() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const {
    skills,
    layout,
    agent,
    globalInstall,
    peekState,
    closePeek,
    stepPeek,
    isSelected,
    toggleSkill,
  } = useCatalogWorkbench();
  const { copied, copy, reset } = useCopyToClipboard(1500);
  const drawerRef = useRef<HTMLDivElement>(null);
  const [cached, setCached] = useState<{
    skill: SkillListItem;
    list: readonly string[];
  } | null>(null);
  const [stepDir, setStepDir] = useState<1 | -1>(1);

  const liveSkill = peekState
    ? (skills.find((item) => item.slug === peekState.slug) ?? null)
    : null;
  const open = Boolean(liveSkill);

  // Preserve the last shown skill while the drawer plays its 200ms slide-out exit.
  if (
    liveSkill &&
    peekState &&
    (cached?.skill.slug !== liveSkill.slug || cached.list !== peekState.list)
  ) {
    setCached({ skill: liveSkill, list: peekState.list });
  }

  const skill = liveSkill ?? cached?.skill ?? null;
  const activeList = peekState?.list ?? cached?.list ?? [];

  const handleStep = useCallback(
    (delta: -1 | 1) => {
      setStepDir(delta);
      stepPeek(delta);
    },
    [stepPeek],
  );

  useEffect(() => {
    reset();
  }, [liveSkill?.slug, reset]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.target instanceof HTMLElement &&
        (event.target.isContentEditable ||
          ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName))
      ) {
        return;
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        handleStep(-1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        handleStep(1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, handleStep]);

  const group = skill
    ? (layout.groups.find((item) => item.id === skill.catalog.group) ?? null)
    : null;
  const displayName = skill ? skill.catalog.displayName[locale] : "";
  const summary = skill
    ? locale === "zh"
      ? skill.catalog.summary_zh
      : skill.catalog.summary
    : "";
  const useCases = skill
    ? locale === "zh"
      ? skill.catalog.use_cases_zh
      : skill.catalog.use_cases
    : [];
  const picked = skill ? isSelected(skill.slug) : false;
  const listCount = activeList.length;
  const currentIndex = skill ? activeList.indexOf(skill.slug) : -1;
  const isFirst = currentIndex <= 0;
  const isLast = currentIndex < 0 || currentIndex >= listCount - 1;
  const singleCommand = skill
    ? workbenchInstallCommand([skill.slug], agent, { global: globalInstall })
    : "";
  const activeAgentLabel =
    WORKBENCH_AGENTS.find((item) => item.id === agent)?.label ?? "Claude Code";

  const onCopySingle = async () => {
    if (!singleCommand) return;
    if (await copy(singleCommand)) {
      toast.success(
        locale === "zh" ? `已复制：${singleCommand}` : "Install command copied",
      );
    }
  };

  return (
    <GlassDialog open={open} onOpenChange={(next) => !next && closePeek()}>
      <GlassDrawerContent
        ref={drawerRef}
        tabIndex={-1}
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          drawerRef.current?.focus();
        }}
        className="p-0 outline-none"
      >
        <GlassDialogTitle className="sr-only">
          {displayName ||
            t({ id: "quickPeek.titleFallback", message: "Skill preview" })}
        </GlassDialogTitle>
        <GlassDialogDescription className="sr-only">
          {summary}
        </GlassDialogDescription>

        {skill && (
          <>
            <div className="flex items-center justify-between gap-2 border-b border-[var(--glass-line)] px-5 py-3.5">
              <div className="flex min-w-0 items-center gap-2">
                {group && (
                  <LocaleLink
                    href={`/skills?group=${group.id}`}
                    onClick={closePeek}
                    className="clay-focus-ring inline-flex min-w-0 items-center gap-1.5 rounded-full border border-[var(--glass-line)] bg-[var(--glass-pill-bg)] px-2.5 py-1 text-xs font-medium text-muted-foreground transition-colors hover:border-[var(--glass-line-hover)] hover:text-foreground"
                  >
                    <span
                      className={cx(
                        getScenarioGroupIcon(group.id),
                        "size-3.5 shrink-0 text-link",
                      )}
                      aria-hidden="true"
                    />
                    <span className="truncate">{group.title[locale]}</span>
                  </LocaleLink>
                )}
                {listCount > 1 && currentIndex >= 0 && (
                  <span className="type-mono text-[11px] text-muted-foreground">
                    {currentIndex + 1}/{listCount}
                  </span>
                )}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                {listCount > 1 && (
                  <GlassButtonGroup
                    size="sm"
                    aria-label={t({
                      id: "quickPeek.navAria",
                      message: "Navigate skills",
                    })}
                  >
                    <GlassButtonGroupItem
                      iconOnly
                      disabled={isFirst}
                      onClick={() => handleStep(-1)}
                      aria-label={t({
                        id: "quickPeek.prev",
                        message: "Previous skill",
                      })}
                    >
                      <span
                        className="icon-[lucide--chevron-left] size-4"
                        aria-hidden="true"
                      />
                    </GlassButtonGroupItem>
                    <GlassButtonGroupSeparator />
                    <GlassButtonGroupItem
                      iconOnly
                      disabled={isLast}
                      onClick={() => handleStep(1)}
                      aria-label={t({
                        id: "quickPeek.next",
                        message: "Next skill",
                      })}
                    >
                      <span
                        className="icon-[lucide--chevron-right] size-4"
                        aria-hidden="true"
                      />
                    </GlassButtonGroupItem>
                  </GlassButtonGroup>
                )}
                <GlassDialogClose
                  aria-label={t({
                    id: "quickPeek.close",
                    message: "Close preview",
                  })}
                  className="font-mono text-[11px]"
                >
                  {locale === "zh" ? "关闭 ESC" : "Close ESC"}
                </GlassDialogClose>
              </div>
            </div>

            <div className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-5 py-5 [scrollbar-width:thin]">
              <AnimatePresence mode="wait" initial={false} custom={stepDir}>
                <m.div
                  key={skill.slug}
                  custom={stepDir}
                  variants={{
                    enter: (dir: number) => ({ opacity: 0, x: dir * 14 }),
                    center: {
                      opacity: 1,
                      x: 0,
                      transition: { duration: 0.16, ease: easings.softOut },
                    },
                    exit: (dir: number) => ({
                      opacity: 0,
                      x: dir * -14,
                      transition: { duration: 0.12, ease: easings.exit },
                    }),
                  }}
                  initial="enter"
                  animate="center"
                  exit="exit"
                  className="space-y-5"
                >
                  <div className="min-w-0">
                    <h2 className="text-[17px] leading-[1.3] font-semibold text-foreground">
                      {displayName}
                    </h2>
                    <p className="font-mono mt-0.5 text-[12px] text-muted-foreground">
                      {skill.slug}
                    </p>
                  </div>

                  <p className="text-[14px] leading-[1.65] text-foreground">
                    {summary}
                  </p>

                  <ul className="flex flex-wrap items-center gap-1.5">
                    {skill.catalog.tags.map((tag, index) => (
                      <li
                        key={tag}
                        className={
                          index === 0 ? "nk-tag" : "nk-tag nk-tag--neutral"
                        }
                      >
                        {SKILL_TAG_LABELS[tag][locale]}
                      </li>
                    ))}
                    {skill.metadata?.version && (
                      <li className="type-mono ml-1 text-[11.5px] text-muted-foreground">
                        v{skill.metadata.version}
                      </li>
                    )}
                  </ul>

                  <section aria-labelledby="quick-peek-use-cases">
                    <h3
                      id="quick-peek-use-cases"
                      className="mb-2.5 text-[12.5px] font-semibold text-muted-foreground"
                    >
                      <Trans id="quickPeek.useCases.title">
                        When to reach for it
                      </Trans>
                    </h3>
                    <ol className="grid gap-2">
                      {useCases.map((item, index) => (
                        <li
                          key={item}
                          className="rounded-[10px] border border-[var(--glass-line)] bg-[var(--glass-well-bg)] px-3 py-2.5 text-[13px] leading-[1.55] text-foreground"
                        >
                          <span className="font-mono mr-2 text-[11.5px] font-semibold text-link">
                            0{index + 1}
                          </span>
                          <span>{item}</span>
                        </li>
                      ))}
                    </ol>
                  </section>
                </m.div>
              </AnimatePresence>
            </div>

            <div className="mt-auto grid gap-3 border-t border-[var(--glass-line)] px-5 py-4">
              <div className="flex items-center justify-between text-[11.5px] text-muted-foreground">
                <span>
                  {locale === "zh"
                    ? `当前宿主：${activeAgentLabel}`
                    : `Host: ${activeAgentLabel}`}
                </span>
                <LocaleLink
                  href={`/skills/${skill.slug}`}
                  onClick={closePeek}
                  className="clay-focus-ring inline-flex items-center gap-1 rounded-[4px] font-medium text-link hover:underline"
                >
                  <Trans id="quickPeek.fullDocs">Full instructions</Trans>
                  <span
                    className="icon-[lucide--arrow-right] size-3.5"
                    aria-hidden="true"
                  />
                </LocaleLink>
              </div>

              <ScrollableCode
                className="rounded-[9px] border border-[var(--glass-line)] bg-[var(--glass-well-bg)] px-3 py-2"
                codeClassName="text-[11.5px]"
              >
                $ {singleCommand}
              </ScrollableCode>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  data-copied={copied || undefined}
                  onClick={() => void onCopySingle()}
                  className="v6-btn-primary clay-focus-ring !h-9 flex-1 !px-4"
                >
                  <IconSwap
                    swapKey={copied ? "copied" : "idle"}
                    className="size-3.5 shrink-0"
                  >
                    <span
                      className={cx(
                        "size-3.5",
                        copied ? "icon-[lucide--check]" : "icon-[lucide--copy]",
                      )}
                      aria-hidden="true"
                    />
                  </IconSwap>
                  <span>
                    {copied
                      ? locale === "zh"
                        ? "已复制命令"
                        : "Copied"
                      : locale === "zh"
                        ? "复制单条安装命令"
                        : "Copy install command"}
                  </span>
                </button>
                <button
                  type="button"
                  data-picked={picked || undefined}
                  aria-pressed={picked}
                  onClick={() => toggleSkill(skill.slug)}
                  className="v6-act-btn clay-focus-ring !h-9 !px-4 !text-[12.5px]"
                >
                  <IconSwap
                    swapKey={picked ? "picked" : "idle"}
                    className="size-3.5 shrink-0"
                  >
                    <span
                      className={cx(
                        "size-3.5",
                        picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
                      )}
                      aria-hidden="true"
                    />
                  </IconSwap>
                  <span>
                    {picked ? (
                      <Trans id="quickPeek.inBatch">In batch</Trans>
                    ) : (
                      <Trans id="quickPeek.addBatch">Add to batch</Trans>
                    )}
                  </span>
                </button>
              </div>
            </div>
          </>
        )}
      </GlassDrawerContent>
    </GlassDialog>
  );
}
