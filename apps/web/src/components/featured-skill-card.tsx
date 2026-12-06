"use client";

import { useLingui } from "@lingui/react/macro";
import {
  CopyCommandBox,
  CopyInstallCommandButton,
} from "@/components/copy-install-command";
import { useCatalogWorkbench } from "@/components/providers/catalog-workbench-provider";
import { cx } from "@/components/ui/utils";
import { resolveLocaleValue } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import type { FeaturedSkillView } from "@/lib/skill-groups";
import { skillInstallCommandLine } from "@/lib/skill-install";

interface FeaturedSkillCardProps {
  view: FeaturedSkillView;
  index: number;
}

/** Clean precision featured card with number index, teal tag badge, 2 bullet points, and inline copy box. */
export function FeaturedSkillCard({ view, index }: FeaturedSkillCardProps) {
  const { t, i18n } = useLingui();
  const locale = resolveLocaleValue(i18n.locale);
  const { host, globalInstall } = useCatalogWorkbench();
  const { entry, skill } = view;
  const displayName = skill.catalog.displayName[locale];
  const summary =
    locale === "zh" ? skill.catalog.summary_zh : skill.catalog.summary;
  const command = skillInstallCommandLine([skill.slug], host, {
    global: globalInstall,
  });
  const number = String(index + 1).padStart(2, "0");

  return (
    <div className="fx-host h-full min-w-0">
      <article
        className={cx(
          "featured-card h-full clay-focus-link-ring",
          index === 0 && "featured-card--lead",
        )}
      >
        <div className="mb-3 flex items-center justify-between gap-2">
          <span className="featured-number">
            {t({
              id: "featured.card.number",
              message: `${number} / Featured`,
            })}
          </span>
          <span className="nk-tag">
            <span className="icon-[lucide--sparkles] size-3" aria-hidden />
            {entry.badge[locale]}
          </span>
        </div>

        <h3 className="type-h3 static">
          <LocaleLink
            href={`/skills/${skill.slug}`}
            className="outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-['']"
          >
            {displayName}
          </LocaleLink>
        </h3>
        <p className="type-mono mt-0.5 truncate text-[12px] text-muted-foreground">
          {skill.slug}
        </p>

        <p className="mt-2.5 text-[13.5px] leading-[1.55] text-muted-foreground">
          {summary}
        </p>

        <ul className="mt-3 mb-4 grid gap-1.5 text-[13px] leading-[1.5] text-muted-foreground">
          {entry.highlights.map((highlight) => (
            <li key={highlight.en} className="flex items-start gap-2">
              <span
                className="icon-[lucide--check] mt-0.5 size-3.5 shrink-0 text-link"
                aria-hidden
              />
              <span>{highlight[locale]}</span>
            </li>
          ))}
        </ul>

        <CopyCommandBox className="command-box type-mono relative z-[3] mt-auto">
          <code title={command} className="flex items-baseline">
            <span className="sr-only">{command}</span>
            <span className="shrink-0 text-link" aria-hidden>
              ${"\u00a0"}
            </span>
            {host === "skills-cli" ? (
              <>
                <span
                  className="min-w-0 truncate text-muted-foreground"
                  aria-hidden
                >
                  {command.slice(
                    0,
                    Math.max(0, command.lastIndexOf(skill.slug)),
                  )}
                </span>
                <span className="shrink-0 text-foreground" aria-hidden>
                  {command.slice(Math.max(0, command.lastIndexOf(skill.slug)))}
                </span>
              </>
            ) : (
              <span className="min-w-0 truncate text-foreground" aria-hidden>
                {command}
              </span>
            )}
          </code>
          <CopyInstallCommandButton
            variant="solid"
            iconOnlyOnMobile
            command={command}
            copyTarget
            label={t({
              id: "featured.card.copy.aria",
              message: `Copy install command for ${displayName}`,
            })}
          />
        </CopyCommandBox>
      </article>
    </div>
  );
}
