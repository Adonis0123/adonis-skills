import { OG_SIZE, renderOgCard } from "@/lib/og-card";
import { SUPPORTED_LOCALES } from "@/i18n/config";

export const alt = "adonis-skills: hook plugins for Claude Code and Codex";
export const size = OG_SIZE;
export const contentType = "image/png";

export function generateStaticParams() {
  return SUPPORTED_LOCALES.map((lang) => ({ lang }));
}

export default async function Image() {
  return renderOgCard({
    title: "Hook plugins",
    description:
      "PreToolUse and Stop hooks for Claude Code and Codex. Select a bundle and copy one install command.",
  });
}
