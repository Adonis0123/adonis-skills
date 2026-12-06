export const SCENARIO_GROUP_ICONS: Record<string, string> = {
  delegate: "icon-[lucide--git-fork]",
  review: "icon-[lucide--scan-eye]",
  git: "icon-[lucide--git-branch]",
  tools: "icon-[lucide--plug]",
  frontend: "icon-[lucide--layout-template]",
  docs: "icon-[lucide--file-text]",
  create: "icon-[lucide--film]",
};

export function getScenarioGroupIcon(groupId: string): string {
  return SCENARIO_GROUP_ICONS[groupId] ?? "icon-[lucide--folder]";
}
