import type { SiteBrand as SiteBrandConfig } from "@/config/site-layout";
import { cx } from "@/components/ui/utils";
import { LocaleLink } from "@/i18n/locale-link";

export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className={cx(
        "size-6 shrink-0 rounded-[6px] bg-primary-hover text-primary-foreground",
        className,
      )}
    >
      <path
        d="M5.75 7.75L10.25 12L5.75 16.25"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.25"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect
        x="13.25"
        y="6.625"
        width="5.75"
        height="5.75"
        rx="1.4"
        fill="currentColor"
      />
      <rect
        x="12.75"
        y="15.125"
        width="6.25"
        height="2.25"
        rx="1.125"
        fill="currentColor"
      />
    </svg>
  );
}

function BrandWordmark({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  const dash = name.indexOf("-");
  const head = dash >= 0 ? name.slice(0, dash) : name;
  const tail = dash >= 0 ? name.slice(dash) : "";
  return (
    <span
      className={cx(
        "inline-flex items-baseline gap-0 leading-none tracking-[-0.02em] whitespace-nowrap",
        className,
      )}
    >
      <span className="font-semibold text-foreground">{head}</span>
      {tail ? (
        <span className="font-medium text-muted-foreground">{tail}</span>
      ) : null}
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
  brand,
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
      <BrandMark />

      {isHeader ? (
        <span className="min-w-0">
          <BrandWordmark name={brand.name} className="block text-[15px]" />
          {subtitle ? (
            <span className="kicker mt-0.5 block text-muted-foreground">
              {subtitle}
            </span>
          ) : null}
        </span>
      ) : (
        <BrandWordmark name={brand.name} className="text-[15px]" />
      )}
    </LocaleLink>
  );
}
