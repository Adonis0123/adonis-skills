import type { SkillShowcase as SkillShowcaseData } from "@/lib/skills";
import { renderSectionContent } from "@/lib/skill-markdown";

interface SkillShowcaseProps {
  showcase: SkillShowcaseData;
}

export function SkillShowcase({ showcase }: SkillShowcaseProps) {
  return (
    <section
      aria-labelledby="skill-showcase-title"
      className="@container grid gap-4 border-t border-border pt-6"
    >
      <div className="rounded-[10px] border border-border bg-card p-5">
        <div className="grid gap-5 @3xl:grid-cols-[minmax(0,1.2fr)_minmax(18rem,0.8fr)] @3xl:items-start">
          <div>
            <span className="nk-tag mb-2.5">{showcase.hero.badge}</span>
            <h2 id="skill-showcase-title" className="type-h2 text-foreground">
              {showcase.hero.title}
            </h2>
            <p className="mt-2 max-w-[65ch] text-[14px] leading-6 text-muted-foreground">
              {showcase.hero.summary}
            </p>
          </div>

          <ol
            className="grid gap-2 @lg:grid-cols-2 @3xl:grid-cols-1"
            aria-label="Showcase highlights"
          >
            {showcase.hero.keyMoments.map((moment, index) => (
              <li
                key={`${moment}-${index}`}
                className="flex gap-2.5 rounded-[8px] border border-border bg-muted p-3"
              >
                <span className="flex size-6 shrink-0 items-center justify-center rounded-[4px] bg-accent font-mono text-[12px] font-semibold text-accent-foreground">
                  {index + 1}
                </span>
                <span className="text-[13px] leading-5 text-foreground">
                  {moment}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <div className="grid gap-4 @5xl:grid-cols-2">
        {showcase.sections.map((section, sectionIndex) => (
          <div
            key={section.id}
            className="rounded-[10px] border border-border bg-card p-5"
          >
            <div className="mb-4 flex items-start gap-2.5">
              <span className="featured-number shrink-0">
                {String(sectionIndex + 1).padStart(2, "0")}
              </span>
              <div>
                <h3 className="text-[15px] font-semibold text-foreground">
                  {section.title}
                </h3>
                <p className="mt-1 text-[13px] leading-5 text-muted-foreground">
                  {section.intro}
                </p>
              </div>
            </div>

            <div className="grid gap-3">
              {section.messages.map((message, messageIndex) => (
                <div
                  key={`${section.id}-${message.role}-${messageIndex}`}
                  className="grid gap-2"
                >
                  <div className="rounded-[8px] border border-border bg-muted p-3.5">
                    <p className="mb-1.5 font-mono text-[11px] font-medium text-muted-foreground">
                      {message.role === "user" ? "User request" : "Audit agent"}
                    </p>
                    <div className="space-y-2.5">
                      {renderSectionContent(message.content)}
                    </div>
                  </div>

                  {message.toolCalls?.map((toolCall) => (
                    <div
                      key={`${section.id}-${toolCall.name}`}
                      className="rounded-[8px] border border-tint-border bg-accent p-3"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="nk-tag font-mono text-[11px]">
                          {toolCall.name}
                        </span>
                        <span className="text-[12px] leading-5 text-accent-foreground">
                          {toolCall.summary}
                        </span>
                      </div>
                      <p className="mt-2 flex gap-2 text-[13px] leading-5 text-accent-foreground">
                        <span
                          className="icon-[lucide--circle-check-big] mt-0.5 size-4 shrink-0 text-link"
                          aria-hidden
                        />
                        <span>{toolCall.result}</span>
                      </p>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
