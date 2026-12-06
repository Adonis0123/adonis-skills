import { readFile } from "node:fs/promises";
import path from "node:path";
import { ImageResponse } from "next/og";
import { siteUrl } from "@/config/site-layout";
import designSystem from "@/styles/brand/design-system.json";
import { resolveLightRoleHex } from "@/lib/og-palette";

export const OG_SIZE = { width: 1200, height: 630 };

// Same precision light-mode roles as the page: cool Slate background, deep
// ink foreground, teal accent (hover stop passes >= 4.5:1 on white), and 1px hairline border.
const palette = {
  background: resolveLightRoleHex(designSystem, "background"),
  card: resolveLightRoleHex(designSystem, "card"),
  foreground: resolveLightRoleHex(designSystem, "foreground"),
  mutedForeground: resolveLightRoleHex(designSystem, "muted-foreground"),
  primaryFill: resolveLightRoleHex(designSystem, "primary-hover"),
  primaryForeground: resolveLightRoleHex(designSystem, "primary-foreground"),
  link: resolveLightRoleHex(designSystem, "link"),
  line: resolveLightRoleHex(designSystem, "border"),
};

// Paths are relative to apps/web, the working directory for `next build`.
async function loadAssets() {
  const [fontRegular, fontSemibold] = await Promise.all([
    readFile(
      path.join(
        process.cwd(),
        "node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff",
      ),
    ),
    readFile(
      path.join(
        process.cwd(),
        "node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-600-normal.woff",
      ),
    ),
  ]);
  return {
    fonts: [
      {
        name: "IBM Plex Mono",
        data: fontRegular,
        weight: 400 as const,
        style: "normal" as const,
      },
      {
        name: "IBM Plex Mono",
        data: fontSemibold,
        weight: 600 as const,
        style: "normal" as const,
      },
    ],
  };
}

interface OgCardProps {
  title: string;
  description: string;
}

/** Precision developer Open Graph card. English only: CJK fonts would bloat every image route. */
export async function renderOgCard({
  title,
  description,
}: OgCardProps): Promise<ImageResponse> {
  const { fonts } = await loadAssets();
  const host = new URL(siteUrl).host;

  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: "56px 64px",
        background: palette.background,
        color: palette.foreground,
        fontFamily: "IBM Plex Mono",
        fontWeight: 600,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 10,
            background: palette.primaryFill,
            color: palette.primaryForeground,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 22,
            fontWeight: 600,
          }}
        >
          NS
        </div>
        <div
          style={{
            display: "flex",
            fontSize: 32,
            fontWeight: 600,
            letterSpacing: "-0.02em",
          }}
        >
          <span>Nika&nbsp;</span>
          <span style={{ color: palette.link }}>Skills</span>
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        <div
          style={{
            fontSize: title.length > 28 ? 58 : 72,
            lineHeight: 1.12,
            fontWeight: 600,
            letterSpacing: "-0.02em",
            textWrap: "balance",
          }}
        >
          {title}
        </div>
        <div
          style={{
            fontSize: 28,
            lineHeight: 1.4,
            fontWeight: 400,
            color: palette.mutedForeground,
            maxWidth: 1000,
          }}
        >
          {description}
        </div>
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          borderTop: `1px solid ${palette.line}`,
          paddingTop: 24,
          fontSize: 22,
          fontWeight: 400,
          color: palette.mutedForeground,
        }}
      >
        <span>Precision Agent Skills Catalog</span>
        <span>{host}</span>
      </div>
    </div>,
    {
      ...OG_SIZE,
      fonts,
    },
  );
}
