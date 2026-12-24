#!/usr/bin/env python3
"""reply-language-check.py — keep user-facing replies in the language named by REPLY_LANGUAGE.

Stop (default): block once when the final reply to the user is mostly not in the target language.
PostToolUse (--event post-tool-use): when the latest progress note the user already saw (the text of
the latest reply in the transcript) is mostly not in the target language, add a reminder to the
model's context. It never blocks, and judges each reply once.
PreInvocation (--event pre-invocation, Antigravity only): before the first model call of a turn
(invocationNum 0; the field is 0-based), inject a one-line system message naming the target language, so the reply is
written in it instead of being rewritten after a Stop block. Always prints a JSON object ({} = nothing).

REPLY_LANGUAGE_WORKER=1 turns every event off, whatever the target language is: a launcher sets it for a
headless worker whose reader is another agent. It is a separate variable because a host's hook command or
settings file often sets REPLY_LANGUAGE itself, which hides the value the launcher passed.

The target language is the first of these that has a value; later sources are not read:
  1. the environment variable REPLY_LANGUAGE (`off` or `none` turns the hook off);
  2. Claude Code's `language` setting, from <cwd>/.claude/settings.local.json, <cwd>/.claude/settings.json,
     then ${CLAUDE_CONFIG_DIR:-~/.claude}/settings.json (cwd from the hook payload). It is free text, so
     `简体中文`, `中文`, `Chinese` and `zh-CN` all mean `zh`; an unreadable file is skipped;
  3. the system language: on macOS the first of `defaults read -g AppleLanguages`, then (and elsewhere)
     the first set of LC_ALL, LC_MESSAGES, LANG.
When none has a value, or the value names a language missing from LANGUAGES (for example `en`), the hook
does nothing: exit 0, no output.

Measures prose only: code blocks, inline code, URLs and paths are removed first, so a reply full of
commands and file names in the target language still passes. A reply fails when, in what is left,
  1. Latin letters >= MIN_LATIN and Latin letters > RATIO x target-script characters, or
  2. the language lists a rival script (one another language writes next to the same characters),
     rival characters >= MIN_RIVAL and rival characters >= RIVAL_SHARE x target-script characters.
Rule 1 was calibrated on real Chinese replies: they stayed at or below 1.6 Latin letters per CJK
character, English ones were at 24 or more. Rule 2 catches Japanese for `zh`: Japanese prose writes
more kana than kanji (kanji-heavy technical text still has well over half as much kana), while a
Chinese reply quoting a Japanese word or phrase has a handful of kana against hundreds of Han.

Blocks at most MAX_BLOCKS (2) times per turn: the stop after its second block is allowed (state below,
the marker holds the count); a retry after another hook's block (stop_hook_active set by someone else) is
still judged. Every error, missing
field or short message allows the stop: exit 0, no output. No network, no model.
Block = {"decision":"block","reason":"..."} on stdout. Progress notes are shorter, so they count from
NOTE_MIN_LATIN letters and NOTE_MIN_RIVAL rival characters.

Field names are read in snake_case (Claude Code) and camelCase (other hosts that send the same hook
payload), for example last_assistant_message / lastAssistantMessage.

Usage: reply-language-check.py [--event stop|post-tool-use|pre-invocation]
Env:   REPLY_LANGUAGE=zh                 target language (overrides the settings and the system);
                                         off / none disables the hook
       REPLY_LANGUAGE_CHECK_STATE=DIR    state directory (default $CLAUDE_PLUGIN_DATA,
                                         else $TMPDIR/reply-language)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, NamedTuple, Optional, Pattern, Tuple


class Language(NamedTuple):
    name: str                       # English name used in the messages
    target: Pattern[str]            # characters of the language's own script
    rival: Optional[Pattern[str]]   # a script that marks another language written with the same characters


# One line per language. Adding a language is adding a line; only `zh` is supported so far.
LANGUAGES = {
    # Han ideographs; rival = hiragana, katakana (without the middle dot U+30FB) and half-width katakana.
    "zh": Language("Chinese", re.compile(r"[㐀-鿿豈-﫿]"), re.compile(r"[ぁ-ゖァ-ヺーｦ-ﾝ]")),
}

MIN_LATIN = 60
NOTE_MIN_LATIN = 30
RATIO = 3
MIN_RIVAL = 20
NOTE_MIN_RIVAL = 10
RIVAL_SHARE = 0.5
TRANSCRIPT_TAIL_BYTES = 4 * 1024 * 1024
# The path branch starts only at a word start (lookbehind), so a long word without `/` is scanned once,
# not once from every character (quadratic).
EXEMPT = re.compile(r"```.*?```|`[^`\n]*`|https?://\S+|(?<![A-Za-z0-9_.@~/-])(?:~|\.{1,2})?/?[A-Za-z0-9_.@-]+(?:/[A-Za-z0-9_.@-]+)+/?", re.S)
LATIN = re.compile(r"[A-Za-z]")
KEEP = "code, commands, paths and technical terms may stay as they are"
REASON = ("This reply is mostly not in {name}. Rewrite it in {name} (" + KEEP + ") before ending the turn, "
          "and write the rest of this turn's progress notes in {name} too.")
REPEAT_REASON = ("Still mostly not in {name}: you were already asked to write in {name} this turn. Rewrite the whole "
                 "final reply in {name} (" + KEEP + "); fixing another hook's request does not lift this one.")
# Blocks per turn. One is not enough: when another Stop hook blocks at the same time, the agent often fixes
# that one and ends the turn in the wrong language again. The cap keeps a reply that cannot pass from looping.
MAX_BLOCKS = 2
NOTE_REMINDER = ("The last progress note shown to the user was mostly not in {name}. Write user-facing text in "
                 "{name} (" + KEEP + "), starting with the next sentence.")

# PreInvocation text per language code; a language without a line gets PROMPT_REMINDER_DEFAULT.
PROMPT_REMINDER = {"zh": "Write user-facing text in Chinese (code, commands and paths excepted)."}
PROMPT_REMINDER_DEFAULT = "Write user-facing text in {name} (" + KEEP + ")."


OFF = {"off", "none"}
# Free-text names (Claude Code's `language` setting) that mean Chinese.
CHINESE_NAMES = ("中文", "汉语", "漢語", "华语", "華語", "chinese", "mandarin")
APPLE_LANGUAGES_TIMEOUT = 2


def language_code(value: str) -> Optional[str]:
    """A language code for a free-text value: `zh` for 简体中文, 中文, Chinese, zh-CN, zh_CN.UTF-8 and
    zh-Hans-CN; otherwise the leading letters (`en-US` -> `en`, `C.UTF-8` -> `c`). None when empty."""
    value = value.strip().lower()
    if not value:
        return None
    if any(name in value for name in CHINESE_NAMES):
        return "zh"
    match = re.match(r"[a-z]+", value)
    return match.group(0) if match else value


def settings_language(cwd: Optional[str]) -> Optional[str]:
    """Claude Code's `language` setting: project local, project, then user settings."""
    paths = []
    if isinstance(cwd, str) and cwd:
        paths += [os.path.join(cwd, ".claude", "settings.local.json"), os.path.join(cwd, ".claude", "settings.json")]
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    paths.append(os.path.join(config_dir, "settings.json"))
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                value = json.load(f).get("language")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(value, str) and value.strip():
            return value
    return None


def system_language(platform: Optional[str] = None) -> Optional[str]:
    """macOS: the first of AppleLanguages; then the first set of LC_ALL, LC_MESSAGES, LANG."""
    if (platform or sys.platform) == "darwin" and shutil.which("defaults"):
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 check=False, timeout=APPLE_LANGUAGES_TIMEOUT).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        items = [item.strip().strip('"') for item in re.split(r"[(),\n]", out)]
        first = next((item for item in items if item), None)
        if first:
            return first
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def target_language(cwd: Optional[str] = None) -> Optional[Language]:
    """The Language from REPLY_LANGUAGE, else Claude Code's `language` setting, else the system language.
    The first source with a value decides; None when it is off, unset everywhere or not in LANGUAGES."""
    env = os.environ.get("REPLY_LANGUAGE", "").strip()
    if env.lower() in OFF:
        return None
    value = env or settings_language(cwd) or system_language()
    code = language_code(value) if value else None
    return LANGUAGES.get(code) if code else None


def state_dir() -> str:
    return (os.environ.get("REPLY_LANGUAGE_CHECK_STATE") or os.environ.get("CLAUDE_PLUGIN_DATA")
            or os.path.join(tempfile.gettempdir(), "reply-language"))


def off_target(text: str, lang: Language, min_latin: int = MIN_LATIN, min_rival: int = MIN_RIVAL) -> bool:
    prose = EXEMPT.sub(" ", text)
    target = len(lang.target.findall(prose))
    latin = len(LATIN.findall(prose))
    if latin >= min_latin and latin > RATIO * target:
        return True
    rival = len(lang.rival.findall(prose)) if lang.rival else 0
    return rival >= min_rival and rival >= RIVAL_SHARE * target


def latest_note(transcript_path: str) -> Tuple[Optional[str], str]:
    """(message id, text) of the latest reply in the transcript that has text, or (None, "").

    The transcript stores each content block of a reply as its own line, all sharing message.id.
    A reply's lines reach the file only after its tool calls' PostToolUse hooks have run, so this
    sees the reply before the current one: the reminder arrives one tool call late.
    """
    with open(transcript_path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - TRANSCRIPT_TAIL_BYTES))
        lines = f.read().splitlines()
    latest, texts = None, []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if entry.get("type") == "assistant" else None
        if not (isinstance(message, dict) and isinstance(message.get("content"), list)):
            continue
        for block in message["content"]:
            if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
                if message.get("id") != latest:
                    latest, texts = message.get("id"), []
                texts.append(block["text"])
    return latest, "\n".join(texts)


# The target language can cost a `defaults` call on macOS, so both events first run the exits that
# hold for every language and resolve it only when the answer can matter. When no language
# resolves, they still create or remove no state file.
LanguageResolver = Callable[[], Optional[Language]]


def post_tool_use(data: dict, resolve_language: LanguageResolver) -> None:
    path = data.get("transcript_path", data.get("transcriptPath"))
    if not isinstance(path, str):
        return
    message_id, text = latest_note(path)
    if not message_id:
        return
    # Remember the last reply judged for this transcript, so a reply is reminded about only once.
    directory = state_dir()
    seen = os.path.join(directory, hashlib.sha256(path.encode()).hexdigest()[:32])
    try:
        with open(seen, encoding="utf-8") as f:
            if f.read() == message_id:
                return
    except OSError:
        pass
    lang = resolve_language()
    if lang is None:
        return
    os.makedirs(directory, exist_ok=True)
    with open(seen, "w", encoding="utf-8") as f:
        f.write(message_id)
    if off_target(text, lang, NOTE_MIN_LATIN, NOTE_MIN_RIVAL):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": NOTE_REMINDER.format(name=lang.name)}}))


def _last_agy_reply(transcript_path: str) -> Optional[str]:
    """Read the last PLANNER_RESPONSE content from an Antigravity JSONL transcript."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 2 * 1024 * 1024))
            chunk = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    last_text = None
    for line in chunk.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("type") == "PLANNER_RESPONSE":
            content = obj.get("content")
            if isinstance(content, str) and content.strip():
                last_text = content
    return last_text


def _read_count(marker: str) -> int:
    """Blocks recorded in the marker; an empty marker (written before the count existed) counts as one."""
    try:
        with open(marker) as fh:
            return int(fh.read().strip() or 1)
    except (OSError, ValueError):
        return 1


def stop(data: dict, resolve_language: LanguageResolver) -> None:
    """Block a final reply mostly not in the target language, at most MAX_BLOCKS times per turn.

    stop_hook_active only says that some Stop hook blocked before, not which one. When another hook
    blocked first, the retry is still judged; the stop after this hook's MAX_BLOCKS-th block is let
    through. That needs a session key (transcript_path or session_id) to remember the block; without
    one, any retry is let through.
    """
    is_agy = bool("terminationReason" in data or "conversationId" in data)
    term_reason = data.get("terminationReason")
    if is_agy and isinstance(term_reason, str) and term_reason and term_reason != "NO_TOOL_CALL":
        print(json.dumps({"decision": ""}))
        return
    active = data.get("stop_hook_active", data.get("stopHookActive", data.get("continuationActive"))) in (True, "true")
    key = data.get("transcript_path") or data.get("transcriptPath") or data.get("session_id") or data.get("sessionId") or data.get("conversationId")
    directory = state_dir()
    marker = (os.path.join(directory, "stop-" + hashlib.sha256(key.encode()).hexdigest()[:32])
              if isinstance(key, str) and key else None)
    message = data.get("last_assistant_message", data.get("lastAssistantMessage"))
    if not isinstance(message, str) and is_agy:
        tp = data.get("transcriptPath")
        if isinstance(tp, str) and tp:
            message = _last_agy_reply(tp)
    pending = marker is not None and os.path.exists(marker)
    # No marker to clear and a reply that passes for every known language: nothing to do whatever
    # the target language is.
    if not pending and not (isinstance(message, str)
                            and any(off_target(message, known) for known in LANGUAGES.values())):
        if is_agy:
            print(json.dumps({"decision": ""}))
        return
    lang = resolve_language()
    if lang is None:
        if is_agy:
            print(json.dumps({"decision": ""}))
        return
    blocks = _read_count(marker) if pending else 0
    if active and (marker is None or blocks >= MAX_BLOCKS):
        if pending:
            os.remove(marker)
        if is_agy:
            print(json.dumps({"decision": ""}))
        return
    if isinstance(message, str) and off_target(message, lang):
        if marker:
            os.makedirs(directory, exist_ok=True)
            with open(marker, "w") as fh:
                fh.write(str(blocks + 1 if active else 1))
        decision = "continue" if is_agy else "block"
        reason = REPEAT_REASON if active and blocks else REASON
        print(json.dumps({"decision": decision, "reason": reason.format(name=lang.name)}, ensure_ascii=False))
    else:
        if pending:
            os.remove(marker)
        if is_agy:
            print(json.dumps({"decision": ""}))


def pre_invocation(data: dict, resolve_language: LanguageResolver) -> None:
    # invocationNum is 0-based and restarts each turn; an injected message stays in the history,
    # so later calls of the turn already carry it.
    inv = data.get("invocationNum")
    lang = None if isinstance(inv, int) and inv > 0 else resolve_language()
    if lang is None:
        print("{}")
        return
    code = next(k for k, v in LANGUAGES.items() if v is lang)
    text = PROMPT_REMINDER.get(code) or PROMPT_REMINDER_DEFAULT.format(name=lang.name)
    print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}, ensure_ascii=False))


def event_arg(args: list) -> str:
    for a, b in zip(args, args[1:] + [""]):
        if a.startswith("--event="):
            return a.split("=", 1)[1]
        if a == "--event":
            return b
    return "stop"


def main() -> int:
    event = event_arg(sys.argv[1:])
    if (os.environ.get("REPLY_LANGUAGE_WORKER", "").strip() == "1"
            or os.environ.get("REPLY_LANGUAGE", "").strip().lower() in OFF):
        if event == "pre-invocation":
            print("{}")
        return 0
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        if event == "pre-invocation":
            print("{}")
        return 0
    resolved = []

    def resolve_language() -> Optional[Language]:
        if not resolved:
            resolved.append(target_language(data.get("cwd")))
        return resolved[0]

    if event == "post-tool-use":
        post_tool_use(data, resolve_language)
    elif event == "pre-invocation":
        pre_invocation(data, resolve_language)
    else:
        stop(data, resolve_language)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a broken check must never block a stop
        sys.exit(0)
