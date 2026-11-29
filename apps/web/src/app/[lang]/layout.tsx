import "@fontsource-variable/noto-sans-sc/wght.css";
// Kalam: brush hand lettering for Latin headings, buttons and the wordmark.
import "@fontsource/kalam/latin-700.css";
// Ma Shan Zheng: brush lettering for Chinese display titles. Sliced by
// unicode-range, so a page fetches only the slices its titles use.
import "@fontsource/ma-shan-zheng/400.css";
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
import { InkFilters } from "@/components/ui/ink-filters";
import { PointerEffects } from "@/components/motion/pointer-effects";
import { SiteShell } from "@/components/layout/site-shell";
import { CatalogWorkbenchProvider } from "@/components/providers/catalog-workbench-provider";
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
      "Battle-tested coding agent skills for delegating tasks, running independent code reviews, shipping clean Git history, and wiring up MCP tools in Claude Code, Codex, Cursor, and Hermes Agent.",
  });

  return {
    metadataBase: new URL(siteUrl),
    title: {
      default: i18n._({
        id: "layout.meta.title.default",
        message: "Nika Skills",
      }),
      template: i18n._({
        id: "layout.meta.title.template",
        message: "%s | Nika Skills",
      }),
    },
    description,
    alternates: localeAlternates("/", locale),
    openGraph: {
      type: "website",
      siteName: "Nika Skills",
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
        <InkFilters />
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
      </body>
    </html>
  );
}
