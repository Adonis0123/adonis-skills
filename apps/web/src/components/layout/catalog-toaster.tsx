"use client";

import { useLingui } from "@lingui/react/macro";
import { OpticalToaster } from "@/components/ui/toast";

export function CatalogToaster() {
  const { t } = useLingui();

  return (
    <OpticalToaster
      aria-label={t({
        id: "toaster.ariaLabel",
        message: "Notifications",
      })}
    />
  );
}
