import type { HostId } from "@/config/hosts";
import { siteLayoutConfig } from "@/config/site-layout";
import type { AppLocale } from "@/i18n/config";
import { skillsRepo } from "@/lib/skills";

export type SkillInstallTabId = HostId | "ask-ai";

export interface SkillInstallOptions {
  global?: boolean;
}

const { ownerDisplay } = siteLayoutConfig;
const repoName = skillsRepo.split("/")[1];

const CLAUDE_PLUGIN_COMMANDS = [
  `/plugin marketplace add ${ownerDisplay}/${repoName}`,
  `/plugin install ${repoName}@${repoName}`,
];

function cleanSlugs(slugs: readonly string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of slugs) {
    const slug = raw.trim();
    if (!slug || seen.has(slug)) continue;
    seen.add(slug);
    out.push(slug);
  }
  return out;
}

/**
 * Generates runnable install commands for 0 (whole repo), 1, or multiple skills
 * under a given host. Multiple skills use `skills` CLI v1.9+ list-arg syntax
 * (`--skill a b`).
 */
export function skillInstallCommands(
  slugs: readonly string[],
  host: HostId,
  options: SkillInstallOptions = {},
): string[] {
  const unique = cleanSlugs(slugs);
  const globalFlag = options.global ? " -g" : "";

  if (host === "claude-code") {
    return [...CLAUDE_PLUGIN_COMMANDS];
  }

  if (host === "hermes") {
    if (unique.length === 0) {
      return [`hermes skills tap add ${skillsRepo}`];
    }
    if (unique.length === 1) {
      return [`hermes skills install ${skillsRepo}/skills/${unique[0]}`];
    }
    return [
      unique
        .map((slug) => `hermes skills install ${skillsRepo}/skills/${slug}`)
        .join(" && "),
    ];
  }

  // Default: skills-cli (Codex, Cursor, Antigravity, others)
  if (unique.length === 0) {
    return [`npx skills add ${skillsRepo}${globalFlag}`];
  }
  return [
    `npx skills add ${skillsRepo} --skill ${unique.join(" ")}${globalFlag}`,
  ];
}

export type WorkbenchAgentId = "claude" | "codex" | "cursor" | "antigravity";

export interface WorkbenchAgentOption {
  id: WorkbenchAgentId;
  label: string;
  targetFlag?: string;
}

export const WORKBENCH_AGENTS: readonly WorkbenchAgentOption[] = [
  { id: "claude", label: "Claude Code" },
  { id: "codex", label: "Codex", targetFlag: "codex" },
  { id: "cursor", label: "Cursor", targetFlag: "cursor" },
  { id: "antigravity", label: "Antigravity", targetFlag: "antigravity" },
];

export const DEFAULT_WORKBENCH_AGENT: WorkbenchAgentId = "claude";

export function isWorkbenchAgentId(value: unknown): value is WorkbenchAgentId {
  return WORKBENCH_AGENTS.some((item) => item.id === value);
}

/** Single-line install command used across the v6 interactive workbench for the 4 flagship agents. */
export function workbenchInstallCommand(
  slugs: readonly string[],
  agent: WorkbenchAgentId,
  options: { global?: boolean; safetyHooks?: boolean } = {},
): string {
  const unique = cleanSlugs(slugs);
  if (options.safetyHooks && agent === "claude") {
    return `claude plugin install delete-guard worktree-guard completion-claim-check --marketplace ${ownerDisplay}/${repoName}`;
  }
  const target = WORKBENCH_AGENTS.find((item) => item.id === agent)?.targetFlag;
  const agentFlag = target ? ` -a ${target}` : "";
  const skillFlag = unique.length > 0 ? ` --skill ${unique.join(" ")}` : "";
  const globalFlag = options.global ? " -g" : "";
  return `npx skills add ${skillsRepo}${agentFlag}${skillFlag}${globalFlag}`;
}

/** Single-line copy string for row/card buttons and compact trays. */
export function skillInstallCommandLine(
  slugs: readonly string[],
  host: HostId,
  options: SkillInstallOptions = {},
): string {
  return skillInstallCommands(slugs, host, options).join(" && ");
}

/** Copy-ready prompt visitors can paste directly into their coding agent. */
export function buildSkillInstallPrompt(
  slugs: readonly string[],
  locale: AppLocale,
  options: SkillInstallOptions = {},
): string {
  const unique = cleanSlugs(slugs);
  const skillsCmd = skillInstallCommands(unique, "skills-cli", options)[0];
  const claudeCmds = skillInstallCommands(unique, "claude-code", options).join(
    " ; ",
  );
  const hermesCmd = skillInstallCommands(unique, "hermes", options)[0];

  if (locale === "zh") {
    const scope =
      unique.length === 0
        ? `安装 ${skillsRepo} 的全部技能`
        : unique.length === 1
          ? `安装 ${skillsRepo} 的 \`${unique[0]}\` 技能`
          : `安装 ${skillsRepo} 的 ${unique.length} 个技能（${unique.join("、")}）`;
    return [
      `${scope}。`,
      "只执行与你当前宿主匹配的那一条命令：",
      `- Codex / Cursor / Antigravity：${skillsCmd}`,
      `- Claude Code：${claudeCmds}`,
      `- Hermes Agent：${hermesCmd}`,
      "执行后确认已安装的路径即可。",
    ].join("\n");
  }

  const scope =
    unique.length === 0
      ? `Install all skills from ${skillsRepo}`
      : unique.length === 1
        ? `Install the \`${unique[0]}\` skill from ${skillsRepo}`
        : `Install ${unique.length} skills from ${skillsRepo} (${unique.join(", ")})`;

  return [
    `${scope}.`,
    "Run only the command matching your host:",
    `- Codex / Cursor / Antigravity: ${skillsCmd}`,
    `- Claude Code: ${claudeCmds}`,
    `- Hermes Agent: ${hermesCmd}`,
    "Verify the installed path once finished.",
  ].join("\n");
}
