import { Plural, Trans } from "@lingui/react/macro";
import { HomeHeroInstall } from "@/components/home-hero-install";
import { HomeInstallSection } from "@/components/home-install-section";
import {
  FeaturedSkillsSection,
  SkillsLibrarySection,
} from "@/components/skills-library-section";
import { PLUGIN_TRIGGER_LABELS } from "@/config/plugins";
import type { AppLocale } from "@/i18n/config";
import { initPageLingui } from "@/i18n/initLingui";
import { LocaleLink } from "@/i18n/locale-link";
import { getAllPlugins, type PluginItem } from "@/lib/plugins";
import type { PluginCategory } from "@/lib/plugin-schema";
import { getFeaturedSkills } from "@/lib/skill-groups";
import { getAllSkills, getCatalogLayout } from "@/lib/skills";

interface HomePageProps {
  params: Promise<{ lang: string }>;
}

const HOST_NAMES = [
  "Claude Code",
  "Codex",
  "Cursor",
  "Antigravity",
  "Hermes Agent",
];

/** One 16px Lucide glyph per plugin category. */
const PLUGIN_CATEGORY_ICONS: Record<PluginCategory, string> = {
  safety: "icon-[lucide--shield-check]",
  unattended: "icon-[lucide--moon-star]",
  "reply-quality": "icon-[lucide--message-square-text]",
};

const PLUGIN_COLUMNS: Record<number, string> = {
  1: "md:grid-cols-1",
  2: "md:grid-cols-2",
  3: "md:grid-cols-3",
  4: "md:grid-cols-4",
};
const PLUGIN_STRIP_LIMIT = 4;

/** Home Plugins section: one-row header and clean 1px-bordered cards. */
function PluginsStrip({
  plugins,
  locale,
}: {
  plugins: PluginItem[];
  locale: AppLocale;
}) {
  const cards = plugins.slice(0, PLUGIN_STRIP_LIMIT);
  const pluginCount = plugins.length;
  if (cards.length === 0) return null;

  return (
    <section
      aria-labelledby="plugins-title"
      className="home-section border-t border-border"
    >
      <div className="home-section-head">
        <div>
          <h2 id="plugins-title" className="type-h3">
            <Trans id="home.plugins.title">Plugins</Trans>
            <span className="type-mono ml-2 text-[12px] text-muted-foreground">
              <Plural
                id="home.plugins.count"
                value={pluginCount}
                one="# plugin"
                other="# plugins"
              />
            </span>
          </h2>
          <p className="text-sm text-muted-foreground">
            <Trans id="home.plugins.lede">
              Install a whole bundle in Claude Code or Codex; hooks stop or flag
              risky moves for you.
            </Trans>
          </p>
        </div>
        <LocaleLink
          href="/plugins"
          className="clay-focus-ring inline-flex shrink-0 items-center gap-1 rounded-[4px] text-[13px] font-medium text-link underline-offset-4 hover:underline"
        >
          <Trans id="home.plugins.browse">Browse all</Trans>
          <span className="icon-[lucide--arrow-right] size-4" aria-hidden />
        </LocaleLink>
      </div>

      <ul
        className={`grid grid-cols-1 gap-3 ${PLUGIN_COLUMNS[cards.length] ?? "md:grid-cols-4"}`}
      >
        {cards.map((plugin) => {
          const effect = plugin.effect[locale];
          return (
            <li key={plugin.name} className="group/plugin min-w-0">
              <div className="home-plugin-card clay-focus-link-ring flex h-full min-w-0 items-center gap-3 rounded-[10px] border border-border bg-card p-3">
                <span
                  aria-hidden
                  className="home-plugin-icon grid size-8 shrink-0 place-items-center rounded-[8px] border border-border bg-muted text-muted-foreground group-has-[a:focus-visible]/plugin:text-link pointer-fine:group-hover/plugin:text-link"
                >
                  <span
                    className={`${plugin.category ? PLUGIN_CATEGORY_ICONS[plugin.category] : "icon-[lucide--blocks]"} size-4`}
                  />
                </span>
                <div className="grid min-w-0 gap-0.5">
                  <div className="flex min-w-0 items-center gap-2">
                    <LocaleLink
                      href={`/plugins/${plugin.name}`}
                      className="truncate font-mono text-[13.5px] font-semibold text-foreground outline-none after:absolute after:inset-0 after:z-[2] after:rounded-[inherit] after:content-[''] group-hover/plugin:text-link"
                    >
                      {plugin.name}
                    </LocaleLink>
                    {plugin.triggers[0] && (
                      <span className="nk-tag nk-tag--neutral shrink-0">
                        {PLUGIN_TRIGGER_LABELS[plugin.triggers[0]][locale]}
                      </span>
                    )}
                  </div>
                  <span
                    className="truncate text-[12.5px] text-muted-foreground"
                    title={effect}
                  >
                    {effect}
                  </span>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default async function HomePage({ params }: HomePageProps) {
  const locale = await initPageLingui(params);
  const skills = getAllSkills();
  const layout = getCatalogLayout();
  const plugins = getAllPlugins();
  const featuredSkills = getFeaturedSkills(skills, layout.featured).map(
    (entry) => entry.skill,
  );

  return (
    <main id="main-content" className="relative flex w-full flex-col">
      <section className="home-hero" aria-labelledby="hero-title">
        <div className="site-frame home-hero-grid">
          <div className="min-w-0">
            <h1
              id="hero-title"
              className="type-display home-hero-title text-balance [word-break:keep-all]"
            >
              <Trans id="home.hero.headline">
                Teach your coding agent how to{" "}
                <span className="text-link">finish the job.</span>
              </Trans>
            </h1>

            <p className="mt-1.5 text-[14px] text-muted-foreground">
              <Trans id="home.install.headline">One line, any agent.</Trans>
            </p>

            <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[12px] text-muted-foreground">
              <span>
                <Trans id="home.hero.hostsLabel">Works with</Trans>
              </span>
              {HOST_NAMES.map((name) => (
                <span
                  key={name}
                  className="rounded-[4px] bg-muted px-2 py-0.5 font-mono text-[11.5px] text-muted-foreground"
                >
                  {name}
                </span>
              ))}
            </div>
          </div>

          <HomeHeroInstall />
        </div>
      </section>

      <div className="site-frame home-stack">
        <SkillsLibrarySection skills={skills} layout={layout} />

        <FeaturedSkillsSection skills={skills} layout={layout} />

        <PluginsStrip plugins={plugins} locale={locale} />

        <section
          id="install"
          aria-labelledby="install-title"
          className="home-section scroll-mt-16 border-t border-border"
        >
          <div className="home-section-head">
            <div>
              <h2 id="install-title" className="type-h3">
                <Trans id="home.install.kicker">Install</Trans>
              </h2>
              <p className="text-sm text-muted-foreground">
                <Trans id="home.install.lede">
                  Every skill works in Claude Code, Codex, Cursor, Antigravity,
                  and Hermes Agent. Install one, or the whole shelf.
                </Trans>
              </p>
            </div>
          </div>
          <div className="min-w-0 rounded-[10px] border border-border bg-card p-4">
            <HomeInstallSection featuredSkills={featuredSkills} />
          </div>
        </section>
      </div>
    </main>
  );
}
