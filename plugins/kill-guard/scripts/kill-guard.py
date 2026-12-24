#!/usr/bin/env python3
"""kill-guard.py — PreToolUse hook: deny shell commands that stop processes by name, pattern or port,
which can take down another project's dev server, another agent's session or the agent's own shell.
Stopping a process by its pid stays allowed.

Works in Claude Code and Codex (plugin hooks/hooks.json), in Grok Build (a hook file that runs this
script), in Antigravity (agy, a config/hooks.json group), in Cursor (a beforeShellExecution entry in
hooks.json) and in pi (an extension that feeds bash calls to this script as Claude-shaped JSON); the
README shows the files for each.
It is a guard against accidents, not a sandbox: eval of a variable, a script in another language and
anything else it cannot read statically still run.

Denied (each pipeline segment is checked; `;` `&&` `||` `|` `&` newlines, `$(...)`, backticks, unquoted
heredoc bodies and the string given to `bash -c` / `sh -c` / `zsh -c` / `eval` are split out too; env
assignments and wrappers such as sudo, env, nohup, timeout, xargs are skipped):
  - pkill without -P/--parent or -F/--pidfile, killall (except macOS UI singletons such as Dock)
  - kill or `xargs kill` whose targets come from pgrep, pidof, ps, or lsof without -sTCP:LISTEN: a
    `$(...)` argument, a pipe into `xargs kill`, or a variable set from one of them earlier in the
    command (`P=$(lsof ...)`, `for p in $(pgrep ...)`). Without -sTCP:LISTEN lsof also lists the
    browser and other clients connected to the port.
  - fuser -k, kill-port and fkill (also through npx, bunx, pnpm dlx)
  - kill with target pid -1 (`kill -9 -1`, `kill -- -1`), which signals every process the user may
    signal; in `kill -1 1234` the -1 is the signal (SIGHUP) and 1234 the target
Allowed: kill <pid>, kill $!, kill %1, kill $(cat <pidfile>), kill -- -<pgid>, kill -0 (an existence
check), kill $(lsof -t -iTCP:<port> -sTCP:LISTEN) (the listener only), pkill -P <pid>,
pkill -F <pidfile>, pgrep and lsof on their own (listing), and anything that is only text (grep, echo,
a quoted heredoc, a commit message).

The tokenizer, split_commands and strip_wrappers are copied from the delete-guard plugin in the same
repository (through worktree-guard): each plugin installs on its own, so they cannot import each other.

Input: hook JSON on stdin. Claude and Codex send tool_name with tool_input.command; Grok sends toolName
"run_terminal_command" with toolInput.command; agy sends toolCall {name, args.CommandLine}; Cursor's
beforeShellExecution sends hook_event_name "beforeShellExecution" with a top-level command.
Output on deny: {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
"permissionDecisionReason":...}} for Claude, Codex and Grok, {"decision":"deny","reason":...} for agy,
{"permission":"deny","user_message":...,"agent_message":...} for Cursor; the reason opens with
`[kill-guard] `. Exit code is always 0. Every error, missing field or other tool allows the call
(fail-open). Standard library only, no network.

Usage: kill-guard.py
Env:   KILL_GUARD=0   disable entirely (read from the hook's own environment, so an agent cannot turn it
                      off by prefixing its command)
"""
import json
import os
import re
import sys

MAX_COMMAND_CHARS = 512_000
MAX_DEPTH = 8
SHELL_TOOLS = {"Bash", "run_terminal_command", "run_command", "Shell", "shell", "local_shell", "exec_command"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done"}
# macOS restarts these on its own; agents restart them after `defaults write`, and no project runs one
MAC_UI_SINGLETONS = {"Dock", "SystemUIServer", "Finder", "ControlCenter", "cfprefsd"}
PORT_KILLERS = {"kill-port", "fkill", "fkill-cli"}
RUNNERS = {"npx", "bunx", "pnpx"}

# Label that opens every deny reason, so this hook's denials can be counted from session logs
REASON_TAG = "[kill-guard] "
# The agent acts on the reason, so every host gets it in English. Cursor also shows a separate message to
# the user; the *_ZH texts say the same in Chinese for that field only.
HOW_PID = ("Stop it by pid: record the pid when you start a service (with the host's background task, or "
           "`cmd > <log> 2>&1 & echo $! > <pidfile>`), and stop it with the host's stop tool ({tools}) or "
           "`kill $(cat <pidfile>)`. If you do not know the pid, first run `pgrep -fl <name>` on its own to list "
           "candidates, confirm which one you started this time, then run `kill <pid>` as a separate command.")
HOW_PORT = ("Stop only the process listening on the port: `kill $(lsof -nP -tiTCP:<port> -sTCP:LISTEN)`. "
            "Before stopping it, run `lsof -a -p <pid> -d cwd` to confirm its working directory is your project "
            "and that you started it. If another project holds the port, use a different port and leave it running.")
HOW_PID_ZH = ("按 pid 停：起服务时记下 pid（用宿主的后台任务，或 `cmd > <log> 2>&1 & echo $! > <pidfile>`），"
              "停时用宿主的停止工具（{tools}）或 `kill $(cat <pidfile>)`。"
              "不知道 pid 就先单独跑 `pgrep -fl <名字>` 列出来，确认是你这次起的，再另起一条命令 `kill <pid>`。")
HOW_PORT_ZH = ("只停监听这个端口的进程：`kill $(lsof -nP -tiTCP:<端口> -sTCP:LISTEN)`。"
               "停之前用 `lsof -a -p <pid> -d cwd` 确认它的工作目录是你这个项目、是你起的；"
               "端口被别的项目占着就换端口，不要停它。")
# Host tools for a background command the agent started (checked 2026-12-13): Claude Code TaskStop, Codex
# write_stdin with "\u0003" to the exec session, Grok kill_command_or_subagent; Cursor reports a PID for a
# background Shell and has no stop tool; agy has no stop tool found, so a pid file is the way there.
STOP_TOOLS = ("Claude Code: TaskStop; Codex: send Ctrl-C to that session with write_stdin; Grok: kill_command_or_subagent; "
              "Cursor: the PID its background command returned; agy: a pidfile")
STOP_TOOLS_ZH = ("Claude Code 用 TaskStop，Codex 对该会话 write_stdin 发 Ctrl-C，Grok 用 kill_command_or_subagent，"
                 "Cursor 用后台命令返回的 PID，agy 用 pidfile")
# (English for the agent, Chinese for Cursor's user_message)
REASON_PATTERN = (
    "`{target}` stops processes by matching a process name or command line, so it can also stop other projects, "
    "other agent sessions and even your own shell. " + HOW_PID,
    "`{target}` 按进程名或命令行匹配来停进程，会连带停掉别的项目、别的 agent 会话，甚至你自己的 shell。" + HOW_PID_ZH)
REASON_FED = (
    "`{target}` feeds pgrep/ps results straight into a kill, which is a bulk stop by name and can also stop "
    "other projects and sessions. " + HOW_PID,
    "`{target}` 用 pgrep/ps 的查找结果直接去停进程，等于按名字批量停，会连带停掉别的项目和会话。" + HOW_PID_ZH)
REASON_PORT = (
    "`{target}` stops processes by port without limiting it to -sTCP:LISTEN, so it also stops clients connected "
    "to that port, such as the browser (fuser -k and kill-port do the same). " + HOW_PORT,
    "`{target}` 按端口停进程但没限定 -sTCP:LISTEN，会把连着这个端口的浏览器等客户端一起停掉"
    "（fuser -k、kill-port 也一样）。" + HOW_PORT_ZH)
REASON_BROADCAST = (
    "`{target}` signals every process you are allowed to signal, including editors, browsers and other agents. " + HOW_PID,
    "`{target}` 会给你能发信号的所有进程发信号，包括编辑器、浏览器和别的 agent。" + HOW_PID_ZH)


class Deny(Exception):
    def __init__(self, reason, user_reason):
        super().__init__(reason)
        self.reason = reason
        self.user_reason = user_reason


def deny(templates, target):
    english, chinese = templates
    raise Deny(english.format(target=target, tools=STOP_TOOLS), chinese.format(target=target, tools=STOP_TOOLS_ZH))




# ── tokenizer (copied from delete-guard) ─────────────────────────────────────
# A word is a list of (kind, text) parts: "lit" literal text, "exp" a shell expansion ($VAR, ${...},
# $(...), backticks), "glob" an unquoted * ? [ or {, "tilde" a leading unquoted ~.
# Tokens are ("word", parts) or ("op", text); ops split commands, "redir" eats the next word.

def _match_paren(s, i):
    """s[i] is just after '$(' or '('. Return the index of the matching ')' (or len(s))."""
    depth, n = 1, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            i = n if j < 0 else j + 1
            continue
        if c == '"':
            i = _match_dquote(s, i + 1) + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def _match_dquote(s, i):
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == '"':
            return i
        if c == "$" and s.startswith("$(", i):
            i = _match_paren(s, i + 2) + 1
            continue
        if c == "`":
            j = s.find("`", i + 1)
            i = n if j < 0 else j + 1
            continue
        i += 1
    return n


def _read_dollar(s, i, subs):
    """s[i] == '$'. Return (part, next_index). Command substitutions go to subs for checking."""
    n = len(s)
    if s.startswith("$((", i):
        end = _match_paren(s, i + 3)
        end = end + 1 if end + 1 < n and s[end + 1] == ")" else end
        return ("exp", s[i:end + 1]), end + 1
    if s.startswith("$(", i):
        end = _match_paren(s, i + 2)
        subs.append(s[i + 2:end])
        return ("exp", s[i:end + 1]), end + 1
    if s.startswith("${", i):
        end = s.find("}", i + 2)
        end = n - 1 if end < 0 else end
        return ("exp", s[i:end + 1]), end + 1
    m = re.match(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-])", s[i:])
    if m:
        return ("exp", m.group(0)), i + len(m.group(0))
    return ("lit", "$"), i + 1


HEREDOC_START = re.compile(
    r"<<-?[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\([A-Za-z_0-9.-]+)|([A-Za-z_0-9.-]+))")


def heredoc_subs(body, subs):
    """An unquoted heredoc body expands $(...) and backticks: collect them for checking."""
    i, n = 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\":
            i += 2
        elif body.startswith("$((", i):
            i = _match_paren(body, i + 3) + 1
        elif body.startswith("$(", i):
            end = _match_paren(body, i + 2)
            subs.append(body[i + 2:end])
            i = end + 1
        elif c == "`":
            j = body.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(body[i + 1:j])
            i = j + 1
        else:
            i += 1


def tokenize(s):
    """Tokens: ("word", parts), ("op", text) and ("sub", text) for a command substitution, placed where
    it appears so it is checked with the cwd of that point."""
    tokens, parts, i, n = [], [], 0, len(s)
    in_word = False
    heredocs = []
    subs = []

    def flush():
        nonlocal parts, in_word
        if in_word:
            tokens.append(("word", parts))
        parts, in_word = [], False

    while i < n:
        if subs:
            tokens.extend(("sub", x) for x in subs)
            subs.clear()
        c = s[i]
        if c == "\n":
            flush()
            tokens.append(("op", "\n"))
            i += 1
            while heredocs and i < n:  # skip heredoc bodies; an unquoted one still runs $(...)
                delim, quoted = heredocs.pop(0)
                body = []
                while i < n:
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    line = s[i:j]
                    i = j + 1
                    if line.strip() == delim:
                        break
                    body.append(line)
                if not quoted:
                    heredoc_subs("\n".join(body), subs)
            continue
        if c in " \t":
            flush()
            i += 1
            continue
        if c == "#" and not in_word:
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "\\":
            if i + 1 < n and s[i + 1] == "\n":
                i += 2
                continue
            parts.append(("lit", s[i + 1:i + 2]))
            in_word = True
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            parts.append(("lit", s[i + 1:j]))
            in_word = True
            i = j + 1
            continue
        if c == '"':
            in_word = True
            i += 1
            buf = []
            parts.append(("lit", ""))
            while i < n and s[i] != '"':
                d = s[i]
                if d == "\\" and i + 1 < n and s[i + 1] in '$`"\\\n':
                    buf.append(s[i + 1])
                    i += 2
                elif d == "$":
                    part, i2 = _read_dollar(s, i, subs)
                    if part[0] == "exp":
                        if buf:
                            parts.append(("lit", "".join(buf)))
                            buf = []
                        parts.append(part)
                    else:
                        buf.append("$")
                    i = i2
                elif d == "`":
                    j = s.find("`", i + 1)
                    j = n if j < 0 else j
                    subs.append(s[i + 1:j])
                    if buf:
                        parts.append(("lit", "".join(buf)))
                        buf = []
                    parts.append(("exp", s[i:j + 1]))
                    i = j + 1
                else:
                    buf.append(d)
                    i += 1
            if buf:
                parts.append(("lit", "".join(buf)))
            i += 1
            continue
        if c == "$":
            if s.startswith("$'", i):  # ANSI-C string: escapes such as \x2e hide the path, so no path check trusts it
                j = i + 2
                while j < n and s[j] != "'":
                    j += 2 if s[j] == "\\" else 1
                parts.append(("ansi", s[i + 2:j]))
                in_word = True
                i = j + 1
                continue
            part, i = _read_dollar(s, i, subs)
            parts.append(part)
            in_word = True
            continue
        if c == "`":
            j = s.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(s[i + 1:j])
            parts.append(("exp", s[i:j + 1]))
            in_word = True
            i = j + 1
            continue
        if c in ";&|":
            flush()
            op = s[i:i + 2] if s[i:i + 2] in ("&&", "||", ";;", "|&", "&>") else c
            if op == "&>":
                tokens.append(("op", "redir"))
            else:
                tokens.append(("op", op))
            i += len(op)
            continue
        if c in "<>":
            word_text = "".join(t for _, t in parts)
            if in_word and not word_text.isdigit():
                flush()
            parts, in_word = [], False  # drop an fd number such as the 2 in 2>
            if s.startswith("<<", i) and not s.startswith("<<<", i):
                m = HEREDOC_START.match(s, i)
                if m:
                    delim = next(g for g in m.groups() if g is not None)
                    heredocs.append((delim, m.group(4) is None))
                    i += len(m.group(0))
                    continue
            if s.startswith("<(", i) or s.startswith(">(", i):
                end = _match_paren(s, i + 2)
                subs.append(s[i + 2:end])
                tokens.append(("word", [("exp", s[i:end + 1])]))
                i = end + 1
                continue
            j = i + 1
            while j < n and s[j] in "<>&|":
                j += 1
            tokens.append(("op", "redir"))
            # `>&2`: the fd number after & is the redirect target, read as the next word
            i = j
            continue
        if c in "()":
            flush()
            tokens.append(("op", c))
            i += 1
            continue
        if c == "~" and not in_word:
            parts.append(("tilde", "~"))
            in_word = True
            i += 1
            continue
        if c in "*?[{":
            # a lone { or } is a group keyword; inside a word { starts brace expansion
            if c == "{" and not in_word and (i + 1 >= n or s[i + 1] in " \t\n"):
                parts.append(("lit", "{"))
            elif c == "{" and s.startswith("{}", i):
                parts.append(("glob", "{}"))
                i += 2
                in_word = True
                continue
            else:
                parts.append(("glob", c))
            in_word = True
            i += 1
            continue
        parts.append(("lit", c))
        in_word = True
        i += 1
    flush()
    tokens.extend(("sub", x) for x in subs)
    return tokens


def split_commands(tokens):
    """Group tokens into simple commands. Items: ("cmd", words, operator after it or None),
    ("sub", text) for a command substitution, and ("(",) / (")",)."""
    out, words, skip_next = [], [], False
    for kind, val in tokens:
        if kind == "sub":
            out.append(("sub", val))
            continue
        if kind == "word":
            if skip_next:
                skip_next = False
                continue
            words.append(val)
            continue
        if val == "redir":
            skip_next = True
            continue
        if words:
            out.append(("cmd", words, val))
        words = []
        if val in ("(", ")"):
            out.append((val,))
    if words:
        out.append(("cmd", words, None))
    return out


def text_of(word):
    return "".join(t for _, t in word)


def is_literal(word):
    return all(k == "lit" for k, _ in word)


# ── wrappers (copied from delete-guard) ──────────────────────────────────────

def basename(word):
    return text_of(word).rsplit("/", 1)[-1]


def strip_wrappers(words):
    """Drop env assignments, keywords and wrappers (sudo, command, env, xargs...).
    Returns (words, via_xargs, chdir): chdir is the word given to `env -C` / `sudo -D`, else None."""
    via_xargs, chdir = False, None
    i = 0
    while i < len(words):
        w = text_of(words[i])
        name = basename(words[i])
        if words[i] and re.match(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?\+?=", w) and words[i][0][0] == "lit":
            i += 1
        elif w in KEYWORDS:
            i += 1
        elif name in ("sudo", "doas"):
            i += 1
            while i < len(words) and text_of(words[i]).startswith("-"):
                opt = text_of(words[i])
                if opt in ("-D", "--chdir") and i + 1 < len(words):
                    chdir = words[i + 1]
                elif opt.startswith("--chdir=") or (opt.startswith("-D") and len(opt) > 2):
                    chdir = [("lit", opt.split("=", 1)[1] if "=" in opt else opt[2:])]
                i += 2 if opt in ("-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t", "-D", "--chdir") else 1
        elif name in ("command", "builtin", "exec", "nohup", "noglob", "stdbuf", "caffeinate"):
            if name == "command" and i + 1 < len(words) and text_of(words[i + 1]) in ("-v", "-V"):
                return [], False, None
            i += 1
            while i < len(words) and text_of(words[i]).startswith("-"):
                i += 1
        elif name == "env":
            i += 1
            while i < len(words):
                t = text_of(words[i])
                if t in ("-C", "--chdir") and i + 1 < len(words):
                    chdir = words[i + 1]
                    i += 2
                elif t.startswith("--chdir=") or (t.startswith("-C") and len(t) > 2):
                    chdir = [("lit", t.split("=", 1)[1] if "=" in t else t[2:])]
                    i += 1
                elif t in ("-u", "-S", "-P", "--unset", "--split-string"):
                    i += 2
                elif t.startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
                    i += 1
                else:
                    break
        elif name in ("nice", "timeout", "gtimeout"):
            i += 1
            while i < len(words) and text_of(words[i]).startswith("-"):
                t = text_of(words[i])
                i += 2 if t in ("-n", "-s", "-k") else 1
            if name != "nice" and i < len(words):
                i += 1  # the duration
        elif name == "xargs":
            via_xargs = True
            i += 1
            while i < len(words) and text_of(words[i]).startswith("-"):
                t = text_of(words[i])
                i += 2 if t in ("-I", "-J", "-n", "-P", "-L", "-d", "-E", "-s", "-R", "-S", "-a") else 1
        else:
            break
    return words[i:], via_xargs, chdir



# ── where kill targets come from ─────────────────────────────────────────────

DECLARE = {"local", "export", "declare", "typeset", "readonly"}
ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\+?=")
VAR_REF = re.compile(
    r"^\$(?:\{(?:[=~^]+|\([^)]*\))*([A-Za-z_][A-Za-z0-9_]*)(?:[^A-Za-z0-9_}][^}]*)?\}|([A-Za-z_][A-Za-z0-9_]*))$")
SIGNAL_LIKE = {"FPE", "PIPE", "PROF", "PWR", "POLL"}  # pkill -<SIG> names that start like -F / -P
SEVERITY = {None: 0, "port": 1, "pattern": 2}


def worse(a, b):
    return a if SEVERITY[a] >= SEVERITY[b] else b


def readable(words, limit=100):
    text = " ".join(text_of(w) for w in words)
    return text if len(text) <= limit else text[:limit] + "…"


def substitutions(word):
    """Bodies of the `$(...)` and backtick substitutions inside a word (not `$((...))` arithmetic)."""
    out = []
    for kind, text in word:
        if kind != "exp":
            continue
        if text.startswith("$(") and not text.startswith("$(("):
            out.append(text[2:-1] if text.endswith(")") else text[2:])
        elif text.startswith("`"):
            out.append(text[1:-1] if text.endswith("`") and len(text) > 1 else text[1:])
    return out


def source_kind(words):
    """How a command that feeds kill picks processes: "pattern" (pgrep, pidof, ps), "port" (lsof) or None."""
    words, _, _ = strip_wrappers(words)
    if not words:
        return None
    name = basename(words[0])
    if name == "pgrep":
        return None if has_parent_or_pidfile([text_of(w) for w in words[1:]]) else "pattern"
    if name == "ps":
        # `ps -o ppid= -p <pid>` looks up a known pid; only a full listing needs a name match to pick from
        texts = [text_of(w) for w in words[1:]]
        return None if any(t in ("-p", "-q", "--pid") or re.match(r"^-[A-Za-z]*p\d", t) for t in texts) else "pattern"
    if name == "pidof":
        return "pattern"
    if name == "lsof":
        # only listeners: a browser connected to the port is not listed, so this stays a pid lookup
        texts = [text_of(w) for w in words[1:]]
        states = [t[2:] for t in texts if t.startswith("-s") and len(t) > 2]
        states += [texts[j + 1] for j, t in enumerate(texts[:-1]) if t == "-s"]
        listen = bool(states) and all(st.upper() == "TCP:LISTEN" for st in states)
        return None if listen else "port"
    return None


def pipe_kind(pipe, vars_, depth):
    """The worst source kind among the commands that feed a pipe, including `$(...)` in their words."""
    kind = None
    for words in pipe:
        kind = worse(kind, source_kind(words))
        for w in words:
            kind = worse(kind, word_kind(w, vars_, depth))
    return kind


def text_kind(text, vars_, depth):
    """The worst source kind among the commands (and nested substitutions) of a shell snippet."""
    if depth > MAX_DEPTH:
        return None
    kind = None
    for item in split_commands(tokenize(text)):
        if item[0] == "sub":
            kind = worse(kind, text_kind(item[1], vars_, depth + 1))
        elif item[0] == "cmd":
            kind = worse(kind, source_kind(item[1]))
            for w in item[1]:
                kind = worse(kind, word_kind(w, vars_, depth + 1))
    return kind


def word_kind(word, vars_, depth):
    kind = None
    for body in substitutions(word):
        kind = worse(kind, text_kind(body, vars_, depth + 1))
    for k, text in word:
        m = VAR_REF.match(text) if k == "exp" else None
        if m:
            kind = worse(kind, vars_.get(m.group(1) or m.group(2)))
    return kind


def has_parent_or_pidfile(args):
    """pkill/pgrep scoped to a known parent pid or a pid file. `-HUP`, `-PIPE` are signals, not -P."""
    for t in args:
        if t == "--":
            return False
        if t in ("-P", "-F", "--parent", "--pidfile") or t.startswith(("--parent=", "--pidfile=")):
            return True
        if re.match(r"^-[a-z]+[PF]$", t) or re.match(r"^-[a-z]*P(\d+(,\d+)*|\$.*)$", t):
            return True
        if re.match(r"^-[a-z]*F.", t) and t.lstrip("-") not in SIGNAL_LIKE:
            return True
    return False


# ── checks ───────────────────────────────────────────────────────────────────

def remember_vars(words, vars_, depth):
    """Record variables set from pgrep/ps/lsof: `P=$(lsof -t -i:3000)` and `for p in $(pgrep x)`."""
    k = 0
    while k < len(words) and text_of(words[k]) in KEYWORDS:
        k += 1
    i = k
    if i < len(words) and text_of(words[i]) in DECLARE:
        i += 1
        while i < len(words) and text_of(words[i]).startswith("-"):
            i += 1
    while i < len(words) and words[i] and words[i][0][0] == "lit":
        m = ASSIGN.match(text_of(words[i]))
        if not m:
            break
        kind = word_kind(words[i], vars_, depth)
        if kind:
            vars_[m.group(1)] = kind
        i += 1
    if len(words) >= k + 3 and text_of(words[k]) == "for" and text_of(words[k + 2]) == "in":
        kind = None
        for w in words[k + 3:]:
            kind = worse(kind, word_kind(w, vars_, depth))
        if kind:
            vars_[text_of(words[k + 1])] = kind


def check_kill(args, via_xargs, pipe, vars_, depth, target):
    texts = [text_of(w) for w in args]
    i = 0
    if i < len(texts) and texts[i] in ("-l", "-L"):
        return
    if texts[:1] == ["-0"] or texts[:2] in (["-s", "0"], ["-n", "0"]):
        return  # signal 0 only checks that the process exists
    if via_xargs:
        kind = pipe_kind(pipe, vars_, depth)
        if kind == "pattern":
            deny(REASON_FED, target)
        if kind == "port":
            deny(REASON_PORT, target)
    if i < len(texts) and texts[i] in ("-s", "-n"):
        i += 2
    elif i < len(texts) and texts[i].startswith("-") and texts[i] != "--":
        i += 1
    if i < len(texts) and texts[i] == "--":
        i += 1
    kind = None
    for w in args[i:]:
        if is_literal(w) and text_of(w) == "-1":
            deny(REASON_BROADCAST, target)
        kind = worse(kind, word_kind(w, vars_, depth))
    if kind == "pattern":
        deny(REASON_FED, target)
    if kind == "port":
        deny(REASON_PORT, target)


def check_command(words, depth, vars_, pipe):
    remember_vars(words, vars_, depth)
    words, via_xargs, _ = strip_wrappers(words)
    if not words:
        return
    name = basename(words[0])
    args = words[1:]
    texts = [text_of(w) for w in args]
    target = readable(words)
    if via_xargs and pipe:
        target = readable([w for ws in pipe for w in ws] + [[("lit", "| xargs")]] + words)
    if name == "read" and pipe:
        kind = pipe_kind(pipe, vars_, depth)
        if kind:
            names, j = [], 0
            while j < len(texts):
                t = texts[j]
                if t in ("-a", "-d", "-i", "-n", "-N", "-p", "-t", "-u"):
                    if t == "-a" and j + 1 < len(texts):
                        names.append(texts[j + 1])
                    j += 2
                    continue
                if not t.startswith("-") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", t):
                    names.append(t)
                j += 1
            for n in names or ["REPLY"]:
                vars_[n] = kind
    elif name == "pkill":
        if not has_parent_or_pidfile(texts):
            deny(REASON_PATTERN, target)
    elif name == "killall":
        if texts == ["-l"]:
            return
        names = [t for t in texts if not t.startswith("-")]
        if via_xargs or not names or any(t in ("-u", "-c", "-m", "-t") for t in texts) or not set(names) <= MAC_UI_SINGLETONS:
            deny(REASON_PATTERN, target)
    elif name == "fuser":
        if any(t == "--kill" or (t.startswith("-") and not t.startswith("--") and "k" in t[1:]) for t in texts):
            deny(REASON_PORT, target)
    elif name in PORT_KILLERS:
        deny(REASON_PORT, target)
    elif name in RUNNERS or (name in ("pnpm", "yarn", "bun") and texts[:1] in (["dlx"], ["x"], ["exec"])):
        rest = [t for t in (texts[1:] if name not in RUNNERS else texts) if not t.startswith("-")]
        if rest and rest[0].split("@")[0].rsplit("/", 1)[-1] in PORT_KILLERS:
            deny(REASON_PORT, target)
    elif name == "kill":
        check_kill(args, via_xargs, pipe, vars_, depth, target)
    elif name == "trap":
        if args and not texts[0].startswith("-") and is_literal(args[0]):
            check_text(texts[0], depth + 1, vars_)  # the action runs when the shell exits or gets the signal
    elif name in SHELLS:
        idx = 0
        while idx < len(texts):
            t = texts[idx]
            if t[:1] in ("-", "+") and not t.startswith("--") and "c" in t[1:] and is_literal(args[idx]):
                if idx + 1 < len(args):
                    check_text(text_of(args[idx + 1]), depth + 1, vars_)
                break
            if t[:1] not in ("-", "+"):
                break
            idx += 2 if not t.startswith("--") and t[-1] in "oO" else 1
    elif name == "eval":
        check_text(" ".join(texts), depth + 1, vars_)


def check_text(command, depth=0, vars_=None):
    if depth > MAX_DEPTH:
        return
    vars_ = {} if vars_ is None else vars_
    pipe = []
    for item in split_commands(tokenize(command)):
        if item[0] == "sub":
            check_text(item[1], depth + 1, vars_)
        elif item[0] == "cmd":
            check_command(item[1], depth, vars_, pipe)
            pipe = pipe + [item[1]] if item[2] in ("|", "|&") else []


def deny_reason(command):
    """(English reason for the agent, Chinese reason for the user), or None when the command may run."""
    try:
        check_text(command)
    except Deny as d:
        return d.reason, d.user_reason
    return None


def main() -> int:
    if os.environ.get("KILL_GUARD") == "0":
        return 0
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            return 0
        tool_call = payload.get("toolCall")
        is_agy = isinstance(tool_call, dict)
        # Cursor's beforeShellExecution has no tool name; the command sits at the top level
        is_cursor = not is_agy and payload.get("hook_event_name") == "beforeShellExecution"
        if is_agy:
            tool = tool_call.get("name")
            tool_input = tool_call.get("args") or {}
        elif is_cursor:
            tool = "Shell"
            tool_input = {"command": payload.get("command")}
        else:
            tool = payload.get("tool_name") or payload.get("toolName")
            tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
        if tool not in SHELL_TOOLS or not isinstance(tool_input, dict):
            return 0
        command = tool_input.get("CommandLine") or tool_input.get("command") or tool_input.get("cmd")
        if isinstance(command, list) and all(isinstance(c, str) for c in command):
            command = " ".join("'" + c.replace("'", "'\\''") + "'" for c in command)
        if not isinstance(command, str) or len(command) > MAX_COMMAND_CHARS:
            return 0
        denied = deny_reason(command)
        if not denied:
            return 0
        reason, user_reason = denied
        if is_agy:
            sys.stdout.write(json.dumps({"decision": "deny", "reason": REASON_TAG + reason}, ensure_ascii=False) + "\n")
        elif is_cursor:
            sys.stdout.write(json.dumps({
                "permission": "deny",
                "user_message": REASON_TAG + user_reason,
                "agent_message": REASON_TAG + reason,
            }, ensure_ascii=False) + "\n")
        else:
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": REASON_TAG + reason,
            }}, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
