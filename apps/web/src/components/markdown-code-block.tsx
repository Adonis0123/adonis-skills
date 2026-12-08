"use client";

import { useParams } from "next/navigation";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui/utils";
import { copyTextToClipboard } from "@/lib/clipboard";

interface MarkdownCodeBlockProps {
  children: ReactNode;
  language?: string;
}

/**
 * Interactive wrapper around fenced Markdown code blocks: displays the optional
 * language label and a 1-click Copy button while keeping `<pre>`/`<code>`
 * structure intact for SSR and static tests.
 */
export function MarkdownCodeBlock({
  children,
  language,
}: MarkdownCodeBlockProps) {
  const params = useParams();
  const isZh = params?.lang === "zh";
  const preRef = useRef<HTMLPreElement>(null);
  const timerRef = useRef<number | null>(null);
  const [status, setStatus] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const onCopy = async () => {
    const text = preRef.current?.textContent ?? "";
    if (!text) return;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }
    const ok = await copyTextToClipboard(text);
    setStatus(ok ? "copied" : "failed");
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null;
      setStatus("idle");
    }, 1600);
  };

  const label =
    status === "copied"
      ? isZh
        ? "已复制"
        : "Copied"
      : status === "failed"
        ? isZh
          ? "失败"
          : "Failed"
        : isZh
          ? "复制"
          : "Copy";

  const ariaLabel = isZh ? "复制代码块" : "Copy code block";

  return (
    <div className="group/code relative overflow-hidden rounded-[8px] border border-border bg-card">
      <div className="flex items-center justify-between gap-2 border-b border-border bg-muted px-3 py-1.5">
        <span className="type-mono text-[11px] text-muted-foreground">
          {language || "code"}
        </span>
        <button
          type="button"
          onClick={() => void onCopy()}
          aria-label={ariaLabel}
          className={cx(
            "clay-focus-ring inline-flex h-6 items-center gap-1 rounded-[4px] border px-2 text-[11.5px] font-medium transition-colors",
            status === "copied"
              ? "border-tint-border bg-accent text-accent-foreground"
              : status === "failed"
                ? "border-danger-text bg-danger-soft text-danger-text"
                : "border-border bg-card text-muted-foreground hover:border-border-strong hover:text-link",
          )}
        >
          <span
            className={cx(
              status === "copied"
                ? "icon-[lucide--check]"
                : status === "failed"
                  ? "icon-[lucide--circle-alert]"
                  : "icon-[lucide--copy]",
              "size-3",
            )}
            aria-hidden
          />
          <span>{label}</span>
        </button>
      </div>
      <pre
        ref={preRef}
        className="m-0 overflow-x-auto p-4 font-mono text-[13px] leading-6 whitespace-pre [scrollbar-width:thin]"
      >
        {children}
      </pre>
    </div>
  );
}
