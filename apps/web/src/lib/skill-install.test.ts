import { describe, expect, it } from "vitest";
import {
  buildSkillInstallPrompt,
  skillInstallCommandLine,
  skillInstallCommands,
} from "./skill-install";

describe("skillInstallCommands", () => {
  it("builds collection install commands when no slugs are given", () => {
    expect(skillInstallCommands([], "skills-cli")).toEqual([
      "npx skills add adonis0123/adonis-skills",
    ]);
    expect(skillInstallCommands([], "skills-cli", { global: true })).toEqual([
      "npx skills add adonis0123/adonis-skills -g",
    ]);
    expect(skillInstallCommands([], "claude-code")).toEqual([
      "/plugin marketplace add Adonis0123/adonis-skills",
      "/plugin install adonis-skills@adonis-skills",
    ]);
    expect(skillInstallCommands([], "hermes")).toEqual([
      "hermes skills tap add adonis0123/adonis-skills",
    ]);
  });

  it("builds single-skill commands across all hosts", () => {
    expect(skillInstallCommands(["commit-push"], "skills-cli")).toEqual([
      "npx skills add adonis0123/adonis-skills --skill commit-push",
    ]);
    expect(
      skillInstallCommands(["commit-push"], "skills-cli", { global: true }),
    ).toEqual([
      "npx skills add adonis0123/adonis-skills --skill commit-push -g",
    ]);
    expect(skillInstallCommands(["commit-push"], "hermes")).toEqual([
      "hermes skills install adonis0123/adonis-skills/skills/commit-push",
    ]);
  });

  it("deduplicates and combines multiple skills cleanly", () => {
    expect(
      skillInstallCommands(
        ["commit-push", "grilling", "commit-push"],
        "skills-cli",
      ),
    ).toEqual([
      "npx skills add adonis0123/adonis-skills --skill commit-push grilling",
    ]);
    expect(
      skillInstallCommands(["commit-push", "grilling"], "skills-cli", {
        global: true,
      }),
    ).toEqual([
      "npx skills add adonis0123/adonis-skills --skill commit-push grilling -g",
    ]);
    expect(skillInstallCommands(["commit-push", "grilling"], "hermes")).toEqual(
      [
        "hermes skills install adonis0123/adonis-skills/skills/commit-push && hermes skills install adonis0123/adonis-skills/skills/grilling",
      ],
    );
  });

  it("formats single-line copy text", () => {
    expect(skillInstallCommandLine(["commit-push"], "claude-code")).toBe(
      "/plugin marketplace add Adonis0123/adonis-skills && /plugin install adonis-skills@adonis-skills",
    );
  });
});

describe("buildSkillInstallPrompt", () => {
  it("builds bilingual prompts without em-dashes", () => {
    const zh = buildSkillInstallPrompt(["agent-dispatch"], "zh", {
      global: true,
    });
    expect(zh).toContain("`agent-dispatch`");
    expect(zh).toContain("-g");
    expect(zh).not.toContain("—");

    const en = buildSkillInstallPrompt(["agent-dispatch", "grilling"], "en");
    expect(en).toContain("2 skills");
    expect(en).toContain("--skill agent-dispatch grilling");
    expect(en).not.toContain("—");
  });
});
