import { OG_SIZE, renderOgCard } from "@/lib/og-card";
import { SUPPORTED_LOCALES } from "@/i18n/config";

export const alt = "adonis-skills: coding agent skills I use every day";
export const size = OG_SIZE;
export const contentType = "image/png";

export function generateStaticParams() {
  return SUPPORTED_LOCALES.map((lang) => ({ lang }));
}

export default async function Image() {
  return renderOgCard({
    title: "Coding agent skills I use every day",
    description:
      "Skills and hook plugins for Claude\u00A0Code, Codex, Cursor, Antigravity, and Hermes\u00A0Agent.",
  });
}
