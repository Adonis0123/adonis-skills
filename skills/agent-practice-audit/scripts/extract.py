#!/usr/bin/env python3
"""Extract per-session behaviour stats from local coding-agent transcripts.

One adapter per host turns a session file into the same row shape, so the
aggregator never needs to know which host wrote it. Rows hold no prompt text:
only counts, tags, a first-prompt shape hash, a done-when keyword flag,
correction categories and the working directory (home shown as `~`).
Read-only: transcripts are opened for reading and nothing else on disk is
touched except the output file.

Usage: extract.py OUT.jsonl [--days 60] [--hosts claude,codex,grok,workbuddy,agy]
"""

from __future__ import annotations

import argparse
import bisect
import collections
import glob
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Pool
from urllib.parse import unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from safe_output import UnsafeOutput, safe_file_target  # noqa: E402
from audit_common import (ASK_USER_TOOLS, EDIT_TOOLS, OWN_RUN, agy_personal_skills, agy_workspace_skills,  # noqa: E402
                          checkout_root, file_checkout, load_rules, main_checkout, project_identity, remote_identity,
                          repo_identity, tilde, worktree_root)

HOME = os.path.expanduser("~")

# Default glob roots per host. Override with AGENT_PRACTICE_AUDIT_<HOST>_GLOBS
# (os.pathsep-separated) or add more under "extraRoots" in config.json.
DEFAULT_GLOBS = {
    "claude": ["~/.claude*/projects/**/*.jsonl"],
    "codex": ["~/.codex*/sessions/**/*.jsonl"],
    # Grok keeps one directory per session; chat_history.jsonl is the unit and
    # events.jsonl / summary.json / signals.json / prompt_context.json are read as sidecars.
    "grok": ["~/.grok*/sessions/**/chat_history.jsonl"],
    "workbuddy": ["~/.workbuddy/projects/*/*.jsonl"],
    "agy": ["~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript.jsonl"],
}
HOSTS = tuple(DEFAULT_GLOBS)

CMD = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")
CMD_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
# The innermost <user_query> block: injected reminders may mention the tag itself before the real one.
USER_QUERY = re.compile(r"<user_query>\s*((?:(?!<user_query>).)*?)\s*</user_query>", re.S)
COMPACT_MARKERS = ("This session is being continued", "<cb_summary>", "<conversation_history_summary>")
# Text Codex injects as role=user messages; everything else in the Desktop fallback is a real prompt,
# including prompts that start with Markdown headings or XML-like tags.
CODEX_INJECTED = ("# AGENTS.md instructions", "<environment_context>", "<user_instructions>", "<INSTRUCTIONS>",
                  "<external_codex_apps_open_page")


CORRECT = re.compile(
    r"不对|不是这样|错了|搞错|不要这样|别这样|为什么(没|不)|你(又|没)|重新做|重来|撤回|回滚|不是我要|理解错"
    r"|\b(that'?s (wrong|not right)|not what i (asked|wanted|meant)|you (didn'?t|forgot|broke)|try again|start over"
    r"|revert (that|this|it)|undo (that|this))\b",
    re.I,
)
# Correction prompts are reported only as counts per bucket (first match wins; else "other"), never as text.
CORR_CATS = {
    "not_verified": re.compile(r"没(跑|测|验证|检查)|未验证|没有?测试|\b(didn'?t (test|run|verify|check)|not (tested|verified))\b", re.I),
    "misunderstood": re.compile(r"理解错|不是我要|不是这个意思|\b(not what i (asked|wanted|meant)|misunderst)", re.I),
    "unrequested_change": re.compile(r"不要(改|动)|别(改|动)|没让你|谁让你|\b(don'?t (change|touch|modify)|i didn'?t ask)", re.I),
    "redo": re.compile(r"重新做|重来|\b(try again|start over)\b", re.I),
    "revert": re.compile(r"撤回|回滚|\b(revert|undo)\b", re.I),
    "broke_or_forgot": re.compile(r"你(又|没)|忘了|漏了|搞错|错了|\byou (forgot|broke|didn'?t)\b", re.I),
}
# A first prompt that states when the task is done (weak keyword hint for plan-done-when).
# 验证 counts as a request to verify, not as a noun or status: 验证码/验证器/验证项/验证命令/验证结果, 身份验证,
# 未/没/不/待/已验证 and the question 验证了吗 are left out. 改完/做完... needs 验/测/跑 in the same clause.
DONE_WHEN = re.compile(
    r"done when|until (it|all|the|every)|acceptance|验收|直到|完成(标准|条件)|确保.{0,30}(通过|成功)"
    r"|make sure .{0,40}pass|(should|must) pass|\b(?:and|then) (?:verify|validate)\b|\bverify (?:it|that|the fix|before)\b"
    r"|(?<!未)(?<!没)(?<!不)(?<!待)(?<!已)(?<!身份)(?<!双重)验证(?!码|器|项|命令|结果|了吗|过了吗)"
    r"|截图(?:核对|验证|确认|对比)|跑通|测试(?:全部|都)?通过|(?:要|必须|需要)(?:真实|自己|自我)?去?(?:测试|校验|核验|自测)"
    r"|(?:改完|做完|修完|修好|写完|完成后)[^，。,;；!！?？\n]{0,12}[验测跑]", re.I)
# A first prompt that points at a handoff brief written by the previous session (sideby: .../handoffs/<id>/...).
HANDOFF = re.compile(r"(?:^|[\s/`'\"(])handoffs/[\w.-]+")
# A first prompt written by an orchestrator, not typed: an Orca coordinator brief, worker preamble or automation run.
DISPATCHED = re.compile(r"^(?:Please carry out this task from my Orca coordinator|You are working inside Orca\b"
                        r"|\[Orca sent this automation run|Continue work from the prior Orca session)")
SHAPE_CHARS, SHAPE_MIN = 48, 20  # first-prompt "shape": normalised first 48 chars; shorter prompts get none
# Idle gap (minutes) for ctx-compact-before-break, read from practices.json; None leaves gaps unrecorded.
IDLE_GAP_MINUTES = (load_rules().get("ctx-compact-before-break") or {}).get("gap_minutes")
VERIFY_PROMPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "verify-prompt.md")


def self_marker(path: str = VERIFY_PROMPT) -> str | None:
    """Opening words of the verifier prompt, read from the template so the marker cannot drift."""
    try:
        with open(path, encoding="utf-8") as f:
            tpl = f.read().split("<!-- template -->", 1)[-1]
    except OSError:
        return None
    line = next((x.strip() for x in tpl.splitlines() if x.strip()), "")
    line = line.split("{{", 1)[0].strip()
    return line[:60] or None


SELF_MARKER = self_marker()


# ---------------------------------------------------------------- tool tagging
# bash:* tags come only from shell tools, matched at command position (start of a command or after
# &&, ||, ;, |, a subshell, or wrappers such as sudo, env, xargs, npx, pnpm exec, uv run, python -m).
# screenshot and worktree also come from tools: screenshot-named tools, computer-use screenshot actions,
# a Read of an image the session itself produced, Claude EnterWorktree, or a cwd inside a worktree dir.
SHELL_TOOLS = {"Bash", "bash", "shell", "shell_command", "exec_command", "local_shell_call", "local_shell",
               "run_terminal_cmd", "run_terminal_command", "run_shell_command", "execute_command", "container.exec",
               "run_command"}
EXPLORE_TOOLS = {"Read", "Grep", "Glob", "LS", "read_file", "grep", "list_dir", "codebase_search", "file_search",
                 "search_files", "glob", "list_files", "list_files_by_prefix", "view_file"}
HEAD_TAGS = {
    "test": re.compile(r"^(?:vitest|jest|pytest|py\.test|unittest|playwright test|go test|cargo (?:test|nextest)"
                       r"|deno test|node --test|(?:pnpm|npm|yarn|bun) (?:test|t)\b|make (?:test|check)\b|mvn test"
                       r"|\S*gradlew? test|rspec|phpunit|tox\b|nox\b|ctest|swift test|xcodebuild test|dotnet test"
                       r"|mix test|(?:python[\d.]*|node|bun|deno|tsx|ts-node) \S*(?:test_|_test\.|\.test\.|\.spec\.)\S*"
                       r"|(?:zsh|bash|sh)\s+\S*(?:test_|_test\.|\.test\.)\S*|(?:\./|\S+/)?\S+\.test\.(?:zsh|sh)\b)"),
    "lint": re.compile(r"^(?:eslint|biome (?:check|lint|ci)|ruff\b|golangci-lint|cargo clippy|clippy|stylelint|shellcheck"
                       r"|flake8|pylint|oxlint|prettier (?:--check|-c)\b|(?:pnpm|npm|yarn|bun) (?:lint|check(?::[\w-]+)?)\b|make lint\b"
                       r"|swiftlint|rubocop|(?:python[\d.]*\s+)?\S*(?:agents-md-lint|plain-language-check)\.py\b"
                       r"|(?:zsh\s+)?\S*agents-md-eval\.zsh\b)"),
    "typecheck": re.compile(r"^(?:tsc|vue-tsc|mypy|pyright|basedpyright|cargo check|go vet|make typecheck"
                            r"|(?:pnpm|npm|yarn|bun) (?:typecheck|type-check|tsc|check-types)\b)"),
    "worktree": re.compile(r"^(?:git worktree add\b|claude\b.*\s--worktree\b)"),
    "git_diff": re.compile(r"^git (?:diff|show)\b"),
    "commit": re.compile(r"^git commit\b"),
    "headless": re.compile(r"^(?:claude\b.*\s(?:-p|--print)\b|codex (?:exec|e)\b|gemini\b.*\s(?:-p|--prompt)\b"
                           r"|agy\b.*\s(?:-p|--prompt)\b|grok\b.*\s(?:-p|--print)\b|cursor-agent\b.*\s(?:-p|--print)\b"
                           r"|sideby\s+run\s+\S+\s+--\s+(?:exec|e|-p|--print|--prompt)\b"
                           r"|(?:(?:zsh|bash|sh)\s+)?\S*(?:claude-p|codex-exec)\.zsh\b)"),
    "screenshot": re.compile(r"^(?:screencapture\b|ego-browser\s+(?:screenshot|snap|capture)\b"
                             r"|(?:zsh|bash|sh)\s+\S*check-html-render\.sh\b"
                             r"|(?!(?:echo|printf|cat|grep|rg|git|sed|awk|ls|find|head|tail|open)\b)"
                             r"\S+\s(?:\S+\s)*?(?:screenshot|--screenshot)\b)"),
}
EXPLORE_HEAD = re.compile(r"^(?:rg|grep|egrep|ag|ack|fd|find|ls|tree|cat|head|tail|sed -n|wc|bat|nl)\b")
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?\n\s*\1\b", re.S)
SHELL_C = re.compile(r"""\b(?:bash|zsh|sh)\s+-[a-z]*c[a-z]*\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
QUOTED = re.compile(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"")
SEGMENT = re.compile(r"&&|\|\||[;|\n&]|\$\(|[`(){}]")
PREFIX_WORDS = {"sudo", "time", "nice", "nohup", "env", "exec", "command", "caffeinate", "!", "then", "do", "else",
                "if", "while", "until"}
PM = ("pnpm", "npm", "yarn", "bun")
PM_VALUE_FLAGS = {"--filter", "-F", "-C", "--dir", "--prefix", "--cwd", "--workspace"}
XARGS_VALUE_FLAGS = {"-I", "-n", "-P", "-L", "-d", "-s", "-E"}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
OUTPUT_FLAGS = {"-o", "--out", "--output", "--path", "--filename", "--file", ">"}
SKILL_PATH_RX = re.compile(r"(?:^|/)(?:skills|\.agents/skills)/([A-Za-z0-9][A-Za-z0-9._-]{0,39})/SKILL\.md$")
FILE_READ_HEAD = re.compile(r"^(?:cat|head|tail|sed -n|bat|nl)\b")
REVIEW_AGENT_RX = re.compile(r"(?:^|[:/_ -])(?:code[- ]?review|reviewer|review)(?:$|[:/_ -])", re.I)
# What is under review must be a change to code; a story, design or screenshot review is not a fresh code review.
_REVIEW_VERB = r"(?:(?<![\w/-])(?:re-?)?review(?:ing)?\b(?!-)|审查|复审|评审|审核|挑错|代码审)"
_REVIEW_OBJECT = (r"(?:\bdiffs?\b|\bchanges?\b|\bcommits?\b|\bcode\b|\bworkspace\b|\bworking tree\b|\buncommitted\b"
                  r"|\bPR\b|\bbranch\b|\bpatch\b|改动|变更|代码|(?:未|已|本次|这次|几个|两个|个)提交(?!前)|分支|补丁|修复|实现)")
REVIEW_PROMPT_RX = re.compile(
    rf"{_REVIEW_VERB}[^\n。；;]{{0,40}}?{_REVIEW_OBJECT}|{_REVIEW_OBJECT}[^\n。；;]{{0,20}}?{_REVIEW_VERB}"
    r"|\bocr\s+delegate\b|\bopen-code-review-delegate\b",
    re.I,
)
REVIEW_RO_RX = re.compile(
    r"read[- ]only|只读|不要?(?:改|修改)(?:任何|仓库)?(?:文件|代码)|不动(?:文件|代码)|只(?:审|挑错|找问题|报告)"
    r"|\b(?:do not|don't|never|without)\s+(?:\w+\s+)?(?:edit|modify|change|write|fix)|open-code-review-delegate|SPEC\.md",
    re.I)
# The call's own job (its description and opening words) is something other than finding problems.
REVIEW_OTHER_JOB_RX = re.compile(
    r"^\W*(?:(?:只读|read[- ]only)\W*)?(?:请|你来|please\s+|you\s+)?(?:修复?|改|实现|调研|研究|盘点|画|写|起草|制作|交付|诊断"
    r"|fix|apply|address|implement|research|survey|investigate|draft|write|build|draw|update)"
    r"|按.{0,16}(?:审查|复审|评审|review).{0,10}(?:发现|意见|结论|结果).{0,12}(?:修|改)"
    r"|(?:修|改).{0,12}(?:审查|复审|评审|review)(?:发现|意见|结论|\s*findings?)"
    r"|\b(?:fix|apply|address)\b.{0,30}\b(?:review|findings?)\b",
    re.I)
REVIEW_NEGATED_FIX_RX = re.compile(
    r"(?:\b(?:do not|don't|never|without|no)\b|不要?|别|勿|禁止|不得)\s*(?:\w+\s+)?(?:fix(?:es|ing)?|apply(?:ing)?|修复?|改)[^\n.。;；,，)）]*", re.I)
# Work that is not a code change, unless the same title or opening also names code.
REVIEW_NOT_CODE_RX = re.compile(
    r"\b(?:story|stories|storyboard|video|clips?|key ?frames?|screenshots?|design|proposal|architecture|article|copy)\b"
    r"|故事|视频|分镜|首帧|剧本|镜头|片段|设计|方案|架构|文案|文章|截图", re.I)
REVIEW_CODE_RX = re.compile(r"\b(?:diff|commits?|code|uncommitted|PR|worktree|working tree)\b|代码|未提交|工作区", re.I)
REVIEW_HEAD_CHARS = 600    # a brief states its job up front; later mentions of "review" are context
MAX_PROMPT_CHARS = 8000
PROMPT_FILE_RX = re.compile(r"(?<!<)<\s*[\"']?([^\s\"'<>|;&()]{1,400})|\$\(\s*(?:cat|<)\s+[\"']?([^\s\"'<>|;&()]{1,400})"
                            r"|--(?:question|prompt|brief)-file[= ]\s*[\"']?([^\s\"'<>|;&()]{1,400})")
HEREDOC_OP_RX = re.compile(r"(?<!<)<<(?!<)-?[ \t]*['\"]?([A-Za-z0-9_.-]{1,60})['\"]?")
WRITE_HEAD_RX = re.compile(r"(?:^|[;&|({]\s*|\s)(cat|tee)\s")

def _record_skill(r: dict, slug: str) -> None:
    key = "Skill:" + slug[:40]
    r["tools"][key] += 1
    if not r.get("_edit_seen"):
        r["_pre_edit"].add(key)


def _strip_shell_comments(cmd: str) -> str:
    """Strip unquoted POSIX shell comments while preserving `#` inside quotes, escapes, `$#`, and `${#x}`."""
    out_lines = []
    in_sq = in_dq = False
    for line in cmd.split("\n"):
        out = []
        i, n, at_word_start = 0, len(line), not (in_sq or in_dq)
        while i < n:
            ch = line[i]
            if in_sq:
                out.append(ch)
                if ch == "'":
                    in_sq = False
                i += 1
            elif in_dq:
                if ch == "\\" and i + 1 < n:
                    out.append(line[i:i + 2])
                    i += 2
                else:
                    out.append(ch)
                    if ch == '"':
                        in_dq = False
                    i += 1
            elif ch == "\\" and i + 1 < n:
                out.append(line[i:i + 2])
                i += 2
                at_word_start = False
            elif ch == "'":
                in_sq = True
                out.append(ch)
                at_word_start = False
                i += 1
            elif ch == '"':
                in_dq = True
                out.append(ch)
                at_word_start = False
                i += 1
            elif ch == "#" and at_word_start:
                break
            else:
                out.append(ch)
                at_word_start = ch in " \t;|&()"
                i += 1
        out_lines.append("".join(out))
    return "\n".join(out_lines)


def skip_flags(t: list[str], value_flags=()) -> list[str]:
    while t and t[0].startswith("-"):
        t = t[2:] if t[0] in value_flags else t[1:]
    return t


def peel(t: list[str]) -> list[str]:
    """Drop env assignments and wrapper commands so the real command comes first."""
    while t:
        w = t[0]
        if re.match(r"^[A-Za-z_]\w*=", w) or w in PREFIX_WORDS:
            t = skip_flags(t[1:])
        elif w == "xargs":
            t = skip_flags(t[1:], XARGS_VALUE_FLAGS)
        elif w == "timeout":
            t = skip_flags(t[1:])[1:]
        elif w in ("npx", "bunx"):
            t = skip_flags(t[1:], {"-p", "--package"})
        elif w in PM and len(t) > 1 and t[1] in ("exec", "dlx", "x"):
            t = skip_flags(t[2:])
        elif w in ("uv", "poetry", "pipenv", "hatch", "rye", "pdm") and t[1:2] == ["run"]:
            t = skip_flags(t[2:])
        elif re.match(r"^python[\d.]*$", w) and t[1:2] == ["-m"] and len(t) > 2:
            t = t[2:]
        elif w == "bundle" and t[1:2] == ["exec"]:
            t = t[2:]
        elif w in PM:
            rest = skip_flags(t[1:], PM_VALUE_FLAGS)
            if rest[:1] in (["run"], ["run-script"]):
                rest = skip_flags(rest[1:], PM_VALUE_FLAGS)
            return [w] + rest
        elif w == "git":
            return [w] + skip_flags(t[1:], {"-C", "-c"})
        elif "/" in w and os.path.basename(w) and (not w.startswith("./") or "node_modules/.bin/" in w):
            t = [os.path.basename(w)] + t[1:]  # /usr/bin/git, ./node_modules/.bin/vitest
        else:
            break
    return t


_OUT_REDIR_TOK = re.compile(r"^(?:\d*>>?|\d*>&|\d*>\||&>>?)$")


def _collapse_quotes(seg: str) -> str:
    """Replace single/double quoted literals (multiline-safe) with `''` while preserving unquoted text."""
    out: list[str] = []
    in_sq = in_dq = False
    i, n = 0, len(seg)
    while i < n:
        ch = seg[i]
        if in_sq:
            if ch == "'":
                in_sq = False
                out.append("''")
            i += 1
        elif in_dq:
            if ch == "\\" and i + 1 < n:
                i += 2
            elif ch == '"':
                in_dq = False
                out.append("''")
                i += 1
            else:
                i += 1
        elif ch == "\\" and i + 1 < n:
            out.append(seg[i:i + 2])
            i += 2
        elif ch == "'":
            in_sq = True
            i += 1
        elif ch == '"':
            in_dq = True
            i += 1
        else:
            out.append(ch)
            i += 1
    if in_sq or in_dq:
        out.append("''")
    return "".join(out)


def _split_shell_segments(cmd: str) -> list[str]:
    """Split shell command on unquoted separators/subshells while preserving quoted and `${...}` text."""
    segs: list[str] = []
    buf: list[str] = []
    in_sq = in_dq = False
    i, n = 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if in_sq:
            buf.append(ch)
            if ch == "'":
                in_sq = False
            i += 1
        elif in_dq:
            if ch == "\\" and i + 1 < n:
                buf.append(cmd[i:i + 2])
                i += 2
            else:
                buf.append(ch)
                if ch == '"':
                    in_dq = False
                i += 1
        elif ch == "\\" and i + 1 < n:
            buf.append(cmd[i:i + 2])
            i += 2
        elif ch == "'":
            in_sq = True
            buf.append(ch)
            i += 1
        elif ch == '"':
            in_dq = True
            buf.append(ch)
            i += 1
        elif ch == "$" and i + 1 < n and cmd[i + 1] == "{":
            buf.append("${")
            i += 2
            depth = 1
            while i < n and depth > 0:
                c = cmd[i]
                buf.append(c)
                if c == "\\" and i + 1 < n and i + 1 < n:
                    i += 1
                    buf.append(cmd[i])
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                i += 1
        elif cmd.startswith(("&&", "||", "$("), i):
            segs.append("".join(buf))
            buf.clear()
            i += 2
        elif ch in ";|\n`(){}":
            segs.append("".join(buf))
            buf.clear()
            i += 1
        elif ch == "&" and not (i > 0 and cmd[i - 1] in "<>") and not (i + 1 < n and cmd[i + 1] == ">"):
            segs.append("".join(buf))
            buf.clear()
            i += 1
        else:
            buf.append(ch)
            i += 1
    if buf:
        segs.append("".join(buf))
    return segs


def _shell_tokenize(seg: str) -> list[tuple[str, bool]]:
    """Tokenize one shell segment respecting quotes/escapes and splitting redirection operators."""
    tokens: list[tuple[str, bool]] = []
    buf: list[str] = []
    in_sq = in_dq = had_quote = False
    i, n = 0, len(seg)

    def flush() -> None:
        nonlocal had_quote
        if buf or had_quote:
            tokens.append(("".join(buf), had_quote))
            buf.clear()
            had_quote = False

    while i < n:
        ch = seg[i]
        if in_sq:
            if ch == "'":
                in_sq = False
            else:
                buf.append(ch)
            i += 1
        elif in_dq:
            if ch == "\\" and i + 1 < n:
                nxt = seg[i + 1]
                buf.append(nxt if nxt in ('"', "\\", "$", "`") else "\\" + nxt)
                i += 2
            elif ch == '"':
                in_dq = False
                i += 1
            else:
                buf.append(ch)
                i += 1
        elif ch in " \t\r\n":
            flush()
            i += 1
        elif ch == "\\" and i + 1 < n:
            buf.append(seg[i + 1])
            i += 2
        elif ch == "'":
            in_sq = True
            had_quote = True
            i += 1
        elif ch == '"':
            in_dq = True
            had_quote = True
            i += 1
        elif ch in "<>" or (ch.isdigit() and i + 1 < n and seg[i + 1] in "<>") or (ch == "&" and i + 1 < n and seg[i + 1] == ">"):
            flush()
            j = i + 1
            while j < n and seg[j] in "<>&|":
                j += 1
            tokens.append((seg[i:j], False))
            i = j
        else:
            buf.append(ch)
            i += 1
    flush()
    return tokens


_HEADLESS_VALUE_FLAGS = {
    "-C", "-m", "-s", "-c", "-p", "-i", "-o", "--cd", "--model", "--sandbox", "--config",
    "--profile", "--image", "--output-last-message", "--add-dir", "--color",
}


def _strip_heredocs(cmd: str) -> str:
    """Drop POSIX heredoc bodies strictly using full-line delimiters (`<<-` allows leading tabs only)."""
    op_rx = re.compile(r"""(?<!<)<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|([A-Za-z0-9_.-]+))""")
    lines = cmd.split("\n")
    out: list[str] = []
    i, n = 0, len(lines)
    in_sq = in_dq = False
    while i < n:
        line = lines[i]
        pending: list[tuple[str, str]] = []
        buf: list[str] = []
        j, m = 0, len(line)
        while j < m:
            ch = line[j]
            if in_sq:
                buf.append(ch)
                if ch == "'":
                    in_sq = False
                j += 1
            elif in_dq:
                if ch == "\\" and j + 1 < m:
                    buf.append(line[j:j + 2])
                    j += 2
                else:
                    buf.append(ch)
                    if ch == '"':
                        in_dq = False
                    j += 1
            elif ch == "\\" and j + 1 < m:
                buf.append(line[j:j + 2])
                j += 2
            elif ch == "'":
                in_sq = True
                buf.append(ch)
                j += 1
            elif ch == '"':
                in_dq = True
                buf.append(ch)
                j += 1
            elif ch == "<":
                hm = op_rx.match(line, j)
                if hm:
                    dash = hm.group(1)
                    delim = hm.group(2) or hm.group(3) or hm.group(4) or ""
                    if delim:
                        pending.append((dash, delim))
                    buf.append(" ")
                    j = hm.end()
                    continue
                buf.append(ch)
                j += 1
            else:
                buf.append(ch)
                j += 1
        out.append("".join(buf))
        i += 1
        for dash, delim in pending:
            while i < n:
                body_line = lines[i].rstrip("\r")
                i += 1
                cand = body_line.lstrip("\t") if dash == "-" else body_line
                if cand == delim:
                    break
    return "\n".join(out)


def _shell_skill_reads(raw_seg: str) -> list[str]:
    """Return skill slugs referenced as exact input file arguments of a read command segment."""
    tokens = _shell_tokenize(raw_seg)
    slugs: list[str] = []
    idx = 0
    while idx < len(tokens):
        tok, is_q = tokens[idx]
        if not is_q and (re.match(r"^[A-Za-z_]\w*=", tok) or tok in PREFIX_WORDS):
            idx += 1
            if not is_q and tok == "timeout" and idx < len(tokens):
                idx += 1
            continue
        break
    cmd_name = ""
    if idx < len(tokens):
        cmd_name = os.path.basename(tokens[idx][0])
        idx += 1  # skip command token itself (cat, head, tail, sed, bat, nl)
    is_sed = cmd_name == "sed"
    saw_sed_script = False
    skip_next = False
    while idx < len(tokens):
        tok, is_q = tokens[idx]
        idx += 1
        if skip_next:
            skip_next = False
            continue
        if not is_q:
            if _OUT_REDIR_TOK.match(tok) or tok in ("<<<", "<<", "-o", "--out", "--output"):
                skip_next = True
                continue
            if tok == "<":
                continue
            if is_sed and tok in ("-e", "--expression", "-f", "--file"):
                saw_sed_script = True
                skip_next = True
                continue
            if is_sed and (tok.startswith(("--expression=", "--file=")) or (len(tok) > 2 and tok[:2] in ("-e", "-f"))):
                saw_sed_script = True
                continue
            if tok.startswith("-"):
                continue
        if is_sed and not saw_sed_script:
            saw_sed_script = True
            continue
        m_sk = SKILL_PATH_RX.search(tok.replace("\\", "/"))
        if m_sk:
            slugs.append(m_sk.group(1))
    return slugs


def _unwrap_shell_c(raw_seg: str) -> str | None:
    """Return the script string passed to `bash|zsh|sh -*c ...`, allowing flags, trailing args and redirections."""
    tokens = _shell_tokenize(raw_seg)
    idx = 0
    while idx < len(tokens):
        tok, is_q = tokens[idx]
        if not is_q and (re.match(r"^[A-Za-z_]\w*=", tok) or tok in PREFIX_WORDS):
            idx += 1
            if not is_q and tok == "timeout" and idx < len(tokens):
                idx += 1
            continue
        break
    if idx >= len(tokens):
        return None
    cmd_tok, cmd_q = tokens[idx]
    if cmd_q or os.path.basename(cmd_tok) not in ("bash", "zsh", "sh"):
        return None
    idx += 1
    skip_next = False
    c_mode = False
    while idx < len(tokens):
        tok, is_q = tokens[idx]
        idx += 1
        if skip_next:
            skip_next = False
            continue
        if not is_q and (_OUT_REDIR_TOK.match(tok) or tok in ("<", "<<", "<<<")):
            skip_next = True
            continue
        if c_mode:
            return tok
        if not is_q:
            if tok == "--":
                return None
            if tok in ("-o", "+o", "-O", "+O"):
                skip_next = True
                continue
            if tok.startswith("-") and not tok.startswith("--"):
                if "c" in tok[1:]:
                    c_mode = True
                continue
            if tok.startswith("--"):
                continue
        return None
    return None


def _command_segments(cmd: str, depth: int = 0) -> list[tuple[list[str], str]]:
    """Return (peeled_tokens, raw_segment) pairs with heredocs, comments, and quoted splits handled safely."""
    cmd = _strip_heredocs(cmd)
    cmd = _strip_shell_comments(cmd)
    segs: list[tuple[list[str], str]] = []
    for raw_seg in _split_shell_segments(cmd):
        if depth < 3:
            inner = _unwrap_shell_c(raw_seg)
            if inner is not None:
                segs.extend(_command_segments(inner, depth + 1))
                continue
        toks = peel(_collapse_quotes(raw_seg).split())
        if toks:
            segs.append((toks, raw_seg))
    return segs


def command_heads(cmd: str) -> list[list[str]]:
    """Token lists, one per command in a shell string, wrappers peeled; quoted text and heredocs dropped
    (except the script of `bash -c '...'`, which is unwrapped first)."""
    return [toks for toks, _ in _command_segments(cmd)]


def _segment_args(raw_seg: str) -> list[tuple[str, bool]]:
    args_only: list[tuple[str, bool]] = []
    skip_next = False
    for tok, is_q in _shell_tokenize(raw_seg):
        if skip_next:
            skip_next = False
            continue
        if not is_q and (_OUT_REDIR_TOK.match(tok) or tok in ("<", "<<", "<<<")):
            skip_next = True
            continue
        args_only.append((tok, is_q))
    return args_only


def _headless_context(args_only: list[tuple[str, bool]]) -> tuple[int, bool]:
    idx = 0
    while idx < len(args_only):
        tok, is_q = args_only[idx]
        if not is_q and (re.match(r"^[A-Za-z_]\w*=", tok) or tok in PREFIX_WORDS):
            idx += 1
            continue
        break
    sideby_target = ""
    if idx + 3 < len(args_only) and args_only[idx][0] == "sideby" and args_only[idx + 1][0] == "run":
        for j in range(idx + 2, len(args_only)):
            if not args_only[j][1] and args_only[j][0] == "--":
                sideby_target = " ".join(t for t, _ in args_only[idx + 2:j])
                idx = j + 1
                break
    is_codex_cli = (
        (idx < len(args_only) and os.path.basename(args_only[idx][0]) == "codex")
        or "codex" in sideby_target.lower()
    )
    return idx, is_codex_cli


def _exec_subcmd(args_only: list[tuple[str, bool]], idx: int) -> str | None:
    for k in range(idx, len(args_only)):
        tok, _ = args_only[k]
        if tok in ("exec", "e") and (k == idx or (k == idx + 1 and os.path.basename(args_only[idx][0]) == "codex")):
            j = k + 1
            skip_val = False
            while j < len(args_only):
                sub, _ = args_only[j]
                j += 1
                if skip_val:
                    skip_val = False
                    continue
                if sub in _HEADLESS_VALUE_FLAGS:
                    skip_val = True
                    continue
                if sub.startswith("-"):
                    continue
                return sub
    return None


def _is_resumed_headless(args_only: list[tuple[str, bool]]) -> bool:
    idx, is_codex_cli = _headless_context(args_only)
    resume_flags = ("--resume", "--continue", "-r") if is_codex_cli else ("--resume", "--continue", "-r", "-c")
    for k in range(idx, len(args_only)):
        tok, is_q = args_only[k]
        if not is_q and (tok in resume_flags or tok.startswith("--resume=")):
            return True
    sub = _exec_subcmd(args_only, idx)
    return sub in ("resume", "fork")


def _other_job(title: str, prompt: str) -> bool:
    """The call fixes, researches or builds something, or reviews work that is not code."""
    opening = prompt[:120]
    if any(REVIEW_OTHER_JOB_RX.search(REVIEW_NEGATED_FIX_RX.sub("", x)) for x in (title, opening)):
        return True
    head = title + "\n" + opening
    return bool(REVIEW_NOT_CODE_RX.search(head) and not REVIEW_CODE_RX.search(head))


def is_review_request(prompt: str, title: str = "", read_only: bool = False) -> bool:
    """A request to find problems in a code change without fixing them."""
    return bool(not _other_job(title, prompt)
                and REVIEW_PROMPT_RX.search(title + "\n" + prompt[:REVIEW_HEAD_CHARS])
                and (read_only or REVIEW_RO_RX.search(prompt)))


def _heredocs(cmd: str):
    """(opening line without the operator, body) of each heredoc, scanning line by line."""
    lines, i = cmd.split("\n"), 0
    while i < len(lines):
        line, i = lines[i], i + 1
        for m in HEREDOC_OP_RX.finditer(line[:2000]):
            body = []
            while i < len(lines) and lines[i].strip() != m.group(1):
                body.append(lines[i])
                i += 1
            i += 1
            yield line[:m.start()] + " " + line[m.end():], "\n".join(body)[:MAX_PROMPT_CHARS]


def _prompt_key(r: dict, path: str) -> str:
    p = os.path.expanduser(path)
    if not os.path.isabs(p) and "$" not in p and r.get("cwd"):
        p = os.path.join(os.path.expanduser(str(r["cwd"])), p)
    return os.path.normpath(p)


def note_prompt_file(r: dict, path: str, body) -> None:
    """Remember a file this session wrote, in memory, so a review sent as `codex exec - < brief.md` is recognised.
    finish() drops it: prompt text never reaches a row."""
    if path and isinstance(body, str):
        r["_written"][_prompt_key(r, path)] = body[:MAX_PROMPT_CHARS]


def _written_text(r: dict, path: str) -> str:
    key = _prompt_key(r, path)
    if key in r["_written"]:
        return r["_written"][key]
    if os.path.isabs(os.path.expanduser(path)) and "$" not in path:
        return ""
    # `$S/q.md` or a relative path: the directory is unknown, so the file name decides.
    same = [v for k, v in r["_written"].items() if os.path.basename(k) == os.path.basename(key)]
    return same[-1] if same else ""


def _piped_prompt(r: dict, cmd: str, raw_seg: str) -> str:
    """Prompt text the segment reads from a file, a pipe or a stdin heredoc, as far as this session wrote it."""
    out = [_written_text(r, next(g for g in m.groups() if g)) for m in PROMPT_FILE_RX.finditer(raw_seg)]
    words = raw_seg.split()[:2]
    for line in cmd.split("\n"):
        if words and all(w in line for w in words):
            out += [_written_text(r, m) for m in re.findall(r"\bcat\s+[\"']?([^\s\"'<>|;&()]{1,400})[\"']?\s*\|[^;&|\n]*"
                                                             + re.escape(words[0]), line[:2000])]
    for line, body in _heredocs(cmd):
        if words and all(w in line for w in words):
            out.append(body)
    return "\n".join(x for x in out if x)


def _has_headless_review_intent(r: dict, cmd: str, raw_seg: str, args_only: list[tuple[str, bool]],
                                is_direct_rev: bool) -> bool:
    if is_direct_rev:
        return True
    text = " ".join(tok for tok, _ in args_only)
    quoted = " ".join(tok for tok, is_q in args_only if is_q and not re.match(r"[/~$.]\S*$", tok))
    read_only = bool(re.search(r"(?:-s|--sandbox)[= ]read-only|--mode[= ]plan|review-loop\.mjs\s+consult\b", text))
    return is_review_request("\n".join(x for x in (_piped_prompt(r, cmd, raw_seg), quoted) if x), read_only=read_only)


def _add_rev_reason(r: dict, key: str) -> None:
    reasons = r.setdefault("_rev_reasons", set())
    reasons.add(key)
    r["_fresh_review"] = True


def fail_tool_call(r: dict, call_id: str | None) -> None:
    if not call_id:
        return
    reasons = r.get("_rev_reasons")
    if isinstance(reasons, set):
        reasons.discard(f"call:{call_id}")
        if not reasons:
            r.pop("_fresh_review", None)


def shell_command(r: dict, cmd, call_id: str | None = None) -> None:
    if isinstance(cmd, list):
        parts = [str(x) for x in cmd]
        extracted = None
        if len(parts) >= 3 and os.path.basename(parts[0]) in ("bash", "zsh", "sh"):
            j = 1
            while j < len(parts):
                pt = parts[j]
                if pt == "--":
                    break
                if pt in ("-o", "+o", "-O", "+O"):
                    j += 2
                    continue
                if pt.startswith("-") and not pt.startswith("--") and "c" in pt[1:]:
                    if j + 1 < len(parts):
                        extracted = parts[j + 1]
                    break
                if pt.startswith("-"):
                    j += 1
                    continue
                break
        cmd = extracted if extracted is not None else " ".join(parts)
    if not isinstance(cmd, str) or not cmd:
        return
    found = set()
    for line, body in _heredocs(cmd):
        if WRITE_HEAD_RX.search(line):
            m = re.search(r">\s*[\"']?([^\s\"'<>|;&]{1,400})|\btee\s+(?:-a\s+)?[\"']?([^\s\"'<>|;&]{1,400})", line)
            if m:
                note_prompt_file(r, m.group(1) or m.group(2), body)
    for m in list(re.finditer(r"(?m)(?:^|[;&])\s*(\w{1,40})=[\"']?([^\s\"';&|]{1,400}review-loop\.mjs)", cmd))[:5]:
        cmd = re.sub(rf"\$(?:{m.group(1)}\b|\{{{m.group(1)}\}})", lambda _m, v=m.group(2): v, cmd)  # RL=<path>; node "$RL"
    # The wrappers stand for the command they run, whatever path or quotes they are called with.
    cmd = re.sub(r"(?:\b(?:zsh|bash|sh)\s+)?[\"']?(?<![\w./~$}{-])[\w./~$}{-]{0,400}codex-exec\.zsh[\"']?(?=\s|$)", "codex exec", cmd)
    cmd = re.sub(r"[\"']?(?<![\w./~$}{-])[\w./~$}{-]{0,400}/review-loop\.mjs[\"']?(?=\s|$)", "review-loop.mjs", cmd)
    snippet = _strip_heredocs(cmd)[:4000]
    clean = _strip_shell_comments(snippet)
    if OWN_RUN.search(clean):
        r["self_audit"] = True
    segs = _command_segments(clean)
    seen_skills: set[str] = set()
    for toks, raw_seg in segs:
        head = " ".join(toks)
        for k, rx in HEAD_TAGS.items():
            if k not in found and rx.match(head):
                found.add(k)
        if EXPLORE_HEAD.match(head):
            r["explore"] += 1
        if FILE_READ_HEAD.match(head):
            for slug in _shell_skill_reads(raw_seg):
                if slug not in seen_skills:
                    seen_skills.add(slug)
                    _record_skill(r, slug)
        is_seg_headless = bool(HEAD_TAGS["headless"].match(head))
        args_only = _segment_args(raw_seg) if is_seg_headless else []
        idx_h = _headless_context(args_only)[0] if args_only else 0
        is_exec_review = bool(args_only and _exec_subcmd(args_only, idx_h) == "review")
        loop = re.match(r"^(?:node\s+)?review-loop\.mjs\s+(run|consult)\b", head)
        is_consult = bool(loop and loop.group(1) == "consult")
        is_seg_direct_rev = not re.search(r"\s(?:--help|-h)\b", head) and (
            is_exec_review or bool(re.match(r"^codex review\b", head)) or bool(loop and not is_consult))
        if is_seg_headless or is_seg_direct_rev or is_consult:
            if not args_only:
                args_only = _segment_args(raw_seg)
            if not _is_resumed_headless(args_only) and _has_headless_review_intent(
                    r, cmd, raw_seg, args_only, is_seg_direct_rev):
                _add_rev_reason(r, f"call:{call_id}" if call_id else "shell")
        if HEAD_TAGS["screenshot"].match(head) or any(t in OUTPUT_FLAGS for t in toks):
            r["_images"].update(os.path.basename(t) for t in toks if t.lower().endswith(IMAGE_EXT))
    for k in found:
        r["tools"]["bash:" + k] += 1


def is_screenshot_call(name: str, args: dict) -> bool:
    """Screenshot-named tools and computer-use screenshot actions; Figma design screenshots are not checks."""
    n = name.lower()
    if "figma" in n:
        return False
    if any(w in n for w in ("screenshot", "screencapture", "capture_screen")):
        return True
    if str(args.get("action", "")).lower() in ("screenshot", "zoom"):
        return True
    # A desktop/browser observation in image mode is a screenshot; image *generation* tools are not.
    if args.get("mode") == "image" and any(w in n for w in ("browser", "computer", "chrome", "app_state", "window")):
        return True
    for a in args.get("actions") or []:  # browser_batch-style nested calls
        if isinstance(a, dict) and is_screenshot_call(str(a.get("name", "")), a.get("input") or {}):
            return True
    inner = args.get("tool_input")
    if args.get("tool_name"):  # Grok use_tool wrapper
        return is_screenshot_call(str(args["tool_name"]), inner if isinstance(inner, dict) else {})
    return False


def patch_files(text: str) -> list[str]:
    return re.findall(r"^\*\*\* (?:Update|Add|Delete) File: (.+?)\s*$", text, re.M)


def parse_args(args) -> dict:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {"_raw": args}
    return args if isinstance(args, dict) else {}


def _is_isolated_subagent(name: str, args: dict, stype: str) -> bool:
    """True only when a spawned subagent starts without inheriting parent conversation context."""
    if stype.strip().lower() == "fork":
        return False
    fork_val = args.get("fork")
    if isinstance(fork_val, bool):
        if fork_val:
            return False
    elif isinstance(fork_val, str) and fork_val.strip().lower() not in ("", "false", "0", "none"):
        return False
    if name in ("spawn_agent", "spawn_subagent"):
        if "task_name" in args or "target_name" in args:
            # Codex multi_agents_v2 rejects fork_context and fork_turns:"0"; only fork_turns="none" is isolated.
            if "fork_context" in args:
                return False
            ft = args.get("fork_turns")
            return isinstance(ft, str) and ft.strip().lower() == "none"
        # Codex v1 rejects fork_turns; isolated only when fork_context is omitted or False.
        if "fork_turns" in args:
            return False
        return args.get("fork_context") in (None, False)
    fc = args.get("fork_context")
    if fc is True or (isinstance(fc, str) and fc.strip().lower() == "true"):
        return False
    if "fork_turns" in args and args.get("fork_turns") is not None:
        return str(args.get("fork_turns")).strip().lower() == "none"
    return True


def tool_call(r: dict, name: str, args, call_id: str | None = None) -> None:
    """Count one tool call; tag shell commands, edits, exploration, screenshots and worktrees."""
    r["tools"][name] += 1
    args = parse_args(args)
    if name in EDIT_TOOLS:
        r["_edit_seen"] = True
    elif not r.get("_edit_seen"):  # what came before the first file edit: asking, skills, plan mode
        if name in ASK_USER_TOOLS:
            r["_pre_edit"].add("ask")
        elif name == "Skill":
            r["_pre_edit"].add("Skill:" + str(args.get("skill", ""))[:40])
        elif name in ("enter_plan_mode", "exit_plan_mode"):
            r["_pre_edit"].add("cmd:plan")
    if name in ("enter_plan_mode", "exit_plan_mode"):
        r["modes"]["plan"] += 1
    if name in ("Skill",):
        r["tools"]["Skill:" + str(args.get("skill", ""))[:40]] += 1
    if name in ("Agent", "Task"):
        r["tools"]["Agent:" + str(args.get("subagent_type", "general"))[:30]] += 1
    elif name == "invoke_subagent":
        sub_specs = [x for x in (args.get("Subagents") or []) if isinstance(x, dict)] or [args]
        for spec in sub_specs:
            r["tools"]["Agent:" + str(spec.get("TypeName") or "general")[:30]] += 1
    if name in ("Agent", "Task", "invoke_subagent", "spawn_agent", "spawn_subagent"):
        spec_list = (
            ([x for x in (args.get("Subagents") or []) if isinstance(x, dict)] or [args])
            if name == "invoke_subagent" else [args]
        )
        for spec in spec_list:
            stype = str(spec.get("subagent_type") or spec.get("TypeName") or spec.get("Role")
                        or spec.get("agent_type") or spec.get("role") or "")
            sprompt = str(spec.get("prompt") or spec.get("Prompt") or spec.get("message") or "")
            title = " ".join(str(spec[k]) for k in ("description", "Description", "Role", "task_name") if spec.get(k))
            if _is_isolated_subagent(name, spec, stype) and not spec.get("resume") and (
                (REVIEW_AGENT_RX.search(" ".join((stype, str(spec.get("Role") or ""), str(spec.get("task_name") or "")))) and not _other_job(title, sprompt))
                or is_review_request(sprompt, title)
            ):
                _add_rev_reason(r, f"call:{call_id}" if call_id else "subagent")
    if name in SHELL_TOOLS:
        shell_command(r, args.get("command") or args.get("cmd") or args.get("CommandLine") or args.get("_raw"),
                      call_id=call_id)
    elif name == "apply_patch":
        patch = str(args.get("_raw") or args.get("input") or args.get("patch") or "")
        r["_edited"].update(patch_files(patch))
        for m in re.finditer(r"(?m)^\*\*\* Add File: (.+)\n((?:\+.*(?:\n|$))*)", patch):
            note_prompt_file(r, m.group(1).strip(), re.sub(r"(?m)^\+", "", m.group(2)))
    if name == "EnterWorktree":
        r["tools"]["bash:worktree"] += 1
    target = str(args.get("file_path") or args.get("path") or args.get("Path") or args.get("AbsolutePath")
                 or args.get("TargetFile") or args.get("target_file") or args.get("notebook_path") or "")
    if name in EDIT_TOOLS and target:
        r["_edited"].add(target)
        note_prompt_file(r, target, next((args[k] for k in ("content", "CodeContent", "file_text", "contents")
                                          if isinstance(args.get(k), str)), None))
    if name in EXPLORE_TOOLS:
        r["explore"] += 1
        if name not in EDIT_TOOLS and target:
            norm_t = target.replace("\\", "/")
            m_sk = SKILL_PATH_RX.search(norm_t)
            if m_sk:
                _record_skill(r, m_sk.group(1))
            elif args.get("IsSkillFile") is True and os.path.basename(norm_t) == "SKILL.md":
                slug = os.path.basename(os.path.dirname(norm_t))
                if re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$", slug):
                    _record_skill(r, slug)
    if is_screenshot_call(name, args):
        r["tools"]["bash:screenshot"] += 1
        r["_images"].update(os.path.basename(str(v)) for k, v in args.items()
                            if k in ("path", "Path", "AbsolutePath", "TargetFile", "filePath", "file_path",
                                     "filename", "savePath", "output")
                            and str(v).lower().endswith(IMAGE_EXT))
    elif target.lower().endswith(IMAGE_EXT) and os.path.basename(target) in r["_images"]:
        r["tools"]["bash:screenshot"] += 1  # reading back an image this session produced


JS_TOOL = re.compile(r"\btools\.(\w+)\s*\(")
JS_QUOTED = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`""", re.S)
JS_KV = re.compile(r"""\b(\w+)\s*:\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)""")


def js_string(lit: str) -> str:
    if lit.startswith('"'):
        try:
            return json.loads(lit)
        except ValueError:
            pass
    return lit[1:-1].replace("\\n", "\n").replace("\\'", "'").replace('\\"', '"')


def js_call_args(code: str, start: int) -> dict:
    """String-valued keys of the object literal passed to one tools.<name>({...}) call (best effort)."""
    seg = code[start:start + 2000]
    end = seg.find("})")
    seg = seg[:end if end >= 0 else len(seg)]
    return {k: js_string(v) for k, v in JS_KV.findall(seg)}


def codex_code_cell(r: dict, code: str, call_id: str | None = None) -> None:
    """Codex code mode: one `exec` call runs JS that calls tools.<name>(...). Each nested call goes through
    tool_call, so shell tags, exploration, edits and screenshots are counted as for a direct call."""
    quoted = [m.span() for m in JS_QUOTED.finditer(code) if not (m[0][0] == "`" and "${" in m[0])]
    starts = [a for a, _ in quoted]

    def is_text(pos: int) -> bool:
        k = bisect.bisect_right(starts, pos) - 1
        return k >= 0 and pos < quoted[k][1]
    calls = [m for m in JS_TOOL.finditer(code) if not is_text(m.start())]
    if not calls:
        r["tools"]["exec"] += 1
        return
    for m in calls:
        name, args = m.group(1), js_call_args(code, m.end())
        if name == "apply_patch":
            args = {"_raw": code}
        tool_call(r, name, args, call_id=call_id)


def new_row(host: str, path: str) -> dict:
    return dict(host=host, path=path, account=account_of(path, host), kind="human", entry=None, cwd=None,
                start=None, end=None, prompts=0, prompt_chars=0, corrections=0, compactions=0, interrupts=0,
                denials=0, tools=collections.Counter(), cmds=collections.Counter(), efforts=collections.Counter(),
                models=collections.Counter(), modes=collections.Counter(), corr_cats=collections.Counter(),
                explore=0, shape=None, first_done_when=False, _edited=set(), _images=set(), _pre_edit=set(),
                _rev_reasons=set(), _written={})


def add_prompt(r: dict, s: str) -> None:
    """Count one typed prompt; only derived fields are kept, never the text."""
    r["prompts"] += 1
    r["prompt_chars"] += len(s)
    if r["prompts"] == 1:
        r["shape"] = prompt_shape(s)
        r["first_done_when"] = bool(DONE_WHEN.search(s[:1000]))
        if HANDOFF.search(s[:2000]):
            r["handoff"] = True  # continues another session from a written brief (sideby handoff)
        head = s.lstrip()
        if DISPATCHED.match(head):
            r["dispatched"] = True
        if (SELF_MARKER and head.startswith(SELF_MARKER)) or OWN_RUN.search(head[:400]):
            r["self_audit"] = True
        if re.match(r"^/(?:[\w.-]+:)?code-review(?:\s|$)", head):
            _add_rev_reason(r, "prompt:code-review")
    if CORRECT.search(s[:400]):
        r["corrections"] += 1
        r["corr_cats"][next((k for k, rx in CORR_CATS.items() if rx.search(s[:400])), "other")] += 1


def prompt_shape(s: str) -> str | None:
    """Hash of the normalised start of a prompt (digits, paths and spacing folded); None when too short."""
    norm = re.sub(r"\s+", " ", re.sub(r"\S*/\S*", "/", re.sub(r"\d+", "0", s.lower()))).strip()
    if len(norm) < SHAPE_MIN:
        return None
    return hashlib.sha1(norm[:SHAPE_CHARS].encode("utf-8")).hexdigest()[:10]


def finish(r: dict) -> dict:
    """Turn working sets into counts and reduce paths, so the row is plain JSON with no absolute path.

    `repo` is the reduced repository label; `cwd_id` and `repo_id` are short hashes of the full working
    directory and repository identity, so equal names in different places stay apart."""
    edited = r.pop("_edited", ()) or ()
    cwd_raw = r.get("cwd")
    cwd_exp = os.path.expanduser(str(cwd_raw)) if cwd_raw else None
    norm_edited = set()
    for f in edited:
        p = os.path.expanduser(str(f)).strip()
        if not p:
            continue
        if cwd_exp and not os.path.isabs(p):
            p = os.path.join(cwd_exp, p)
        norm_edited.add(os.path.normpath(p))
    r["edited_files"] = len(norm_edited)
    r.pop("_images", None)
    r.pop("_edit_seen", None)
    r.pop("_rev_reasons", None)
    r.pop("_written", None)
    if r.pop("_fresh_review", False):
        r["fresh_review"] = True
    r["pre_edit"] = sorted(r.pop("_pre_edit", ()) or ())[:20]
    cwd = r.get("cwd")
    if cwd:
        cwd = os.path.expanduser(str(cwd))
        if worktree_root(cwd)[1] and not r["tools"].get("bash:worktree"):
            r["tools"]["bash:worktree"] += 1  # the session ran inside a worktree checkout
        repo = os.path.expanduser(repo_identity(cwd))
        r["cwd_id"], r["repo_id"] = short_hash(cwd), short_hash(repo)
        checkout = checkout_root(cwd)
        r["checkout_id"] = short_hash(checkout)  # worktrees and clones stay apart
        remote = remote_identity(repo) or remote_identity(main_checkout(checkout))
        if remote:
            r["remote_id"] = short_hash(remote)  # clones of one remote share it; the URL is never stored
        r["repo"] = tilde(repo)
        edit_checkouts = checkouts_edited(norm_edited, cwd, remote or repo)
        if edit_checkouts:
            r["edit_checkouts"] = edit_checkouts
            if not r["tools"].get("bash:worktree") and any(worktree_root(f) == (repo, True) for f in norm_edited):
                r["tools"]["bash:worktree"] += 1  # started in the main checkout, edited in a worktree
        elif norm_edited and not any(
                f.startswith((cwd.rstrip("/") + "/", checkout.rstrip("/") + "/", repo.rstrip("/") + "/")) for f in norm_edited):
            r["edits_elsewhere"] = True  # only wrote outside its project: scratch files, notes, another repository
    r["path"], r["cwd"] = tilde(r["path"]), tilde(cwd) if cwd else None
    return r


def checkouts_edited(edited, cwd: str, project: str, limit: int = 500) -> list[str]:
    """Hashed checkouts of the files a session edited that belong to its own project: a session that
    entered a worktree (EnterWorktree, or `git worktree add` then edits there) is placed in that worktree,
    not the directory it started in. Relative paths resolve against cwd; files outside any checkout or in
    another project are skipped. Empty when nothing qualifies (the session's own checkout_id then applies)."""
    out = set()
    for f in list(edited)[:limit]:
        p = os.path.expanduser(str(f))
        c = file_checkout(p if os.path.isabs(p) else os.path.join(cwd, p))
        if c and project_identity(c) == project:
            out.add(short_hash(c))
    return sorted(out)


def short_hash(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]


def account_of(path: str, host: str) -> str:
    """The per-account root directory name (e.g. `.claude`, `.codex-2`, `.gemini/antigravity-cli`), or `custom`."""
    parts = path.split(os.sep)
    if host == "agy":
        for i, part in enumerate(parts[:-1]):
            if part.startswith(".gemini") and parts[i + 1] in ("antigravity-cli", "antigravity", "antigravity-ide"):
                return f"{part}/{parts[i + 1]}"
        for i, part in enumerate(parts[:-1]):
            if part.startswith(".gemini") and parts[i + 1].startswith("antigravity"):
                return f"{part}/{parts[i + 1]}"
        return "custom"
    prefix = "." + host
    for part in parts:
        if part.startswith(prefix):
            return part
    return "custom"


def iso(ts) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        secs = ts / 1000 if ts > 1e11 else ts
        return datetime.fromtimestamp(secs, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    return str(ts)


def stamp(r: dict, ts) -> None:
    ts = iso(ts)
    if ts:
        r["start"] = r["start"] or ts
        r["end"] = ts


def epoch(ts) -> float | None:
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def in_window(r: dict, cutoff: float) -> bool:
    """A session belongs to the window when its last event is on or after the cutoff.

    File mtime only pre-filters: a resume, sync or copy touches the file without new events.
    A session that started before the cutoff and ran into it is kept and marked spansCutoff,
    so its totals include some turns from before the window. Without timestamps the mtime
    pre-filter stands.
    """
    end = epoch(r.get("end"))
    if end is None:
        return True
    if end < cutoff:
        return False
    start = epoch(r.get("start"))
    if start is not None and start < cutoff:
        r["spansCutoff"] = True
    return True


# ---------------------------------------------------------------- Claude Code

CLAUDE_HUMAN = ("cli", "claude-vscode", "claude-desktop")
# User entries the harness writes (skill bodies, caveats, background-task notices), not typed by a person.
CLAUDE_INJECTED = ("<system-reminder>", "<local-command-stdout>", "Caveat:", "<local-command-caveat>",
                   "<task-notification>", "Base directory for this skill")
# Known script/SDK entrypoints. Anything else (missing or new) is "unknown": neither human nor headless.
CLAUDE_HEADLESS = ("sdk-cli", "sdk-ts", "sdk-py", "claude-code-github-action")


def claude_human_text(content) -> str | None:
    """Text the human typed in a Claude user entry, or None for tool results / injected context."""
    if isinstance(content, str):
        s = content
    elif isinstance(content, list):
        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        if not parts or any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        s = "\n".join(parts)
    else:
        return None
    s = s.strip()
    if not s or s.startswith(CLAUDE_INJECTED):
        return None
    return s


def claude(path: str) -> dict:
    r = new_row("claude", path)
    sidechain = "/subagents/" in path
    sys_ts = []
    # Idle gaps (ctx-compact-before-break): last assistant entry -> next typed prompt, and whether a /compact
    # or compaction boundary came after that entry with the idle time still >= the gap after it. A /compact
    # command or a boundary not marked trigger=auto is the user's /compact; an auto boundary is counted apart.
    gap = IDLE_GAP_MINUTES * 60 if IDLE_GAP_MINUTES else None
    last_asst = compact_at = None
    by_user = False
    gaps = gaps_compacted = gaps_auto = 0
    with open(path, "rb") as f:
        for raw in f:
            if raw.startswith(b'{"type":"') and not raw.startswith((b'{"type":"user"', b'{"type":"assistant"', b'{"type":"system"')):
                if raw.startswith((b'{"type":"mode"', b'{"type":"permission-mode"')):
                    try:
                        d = json.loads(raw)
                    except ValueError:  # truncated line: skip it, keep the session
                        continue
                    r["modes"][d.get("mode") or d.get("permissionMode")] += 1
                continue
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            t = d.get("type")
            if t in ("mode", "permission-mode"):
                r["modes"][d.get("mode") or d.get("permissionMode")] += 1
                continue
            if t not in ("user", "assistant", "system"):
                continue
            # Only user/assistant entries (prompts, replies, tool calls and results) set the session's span:
            # system lines such as "Remote Control disconnected" or an away summary can land days later.
            if t == "system":
                sys_ts.append(d.get("timestamp"))
            else:
                stamp(r, d.get("timestamp"))
            sidechain = sidechain or bool(d.get("isSidechain"))
            r["entry"] = r["entry"] or d.get("entrypoint")
            r["cwd"] = r["cwd"] or d.get("cwd")
            if d.get("permissionMode") and d["permissionMode"] not in r["modes"]:
                r["modes"][d["permissionMode"]] += 1
            if t == "system":
                if d.get("subtype") in ("compact_boundary", "microcompact_boundary"):
                    r["compactions"] += 1
                if d.get("subtype") == "compact_boundary" and last_asst is not None:
                    compact_at = epoch(iso(d.get("timestamp"))) or compact_at
                    by_user = by_user or (d.get("compactMetadata") or {}).get("trigger") != "auto"
                continue
            msg = d.get("message") or {}
            if t == "assistant":
                last_asst, compact_at, by_user = epoch(iso(d.get("timestamp"))), None, False
                if d.get("effort"):
                    r["efforts"][d["effort"]] += 1
                if msg.get("model") and msg["model"] != "<synthetic>":
                    r["models"][msg["model"]] += 1
                for b in msg.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        tool_call(r, b.get("name", ""), b.get("input") or {}, call_id=b.get("id"))
                continue
            if d.get("isCompactSummary") or d.get("isMeta"):
                continue
            c = msg.get("content")
            if isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        txt = json.dumps(b.get("content"), ensure_ascii=False)[:300]
                        denied = "user doesn't want to proceed" in txt or ("permission" in txt and "denied" in txt)
                        if denied:
                            r["denials"] += 1
                        if b.get("is_error") is True or denied:
                            fail_tool_call(r, b.get("tool_use_id"))
            s = claude_human_text(c)
            if s is None:
                continue
            if "[Request interrupted by user" in s:
                r["interrupts"] += 1
                continue
            m = CMD.search(s)
            if m:
                cmd_name = m.group(1)
                r["cmds"][cmd_name] += 1
                if not r.get("_edit_seen"):
                    r["_pre_edit"].add("cmd:" + cmd_name[:40])
                if cmd_name == "code-review" or cmd_name.endswith(":code-review"):
                    _add_rev_reason(r, "cmd:code-review")
                if cmd_name == "compact":
                    a = CMD_ARGS.search(s)
                    if a and a.group(1).strip():
                        r["compact_focus"] = r.get("compact_focus", 0) + 1  # /compact <what to keep>
                    if last_asst is not None:
                        compact_at, by_user = epoch(iso(d.get("timestamp"))) or compact_at, True
                if r["prompts"] == 0 and "started_by" not in r:
                    r["started_by"] = cmd_name  # /clear and /new open a fresh transcript
                continue
            now = epoch(iso(d.get("timestamp")))
            if gap and last_asst is not None and now is not None and now - last_asst >= gap:
                gaps += 1
                if compact_at is not None and now - compact_at >= gap:
                    gaps_compacted += by_user
                    gaps_auto += not by_user
            last_asst = compact_at = None
            by_user = False
            add_prompt(r, s)
    if gap:
        r["idle_gaps"], r["idle_gaps_compacted"], r["idle_gaps_auto"] = gaps, gaps_compacted, gaps_auto
    if r["end"] is None:  # a transcript with system lines only: their times are all there is
        for ts in sys_ts:
            stamp(r, ts)
    # Session id links a subagent sidechain (<id>/subagents/agent-*.jsonl) to its parent transcript.
    r["sid"] = os.path.splitext(os.path.basename(path))[0]
    if "/subagents/" in path:
        r["parent"] = os.path.basename(path.split("/subagents/")[0])
    if sidechain:
        r["kind"] = "subagent"
    elif r["entry"] in CLAUDE_HUMAN:
        r["kind"] = "human"
    else:
        r["kind"] = "headless" if r["entry"] in CLAUDE_HEADLESS else "unknown"
    return finish(r)


# ---------------------------------------------------------------- Codex

CODEX_HUMAN = ("codex-tui", "codex_cli_rs", "codex_vscode", "Codex Desktop", "codex_work_desktop")
# Script, SDK and host-delegation originators; any other originator is "unknown", as for Claude.
CODEX_HEADLESS = ("codex_exec", "codex_sdk_ts", "codex_sdk_py", "Claude Code")


_CODEX_ERR_PREFIX = re.compile(
    r"(?is)^\s*(?:error\s*:|failed\b|invalid\b|unknown field\b|missing field\b|unsupported\b|permission denied|rejected\b)"
)


def _codex_call_failed(p: dict) -> bool:
    if p.get("status") in ("failed", "error", "incomplete"):
        return True
    out = p.get("output")
    if isinstance(out, dict):
        return out.get("is_error") is True or out.get("success") is False or bool(out.get("error"))
    if isinstance(out, str):
        txt = out.strip()
        if txt.startswith("{"):
            try:
                loaded = json.loads(txt)
                if isinstance(loaded, dict):
                    return (
                        loaded.get("is_error") is True
                        or loaded.get("success") is False
                        or bool(loaded.get("error"))
                    )
            except ValueError:
                pass
        return bool(_CODEX_ERR_PREFIX.match(txt) or re.search(r"Process exited with code (?!0\b)\d+", txt))
    return False


def codex(path: str) -> dict:
    r = new_row("codex", path)
    subagent = False
    own_meta = False
    fallback = []
    with open(path, "rb") as f:
        for raw in f:
            head = raw[:200]
            if not any(k in head for k in (b"session_meta", b"turn_context", b"event_msg", b"response_item", b"compacted")):
                continue
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            t = d.get("type")
            p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
            stamp(r, d.get("timestamp"))
            if t == "session_meta":
                if own_meta:
                    continue  # a fork replays its parent's history, parent session_meta included; the first is its own
                own_meta = True
                r["entry"] = p.get("originator")
                r["cwd"] = p.get("cwd")
                subagent = p.get("thread_source") not in (None, "user")
                r["sid"] = p.get("id")
                if p.get("parent_thread_id"):
                    r["parent"] = p.get("parent_thread_id")
            elif t == "turn_context":
                if p.get("effort"):
                    r["efforts"][p["effort"]] += 1
                if p.get("model"):
                    r["models"][p["model"]] += 1
                sp = p.get("sandbox_policy")
                sandbox = sp.get("type") if isinstance(sp, dict) else sp
                r["modes"][f"approval={p.get('approval_policy')}"] += 1
                r["modes"][f"sandbox={sandbox}"] += 1
                if p.get("approval_policy") == "never" and sandbox == "danger-full-access":
                    r["modes"]["full-access"] += 1  # both in the same turn, not across turns
            elif t == "compacted":
                r["compactions"] += 1
            elif t == "event_msg":
                pt = p.get("type")
                if pt == "user_message":
                    s = str(p.get("message") or "").strip()
                    if s:
                        add_prompt(r, s)
                elif pt == "turn_aborted":
                    r["interrupts"] += 1
                elif pt == "context_compacted":
                    r["compactions"] += 1
            elif t == "response_item" and p.get("type") == "custom_tool_call" and p.get("name") == "exec" \
                    and isinstance(p.get("input"), str):
                cid = p.get("call_id") or p.get("id")
                codex_code_cell(r, p["input"], call_id=cid)
                if p.get("status") in ("failed", "error", "incomplete"):
                    fail_tool_call(r, cid)
            elif t == "response_item" and p.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
                cid = p.get("call_id") or p.get("id")
                tool_call(r, p.get("name") or p.get("type", ""),
                          p.get("arguments") or p.get("input") or p.get("action") or "", call_id=cid)
                if p.get("status") in ("failed", "error", "incomplete"):
                    fail_tool_call(r, cid)
            elif t == "response_item" and p.get("type") in ("function_call_output", "custom_tool_call_output"):
                if _codex_call_failed(p):
                    fail_tool_call(r, p.get("call_id"))
            elif t == "response_item" and p.get("type") == "message" and p.get("role") == "user":
                txt = "\n".join(b.get("text", "") for b in p.get("content") or [] if isinstance(b, dict)).strip()
                if txt and not txt.startswith(CODEX_INJECTED):
                    fallback.append(txt)
    if r["prompts"] == 0:
        # Newer Codex Desktop builds log user input only as response_item messages with role user.
        for s in fallback:
            add_prompt(r, s)
    if subagent:
        r["kind"] = "subagent"
    elif r["entry"] in CODEX_HUMAN:
        r["kind"] = "human"
    else:
        r["kind"] = "headless" if r["entry"] in CODEX_HEADLESS else "unknown"
    return finish(r)


# ---------------------------------------------------------------- Grok

def read_json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def user_query_text(text: str) -> str | None:
    """Human text wrapped in <user_query> (Grok, WorkBuddy); None when the entry is only injected context."""
    parts = [m.strip() for m in USER_QUERY.findall(text)]
    s = "\n".join(p for p in parts if p)
    return s or None


def grok(path: str) -> dict:
    r = new_row("grok", path)
    d = os.path.dirname(path)
    summary = read_json(os.path.join(d, "summary.json"))
    ctx = read_json(os.path.join(d, "prompt_context.json"))
    signals = read_json(os.path.join(d, "signals.json"))
    r["cwd"] = (summary.get("info") or {}).get("cwd") or ctx.get("working_directory")
    stamp(r, summary.get("created_at"))
    compactions = 0
    with open(path, "rb") as f:
        for raw in f:
            try:
                x = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(x, dict):
                continue
            t = x.get("type")
            if t == "assistant":
                if x.get("model_id"):
                    r["models"][x["model_id"]] += 1
                if x.get("reasoning_effort"):
                    r["efforts"][x["reasoning_effort"]] += 1
                for tc in x.get("tool_calls") or []:
                    if isinstance(tc, dict):
                        tool_call(r, tc.get("name", ""), tc.get("arguments") or "", call_id=tc.get("id"))
            elif t == "tool_result":
                if x.get("is_error"):
                    fail_tool_call(r, x.get("tool_call_id") or x.get("id"))
            elif t == "user":
                c = x.get("content")
                text = "".join(b.get("text", "") for b in c if isinstance(b, dict)) if isinstance(c, list) else str(c or "")
                if text.lstrip().startswith(COMPACT_MARKERS):
                    compactions += 1
                    continue
                s = user_query_text(text)
                if s:
                    add_prompt(r, s)
    relationship = None
    events = os.path.join(d, "events.jsonl")
    if os.path.exists(events):
        with open(events, "rb") as f:
            for raw in f:
                if b'"phase_changed"' in raw[:80]:
                    continue
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(e, dict):
                    continue
                et = e.get("type")
                if et in ("turn_started", "turn_ended", "tool_started"):
                    stamp(r, e.get("ts"))
                if et == "turn_started":
                    relationship = relationship or e.get("session_relationship")
                    r["modes"]["yolo" if e.get("yolo_mode") else "ask"] += 1
                elif et == "permission_resolved" and e.get("decision") == "deny":
                    r["denials"] += 1
                elif et == "turn_ended" and e.get("outcome") in ("cancelled", "canceled", "interrupted"):
                    r["interrupts"] += 1
    stamp(r, summary.get("last_active_at"))
    if summary.get("sandbox_profile"):
        r["modes"]["sandbox=" + str(summary["sandbox_profile"])] += 1
    if summary.get("reasoning_effort") and not r["efforts"]:
        r["efforts"][summary["reasoning_effort"]] += 1
    r["compactions"] = max(compactions, int(signals.get("compactionCount") or 0))
    r["interrupts"] = max(r["interrupts"], int(signals.get("cancellationCount") or 0))
    r["entry"] = summary.get("session_kind") or ("non-interactive" if ctx.get("is_non_interactive") else "interactive")
    r["sid"] = os.path.basename(d)
    if summary.get("parent_session_id"):
        r["parent"] = str(summary["parent_session_id"])
    headless = summary.get("session_kind") == "headless" or bool(ctx.get("is_non_interactive"))
    if relationship not in (None, "primary") or str(summary.get("session_kind") or "").startswith("subagent"):
        r["kind"] = "subagent"
    else:
        r["kind"] = "headless" if headless else "human"
    return finish(r)


# ---------------------------------------------------------------- WorkBuddy

AUTOMATION_TOOLS = ("send_automation_result", "automation_update")


def workbuddy(path: str) -> dict:
    r = new_row("workbuddy", path)
    scheduled = False
    with open(path, "rb") as f:
        for raw in f:
            try:
                x = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(x, dict):
                continue
            t = x.get("type")
            stamp(r, x.get("timestamp"))
            r["cwd"] = r["cwd"] or x.get("cwd")
            if t == "session-meta":
                meta = x.get("meta") or {}
                r["entry"] = r["entry"] or meta.get("codebuddy.ai/hostKind")
            elif t == "function_call":
                model = (x.get("providerData") or {}).get("model")
                if model:
                    r["models"][model] += 1
                tool_call(r, x.get("name", ""), x.get("arguments") or "", call_id=x.get("call_id") or x.get("id"))
            elif t == "function_call_result":
                st = x.get("status")
                if st in ("cancelled", "canceled", "rejected", "denied"):
                    r["denials" if st in ("rejected", "denied") else "interrupts"] += 1
                if st in ("cancelled", "canceled", "rejected", "denied", "error", "failed") or x.get("is_error"):
                    fail_tool_call(r, x.get("call_id") or x.get("id"))
            elif t == "message" and x.get("role") == "user":
                c = x.get("content")
                blocks = c if isinstance(c, list) else [{"type": "input_text", "text": str(c or "")}]
                text = "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "input_text")
                if any(m in text for m in COMPACT_MARKERS):
                    r["compactions"] += 1
                    continue
                scheduled = scheduled or "<automation_system_reminder>" in text
                s = user_query_text(text)
                if s:
                    add_prompt(r, s)
    r["kind"] = "headless" if scheduled or any(r["tools"].get(n) for n in AUTOMATION_TOOLS) else "human"
    if scheduled:
        r["scheduled"] = True  # a WorkBuddy scheduled automation run
    return finish(r)


# ---------------------------------------------------------------- Antigravity (agy)

AGY_CWD = re.compile(r"Command Working Directory:[ \t]*([^\n]+)")
AGY_WORKSPACE = re.compile(r"Active Workspaces:[ \t]*\n[ \t]*-[ \t]*([^\n]+)")
AGY_USER_REQ = re.compile(r"<USER_REQUEST>\s*(.*)\s*</USER_REQUEST>", re.S)
AGY_STRIP_META = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S)
AGY_META_BLOCK = re.compile(r"<ADDITIONAL_METADATA>(.*?)</ADDITIONAL_METADATA>", re.S)
AGY_META_SLASH = re.compile(r"^/([A-Za-z][\w:.-]*)\s+is a \[Slash Command\]:", re.M)
AGY_META_SKILL = re.compile(r'<SKILL>The user requested you read and use the "([A-Za-z0-9_.:-]+)" skill', re.I)
AGY_STRIP_SYS = re.compile(
    r"(?:The following is a <SYSTEM_MESSAGE> not actually sent by the user[^\n]*\n+)?<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>",
    re.S,
)
AGY_SLASH_CMD = re.compile(r"^/([A-Za-z][\w:.-]*)(?:\s+(.*))?$", re.S)
AGY_KNOWN_CMDS = {
    "goal", "plan", "compact", "clear", "new", "reset", "help", "status", "model", "models",
    "mcp", "plugin", "plugins", "skills", "agents", "hooks", "resume", "review", "init", "exit", "quit",
    "boost", "teamwork", "learn", "schedule", "browser", "grill-me", "gp",
}
_AGY_DB_CACHE: dict[tuple[str, float], dict[str, tuple[list[str], str | None]]] = {}
_AGY_HISTORY_CACHE: dict[tuple[str, float], tuple[float, set[str], list[tuple[float, str]]] | None] = {}
_AGY_SKILLS_CACHE: tuple[str, set[str]] | None = None


def _agy_installed_skills() -> set[str]:
    global _AGY_SKILLS_CACHE
    home = os.path.expanduser("~")
    if _AGY_SKILLS_CACHE and _AGY_SKILLS_CACHE[0] == home:
        return _AGY_SKILLS_CACHE[1]
    slugs: set[str] = set(agy_personal_skills(os.path.join(home, ".gemini")).keys())
    for base in (os.path.join(home, ".agents", "skills"), os.path.join(home, ".claude", "skills")):
        for p in glob.glob(os.path.join(base, "*", "SKILL.md")):
            if os.path.isfile(p):
                slugs.add(os.path.basename(os.path.dirname(p)))
    _AGY_SKILLS_CACHE = (home, slugs)
    return slugs


def _decode_file_uri(uri: str) -> str:
    s = str(uri or "").strip()
    if s.startswith("file://"):
        parsed = urlparse(s)
        return os.path.normpath(unquote(parsed.path)) if parsed.path else ""
    return os.path.normpath(s) if s else ""


def _parse_workspace_uris(raw) -> list[str]:
    if not raw:
        return []
    items = []
    if isinstance(raw, str):
        txt = raw.strip()
        if txt.startswith("["):
            try:
                loaded = json.loads(txt)
                if isinstance(loaded, list):
                    items = loaded
            except ValueError:
                items = [txt]
        else:
            items = [x.strip() for x in txt.split(",") if x.strip()]
    elif isinstance(raw, list):
        items = raw
    out = []
    for item in items:
        p = _decode_file_uri(item)
        if p and p not in out:
            out.append(p)
    return out


def _agy_db_index(surface_dir: str) -> dict[str, tuple[list[str], str | None]]:
    if not surface_dir:
        return {}
    db_path = os.path.join(surface_dir, "conversation_summaries.db")
    try:
        mtime = os.path.getmtime(db_path)
    except OSError:
        return {}
    key = (db_path, mtime)
    if key in _AGY_DB_CACHE:
        return _AGY_DB_CACHE[key]
    mapping: dict[str, tuple[list[str], str | None]] = {}
    con = None
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
        for cid, ws_raw, parent in con.execute(
            "SELECT conversation_id, workspace_uris, parent_conversation_id FROM conversation_summaries"
        ):
            if cid:
                mapping[str(cid)] = (_parse_workspace_uris(ws_raw), str(parent) if parent else None)
    except sqlite3.Error:
        mapping = {}
    finally:
        if con is not None:
            try:
                con.close()
            except sqlite3.Error:
                pass
    _AGY_DB_CACHE[key] = mapping
    return mapping


def _agy_prompt_key(text) -> str:
    return " ".join(str(text or "").split())


def _agy_typed_index(surface_dir: str) -> tuple[float, set[str], list[tuple[float, str]]] | None:
    """Prompts typed in the agy TUI: (first timestamp, conversation ids, entries logged before an id existed).

    `agy -p` never writes history.jsonl, and its transcript looks the same as a typed one. None without a history."""
    path = os.path.join(surface_dir, "history.jsonl") if surface_dir else ""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return None
    if key in _AGY_HISTORY_CACHE:
        return _AGY_HISTORY_CACHE[key]
    ids: set[str] = set()
    no_id: list[tuple[float, str]] = []
    first: float | None = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        lines = []
    for line in lines:
        try:
            d = json.loads(line)
            ts = float(d["timestamp"]) / 1000
        except (ValueError, TypeError, KeyError):
            continue
        first = ts if first is None else min(first, ts)
        if d.get("conversationId"):
            ids.add(str(d["conversationId"]))
        else:
            no_id.append((ts, _agy_prompt_key(d.get("display"))))
    index = None if first is None else (first, ids, no_id)
    _AGY_HISTORY_CACHE[key] = index
    return index


def _agy_is_scripted(r: dict, surface_dir: str, typed: list[tuple[float, str]]) -> bool:
    """At most one counted prompt, in a session the TUI history covers in time but does not hold: an `agy -p` run.

    Several prompts stay human, because other front ends (Orca, ACP clients) do not write the history either."""
    if r["prompts"] > 1:
        return False
    index = _agy_typed_index(surface_dir)
    start = epoch(r.get("start"))
    if index is None or start is None:
        return False
    first, ids, no_id = index
    if start < first or str(r.get("sid")) in ids:
        return False
    asked = [(at or start, _agy_prompt_key(x)) for at, x in typed]
    return not any(abs(ts - at) <= 30 and text == key for ts, text in no_id for at, key in asked)


def _is_scratchpad_path(p: str) -> bool:
    norm = os.path.normpath(p).replace("\\", "/")
    return norm.endswith("/scratchpad") or "/scratchpad/" in norm


def _is_temp_dir(p: str) -> bool:
    norm = os.path.normpath(p).replace("\\", "/")
    return norm.startswith(("/tmp/", "/private/tmp/", "/var/folders/"))


def _pick_agy_workspace(candidates: list[str], edited: set[str]) -> str | None:
    # Never promote an Antigravity/Claude scratchpad folder into a workspace/repository identity.
    pool = [os.path.expanduser(c) for c in candidates if c and not _is_scratchpad_path(c)]
    if not pool and edited:
        seen_roots: set[str] = set()
        for e in sorted(x for x in edited if isinstance(x, str) and x):
            p = os.path.normpath(os.path.expanduser(e))
            if not os.path.isabs(p) or _is_scratchpad_path(p) or _is_temp_dir(p):
                continue
            cur = p if os.path.isdir(p) else os.path.dirname(p)
            while cur and cur not in ("/", HOME):
                if os.path.exists(os.path.join(cur, ".git")):
                    if cur not in seen_roots:
                        seen_roots.add(cur)
                        pool.append(cur)
                    break
                parent = os.path.dirname(cur)
                if parent == cur:
                    break
                cur = parent
    if not pool:
        return None
    if edited:
        norm_edits = [os.path.normpath(os.path.expanduser(e)) for e in edited if isinstance(e, str) and e]
        matched = [
            w for w in pool
            if any(e == w or e.startswith(w.rstrip(os.sep) + os.sep) for e in norm_edits)
        ]
        if matched:
            return min(
                matched,
                key=lambda w: (
                    -sum(1 for e in norm_edits if e == w or e.startswith(w.rstrip(os.sep) + os.sep)),
                    _is_temp_dir(w),
                    not os.path.exists(os.path.join(w, ".git")),
                    -len(os.path.normpath(w).rstrip(os.sep).split(os.sep)),
                    w,
                ),
            )
    non_tmp = [c for c in pool if not _is_temp_dir(c)]
    ordered = non_tmp or pool
    for c in ordered:
        if os.path.exists(os.path.join(c, ".git")):
            return c
    return ordered[0]


def _agy_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, str):
                parts.append(b)
            elif isinstance(b, dict):
                parts.append(str(b.get("text") or b.get("content") or ""))
        return "\n".join(parts)
    return ""


def _unquote_agy_val(val):
    if isinstance(val, str):
        s = val.strip()
        if (len(s) >= 2 and s[0] == '"' and s[-1] == '"') or (s.startswith(("{", "[")) and s.endswith(("}", "]"))):
            try:
                return _unquote_agy_val(json.loads(s))
            except ValueError:
                return val
    elif isinstance(val, dict):
        return {k: _unquote_agy_val(v) for k, v in val.items()}
    elif isinstance(val, list):
        return [_unquote_agy_val(v) for v in val]
    return val


def agy(path: str) -> dict:
    r = new_row("agy", path)
    dirs = path.split(os.sep)[:-1]
    surface_dir = ""
    if "brain" in dirs:
        b = len(dirs) - 1 - dirs[::-1].index("brain")
        if b + 1 < len(dirs) and dirs[b + 1]:
            r["sid"] = dirs[b + 1]
        if b - 1 >= 0 and dirs[b - 1].startswith("antigravity"):
            r["entry"] = dirs[b - 1]
            surface_dir = os.sep.join(dirs[:b])
    else:
        r["sid"] = os.path.splitext(os.path.basename(path))[0]
    if not r["entry"]:
        for part in reversed(dirs):
            if part in ("antigravity-cli", "antigravity", "antigravity-ide") or part.startswith("antigravity"):
                r["entry"] = part
                break
    db_ws: list[str] = []
    if r.get("sid") and surface_dir:
        meta = _agy_db_index(surface_dir).get(str(r["sid"]))
        if meta:
            db_ws, parent_id = meta
            if parent_id:
                r["parent"] = parent_id
    sys_ws: list[str] = []
    sys_ts = []
    saw_user_input = False
    saw_user_request = False
    saw_finish = False
    typed: list[tuple[float | None, str]] = []
    known_skills = _agy_installed_skills()
    with open(path, "rb") as f:
        for raw in f:
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            t = d.get("type")
            ts = d.get("created_at") or d.get("timestamp")
            if t == "SYSTEM_MESSAGE":
                sys_ts.append(ts)
                text = _agy_text(d.get("content"))
                m = AGY_CWD.search(text) or AGY_WORKSPACE.search(text)
                if m and m.group(1).strip():
                    w = m.group(1).strip()
                    if w not in sys_ws:
                        sys_ws.append(w)
                if "<plan_execute_protocol>" in text and not r.get("_edit_seen"):
                    r["modes"]["plan"] += 1
                    r["_pre_edit"].add("cmd:plan")
            elif t == "USER_INPUT":
                stamp(r, ts)
                saw_user_input = True
                text = _agy_text(d.get("content"))
                m_req = AGY_USER_REQ.search(text)
                trusted_slash_cmds: set[str] = set()
                trusted_skill_cmds: set[str] = set()
                if m_req:
                    # Only parse host-injected <ADDITIONAL_METADATA> outside <USER_REQUEST>, never pasted user text.
                    host_envelope = AGY_USER_REQ.sub("", text)
                    for mb in AGY_META_BLOCK.findall(host_envelope):
                        trusted_slash_cmds.update(AGY_META_SLASH.findall(mb))
                        trusted_skill_cmds.update(AGY_META_SKILL.findall(mb))
                    saw_user_request = True
                    s = m_req.group(1).strip()
                else:
                    cleaned = AGY_STRIP_SYS.sub("", AGY_STRIP_META.sub("", text)).strip()
                    if cleaned.lstrip().startswith(COMPACT_MARKERS):
                        r["compactions"] += 1
                        continue
                    s = cleaned
                if not s:
                    continue
                typed.append((epoch(ts), s))
                m_cmd = AGY_SLASH_CMD.match(s)
                token0 = s.split(None, 1)[0] if s else ""
                cmd_cand = m_cmd.group(1) if m_cmd else ""
                ws_skills: set[str] = set()
                if m_cmd and "/" not in token0[1:] and cmd_cand not in known_skills:
                    ws_skills = set(agy_workspace_skills(db_ws + sys_ws).keys())
                all_skills = known_skills | ws_skills
                is_known_cmd = bool(
                    m_cmd
                    and "/" not in token0[1:]
                    and (
                        cmd_cand in trusted_slash_cmds
                        or cmd_cand in trusted_skill_cmds
                        or cmd_cand.lower() in AGY_KNOWN_CMDS
                        or cmd_cand in all_skills
                    )
                )
                if is_known_cmd and m_cmd:
                    cmd = cmd_cand
                    rest = (m_cmd.group(2) or "").strip()
                    r["cmds"][cmd] += 1
                    if not r.get("_edit_seen"):
                        r["_pre_edit"].add("cmd:" + cmd[:40])
                    if (cmd in trusted_skill_cmds or cmd in all_skills) and cmd.lower() not in AGY_KNOWN_CMDS:
                        _record_skill(r, cmd)
                    if cmd == "code-review" or cmd.endswith(":code-review"):
                        _add_rev_reason(r, "cmd:code-review")
                    if r["prompts"] == 0 and "started_by" not in r:
                        r["started_by"] = cmd
                    if cmd == "compact":
                        if rest:
                            r["compact_focus"] = r.get("compact_focus", 0) + 1
                    elif rest:
                        add_prompt(r, rest)
                else:
                    add_prompt(r, s)
            elif t == "PLANNER_RESPONSE":
                stamp(r, ts)
                if d.get("model"):
                    r["models"][d["model"]] += 1
                for tc in d.get("tool_calls") or []:
                    if isinstance(tc, dict):
                        tname = tc.get("name") or ""
                        if tname == "finish":
                            saw_finish = True
                        cid = tc.get("id") or tc.get("call_id")
                        tool_call(r, tname, _unquote_agy_val(tc.get("args") or {}), call_id=cid)
                        if tc.get("status") in ("error", "failed", "cancelled", "canceled", "rejected", "denied") or tc.get("error"):
                            fail_tool_call(r, cid)
    r["cwd"] = _pick_agy_workspace(db_ws + sys_ws, r.get("_edited") or set())
    if r["end"] is None:
        for ts in sys_ts:
            stamp(r, ts)
    if not saw_user_input:
        r["kind"] = "subagent"
    elif saw_user_request and not _agy_is_scripted(r, surface_dir, typed):
        r["kind"] = "human"
    else:
        r["kind"] = "headless"
    _ = saw_finish
    return finish(r)


ADAPTERS = {"claude": claude, "codex": codex, "grok": grok, "workbuddy": workbuddy, "agy": agy}


def work(item: tuple[str, str]) -> dict:
    host, path = item
    try:
        return ADAPTERS[host](path)
    except OSError:  # one unreadable file must not stop the run
        return {"host": host, "path": tilde(path), "error": "unreadable"}
    except Exception as e:  # noqa: BLE001 - only the exception type is kept: its text can quote log content
        return {"host": host, "path": tilde(path), "error": "parse-" + type(e).__name__}


# ---------------------------------------------------------------- discovery

def load_config() -> dict:
    base = os.environ.get("AGENT_PRACTICE_AUDIT_DIR") or os.path.join(HOME, ".local", "share", "agent-practice-audit")
    return read_json(os.path.join(os.path.expanduser(base), "config.json"))


def globs_for(host: str, config: dict | None = None) -> list[str]:
    env = os.environ.get(f"AGENT_PRACTICE_AUDIT_{host.upper()}_GLOBS")
    pats = env.split(os.pathsep) if env else list(DEFAULT_GLOBS[host])
    extra = ((config or {}).get("extraRoots") or {}).get(host) or []
    return [os.path.expanduser(p) for p in pats + list(extra) if p]


def discover(hosts, cutoff: float, config: dict | None = None) -> tuple[list[tuple[str, str]], dict]:
    """Return ([(host, path)], {host: {"globs", "found", "files"}}). A host with no matching root is 'not found'."""
    items, report = [], {}
    for host in hosts:
        pats = globs_for(host, config)
        found, n = False, 0
        seen = set()
        for pat in pats:
            for p in glob.glob(pat, recursive=True):
                found = True
                try:
                    real = os.path.realpath(p)
                    if real not in seen and os.path.isfile(p) and os.path.getmtime(p) >= cutoff:
                        seen.add(real)
                        items.append((host, p))
                        n += 1
                except OSError:
                    pass
        report[host] = {"globs": [p.replace(HOME, "~", 1) for p in pats], "found": found, "files": n}
    return items, report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", help="output JSONL path (keep it outside any repository)")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--hosts", default=",".join(HOSTS), help="comma-separated subset of: " + ",".join(HOSTS))
    ap.add_argument("--workers", type=int, default=max(2, (os.cpu_count() or 4) - 2))
    a = ap.parse_args(argv)
    hosts = [h for h in a.hosts.split(",") if h]
    unknown = [h for h in hosts if h not in ADAPTERS]
    if unknown:
        ap.error(f"unknown host(s): {', '.join(unknown)}; choose from {', '.join(HOSTS)}")
    try:
        a.out = safe_file_target(a.out)
    except UnsafeOutput as e:
        ap.error(str(e))
    cutoff = time.time() - a.days * 86400
    items, report = discover(hosts, cutoff, load_config())
    counts = {h: collections.Counter() for h in hosts}
    with Pool(a.workers) as pool, open(a.out, "w", encoding="utf-8") as o:
        for r in pool.imap_unordered(work, items, chunksize=8):
            if "error" not in r and not in_window(r, cutoff):
                counts[r["host"]]["outside"] += 1
                continue
            counts[r["host"]]["spans"] += bool(r.get("spansCutoff"))
            o.write(json.dumps(r, ensure_ascii=False, default=dict) + "\n")
            counts[r["host"]]["error" if "error" in r else r["kind"]] += 1
    print(f"window: last {a.days} days -> {a.out}")
    for h in hosts:
        info = report[h]
        if not info["found"]:
            print(f"{h:<10} not found ({', '.join(info['globs'])})")
            continue
        c = counts[h]
        print(f"{h:<10} files={info['files']:<6} human={c['human']:<5} headless={c['headless']:<5} "
              f"subagent={c['subagent']:<5} unknown={c['unknown']:<4} errors={c['error']} "
              f"dropped-outside-window={c['outside']} spans-window-start={c['spans']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
