import Link from "next/link";
import { Trans } from "@lingui/react/macro";
import { siteLayoutConfig } from "@/config/site-layout";
import { SiteBrand } from "@/components/layout/site-brand";
import { LocaleLink } from "@/i18n/locale-link";

const linkClass =
  "clay-focus-ring inline-flex items-center gap-1 rounded-[4px] text-[13px] text-muted-foreground transition-colors hover:text-foreground";

export function SiteFooter() {
  const { brand, repoUrl } = siteLayoutConfig;
  const year = new Date().getFullYear();
  const brandName = brand.name;
  const owner = siteLayoutConfig.ownerDisplay;
  const ownerUrl = `https://github.com/${owner}`;

  return (
    <footer className="site-footer-plate safe-area-bottom">
      <div className="site-frame flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-4 text-[12.5px] text-muted-foreground">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <SiteBrand variant="footer" brand={brand} />
          <span aria-hidden className="text-muted-foreground">
            ·
          </span>
          <p>
            <Trans id="siteFooter.copyright">
              © {year} {brandName}
            </Trans>
          </p>
          <span aria-hidden className="hidden text-muted-foreground sm:inline">
            ·
          </span>
          <p className="hidden sm:block">
            <Trans id="siteFooter.brand.blurb">
              Everyday SKILL.md workflows and safety hooks, kept in the open as
              I use them.
            </Trans>
          </p>
        </div>

        <nav
          aria-label="Footer"
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
        >
          <LocaleLink href="/skills" className={linkClass}>
            <Trans id="siteFooter.link.allSkills">All skills</Trans>
          </LocaleLink>
          <LocaleLink href="/plugins" className={linkClass}>
            <Trans id="siteFooter.link.plugins">Hook plugins</Trans>
          </LocaleLink>
          <Link
            href={repoUrl}
            target="_blank"
            rel="noopener noreferrer"
            className={linkClass}
          >
            <Trans id="siteFooter.link.githubRepository">
              GitHub repository
            </Trans>
            <span
              className="icon-[lucide--arrow-up-right] size-3.5"
              aria-hidden
            />
          </Link>
          <span className="flex items-center gap-1.5">
            <span>Adonis</span>
            <Link
              href={ownerUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="clay-focus-ring rounded-[4px] font-mono text-link underline-offset-2 hover:underline"
            >
              @{owner}
            </Link>
          </span>
        </nav>
      </div>
    </footer>
  );
}
