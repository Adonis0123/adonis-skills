import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Trans } from "@lingui/react/macro";
import { SectionReveal } from "@/components/motion/section-reveal";
import { RevealInView } from "@/components/motion/stagger";
import { PluginsCatalog } from "@/components/plugins-catalog";
import {
  CC_SAFETY_NET_URL,
  PLUGIN_DOCS,
  PLUGIN_HOST_LABELS,
} from "@/config/plugins";
import { initLingui, initPageLingui } from "@/i18n/initLingui";
import { localeAlternates } from "@/lib/seo";
import type { PluginHost } from "@/lib/plugin-schema";
import { getAllPlugins, pluginMarketplace } from "@/lib/plugins";
import { getSkillInstallCommand } from "@/lib/skills";

interface PluginsPageProps {
  params: Promise<{ lang: string }>;
}

export async function generateMetadata({
  params,
}: PluginsPageProps): Promise<Metadata> {
  const locale = await initPageLingui(params);
  const i18n = initLingui(locale);
  const title = i18n._({ id: "plugins.meta.title", message: "Plugins" });
  const description = i18n._({
    id: "plugins.meta.description",
    message:
      "Hook plugins for Claude Code and Codex: block destructive deletes, avoid unattended stalls, and double-check replies before a turn ends.",
  });
  return {
    title,
    description,
    alternates: localeAlternates("/plugins", locale),
    openGraph: { type: "website", title, description },
  };
}

interface Capability {
  id: string;
  name: ReactNode;
  text: ReactNode;
  /** Only hosts whose official docs say a plugin can carry this. */
  hosts: PluginHost[];
}

const code = (text: string) => (
  <code className="rounded bg-muted px-[0.25em] py-px font-mono text-[0.92em] text-foreground">
    {text.split(/( +)/).map((part, index) =>
      part.trim() ? (
        <span key={index} className="inline-block whitespace-nowrap">
          {part}
        </span>
      ) : (
        part
      ),
    )}
  </code>
);

export default async function PluginsPage({ params }: PluginsPageProps) {
  await initPageLingui(params);
  const plugins = getAllPlugins();
  const marketplace = pluginMarketplace;
  const skillInstall = getSkillInstallCommand("<name>");
  const pluginInstall = `claude plugin install <name> --marketplace ${marketplace.source}`;
  const pluginDisable = `claude plugin disable <name>@${marketplace.name}`;

  // Host support checked against PLUGIN_DOCS on 2026-11-17. Codex docs do not mention
  // slash commands, subagents or LSP in plugins, so those cells carry no Codex mark.
  const capabilities: Capability[] = [
    {
      id: "skill",
      name: <Trans id="plugins.carry.skill.name">Skill</Trans>,
      text: (
        <Trans id="plugins.carry.skill.text">
          Instructions the agent reads and follows when a task matches.
        </Trans>
      ),
      hosts: ["claude-code", "codex"],
    },
    {
      id: "command",
      name: <Trans id="plugins.carry.command.name">Slash command</Trans>,
      text: (
        <Trans id="plugins.carry.command.text">
          A fixed workflow you start by typing {code("/name")}.
        </Trans>
      ),
      hosts: ["claude-code"],
    },
    {
      id: "agent",
      name: <Trans id="plugins.carry.agent.name">Subagent</Trans>,
      text: (
        <Trans id="plugins.carry.agent.text">
          A helper the main agent sends off to do one focused job.
        </Trans>
      ),
      hosts: ["claude-code"],
    },
    {
      id: "hook",
      name: <Trans id="plugins.carry.hook.name">Hook</Trans>,
      text: (
        <Trans id="plugins.carry.hook.text">
          A script the host runs at fixed points, such as before Bash runs or
          when a reply ends. It can allow, block or remind.
        </Trans>
      ),
      hosts: ["claude-code", "codex"],
    },
    {
      id: "mcp",
      name: <Trans id="plugins.carry.mcp.name">MCP server</Trans>,
      text: (
        <Trans id="plugins.carry.mcp.text">
          Connects the agent to outside tools or data, such as a browser or
          design files.
        </Trans>
      ),
      hosts: ["claude-code", "codex"],
    },
    {
      id: "lsp",
      name: <Trans id="plugins.carry.lsp.name">LSP server</Trans>,
      text: (
        <Trans id="plugins.carry.lsp.text">
          Gives the agent go-to-definition and type diagnostics.
        </Trans>
      ),
      hosts: ["claude-code"],
    },
  ];

  const docLinkClass =
    "clay-focus-ring rounded-sm text-link underline underline-offset-2";
  const thClass =
    "border-b border-border px-2.5 py-2 text-left align-top font-semibold md:px-3";
  const tdClass = "border-b border-border px-2.5 py-2 align-top md:px-3";

  const capabilitiesSection = (
    <section aria-labelledby="plugin-carries">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="plugin-carries" className="type-h3">
          <Trans id="plugins.carry.heading">What a plugin can carry</Trans>
        </h2>
        <p className="text-[13px] text-muted-foreground">
          <Trans id="plugins.carry.source">
            A host is marked only where its official docs say so:{" "}
            <a
              href={PLUGIN_DOCS.claudeCode}
              target="_blank"
              rel="noopener noreferrer"
              className={docLinkClass}
            >
              Claude Code plugins reference
            </a>
            ,{" "}
            <a
              href={PLUGIN_DOCS.codexPlugins}
              target="_blank"
              rel="noopener noreferrer"
              className={docLinkClass}
            >
              Codex plugins
            </a>
            ,{" "}
            <a
              href={PLUGIN_DOCS.codexHooks}
              target="_blank"
              rel="noopener noreferrer"
              className={docLinkClass}
            >
              Codex hooks
            </a>
            .
          </Trans>
        </p>
      </div>
      <ul className="mt-3 grid overflow-hidden rounded-[20px] border border-border bg-card sm:grid-cols-2">
        {capabilities.map((item, index) => (
          <RevealInView
            key={item.id}
            as="li"
            delay={index * 0.03}
            y={8}
            className="min-w-0 border-t border-border px-4 py-2.5 first:border-t-0 sm:odd:border-r sm:nth-2:border-t-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
              <h3 className="text-[14px] font-semibold text-foreground">
                {item.name}
              </h3>
              <p className="flex gap-1">
                {item.hosts.map((host) => (
                  <span key={host} className="nk-tag nk-tag--neutral gap-1">
                    <span className="icon-[lucide--check] size-3" aria-hidden />
                    {PLUGIN_HOST_LABELS[host]}
                  </span>
                ))}
              </p>
            </div>
            <p className="mt-1 text-[13px] leading-[1.55] text-muted-foreground">
              {item.text}
            </p>
          </RevealInView>
        ))}
      </ul>
    </section>
  );

  const compareSection = (
    <RevealInView as="section" aria-labelledby="skill-vs-plugin" y={10}>
      <h2 id="skill-vs-plugin" className="type-h3">
        <Trans id="plugins.compare.heading">
          A skill on its own, or a plugin
        </Trans>
      </h2>
      <div className="md-table-scroll mt-3 overflow-x-auto rounded-[20px] border border-border bg-card [scrollbar-width:thin]">
        <table className="w-full border-collapse text-[13.5px] leading-[1.55] [&_tr:last-child>*]:border-b-0">
          <thead className="bg-muted text-foreground">
            <tr>
              <th className={`${thClass} w-20 md:w-32`}>
                <span className="sr-only">
                  <Trans id="plugins.compare.aspect">Aspect</Trans>
                </span>
              </th>
              <th className={thClass}>
                <Trans id="plugins.compare.skill">A skill on its own</Trans>
              </th>
              <th className={thClass}>
                <Trans id="plugins.compare.plugin">Plugin</Trans>
              </th>
            </tr>
          </thead>
          <tbody className="text-muted-foreground">
            <tr className="transition-colors duration-150 hover:bg-hover">
              <th scope="row" className={`${thClass} text-foreground`}>
                <Trans id="plugins.compare.what">What it is</Trans>
              </th>
              <td className={tdClass}>
                <Trans id="plugins.compare.what.skill">
                  Instructions the agent reads and follows.
                </Trans>
              </td>
              <td className={tdClass}>
                <Trans id="plugins.compare.what.plugin">
                  A package that can hold skills, hooks and more.
                </Trans>
              </td>
            </tr>
            <tr className="transition-colors duration-150 hover:bg-hover">
              <th scope="row" className={`${thClass} text-foreground`}>
                <Trans id="plugins.compare.runs">When it acts</Trans>
              </th>
              <td className={tdClass}>
                <Trans id="plugins.compare.runs.skill">
                  When the agent decides a task matches.
                </Trans>
              </td>
              <td className={tdClass}>
                <Trans id="plugins.compare.runs.plugin">
                  Hooks run at fixed points, whether or not the agent thinks of
                  them.
                </Trans>
              </td>
            </tr>
            <tr className="transition-colors duration-150 hover:bg-hover">
              <th scope="row" className={`${thClass} text-foreground`}>
                <Trans id="plugins.compare.install">Install</Trans>
              </th>
              <td className={tdClass}>{code(skillInstall)}</td>
              <td className={tdClass}>{code(pluginInstall)}</td>
            </tr>
            <tr className="transition-colors duration-150 hover:bg-hover">
              <th scope="row" className={`${thClass} text-foreground`}>
                <Trans id="plugins.compare.off">Turn it off</Trans>
              </th>
              <td className={tdClass}>
                <Trans id="plugins.compare.off.skill">
                  Delete the skill folder.
                </Trans>
              </td>
              <td className={tdClass}>
                <Trans id="plugins.compare.off.plugin">
                  {code(pluginDisable)} turns off the whole package; enable it
                  again any time.
                </Trans>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-3xl text-pretty text-[14px] leading-[1.65]">
        <Trans id="plugins.hooksOnly">
          All plugins here run hooks at fixed moments—before a shell command
          runs or right before a turn ends—to stop irreversible deletes, avoid
          unattended stalls, and check replies.
        </Trans>
      </p>
    </RevealInView>
  );

  return (
    <main
      id="main-content"
      className="site-page-shell site-frame site-frame--main w-full"
    >
      <SectionReveal delay={20}>
        <header className="flex items-start justify-between gap-6">
          <div className="min-w-0 max-w-3xl">
            <h1 className="type-display">
              <Trans id="plugins.title">Plugins</Trans>
            </h1>
            <p className="mt-2 text-[14px] leading-[1.6] text-pretty text-muted-foreground">
              <Trans id="plugins.intro">
                A plugin bundles skills, slash commands, subagents, hooks, or
                MCP/LSP config into one package. Turn it on once; turn it off in
                one command.
              </Trans>
            </p>
          </div>
        </header>
      </SectionReveal>

      <div className="mt-5 md:mt-6">
        {plugins.length > 0 ? (
          <PluginsCatalog
            plugins={plugins.map(
              ({ name, category, hosts, triggers, effect, scenario }) => ({
                name,
                category,
                hosts,
                triggers,
                effect,
                scenario,
              }),
            )}
            marketplace={marketplace}
          >
            {capabilitiesSection}
            {compareSection}
          </PluginsCatalog>
        ) : (
          <>
            <p className="rounded-[10px] border border-dashed border-border-strong bg-card px-4 py-10 text-center text-muted-foreground">
              <Trans id="plugins.empty">No plugins are published yet.</Trans>
            </p>
            <div className="mt-(--page-space-y) grid gap-(--page-space-y)">
              {capabilitiesSection}
              {compareSection}
            </div>
          </>
        )}
      </div>

      <RevealInView
        as="aside"
        y={10}
        className="mt-(--page-space-y) flex flex-col gap-2 rounded-[10px] border border-border bg-card p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6"
      >
        <p className="text-[13.5px] leading-[1.6] text-muted-foreground">
          <Trans id="plugins.alsoSee">
            Also worth a look:{" "}
            <strong className="font-semibold text-foreground">
              cc-safety-net
            </strong>
            , a third-party guard for Claude Code, Codex and other agent CLIs.
            It also blocks reading {code(".env")} files and piping{" "}
            {code("curl")} into a shell.
          </Trans>
        </p>
        <a
          href={CC_SAFETY_NET_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="clay-focus-ring inline-flex shrink-0 items-center gap-1.5 rounded-[4px] text-[13px] font-medium text-link underline-offset-4 hover:underline"
        >
          <span className="icon-[lucide--github] size-4" aria-hidden />
          kenryu42/cc-safety-net
          <span
            className="icon-[lucide--arrow-up-right] size-3.5"
            aria-hidden
          />
        </a>
      </RevealInView>
    </main>
  );
}
