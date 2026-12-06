import type { SiteBrand as SiteBrandConfig } from "@/config/site-layout";
import { cx } from "@/components/ui/utils";
import { LocaleLink } from "@/i18n/locale-link";

function BrandWordmark({ className }: { className?: string }) {
  return (
    <span
      className={cx(
        "leading-none font-semibold tracking-[-0.015em] text-foreground whitespace-nowrap",
        className,
      )}
    >
      Nika <span className="text-link">Skills</span>
    </span>
  );
}

export interface SiteBrandProps {
  brand: SiteBrandConfig;
  variant: "header" | "footer";
  subtitle?: React.ReactNode;
  priority?: boolean;
  className?: string;
}

export function SiteBrand({
  brand: _brand,
  variant,
  subtitle,
  className,
}: SiteBrandProps) {
  const isHeader = variant === "header";

  return (
    <LocaleLink
      href="/"
      className={cx(
        "group clay-focus-ring inline-flex items-center gap-2 rounded-[6px] transition-opacity hover:opacity-90",
        className,
      )}
    >
      <span
        aria-hidden
        className="inline-grid size-6 shrink-0 place-items-center rounded-[6px] bg-primary-hover font-mono text-[11px] leading-none font-semibold text-primary-foreground"
      >
        NS
      </span>

      {isHeader ? (
        <span className="min-w-0">
          <BrandWordmark className="block text-[15px]" />
          {subtitle ? (
            <span className="kicker mt-0.5 block text-muted-foreground">
              {subtitle}
            </span>
          ) : null}
        </span>
      ) : (
        <BrandWordmark className="text-[15px]" />
      )}
    </LocaleLink>
  );
}
