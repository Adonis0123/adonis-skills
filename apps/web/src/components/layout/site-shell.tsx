import { CommandPalette } from "@/components/command-palette";
import { AmbientStage } from "@/components/layout/ambient-stage";
import { CatalogToaster } from "@/components/layout/catalog-toaster";
import { SmoothScrollProvider } from "@/components/motion/smooth-scroll";
import { SkillInstallTray } from "@/components/skill-install-tray";
import { SkillQuickPeek } from "@/components/skill-quick-peek";
import { SiteFooter } from "./site-footer";
import { SiteHeader } from "./site-header";
import { TrayBottomPad } from "./tray-bottom-pad";

interface SiteShellProps {
  children: React.ReactNode;
}

export function SiteShell({ children }: SiteShellProps) {
  return (
    <div className="site-shell">
      <AmbientStage />
      {/* Same-page #hash links (hero CTA, scenario chips, header nav) scroll smoothly. */}
      <SmoothScrollProvider />
      <div className="relative z-10 flex min-h-screen flex-col">
        <SiteHeader />
        <div id="site-content" className="flex-1">
          {children}
        </div>
        <SiteFooter />
        <TrayBottomPad />
      </div>
      <CommandPalette />
      <SkillQuickPeek />
      <SkillInstallTray />
      <CatalogToaster />
    </div>
  );
}
