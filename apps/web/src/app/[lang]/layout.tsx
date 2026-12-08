import "@fontsource-variable/noto-sans-sc/wght.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "@fontsource/ibm-plex-mono/latin-600.css";
import "@/styles/globals.css";
import "@/styles/custom.css";
import "@/styles/effects-hover.css";
import "@/styles/effects-rows.css";
import "@/styles/effects-copy.css";
import "@/styles/effects-plugins.css";
import "@/styles/effects-layout.css";
import "@/styles/effects-detail.css";
import type { Metadata } from "next";
import { PointerEffects } from "@/components/motion/pointer-effects";
import { SiteShell } from "@/components/layout/site-shell";
import { CatalogWorkbenchProvider } from "@/components/providers/catalog-workbench-provider";
import { MotionProvider } from "@/components/providers/motion-provider";
import { ThemeProvider } from "@/components/providers/theme-provider";
import { getAllMessages } from "@/i18n/appRouterI18n";
import { type AppLocale, SUPPORTED_LOCALES } from "@/i18n/config";
import { initLingui, resolveAppLocale } from "@/i18n/initLingui";
import { LinguiClientProvider } from "@/i18n/provider";
import { siteUrl } from "@/config/site-layout";
import { getAllPlugins } from "@/lib/plugins";
import { localeAlternates } from "@/lib/seo";
import { getAllSkills, getCatalogLayout } from "@/lib/skills";

type LangLayoutProps = Readonly<{
  children: React.ReactNode;
  params: Promise<{ lang: string }>;
}>;

type LangMetadataProps = Readonly<{
  params: Promise<{ lang: string }>;
}>;

export function generateStaticParams(): Array<{ lang: AppLocale }> {
  return SUPPORTED_LOCALES.map((lang) => ({ lang }));
}

export async function generateMetadata({
  params,
}: LangMetadataProps): Promise<Metadata> {
  const { lang } = await params;
  const locale = resolveAppLocale(lang);
  const i18n = initLingui(locale);

  const description = i18n._({
    id: "layout.meta.description",
    message:
      "Skills and hook plugins I use with Claude Code, Codex, Cursor, Antigravity, and Hermes Agent—for task dispatch, code review, Git, and MCP.",
  });

  return {
    metadataBase: new URL(siteUrl),
    title: {
      default: i18n._({
        id: "layout.meta.title.default",
        message: "adonis-skills",
      }),
      template: i18n._({
        id: "layout.meta.title.template",
        message: "%s | adonis-skills",
      }),
    },
    description,
    alternates: localeAlternates("/", locale),
    openGraph: {
      type: "website",
      siteName: "adonis-skills",
      locale: locale === "zh" ? "zh_CN" : "en_US",
      description,
    },
    twitter: { card: "summary_large_image" },
  };
}

export default async function LangLayout({
  children,
  params,
}: LangLayoutProps): Promise<React.ReactElement> {
  const { lang } = await params;
  const locale = resolveAppLocale(lang);

  initLingui(locale);
  const messages = getAllMessages(locale);
  const skills = getAllSkills();
  const layout = getCatalogLayout();
  const plugins = getAllPlugins().map(
    ({ name, category, hosts, triggers, effect, scenario }) => ({
      name,
      category,
      hosts,
      triggers,
      effect,
      scenario,
    }),
  );

  // This is the root layout: <html lang> must follow the [lang] segment.
  return (
    <html lang={locale} suppressHydrationWarning>
      <body className="antialiased">
        <MotionProvider>
          <PointerEffects />
          <ThemeProvider>
            <LinguiClientProvider
              initialLocale={locale}
              initialMessages={messages}
            >
              <CatalogWorkbenchProvider
                skills={skills}
                layout={layout}
                plugins={plugins}
              >
                <SiteShell>{children}</SiteShell>
              </CatalogWorkbenchProvider>
            </LinguiClientProvider>
          </ThemeProvider>
        </MotionProvider>
      </body>
    </html>
  );
}
