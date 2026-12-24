#!/usr/bin/env python3
"""worktree-guard.py — PreToolUse hook: deny raw worktree and force-branch-delete commands so the agent
goes through the worktree-flow skill, which records each worktree's base and parent and checks a
worktree before removing it.

Works in Claude Code and Codex (plugin hooks/hooks.json), in Grok Build (a hook file that runs this
script), in Antigravity (agy, a config/hooks.json group), in Cursor (a beforeShellExecution entry in
hooks.json) and in pi (an extension that feeds bash calls to this script as Claude-shaped JSON); the
README shows the files for each.
It is a guard against accidents, not a sandbox: eval of a variable, a script in another language and
anything else it cannot read statically still run.

Denied (each pipeline segment is checked; `;` `&&` `||` `|` `&` newlines, `$(...)`, backticks, unquoted
heredoc bodies and the string given to `bash -c` / `sh -c` / `zsh -c` / `eval` are split out too; env
assignments and wrappers such as sudo, env, command, xargs are skipped):
  - git worktree add | remove, also after git's global options (`git -C <dir>`, `-c k=v`)
  - git branch -D, git branch -d/--delete together with -f/--force (any order or cluster: -df, -fd)
  - orca worktree rm, also through orca-dev, orca-ide or $ORCA_CLI_COMMAND
  - orca worktree create without an `orca worktree set --display-name <title>` after it in the same command: create
    has no title option, so the board card would show the folder name
  - Claude Code's EnterWorktree tool (the same operation as git worktree add)
  - git switch | checkout of the default branch (main, master, origin/HEAD's target) inside a linked
    worktree: it would hold that branch, so the main worktree can no longer go back to it. The folder
    is `git -C <dir>`, else a `cd <dir>` earlier in the same command, else the payload's cwd
    (tool_input.cwd/workdir, cwd, Cursor's workspace_roots[0]), else the hook's own cwd. Taking files
    (`checkout main -- path`), `--detach`, `-c/-b <new> main` and `origin/main` are allowed.
Allowed: git worktree list | prune | move | lock | unlock | repair, git branch -d (refuses unmerged branches),
git branch -f <name> <start> (moves a branch, deletes nothing), and anything that is only text (grep,
echo, a quoted heredoc, a commit message).

The tokenizer, split_commands and strip_wrappers are copied from the delete-guard plugin in the same
repository: each plugin installs on its own, so they cannot import each other.

Input: hook JSON on stdin. Claude and Codex send tool_name with tool_input.command; Grok sends toolName
"run_terminal_command" with toolInput.command; agy sends toolCall {name, args.CommandLine}; Cursor's
beforeShellExecution sends hook_event_name "beforeShellExecution" with a top-level command.
Output on deny: {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
"permissionDecisionReason":...}} for Claude, Codex and Grok, {"decision":"deny","reason":...} for agy,
{"permission":"deny","user_message":...,"agent_message":...} for Cursor; the reason opens with
`[worktree-guard] `. Exit code is always 0. Every error, missing field or other
tool allows the call (fail-open). Standard library only, no network.

Usage: worktree-guard.py
Env:   WORKTREE_GUARD=0   disable entirely (read from the hook's own environment, so an agent cannot
                          turn it off by prefixing its command)
"""
import json
import os
import re
import sys

MAX_COMMAND_CHARS = 512_000
MAX_DEPTH = 8
SHELL_TOOLS = {"Bash", "run_terminal_command", "run_command", "Shell", "shell", "local_shell", "exec_command"}
WORKTREE_TOOLS = {"EnterWorktree"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done"}
ORCA_NAMES = {"orca", "orca-dev", "orca-ide"}
# Orca options that take a value (`orca worktree rm --help`, Orca 2026-12); they may come before the subcommand
ORCA_OPTS_WITH_ARG = {"--pairing-code", "--environment", "--host"}
ORCA_VAR = re.compile(r"^\$\{?ORCA_CLI_COMMAND(?::?[-=][^}]*)?\}?$")

# Label that opens every deny reason, so this hook's denials can be counted from session logs
REASON_TAG = "[worktree-guard] "
# The agent acts on the reason, so every host gets it in English. Cursor also shows a separate message to
# the user; the *_ZH texts say the same in Chinese for that field only.
REASON = ("`{target}` bypasses the worktree-flow skill, so the base/parent is not recorded or the pre-removal checks "
          "are skipped. {how} See the worktree-flow skill docs for usage.")
REASON_MAIN = ("`{target}` would make this worktree hold the default branch, and the main worktree could no longer "
               "switch back to it. {how} For the wrap-up rules, see the Wrap-up section of the worktree-flow skill docs.")
HOW_NEW = "To create a worktree, use worktree-flow's `new` subcommand."
REASON_TITLE = ("`orca worktree create` does not set a title, so the Orca sidebar would only show the folder's code name. "
                "{how} See the worktree-flow skill docs for usage.")
HOW_TITLE = ("For ordinary tasks, use worktree-flow's `new` subcommand with `--display-name \"<short task title>\"`. "
             "If you really need Orca's own terminal, set the title in the same command, using the returned path: "
             "`W=$(orca worktree create ... --json | jq -r .result.worktree.path); orca worktree set --worktree "
             "\"path:$W\" --display-name \"<short task title>\"`. Write the title in Chinese: the user reads it on the card.")
HOW_MAIN = ("Do work that belongs on the default branch (release, fast-forward, pull) in the main worktree. If the main "
            "worktree is not on the default branch, stop and report that to the user in Chinese; do not work around it "
            "with --detach, and do not borrow another worktree.")
HOW_REMOVE = ("To remove a worktree, use worktree-flow's `remove` subcommand: do a dry run first, add `--yes` after the "
              "user confirms (ask in Chinese), and add `--delete-branch` only to also delete a branch that has landed. "
              "To delete a branch that has no worktree, use `worktree-flow remove --branch <branch>`. "
              "To drop work that has not landed, use `worktree-flow abandon`.")
REASON_ZH = "`{target}` 绕过了 worktree-flow 技能，会漏记 base/parent 或跳过删除前的检查。{how}用法见 worktree-flow 技能文档。"
REASON_MAIN_ZH = "`{target}` 会让这个 worktree 占住主分支，主 worktree 就切不回去了。{how}收尾规则见 worktree-flow 技能文档的 Wrap-up 一节。"
HOW_NEW_ZH = "新建改用 worktree-flow 的 `new` 子命令。"
REASON_TITLE_ZH = ("`orca worktree create` 不会设标题，Orca 侧边栏只会显示文件夹代号。{how}用法见 worktree-flow 技能文档。")
HOW_TITLE_ZH = ("一般任务改用 worktree-flow 的 `new` 子命令并带 `--display-name \"<任务短标题>\"`；确实要用 Orca 自带终端时，"
                "在同一条命令里用返回的路径接着设标题：`W=$(orca worktree create ... --json | jq -r .result.worktree.path); orca worktree set --worktree \"path:$W\" --display-name \"<任务短标题>\"`。")
HOW_MAIN_ZH = ("要在主分支上做的事（发版、快进、pull）回主 worktree 做；主 worktree 不在主分支就停下报告，"
               "不用 --detach 绕开，也不借用别的 worktree。")
HOW_REMOVE_ZH = ("删 worktree 改用 worktree-flow 的 `remove` 子命令：先空跑，用户确认后加 `--yes`，加 `--delete-branch` 才删已合入的分支；"
                 "删没有 worktree 的分支用 `worktree-flow remove --branch <分支>`；放弃没合入的工作用 `worktree-flow abandon`。")

# orca worktree create calls in this command not yet followed by a titled set (one process per command)
CARDS = {"untitled": 0}


class Deny(Exception):
    def __init__(self, reason, user_reason):
        super().__init__(reason)
        self.reason = reason
        self.user_reason = user_reason


def deny(target, how, how_zh, target_zh=None, template=REASON, template_zh=REASON_ZH):
    raise Deny(template.format(target=target, how=how), template_zh.format(target=target_zh or target, how=how_zh))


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


# ── default branch in a linked worktree ──────────────────────────────────────

def linked_worktree(folder):
    """Return the common git dir when folder is inside a linked worktree, else None. A linked
    worktree's .git is a file pointing at a gitdir that holds `commondir` (a submodule's does not)."""
    d = os.path.abspath(os.path.expanduser(folder))
    while True:
        dot = os.path.join(d, ".git")
        if os.path.isdir(dot):
            return None
        if os.path.isfile(dot):
            with open(dot, encoding="utf-8") as f:
                line = f.readline().strip()
            if not line.startswith("gitdir:"):
                return None
            gitdir = line[7:].strip()
            gitdir = gitdir if os.path.isabs(gitdir) else os.path.join(d, gitdir)
            common = os.path.join(gitdir, "commondir")
            if not os.path.isfile(common):
                return None
            with open(common, encoding="utf-8") as f:
                c = f.read().strip()
            return os.path.normpath(c if os.path.isabs(c) else os.path.join(gitdir, c))
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def default_branches(common):
    names = {"main", "master"}
    try:
        with open(os.path.join(common, "refs", "remotes", "origin", "HEAD"), encoding="utf-8") as f:
            ref = f.read().strip()
        if ref.startswith("ref: refs/remotes/origin/"):
            names.add(ref[len("ref: refs/remotes/origin/"):])
    except OSError:
        pass
    return names


def checkout_target(sub, rest):
    """The branch `git switch|checkout` would check out and hold, else None."""
    if "--" in rest:
        return None  # files
    create = {"switch": ("-c", "-C", "--create", "--force-create"),
              "checkout": ("-b", "-B", "--orphan")}[sub]
    pos, i = [], 0
    while i < len(rest):
        t = rest[i]
        if t in ("--detach", "-d"):  # -d is --detach for both switch and checkout
            return None
        if t in create:
            return rest[i + 1] if i + 1 < len(rest) else None
        if "=" in t and t.split("=", 1)[0] in create:
            return t.split("=", 1)[1]
        if not t.startswith("-"):
            pos.append(t)
        i += 1
    if len(pos) != 1:
        return None  # none, or `checkout <tree-ish> <paths>`
    return pos[0]


def check_switch(sub, rest, folder):
    if not folder:  # None or UNKNOWN
        return
    target = checkout_target(sub, rest)
    if not target:
        return
    common = linked_worktree(folder)
    if common and target in default_branches(common):
        deny(f"git {sub} {target} (in a linked worktree)", HOW_MAIN, HOW_MAIN_ZH,
             f"git {sub} {target}（在 linked worktree 里）", REASON_MAIN, REASON_MAIN_ZH)


# ── command checks ───────────────────────────────────────────────────────────

def parse_opts(args, short_val="", long_val=()):
    """Split git-style arguments: (short flags, long flag names, positionals).
    A short option in short_val takes the rest of its cluster or the next argument as its value;
    everything after `--` is a positional."""
    shorts, longs, pos, i = set(), set(), [], 0
    while i < len(args):
        t = args[i]
        if t == "--":
            pos.extend(args[i + 1:])
            break
        if t.startswith("--"):
            name = t[2:].split("=", 1)[0]
            longs.add(name)
            if "=" not in t and name in long_val:
                i += 1
        elif t.startswith("-") and len(t) > 1:
            for k, ch in enumerate(t[1:]):
                shorts.add(ch)
                if ch in short_val:
                    if k == len(t) - 2:
                        i += 1  # value is the next argument
                    break
        else:
            pos.append(t)
        i += 1
    return shorts, longs, pos


def long_opt(longs, full, shortest):
    """git takes any unique prefix of a long option; `shortest` is the shortest unambiguous one."""
    return any(len(name) >= shortest and full.startswith(name) for name in longs)


GIT_OPTS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
BRANCH_OPTS_WITH_ARG = ("set-upstream-to", "contains", "no-contains", "merged", "no-merged",
                        "points-at", "sort", "format")


UNKNOWN = ""  # a folder the hook cannot read statically ($VAR, `cd -`, ...): the default-branch check allows


def join_dir(cwd, word):
    """cwd after moving to word; UNKNOWN when word holds an expansion or glob, or cwd is unknown."""
    if not all(k in ("lit", "tilde") for k, _ in word):
        return UNKNOWN
    d = os.path.expanduser(text_of(word))
    if os.path.isabs(d):
        return d
    return os.path.join(cwd, d) if cwd else UNKNOWN


def check_git(args, cwd=None):
    i, folder = 0, cwd
    while i < len(args):
        t = text_of(args[i])
        if t == "-C" and i + 1 < len(args):
            folder = join_dir(folder, args[i + 1])
            i += 2
        elif t in GIT_OPTS_WITH_ARG:
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            break
    if i >= len(args):
        return
    sub, rest = text_of(args[i]), [text_of(w) for w in args[i + 1:]]
    if sub in ("switch", "checkout"):
        check_switch(sub, rest, folder)
    if sub == "worktree":
        action = next((t for t in rest if not t.startswith("-")), None)
        if action == "add":
            deny("git worktree add", HOW_NEW, HOW_NEW_ZH)
        if action == "remove":
            deny("git worktree remove", HOW_REMOVE, HOW_REMOVE_ZH)
    if sub == "branch":
        shorts, longs, _ = parse_opts(rest, short_val="u", long_val=BRANCH_OPTS_WITH_ARG)
        delete = "d" in shorts or long_opt(longs, "delete", 3)
        force = "f" in shorts or long_opt(longs, "force", 3)
        if "D" in shorts or (delete and force):
            deny("git branch -D", HOW_REMOVE, HOW_REMOVE_ZH)


def check_orca(args):
    # The subcommand is the first word after options; options listed here take the next word as value.
    words, i = [text_of(w) for w in args], 0
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ORCA_OPTS_WITH_ARG else 1
    if i >= len(words) or words[i] != "worktree":
        return
    action = next((t for t in words[i + 1:] if not t.startswith("-")), None)
    if action in ("rm", "remove"):
        deny("orca worktree rm", HOW_REMOVE, HOW_REMOVE_ZH)
    if action == "create" and not {"--help", "-h"} & set(words):
        CARDS["untitled"] += 1
    if action == "set":
        for k, t in enumerate(words):
            if t.startswith("--display-name=") and t.split("=", 1)[1].strip() \
                    or t == "--display-name" and k + 1 < len(words) and words[k + 1].strip():
                CARDS["untitled"] = max(0, CARDS["untitled"] - 1)  # a set before the create titles another card
                break


def check_command(words, depth, cwd=None):
    """Check one simple command; returns the new cwd for `cd <dir>`, else None."""
    words, _, chdir = strip_wrappers(words)
    if not words:
        return None
    name = basename(words[0])
    args = words[1:]
    if name in ("cd", "pushd", "popd"):
        if name != "popd" and len(args) == 1 and text_of(args[0]) != "-":
            return join_dir(cwd, args[0])
        return UNKNOWN
    if chdir is not None:
        cwd = join_dir(cwd, chdir)
    if name == "git":
        check_git(args, cwd)
    elif name in ORCA_NAMES or ORCA_VAR.match(text_of(words[0])):
        check_orca(args)
    elif name in SHELLS:
        for idx, w in enumerate(args):
            t = text_of(w)
            if t.startswith("-") and not t.startswith("--") and "c" in t[1:] and is_literal(w):
                if idx + 1 < len(args):
                    check_text(text_of(args[idx + 1]), depth + 1, cwd)
                break
            if not t.startswith("-"):
                break
    elif name == "eval":
        check_text(" ".join(text_of(w) for w in args), depth + 1, cwd)
    return None


def check_text(command, depth=0, cwd=None):
    if depth > MAX_DEPTH:
        return
    for item in split_commands(tokenize(command)):
        if item[0] == "sub":
            check_text(item[1], depth + 1, cwd)
        elif item[0] == "cmd":
            new = check_command(item[1], depth, cwd)
            if new is not None:
                cwd = new


def deny_reason(tool, command, cwd=None):
    """(English reason for the agent, Chinese reason for the user), or None when the call may run."""
    try:
        if tool in WORKTREE_TOOLS:
            deny(tool + " tool", HOW_NEW, HOW_NEW_ZH, tool + " 工具")
        check_text(command, 0, cwd)
        if CARDS["untitled"]:
            raise Deny(REASON_TITLE.format(how=HOW_TITLE), REASON_TITLE_ZH.format(how=HOW_TITLE_ZH))
    except Deny as d:
        return d.reason, d.user_reason
    return None


def main() -> int:
    if os.environ.get("WORKTREE_GUARD") == "0":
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
        command = ""
        if tool in SHELL_TOOLS:
            if not isinstance(tool_input, dict):
                return 0
            command = tool_input.get("CommandLine") or tool_input.get("command") or tool_input.get("cmd")
            if isinstance(command, list) and all(isinstance(c, str) for c in command):
                command = " ".join("'" + c.replace("'", "'\\''") + "'" for c in command)
            if not isinstance(command, str) or len(command) > MAX_COMMAND_CHARS:
                return 0
        elif tool not in WORKTREE_TOOLS:
            return 0
        cwd = None
        if isinstance(tool_input, dict):
            cwd = tool_input.get("cwd") or tool_input.get("workdir")
        if not cwd:
            cwd = payload.get("cwd")
        roots = payload.get("workspace_roots")
        if not cwd and isinstance(roots, list) and roots and isinstance(roots[0], str):
            cwd = roots[0]
        if not isinstance(cwd, str) or not cwd:
            cwd = os.getcwd()
        denied = deny_reason(tool, command, cwd)
        if not denied:
            return 0
        reason, user_reason = denied
        if is_agy:
            sys.stdout.write(json.dumps({
                "decision": "deny",
                "reason": REASON_TAG + reason,
            }, ensure_ascii=False) + "\n")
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
