import type { Metadata } from "next";
import { Trans } from "@lingui/react/macro";
import { notFound } from "next/navigation";
import { HostInstallTabs } from "@/components/host-install-tabs";
import { RelatedSkills } from "@/components/related-skills";
import {
  ReadingProgressBar,
  SkillDetailBatchButton,
} from "@/components/skill-detail-actions";
import { SkillShowcase } from "@/components/skill-showcase";
import { MobileTocNav, TocNav, type TocEntry } from "@/components/toc-nav";
import { getScenarioGroupIcon } from "@/config/group-icons";
import { SKILL_TAG_LABELS } from "@/config/skill-tags";
import { SUPPORTED_LOCALES } from "@/i18n/config";
import { initLingui, initPageLingui } from "@/i18n/initLingui";
import { LocaleLink } from "@/i18n/locale-link";
import { localeAlternates } from "@/lib/seo";
import { renderSectionContent, withHeadingIds } from "@/lib/skill-markdown";
import {
  getAllSkills,
  getCatalogGroup,
  getFeaturedEntry,
  getSkillBySlug,
  getSkillDetailBySlug,
  getSkillSourceUrl,
} from "@/lib/skills";

interface SkillPageProps {
  params: Promise<{ lang: string; slug: string }>;
}

export async function generateStaticParams() {
  const skills = getAllSkills();
  return SUPPORTED_LOCALES.flatMap((lang) =>
    skills.map((skill) => ({ lang, slug: skill.slug })),
  );
}

export async function generateMetadata({
  params,
}: SkillPageProps): Promise<Metadata> {
  const locale = await initPageLingui(params);
  const i18n = initLingui(locale);
  const { slug } = await params;
  const skill = getSkillBySlug(slug);

  if (!skill)
    return {
      title: i18n._({
        id: "skillDetail.meta.notFoundTitle",
        message: "Skill not found",
      }),
    };

  const description =
    locale === "zh" ? skill.catalog.summary_zh : skill.catalog.summary;
  const title = `${skill.catalog.displayName[locale]} (${skill.slug})`;
  return {
    title,
    description,
    alternates: localeAlternates(`/skills/${skill.slug}`, locale),
    openGraph: { type: "article", title, description },
  };
}

function formatUpdatedAt(isoDate: string, locale: string): string {
  try {
    return new Intl.DateTimeFormat(locale, {
      year: "numeric",
      month: "short",
      day: "numeric",
    }).format(new Date(isoDate));
  } catch {
    return isoDate;
  }
}

export default async function SkillDetailPage({ params }: SkillPageProps) {
  const locale = await initPageLingui(params);
  const { lang, slug } = await params;
  const skill = getSkillBySlug(slug);
  const skillDetail = getSkillDetailBySlug(slug);

  if (!skill) notFound();

  const { catalog } = skill;
  const summary = locale === "zh" ? catalog.summary_zh : catalog.summary;
  const useCases = locale === "zh" ? catalog.use_cases_zh : catalog.use_cases;
  const sourceUrl = getSkillSourceUrl(skill.slug);
  const showcase = skillDetail?.showcase;
  const sections = withHeadingIds(skillDetail?.sections ?? [], [
    "use-cases",
    "install",
  ]);
  const i18n = initLingui(locale);
  const toc: TocEntry[] = [
    {
      id: "use-cases",
      label: i18n._({
        id: "skillDetail.useCases.title",
        message: "When to reach for it",
      }),
      level: 2,
    },
    ...sections
      .filter(
        (section) => section.id && section.heading && (section.level ?? 1) <= 3,
      )
      .map((section) => ({
        id: section.id as string,
        label: section.heading as string,
        level: Math.max(2, section.level ?? 2),
      })),
  ];

  const displayName = catalog.displayName[locale];
  const group = getCatalogGroup(catalog.group);
  const featured = getFeaturedEntry(skill.slug);
  const relatedSkills = group
    ? getAllSkills()
        .filter(
          (item) => item.catalog.group === group.id && item.slug !== skill.slug,
        )
        .slice(0, 4)
    : [];

  return (
    <main
      id="main-content"
      className="site-page-shell site-frame site-frame--detail w-full"
    >
      <ReadingProgressBar />
      <div className="mb-2.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
        <LocaleLink
          href="/skills"
          className="clay-focus-ring inline-flex items-center gap-1 rounded-[4px] px-1 py-0.5 font-medium text-muted-foreground transition-colors hover:text-foreground"
        >
          <span className="icon-[lucide--arrow-left] size-3.5" aria-hidden />
          <Trans id="skillDetail.cta.back">All skills</Trans>
        </LocaleLink>
        {group && (
          <>
            <span className="text-muted-foreground" aria-hidden>
              /
            </span>
            <LocaleLink
              href={`/skills?group=${group.id}`}
              className="clay-focus-ring inline-flex min-w-0 items-center gap-1.5 rounded-[4px] px-1 py-0.5 text-[13px] text-muted-foreground transition-colors hover:text-link"
            >
              <span
                className={`${getScenarioGroupIcon(group.id)} size-3.5 shrink-0`}
                aria-hidden
              />
              <span className="truncate">{group.title[locale]}</span>
            </LocaleLink>
          </>
        )}
      </div>

      {/*
        Desktop: crisp 65-75ch reading column on the left + 300px sticky install & TOC rail on the right.
        No outer cards wrapping Markdown or inner code blocks (zero box-in-box).
      */}
      <div className="grid min-w-0 gap-y-5 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start lg:gap-x-8 xl:gap-x-10">
        <header className="detail-enter min-w-0 lg:col-start-1 lg:row-start-1">
          <div className="min-w-0">
            <h1 className="type-display [word-break:keep-all] text-balance">
              {displayName}
            </h1>
            <p className="type-mono mt-1 text-muted-foreground">{skill.slug}</p>
          </div>

          <p className="type-lede mt-3 max-w-[68ch] text-muted-foreground">
            {summary}
          </p>

          <div className="mt-4 flex flex-col gap-3">
            {(featured || catalog.tags.length > 0) && (
              <ul className="flex flex-wrap gap-1.5">
                {featured && (
                  <li className="nk-tag">
                    <span
                      className="icon-[lucide--sparkles] size-3"
                      aria-hidden
                    />
                    {featured.badge[locale]}
                  </li>
                )}
                {catalog.tags.map((tag) => (
                  <li key={tag}>
                    <LocaleLink
                      href={`/skills?tag=${tag}`}
                      className="clay-focus-ring nk-tag nk-tag--neutral transition-colors hover:bg-accent hover:text-accent-foreground"
                    >
                      {SKILL_TAG_LABELS[tag][locale]}
                    </LocaleLink>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[13px] text-muted-foreground">
              {skill.metadata?.version && (
                <span>
                  <Trans id="skillDetail.version">
                    Version {skill.metadata.version}
                  </Trans>
                </span>
              )}
              {skill.metadata?.version && skill.updatedAt && (
                <span aria-hidden className="text-border-strong">
                  ·
                </span>
              )}
              {skill.updatedAt && (
                <span>
                  <Trans id="skillDetail.updatedAt">
                    Updated{" "}
                    <time dateTime={skill.updatedAt}>
                      {formatUpdatedAt(skill.updatedAt, lang)}
                    </time>
                  </Trans>
                </span>
              )}
              {(skill.metadata?.version || skill.updatedAt) && (
                <span aria-hidden className="text-border-strong">
                  ·
                </span>
              )}
              <a
                href={sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="clay-focus-ring inline-flex items-center gap-1 rounded-[4px] font-medium text-link underline-offset-4 hover:underline"
              >
                <Trans id="skillDetail.source">View source on GitHub</Trans>
                <span
                  className="icon-[lucide--arrow-up-right] size-3.5"
                  aria-hidden
                />
              </a>
            </div>
          </div>
        </header>

        <aside
          aria-labelledby="install"
          className="detail-enter min-w-0 [--detail-enter-delay:40ms] lg:sticky lg:top-[72px] lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start"
        >
          <div className="flex flex-col gap-3 lg:max-h-[calc(100dvh-88px)] lg:overflow-hidden">
            <section className="detail-install shrink-0 rounded-[20px] border border-border bg-card p-5 [box-shadow:var(--glass-panel-shadow)]">
              <h2 id="install" className="type-h3 mb-3 scroll-mt-20">
                <Trans id="skillDetail.install.title">Install</Trans>
              </h2>
              <HostInstallTabs slug={skill.slug} wrap />
              <SkillDetailBatchButton slug={skill.slug} />
            </section>
            {toc.length > 1 && (
              <TocNav
                title={<Trans id="skillDetail.toc.title">On this page</Trans>}
                backToTopLabel={
                  <Trans id="skillDetail.toc.backToTop">Back to top</Trans>
                }
                entries={toc}
                className="min-h-0 flex-1"
              />
            )}
          </div>
        </aside>

        <div className="detail-enter grid min-w-0 w-full grid-cols-[minmax(0,1fr)] content-start gap-6 [--detail-enter-delay:80ms] lg:col-start-1 lg:row-start-2">
          {toc.length > 1 && (
            <MobileTocNav
              title={<Trans id="skillDetail.toc.title">On this page</Trans>}
              entries={toc}
            />
          )}

          <section
            aria-labelledby="use-cases"
            className="border-t border-border pt-5"
          >
            <h2 id="use-cases" className="type-h3 mb-3 scroll-mt-20">
              <Trans id="skillDetail.useCases.title">
                When to reach for it
              </Trans>
            </h2>
            <ul className="space-y-2">
              {useCases.map((useCase) => (
                <li
                  key={useCase}
                  className="flex gap-2.5 text-[14px] leading-6 text-foreground"
                >
                  <span
                    className="icon-[lucide--check] mt-1 size-4 shrink-0 text-link"
                    aria-hidden
                  />
                  <span>{useCase}</span>
                </li>
              ))}
            </ul>
          </section>

          {showcase && <SkillShowcase showcase={showcase} />}

          {sections.length > 0 && (
            <section className="min-w-0 scroll-mt-20 border-t border-border pt-6">
              <h2 className="type-h2 mb-4">
                <Trans id="skillDetail.docs.title">Skill instructions</Trans>
              </h2>
              <article className="min-w-0 space-y-6">
                {sections.map((section, index) => {
                  const HeadingTag = (section.level ?? 2) <= 2 ? "h3" : "h4";
                  return (
                    <section
                      key={section.id ?? index}
                      className="min-w-0 space-y-2.5"
                    >
                      {section.heading && (
                        <HeadingTag
                          id={section.id}
                          className="scroll-mt-20 text-[16px] font-semibold text-foreground md:text-[18px]"
                        >
                          {section.heading}
                        </HeadingTag>
                      )}
                      {section.raw && renderSectionContent(section.raw)}
                    </section>
                  );
                })}
              </article>
            </section>
          )}
        </div>
      </div>

      {group && relatedSkills.length > 0 && (
        <RelatedSkills group={group} skills={relatedSkills} locale={locale} />
      )}
    </main>
  );
}
