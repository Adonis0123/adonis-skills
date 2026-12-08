import { OG_SIZE, renderOgCard } from "@/lib/og-card";
import { SUPPORTED_LOCALES } from "@/i18n/config";
import { getAllSkills } from "@/lib/skills";

export const alt = "adonis-skills: searchable catalog of coding agent skills";
export const size = OG_SIZE;
export const contentType = "image/png";

export function generateStaticParams() {
  return SUPPORTED_LOCALES.map((lang) => ({ lang }));
}

export default async function Image() {
  return renderOgCard({
    title: `All ${getAllSkills().length} skills`,
    description:
      "Filter by scenario and tag, then install into Claude\u00A0Code, Codex, Cursor, Antigravity, or Hermes\u00A0Agent.",
  });
}
