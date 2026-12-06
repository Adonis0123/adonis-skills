"use client";

import { useEffect } from "react";
import { Trans, useLingui } from "@lingui/react/macro";
import { HostInstallTabs } from "@/components/host-install-tabs";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import {
  ClayButton,
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetOverlay,
  SheetPortal,
  SheetTitle,
} from "@/components/ui";
import { cx } from "@/components/ui/utils";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { SKILL_TAG_LABELS } from "@/config/skill-tags";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";

export function SkillQuickPeek() {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const {
    skills,
    layout,
    peekState,
    closePeek,
    stepPeek,
    isSelected,
    toggleSkill,
  } = useCatalogWorkbench();

  const skill = peekState
    ? (skills.find((item) => item.slug === peekState.slug) ?? null)
    : null;
  const open = Boolean(skill);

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
        stepPeek(-1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        stepPeek(1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, stepPeek]);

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
  const listCount = peekState?.list.length ?? 0;
  const currentIndex =
    peekState && skill ? peekState.list.indexOf(skill.slug) : -1;

  return (
    <Sheet open={open} onOpenChange={(next) => !next && closePeek()}>
      <SheetPortal>
        <SheetOverlay />
        <SheetContent
          side="right"
          className="max-w-[min(94vw,28rem)] gap-0 border-l border-border bg-popover p-0"
        >
          <SheetTitle className="sr-only">
            {displayName ||
              t({ id: "quickPeek.titleFallback", message: "Skill preview" })}
          </SheetTitle>
          <SheetDescription className="sr-only">{summary}</SheetDescription>

          {skill && (
            <>
              <div className="flex items-center justify-between gap-2 border-b border-border bg-background px-4 py-3">
                <div className="flex min-w-0 items-center gap-2">
                  {group && (
                    <LocaleLink
                      href={`/skills?group=${group.id}`}
                      onClick={closePeek}
                      className="clay-focus-ring inline-flex min-w-0 items-center gap-1.5 rounded-[6px] border border-border bg-card px-2 py-1 text-xs font-medium text-muted-foreground transition-colors hover:border-border-strong hover:text-foreground"
                    >
                      <span
                        className={cx(
                          getScenarioGroupIcon(group.id),
                          "size-3.5 shrink-0 text-link",
                        )}
                        aria-hidden
                      />
                      <span className="truncate">{group.title[locale]}</span>
                      <span
                        className="icon-[lucide--arrow-up-right] size-3 shrink-0"
                        aria-hidden
                      />
                    </LocaleLink>
                  )}
                  {listCount > 1 && currentIndex >= 0 && (
                    <span className="type-mono text-[11px] text-muted-foreground">
                      {currentIndex + 1}/{listCount}
                    </span>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  {listCount > 1 && (
                    <>
                      <button
                        type="button"
                        onClick={() => stepPeek(-1)}
                        aria-label={t({
                          id: "quickPeek.prev",
                          message: "Previous skill",
                        })}
                        className="clay-focus-ring grid size-8 place-items-center rounded-[8px] border border-border bg-card text-muted-foreground hover:border-primary hover:text-foreground"
                      >
                        <span
                          className="icon-[lucide--chevron-left] size-4"
                          aria-hidden
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() => stepPeek(1)}
                        aria-label={t({
                          id: "quickPeek.next",
                          message: "Next skill",
                        })}
                        className="clay-focus-ring grid size-8 place-items-center rounded-[8px] border border-border bg-card text-muted-foreground hover:border-primary hover:text-foreground"
                      >
                        <span
                          className="icon-[lucide--chevron-right] size-4"
                          aria-hidden
                        />
                      </button>
                    </>
                  )}
                  <SheetClose asChild>
                    <button
                      type="button"
                      aria-label={t({
                        id: "quickPeek.close",
                        message: "Close preview",
                      })}
                      className="clay-focus-ring grid size-8 place-items-center rounded-[8px] border border-border bg-card text-muted-foreground hover:border-primary hover:text-foreground"
                    >
                      <span className="icon-[lucide--x] size-4" aria-hidden />
                    </button>
                  </SheetClose>
                </div>
              </div>

              <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5 [scrollbar-width:thin]">
                <div className="flex items-start gap-3">
                  {group && (
                    <span className="grid size-9 shrink-0 place-items-center rounded-[8px] border border-border bg-muted text-link">
                      <span
                        className={cx(getScenarioGroupIcon(group.id), "size-4")}
                        aria-hidden
                      />
                    </span>
                  )}
                  <div className="min-w-0 flex-1">
                    <h2 className="type-h2">{displayName}</h2>
                    <p className="type-mono mt-0.5 text-muted-foreground">
                      {skill.slug}
                    </p>
                  </div>
                </div>

                <p className="text-[14.5px] leading-[1.65] text-foreground">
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
                    className="mb-2 text-[13px] font-semibold text-foreground"
                  >
                    <Trans id="quickPeek.useCases.title">
                      When to reach for it
                    </Trans>
                  </h3>
                  <ul className="space-y-2 border-t border-border pt-3">
                    {useCases.map((item) => (
                      <li
                        key={item}
                        className="flex gap-2 text-[13px] leading-6 text-foreground"
                      >
                        <span
                          className="icon-[lucide--check] mt-1 size-4 shrink-0 text-link"
                          aria-hidden
                        />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </section>

                <section aria-labelledby="quick-peek-install">
                  <h3
                    id="quick-peek-install"
                    className="mb-2 text-[13px] font-semibold text-foreground"
                  >
                    <Trans id="quickPeek.install.title">Install</Trans>
                  </h3>
                  <HostInstallTabs slug={skill.slug} wrap />
                </section>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-background px-5 py-3">
                <button
                  type="button"
                  aria-pressed={picked}
                  onClick={() => toggleSkill(skill.slug)}
                  className={cx(
                    "clay-focus-ring inline-flex h-8 items-center gap-1.5 rounded-[8px] border px-3 text-[13px] font-medium transition-colors",
                    picked
                      ? "border-tint-border bg-tint text-link"
                      : "border-border-strong bg-card text-foreground hover:border-border-strong hover:bg-muted",
                  )}
                >
                  <span
                    className={cx(
                      picked ? "icon-[lucide--check]" : "icon-[lucide--plus]",
                      "size-4",
                    )}
                    aria-hidden
                  />
                  {picked ? (
                    <Trans id="quickPeek.inBatch">In batch</Trans>
                  ) : (
                    <Trans id="quickPeek.addBatch">Add to batch</Trans>
                  )}
                </button>

                <ClayButton asChild variant="primary" size="sm">
                  <LocaleLink
                    href={`/skills/${skill.slug}`}
                    onClick={closePeek}
                  >
                    <Trans id="quickPeek.fullDocs">Full instructions</Trans>
                    <span
                      className="icon-[lucide--arrow-right] size-4"
                      aria-hidden
                    />
                  </LocaleLink>
                </ClayButton>
              </div>
            </>
          )}
        </SheetContent>
      </SheetPortal>
    </Sheet>
  );
}
