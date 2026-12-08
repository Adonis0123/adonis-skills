import { Trans } from "@lingui/react/macro";
import { RevealInView } from "@/components/motion/stagger";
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
      className="mt-6 border-t border-border pt-5"
    >
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="related-skills-title" className="type-h3">
          <Trans id="skillDetail.related.title">
            More in {group.title[locale]}
          </Trans>
        </h2>
        <LocaleLink
          href={`/skills?group=${group.id}`}
          className="clay-focus-ring inline-flex items-center gap-1 rounded-[4px] text-[13px] font-medium text-link underline-offset-4 hover:underline"
        >
          <Trans id="skillDetail.related.viewAll">View group</Trans>
          <span className="icon-[lucide--arrow-right] size-4" aria-hidden />
        </LocaleLink>
      </div>

      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {skills.slice(0, 4).map((item, index) => {
          const summary =
            locale === "zh" ? item.catalog.summary_zh : item.catalog.summary;
          return (
            <RevealInView
              key={item.slug}
              as="li"
              delay={index * 0.04}
              y={10}
              className="group min-w-0"
            >
              <div className="home-plugin-card clay-focus-link-ring flex h-full min-w-0 flex-col gap-1 rounded-[10px] border border-border bg-card p-3.5 transition-[border-color,background-color,transform] duration-150 ease-out hover:-translate-y-[1.5px] motion-reduce:transition-none motion-reduce:hover:translate-y-0">
                <LocaleLink
                  href={`/skills/${item.slug}`}
                  className="type-card-title truncate text-foreground outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-[''] group-hover:text-link"
                >
                  {item.catalog.displayName[locale]}
                </LocaleLink>
                <span className="type-mono truncate text-[12px] text-muted-foreground">
                  {item.slug}
                </span>
                <p className="mt-1 line-clamp-2 text-[12.5px] leading-[1.5] text-muted-foreground">
                  {summary}
                </p>
              </div>
            </RevealInView>
          );
        })}
      </ul>
    </section>
  );
}
