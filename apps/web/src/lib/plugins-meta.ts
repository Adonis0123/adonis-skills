import { siteLayoutConfig } from "@/config/site-layout";
import type { PluginMarketplace } from "@/lib/plugin-install";
import { skillsRepo } from "@/lib/skills";

const repoName = skillsRepo.split("/")[1];

/** Client-safe marketplace descriptor shared by server plugin loaders and client palettes. */
export const pluginMarketplace: PluginMarketplace = {
  source: `${siteLayoutConfig.ownerDisplay}/${repoName}`,
  name: repoName,
};
