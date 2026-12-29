#!/usr/bin/env python3
"""delete-guard.py — PreToolUse hook (Bash): deny shell commands that delete files an agent cannot get back.

Works in Claude Code and Codex (plugin hooks/hooks.json) and in Grok Build (a hook file that runs this
script). It is meant for agents run with full permissions: it only stops an agent from deleting by
mistake. It is a guard against accidents, not a sandbox: eval of a variable, a Python or
Node one-liner that deletes files, and anything else it cannot read statically still run.

Denied (each pipeline segment is checked; `;` `&&` `||` `|` `&` newlines, `$(...)`, backticks and the
string given to `bash -c` / `sh -c` / `zsh -c` / `eval` are split out and checked too):
  - recursive rm in any spelling: -r -R -rf -fr -Rf, `-r -f`, --recursive, flags after the target,
    /bin/rm, \\rm, `command rm`, `sudo rm`, `xargs rm -r`, unless every target is inside a temp root
  - find ... -delete and find ... -exec/-execdir/-ok rm, unless every start path is inside a temp root
  - git reset --hard, git clean -f/--force (not -n/--dry-run), git checkout -- <path>, git checkout .,
    git restore without --staged (or with --worktree), git stash drop, git stash clear
Allowed: non-recursive rm, trash, git restore --staged, and recursive deletes whose targets all resolve
inside /tmp, /private/tmp, /var/folders, /private/var/folders or $TMPDIR — including variables assigned
earlier in a flat linear sequence to a safe literal temp path (`dir=/tmp/bar`) or a safe absolute-temp
`mktemp` call (`TMP=$(mktemp -d) && ...`, `TMP=$(mktemp -d) || exit 1; ...`, or bare double-quoted
`rm -rf "$TMP"` / `"${TMP:?}/sub"` after unguarded `mktemp`). Any complex control flow (`if`, loops,
`case`, `{...}`, `(...)`, functions, pipelines, `&`, `!`, other `||`) or mutating builtin resets tracked
variables immediately (fail-closed). A target that cannot be resolved (an unset/unknown variable, a $'...'
string, brace expansion, a glob whose fixed part is outside a temp root, xargs input, `{}` unless every
find start point is safe, a relative path with no known cwd) counts as outside. Relative paths are checked
against every cwd the command may run in: `cd X && cmd` runs cmd in X, but after `;`, `||`, `|`, `&` or a
newline cd may have failed, so both X and the old cwd count; `env -C dir` / `sudo -D dir` set the inner
command's cwd; a command substitution uses the cwd where it appears. An unquoted heredoc body's $(...) and
backticks are checked; a quoted heredoc body is not.

Input: hook JSON on stdin. Claude and Codex send tool_name "Bash" with tool_input.command; Grok sends
toolName "run_terminal_command" with toolInput.command (and the Claude-style names too). The working
directory comes from tool_input.cwd/workdir, else the payload's cwd.
Output on deny: {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",
"permissionDecisionReason":...}}; all three hosts read it, and the reason opens with `[delete-guard] `.
For rm and find the reason names a trash command for this system: `trash` on macOS, `trash-put` or
`gio trash` on Linux (including WSL); without one it suggests `mv <path> /tmp/` or asking the user.
Exit code is always 0. Every error, missing
field or non-shell tool allows the call (fail-open). Standard library only, no network.

Usage: delete-guard.py
Env:   DELETE_GUARD=0   disable entirely
"""
import json
import os
import re
import shutil
import sys
from collections import namedtuple

MAX_COMMAND_CHARS = 512_000
MAX_DEPTH = 8
MAX_TRACKED_PATH_CHARS = 1024
MAX_REALPATH_CALLS = 64
MAX_REALPATH_CHARS = 8_192
MAX_TRACKED_CHARS = 131_072
SHELL_TOOLS = {"Bash", "run_terminal_command", "run_command", "Shell", "shell", "local_shell", "exec_command"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "fi", "done"}
TMPDIR_VAR = re.compile(r"^\$\{?TMPDIR(?::?-[^}]*)?\}?$")
TMPDIR_DEFAULT = re.compile(r"^\$\{TMPDIR(:?)-([^}]*)\}$")
VAR_REF = re.compile(r"^\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?)\?[^}]*)?\})$")
VAR_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MUTATING_PARAM = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*(?:\[[^]]*\])?:?=")
PRINTF_N_CONV = re.compile(r"%[^a-zA-Z%]*[hljztLq]*n")
MKTEMP_SYNTH = "/tmp/__delete_guard_mktemp__"
_MKTEMP_CWD = object()
UNSAFE_UNQUOTED = set(" \t\r\n*?[{")
CONTROL_BARRIERS = {"if", "then", "elif", "else", "fi", "for", "select", "while", "until", "do", "done",
                    "case", "esac", "{", "}", "[[", "function", "!"}
COMPOUND_OPEN = {"if", "for", "select", "while", "until", "case", "{"}
COMPOUND_CLOSE = {"fi", "done", "esac", "}"}
LOOP_OPEN = {"for", "select", "while", "until"}
BARRIER_BUILTINS = {"eval", "source", ".", "unset", "read", "mapfile", "readarray", "local", "declare",
                    "typeset", "set", "shift", "getopts", "exec", "builtin", "command", "readonly", "trap", "let"}
TAINT_TMPDIR_BUILTINS = {"eval", "source", ".", "exec", "builtin", "command", "let"}
SUBPROC_WRAPPERS = {"env", "sudo", "doas", "nohup", "nice", "timeout", "gtimeout", "xargs", "stdbuf", "caffeinate"}
SPECIAL_BUILTINS = {":", ".", "eval", "exec", "export", "readonly", "set", "shift", "times", "trap", "unset"}
SPECIAL_VARS = frozenset({
    "_", "PWD", "OLDPWD", "RANDOM", "SRANDOM", "LINENO", "SECONDS", "EPOCHSECONDS", "EPOCHREALTIME",
    "REPLY", "OPTARG", "OPTIND", "PIPESTATUS", "BASH_REMATCH", "status", "MATCH", "MBEGIN", "MEND",
    "path", "cdpath", "fpath", "manpath", "mailpath", "module_path",
    "PATH", "CDPATH", "FPATH", "MANPATH", "MAILPATH", "MODULE_PATH",
})

# Label that opens every deny reason, so this hook's denials can be counted from session logs
REASON_TAG = "[delete-guard] "
REPO_URL = "https://github.com/Adonis0123/adonis-skills"
# The agent acts on these reasons, so they are in English; anything it asks the user goes out in Chinese.
RM_REASON = ("This command recursively deletes paths outside the temp directories ({target}), "
             "and they cannot be recovered. {alternative}")
FIND_REASON = ("This `find` deletes files outside the temp directories (starting at {target}), "
               "and they cannot be recovered. {alternative}")
GIT_REASON = ("`{target}` discards uncommitted changes, and they cannot be recovered. "
              "To undo only what you just changed, revert it with the edit tool. "
              "If the changes really must go, first save a patch with `git diff -- <path> > \"$TMPDIR/discard.patch\"`, "
              "then ask the user in Chinese to confirm before running it. "
              "Do not switch to `git stash` and then drop: drop is denied too.")
TRASH_HINT = "Use `{command} <path>` instead: files in the trash can be recovered."
NO_TRASH_HINT = ("No trash command was found on this machine: move the files to a temp directory with "
                 "`mv <path> /tmp/`, or ask the user in Chinese to delete them.")
SUPPORT_NOTE = (" (Alternatives are given only for macOS and Linux, including WSL; PRs for other systems are welcome: "
                + REPO_URL + ")")


def trash_command(platform=None, which=shutil.which):
    """The trash command for this system, or None: macOS `trash` (built into recent macOS),
    Linux `trash-put` (trash-cli, made for the command line), else `gio trash` (GLib)."""
    platform = platform or sys.platform
    if platform == "darwin":
        return "trash" if which("trash") else None
    if platform.startswith("linux"):
        if which("trash-put"):
            return "trash-put"
        if which("gio"):
            return "gio trash"
    return None


def alternative(platform=None, which=shutil.which):
    command = trash_command(platform, which)
    return (TRASH_HINT.format(command=command) if command else NO_TRASH_HINT) + SUPPORT_NOTE


class Deny(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ── tokenizer ────────────────────────────────────────────────────────────────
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
    in_word, word_start = False, 0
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
        if not in_word:
            word_start = i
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
            parts.append(("qlit", s[i + 1:i + 2]))
            in_word = True
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            parts.append(("qlit", s[i + 1:j]))
            in_word = True
            i = j + 1
            continue
        if c == '"':
            in_word = True
            i += 1
            buf = []
            parts.append(("qlit", ""))
            while i < n and s[i] != '"':
                d = s[i]
                if d == "\\" and i + 1 < n and s[i + 1] in '$`"\\\n':
                    buf.append(s[i + 1])
                    i += 2
                elif d == "$":
                    part, i2 = _read_dollar(s, i, subs)
                    if part[0] == "exp":
                        if buf:
                            parts.append(("qlit", "".join(buf)))
                            buf = []
                        parts.append(("qexp", part[1]))
                    else:
                        buf.append("$")
                    i = i2
                elif d == "`":
                    j = s.find("`", i + 1)
                    j = n if j < 0 else j
                    subs.append(s[i + 1:j])
                    if buf:
                        parts.append(("qlit", "".join(buf)))
                        buf = []
                    parts.append(("qexp", s[i:j + 1]))
                    i = j + 1
                else:
                    buf.append(d)
                    i += 1
            if buf:
                parts.append(("qlit", "".join(buf)))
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
            tokens.append(("op", "redir:&>" if op == "&>" else op))
            i += len(op)
            continue
        if c in "<>":
            # Only unquoted/unescaped ASCII digits before `<`/`>` form an fd number (`"2">` is NOT fd 2)
            raw_word = s[word_start:i] if in_word else ""
            fd = raw_word if (in_word and raw_word.isascii() and raw_word.isdigit()) else ""
            if in_word and not fd:
                flush()
            parts, in_word = [], False
            if s.startswith("<<", i) and not s.startswith("<<<", i):
                m = HEREDOC_START.match(s, i)
                if m:
                    delim = next(g for g in m.groups() if g is not None)
                    heredocs.append((delim, m.group(4) is None))
                    tokens.append(("op", "heredoc"))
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
            tokens.append(("op", f"redir:{fd}{s[i:j]}"))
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
    """Group tokens into simple commands. Items: ("cmd", words, operator after it or None, has_redir, redir_mut),
    ("sub", text) for a command substitution, and ("(", None) / (")", operator after it or None)."""
    out, words, skip_next, has_redir, redir_mut = [], [], False, False, False
    for kind, val in tokens:
        if kind == "sub":
            out.append(("sub", val))
            continue
        if kind == "word":
            if skip_next:
                if _has_mutating_exp([val]):
                    redir_mut = True
                skip_next = False
                continue
            words.append(val)
            continue
        if val.startswith("redir:"):
            has_redir = True
            skip_next = True
            continue
        if val == "heredoc":
            has_redir = True
            continue
        if words:
            out.append(("cmd", words, val, has_redir, redir_mut))
        elif val not in ("(", ")") and out and out[-1][0] == ")" and out[-1][1] is None:
            out[-1] = (")", val)
            if redir_mut:
                out.append(("cmd", [], None, True, True))
        elif redir_mut:
            out.append(("cmd", [], val, has_redir, True))
        words, has_redir, redir_mut = [], False, False
        if val in ("(", ")"):
            out.append((val, None))
    if words or redir_mut:
        out.append(("cmd", words, None, has_redir, redir_mut))
    return out


def text_of(word):
    return "".join(t for _, t in word)


def is_literal(word):
    return all(k in ("lit", "qlit") for k, _ in word)


def _is_unquoted_word(word):
    return bool(word) and all(k == "lit" for k, _ in word)


def _nonempty_parts(parts):
    return [p for p in parts if not (p[0] in ("lit", "qlit") and p[1] == "")]


# ── path checks ──────────────────────────────────────────────────────────────

def temp_roots():
    roots = ["/tmp", "/private/tmp", "/var/folders", "/private/var/folders"]
    tmp = os.environ.get("TMPDIR")
    if tmp and os.path.isabs(tmp):
        roots.append(os.path.normpath(tmp))
    return roots


_ROOT_CACHE = (None, None, None)


def _root_info():
    """Cached (roots_set, root_realpath_map) keyed by os.environ['TMPDIR']."""
    global _ROOT_CACHE
    cur = os.environ.get("TMPDIR")
    if _ROOT_CACHE[0] == cur and _ROOT_CACHE[1] is not None:
        return _ROOT_CACHE[1], _ROOT_CACHE[2]
    roots, rmap = set(), {}
    for root in temp_roots():
        r, rr = root.rstrip("/") or "/", os.path.realpath(root).rstrip("/") or "/"
        roots.update({r, rr})
        rmap[r] = rmap[rr] = rr
    _ROOT_CACHE = (cur, frozenset(roots), rmap)
    return _ROOT_CACHE[1], _ROOT_CACHE[2]


def _real(path, rmap=None, tracker=None):
    """realpath of the parent directory plus the last name (rm does not follow a final symlink)."""
    path = os.path.normpath(path)
    parent, name = os.path.split(path)
    if rmap is not None and parent in rmap:
        parent = rmap[parent]
    else:
        if tracker is not None and not tracker.charge_realpath(parent):
            return None
        try:
            parent = os.path.realpath(parent)
        except OSError:
            pass
    return os.path.join(parent, name) if name else parent


def inside_temp(path, allow_root=False, resolve_final=False, tracker=None, is_mktemp=False):
    if is_mktemp:
        return True
    path = os.path.normpath(path)
    roots, rmap = _root_info()
    under = lambda c: (allow_root or c not in roots) and any(c.startswith(r + "/") or (allow_root and c == r) for r in roots)
    # both the path as written and with symlinked parents resolved must be inside a temp root
    if not under(path):
        return False
    rp = _real(path, rmap, tracker)
    if rp is None or not under(rp):
        return False
    if resolve_final:
        if path in rmap:
            final = rmap[path]
        else:
            if tracker is not None and not tracker.charge_realpath(path):
                return False
            try:
                final = os.path.realpath(path)
            except OSError:
                return False
        if not under(final):
            return False
    return True


# ── linear safe temp variable allowlist (flat O(N), fail-closed) ─────────────

SafeVar = namedtuple("SafeVar", "raw nonempty word_safe is_root is_mktemp", defaults=(False,))


class Tracker:
    __slots__ = ("tracked", "ifs_tainted", "tmpdir_tainted", "tmpdir_val", "permanent_taint",
                 "tmpdir_exported", "_budget")
    def __init__(self, ifs=False, tmp_t=False, tmp_v=None, perm=False, tmp_exp=True, budget=None):
        self.tracked = {}
        self.ifs_tainted, self.tmpdir_tainted, self.tmpdir_val = ifs, tmp_t, tmp_v
        self.permanent_taint, self.tmpdir_exported = perm, tmp_exp
        self._budget = budget if budget is not None else [0, 0, 0]
    def child(self, force_tmp_taint=False, force_perm=False, force_ifs=False):
        if force_perm:
            return Tracker(True, True, None, True, False, self._budget)
        if force_tmp_taint:
            return Tracker(self.ifs_tainted or force_ifs, True, None, self.permanent_taint, False, self._budget)
        return Tracker(self.ifs_tainted or force_ifs, self.tmpdir_tainted, self.tmpdir_val,
                       self.permanent_taint, self.tmpdir_exported, self._budget)
    def taint_tmpdir(self):
        self.tmpdir_tainted, self.tmpdir_val = True, None
    def exhaust_budget(self):
        self.permanent_taint = True
        self.taint_tmpdir()
        self.tracked.clear()
    def charge_realpath(self, path):
        self._budget[0] += 1
        self._budget[1] += len(path)
        if self._budget[0] > MAX_REALPATH_CALLS or self._budget[1] > MAX_REALPATH_CHARS:
            self.exhaust_budget()
            return False
        return True
    def charge_tracked(self, raw):
        if len(raw) > MAX_TRACKED_PATH_CHARS:
            return False
        self._budget[2] += len(raw)
        if self._budget[2] > MAX_TRACKED_CHARS:
            self.exhaust_budget()
            return False
        return True


def _is_word_safe(text): return not any(ch in UNSAFE_UNQUOTED for ch in text)
def _has_dotdot(text): return any(seg == ".." for seg in text.split("/"))
def _has_cmdsub(parts):
    return any(k in ("exp", "qexp") and ((t.startswith("$(") and not t.startswith("$((")) or t.startswith("`")) for k, t in parts)
def _has_caller_exp(word): return any(k in ("exp", "qexp", "ansi") for k, _ in word)
def _has_mutating_exp(words):
    return any(
        (k in ("exp", "qexp") and ("$((" in t or MUTATING_PARAM.search(t)))
        for w in words for k, t in w
    ) or any("$[" in text_of(w) for w in words)


def _split_assignment(word):
    """If word is an unquoted shell assignment, return (name, op, rhs_parts) else None."""
    if not word or word[0][0] != "lit" or word[0] == ("lit", ""):
        return None
    lhs = []
    for idx, (k, t) in enumerate(word):
        if k != "lit" or len(t) != 1:
            break
        if t == "=":
            name = "".join(lhs)
            if VAR_NAME.match(name):
                return (name, "=", word[idx + 1:])
            return (name[:-1], "+=", word[idx + 1:]) if name.endswith("+") and VAR_NAME.match(name[:-1]) else None
        lhs.append(t)
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\[[^]]*\]\+?=", text_of(word))
    return (m.group(1), "array", []) if (m and word[0][0] == "lit") else None


def _slice_after(word, nchars):
    rem, out = nchars, []
    for k, t in word:
        if rem <= 0: out.append((k, t))
        elif len(t) <= rem: rem -= len(t)
        else: out.append((k, t[rem:])); rem = 0
    return out


def _tmpdir_state(tracker):
    """Return ('unset',), ('empty',), ('raw', raw_str, word_safe), or None when tainted/invalid."""
    if tracker is not None and tracker.tmpdir_tainted:
        return None
    tval = tracker.tmpdir_val if tracker is not None else None
    if tval is None:
        raw = os.environ.get("TMPDIR")
        if raw is None or raw == "":
            return ("unset",) if raw is None else ("empty",)
        return ("raw", raw, _is_word_safe(raw)) if os.path.isabs(raw) else None
    return tval if tval in (("unset",), ("empty",)) else (("raw", tval.raw, tval.word_safe) if tval.nonempty else None)


def _resolve_tmpdir_expr(expr, tracker):
    st = _tmpdir_state(tracker)
    if st is None:
        return None
    if st[0] == "raw":
        return (st[1], st[2])
    m = TMPDIR_DEFAULT.match(expr)
    if not m or (st[0] == "empty" and m.group(1) != ":"):
        return None
    d = m.group(2)
    if not d or not os.path.isabs(d) or _has_dotdot(d) or any(ch in d for ch in "$`\\*?[{'\""):
        return None
    return (d, _is_word_safe(d))


def _effective_tmpdir(tracker):
    st = _tmpdir_state(tracker)
    if st is None:
        return None
    if st[0] in ("unset", "empty"):
        return ("/tmp", True)
    return (st[1], st[2]) if inside_temp(st[1], True, resolve_final=True, tracker=tracker) else None


def _expand_var_prefix(parts, tracker, allow_empty_bare=False, split_words=True):
    """Expand leading $TMPDIR or tracked SafeVar -> (prefix, pws, rest, is_mktemp) | ('empty_noop',) | None."""
    quoted, expr, rest = (parts[0][0] == "qexp"), parts[0][1], parts[1:]
    if TMPDIR_VAR.match(expr):
        res = _resolve_tmpdir_expr(expr, tracker)
        if not res or (split_words and not quoted and tracker is not None and (tracker.ifs_tainted or not res[1])):
            return None
        return (res[0], res[1], rest, False)
    m = VAR_REF.match(expr)
    sv = tracker.tracked.get(m.group(1) or m.group(2)) if (m and tracker is not None) else None
    rt = text_of(rest)
    if sv is None or any(k in ("exp", "qexp", "ansi") for k, _ in rest) or _has_dotdot(rt):
        return None
    if not sv.nonempty and m.group(3) != ":":
        return ("empty_noop",) if (allow_empty_bare and quoted and not rest) else None
    if (split_words and not quoted and (tracker.ifs_tainted or not sv.word_safe)) or (sv.is_mktemp and sv.raw == MKTEMP_SYNTH and rest and not rt.startswith("/")):
        return None
    return (sv.raw, sv.word_safe, rest, sv.is_mktemp)


def _resolve_abs_temp_word(word, tracker, allow_root=False, split_words=True, resolve_final=False):
    """Resolve a literal / $TMPDIR / tracked SafeVar word to (raw, word_safe, is_root, is_mktemp) or None."""
    parts = _nonempty_parts(word)
    if not parts or any(k in ("glob", "ansi", "tilde") for k, _ in parts):
        return None
    prefix, pws, is_mk = "", True, False
    if parts[0][0] in ("exp", "qexp"):
        exp = _expand_var_prefix(parts, tracker, split_words=split_words)
        if not exp or exp == ("empty_noop",):
            return None
        prefix, pws, parts, is_mk = exp
    if any(k in ("exp", "qexp", "ansi", "glob") for k, _ in parts):
        return None
    raw = prefix + text_of(parts)
    if tracker is not None and not tracker.charge_tracked(raw):
        return None
    if not raw.startswith("/") or _has_dotdot(raw) or not inside_temp(raw, allow_root=allow_root, resolve_final=resolve_final, tracker=tracker, is_mktemp=is_mk):
        return None
    roots, _ = _root_info()
    return (raw, pws and _is_word_safe(raw), (not is_mk) and (os.path.normpath(raw) in roots), is_mk)


def _is_safe_mktemp(cmd_text, tracker):
    """Return (is_safe, word_safe) for a single absolute-temp-rooted mktemp command."""
    tokens = tokenize(cmd_text)
    if any(k == "sub" for k, _ in tokens):
        return False, False
    for idx, (k, v) in enumerate(tokens):
        if k == "op":
            nxt = tokens[idx + 1] if idx + 1 < len(tokens) else (None, None)
            if v not in ("redir:2>", "redir:2>>", "redir:2>|") or nxt[0] != "word" or not is_literal(nxt[1]) or text_of(nxt[1]) != "/dev/null":
                return False, False
    items = split_commands(tokens)
    if len(items) != 1 or items[0][0] != "cmd" or items[0][2] is not None:
        return False, False
    words = items[0][1]
    if not words or not is_literal(words[0]) or basename(words[0]) != "mktemp" or ("/" in text_of(words[0]) and not text_of(words[0]).startswith("/")):
        return False, False
    p_dir = t_arg = suf = None
    use_td = has_t = opts_done = False
    pos, j, args = [], 0, words[1:]
    while j < len(args):
        w, t = args[j], text_of(args[j])
        if not opts_done and is_literal(w) and t == "--":
            opts_done = True; j += 1; continue
        if not opts_done and t.startswith("-") and len(t) > 1:
            if t.startswith("--"):
                if is_literal(w) and t in ("--directory", "--quiet", "--dry-run"): j += 1; continue
                if is_literal(w) and t == "--tmpdir": use_td = True; j += 1; continue
                if t.startswith("--tmpdir="): p_dir = _slice_after(w, 9); j += 1; continue
                if t.startswith("--suffix="): suf = _slice_after(w, 9); j += 1; continue
                if is_literal(w) and t == "--suffix" and j + 1 < len(args): suf = args[j + 1]; j += 2; continue
                return False, False
            step = 1
            for k, ch in enumerate(t[1:]):
                if ch in ("d", "q", "u"): continue
                if ch == "p":
                    if k < len(t) - 2: p_dir = _slice_after(w, k + 2)
                    elif j + 1 < len(args): p_dir = args[j + 1]; step = 2
                    else: return False, False
                    break
                if ch == "t":
                    has_t = True
                    if k < len(t) - 2: t_arg = _slice_after(w, k + 2)
                    elif j + 1 < len(args) and not text_of(args[j + 1]).startswith("-"): t_arg = args[j + 1]; step = 2
                    break
                return False, False
            j += step; continue
        pos.append(w); j += 1

    simple = lambda w: bool(w and is_literal(w) and text_of(w) and "/" not in text_of(w) and text_of(w) not in (".", ".."))
    if suf is not None and not simple(suf):
        return False, False
    ws = _is_word_safe(text_of(suf)) if suf is not None else True
    p_raw, p_mk = None, False
    if p_dir is not None:
        pr = _resolve_abs_temp_word(p_dir, tracker, allow_root=True, resolve_final=True)
        if not pr: return False, False
        p_raw, ws, p_mk = pr[0], ws and pr[1], pr[3]
    if has_t:
        td, pre = _effective_tmpdir(tracker), (t_arg if t_arg is not None else (pos[0] if len(pos) == 1 else None))
        if not td or (t_arg is not None and pos) or len(pos) > 1 or (pre is not None and not simple(pre)):
            return False, False
        return True, (ws and td[1] and (_is_word_safe(text_of(pre)) if pre is not None else True))
    if not pos:
        td = None if p_dir is not None else _effective_tmpdir(tracker)
        return (True, ws) if p_dir is not None else ((True, ws and td[1]) if td else (False, False))
    if len(pos) > 1:
        return False, False
    tmpl = pos[0]
    if p_dir is not None or use_td:
        if p_dir is None:
            td = _effective_tmpdir(tracker)
            if not td: return False, False
            p_raw, ws = td[0], ws and td[1]
        tt = text_of(tmpl)
        if is_literal(tmpl) and tt and not tt.startswith("/") and not _has_dotdot(tt):
            joined = os.path.join(p_raw, tt)
            return (True, ws and _is_word_safe(tt)) if inside_temp(joined, False, tracker=tracker, is_mktemp=p_mk) else (False, False)
    tr = _resolve_abs_temp_word(tmpl, tracker, allow_root=False)
    return (True, ws and tr[1]) if tr else (False, False)


def _is_bare_exit(words):
    return (bool(words) and is_literal(words[0]) and text_of(words[0]) == "exit"
            and (len(words) == 1 or (len(words) == 2 and is_literal(words[1]) and bool(re.match(r"^[0-9]+$", text_of(words[1]))))))


def _is_readonly_trap(args):
    return not args or (is_literal(args[0]) and text_of(args[0]) in ("-l", "-p"))


def _printf_may_mutate(args):
    i = 0
    while i < len(args):
        t = text_of(args[i])
        if t == "--" and is_literal(args[i]):
            i += 1; break
        if t.startswith("-v"):
            return True
        if t.startswith("-") and len(t) > 1 and is_literal(args[i]):
            i += 1; continue
        break
    if i >= len(args) or not is_literal(args[i]):
        return True
    return bool(PRINTF_N_CONV.search(text_of(args[i]).replace("%%", "")))


def resolve_target(word, cwd, tracker=None, allow_empty_bare=False):
    """Return (path, allow_root, resolve_final, is_mktemp) or ('empty_noop',) for a resolvable word, else None."""
    parts = _nonempty_parts(word)
    prefix, is_mk = "", False
    if parts and parts[0][0] == "tilde":
        rest = text_of(parts[1:2]) if len(parts) > 1 else ""
        if len(parts) > 1 and not (parts[1][0] == "lit" and rest.startswith("/")):
            return None  # ~user or ~$x
        prefix = os.path.expanduser("~")
        parts = parts[1:]
    elif parts and parts[0][0] in ("exp", "qexp"):
        exp = _expand_var_prefix(parts, tracker, allow_empty_bare=allow_empty_bare)
        if not exp or exp == ("empty_noop",):
            return exp
        prefix, _, parts, is_mk = exp
    if any(k in ("exp", "qexp", "ansi") for k, _ in parts):
        return None  # a variable, substitution or $'...' escape: the real path is unknown
    if any(k == "glob" and t in ("{", "{}") for k, t in parts):
        return None  # brace expansion can name any path, e.g. /tmp/{a,../Users/you}
    glob_at = next((idx for idx, (k, _) in enumerate(parts) if k == "glob"), None)
    if glob_at is not None:
        # Reject traversal past a wildcard segment (e.g. $d/*/build or $d/*/), which can follow symlinks.
        tail = text_of(parts[glob_at:])
        if "/" in tail or ".." in tail:
            return None
        fixed = prefix + text_of(parts[:glob_at])
        directory = fixed[:fixed.rfind("/") + 1] if "/" in fixed else ""
        if not directory.startswith("/"):
            if cwd is _MKTEMP_CWD:
                if _has_dotdot(directory):
                    return None
                return (os.path.join(MKTEMP_SYNTH, directory), True, True, True)
            if not cwd:
                return None
            directory = os.path.join(cwd, directory)
        return (directory, True, True, is_mk)
    path = prefix + text_of(parts)
    if not path:
        return None
    if not path.startswith("/"):
        if cwd is _MKTEMP_CWD:
            if _has_dotdot(path):
                return None
            return (os.path.join(MKTEMP_SYNTH, path), False, path.endswith("/") or path.rstrip("/").endswith("/."), True)
        if not cwd:
            return None
        path = os.path.join(cwd, path)
    traverses_final = path.endswith("/") or path.rstrip("/").endswith("/.")
    return (path, False, traverses_final, is_mk)


def target_safe(word, cwds, allow_root=False, tracker=None, allow_empty_bare=False, resolve_final=False):
    """True when the word resolves inside a temp dir from every cwd the command may run in."""
    for cwd in cwds or (None,):
        resolved = resolve_target(word, cwd, tracker, allow_empty_bare=allow_empty_bare)
        if resolved == ("empty_noop",):
            continue
        if not (resolved and inside_temp(resolved[0], resolved[1] or allow_root,
                                         resolve_final=(resolved[2] or resolve_final),
                                         tracker=tracker, is_mktemp=resolved[3])):
            return False
    return True


def change_dir(word, cwds, tracker=None):
    """The set of cwds after `cd <word>` from each of cwds; None marks an unknown directory."""
    out = set()
    for cwd in cwds or (None,):
        resolved = resolve_target(word, cwd, tracker) if word is not None else (os.path.expanduser("~"), False, False, False)
        if not resolved or resolved == ("empty_noop",) or resolved[1]:
            out.add(None)
        elif resolved[3]:
            out.add(_MKTEMP_CWD)
        elif inside_temp(resolved[0], allow_root=True, resolve_final=True, tracker=tracker):
            norm = os.path.normpath(resolved[0])
            _, rmap = _root_info()
            try:
                out.add(rmap[norm] if norm in rmap else os.path.realpath(norm))
            except OSError:
                out.add(None)
        else:
            out.add(None)
    return frozenset(out)


# ── command checks ───────────────────────────────────────────────────────────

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
        if _split_assignment(words[i]) is not None:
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


def is_placeholder(word):
    return any(k == "glob" and t == "{}" for k, t in word)


def check_rm(args, cwds, via_xargs, ph_safe=False, tracker=None):
    """ph_safe: a `{}` from find stands for a path under start points that are all inside temp dirs."""
    recursive, targets, opts_done = False, [], False
    for w in args:
        t = text_of(w)
        if not opts_done and t == "--":
            opts_done = True
        elif not opts_done and t.startswith("--") and is_literal(w):
            # GNU rm takes any unique prefix of a long option: --r, --rec ... all mean --recursive
            recursive = recursive or "recursive".startswith(t[2:].split("=", 1)[0])
        elif not opts_done and t.startswith("-") and len(t) > 1 and is_literal(w):
            recursive = recursive or "r" in t[1:] or "R" in t[1:]
        else:
            targets.append(w)
    if not recursive:
        return
    if via_xargs:
        raise Deny(RM_REASON.format(target="paths from xargs", alternative=alternative()))
    for w in targets:
        if ph_safe and is_placeholder(w) and ".." not in text_of(w):
            continue
        if not target_safe(w, cwds, tracker=tracker, allow_empty_bare=True):
            raise Deny(RM_REASON.format(target=text_of(w), alternative=alternative()))
    if not targets:
        raise Deny(RM_REASON.format(target="none given", alternative=alternative()))


def check_find(args, cwds, depth, tracker=None):
    starts, i, follow_cli, follow_all = [], 0, False, False
    while i < len(args) and is_literal(args[i]) and text_of(args[i]) in ("-H", "-L", "-P", "-E", "-X", "-s", "-x", "-d"):
        flag = text_of(args[i])
        if flag == "-L":
            follow_all, follow_cli = True, True
        elif flag == "-H":
            follow_all, follow_cli = False, True
        elif flag == "-P":
            follow_all, follow_cli = False, False
        i += 1
    while i < len(args):
        t = text_of(args[i])
        if (t.startswith("-") and is_literal(args[i])) or t in ("(", "!", "\\("):
            break
        starts.append(args[i])
        i += 1
    expr = args[i:]
    if not starts:
        starts = [[("lit", ".")]]
    if any(is_literal(w) and text_of(w) == "-follow" for w in expr):
        follow_all = True
    safe = (not follow_all) and all(
        target_safe(w, cwds, allow_root=True, tracker=tracker, resolve_final=follow_cli)
        for w in starts
    )
    label = " ".join(text_of(w) for w in starts)
    j = 0
    while j < len(expr):
        t = text_of(expr[j])
        if t == "-delete" and not safe:
            raise Deny(FIND_REASON.format(target=label, alternative=alternative()))
        if t in ("-exec", "-execdir", "-ok", "-okdir"):
            k = j + 1
            while k < len(expr) and text_of(expr[k]) not in (";", "+"):
                k += 1
            sub = expr[j + 1:k]
            if sub:
                # the sub-command always gets checked; only `{}` is exempt, and only when every start is safe
                inner = strip_wrappers(sub)[0]
                if not safe and inner and basename(inner[0]) == "rm" and any(is_placeholder(w) for w in inner):
                    raise Deny(FIND_REASON.format(target=label, alternative=alternative()))
                check_command(sub, cwds, depth + 1, ph_safe=safe, tracker=tracker)
            j = k
        j += 1


def parse_opts(args, short_val="", long_val=()):
    """Split git-style arguments: (short flags, long flag names, positionals, saw `--`).
    A short option in short_val takes the rest of its cluster or the next argument as its value;
    everything after `--` is a positional."""
    shorts, longs, pos, dashdash, i = set(), set(), [], False, 0
    while i < len(args):
        t = args[i]
        if t == "--":
            pos.extend(args[i + 1:])
            dashdash = True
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
    return shorts, longs, pos, dashdash


GIT_OPTS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def check_git(args):
    i = 0
    while i < len(args):
        t = text_of(args[i])
        if t in GIT_OPTS_WITH_ARG:
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            break
    if i >= len(args):
        return
    sub, rest = text_of(args[i]), [text_of(w) for w in args[i + 1:]]
    if sub == "reset":
        _, longs, _, _ = parse_opts(rest)
        if "hard" in longs:
            raise Deny(GIT_REASON.format(target="git reset --hard"))
    if sub == "clean":
        shorts, longs, _, _ = parse_opts(rest, short_val="e", long_val=("exclude",))
        dry = "n" in shorts or "dry-run" in longs
        force = "f" in shorts or "force" in longs
        if force and not dry:
            raise Deny(GIT_REASON.format(target="git clean -f"))
    if sub == "checkout":
        shorts, longs, pos, dashdash = parse_opts(rest, short_val="bB", long_val=("orphan",))
        if "b" in shorts or "B" in shorts or "orphan" in longs:
            return
        if dashdash:
            raise Deny(GIT_REASON.format(target="git checkout -- <path>"))
        if "." in pos:
            raise Deny(GIT_REASON.format(target="git checkout ."))
    if sub == "restore":
        shorts, longs, _, _ = parse_opts(rest, short_val="s", long_val=("source", "pathspec-from-file"))
        if "h" in shorts or "help" in longs:
            return
        staged = "S" in shorts or "staged" in longs
        worktree = "W" in shorts or "worktree" in longs
        if not staged or worktree:
            raise Deny(GIT_REASON.format(target="git restore"))
    if sub == "stash":
        pos = parse_opts(rest)[2]
        if pos and pos[0] in ("drop", "clear"):
            raise Deny(GIT_REASON.format(target="git stash " + pos[0]))


def _assign_pure_literal(vname, aop, rhs, prev_op, tracker, and_added, exported=False):
    if vname == "IFS":
        tracker.ifs_tainted = True; tracker.tracked.pop("IFS", None); return
    if vname in SPECIAL_VARS:
        tracker.tracked.pop(vname, None); return
    if tracker.permanent_taint or aop != "=":
        tracker.tracked.pop(vname, None)
        if vname == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        return
    if not _nonempty_parts(rhs):
        tracker.tracked.pop(vname, None)
        if vname == "TMPDIR":
            if prev_op == "&&": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
            else: tracker.tmpdir_tainted, tracker.tmpdir_val, tracker.tmpdir_exported = False, ("empty",), exported
        return
    res = _resolve_abs_temp_word(rhs, tracker, allow_root=True, split_words=False)
    if not res:
        tracker.tracked.pop(vname, None)
        if vname == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        return
    sv = SafeVar(res[0], True, res[1], res[2], res[3])
    if vname == "TMPDIR":
        if prev_op == "&&": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        else: tracker.tmpdir_tainted, tracker.tmpdir_val, tracker.tmpdir_exported = False, sv, exported
    else:
        tracker.tracked[vname] = sv
        if prev_op == "&&": and_added.add(vname)


def _scan_sticky_taints(words, tracker):
    """Set sticky IFS/TMPDIR/permanent taints even inside barriered commands or control blocks."""
    for w in words:
        a = _split_assignment(w)
        if a and a[0] == "IFS": tracker.ifs_tainted = True
        elif a and a[0] == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    name, args = basename(words[0]), words[1:]
    ro_flag = any(is_literal(w) and text_of(w).startswith("-") and not text_of(w).startswith("--") and "r" in text_of(w)[1:] for w in args)
    if name == "readonly" or (name in ("declare", "typeset") and ro_flag):
        tracker.permanent_taint = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    elif name == "eval":
        tracker.permanent_taint = True; tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    elif name == "trap" and not _is_readonly_trap(args):
        tracker.permanent_taint = True; tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    elif name in TAINT_TMPDIR_BUILTINS and not (name == "command" and args and text_of(args[0]) in ("-v", "-V")):
        tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    elif name == "printf" and _printf_may_mutate(args):
        tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
    elif name in ("unset", "read", "mapfile", "readarray", "getopts", "export", "local", "declare", "typeset"):
        if name == "unset" and any(is_literal(w) and text_of(w).startswith("-") and "f" in text_of(w)[1:] for w in args):
            return
        for w in args:
            t = text_of(w)
            if t.startswith("-"): continue
            m_lhs = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\[[^]]*\])?(?:\+?=|$)", t)
            lhs = m_lhs.group(1) if m_lhs else None
            if not is_literal(w) and _split_assignment(w) is None:
                tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
            if lhs == "IFS": tracker.ifs_tainted = True
            elif lhs == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False


def _apply_linear_tracker(words, op, has_redir, prev_op, next_item, tracker, and_added, and_promoted, compound_depth=0):
    """Update flat linear Tracker for one command; return True if next_item (`|| exit`) was consumed."""
    def wipe():
        tracker.tracked.clear(); and_added.clear(); and_promoted.clear()

    if not words: return False
    rest = words
    saw_barrier = False
    while rest and _is_unquoted_word(rest[0]) and text_of(rest[0]) in CONTROL_BARRIERS:
        if text_of(rest[0]) == "function":
            tracker.permanent_taint = True; tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        saw_barrier = True; rest = rest[1:]
    if op == "(" and len(rest) == 1:
        tracker.permanent_taint = True; tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        wipe(); return False
    if saw_barrier or compound_depth > 0:
        wipe()
        if rest: _scan_sticky_taints(rest, tracker)
        return False
    if op in ("|", "|&", "&") or prev_op in ("|", "|&", "||"):
        wipe(); _scan_sticky_taints(words, tracker); return False

    asgns, i = [], 0
    while i < len(words):
        a = _split_assignment(words[i])
        if a is None: break
        asgns.append(a); i += 1
    if asgns and i == len(words):
        if len(asgns) == 1 and asgns[0][1] == "=" and not has_redir:
            vname, _, rhs = asgns[0]
            clean = _nonempty_parts(rhs)
            if len(clean) == 1 and clean[0][0] in ("exp", "qexp"):
                e = clean[0][1]
                sub = (e[2:-1] if e.startswith("$(") and not e.startswith("$((") and e.endswith(")")
                       else (e[1:-1] if e.startswith("`") and e.endswith("`") and "\\" not in e and len(e) >= 2 else None))
                if sub is not None:
                    if vname == "IFS": tracker.ifs_tainted = True; tracker.tracked.pop("IFS", None); return False
                    if vname == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False; return False
                    if vname in SPECIAL_VARS: tracker.tracked.pop(vname, None); return False
                    ok, ws = (False, False) if tracker.permanent_taint else _is_safe_mktemp(sub, tracker)
                    if ok and op == "&&":
                        tracker.tracked[vname] = SafeVar(MKTEMP_SYNTH, True, ws, False, True)
                        (and_added if prev_op == "&&" else and_promoted).add(vname); return False
                    if ok and op == "||" and prev_op != "&&" and next_item and next_item[0] == "cmd":
                        _, nw, nop, nr, nmut = next_item
                        if not nr and not nmut and _is_bare_exit(nw) and nop in (";", "\n", None):
                            tracker.tracked[vname] = SafeVar(MKTEMP_SYNTH, True, ws, False, True); return True
                    if ok and op in (";", "\n", None):
                        tracker.tracked[vname] = SafeVar(MKTEMP_SYNTH, False, ws, False, True)
                        if prev_op == "&&": and_added.add(vname)
                        return False
                    tracker.tracked.pop(vname, None)
                    if op == "||": wipe()
                    return False
        if has_redir or op == "||" or any(_has_cmdsub(rhs) for _, _, rhs in asgns):
            for vname, _, _ in asgns:
                tracker.tracked.pop(vname, None)
                if vname == "IFS": tracker.ifs_tainted = True
                elif vname == "TMPDIR": tracker.taint_tmpdir(); tracker.tmpdir_exported = False
            if op == "||": wipe()
            return False
        for vname, aop, rhs in asgns:
            _assign_pure_literal(vname, aop, rhs, prev_op, tracker, and_added, exported=False)
        return False

    rest = words[i:]
    name, args = basename(rest[0]), rest[1:]
    if asgns and name in SPECIAL_BUILTINS:
        wipe(); _scan_sticky_taints(words[:i], tracker)
    if name == "export":
        if not has_redir and len(args) == 1 and op != "||":
            a = _split_assignment(args[0])
            if a is None and is_literal(args[0]) and VAR_NAME.match(text_of(args[0])):
                if text_of(args[0]) == "TMPDIR" and not tracker.permanent_taint and prev_op != "&&":
                    tracker.tmpdir_exported = True
                return False
            if a is not None and a[1] == "=" and not _has_cmdsub(a[2]):
                _assign_pure_literal(a[0], "=", a[2], prev_op, tracker, and_added, exported=True); return False
        wipe(); _scan_sticky_taints(rest, tracker); return False
    if name == "trap":
        if _is_readonly_trap(args):
            if op == "||": wipe()
            return False
        wipe(); _scan_sticky_taints(rest, tracker); return False
    if name == "unset":
        wipe()
        if not any(is_literal(w) and text_of(w).startswith("-") and "f" in text_of(w)[1:] for w in args):
            for w in args:
                t = text_of(w)
                if t.startswith("-"): continue
                if not is_literal(w): tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
                elif t == "IFS": tracker.ifs_tainted = True
                elif t == "TMPDIR":
                    tracker.tmpdir_exported = False
                    if tracker.permanent_taint or prev_op == "&&" or has_redir: tracker.taint_tmpdir()
                    else: tracker.tmpdir_tainted, tracker.tmpdir_val = False, ("unset",)
        return False
    if name in BARRIER_BUILTINS or (name == "printf" and _printf_may_mutate(args)):
        wipe(); _scan_sticky_taints(rest, tracker); return False
    if op == "||": wipe()
    return False


def check_command(words, cwds, depth, ph_safe=False, tracker=None):
    """Check one simple command run from any of cwds. Returns the new cwd set for cd, else None."""
    raw_words = words
    words, via_xargs, chdir = strip_wrappers(words)
    if not words:
        return None
    if chdir is not None:
        cwds = change_dir(chdir, cwds, tracker)
    name = basename(words[0])
    args = words[1:]
    prefix_words = raw_words[:len(raw_words) - len(words)]
    if name == "popd":
        return frozenset({None})
    if name == "cd" or name == "pushd":
        if not prefix_words and is_literal(words[0]) and text_of(words[0]) == name:
            if name == "pushd":
                if len(args) == 1 and not text_of(args[0]).startswith(("-", "+")):
                    return change_dir(args[0], cwds, tracker)
                if len(args) == 2 and is_literal(args[0]) and text_of(args[0]) == "--":
                    return change_dir(args[1], cwds, tracker)
                return frozenset({None})
            if any(text_of(w) == "-" for w in args):
                return frozenset({None})
            dests = [w for w in args if not text_of(w).startswith("-")]
            if len(dests) > 1:
                return frozenset({None})
            return change_dir(dests[0] if dests else None, cwds, tracker)
        if any(basename(w) in SUBPROC_WRAPPERS for w in prefix_words) or ("/" in text_of(words[0]) and not any(basename(w) in ("builtin", "command") for w in prefix_words)):
            return None
        return frozenset({None})
    if name == "rm":
        check_rm(args, cwds, via_xargs, ph_safe, tracker=tracker)
    elif name == "find":
        check_find(args, cwds, depth, tracker=tracker)
    elif name == "git":
        check_git(args)
    elif name in SHELLS:
        has_env_mod = any(_split_assignment(w) is not None or basename(w) in ("env", "sudo", "doas") for w in prefix_words)
        for idx, w in enumerate(args):
            t = text_of(w)
            if t.startswith("-") and not t.startswith("--") and "c" in t[1:] and is_literal(w):
                if idx + 1 < len(args):
                    script_w = args[idx + 1]
                    child_t = None
                    if tracker is not None:
                        child_t = tracker.child(
                            force_tmp_taint=(tracker.tmpdir_tainted or not tracker.tmpdir_exported or has_env_mod),
                            force_perm=_has_caller_exp(script_w),
                            force_ifs=has_env_mod,
                        )
                    check_text(text_of(script_w), cwds, depth + 1, ph_safe, tracker=child_t)
                break
            if not t.startswith("-"):
                break
    elif name == "eval":
        has_env_mod = any(_split_assignment(w) is not None or basename(w) in ("env", "sudo", "doas") for w in prefix_words)
        child_t = None
        if tracker is not None:
            child_t = tracker.child(
                force_tmp_taint=(tracker.tmpdir_tainted or has_env_mod),
                force_perm=any(_has_caller_exp(w) for w in args),
                force_ifs=has_env_mod,
            )
        check_text(" ".join(text_of(w) for w in args), cwds, depth + 1, ph_safe, tracker=child_t)
        if tracker is not None:
            tracker.permanent_taint = True
            tracker.ifs_tainted = True
            tracker.taint_tmpdir()
            tracker.tmpdir_exported = False
            tracker.tracked.clear()
        return frozenset({None})
    return None


def check_text(command, cwds, depth=0, ph_safe=False, tracker=None):
    """Check every command in the text. cwds is the set of directories the next command may run in.
    `cd X && ...` moves the && chain to X; after `;`, `||`, `|`, `&` or a newline, cd may have failed,
    so the next commands may run in X or in the old cwd and both must be safe."""
    if depth > MAX_DEPTH:
        return
    cwds, fallback, stack = frozenset(cwds), None, []
    tracker = tracker or Tracker()
    and_added, and_promoted, prev_op, compound_depth = set(), set(), None, 0
    items = split_commands(tokenize(command))
    idx = 0
    while idx < len(items):
        item = items[idx]
        kind = item[0]
        if kind == "sub":
            check_text(item[1], cwds, depth + 1, ph_safe, tracker=tracker.child())
            idx += 1; continue
        if kind in ("(", ")"):
            op = item[1]
            if kind == "(":
                stack.append((cwds, fallback)); fallback = None
                compound_depth += 1
                if idx + 1 < len(items) and items[idx + 1][0] == "(":
                    tracker.ifs_tainted = True; tracker.taint_tmpdir()
            elif stack:
                cwds, fallback = stack.pop()
                compound_depth = max(0, compound_depth - 1)
            tracker.tracked.clear(); and_added.clear(); and_promoted.clear()
            if kind == ")" and op != "&&" and fallback is not None:
                cwds, fallback = cwds | fallback, None
            prev_op = op; idx += 1; continue
        words, op, has_redir, redir_mut = item[1], item[2], item[3], item[4]
        is_neg = bool(words and _is_unquoted_word(words[0]) and text_of(words[0]) == "!")
        k_idx = 0
        while k_idx < len(words) and _is_unquoted_word(words[k_idx]) and text_of(words[k_idx]) in CONTROL_BARRIERS:
            kw = text_of(words[k_idx])
            if kw in COMPOUND_OPEN:
                compound_depth += 1
                if kw in LOOP_OPEN:
                    tracker.taint_tmpdir(); tracker.tmpdir_exported = False
                if kw in ("for", "select") and k_idx + 1 < len(words):
                    lv = text_of(words[k_idx + 1])
                    if lv == "IFS": tracker.ifs_tainted = True
            elif kw in COMPOUND_CLOSE:
                compound_depth = max(0, compound_depth - 1)
            elif kw == "function":
                tracker.permanent_taint = True; tracker.ifs_tainted = True
                tracker.taint_tmpdir(); tracker.tmpdir_exported = False
            k_idx += 1
        if k_idx > 0 or compound_depth > 0:
            tracker.tracked.clear(); and_added.clear(); and_promoted.clear()
        if redir_mut or _has_mutating_exp(words):
            tracker.tracked.clear(); and_added.clear(); and_promoted.clear()
            tracker.ifs_tainted = True; tracker.taint_tmpdir(); tracker.tmpdir_exported = False
        new = check_command(words, cwds, depth, ph_safe, tracker=tracker) if words else None
        next_item = items[idx + 1] if idx + 1 < len(items) else None
        if _apply_linear_tracker(words, op, has_redir, prev_op, next_item, tracker, and_added, and_promoted, compound_depth):
            op = next_item[2]; idx += 1
        if new is not None:
            if op == "&&" and not is_neg and prev_op != "||":
                fallback = cwds | (fallback or frozenset()); cwds = new
            else:
                cwds = cwds | new
        if op != "&&":
            if fallback is not None:
                cwds, fallback = cwds | fallback, None
            for v in and_added:
                tracker.tracked.pop(v, None)
            for v in and_promoted:
                sv = tracker.tracked.get(v)
                if sv is not None:
                    tracker.tracked[v] = sv._replace(nonempty=False)
            and_added.clear(); and_promoted.clear()
        prev_op = op; idx += 1


def deny_reason(command, cwd):
    try:
        check_text(command, frozenset({cwd}))
    except Deny as d:
        return d.reason
    return None


def main() -> int:
    if os.environ.get("DELETE_GUARD") == "0":
        return 0
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            return 0
        tool_call = payload.get("toolCall")
        is_agy = isinstance(tool_call, dict)
        if is_agy:
            tool = tool_call.get("name")
            tool_input = tool_call.get("args") or {}
        else:
            tool = payload.get("tool_name") or payload.get("toolName")
            tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
        if tool not in SHELL_TOOLS:
            return 0
        if not isinstance(tool_input, dict):
            return 0
        command = tool_input.get("CommandLine") or tool_input.get("command") or tool_input.get("cmd")
        if isinstance(command, list) and all(isinstance(c, str) for c in command):
            command = " ".join("'" + c.replace("'", "'\\''") + "'" for c in command)
        if not isinstance(command, str) or len(command) > MAX_COMMAND_CHARS:
            return 0
        cwd = tool_input.get("cwd") or tool_input.get("workdir") or payload.get("cwd")
        cwd = os.path.normpath(os.path.expanduser(cwd)) if isinstance(cwd, str) and cwd else None
        if cwd and not os.path.isabs(cwd):
            base = payload.get("cwd")
            cwd = os.path.normpath(os.path.join(base, cwd)) if isinstance(base, str) and os.path.isabs(base) else None
        reason = deny_reason(command, cwd)
        if not reason:
            return 0
        if is_agy:
            sys.stdout.write(json.dumps({
                "decision": "deny",
                "reason": REASON_TAG + reason,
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
