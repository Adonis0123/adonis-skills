export interface ClipboardDeps {
  /** Async Clipboard API; missing on insecure origins and some embedded browsers. */
  writeText?: (text: string) => Promise<void>;
  /** Legacy fallback; returns true only when the browser reports a successful copy. */
  execCopy?: (text: string) => boolean;
}

function execCommandCopy(text: string): boolean {
  if (typeof document === "undefined") return false;
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.top = "0";
  textarea.style.left = "0";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  try {
    textarea.select();
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    textarea.remove();
  }
}

function browserClipboardDeps(): ClipboardDeps {
  const clipboard =
    typeof navigator === "undefined" ? undefined : navigator.clipboard;
  return {
    writeText: clipboard?.writeText
      ? (text) => clipboard.writeText(text)
      : undefined,
    execCopy: execCommandCopy,
  };
}

/** Copies text, falling back to execCommand; resolves true only on a confirmed copy. */
export async function copyTextToClipboard(
  text: string,
  deps: ClipboardDeps = browserClipboardDeps(),
): Promise<boolean> {
  if (deps.writeText) {
    try {
      await deps.writeText(text);
      return true;
    } catch {
      // Permission denied or unsupported context: try the legacy path below.
    }
  }
  try {
    return deps.execCopy?.(text) ?? false;
  } catch {
    return false;
  }
}
