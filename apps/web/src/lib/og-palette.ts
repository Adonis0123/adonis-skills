// ImageResponse cannot read CSS variables, so the OG card resolves light-mode
// roles from the design-system snapshot (synced from adonis-brand) instead of
// copying hex values. Plain scale references ("{accent-N}" or "{<scale>-N}")
// and theme solid accents ("{accent-solid*}") are supported.

export interface DesignSystemSnapshot {
  scales: Record<string, { light: string[]; dark: string[] }>;
  theme: {
    scale: { light: string[]; dark: string[] };
    solid?: { light: string; dark: string };
    "solid-foreground"?: string;
    "solid-hover"?: { light: string; dark: string };
    "solid-active"?: { light: string; dark: string };
  };
  roles: { light: Record<string, string> };
}

export function resolveLightRoleHex(
  ds: DesignSystemSnapshot,
  role: string,
): string {
  const raw = ds.roles.light[role] ?? "";
  let hex: string | undefined;

  if (raw === "{accent-solid}") hex = ds.theme.solid?.light;
  else if (raw === "{accent-solid-foreground}")
    hex = ds.theme["solid-foreground"];
  else if (raw === "{accent-solid-hover}") hex = ds.theme["solid-hover"]?.light;
  else if (raw === "{accent-solid-active}")
    hex = ds.theme["solid-active"]?.light;
  else {
    const ref = /^\{([a-z]+)-(\d+)\}$/.exec(raw);
    const scale = !ref
      ? undefined
      : ref[1] === "accent"
        ? ds.theme.scale.light
        : ds.scales[ref[1]]?.light;
    hex = ref && scale ? scale[Number(ref[2]) - 1] : undefined;
  }

  if (!hex)
    throw new Error(
      `Design-system role "${role}" is not a plain scale step ("{scale-N}") in apps/web/src/styles/brand/design-system.json; point it at a scale step or resolve it in lib/og-palette.ts`,
    );
  return hex;
}
