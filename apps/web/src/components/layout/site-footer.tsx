import Link from "next/link";
import { Trans } from "@lingui/react/macro";
import {
  type FooterLinkGroup,
  type FooterLinkItem,
  siteLayoutConfig,
} from "@/config/site-layout";
import { SiteBrand } from "@/components/layout/site-brand";
import { LocaleLink } from "@/i18n/locale-link";

const linkClass =
  "clay-focus-ring inline-flex items-center gap-1 rounded-[4px] text-[13px] text-muted-foreground transition-colors hover:text-foreground";

function GroupTitle({ id }: { id: FooterLinkGroup["id"] }) {
  return id === "library" ? (
    <Trans id="siteFooter.group.library">Library</Trans>
  ) : (
    <Trans id="siteFooter.group.resources">Resources</Trans>
  );
}

function LinkLabel({ id }: { id: FooterLinkItem["id"] }) {
  switch (id) {
    case "skill-library":
      return <Trans id="siteFooter.link.allSkills">All skills</Trans>;
    case "scenarios":
      return <Trans id="siteFooter.link.scenarios">Scenarios</Trans>;
    case "install":
      return <Trans id="siteFooter.link.installGuide">Install guide</Trans>;
    case "github-repository":
      return (
        <Trans id="siteFooter.link.githubRepository">GitHub repository</Trans>
      );
    case "readme":
      return <Trans id="siteFooter.link.readme">README</Trans>;
  }
}

export function SiteFooter() {
  const { brand, footerGroups } = siteLayoutConfig;
  const year = new Date().getFullYear();
  const brandName = brand.name;
  const owner = siteLayoutConfig.ownerDisplay;
  const ownerUrl = `https://github.com/${owner}`;

  return (
    <footer className="site-footer-plate safe-area-bottom">
      <div className="site-frame grid grid-cols-2 gap-6 py-6 md:grid-cols-[1.4fr_1fr_1fr]">
        <section className="col-span-2 min-w-0 md:col-span-1">
          <SiteBrand variant="footer" brand={brand} />
          <p className="mt-2 max-w-[320px] text-[13px] text-muted-foreground">
            <Trans id="siteFooter.brand.blurb">
              Handy coding practices grown from real work, kept right within
              reach.
            </Trans>
          </p>
        </section>

        {footerGroups.map((group) => (
          <section key={group.id}>
            <h2 className="kicker text-foreground">
              <GroupTitle id={group.id} />
            </h2>
            <ul className="mt-2 grid gap-1.5">
              {group.links.map((link) => (
                <li key={link.id}>
                  {link.external ? (
                    <Link
                      href={link.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={linkClass}
                    >
                      <LinkLabel id={link.id} />
                      <span
                        className="icon-[lucide--arrow-up-right] size-3.5"
                        aria-hidden
                      />
                    </Link>
                  ) : (
                    <LocaleLink href={link.href} className={linkClass}>
                      <LinkLabel id={link.id} />
                    </LocaleLink>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <div className="site-frame flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-[12.5px] text-muted-foreground">
        <p>
          <Trans id="siteFooter.copyright">
            © {year} {brandName}
          </Trans>
        </p>
        <p className="flex flex-wrap items-center gap-2">
          <span>{owner}</span>
          <Link
            href={ownerUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="clay-focus-ring rounded-[4px] font-mono text-link underline-offset-2 hover:underline"
          >
            @{owner}
          </Link>
        </p>
      </div>
    </footer>
  );
}
