import { Trans } from "@lingui/react/macro";
import { HoverFx } from "@/components/motion/hover-fx";
import type { AppLocale } from "@/i18n/config";
import { LocaleLink } from "@/i18n/locale-link";
import type { CatalogGroup, SkillListItem } from "@/lib/skills";

interface RelatedSkillsProps {
  group: CatalogGroup;
  skills: SkillListItem[];
  locale: AppLocale;
}

/** Up to 4 sibling skills from the same scenario group at the bottom of a skill page. */
export function RelatedSkills({ group, skills, locale }: RelatedSkillsProps) {
  if (skills.length === 0) return null;

  return (
    <section
      aria-labelledby="related-skills-title"
      className="mt-8 border-t border-border pt-6"
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="related-skills-title" className="type-h3">
          <Trans id="skillDetail.related.title">
            More in {group.title[locale]}
          </Trans>
        </h2>
        <LocaleLink
          href={`/skills?group=${group.id}`}
          className="clay-focus-ring inline-flex items-center gap-1 rounded-sm text-sm font-semibold text-link underline-offset-4 hover:underline"
        >
          <Trans id="skillDetail.related.viewAll">View group</Trans>
          <span className="icon-[lucide--arrow-right] size-4" aria-hidden />
        </LocaleLink>
      </div>

      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {skills.slice(0, 4).map((item) => {
          const summary =
            locale === "zh" ? item.catalog.summary_zh : item.catalog.summary;
          return (
            <li key={item.slug} className="fx-host min-w-0">
              <div className="home-plugin-card ink-box ink-box--md fx-surface clay-focus-link-ring flex h-full min-w-0 flex-col gap-1 bg-card p-3.5">
                <HoverFx />
                <LocaleLink
                  href={`/skills/${item.slug}`}
                  className="type-card-title truncate text-foreground outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-['']"
                >
                  {item.catalog.displayName[locale]}
                </LocaleLink>
                <span className="type-mono truncate text-[11.5px] text-muted-foreground">
                  {item.slug}
                </span>
                <p className="mt-1 line-clamp-2 text-[12.5px] leading-[1.5] text-muted-foreground">
                  {summary}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
