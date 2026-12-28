#!/usr/bin/env python3
"""worktree_flow.py: create, track and safely remove git worktrees across many repositories.

Removing a worktree deletes its folder but keeps its branch, so it can be checked out again with
`git worktree add`. A branch is deleted only when it is Landed in the default branch (in-default) or,
for a Sub-branch, in its Integration branch (in-parent); a branch whose commits are not Saved gets an
Archive ref first.

  new     create <repo>/.worktrees/<branch>/ with --no-track and record base/parent in git config;
          refused until the Landing branch is known (--parent) when the base is another task's branch
  landed  Landing state of branches (targeted fetch of default/test/prerelease first)
  set-parent  record which branch a branch lands in, in git config and on the Orca board
  ready   mark a trunk-mode branch as done and waiting to land
  scan    prune records of worktrees whose folder is gone, then report every linked worktree
  sync    project Landing states onto Orca's board status, list branches stuck in test, expire archives
  remove  remove the given worktrees after checking each one again (dry run unless --yes)
  abandon give up unlanded work: archive it under refs/archive/abandoned/, remove the worktree and branch
  ack-reminder  record a sent `sync --changes-only` reminder as delivered (notify.zsh calls it)
  notify-plan   where notify.zsh sends a report (configured group chat or DM) and the card to send

Long-lived branches (the default and trunk branch, main, master, test, ...) are never deleted.

A worktree is Stale when nothing happened in it for --days days (default 7), it has no uncommitted
changes or non-regenerable ignored files, it is not locked, it is not pinned in a tool (Orca),
nobody works in it (in-use), and a detached HEAD is reachable from some ref. Only Stale worktrees are
removed by default; explicit --allow-recent also permits a worktree whose only Blocker is recent.
Removal uses `git worktree remove` without --force.

Python 3.9+, standard library only; git 2.38+. Exit code 0 on success, 1 when any requested action failed.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple, Union

DEFAULT_DAYS = 7
NAME = "worktree-flow"
# The skill's former name: config, state and git config keys under it are still read (never written)
# until they are migrated.
LEGACY_NAME = "worktree-tidy"
PRE_DEFAULT = ("test", "prerelease")
# Branches that are never one task: skipped by status sync and never reported as stray.
LONG_LIVED = {"main", "master", "develop", "dev", "staging", "release", "trunk", *PRE_DEFAULT}
LONG_LIVED_KEPT = "long-lived branch (default, trunk, test or the like); never deleted, kept"
# `rev-parse --path-format=absolute` needs 2.31, `merge-tree --write-tree` (squash detection) 2.38.
MIN_GIT = (2, 38)
FINISHED = ("in-default", "in-parent")
LANDED_VERDICTS = ("equiv", "noop")
SLOW = 300  # seconds for history walks in big repositories
ORCA_DEFAULT_STATUS = "in-progress"
PRIMARY_ACTIVE_DAYS = 2
PRIMARY_KEY = "(primary)"
ORCA_APP_CLI = "/Applications/Orca.app/Contents/Resources/bin/orca"
CNB_MAX_PAGES = 20
# Requests updated this long before a branch's newest commit are not looked at.
REQUEST_SLACK_DAYS = 30
DONE_STATES = ("merged", "closed")
REGENERABLE_DIRS = set("node_modules dist build out .next .nuxt .output .svelte-kit .turbo .vite .cache "
                       ".parcel-cache coverage .nyc_output storybook-static .vercel .wrangler target "
                       "__pycache__ .pytest_cache .mypy_cache .ruff_cache .venv venv .tox .gradle "
                       ".dart_tool Pods DerivedData .expo .angular generated test-results playwright-report".split())
# Ignored path prefixes that tools recreate (husky writes its hook shims into .husky/_ on install).
REGENERABLE_PREFIXES = {".husky/_/"}


# Secrets are never regenerable, even inside an ignored build folder: `build/.env` dies with it.
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")
# Dependency folders: too big to walk and never hold a project's own secrets.
UNWALKED_DIRS = {"node_modules", ".venv", "venv", "Pods", ".gradle", "DerivedData", ".cache", "target", ".git"}
WALK_LIMIT = 5000


def is_secret(name: str) -> bool:
    return name == ".env" or name.startswith(".env.") or name.startswith("id_rsa") or \
        name.startswith("id_ed25519") or name.endswith(SECRET_SUFFIXES)


def secrets_under(folder: Path, rel: str) -> List[str]:
    """Secret-looking files in a collapsed regenerable folder (bounded walk)."""
    found, seen = [], 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in UNWALKED_DIRS]
        seen += len(files) + len(dirs)
        found += [os.path.join(rel, os.path.relpath(os.path.join(root, f), folder)) for f in files if is_secret(f)]
        if seen > WALK_LIMIT or len(found) >= 10:
            break
    return found


def add_regenerable(names: Iterable[str]) -> None:
    """Config "regenerable": entries containing "/" are path prefixes (a folder ending in "/" or one
    file), the rest folder names."""
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip("/") for n in names):
        raise SystemExit('config "regenerable" must be a list of folder names or path prefixes, e.g. ["generated", "apps/web/.wrangler/"]')
    for n in names:
        if "/" in n:
            REGENERABLE_PREFIXES.add(n.lstrip("/"))  # "dir/" or one generated file
        else:
            REGENERABLE_DIRS.add(n)


def run(cmd: List[str], cwd: Optional[str] = None, timeout: int = 60, both: bool = False,
        stdout_only: bool = False) -> Tuple[int, str]:
    """(exit code, stdout); stderr instead on failure, or stdout + stderr when both is set, or always
    stdout when stdout_only is set (for tools whose non-zero exit still carries results)."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)
    if both:
        return p.returncode, p.stdout + p.stderr
    if stdout_only:
        return p.returncode, p.stdout
    return p.returncode, p.stdout if p.returncode == 0 else (p.stderr or p.stdout)


def git(repo: str, *args: str, timeout: int = 60, both: bool = False) -> Tuple[int, str]:
    return run(["git", "-C", repo, *args], timeout=timeout, both=both)


def git_too_old() -> Optional[str]:
    """An error text when git is older than MIN_GIT; None when new enough or the version is unreadable.
    Without this, an old git makes every command report "not inside a git repository"."""
    rc, out = run(["git", "--version"], timeout=20)
    m = re.search(r"(\d+)\.(\d+)", out) if rc == 0 else None
    if not m or (int(m.group(1)), int(m.group(2))) >= MIN_GIT:
        return None
    need = ".".join(map(str, MIN_GIT))
    return (f"{NAME} needs git >= {need} (found {out.strip()}): it uses `rev-parse --path-format=absolute` "
            f"and `merge-tree --write-tree`; upgrade git")


# ── configuration and repository discovery ────────────────────────────────────

def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    new = Path(base) / NAME / "config.json"
    old = Path(base) / LEGACY_NAME / "config.json"
    return old if not new.is_file() and old.is_file() else new


def load_config(path: Optional[str]) -> dict:
    p = Path(path).expanduser() if path else config_path()
    if not p.is_file():
        return {}
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise SystemExit(f"config must be a JSON object: {p}")
    return data


def main_repo(folder: str) -> Optional[str]:
    """The main worktree of the repository a folder belongs to (linked worktrees resolve to it)."""
    rc, out = git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0:
        return None
    common = Path(out.strip())
    return str(common.parent) if common.name == ".git" else None


def repos_under(root: str) -> List[str]:
    """First-level folders of a root whose .git is a directory (main worktrees, not linked ones)."""
    base = Path(root).expanduser()
    if not base.is_dir():
        return []
    return sorted(str(d) for d in base.iterdir() if (d / ".git").is_dir())


def discover_repos(roots: Iterable[str], repos: Iterable[str]) -> List[str]:
    found = []
    for r in roots:
        found.extend(repos_under(r))
    for r in repos:
        m = main_repo(str(Path(r).expanduser()))
        if m:
            found.append(m)
    seen, out = set(), []
    for r in found:
        key = os.path.realpath(r)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ── git facts ─────────────────────────────────────────────────────────────────

def prune(repo: str, dry_run: bool = False) -> List[str]:
    """Drop records of worktrees whose folder no longer exists; returns their names."""
    rc, out = git(repo, "worktree", "prune", "-v", *(["-n"] if dry_run else []), both=True)  # -v writes to stderr
    if rc != 0:
        return []
    return re.findall(r"^Removing worktrees/([^:]+):", out, re.M)


def list_worktrees(repo: str) -> List[dict]:
    rc, out = git(repo, "worktree", "list", "--porcelain")
    if rc != 0:
        return []
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line:
            if cur:
                items.append(cur)
            cur = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            cur["path"] = value
        elif key == "HEAD":
            cur["head"] = value
        elif key == "branch":
            cur["branch"] = value[len("refs/heads/"):] if value.startswith("refs/heads/") else value
        elif key in ("detached", "bare", "locked", "prunable"):
            cur[key] = True
    if items:
        items[0]["main"] = True
    return items


def mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def dirty_paths(wt: str) -> Optional[Tuple[List[str], List[str]]]:
    """Uncommitted and non-regenerable ignored paths from one status call; None when unknown."""
    # --no-optional-locks: do not refresh the index, so scanning never looks like activity.
    rc, out = run(["git", "--no-optional-locks", "-C", wt, "status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=normal"])
    if rc != 0:
        return None
    paths, ignored, entries, i = [], [], out.split("\0"), 0
    while i < len(entries):
        e = entries[i]
        if len(e) > 3:
            path = e[3:]
            if e.startswith("!! "):
                parts = path.rstrip("/").split("/")
                regenerable = any(p in REGENERABLE_DIRS for p in parts) or path.startswith(tuple(REGENERABLE_PREFIXES))
                if not path.endswith("/"):
                    if is_secret(parts[-1]):
                        regenerable = False
                    else:
                        regenerable = regenerable or parts[-1] in (".DS_Store", "next-env.d.ts") or \
                            path.endswith((".log", ".pyc", ".tsbuildinfo"))
                if not regenerable:
                    ignored.append(path)
                elif path.endswith("/") and parts[-1] not in UNWALKED_DIRS:
                    ignored += secrets_under(Path(wt, path), path.rstrip("/"))
            else:
                paths.append(path)
            if "R" in e[:2] or "C" in e[:2]:
                i += 1  # a rename or copy carries its source path as the next entry
        i += 1
    return paths, ignored


def head_saved(wt: str, branch: Optional[str] = None) -> bool:
    """HEAD (or the named branch tip) must be reachable from a ref other than the branch itself."""
    if not branch:
        rc, out = git(wt, "for-each-ref", "--contains", "HEAD", "--count=1", "--format=%(refname)")
        return rc == 0 and bool(out.strip())
    # Commits only this branch has; none means another branch, tag or remote ref keeps them all.
    # Not --all: it counts every worktree's HEAD, so the branch would vouch for itself. One graph
    # walk; `for-each-ref --contains` takes ~10 s to prove a negative in a repo with 5000 refs.
    rc, out = git(wt, "rev-list", "-n1", "refs/heads/" + branch, "--not", "--exclude=" + branch,
                  "--branches", "--tags", "--remotes")
    return rc == 0 and not out.strip()


def unpushed_count(wt: str) -> Optional[int]:
    """HEAD commits on no remote-tracking ref (work that exists only on this machine); None when the
    repository has no remote refs or the count cannot be read. No fetch is performed."""
    rc, out = git(wt, "for-each-ref", "--count=1", "--format=%(refname)", "refs/remotes")
    if rc != 0 or not out.strip():
        return None
    rc, out = git(wt, "rev-list", "--count", "HEAD", "--not", "--remotes")
    return int(out.strip()) if rc == 0 and out.strip().isdigit() else None


def upstream_branch(wt: str) -> Optional[str]:
    rc, out = git(wt, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if rc != 0 or "/" not in out.strip():
        return None
    return out.strip().split("/", 1)[1]


# ── tools: Orca (optional) ────────────────────────────────────────────────────

def orca_cli() -> Optional[str]:
    env = os.environ.get("WORKTREE_FLOW_ORCA", os.environ.get("WORKTREE_TIDY_ORCA"))  # second: former name
    if env is not None:
        return env or None
    return shutil.which("orca") or (ORCA_APP_CLI if os.access(ORCA_APP_CLI, os.X_OK) else None)


def orca_json(args: List[str], timeout: int = 30) -> Optional[dict]:
    """`orca <args> --json` -> its result object; None when Orca is unavailable or fails."""
    cli = orca_cli()
    if not cli:
        return None
    rc, out = run([cli, *args, "--json"], timeout=timeout)
    try:
        data = json.loads(out) if rc == 0 else None
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("ok") is False:
        return None
    result = data.get("result", data)
    return result if isinstance(result, dict) else None


ORCA_FAILED = "orca CLI found but `orca worktree list` failed: pinned and live-terminal facts are missing"
ORCA_ERRORS: List[str] = []  # set by the last orca_worktrees() call; shown as a warning


def orca_parent(w: dict) -> Optional[str]:
    """Real path of the card this one is nested under; the id is `<repo id>::<path>`."""
    path = str(w.get("parentWorktreeId") or "").partition("::")[2]
    return os.path.realpath(path) if path else None


def orca_worktrees() -> Dict[str, dict]:
    """Real path -> {pinned, activity, status, live, working} for every worktree Orca lists; {} when
    Orca is unavailable. `worktree list` omits worktrees of repos whose external worktrees are hidden
    and has no terminal counts, so `worktree ps` adds live terminals and working agents."""
    ORCA_ERRORS.clear()
    listed = orca_json(["worktree", "list"])
    if listed is None:
        if orca_cli():
            ORCA_ERRORS.append(ORCA_FAILED)
        return {}
    found = {}
    for w in listed.get("worktrees") or []:
        if isinstance(w, dict) and w.get("path"):
            at = w.get("lastActivityAt")
            found[os.path.realpath(w["path"])] = {
                "pinned": bool(w.get("isPinned")),
                "activity": at / 1000 if isinstance(at, (int, float)) else 0.0,
                "status": w.get("workspaceStatus"),
                "baseRef": w.get("baseRef"),
                "parent": orca_parent(w),
                "parentExplicit": ((w.get("lineage") or {}).get("capture") or {}).get("confidence") == "explicit",
                "main": bool(w.get("isMainWorktree")),
                "displayName": w.get("displayName"),
                "displayNameMode": w.get("displayNameMode"),
                "comment": w.get("comment"),
                "branch": (w.get("branch") or "").removeprefix("refs/heads/"),
            }
    ps = orca_json(["worktree", "ps", "--limit", "1000"]) or {}
    me = os.environ.get("ORCA_PANE_KEY")
    for w in ps.get("worktrees") or []:
        if not isinstance(w, dict) or not w.get("path"):
            continue
        row = found.setdefault(os.path.realpath(w["path"]), {"pinned": False, "activity": 0.0,
                                                              "status": w.get("workspaceStatus")})
        agents = [a for a in w.get("agents") or [] if isinstance(a, dict)]
        row["live"] = int(w.get("liveTerminalCount") or 0)
        # F1: another agent is working here; idle terminals and this agent's own pane do not count.
        row["working"] = sum(1 for a in agents if a.get("state") == "working" and a.get("paneKey") != me)
    return found


CODE_TITLE = re.compile(r"[A-Za-z0-9._/]*[-_/][A-Za-z0-9._/-]*")


def code_title(title: Optional[str], branch: str, path: str) -> bool:
    """True when a board title does not say what the task is: empty, the branch or folder name again
    (Orca already shows the branch under the title), or a slug such as lane-sp-space-browse."""
    t = (title or "").strip()
    return not t or t in (branch, branch.rsplit("/", 1)[-1], os.path.basename(path.rstrip(os.sep))) \
        or bool(CODE_TITLE.fullmatch(t))


def session_note(folder: str) -> Optional[str]:
    """Card comment naming the workspace and tab this session runs in. Orca files a conversation under
    the workspace its terminal was opened in and cannot move it, so a card made from another
    workspace would otherwise show no conversation. None outside Orca or when it runs in folder."""
    handle = os.environ.get("ORCA_TERMINAL_HANDLE")
    term = ((orca_json(["terminal", "show", "--terminal", handle]) or {}).get("terminal") if handle else None)
    where = term.get("worktreePath") if isinstance(term, dict) else None
    if not where or os.path.realpath(where) == os.path.realpath(folder):
        return None
    tab = (term.get("title") or "").strip().strip("[]")
    return f"对话在 {os.path.basename(where.rstrip(os.sep))}" + (f" › {tab}" if tab else "")


def orca_status(path: str, orca: Dict[str, dict]) -> Tuple[bool, Optional[str]]:
    """(known to Orca, workspaceStatus). Falls back to `worktree show` for worktrees `list` omits."""
    row = orca.get(os.path.realpath(path))
    if row is not None and "status" in row:
        return True, row["status"]
    shown = orca_json(["worktree", "show", "--worktree", "path:" + path])
    w = (shown or {}).get("worktree")
    if not isinstance(w, dict):
        return False, None
    return True, w.get("workspaceStatus")


def orca_set_status(path: str, status: str) -> Optional[str]:
    """Write one board status; returns an error text or None. Never touches unread."""
    if orca_json(["worktree", "set", "--worktree", "path:" + path, "--workspace-status", status]) is None:
        return "orca worktree set failed"
    return None


# ── processes (in-use) ────────────────────────────────────────────────────────

def process_cwds() -> Optional[List[str]]:
    """Real current directories of running processes except this one (lsof); None when unknown,
    which callers must not read as "nobody is inside"."""
    if not shutil.which("lsof"):
        return None
    # lsof exits 1 when some process could not be read, yet stdout still lists the rest; on any exit
    # code only stdout is parsed, and a run that listed no process at all counts as unknown.
    rc, out = run(["lsof", "-w", "-a", "-d", "cwd", "-Fpn"], timeout=60, stdout_only=True)
    if rc not in (0, 1) or not any(l.startswith("p") for l in out.splitlines()):
        return None
    cwds, pid, me = [], None, str(os.getpid())
    for line in out.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n") and pid != me:
            cwds.append(os.path.realpath(line[1:]))
    return cwds


def cwd_inside(path: str, cwds: Optional[Iterable[str]]) -> bool:
    root = os.path.realpath(path)
    return any(c == root or c.startswith(root + os.sep) for c in cwds or ())


PROCESSES_UNKNOWN = "cannot list process folders (lsof missing or failed); in-use only from Orca"


# ── hosts: pull / merge request state ─────────────────────────────────────────

def remote_of(repo: str) -> Tuple[Optional[str], Optional[str]]:
    """(provider, slug) from the origin URL: github, cnb or gitlab; (None, None) otherwise."""
    rc, url = git(repo, "remote", "get-url", "origin")
    if rc != 0:
        return None, None
    m = re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?([^/:]+)[:/](.+?)(?:\.git)?/?$", url.strip())
    if not m:
        return None, None
    host, slug = m.group(1).lower(), m.group(2)
    for provider, needle in (("github", "github"), ("cnb", "cnb.cool"), ("gitlab", "gitlab")):
        if needle in host:
            return provider, slug
    return None, None


def tree_link(origin_url: str, branch: str) -> Optional[str]:
    """Web page of `branch` on the origin host (GitHub, cnb.cool, GitLab); None for other hosts."""
    m = re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?([^/:]+)(?::\d+)?[:/](.+?)(?:\.git)?/?$", origin_url.strip())
    if not m:
        return None
    host, slug = m.group(1).lower(), m.group(2)
    b = urllib.parse.quote(branch, safe="/")
    if "github" in host:
        return f"https://{host}/{slug}/tree/{b}"
    if "cnb.cool" in host or "gitlab" in host:
        return f"https://{host}/{slug}/-/tree/{b}"
    return None


def branch_url(repo: str, branch: str) -> Optional[str]:
    """Link for a branch origin has; a branch origin lacks gets no link (the page would 404)."""
    rc, url = git(repo, "remote", "get-url", "origin")
    if rc != 0 or not ref_exists(repo, f"refs/remotes/origin/{branch}"):
        return None
    return tree_link(url, branch)


def github_states(slug: str, branches: Iterable[str], since: float = 0) -> Dict[str, dict]:
    out = {}
    for b in branches:
        rc, text = run(["gh", "pr", "list", "-R", slug, "--head", b, "--state", "all",
                        "--json", "state,url,number", "--limit", "5"])
        try:
            prs = json.loads(text) if rc == 0 else None
        except ValueError:
            prs = None
        if prs is None:
            continue
        out[b] = pick_state([(p.get("state", "").lower(), p.get("url")) for p in prs])
    return out


def gitlab_states(slug: str, branches: Iterable[str], since: float = 0) -> Dict[str, dict]:
    out = {}
    for b in branches:
        rc, text = run(["glab", "mr", "list", "-R", slug, "--source-branch", b, "--all", "--output", "json"])
        try:
            mrs = json.loads(text) if rc == 0 else None
        except ValueError:
            mrs = None
        if mrs is None:
            continue
        out[b] = pick_state([(m.get("state", "").lower(), m.get("web_url")) for m in mrs])
    return out


_cnb_user: List[Optional[str]] = []
_cnb_user_lock = threading.Lock()


def cnb_user() -> Optional[str]:
    """The signed-in cnb.cool username, looked up once per run (scan asks from several threads)."""
    with _cnb_user_lock:
        return _cnb_user_locked()


def _cnb_user_locked() -> Optional[str]:
    if not _cnb_user:
        rc, text = run(["cnb", "users", "get-user-info", "--verbose"])
        try:
            name = json.loads(text)["data"]["username"] if rc == 0 else None
        except (ValueError, KeyError, TypeError):
            name = None
        _cnb_user.append(name if isinstance(name, str) and name else None)
    return _cnb_user[0]


def cnb_states(slug: str, branches: Iterable[str], since: float = 0) -> Dict[str, dict]:
    """cnb.cool has no head-branch filter, so page through the signed-in user's pull requests updated
    since `since` (newest first). Other people's branches and older requests are reported as none."""
    wanted, found = set(branches), {}
    window = ["--updated-time-begin", time.strftime("%Y-%m-%d", time.gmtime(since))] if since > 0 else []
    user = cnb_user()
    if user:
        window += ["--authors", user]
    for page in range(1, CNB_MAX_PAGES + 1):
        if not wanted - set(found):
            break
        rc, text = run(["cnb", "pulls", "list-pulls", "--repo", slug, "--state", "all", *window,
                        "--page", str(page), "--page-size", "100", "--verbose"])
        try:
            data = json.loads(text)["data"] if rc == 0 else None
        except (ValueError, KeyError, TypeError):
            data = None
        if not isinstance(data, list):  # the CLI or API failed: what was not found yet stays unknown
            return found
        if not data:
            break
        for p in data:
            if not isinstance(p, dict):
                continue
            ref = ((p.get("head") or {}).get("ref") or "").replace("refs/heads/", "", 1)
            if ref in wanted and ref not in found:  # newest pull request for that branch wins
                state = "merged" if p.get("is_merged") else (p.get("state") or "").lower()
                url = f"https://cnb.cool/{slug}/-/pulls/{p.get('number')}"
                found[ref] = {"state": state, "url": url}
    for b in wanted - set(found):
        found[b] = {"state": "none", "url": None}
    return found


def pick_state(prs: List[Tuple[str, Optional[str]]]) -> dict:
    """An open request wins (work continues), then merged, then closed; none when there is no request."""
    for wanted in ("open", "merged", "closed"):
        for state, url in prs:
            if state == wanted:
                return {"state": state, "url": url}
    return {"state": "none", "url": None}


PROVIDERS = {"github": ("gh", github_states), "cnb": ("cnb", cnb_states), "gitlab": ("glab", gitlab_states)}


def request_states(repo: str, branches: Iterable[str], since: float = 0) -> Dict[str, dict]:
    """Branch -> {state: open|merged|closed|none|unknown, url}. unknown when the host cannot be asked.
    since (epoch seconds) lets hosts without a branch filter skip older requests."""
    branches = sorted(set(branches))
    provider, slug = remote_of(repo)
    tool, fetch = PROVIDERS.get(provider, (None, None))
    found = fetch(slug, branches, since) if tool and shutil.which(tool) else {}
    return {b: found.get(b, {"state": "unknown", "url": None}) for b in branches}


def branch_requests(repo: str, branches: Iterable[str], since: float = 0) -> Dict[str, dict]:
    """Requests by each branch's own name (never its upstream). On cnb.cool the delivery flow opens
    them from `mr/test/<b>`, `mr/master/<b>` or `mr/prerelease/<b>`, so those heads count too."""
    branches = sorted(set(branches))
    names = {b: [b] for b in branches}
    if remote_of(repo)[0] == "cnb":
        names = {b: [b] + [f"mr/{t}/{b}" for t in ("test", "master", "prerelease")] for b in branches}
    found = request_states(repo, [n for ns in names.values() for n in ns], since) if branches else {}
    out = {}
    for b, ns in names.items():
        rows = [found.get(n) or {"state": "unknown", "url": None} for n in ns]
        known = [(r["state"], r.get("url")) for r in rows if r["state"] not in ("unknown", "none")]
        if known:
            out[b] = pick_state(known)
        elif any(r["state"] == "none" for r in rows):
            out[b] = {"state": "none", "url": None}
        else:
            out[b] = {"state": "unknown", "url": None}
    return out


_logins: Dict[str, Optional[str]] = {}
_logins_lock = threading.Lock()


def host_login(provider: Optional[str]) -> Optional[str]:
    """The signed-in user on the repository host, asked once per run; None when unknown."""
    if provider == "cnb":
        return cnb_user() if shutil.which("cnb") else None
    with _logins_lock:
        if provider in _logins:
            return _logins[provider]
        name = None
        if provider == "github" and shutil.which("gh"):
            rc, out = run(["gh", "api", "user", "--jq", ".login"], timeout=20)
            name = out.strip() if rc == 0 and out.strip() else None
        elif provider == "gitlab" and shutil.which("glab"):
            rc, out = run(["glab", "api", "user"], timeout=20)
            try:
                name = json.loads(out).get("username") if rc == 0 else None
            except (ValueError, AttributeError):
                name = None
        _logins[provider] = name
        return name


# ── git config: lineage, mode, pins ───────────────────────────────────────────

def cfg_get(repo: str, key: str) -> Optional[str]:
    rc, out = git(repo, "config", "--get", key)
    return out.strip() if rc == 0 and out.strip() else None


def tool_cfg(repo: str, key: str) -> Optional[str]:
    """This tool's own git config key (`worktree-flow.<key>`), falling back to the former name."""
    return cfg_get(repo, f"{NAME}.{key}") or cfg_get(repo, f"{LEGACY_NAME}.{key}")


def cfg_set(repo: str, key: str, value: str) -> bool:
    return git(repo, "config", key, value)[0] == 0


def cfg_unset(repo: str, key: str) -> bool:
    return git(repo, "config", "--unset", key)[0] in (0, 5)  # 5: the key was not set


def ref_exists(repo: str, ref: str) -> bool:
    return git(repo, "rev-parse", "--verify", "-q", ref + "^{commit}")[0] == 0


def rev(repo: str, ref: str) -> Optional[str]:
    rc, out = git(repo, "rev-parse", "--verify", "-q", ref + "^{commit}")
    return out.strip() if rc == 0 and out.strip() else None


def is_ancestor(repo: str, a: str, b: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", a, b, timeout=SLOW)[0] == 0


def default_branch(repo: str) -> Optional[str]:
    """origin/HEAD's branch, else a local main or master, else the main worktree's branch."""
    rc, out = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and out.strip().startswith("origin/"):
        return out.strip()[len("origin/"):]
    for name in ("main", "master"):
        if ref_exists(repo, "refs/heads/" + name):
            return name
    rc, out = git(repo, "symbolic-ref", "--short", "HEAD")
    return out.strip() if rc == 0 and out.strip() else None


MODE_CONFIG_OWNER: List[str] = []  # config.json "owner": host logins treated as the user
# config.json "ownerTags": folder prefix -> short tag shown in a main worktree card's comment;
# empty means no tags are written.
OWNER_TAGS: Dict[str, str] = {}


def repo_mode(repo: str, write: bool = True) -> Tuple[str, str]:
    """(trunk|branch, reason). Trunk only for the user's own origin with no `upstream` remote and no
    test/prerelease branch; anything unknown is branch. Definite answers are cached in git config."""
    cached = tool_cfg(repo, "mode")
    if cached in ("trunk", "branch"):
        return cached, f"git config {NAME}.mode"
    rc, out = git(repo, "remote")
    remotes = out.split() if rc == 0 else []
    if "upstream" in remotes:
        mode, why = "branch", "has an upstream remote"
    elif any(ref_exists(repo, p + n) for n in PRE_DEFAULT for p in ("refs/heads/", "refs/remotes/origin/")):
        mode, why = "branch", "has a test or prerelease branch"
    else:
        provider, slug = remote_of(repo) if "origin" in remotes else (None, None)
        owner = slug.split("/", 1)[0] if slug else None
        if not owner:
            return "branch", "unknown: no recognised origin"
        logins = [o.lower() for o in MODE_CONFIG_OWNER] or [(host_login(provider) or "").lower()]
        if not any(logins):
            return "branch", "unknown: could not ask the host who is signed in"
        mode = "trunk" if owner.lower() in logins else "branch"
        why = "origin owner is the user" if mode == "trunk" else "origin owner is someone else"
    if write:
        cfg_set(repo, f"{NAME}.mode", mode)
    return mode, why


# ── landing (port of ai-video-collection scripts/ci/branch-classify-lib.sh) ─────

class RepoCtx:
    """Per-repository facts shared by every branch check in one run."""

    def __init__(self, repo: str, write: bool = True):
        self.repo, self.write = repo, write
        self.mode, self.mode_reason = repo_mode(repo, write)
        self.default = default_branch(repo)
        self.trunk = tool_cfg(repo, "trunk") or self.default
        if self.mode == "trunk":
            # Trunk work is judged against the local trunk branch; origin is only reported.
            self.target = "refs/heads/" + self.trunk if self.trunk else None
            self.origin_target = "refs/remotes/origin/" + self.trunk if self.trunk else None
            self.pre = []
        else:
            self.target = self._pick(self.default)
            self.origin_target = None
            self.pre = [r for r in (self._pick(n) for n in PRE_DEFAULT) if r]
        if self.target and not ref_exists(repo, self.target):
            self.target = None
        if self.origin_target and not ref_exists(repo, self.origin_target):
            self.origin_target = None
        self._subjects: Dict[str, Set[str]] = {}
        self._tree: Dict[str, str] = {}
        self._saved: Optional[List[str]] = None
        self._subject_of: Dict[str, Optional[str]] = {}
        self._lock = threading.Lock()

    def _pick(self, name: Optional[str]) -> Optional[str]:
        if not name:
            return None
        for ref in ("refs/remotes/origin/" + name, "refs/heads/" + name):
            if ref_exists(self.repo, ref):
                return ref
        return None

    def long_lived(self, branch: str) -> bool:
        return branch in LONG_LIVED or branch in (self.default, self.trunk)

    def saved_refs(self) -> List[str]:
        """Branch refs whose history counts as Saved besides non-mr remote branches and archives."""
        with self._lock:
            if self._saved is None:
                names = {n for n in (self.default, self.trunk, *PRE_DEFAULT) if n}
                self._saved = [p + n for n in sorted(names) for p in ("refs/heads/", "refs/remotes/origin/")
                               if ref_exists(self.repo, p + n)]
            return self._saved

    def subjects(self, target: str) -> Set[str]:
        """Non-merge commit subjects on a target, read once per run (branch-classify's subjects-file)."""
        with self._lock:
            if target not in self._subjects:
                rc, out = git(self.repo, "log", "--no-merges", "--format=%s", target, timeout=SLOW)
                self._subjects[target] = set(out.splitlines()) if rc == 0 else set()
            return self._subjects[target]

    def subject_of(self, sha: str) -> Optional[str]:
        with self._lock:
            if sha not in self._subject_of:
                rc, out = git(self.repo, "log", "-1", "--format=%s", sha)
                self._subject_of[sha] = out.strip() if rc == 0 else None
            return self._subject_of[sha]

    def tree(self, target: str) -> str:
        with self._lock:
            if target not in self._tree:
                rc, out = git(self.repo, "rev-parse", target + "^{tree}")
                self._tree[target] = out.strip() if rc == 0 else ""
            return self._tree[target]


def long_lived_branch(repo: str, branch: str) -> bool:
    """RepoCtx.long_lived without the Repository mode lookup (which may ask the host)."""
    return branch in LONG_LIVED or branch in (default_branch(repo), tool_cfg(repo, "trunk"))


def branch_name(ref: str) -> str:
    """The branch a ref or `origin/x` stands for, whichever copy of it was named."""
    for prefix in ("refs/heads/", "refs/remotes/origin/", "origin/"):
        if ref.startswith(prefix):
            return ref[len(prefix):]
    return ref


def branch_refs(repo: str, branch: str) -> List[str]:
    """The local and origin copies of a branch that exist. A teammate's branch may be only on origin,
    and the local copy of a shared one is often behind."""
    return [r for r in ("refs/heads/" + branch, "refs/remotes/origin/" + branch) if ref_exists(repo, r)]


def landing_copy(repo: str, branch: str) -> Optional[str]:
    """The copy of a Landing branch that work really lands in, also the start point for it: origin's for
    a long-lived branch in branch mode (it lands through a request); otherwise origin's when the local
    one is absent or merely behind it, else the local one."""
    refs = branch_refs(repo, branch)
    if len(refs) == 2:
        if long_lived_branch(repo, branch) and repo_mode(repo)[0] == "branch" or is_ancestor(repo, refs[0], refs[1]):
            return refs[1]
    return refs[0] if refs else None


def parent_of(repo: str, branch: str) -> Optional[str]:
    """The recorded Landing branch when it is an Integration branch; None when the branch lands
    directly in a long-lived branch or nothing is recorded."""
    parent = cfg_get(repo, f"branch.{branch}.parent")
    return parent if parent and not long_lived_branch(repo, parent) else None


def carried(repo: str, start: str, parent: str) -> Optional[int]:
    """Commits in start, merges included, that landing in parent would bring along; 0 when merging it
    would change nothing there, None when Git could not tell. Judged by the merge result, not by
    patch history: a change that was cherry-picked and then reverted would come back."""
    target = landing_copy(repo, parent)
    if not target:
        return None
    rc, out = git(repo, "rev-list", "--count", start, "--not", target, timeout=SLOW)
    if rc != 0 or not out.strip().isdigit():
        return None
    if int(out):
        rc, tree = git(repo, "merge-tree", "--write-tree", target, start, timeout=SLOW)
        if rc not in (0, 1):  # 1: the merge has conflicts, so it does change something
            return None
        if rc == 0 and tree.split("\n", 1)[0].strip() == git(repo, "rev-parse", target + "^{tree}")[1].strip():
            return 0
    return int(out)


def classify(ctx: RepoCtx, target: str, ref: str) -> str:
    """equiv | noop | subject | partial | none | unknown, by confidence (branch_classify):
    equiv   every commit the ref carries has a patch-equivalent on target (merge commits never do)
    noop    merging ref into target changes nothing (squash merge)
    subject every non-merge subject also appears on target   -> a person checks
    partial some subjects appear on target                   -> a person checks
    Cheap checks run first; the patch-id walk (the slow part on old branches) runs only when every
    subject is already on target, the one case where it can still turn the verdict into equiv."""
    repo = ctx.repo
    if is_ancestor(repo, ref, target):
        return "equiv"
    rc, out = git(repo, "merge-tree", "--write-tree", target, ref, timeout=SLOW)
    if rc == 0 and out.split("\n", 1)[0].strip() == ctx.tree(target):
        return "noop"
    rc, out = git(repo, "log", "--no-merges", "--format=%s", f"{target}..{ref}", timeout=SLOW)
    if rc != 0:
        return "unknown"
    own = out.splitlines()
    subjects = ctx.subjects(target)
    hit = sum(s in subjects for s in own)
    if own and hit == len(own):
        rc, uniq = git(repo, "log", "--cherry-pick", "--right-only", "--format=%H", f"{target}...{ref}", timeout=SLOW)
        if rc == 0 and not uniq.strip():
            return "equiv"
        return "subject"
    return "partial" if hit else "none"


def created_at(repo: str, ref: str) -> Optional[str]:
    """The commit a local branch was created at (its oldest reflog entry), if it is still in its history."""
    if not ref.startswith("refs/heads/"):
        return None
    rc, out = git(repo, "reflog", "show", "--format=%H", ref)
    entries = out.split() if rc == 0 else []
    if entries and is_ancestor(repo, entries[-1], ref):
        return entries[-1]
    return None


def own_start(ctx: RepoCtx, ref: str, target: str) -> Optional[str]:
    """Where the ref's own commits start. In order: the branch's creation point (reflog); for an
    ancestor brought in by a merge commit, that merge's first parent; for an ancestor that target
    fast-forwarded onto, the merge base with the recorded base, else the tip's parent (only the tip
    counts); otherwise the merge base with target. Never the first parent of a commit after a
    fast-forwarded ref: that commit is the ref itself and leaves nothing to compare."""
    repo = ctx.repo
    made = created_at(repo, ref)
    if made:
        return made
    tip = rev(repo, ref)
    if tip and is_ancestor(repo, ref, target):
        brought = first_containing(repo, ref, target)
        if brought and brought != tip:
            return rev(repo, brought + "^1")
        base = cfg_get(repo, f"branch.{ref[len('refs/heads/'):]}.base") if ref.startswith("refs/heads/") else None
        if base and ref_exists(repo, base):
            rc, out = git(repo, "merge-base", base, ref, timeout=SLOW)
            if rc == 0 and out.strip() and out.strip() != tip:
                return out.strip()
        return rev(repo, tip + "^1")
    rc, out = git(repo, "merge-base", target, ref, timeout=SLOW)
    return out.strip() if rc == 0 and out.strip() else None


def first_containing(repo: str, ref: str, target: str) -> Optional[str]:
    """Oldest commit on target's first-parent line that contains ref (ref must be an ancestor): the
    merge commit that brought it in, or the ref itself when target fast-forwarded onto it."""
    tip = rev(repo, ref)
    if tip and tip == rev(repo, target):
        return tip
    rc, fp = git(repo, "rev-list", "--first-parent", f"{ref}..{target}", timeout=SLOW)
    rc2, desc = git(repo, "rev-list", "--ancestry-path", f"{ref}..{target}", timeout=SLOW)
    if rc != 0 or rc2 != 0:
        return None
    below = set(desc.split())
    found = None
    for c in fp.split():
        if c not in below:
            break
        found = c
    if found and tip and rev(repo, found + "^1") == tip:
        return tip  # fast-forward: the ref sits on the first-parent line itself
    return found


def is_merge(repo: str, sha: str) -> bool:
    rc, out = git(repo, "rev-list", "--parents", "-n1", sha)
    return rc == 0 and len(out.split()) > 2


def reverted(ctx: RepoCtx, target: str, ref: str) -> bool:
    """A commit on target reverts one of the ref's own commits, a copy of one, or the merge commit
    that brought it in (by `This reverts commit <sha>` pointing at such a commit or at a commit with
    an own subject, or a `Revert "<subject>"` title)."""
    repo = ctx.repo
    tip = rev(repo, ref)
    start = own_start(ctx, ref, target)
    if not tip or not start:
        return False
    ancestor = is_ancestor(repo, ref, target)
    # A revert comes after what it reverts: for an ancestor ref that is everything on target the ref
    # does not reach (fast-forward or merge alike); otherwise everything since the ref's own start.
    since = tip if ancestor else start
    rc, out = git(repo, "log", "--format=%x1e%s%x1f%b", "-i", "--grep=This reverts commit", "--grep=^Revert ",
                  f"{since}..{target}", timeout=SLOW)
    reverts = out.split("\x1e")[1:] if rc == 0 else []
    if not reverts:
        return False
    # --first-parent: commits made on the branch itself, not ones it merged in from other branches.
    rc, out = git(repo, "log", "--first-parent", "--no-merges", "--format=%H%x09%s", f"{start}..{ref}", timeout=SLOW)
    own = [l.split("\t", 1) for l in out.splitlines() if "\t" in l] if rc == 0 else []
    shas = {h for h, _ in own}
    subjects = {s for _, s in own}
    brought = first_containing(repo, ref, target) if ancestor else None
    if brought and brought != tip and is_merge(repo, brought):
        # The merge commit that brought the ref in: `git revert -m 1 <merge>` points at it.
        shas.add(brought)
        subjects.add(ctx.subject_of(brought) or "")
    subjects.discard("")
    if not shas:
        return False
    pointed = []
    for entry in reverts:
        subject, _, body = entry.partition("\x1f")
        m = re.match(r'^Revert "(.*)"\s*$', subject.strip())
        if m and m.group(1) in subjects:
            return True
        for h in re.findall(r"This reverts commit ([0-9a-f]{7,40})", body):
            if any(s.startswith(h) for s in shas):
                return True
            pointed.append(h)
    # A cherry-picked copy keeps the subject: compare the subjects of the reverted commits.
    return any(ctx.subject_of(h) in subjects for h in pointed)


def target_name(ref: Optional[str]) -> str:
    return (ref or "").replace("refs/remotes/", "").replace("refs/heads/", "")


def branch_saved(ctx: RepoCtx, ref: str) -> bool:
    """Saved (R1): every commit is reachable from default/test/prerelease, a non-`mr/*` remote branch
    or an Archive ref. CI deletes `mr/*` branches, so they never count. The checked ref itself is left
    out: a local default/trunk branch must not vouch for its own commits."""
    others = [r for r in ctx.saved_refs() if r != ref]
    rc, out = git(ctx.repo, "rev-list", "-n1", ref, "--not", *others,
                  "--exclude=*/mr/*", "--remotes", "--glob=refs/archive/*", timeout=SLOW)
    return rc == 0 and not out.strip()


def fresh_branch(ctx: RepoCtx, branch: str, base: Optional[str], parent: Optional[str]) -> bool:
    """No own commits: the tip is already on the base, parent or default branch and either the branch never
    moved since it was created (reflog), or without a reflog its tip lies on that branch's
    first-parent line (a branch merged by a merge commit sits beside it)."""
    repo = ctx.repo
    if cfg_get(repo, f"branch.{branch}.landed"):
        return False  # it once landed own commits, so it is not fresh (matters when the reflog is gone)
    tip = rev(repo, "refs/heads/" + branch)
    homes = [r for r in (base, *(branch_refs(repo, parent) if parent else ()), ctx.target, *ctx.pre)
             if r and ref_exists(repo, r)]
    if not tip or not any(is_ancestor(repo, tip, r) for r in homes):
        return False  # e.g. `git subtree split` creates a branch whose history is all its own
    rc, out = git(repo, "reflog", "show", "--format=%H", "refs/heads/" + branch)
    entries = out.split() if rc == 0 else []
    if entries:
        return all(e == tip for e in entries)
    for line in homes:
        if is_ancestor(repo, tip, line):
            if rev(repo, line) == tip:
                return True
            rc, fp = git(repo, "rev-list", "--first-parent", f"{tip}..{line}", timeout=SLOW)
            oldest = fp.split()[-1] if rc == 0 and fp.split() else None
            return bool(oldest) and rev(repo, oldest + "^1") == tip
    return False


def landed_at(ctx: RepoCtx, target: str, ref: str, verdict: str) -> Tuple[Optional[int], bool]:
    """(epoch seconds the ref's changes reached target, exact): the target commit that brought an
    ancestor ref in, else the newest patch-equivalent on target. A squash leaves neither, so the
    ref's newest commit time stands in and exact is False."""
    repo = ctx.repo
    if is_ancestor(repo, ref, target):
        c = first_containing(repo, ref, target)
        rc, out = git(repo, "log", "-1", "--format=%ct", c) if c else (1, "")
        if rc == 0 and out.strip().isdigit():
            # After a fast-forward the ref's own commit time is all git records: an approximation.
            return int(out.strip()), c != rev(repo, ref)
    if verdict in LANDED_VERDICTS:
        rc, out = git(repo, "log", "--cherry-mark", "--left-only", "--no-merges", "--format=%m %ct",
                      f"{target}...{ref}", timeout=SLOW)
        stamps = [int(p[1]) for p in (l.split() for l in out.splitlines()) if len(p) == 2 and p[0] == "="]
        if rc == 0 and stamps:
            return max(stamps), True
    rc, out = git(repo, "log", "-1", "--format=%ct", ref)
    return (int(out.strip()), False) if rc == 0 and out.strip().isdigit() else (None, False)


_pin_lock = threading.Lock()


def landing(ctx: RepoCtx, branch: str, has_worktree: bool, ref: Optional[str] = None,
            base: Optional[str] = None, parent: Optional[str] = None) -> dict:
    """Landing state of one local branch (or an archived commit via ref). base and parent stand in for
    the recorded ones when a dry run would import them."""
    repo = ctx.repo
    ref = ref or "refs/heads/" + branch
    local = ref.startswith("refs/heads/")
    # An archived commit's branch may be gone or reused, so its git config says nothing about it.
    conf = (lambda key: cfg_get(repo, f"branch.{branch}.{key}")) if local else (lambda key: None)
    base, parent, pin = base or conf("base"), parent or conf("parent"), conf("landed")
    info = {"branch": branch, "state": "in-progress", "mode": ctx.mode, "hasWorktree": has_worktree,
            "base": base, "parent": parent, "ready": conf("ready") == "true",
            "targets": {}, "reverted": [], "saved": False, "pinned": pin}
    tip = rev(repo, ref)
    if not tip or not ctx.target:
        info["state"] = "unknown"
        info["why"] = "no such branch" if not tip else "no default branch found"
        return info
    info["head"] = tip
    info["saved"] = branch_saved(ctx, ref)
    if ref.startswith("refs/heads/") and fresh_branch(ctx, branch, base, parent):
        info["why"] = "no own commits"
        return info
    verdicts: Dict[str, str] = {}
    # A pinned in-default verdict holds while the ref still lands in the pinned target commit:
    # later changes on the default branch can break merge-tree's noop for an old squash.
    if pin and is_ancestor(repo, pin, ctx.target) and classify(ctx, pin, ref) in LANDED_VERDICTS:
        verdicts[ctx.target] = "equiv" if is_ancestor(repo, ref, pin) else "noop"
    else:
        verdicts[ctx.target] = classify(ctx, ctx.target, ref)
    rev_default = verdicts[ctx.target] in LANDED_VERDICTS and reverted(ctx, ctx.target, ref)
    if rev_default:
        info["reverted"].append(target_name(ctx.target))
        if pin and ctx.write:
            with _pin_lock:
                cfg_unset(repo, f"branch.{branch}.landed")
            info["pinned"] = None
    landed_default = verdicts[ctx.target] in LANDED_VERDICTS and not rev_default
    target_sha = rev(repo, ctx.target)
    if landed_default and not pin and ctx.write and local and target_sha:
        with _pin_lock:  # parallel branch checks share one .git/config lock file
            if cfg_set(repo, f"branch.{branch}.landed", target_sha):
                info["pinned"] = target_sha
    in_test, review = [], verdicts[ctx.target] in ("subject", "partial") or rev_default
    if ctx.mode == "trunk":
        if ctx.origin_target:
            o = classify(ctx, ctx.origin_target, ref)
            info["originHas"] = o in LANDED_VERDICTS
        info["targets"] = {target_name(k): v for k, v in verdicts.items()}
        if landed_default:
            info["state"] = "in-default"
        else:
            # Trunk mode has no needs-review: partial evidence is shown in targets for a person.
            info["state"] = "in-progress" if has_worktree else "stray"
        return info
    landed_parent = False
    if not landed_default and parent and not ctx.long_lived(parent):
        for parent_ref in branch_refs(repo, parent):
            verdicts[parent_ref] = classify(ctx, parent_ref, ref)
            if verdicts[parent_ref] in LANDED_VERDICTS and not landed_parent:
                landed_parent = True
                info["parentOriginOnly"] = parent_ref.startswith("refs/remotes/")
    if not landed_default:
        for t in ctx.pre:
            verdicts[t] = classify(ctx, t, ref)
            if verdicts[t] in LANDED_VERDICTS:
                if reverted(ctx, t, ref):
                    info["reverted"].append(target_name(t))
                    review = True
                else:
                    in_test.append(t)
            elif verdicts[t] in ("subject", "partial"):
                review = True
    info["targets"] = {target_name(k): v for k, v in verdicts.items()}
    if landed_default:
        info["state"] = "in-default"
    elif rev_default:
        info["state"] = "needs-review"  # Landed by content, then (part of it) reverted on the default branch
    elif landed_parent:
        info["state"] = "in-parent"
    elif in_test:
        info["state"] = "in-test"
        since = [landed_at(ctx, t, ref, verdicts[t]) for t in in_test]
        stamp, exact = min(since, key=lambda s: s[0] or 2 ** 62)
        info["inTestSince"], info["inTestSinceExact"] = stamp, exact
    elif review:
        info["state"] = "needs-review"
    else:
        info["state"] = "in-progress" if has_worktree else "stray"
    return info


def local_branches(repo: str) -> List[str]:
    rc, out = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    return [b for b in out.splitlines() if b and not b.startswith("mr/")] if rc == 0 else []


def worktree_branches(repo: str) -> Dict[str, str]:
    """Branch -> worktree path for every worktree of a repository (the main one included)."""
    return {w["branch"]: w["path"] for w in list_worktrees(repo) if w.get("branch")}


def land_many(ctx: RepoCtx, branches: List[str], with_worktree: Iterable[str]) -> List[dict]:
    has = set(with_worktree)
    with ThreadPoolExecutor(max_workers=SCAN_WORKERS) as pool:
        return list(pool.map(lambda b: landing(ctx, b, b in has), branches))


def fetch_targets(ctx: RepoCtx) -> dict:
    """Targeted fetch of the default, test and prerelease branches only."""
    names = [n for n in dict.fromkeys([ctx.default, ctx.trunk, *PRE_DEFAULT]) if n]
    names = [n for n in names if n == ctx.default or n == ctx.trunk or ref_exists(ctx.repo, "refs/remotes/origin/" + n)]
    specs = [f"+refs/heads/{n}:refs/remotes/origin/{n}" for n in names]
    if not specs or "origin" not in (git(ctx.repo, "remote")[1].split()):
        return {"fetched": False, "at": None, "error": "no origin remote"}
    rc, out = git(ctx.repo, "fetch", "--no-tags", "--quiet", "origin", *specs, timeout=SLOW)
    if rc != 0:
        return {"fetched": False, "at": None, "branches": names, "error": out.strip()[:300]}
    return {"fetched": True, "at": int(time.time()), "branches": names}


def last_fetch(repo: str) -> dict:
    rc, gd = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    at = mtime(Path(gd.strip()) / "FETCH_HEAD") if rc == 0 else 0.0
    return {"fetched": False, "at": int(at) or None, "note": "fetch skipped; time is the last fetch"}


# ── archive refs ──────────────────────────────────────────────────────────────

ARCHIVE_SHAPE = re.compile(r"^refs/archive/(\d{4}-\d{2}-\d{2})/(.+)-[0-9a-f]{7,}$")


def archive_ref(branch: str, sha: str, day: Optional[str] = None) -> str:
    return f"refs/archive/{day or time.strftime('%Y-%m-%d')}/{branch}-{sha[:7]}"


def write_archive(repo: str, branch: str, sha: str) -> Tuple[Optional[str], Optional[str]]:
    """(ref, error). Creates the ref only if it is absent or already points at sha."""
    ref = archive_ref(branch, sha)
    if rev(repo, ref) == sha:
        return ref, None
    rc, out = git(repo, "update-ref", ref, sha, "")
    if rc != 0 or rev(repo, ref) != sha:
        return None, out.strip() or "could not write " + ref
    return ref, None


def expire_archives(ctx: RepoCtx, days: int, dry_run: bool, now: float) -> dict:
    """Archive refs older than `days` go only if their commit is still Landed in the default branch;
    archives of unlanded branches never expire. Only refs shaped exactly like ours,
    `refs/archive/<YYYY-MM-DD>/<branch>-<sha>`, are considered: `refs/archive/abandoned/...` (written
    by abandon, kept forever) and refs other tools keep under refs/archive (e.g. `clone3/...`) are
    never touched."""
    rc, out = git(ctx.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/archive")
    res = {"removed": [], "wouldRemove": [], "keptUnlanded": [], "notExpired": 0, "otherShapes": 0}
    for line in out.splitlines() if rc == 0 else []:
        ref, _, sha = line.partition(" ")
        m = ARCHIVE_SHAPE.match(ref)
        if not m:
            res["otherShapes"] += 1
            continue
        try:
            made = time.mktime(time.strptime(m.group(1), "%Y-%m-%d"))
        except ValueError:
            continue
        if now - made <= days * 86400:
            res["notExpired"] += 1
            continue
        state = landing(ctx, m.group(2), False, ref=ref)["state"] if ctx.target else "unknown"
        if state not in FINISHED:
            res["keptUnlanded"].append(ref)
        elif dry_run:
            res["wouldRemove"].append(ref)
        elif git(ctx.repo, "update-ref", "-d", ref, sha)[0] == 0:
            res["removed"].append(ref)
    return res


# ── assessment ────────────────────────────────────────────────────────────────

def assess(wt: dict, orca: Dict[str, dict], now: float, days: int, cwds: Iterable[str] = ()) -> dict:
    """Facts and verdict for one worktree from `git worktree list`; cwds are process directories."""
    path = wt["path"]
    info = {"path": path, "branch": wt.get("branch"), "head": wt.get("head"),
            "detached": bool(wt.get("detached")), "blockers": [],
            "shortHead": "", "subject": "", "dirtyFiles": [], "ignored": 0, "ignoredFiles": [],
            "branchSaved": False, "unpushed": None}
    if wt.get("main"):
        info["blockers"].append("main")
    if wt.get("locked"):
        info["blockers"].append("locked")
    if not os.path.isdir(path):
        info["blockers"].append("missing")
        info.update(dirty=0, lastActivity=0, commitTime=0, ageDays=None, pinned=False, stale=False, removable=False,
                    upstream=None, liveTerminals=0, dirMismatch=dir_mismatch(path, info["branch"]))
        return info
    rc, gitdir = git(path, "rev-parse", "--absolute-git-dir")
    gd = Path(gitdir.strip()) if rc == 0 else None
    # The index file is not used: git status, editors and Orca refresh it without anyone working.
    times = [mtime(gd / "logs" / "HEAD")] if gd else []
    rc, ct = git(path, "log", "-1", "--format=%ct%n%s")
    stamp, _, subject = ct.partition("\n") if rc == 0 else ("", "", "")
    commit = float(stamp) if stamp.isdigit() else 0.0
    info.update(shortHead=(wt.get("head") or "")[:7], subject=subject.rstrip("\n"),
                branchSaved=head_saved(path, info["branch"]), unpushed=unpushed_count(path))
    times.append(commit)
    status = dirty_paths(path)
    if status is None:
        info["blockers"].append("unreadable")
    dirty, ignored = status if status is not None else ([], [])
    times.extend(mtime(Path(path) / p) for p in dirty[:200])
    tool = orca.get(os.path.realpath(path), {})
    times.append(tool.get("activity", 0.0))
    last = max(times or [0.0])
    age = (now - last) / 86400 if last else None
    if dirty:
        info["blockers"].append("dirty")
    if ignored:
        info["blockers"].append("ignored")
    if tool.get("pinned"):
        info["blockers"].append("pinned")
    if info["detached"] and not info["branchSaved"]:
        info["blockers"].append("unsaved-head")
    # in-use is never bypassed: --allow-recent only accepts a worktree whose sole Blocker is recent.
    live = int(tool.get("live") or 0)
    if live > 0 or cwd_inside(path, cwds):
        info["blockers"].append("in-use")
    if age is None or age < days:
        info["blockers"].append("recent")
    info.update(dirty=len(dirty), dirtyFiles=dirty[:10], ignored=len(ignored), ignoredFiles=ignored[:10],
                lastActivity=int(last), commitTime=int(commit), ageDays=None if age is None else round(age, 1),
                pinned=bool(tool.get("pinned")), upstream=upstream_branch(path) if info["branch"] else None,
                liveTerminals=live, dirMismatch=dir_mismatch(path, info["branch"]))
    info["stale"] = not info["blockers"]
    info["removable"] = info["stale"]
    return info


# The second legal worktree location: worktrees the user creates in Orca's UI, named by Orca.
ORCA_WORKSPACES = str(Path.home() / "orca" / "workspaces")


def in_orca_workspaces(path: str) -> bool:
    root = os.path.realpath(ORCA_WORKSPACES)
    return os.path.realpath(path).startswith(root + os.sep)


def dir_mismatch(path: str, branch: Optional[str]) -> Optional[bool]:
    """The folder does not match the branch (rule: <repo>/.worktrees/<branch>/); None when detached.
    Orca names the folders it creates under ~/orca/workspaces itself, so those never mismatch."""
    if not branch:
        return None
    if in_orca_workspaces(path):
        return False
    return not path.rstrip("/").endswith("/" + branch)


def import_orca_base(repo: str, worktrees: List[dict], orca: Dict[str, dict], dry_run: bool) -> List[dict]:
    """Copy Orca's baseRef into branch.<b>.base where git config has none. git config stays the
    authority: an existing value is never overwritten."""
    done = []
    for w in worktrees:
        b = w.get("branch")
        base = (orca.get(os.path.realpath(w["path"])) or {}).get("baseRef")
        if not b or not isinstance(base, str) or not base.startswith(("refs/heads/", "refs/remotes/")):
            continue
        if cfg_get(repo, f"branch.{b}.base") or not ref_exists(repo, base):
            continue
        if dry_run:
            done.append({"branch": b, "base": base, "action": "would-import"})
        elif cfg_set(repo, f"branch.{b}.base", base):
            done.append({"branch": b, "base": base, "action": "imported"})
    return done


def import_orca_parent(repo: str, worktrees: List[dict], orca: Dict[str, dict], dry_run: bool) -> List[dict]:
    """Copy a nesting someone set on the Orca board into branch.<b>.parent where git config has none.
    A nesting Orca inferred (from the terminal that ran the create) says nothing about landing."""
    done = []
    branch_at = {os.path.realpath(w["path"]): w.get("branch") for w in worktrees}
    for w in worktrees:
        b, card = w.get("branch"), orca.get(os.path.realpath(w["path"])) or {}
        parent = branch_at.get(card.get("parent")) if card.get("parentExplicit") else None
        if not b or not parent or cfg_get(repo, f"branch.{b}.parent") or long_lived_branch(repo, parent) \
                or bad_parent(repo, b, parent):
            continue
        if dry_run:
            done.append({"branch": b, "parent": parent, "action": "would-import"})
        elif cfg_set(repo, f"branch.{b}.parent", parent):
            done.append({"branch": b, "parent": parent, "action": "imported"})
    return done


def sync_parent(repo: str, path: str, branch: str, on_wt: Dict[str, str], orca: Dict[str, dict], state: dict,
                dry_run: bool) -> Optional[dict]:
    """Make a card's nesting match the recorded parent, unless the user moved it since our last write."""
    parent, key = cfg_get(repo, f"branch.{branch}.parent"), os.path.realpath(path)
    card = orca.get(key)
    if not card or "parent" not in card or not parent:
        return None
    direct = long_lived_branch(repo, parent)
    if not direct and parent not in on_wt:
        return None
    want, cur = None if direct else os.path.realpath(on_wt[parent]), card["parent"]
    last = (state.get("(parents)") or {}).get(key) or {}
    last = last.get("parent") if last.get("branch") == branch else None
    row = {"branch": branch, "parent": parent}
    if cur == want:
        row["action"] = "unchanged"
    elif cur != last:
        row["action"] = "user-edited"
        return row
    elif dry_run:
        row["action"] = "would-nest"
    elif orca_card_parent(path) != (True, cur):
        # orca was read before the fetch and the landing checks; the user may have moved it since.
        row["action"] = "left"
        return row
    elif orca_nest(path, None if direct else on_wt[parent]):
        row["action"] = "nested"
    else:
        row["action"], row["error"] = "error", "orca worktree set failed"
        return row
    if not dry_run:
        remember_nesting(path, branch, want)
    return row


def list_repo(repo: str, dry_run: bool) -> Tuple[List[str], List[dict]]:
    """Prune, then the repository's linked worktrees in `git worktree list` order. The main worktree is
    never reported, so it is not assessed: its `git status` is usually the slowest of the repository."""
    pruned = prune(repo, dry_run=dry_run)
    return pruned, [w for w in list_worktrees(repo) if not w.get("bare") and not w.get("main")]


def finish_repo(repo: str, pruned: List[str], worktrees: List[dict], remote: bool,
                orca: Optional[Dict[str, dict]] = None, write: bool = True) -> dict:
    """Attach Landing states, request states and repository facts to the assessed worktrees."""
    linked = [w for w in worktrees if "main" not in w["blockers"]]
    ctx = RepoCtx(repo, write=write)
    all_wt = list_worktrees(repo)
    on_wt = {w["branch"] for w in all_wt if w.get("branch")}
    branches = [b for b in local_branches(repo) if not ctx.long_lived(b)]
    lands = {d["branch"]: d for d in land_many(ctx, branches, on_wt)} if ctx.target else {}
    states = {}
    if remote:
        lookup = {w["path"]: w["branch"] for w in linked if w["branch"]}
        oldest = min((w.get("commitTime") or 0 for w in linked if w["branch"]), default=0)
        since = oldest - REQUEST_SLACK_DAYS * 86400 if oldest else 0
        found = branch_requests(repo, lookup.values(), since) if lookup else {}
        states = {p: found.get(b) for p, b in lookup.items()}
    for w in linked:
        req = states.get(w["path"]) or {"state": "unknown" if w["branch"] else "n/a", "url": None}
        w["request"] = req
        land = lands.get(w["branch"]) if w["branch"] else None
        w["landing"] = land["state"] if land else None
        w["saved"] = bool(land and land["saved"])
        w["base"] = cfg_get(repo, f"branch.{w['branch']}.base") if w["branch"] else None
        # Branch deletion follows the Landing state only, never the request alone (R1).
        w["branchDeletable"] = bool(w["branch"]) and w["removable"] and w["landing"] in FINISHED
    provider, slug = remote_of(repo)
    primary = all_wt[0] if all_wt else {}
    home = ctx.trunk if ctx.mode == "trunk" else ctx.default
    tool = (orca or {}).get(os.path.realpath(primary.get("path", ""))) or {}
    return {"path": repo, "provider": provider, "slug": slug, "mode": ctx.mode, "modeReason": ctx.mode_reason,
            "defaultBranch": ctx.default, "trunk": ctx.trunk if ctx.mode == "trunk" else None,
            "primary": {"path": primary.get("path"), "branch": primary.get("branch"),
                        "offDefault": bool(home) and primary.get("branch") != home,
                        "liveTerminals": int(tool.get("live") or 0),
                        "othersWorking": int(tool.get("working") or 0)},
            "pruned": pruned, "worktrees": linked,
            "strayBranches": sorted(b for b, d in lands.items() if d["state"] == "stray"),
            "reviewBranches": sorted(b for b, d in lands.items() if d["state"] == "needs-review" and not d["hasWorktree"])}


def scan_repo(repo: str, orca: Dict[str, dict], now: float, days: int, remote: bool, dry_run: bool,
              cwds: Iterable[str] = ()) -> dict:
    """One repository, serially. scan() does the same steps with worktree-level parallelism."""
    pruned, raw = list_repo(repo, dry_run)
    return finish_repo(repo, pruned, [assess(w, orca, now, days, cwds) for w in raw], remote, orca, not dry_run)


# Each assess() is a handful of short git processes, so threads mostly wait on subprocesses.
SCAN_WORKERS = min(16, max(4, os.cpu_count() or 4))


def scan(repos: List[str], days: int, remote: bool, use_orca: bool, dry_run: bool = False) -> dict:
    ORCA_ERRORS.clear()
    orca = orca_worktrees() if use_orca else {}
    cwds = process_cwds()
    now = time.time()
    # Three phases on one pool: list every repository, assess every worktree (one big repository no
    # longer runs on a single thread), then ask each host about its requests. Order follows `repos`
    # and `git worktree list`, the same as scan_repo() run one by one.
    with ThreadPoolExecutor(max_workers=SCAN_WORKERS) as pool:
        listings = list(pool.map(lambda r: list_repo(r, dry_run), repos))
        futures = [[pool.submit(assess, w, orca, now, days, cwds) for w in raw] for _, raw in listings]
        assessed = [[f.result() for f in fs] for fs in futures]
        # finish_repo starts its own pool for branch Landing states; separate pools cannot deadlock.
        results = list(pool.map(lambda i: finish_repo(repos[i], listings[i][0], assessed[i], remote, orca, not dry_run),
                                range(len(repos))))
    every = [w for r in results for w in r["worktrees"]]
    return {
        "generatedAt": int(now), "days": days, "orca": bool(orca), "repos": results,
        "warnings": ([PROCESSES_UNKNOWN] if cwds is None else []) + (list(ORCA_ERRORS) if use_orca else []),
        "summary": {"repos": len(results), "worktrees": len(every),
                    "removable": sum(w["removable"] for w in every),
                    "branchDeletable": sum(w["branchDeletable"] for w in every),
                    "pruned": sum(len(r["pruned"]) for r in results)},
    }


# ── removal ───────────────────────────────────────────────────────────────────

def remove(paths: List[str], days: int, delete_branch: bool, use_orca: bool, yes: bool,
           allow_recent: bool = False) -> dict:
    """Re-check each worktree, then remove it (and its branch when asked and it is in-default or
    in-parent; a branch whose commits are not Saved gets an Archive ref first)."""
    ORCA_ERRORS.clear()
    orca = orca_worktrees() if use_orca else {}
    cwds = process_cwds()
    now, results = time.time(), []
    for raw in paths:
        path = str(Path(raw).expanduser())
        res = {"path": path, "removed": False, "branchDeleted": False}
        results.append(res)
        repo = main_repo(path) if os.path.isdir(path) else None
        match = next((w for w in list_worktrees(repo) if os.path.realpath(w["path"]) == os.path.realpath(path)),
                     None) if repo else None
        if not match or match.get("main"):
            res["error"] = "not a linked worktree"
            continue
        info = assess(match, orca, now, days, cwds)
        res["branch"] = info["branch"]
        if not info["removable"] and not (allow_recent and info["blockers"] == ["recent"]):
            res["error"] = "not removable: " + ", ".join(info["blockers"])
            continue
        land, keep = None, None
        if delete_branch and info["branch"]:
            ctx = RepoCtx(repo, write=yes)
            if ctx.long_lived(info["branch"]):
                keep = res["branchError"] = LONG_LIVED_KEPT
            else:
                since = info["commitTime"] - REQUEST_SLACK_DAYS * 86400 if info.get("commitTime") else 0
                res["request"] = branch_requests(repo, [info["branch"]], since)[info["branch"]]["state"]
                land = landing(ctx, info["branch"], True) if ctx.target else None
                res["landing"] = land["state"] if land else "unknown"
        if not yes:
            if cwds is None:
                res["warning"] = PROCESSES_UNKNOWN + "; --yes will refuse"
            res["wouldRemove"] = True
            res["wouldDeleteBranch"] = bool(land) and land["state"] in FINISHED
            res["wouldArchive"] = res["wouldDeleteBranch"] and not land["saved"]
            continue
        # The lookups above can take a while: check again right before deleting, because
        # `git worktree remove` deletes ignored files without asking.
        status = dirty_paths(path)
        if status is None or status[0] or status[1]:
            res["error"] = "not removable: changed since it was checked"
            continue
        live_cwds = process_cwds()
        if live_cwds is None:
            # in-use cannot be ruled out, and nothing overrides in-use.
            res["error"] = "not removable: in-use unknown (" + PROCESSES_UNKNOWN + ")"
            continue
        if cwd_inside(path, live_cwds):
            res["error"] = "not removable: in-use"
            continue
        # A lock, an Orca pin or a live terminal can also appear during the lookups: assess again with
        # fresh worktree and Orca facts, by the same rule as above.
        fresh = next((w for w in list_worktrees(repo) if os.path.realpath(w["path"]) == os.path.realpath(path)), None)
        again = assess(fresh, orca_worktrees() if use_orca else {}, time.time(), days, live_cwds) if fresh else None
        if again is None:
            res["error"] = "not a linked worktree"
            continue
        if not again["removable"] and not (allow_recent and again["blockers"] == ["recent"]):
            res["error"] = "not removable: " + ", ".join(again["blockers"])
            continue
        rc, out = git(repo, "worktree", "remove", path)
        if rc != 0:
            res["error"] = out.strip() or "git worktree remove failed"
            continue
        res["removed"] = True
        if land is not None:
            delete_finished_branch(repo, info["branch"], res)
        elif delete_branch and info["branch"] and not keep:
            res["branchError"] = "landing unknown (no default branch); kept"
        prune(repo)
    return {"dryRun": not yes, "results": results, "warnings": list(ORCA_ERRORS),
            "failed": sum(1 for r in results if r.get("error"))}


def delete_finished_branch(repo: str, branch: str, res: dict) -> None:
    """Delete a branch only when a fresh check still finds it in-default or in-parent; archive it
    first when its commits are not Saved, and keep it if the archive cannot be written."""
    ctx = RepoCtx(repo)
    if ctx.long_lived(branch):
        res["branchError"] = LONG_LIVED_KEPT
        return
    land = landing(ctx, branch, False) if ctx.target else {"state": "unknown", "saved": False}
    if land["state"] == "in-parent" and land.get("parentOriginOnly"):
        # The remote-tracking ref may be old: the parent can have been reset or deleted since.
        name = land["parent"]
        if git(repo, "fetch", "--no-tags", "--quiet", "origin", f"+refs/heads/{name}:refs/remotes/origin/{name}",
               timeout=SLOW)[0] != 0:
            res["branchError"] = f"landed only in origin/{name}, which could not be fetched to confirm it; kept"
            return
        land = landing(RepoCtx(repo), branch, False)
        if land.get("parentOriginOnly") and land["parent"] != name:
            res["branchError"] = f"its parent changed from {name} to {land['parent']} during the check; kept, run again"
            return
    if land["state"] not in FINISHED:
        res["branchError"] = f"branch is {land['state']}, not in-default or in-parent; kept"
        return
    sha = land["head"]
    if not land["saved"]:
        ref, err = write_archive(repo, branch, sha)
        if err:
            res["branchError"] = f"could not write an Archive ref ({err}); kept"
            return
        res["archive"] = ref
    # `git branch -D` cannot name the commit it expects, update-ref can; but only the former refuses a
    # checked-out branch and drops the branch's config, so do both here.
    if branch in worktree_branches(repo):
        res["branchError"] = "checked out in a worktree; kept"
        return
    rc, out = git(repo, "update-ref", "-d", "refs/heads/" + branch, sha, both=True)
    res["branchDeleted"] = rc == 0
    if rc != 0:
        res["branchError"] = f"branch moved during the check; kept, run again ({out.strip()})"
        return
    git(repo, "config", "--remove-section", f"branch.{branch}")


def repo_of(repo_arg: Optional[str]) -> Optional[str]:
    return main_repo(str(Path(repo_arg or os.getcwd()).expanduser()))


def remove_branches(repo_arg: Optional[str], branches: List[str], yes: bool) -> dict:
    """Delete branches that have no worktree, by the same rule as `remove --delete-branch`: only
    in-default or in-parent, an Archive ref first when not Saved, checked again right before."""
    repo, results = repo_of(repo_arg), []
    for b in branches:
        res = {"path": None, "branch": b, "removed": False, "branchDeleted": False}
        results.append(res)
        if not repo:
            res["error"] = "not inside a git repository (pass --repo)"
            continue
        if not ref_exists(repo, "refs/heads/" + b):
            res["error"] = f"no local branch {b}"
            continue
        ctx = RepoCtx(repo, write=yes)
        if ctx.long_lived(b):  # before landing(), which would pin branch.<b>.landed
            res["error"] = LONG_LIVED_KEPT
            continue
        holder = worktree_branches(repo).get(b)
        if holder:
            res["error"] = f"branch has a worktree at {holder}; remove it by path (remove <path> --delete-branch)"
            continue
        land = landing(ctx, b, False) if ctx.target else {"state": "unknown", "saved": False}
        res["landing"] = land["state"]
        if land["state"] not in FINISHED:
            res["error"] = f"branch is {land['state']}, not in-default or in-parent; kept (use abandon to give it up)"
            continue
        if not yes:
            res["wouldDeleteBranch"] = True
            res["wouldArchive"] = not land["saved"]
            continue
        delete_finished_branch(repo, b, res)
        if not res["branchDeleted"]:
            res["error"] = res.get("branchError") or "branch not deleted"
    return {"dryRun": not yes, "results": results, "warnings": [],
            "failed": sum(1 for r in results if r.get("error"))}


def abandoned_ref(branch: str, sha: str, dirty: bool = False) -> str:
    return f"refs/archive/abandoned/{time.strftime('%Y-%m-%d')}/{branch}-{'dirty-' if dirty else ''}{sha[:7]}"


def snapshot_changes(path: str) -> Tuple[Optional[str], Optional[str]]:
    """(commit, error): uncommitted tracked changes and untracked files as one commit on top of HEAD,
    built in a throwaway index so neither the worktree nor its index changes. (`git stash create`
    would leave untracked files out, and the forced removal would then delete them.)"""
    rc, gd = git(path, "rev-parse", "--absolute-git-dir")
    if rc != 0:
        return None, "cannot find the worktree's git folder"
    index = os.path.join(gd.strip(), "worktree-flow-abandon.index")
    env = {**os.environ, "GIT_INDEX_FILE": index}
    try:
        for cmd in (["read-tree", "HEAD"], ["add", "-A"]):
            p = subprocess.run(["git", "-C", path, *cmd], env=env, capture_output=True, text=True, timeout=SLOW)
            if p.returncode != 0:
                return None, p.stderr.strip() or "git " + cmd[0] + " failed"
        p = subprocess.run(["git", "-C", path, "write-tree"], env=env, capture_output=True, text=True, timeout=SLOW)
        if p.returncode != 0:
            return None, p.stderr.strip() or "git write-tree failed"
        rc, out = git(path, "commit-tree", p.stdout.strip(), "-p", "HEAD", "-m", "worktree-flow abandon: uncommitted changes")
        return (out.strip(), None) if rc == 0 and out.strip() else (None, out.strip() or "git commit-tree failed")
    except (OSError, subprocess.SubprocessError) as e:
        return None, str(e)
    finally:
        if os.path.exists(index):
            os.unlink(index)


def abandon(targets: List[str], repo_arg: Optional[str], include_dirty: bool, use_orca: bool, yes: bool) -> dict:
    """Give up unlanded work: archive the branch tip under refs/archive/abandoned/ (never expires),
    optionally snapshot uncommitted changes there too, remove the worktree, delete the branch.
    in-use always refuses."""
    orca = orca_worktrees() if use_orca else {}
    results = []
    for target in targets:
        res = {"target": target, "branch": None, "path": None, "removed": False, "branchDeleted": False}
        results.append(res)
        if os.path.isdir(target):
            path = str(Path(target).expanduser())
            repo = main_repo(path)
            match = next((w for w in list_worktrees(repo) if os.path.realpath(w["path"]) == os.path.realpath(path)),
                         None) if repo else None
            if not match:
                res["error"] = "not a worktree"
                continue
            branch = match.get("branch")
        else:
            repo, branch = repo_of(repo_arg), target
            if not repo:
                res["error"] = "not inside a git repository (pass --repo)"
                continue
            match = next((w for w in list_worktrees(repo) if w.get("branch") == branch), None)
            path = match["path"] if match else None
        res.update(branch=branch, path=path, repo=repo)
        if not branch or not ref_exists(repo, "refs/heads/" + branch):
            res["error"] = "no branch to abandon (detached HEAD or missing branch)"
            continue
        if long_lived_branch(repo, branch):
            res["error"] = "not abandoned: " + LONG_LIVED_KEPT
            continue
        if match and match.get("main"):
            res["error"] = "the branch is checked out in the main worktree; switch it there first"
            continue
        if match and match.get("locked"):
            res["error"] = "worktree is locked"
            continue
        sha = rev(repo, "refs/heads/" + branch)
        dirty: List[str] = []
        if path:
            cwds = process_cwds()
            live = int((orca.get(os.path.realpath(path)) or {}).get("live") or 0)
            if cwds is None:
                res["error"] = "not abandoned: in-use unknown (" + PROCESSES_UNKNOWN + ")"
                continue
            if live > 0 or cwd_inside(path, cwds):
                res["error"] = "not abandoned: in-use"
                continue
            if os.path.isdir(path):
                status = dirty_paths(path)
                if status is None:
                    res["error"] = "not abandoned: unreadable"
                    continue
                dirty, ignored = status
                if ignored:
                    res["error"] = "not abandoned: ignored files would be lost: " + ", ".join(ignored[:5])
                    continue
                if dirty and not include_dirty:
                    res["error"] = f"not abandoned: dirty ({len(dirty)} files); pass --include-dirty to archive them"
                    continue
        res["archive"] = abandoned_ref(branch, sha)
        res["restore"] = [f"git branch {branch} {res['archive']}"]
        if not yes:
            res["wouldArchive"] = res["archive"]
            res["wouldSnapshotDirty"] = len(dirty)
            res["wouldRemoveWorktree"] = bool(path)
            res["wouldDeleteBranch"] = True
            continue
        if path:
            again = process_cwds()
            if again is None or cwd_inside(path, again):  # unknown now counts as in-use
                res["error"] = "not abandoned: in-use"
                continue
        if rev(repo, res["archive"]) != sha and git(repo, "update-ref", res["archive"], sha, "")[0] != 0:
            res["error"] = "could not write " + res["archive"]
            continue
        force = []
        if path and os.path.isdir(path):
            # Same re-check as remove(): unreadable or new ignored files refuse, since --force would
            # delete ignored files and the snapshot does not hold them.
            status = dirty_paths(path)
            if status is None or status[1] or (status[0] and not include_dirty):
                res["error"] = "not abandoned: changed since it was checked"
                continue
            dirty = status[0]
            if dirty:
                snap, err = snapshot_changes(path)
                if err or not snap:
                    res["error"] = f"could not snapshot uncommitted changes ({err}); nothing removed"
                    continue
                res["dirtyArchive"] = abandoned_ref(branch, snap, dirty=True)
                if git(repo, "update-ref", res["dirtyArchive"], snap, "")[0] != 0:
                    res["error"] = "could not write " + res["dirtyArchive"]
                    continue
                res["restore"].append(f"git -C <worktree of {branch}> checkout {res['dirtyArchive']} -- .")
                force = ["--force"]
        if path:
            rc, out = git(repo, "worktree", "remove", *force, path)
            if rc != 0 and os.path.isdir(path):
                res["error"] = out.strip() or "git worktree remove failed"
                continue
            prune(repo)
            res["removed"] = True
        if rev(repo, res["archive"]) != sha:
            res["error"] = "archive ref changed; branch kept"
            continue
        rc, out = git(repo, "branch", "-D", branch)
        res["branchDeleted"] = rc == 0
        if rc != 0:
            res["error"] = out.strip()
    return {"dryRun": not yes, "results": results, "warnings": list(ORCA_ERRORS),
            "failed": sum(1 for r in results if r.get("error"))}


# ── new / ready / landed ──────────────────────────────────────────────────────

def df_conflict(repo: str, branch: str) -> Optional[str]:
    """A ref that makes `branch` impossible: git keeps refs as paths, so `feat/a` and `feat/a/b`
    cannot both exist (D/F conflict)."""
    parts = branch.split("/")
    for i in range(1, len(parts)):
        prefix = "/".join(parts[:i])
        if ref_exists(repo, "refs/heads/" + prefix):
            return "refs/heads/" + prefix
    rc, out = git(repo, "for-each-ref", "--count=1", "--format=%(refname)", f"refs/heads/{branch}/")
    return (out.strip() or None) if rc == 0 else None


def full_ref(repo: str, name: str) -> Optional[str]:
    """refs/heads/... or refs/remotes/... for a branch-like name; None for anything else."""
    for cand in (name, "refs/heads/" + name, "refs/remotes/" + name):
        if cand.startswith(("refs/heads/", "refs/remotes/")) and ref_exists(repo, cand):
            return cand
    return None


def exclude_worktrees_dir(repo: str) -> bool:
    """Keep `.worktrees/` out of the main worktree's status and `git add -A` (which would record each
    worktree as an embedded repository): one `/.worktrees/` line in info/exclude, added once."""
    rc, gd = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if rc != 0:
        return False
    exclude = Path(gd.strip()) / "info" / "exclude"
    try:
        lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.exists() else []
        if "/.worktrees/" in (l.strip() for l in lines):
            return True
        exclude.parent.mkdir(parents=True, exist_ok=True)
        text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        sep = "" if not text or text.endswith("\n") else "\n"
        exclude.write_text(text + sep + "/.worktrees/\n", encoding="utf-8")
        return True
    except OSError:
        return False


def new_worktree(repo_arg: Optional[str], branch: str, parent: Optional[str], base: Optional[str],
                 display_name: Optional[str], use_orca: bool, carry_base: bool = False) -> dict:
    res: dict = {"branch": branch, "created": False, "warnings": []}
    repo = main_repo(str(Path(repo_arg or os.getcwd()).expanduser()))
    if not repo:
        res["error"] = "not inside a git repository (pass --repo)"
        return res
    res["repo"] = repo
    if git(repo, "check-ref-format", "--branch", branch)[0] != 0 or branch.startswith("-"):
        res["error"] = f"invalid branch name: {branch}"
        return res
    if branch in ("main", "master", default_branch(repo), tool_cfg(repo, "trunk")):
        # A linked worktree holding the default branch leaves the main worktree unable to return to it.
        res["error"] = f"{branch} is the default branch; work on it in the main worktree {repo}, not in a new worktree"
        return res
    existing = "local" if ref_exists(repo, "refs/heads/" + branch) else \
        "remote" if ref_exists(repo, "refs/remotes/origin/" + branch) else None
    if existing == "local":
        holder = worktree_branches(repo).get(branch)
        if holder:
            res["error"] = f"branch {branch} is already checked out at {holder}; work there"
            return res
    clash = None if existing else df_conflict(repo, branch)
    if clash:
        res["error"] = f"branch {branch} conflicts with {clash} (git cannot hold both; use e.g. feat/<topic>-<part>)"
        return res
    folder = Path(repo, ".worktrees", branch)
    if use_orca and orca_cli() and code_title(display_name, branch, str(folder)):
        # Refused before anything is created: callers cut the output, so a warning is never read.
        res["error"] = (f"--display-name is missing or is only a branch/folder name ({display_name or 'none'}); nothing "
                        "was created. Run again with a short title that says what the task does, e.g. "
                        "--display-name \"MCP 卡片 › 修复发布来源\" (--no-orca skips the board)")
        return res
    res["path"] = str(folder)
    if os.path.lexists(folder):
        res["error"] = f"{folder} is occupied; choose another branch name (worktrees are never re-routed)"
        return res
    parent = branch_name(parent) if parent else None
    if parent:
        bad = bad_parent(repo, branch, parent)
        if bad:
            res["error"] = bad
            return res
    if existing:
        # An existing branch (a PR to look at, work to continue) is checked out as it is; its lineage
        # is recorded only when given. A branch only on origin becomes a local branch tracking it.
        base_ref = full_ref(repo, base) if base else None
        if base and not base_ref:
            res["error"] = f"base {base} is not a local or remote-tracking branch"
            return res
        rc, out = git(repo, "worktree", "add", str(folder), branch, timeout=SLOW, both=True)
    else:
        ctx_default = (tool_cfg(repo, "trunk") if repo_mode(repo)[0] == "trunk" else None) or default_branch(repo)
        target = parent or ctx_default
        start = base or (landing_copy(repo, target) if target else None)
        base_ref = full_ref(repo, start) if start else None
        if not base_ref:
            res["error"] = f"base {start or '(default branch unknown)'} is not a local or remote-tracking branch"
            return res
        base_name = branch_name(base_ref)
        if not parent and not long_lived_branch(repo, base_name):
            # Refused, not warned: callers cut the output, and a guess is wrong when the base only
            # supplies code (a teammate's branch) and the work lands elsewhere.
            res["error"] = (f"{base_name} is another task's branch, so say where {branch} lands; nothing was created. "
                            f"Back into it: --parent {base_name} (then --base is not needed). "
                            f"Into another branch: --parent <that branch>. "
                            f"Straight into {ctx_default}: --parent {ctx_default}. "
                            "A branch that only collects work for testing is not a Landing branch")
            return res
        if not target:
            res["error"] = (f"the default branch is unknown here, so say where {branch} lands with --parent <branch>; "
                            "nothing was created")
            return res
        # Check and create from one commit: the ref can move in between.
        base_commit = rev(repo, base_ref)
        extra = carried(repo, base_commit or base_ref, target) if base and not carry_base else 0
        shown = base_ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")
        if extra is None or not base_commit:
            res["error"] = f"could not compare {shown} with {target}, so nothing was created; try again"
            return res
        if extra:
            goal = (landing_copy(repo, target) or target).removeprefix("refs/heads/").removeprefix("refs/remotes/")
            res["error"] = (f"{shown} has {extra} commits that {goal} lacks, and landing {branch} would bring them "
                            f"into {target}; nothing was created. Drop --base to start from {goal}, or wait until "
                            f"{shown} has landed there. --carry-base accepts it, once the user agreed")
            return res
        rc, out = git(repo, "worktree", "add", "--no-track", "-b", branch, str(folder), base_commit, timeout=SLOW, both=True)
    if rc != 0:
        res["error"] = out.strip() or "git worktree add failed"
        return res
    res["created"] = True
    res["existing"] = existing
    res["base"] = base_ref
    res["excluded"] = exclude_worktrees_dir(repo)
    if base_ref and not cfg_set(repo, f"branch.{branch}.base", base_ref):
        res["warnings"].append(f"git config failed; record it with git config branch.{branch}.base {base_ref}")
    if base_ref and not existing and not cfg_set(repo, f"branch.{branch}.basecommit", base_commit):
        res["warnings"].append(f"git config failed; record it with git config branch.{branch}.basecommit {base_commit}")
    if parent and not cfg_set(repo, f"branch.{branch}.parent", parent):
        res["warnings"].append(f"git config failed; record it with set-parent {branch} {parent}")
    res["parent"] = parent = cfg_get(repo, f"branch.{branch}.parent")
    if use_orca and orca_cli():
        if orca_json(["repo", "set", "--repo", "path:" + repo, "--external-worktree-visibility", "show"]) is None:
            res["warnings"].append("orca repo set --external-worktree-visibility show failed (repo not added to Orca?)")
        args = ["worktree", "set", "--worktree", "path:" + str(folder)]
        if display_name:
            args += ["--display-name", display_name.strip()]
        note = session_note(str(folder))
        if note:
            args += ["--comment", note]
        ppath = None
        if parent and not long_lived_branch(repo, parent):
            ppath = worktree_branches(repo).get(parent)
            if ppath:
                args += ["--parent-worktree", "path:" + ppath]
            else:
                res["warnings"].append(f"parent {parent} has no worktree yet; sync nests the card once it has one")
        wrote = len(args) <= 4 or orca_json(args) is not None
        if not wrote:
            res["warnings"].append("orca worktree set failed; display name/parent/comment not mirrored")
        if ppath and wrote:
            remember_nesting(str(folder), branch, ppath)
        res["orca"] = True
    else:
        res["orca"] = False
    return res


def bad_parent(repo: str, branch: str, parent: str) -> Optional[str]:
    """Why parent cannot be the Landing branch of branch; None when it can."""
    if parent in PRE_DEFAULT and parent != default_branch(repo):
        return f"{parent} only collects work for testing; name the branch {branch} lands in after that"
    if not branch_refs(repo, parent):
        return f"parent branch {parent} exists neither locally nor as origin/{parent} (fetch it first?)"
    seen, at = {branch}, parent
    while at:
        if at in seen:
            return f"{parent} cannot be the parent of {branch}: it lands in {branch} itself"
        seen.add(at)
        at = parent_of(repo, at)
    return None


def orca_card_parent(path: str) -> Tuple[bool, Optional[str]]:
    """(known, parent path) of a card right now; not known when Orca does not answer."""
    card = (orca_json(["worktree", "show", "--worktree", "path:" + path]) or {}).get("worktree")
    return (True, orca_parent(card)) if isinstance(card, dict) else (False, None)


def orca_nest(path: str, parent_path: Optional[str]) -> bool:
    """Nest a card under another one, or put it at the top level."""
    return orca_json(["worktree", "set", "--worktree", "path:" + path,
                      *(["--parent-worktree", "path:" + parent_path] if parent_path else ["--no-parent"])]) is not None


def set_parent(repo_arg: Optional[str], branch: str, parent: str, use_orca: bool) -> dict:
    """Record the Landing branch in git config (the authority) and mirror it to the Orca card."""
    repo = main_repo(str(Path(repo_arg or os.getcwd()).expanduser()))
    parent = branch_name(parent)
    res: dict = {"branch": branch, "parent": parent, "repo": repo, "warnings": []}
    if not repo:
        return {**res, "error": "not inside a git repository (pass --repo)"}
    if not ref_exists(repo, "refs/heads/" + branch):
        return {**res, "error": f"no local branch {branch}"}
    if long_lived_branch(repo, branch):
        return {**res, "error": f"{branch} is a long-lived branch; it does not land in another one"}
    bad = bad_parent(repo, branch, parent)
    if bad:
        return {**res, "error": bad}
    if not cfg_set(repo, f"branch.{branch}.parent", parent):
        return {**res, "error": "git config failed"}
    # What the branch took from its base when it was cut, wherever that base points now.
    base = cfg_get(repo, f"branch.{branch}.base")
    start = cfg_get(repo, f"branch.{branch}.basecommit") or created_at(repo, "refs/heads/" + branch)
    if base and not start and branch_name(base) != parent:
        res["warnings"].append(f"could not tell which commit of {branch_name(base)} it was cut from; check what it "
                               f"carries that {parent} lacks before landing")
    if start and base:
        extra = carried(repo, start, parent)
        if extra is None:
            res["warnings"].append(f"could not check whether it carries commits that {parent} lacks")
        elif extra:
            res["warnings"].append(f"only the record changed: it was cut from {branch_name(base)} with {extra} commits "
                                   f"that {parent} lacks, and landing brings them along")
    paths = worktree_branches(repo)
    if use_orca and orca_cli() and branch in paths:
        direct = long_lived_branch(repo, parent)
        want = None if direct else paths.get(parent)
        known, before = orca_card_parent(paths[branch])
        if not direct and not want:
            res["warnings"].append(f"parent {parent} has no worktree yet; sync nests the card once it has one")
        elif orca_nest(paths[branch], want):
            res["orca"] = True
        else:
            res["warnings"].append("Orca card not updated; " + ("sync tries again" if known else
                                                                "run set-parent again once Orca answers"))
        if res.get("orca"):
            remember_nesting(paths[branch], branch, want)
        else:
            remember_nesting(paths[branch], branch, before if known else UNKNOWN_NESTING)
    return res


def set_ready(repo_arg: Optional[str], branch: str, unset: bool) -> dict:
    repo = main_repo(str(Path(repo_arg or os.getcwd()).expanduser()))
    if not repo:
        return {"branch": branch, "error": "not inside a git repository (pass --repo)"}
    if not ref_exists(repo, "refs/heads/" + branch):
        return {"branch": branch, "repo": repo, "error": f"no local branch {branch}"}
    ok = cfg_unset(repo, f"branch.{branch}.ready") if unset else cfg_set(repo, f"branch.{branch}.ready", "true")
    return {"branch": branch, "repo": repo, "ready": not unset, **({} if ok else {"error": "git config failed"})}


def landed(repo_arg: Optional[str], branches: List[str], fetch: bool) -> dict:
    repo = main_repo(str(Path(repo_arg or os.getcwd()).expanduser()))
    if not repo:
        return {"error": "not inside a git repository (pass --repo)"}
    ctx = RepoCtx(repo)
    info = fetch_targets(ctx) if fetch else last_fetch(repo)
    if fetch:
        ctx = RepoCtx(repo)  # refs moved
    names = branches or [b for b in local_branches(repo) if not ctx.long_lived(b)]
    on_wt = worktree_branches(repo)
    rows = land_many(ctx, names, on_wt) if ctx.target else [{"branch": b, "state": "unknown"} for b in names]
    return {"repo": repo, "mode": ctx.mode, "modeReason": ctx.mode_reason, "target": target_name(ctx.target),
            "preDefault": [target_name(t) for t in ctx.pre], "fetch": info, "branches": rows}


# ── sync: Orca status, test reminders, archive expiry ─────────────────────────

def state_path(name: str = NAME) -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / name / "orca-status.json"


def load_state() -> dict:
    """Last written Orca statuses; read from the former name's state file until one is saved here."""
    path = state_path()
    if not path.is_file() and state_path(LEGACY_NAME).is_file():
        path = state_path(LEGACY_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@contextlib.contextmanager
def state_lock():
    """One writer at a time: `new`, `set-parent` and a long sync may run in different sessions."""
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p.with_suffix(".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def write_state(data: dict) -> None:
    p = state_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def save_state(data: dict) -> None:
    """Save everything except the nesting records, which only remember_nesting() writes: data was
    loaded a while ago and may miss some."""
    with state_lock():
        kept = load_state().get("(parents)")
        write_state({**{k: v for k, v in data.items() if k != "(parents)"}, **({"(parents)": kept} if kept else {})})


UNKNOWN_NESTING = "?"  # matches no card, so sync leaves the card alone


def remember_nesting(path: str, branch: str, parent_path: Optional[str]) -> None:
    """Record the nesting a card has that is ours to replace: what we wrote, or what we saw when a
    write failed. Anything else sync finds there was set by hand."""
    entry = {"branch": branch, "parent": os.path.realpath(parent_path) if parent_path not in (None, UNKNOWN_NESTING) else parent_path}
    with state_lock():
        state = load_state()
        records = state.setdefault("(parents)", {})
        if records.get(os.path.realpath(path)) != entry:
            records[os.path.realpath(path)] = entry
            write_state(state)


def desired_status(ctx: RepoCtx, land: dict, request: Optional[str]) -> Optional[str]:
    """Landing state -> Orca board status; None leaves Orca alone (needs-review, unknown)."""
    state = land["state"]
    if state in FINISHED:
        return "completed"
    if state == "in-test" or request == "open" or (ctx.mode == "trunk" and state == "in-progress" and land.get("ready")):
        return "in-review"
    if state == "in-progress":
        return "in-progress"
    return None


def sync_status(ctx: RepoCtx, path: str, branch: str, want: Optional[str], orca: Dict[str, dict],
                state: dict, dry_run: bool) -> dict:
    """Write one board status unless the user changed it since our last write (R8)."""
    row = {"path": path, "branch": branch, "to": want}
    key = os.path.realpath(path)
    known, cur = orca_status(path, orca)
    row["from"] = cur
    if not known:
        row["action"] = "not-in-orca"
        return row
    mine = state.get(key) if isinstance(state.get(key), dict) and state[key].get("branch") == branch else None
    last = mine.get("status") if mine else None
    if want is None:
        row["action"] = "left"
    elif last is not None and cur != last:
        row["action"] = "user-edited"  # Orca shows something we did not write: keep it
    elif last is None and cur not in (None, "", ORCA_DEFAULT_STATUS) and cur != want:
        row["action"] = "user-edited"
    elif cur == want:
        row["action"] = "unchanged"
        if not dry_run:  # nothing written: keep the time of our real last write, so activity since then counts
            state[key] = {"branch": branch, "status": want, "at": mine.get("at", 0) if mine else 0}
    elif dry_run:
        row["action"] = "would-write"
    else:
        err = orca_set_status(path, want)
        if err:
            row["action"], row["error"] = "error", err
        else:
            row["action"] = "written"
            state[key] = {"branch": branch, "status": want, "at": int(time.time())}
    return row


def sync(repos: List[str], dry_run: bool, fetch: bool, overdue_days: int, archive_days: int,
         use_orca: bool) -> dict:
    ORCA_ERRORS.clear()
    orca = orca_worktrees() if use_orca else {}
    state = load_state()
    now = time.time()
    out = []
    for repo in repos:
        ctx = RepoCtx(repo, write=not dry_run)
        info = fetch_targets(ctx) if fetch and not dry_run else last_fetch(repo)
        if info.get("fetched"):
            ctx = RepoCtx(repo, write=not dry_run)
        wts = [w for w in list_worktrees(repo) if not w.get("bare")]
        on_wt = {w["branch"]: w["path"] for w in wts if w.get("branch")}
        imported = import_orca_base(repo, [w for w in wts if not w.get("main")], orca, dry_run)
        parents_in = import_orca_parent(repo, wts, orca, dry_run)
        names = [b for b in local_branches(repo) if not ctx.long_lived(b)]
        lands = {d["branch"]: d for d in land_many(ctx, names, on_wt)} if ctx.target else {}
        if dry_run:  # it records nothing, so tell landing() what would be recorded
            would: Dict[str, dict] = {}
            for row in imported + parents_in:
                would.setdefault(row["branch"], {}).update({k: row[k] for k in ("base", "parent") if k in row})
            for b, kw in would.items():
                if b in lands:
                    lands[b] = landing(ctx, b, b in on_wt, **kw)
        linked = [w for w in wts if not w.get("main") and w.get("branch") and w["branch"] in lands]
        reqs = {}
        if ctx.mode == "branch" and linked:
            reqs = branch_requests(repo, [w["branch"] for w in linked])
        statuses = []
        if use_orca and orca_cli():
            for w in linked:
                land = lands[w["branch"]]
                want = desired_status(ctx, land, (reqs.get(w["branch"]) or {}).get("state"))
                row = sync_status(ctx, w["path"], w["branch"], want, orca, state, dry_run)
                row["landing"] = land["state"]
                statuses.append(row)
        nested = [r for r in (sync_parent(repo, w["path"], w["branch"], on_wt, orca, state, dry_run) for w in linked) if r] \
            if use_orca and orca_cli() else []
        pending = {p["branch"] for p in parents_in}
        no_parent = []
        for w in linked:
            b = w["branch"]
            base = cfg_get(repo, f"branch.{b}.base")
            if base and full_ref(repo, base) and not ctx.long_lived(branch_name(base)) and b not in pending \
                    and not cfg_get(repo, f"branch.{b}.parent") and lands[b]["state"] != "in-default":
                no_parent.append({"branch": b, "base": branch_name(base)})
        untitled = []
        for w in wts:
            card = orca.get(os.path.realpath(w["path"])) or {}
            if not w.get("main") and card.get("displayName") is not None \
                    and code_title(card["displayName"], w.get("branch") or "", w["path"]):
                untitled.append({"path": w["path"], "branch": w.get("branch"), "title": card["displayName"]})
        overdue = []
        for b, d in sorted(lands.items()):
            since = d.get("inTestSince")
            if d["state"] == "in-test" and since and now - since > overdue_days * 86400:
                overdue.append({"branch": b, "days": int((now - since) // 86400), "since": since,
                                "exact": d.get("inTestSinceExact", False), "worktree": on_wt.get(b),
                                "url": branch_url(repo, b)})
        archives = expire_archives(ctx, archive_days, dry_run, now) if ctx.target else {}
        off = off_trunk(repo, ctx, wts, on_wt)
        out.append({"path": repo, "mode": ctx.mode, "fetch": info, "branches": len(lands),
                    "states": {s: sum(1 for d in lands.values() if d["state"] == s)
                               for s in sorted({d["state"] for d in lands.values()})},
                    "status": statuses, "untitled": untitled, "baseImported": imported,
                    "parentImported": parents_in, "nested": nested, "noParent": no_parent, "overdue": overdue, "offTrunk": off, "archives": archives})
    primaries = sync_primaries(orca, state, dry_run, now) if use_orca and orca_cli() else []
    if not dry_run and use_orca:
        save_state(state)
    return {"generatedAt": int(now), "dryRun": dry_run, "overdueDays": overdue_days,
            "archiveDays": archive_days, "orca": bool(use_orca and orca_cli()), "repos": out,
            "primaries": primaries}


def primary_status(row: dict, last_write: float, now: float) -> str:
    """Main worktrees are repo homes, not tasks: in-progress only while someone works there (live
    terminal, working agent, or Orca activity in the last PRIMARY_ACTIVE_DAYS), else todo. Activity
    within a minute of our own status write is ignored in case Orca counts the write as activity."""
    activity = row.get("activity") or 0.0
    if last_write and last_write - 5 <= activity <= last_write + 60:  # `at` is taken after the call returns
        activity = 0.0
    busy = row.get("live") or row.get("working") or (activity and now - activity < PRIMARY_ACTIVE_DAYS * 86400)
    return "in-progress" if busy else "todo"


def sync_primaries(orca: Dict[str, dict], state: dict, dry_run: bool, now: float) -> List[dict]:
    """Board status, title and owner tag for every main worktree Orca lists, inside or outside the
    scanned roots; a status, title or comment the user set by hand is kept, as for linked worktrees."""
    rows = []
    for path, row in sorted(orca.items()):
        if not row.get("main"):
            continue
        key = os.path.realpath(path)
        mine = state.get(key) if isinstance(state.get(key), dict) else None
        last_write = mine.get("at", 0) if mine and mine.get("branch") == PRIMARY_KEY else 0
        label = (state.get(LABEL_STATE_KEY) or {}).get(path)
        if isinstance(label, dict):
            last_write = max(last_write, label.get("at", 0))
        out = sync_status(None, path, PRIMARY_KEY, primary_status(row, last_write, now), orca, state, dry_run)
        out["label"] = sync_label(path, row, state, dry_run)
        rows.append(out)
    return rows


LABEL_STATE_KEY = "(primary-labels)"  # path -> last written {name, comment}; apart from status entries,
# which sync_status replaces whole


def owner_tag(path: str, tags: Dict[str, str]) -> Optional[str]:
    """Tag of the longest configured folder prefix that holds path (whole path segments only)."""
    real = os.path.realpath(path)
    best, tag = -1, None
    for prefix, value in tags.items():
        root = os.path.realpath(os.path.expanduser(prefix))
        if (real == root or real.startswith(root.rstrip(os.sep) + os.sep)) and len(root) > best:
            best, tag = len(root), value
    return tag


def label_action(cur: Optional[str], want: Optional[str], last: Optional[str], automatic: bool) -> str:
    """unchanged | write | user-edited | left. A value differing from our last write, or a hand-set
    value with no write on record, is the user's and is kept."""
    cur = cur or ""
    if want is None:
        return "left"
    if cur == want:
        return "unchanged"
    if last is not None:
        return "write" if cur == last else "user-edited"
    return "write" if automatic else "user-edited"


def sync_label(path: str, row: dict, state: dict, dry_run: bool) -> dict:
    """Main worktree card: title = repository folder name, comment = owner tag (R8 as for status)."""
    labels = state.setdefault(LABEL_STATE_KEY, {}) if not dry_run else dict(state.get(LABEL_STATE_KEY) or {})
    mine = labels.get(path) if isinstance(labels.get(path), dict) else {}
    name, tag = os.path.basename(path.rstrip(os.sep)), (owner_tag(path, OWNER_TAGS) if OWNER_TAGS else None)
    cur_name, cur_comment = row.get("displayName") or "", row.get("comment") or ""
    auto_name = row.get("displayNameMode") == "automatic" or cur_name in ("", row.get("branch") or "")
    out = {"tag": tag,
           "name": {"from": cur_name, "to": name, "action": label_action(cur_name, name, mine.get("name"), auto_name)},
           "comment": {"from": cur_comment, "to": tag,
                       "action": label_action(cur_comment, tag, mine.get("comment"), cur_comment == "")}}
    flags = []
    if out["name"]["action"] == "write":
        flags += ["--display-name", name]
    if out["comment"]["action"] == "write":
        flags += ["--comment", tag]
    if flags and dry_run:
        out["action"] = "would-write"
    elif flags:
        if orca_json(["worktree", "set", "--worktree", "path:" + path, *flags]) is None:
            out["action"], out["error"] = "error", "orca worktree set failed"
            return out
        out["action"] = "written"
        out["at"] = time.time()
    else:
        out["action"] = "user-edited" if "user-edited" in (out["name"]["action"], out["comment"]["action"]) else "unchanged"
    if not dry_run:
        record = dict(mine)
        if "at" in out:
            record["at"] = out.pop("at")  # our own write: primary_status ignores the activity it may cause
        for key in ("name", "comment"):
            if out[key]["action"] in ("write", "unchanged"):
                record[key] = out[key]["to"]
        labels[path] = record
    return out


def off_trunk(repo: str, ctx: "RepoCtx", wts: List[dict], on_wt: Dict[str, str]) -> Optional[dict]:
    """The main worktree when it is not on the trunk (default) branch, else None: a session that
    left it on a pull request branch or detached never wrapped up."""
    main = next((w for w in wts if w.get("main")), None)
    want = tool_cfg(repo, "home")
    if not want:
        rc, remotes = git(repo, "remote")
        if rc == 0 and {"upstream", "fork"} & set(remotes.split()):
            return None  # a fork's main worktree often sits on the owner's own branch on purpose
        want = ctx.trunk
    if not main or not want or main.get("branch") == want:
        return None
    rc, out = git(main["path"], "status", "--porcelain", "--untracked-files=no")
    return {"path": main["path"], "branch": main.get("branch"), "head": (main.get("head") or "")[:7],
            "want": want, "dirty": rc == 0 and bool(out.strip()), "holder": on_wt.get(want)}


def off_trunk_line(o: dict) -> str:
    where = f"停在 {o['branch']}" if o["branch"] else f"是游离 HEAD {o['head']}"
    extra = []
    if o.get("holder"):
        extra.append(f"{o['want']} 被 worktree {o['holder']} 占着")
    if o.get("dirty"):
        extra.append("有未提交改动")
    return f"主目录{where}，不在 {o['want']}" + (f"（{'；'.join(extra)}）" if extra else "")


def has_reminder(repo: dict) -> bool:
    return bool(repo.get("overdue") or repo.get("offTrunk"))


def reminder_title(result: dict) -> str:
    n_over = sum(len(r.get("overdue") or []) for r in result["repos"])
    n_off = sum(1 for r in result["repos"] if r.get("offTrunk"))
    parts = []
    if n_over:
        parts.append(f"{n_over} 个分支进 test 超过 {result['overdueDays']} 天")
    if n_off:
        parts.append(f"{n_off} 个仓库主目录不在主分支")
    return "，".join(parts)


def reminder_text(result: dict) -> str:
    """Short plain text for the owner; empty when nothing is overdue and every main worktree is on its trunk."""
    if not any(has_reminder(r) for r in result["repos"]):
        return ""
    lines = [f"{NAME}：{reminder_title(result)}"]
    for repo in result["repos"]:
        if not has_reminder(repo):
            continue
        lines.append(Path(repo["path"]).name)
        if repo.get("offTrunk"):
            lines.append("  " + off_trunk_line(repo["offTrunk"]))
        for o in sorted(repo.get("overdue") or [], key=lambda o: -o["days"]):
            approx = "" if o["exact"] else "（约）"
            lines.append(f"  {o['branch']}  已在 test {o['days']} 天{approx}，还没进主分支")
    lines.append("核对：worktree_flow.py landed --repo <仓库> <分支>")
    return "\n".join(lines) + "\n"


def md_escape(text: str) -> str:
    """Card markdown shows these characters literally only as HTML entities."""
    return "".join(f"&#{ord(c)};" if c in "*_~[]()<>#:`\\" else c for c in text)


def reminder_card(result: dict, links: Optional[Dict[str, Union[str, dict]]] = None) -> dict:
    """Feishu interactive card (schema 2.0) with the same facts as reminder_text(); {} when nothing is
    overdue. One accent colour, in the header; the body is black and grey only. `links` maps a repo
    path to its button: a URL (open_url) or a callback value (dict) the sending bot handles."""
    if not any(has_reminder(r) for r in result["repos"]):
        return {}
    title = f"worktree 提醒：{reminder_title(result)}"
    elements = []
    for repo in sorted((r for r in result["repos"] if has_reminder(r)), key=lambda r: Path(r["path"]).name):
        lines = [f"**{md_escape(Path(repo['path']).name)}**"]
        if repo.get("offTrunk"):
            lines.append(f"- {md_escape(off_trunk_line(repo['offTrunk']))}")
        for o in sorted(repo.get("overdue") or [], key=lambda o: (-o["days"], o["branch"])):
            name = md_escape(o["branch"])
            link = f"[{name}]({o['url']})" if o.get("url") else name
            days = f"{o['days']} 天" if o["exact"] else f"约 {o['days']} 天"
            lines.append(f"- {link}　<font color='grey'>已在 test {days}</font>")
        elements.append({"tag": "markdown", "content": "\n".join(lines)})
        link = (links or {}).get(repo["path"])
        if isinstance(link, dict):  # one callback button per session agent, the first primary
            elements += [{"tag": "button", "text": {"tag": "plain_text", "content": f"Orca · {name}"},
                          "type": "primary" if i == 0 else "default", "size": "small",
                          "behaviors": [{"type": "callback", "value": {**link, "agent": agent}}]}
                         for i, (agent, name) in enumerate(ORCA_AGENTS)]
        elif link:
            elements.append({"tag": "button", "text": {"tag": "plain_text", "content": LAUNCH_LABEL},
                             "type": "primary", "size": "small",
                             "behaviors": [{"type": "open_url", "default_url": link}]})
    check = md_escape("worktree_flow.py landed --repo <仓库> <分支>")
    note = "test 里的分支都还没进主分支。" if any(r.get("overdue") for r in result["repos"]) else ""
    elements.append({"tag": "markdown", "text_size": "notation",
                     "content": f"<font color='grey'>{note}核对：{check}</font>"})
    return {
        "schema": "2.0",
        "config": {"update_multi": True, "summary": {"content": title}},
        "header": {"title": {"tag": "plain_text", "content": title}, "template": "blue"},
        "body": {"direction": "vertical", "vertical_spacing": "medium", "elements": elements},
    }


def card_path(report: Path) -> Path:
    return report.with_name(report.name + ".json")


def write_card(report: Path, reminder: str, result: dict) -> Path:
    """<report>.json beside the text report, rewritten every run (empty card when the reminder is
    empty) and tied to the text by its digest, so notify.zsh never sends a card left from another run."""
    path = card_path(report)
    card = reminder_card(result) if reminder else {}
    facts = {"overdueDays": result.get("overdueDays"),
             "repos": [{"path": r["path"], "overdue": r.get("overdue") or [], "offTrunk": r.get("offTrunk")}
                       for r in result["repos"] if has_reminder(r)]}
    path.write_text(json.dumps({"digest": reminder_digest(reminder), "card": card,
                                "result": facts if reminder else None}, ensure_ascii=False), encoding="utf-8")
    return path


LAUNCH_LABEL = "在 Orca 处理"
# The session agents a callback button offers: (Orca's --agent id, name on the card). The Hermes
# work-assistant plugin keeps the same pairs (wa_core/config.py ORCA_AGENTS) and checks the id.
ORCA_AGENTS = (("antigravity", "agy"), ("claude", "Claude"))


def off_trunk_prompt(repo: str, o: dict, flow: str) -> List[str]:
    """Steps for a main worktree left off its trunk branch. Switching it back is reversible, so the
    agent may do it when nothing would be lost; removing worktrees still waits for the user."""
    return [
        f"仓库 {Path(repo).name}（{repo}）：{off_trunk_line(o)}。上一个会话没有收尾。",
        "",
        "请按顺序处理：",
        f"1. 先确认没有会话还在用主目录：`orca worktree ps` 看 {repo} 有没有正在工作的 agent 或终端；有就停下告诉我。",
        f"2. 主目录有未提交改动就停下，列出文件等我决定，不要 stash、reset 或丢弃。",
        f"3. {o['want']} 被别的 worktree 占着时，用 `python3 {flow} --json landed --repo {repo}` 看那个 worktree 的分支合没合，"
        "给出 `remove` 的 dry run 结果，等我确认再删；不要用 `git checkout --detach` 绕开。",
        f"4. 以上都没问题，就在主目录 `git switch {o['want']}`，再 `git pull --ff-only`（远端没有超前就跳过）。",
        f"5. 主目录原来所在的分支，用 `landed` 看合没合，告诉我能不能删，不要自己删。",
        "最后报告主目录当前所在分支。",
    ]


def launch_prompt(repo: str, overdue: List[dict], flow: str, days: int = 7,
                  off: Optional[dict] = None) -> str:
    """The task a launch link hands the agent: put the main worktree back on its trunk branch, check
    each overdue branch and recommend, then wait for the user."""
    head = off_trunk_prompt(repo, off, flow) if off else []
    if not overdue:
        return "\n".join(head) + "\n"
    if head:
        head.append("")
    name = Path(repo).name
    rows = [f"- {o['branch']}：已在 test {'' if o['exact'] else '约 '}{o['days']} 天"
            for o in sorted(overdue, key=lambda o: (-o["days"], o["branch"]))]
    branches = " ".join(o["branch"] for o in sorted(overdue, key=lambda o: o["branch"]))
    return "\n".join([
        *head,
        f"仓库 {name}（{repo}）有 {len(overdue)} 个分支进 test 超过 {days} 天，还没进主分支：",
        *rows,
        "",
        "请逐个核对，命令：",
        f"python3 {flow} --json landed --repo {repo} {branches}",
        "",
        "每个分支给出建议：该合进主分支（说明还差什么），还是放弃（说明理由）。",
        "给完建议就停下等我拍板。不要自己合并、推送、删除分支或 worktree。",
    ]) + "\n"


def launch_link(cmd: List[str], repo: str, prompt_file: Path, title: str) -> Optional[str]:
    """Run the configured launch-link command; its stdout JSON `url` (http/https) or None on any failure,
    so a missing or broken command only drops the button."""
    try:
        p = subprocess.run([*cmd, "--repo", repo, "--prompt-file", str(prompt_file), "--title", title,
                            "--ttl-days", "7", "--json"], capture_output=True, text=True, timeout=30)
        url = json.loads(p.stdout).get("url") if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None
    return url if isinstance(url, str) and re.match(r"https?://", url) else None


def write_prompts(result: dict, prompt_dir: Path, flow: str) -> List[Tuple[str, Path]]:
    """(repo, prompt file) per repo with overdue branches; files older than 8 days are cleared first."""
    prompt_dir.mkdir(parents=True, exist_ok=True)
    for old in [*prompt_dir.glob("*.md"), *prompt_dir.glob("*.json")]:
        if time.time() - mtime(old) > 8 * 86400:
            old.unlink(missing_ok=True)
    out = []
    day = time.strftime("%Y-%m-%d")
    for r in result.get("repos", []):
        if not has_reminder(r):
            continue
        name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(r["path"]).name)[:100] or "repo"
        text = launch_prompt(r["path"], r.get("overdue") or [], flow, result.get("overdueDays") or 7,
                             r.get("offTrunk"))
        f = prompt_dir / f"{day}-{name}-{hashlib.sha256(text.encode()).hexdigest()[:8]}.md"
        f.write_text(text, encoding="utf-8")
        out.append((r["path"], f))
    return out


def launch_links(result: dict, cmd: List[str], prompt_dir: Path, flow: str) -> Dict[str, str]:
    """One launch link per repo with overdue branches."""
    links = {}
    for repo, f in write_prompts(result, prompt_dir, flow):
        url = launch_link(cmd, repo, f, f"{Path(repo).name} worktree 收尾")
        if url:
            links[repo] = url
    return links


def callback_buttons(result: dict, key: str, prompt_dir: Path, flow: str) -> Dict[str, dict]:
    """One callback value per repo, `{"wa": key, "task": <file stem>}`, for the bot that sends the card
    (the Hermes work-assistant plugin answers `worktree_orca`). The value holds only the stem: the
    repo and prompt go to <stem>.json beside the prompt, so a click carries no text into the prompt."""
    buttons = {}
    for repo, f in write_prompts(result, prompt_dir, flow):
        f.with_suffix(".json").write_text(json.dumps({"repo": repo, "prompt": f.read_text(encoding="utf-8")},
                                                     ensure_ascii=False), encoding="utf-8")
        buttons[repo] = {"wa": key, "task": f.stem}
    return buttons


def notify_plan(report: str, cfg: dict, buttons: bool = False) -> dict:
    """Where notify.zsh sends `report`: the group chat in config `notify.chat` with the app credentials
    file `notify.appEnv` (FEISHU_APP_ID / FEISHU_APP_SECRET lines), else the DM. `card` is the card
    JSON text when <report>.json belongs to this report text, else null (notify sends plain text).
    With `buttons` and config `notify.callbackButton` (the callback key, e.g. "worktree_orca"), each repo
    block gets a callback button the sending bot handles (see callback_buttons); else with config
    `notify.launchLink` (a command, list or string) an open_url button from that command (see
    launch_link); without them, or when it fails, the card has none."""
    path = Path(report).expanduser()
    out: dict = {"target": "dm", "chat": None, "appEnv": None, "card": None, "cardPlain": None, "buttons": 0,
                 "notes": []}
    n = cfg.get("notify")
    callback = n.get("callbackButton") if isinstance(n, dict) else None
    callback = callback if isinstance(callback, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,40}", callback) else None
    out["launchLink"] = bool(isinstance(n, dict) and (callback or n.get("launchLink")))
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        out["notes"].append(f"cannot read the report: {e}")
        return out
    try:
        saved = json.loads(card_path(path).read_text(encoding="utf-8"))
        if saved.get("digest") == reminder_digest(text) and saved.get("card"):
            out["card"] = json.dumps(saved["card"], ensure_ascii=False)
            cmd = n.get("launchLink") if isinstance(n, dict) else None
            cmd = shlex.split(cmd) if isinstance(cmd, str) else cmd
            if buttons and isinstance(saved.get("result"), dict) and (
                    callback or (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd))):
                prompts, flow = state_path().parent / "prompts", str(Path(__file__).resolve())
                try:
                    links = (callback_buttons(saved["result"], callback, prompts, flow) if callback
                             else launch_links(saved["result"], cmd, prompts, flow))
                except Exception as e:  # buttons are optional: any failure keeps the plain card
                    links = {}
                    out["notes"].append(f"notify.{'callbackButton' if callback else 'launchLink'} failed: {e}")
                if links:
                    out["callback"] = bool(callback)  # only the chat's app answers a click: no buttons in the DM
                    out["cardPlain"] = out["card"]
                    out["card"] = json.dumps(reminder_card(saved["result"], links), ensure_ascii=False)
                    out["buttons"] = len(links)
                else:
                    out["notes"].append("notify.launchLink gave no link; the card has no buttons")
        elif text.strip():
            out["notes"].append(f"{card_path(path)} is from another report; sending plain text")
    except (OSError, ValueError, AttributeError):
        if text.strip():
            out["notes"].append(f"no card file {card_path(path)}; sending plain text")
    if n is None:
        return out
    if not isinstance(n, dict):
        out["notes"].append("config notify must be an object; using the DM")
        return out
    chat, env = n.get("chat"), n.get("appEnv")
    if not (isinstance(chat, str) and re.fullmatch(r"oc_[A-Za-z0-9]+", chat)):
        out["notes"].append("config notify.chat is not a chat id (oc_...); using the DM")
        return out
    envp = Path(env).expanduser() if isinstance(env, str) and env else None
    if not envp or not envp.is_file():
        out["notes"].append(f"config notify.appEnv is not a file ({env!r}); using the DM")
        return out
    out.update(target="chat", chat=chat, appEnv=str(envp))
    return out


def reminder_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def only_if_changed(result: dict, reminder: str, save: bool) -> str:
    """Empty reminder when the overdue set equals the last one delivered; the user asked not to get
    the same list daily. A new set is only recorded as pending: ack_reminder() marks it delivered after
    notify.zsh sent it, so a failed send comes back on the next run. An empty set has nothing to send
    and counts as delivered at once, so a branch that becomes overdue again is reported again."""
    current = sorted([f"{r['path']}::{o['branch']}" for r in result["repos"] for o in r.get("overdue") or []]
                     + [f"{r['path']}::@main:{r['offTrunk']['branch'] or r['offTrunk']['head']}"
                        for r in result["repos"] if r.get("offTrunk")])
    state = load_state()
    before = dict(state)
    if state.get("overdueReported") == current:
        reminder = ""
        state.pop("overduePending", None)
    elif not current:
        state["overdueReported"] = current
        state.pop("overduePending", None)
    else:
        state["overduePending"] = {"overdue": current, "digest": reminder_digest(reminder)}
    if save and state != before:
        save_state(state)
    return reminder


def ack_reminder(report: str) -> dict:
    """Record the pending overdue set as delivered, but only when the report file holds exactly the
    text `sync --changes-only` wrote for it (another report must not acknowledge it)."""
    path = Path(report).expanduser()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return {"acked": False, "report": str(path), "error": f"cannot read the report: {e}"}
    state = load_state()
    pending = state.get("overduePending")
    if not isinstance(pending, dict) or pending.get("digest") != reminder_digest(text):
        return {"acked": False, "report": str(path), "note": "no pending reminder matches this report"}
    state["overdueReported"] = pending.get("overdue") or []
    del state["overduePending"]
    save_state(state)
    return {"acked": True, "report": str(path), "overdue": state["overdueReported"]}


# ── command line ──────────────────────────────────────────────────────────────

def short_dir(path: str, repo: str) -> str:
    if path.startswith(repo.rstrip("/") + "/"):
        return path[len(repo.rstrip("/")) + 1:]
    home = str(Path.home())
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def worktree_table(r: dict) -> List[str]:
    """Which folder holds which branch: dir -> branch -> base -> Landing state."""
    rows = [("dir", "branch", "base", "state")]
    for w in r["worktrees"]:
        base = target_name(w.get("base")) if w.get("base") else "base unknown"
        rows.append((short_dir(w["path"], r["path"]), w["branch"] or "(detached)", base, w.get("landing") or "-"))
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    return ["  " + "  ".join(c.ljust(widths[i]) if i < 3 else c for i, c in enumerate(row)) for row in rows]


def describe(report: dict) -> str:
    lines = []
    for r in report["repos"]:
        if not r["worktrees"] and not r["pruned"] and not r.get("strayBranches") and not r.get("reviewBranches"):
            continue
        rm = sum(w["removable"] for w in r["worktrees"])
        lines.append(f"{r['path']}  ({len(r['worktrees'])} worktrees, {rm} removable, mode={r.get('mode')})")
        p = r.get("primary") or {}
        if p.get("offDefault"):
            lines.append(f"  primary-off-default  main worktree is on {p.get('branch') or '(detached)'}")
        if p.get("othersWorking"):
            lines.append(f"  main worktree: {p['othersWorking']} other agent(s) working")
        for b in r.get("strayBranches", []):
            lines.append(f"  stray branch  {b}")
        for b in r.get("reviewBranches", []):
            lines.append(f"  needs-review branch  {b}")
        for name in r["pruned"]:
            lines.append(f"  pruned record  {name}")
        if r["worktrees"]:
            lines.extend(worktree_table(r))
        for w in r["worktrees"]:
            mark = "REMOVE" if w["removable"] else "keep  "
            why = "" if w["removable"] else "  [" + ", ".join(w["blockers"]) + "]"
            req = w.get("request", {}).get("state")
            br = w["branch"] or "(detached)"
            extra = f"  request={req}" if req and req != "n/a" else ""
            if w.get("landing"):
                extra += f"  {w['landing']}"
            if w["branchDeletable"]:
                extra += "  branch-deletable"
            if w.get("dirMismatch"):
                extra += "  dir-mismatch"
            age = "?" if w.get("ageDays") is None else f"{w['ageDays']}d"
            lines.append(f"  {mark} {age:>7}  {br}  {w['path']}{why}{extra}")
    s = report["summary"]
    lines.append(f"{s['worktrees']} worktrees in {s['repos']} repos: {s['removable']} removable, "
                 f"{s['branchDeletable']} branches deletable, {s['pruned']} stale records pruned "
                 f"(threshold {report['days']} days)")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", help=f"config file (default: $XDG_CONFIG_HOME/{NAME}/config.json)")
    ap.add_argument("--days", type=int, help=f"idle days before a worktree is Stale (default {DEFAULT_DAYS})")
    ap.add_argument("--no-orca", action="store_true", help="do not read from or write to Orca")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    sub = ap.add_subparsers(dest="command", required=True)
    n = sub.add_parser("new", help="create <repo>/.worktrees/<branch>/ and record base/parent")
    n.add_argument("branch")
    n.add_argument("--repo", help="repository (default: the current folder's)")
    n.add_argument("--parent", help="Landing branch: the one this branch is merged back into (default: the default "
                                    "branch; required when --base is another task's branch)")
    n.add_argument("--base", help="start point, only when it differs from --parent (default: the newer of the local "
                                  "and origin copy of --parent, else the trunk/default branch)")
    n.add_argument("--carry-base", action="store_true",
                   help="accept a --base with commits the parent lacks; they land together with this branch")
    n.add_argument("--display-name", help="Orca card title: what the task does, not the branch name (required with Orca)")
    # SUPPRESS: an absent subcommand flag must not reset the global --no-orca.
    n.add_argument("--no-orca", action="store_true", default=argparse.SUPPRESS, help="skip Orca")
    l = sub.add_parser("landed", help="Landing state of branches (targeted fetch first)")
    l.add_argument("branches", nargs="*", help="branches (default: all local non-mr/* branches)")
    l.add_argument("--repo", help="repository (default: the current folder's)")
    l.add_argument("--no-fetch", action="store_true", help="use the remote-tracking refs as they are")
    t = sub.add_parser("set-parent", help="record which branch a branch lands in (git config and Orca)")
    t.add_argument("branch")
    t.add_argument("parent", help="Landing branch; the default branch when it lands there directly")
    t.add_argument("--repo", help="repository (default: the current folder's)")
    y = sub.add_parser("ready", help="mark a trunk-mode branch done and waiting to land")
    y.add_argument("branch")
    y.add_argument("--unset", action="store_true", help="clear the mark")
    y.add_argument("--repo", help="repository (default: the current folder's)")
    s = sub.add_parser("scan", help="prune missing worktrees and report the rest")
    s.add_argument("--root", action="append", default=[], help="scan first-level repos under this folder")
    s.add_argument("--repo", action="append", default=[], help="scan this repository")
    s.add_argument("--no-remote", action="store_true", help="skip pull/merge request lookups")
    s.add_argument("--no-prune", action="store_true", help="report missing worktrees without pruning them (writes nothing)")
    c = sub.add_parser("sync", help="Orca status sync, test reminders, archive expiry")
    c.add_argument("--root", action="append", default=[], help="first-level repos under this folder")
    c.add_argument("--repo", action="append", default=[], help="this repository")
    c.add_argument("--dry-run", action="store_true",
                   help="fetch, change and delete nothing (no ref, git config, Orca status or state file); "
                        "show what would change. A --report file you name is still written")
    c.add_argument("--no-fetch", action="store_true", help="skip the targeted fetch")
    c.add_argument("--report", help="write a short plain-text reminder here (empty when nothing is overdue), "
                                    "and the Feishu card for it to <report>.json")
    c.add_argument("--overdue-days", type=int, default=7, help="days in test before a branch is listed (default 7)")
    c.add_argument("--archive-days", type=int, default=30, help="days before an Archive ref may expire (default 30)")
    c.add_argument("--changes-only", action="store_true",
                   help="leave the reminder empty when the overdue list is the same as the last one sent "
                        "(sent = acknowledged by ack-reminder, which notify.zsh runs after a successful send)")
    k = sub.add_parser("ack-reminder", help="record a sent `sync --changes-only` reminder as delivered")
    k.add_argument("--report", required=True, help="the report file that was just sent")
    q = sub.add_parser("notify-plan", help="where notify.zsh sends a report, and the card for it (JSON)")
    q.add_argument("--report", required=True, help="the report file sync wrote")
    q.add_argument("--buttons", action="store_true",
                   help="add a button per repository from config notify.launchLink (creates the links)")
    r = sub.add_parser("remove", help="remove Stale worktrees (dry run unless --yes)")
    r.add_argument("paths", nargs="*", help="worktree folders")
    r.add_argument("--branch", nargs="+", default=[], metavar="BRANCH",
                   help="delete branches that have no worktree (only in-default or in-parent)")
    r.add_argument("--repo", help="repository for --branch (default: the current folder's)")
    r.add_argument("--delete-branch", action="store_true", help="also delete branches that are in-default or in-parent")
    r.add_argument("--allow-recent", action="store_true", help="explicitly allow hand-removal when recent is the only blocker")
    r.add_argument("--yes", action="store_true", help="actually remove")
    a = sub.add_parser("abandon", help="give up unlanded work: archive, remove the worktree, delete the branch")
    a.add_argument("targets", nargs="+", help="worktree folders or branch names")
    a.add_argument("--repo", help="repository for branch names (default: the current folder's)")
    a.add_argument("--include-dirty", action="store_true", help="archive uncommitted changes too, then force the removal")
    a.add_argument("--yes", action="store_true", help="actually do it (default: dry run)")
    return ap


def pick_repos(args, cfg: dict) -> List[str]:
    if args.root or args.repo:
        return discover_repos(args.root, args.repo)
    if cfg.get("roots") or cfg.get("repos"):
        return discover_repos(cfg.get("roots", []), cfg.get("repos", []))
    return discover_repos([], [os.getcwd()])


def when(stamp: Optional[int]) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp)) if stamp else "never"


def emit(args, data: dict, text: str) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2) if args.json else text)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "ack-reminder":  # touches only the state file; no git needed
        res = ack_reminder(args.report)
        emit(args, res, res.get("error") or ("acknowledged: " + ", ".join(res["overdue"]) if res["acked"] else res["note"]))
        return 1 if res.get("error") else 0
    if args.command == "notify-plan":  # reads only the config and the report files; always JSON
        print(json.dumps(notify_plan(args.report, load_config(args.config), args.buttons), ensure_ascii=False))
        return 0
    too_old = git_too_old()
    if too_old:
        print(too_old, file=sys.stderr)
        return 1
    cfg = load_config(args.config)
    add_regenerable(cfg.get("regenerable", []))
    owner = cfg.get("owner")
    MODE_CONFIG_OWNER[:] = [owner] if isinstance(owner, str) else [o for o in owner or [] if isinstance(o, str)]
    tags = cfg.get("ownerTags") or {}
    if not isinstance(tags, dict) or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in tags.items()):
        raise SystemExit('config "ownerTags" must map folder prefixes to tags, e.g. {"~/work": "work", "~": "home"}')
    OWNER_TAGS.clear()
    OWNER_TAGS.update(tags)
    days = args.days if args.days is not None else int(cfg.get("days", DEFAULT_DAYS))
    use_orca = not args.no_orca and cfg.get("orca", True) is not False
    if args.command == "new":
        res = new_worktree(args.repo, args.branch, args.parent, args.base, args.display_name, use_orca, args.carry_base)
        origin = f"from {res['base']}" if res.get("base") else "existing branch, no base recorded"
        text = f"FAILED  {res['error']}" if res.get("error") else \
            f"created  {res['path']}  ({args.branch}, {origin}, " \
            + (f"lands in {res['parent']}" if res.get("parent") else
               "Landing branch not recorded" if res.get("existing") else "lands in the default branch") + ")" + "".join("\n  warning: " + w for w in res["warnings"])
        emit(args, res, text)
        return 1 if res.get("error") else 0
    if args.command == "set-parent":
        res = set_parent(args.repo, args.branch, args.parent, use_orca)
        emit(args, res, f"FAILED  {res['error']}" if res.get("error") else
             f"{args.branch}: lands in {res['parent']}" + "".join("\n  warning: " + w for w in res["warnings"]))
        return 1 if res.get("error") else 0
    if args.command == "ready":
        res = set_ready(args.repo, args.branch, args.unset)
        emit(args, res, res.get("error") or f"{args.branch}: ready={'cleared' if args.unset else 'true'}")
        return 1 if res.get("error") else 0
    if args.command == "landed":
        res = landed(args.repo, args.branches, fetch=not args.no_fetch)
        if res.get("error"):
            emit(args, res, res["error"])
            return 1
        f = res["fetch"]
        head = (f"{res['repo']}  mode={res['mode']}  target={res['target']}  "
                + (f"fetched {when(f['at'])}" if f.get("fetched") else f"not fetched now; last fetch {when(f.get('at'))}"
                   + (f" ({f['error']})" if f.get("error") else "")))
        lines = [head]
        for b in res["branches"]:
            extra = "" if b.get("saved") else "  not Saved"
            if b.get("reverted"):
                extra += "  reverted in " + ",".join(b["reverted"])
            if "originHas" in b:
                extra += "  origin has it" if b["originHas"] else "  origin lacks it"
            lines.append(f"  {b['state']:<12} {b['branch']}{extra}")
        emit(args, res, "\n".join(lines))
        return 0
    repos = pick_repos(args, cfg) if args.command in ("scan", "sync") else []
    if args.command in ("scan", "sync") and not repos:
        print("no git repositories found (pass --repo/--root or write a config)", file=sys.stderr)
        return 1
    if args.command == "scan":
        report = scan(repos, days, remote=not args.no_remote, use_orca=use_orca, dry_run=args.no_prune)
        emit(args, report, describe(report))
        return 0
    if args.command == "sync":
        res = sync(repos, args.dry_run, fetch=not args.no_fetch, overdue_days=args.overdue_days,
                   archive_days=args.archive_days, use_orca=use_orca)
        reminder = reminder_text(res)
        if args.changes_only:
            reminder = only_if_changed(res, reminder, save=not args.dry_run)
        if args.report:
            Path(args.report).expanduser().write_text(reminder, encoding="utf-8")
            res["report"] = str(Path(args.report).expanduser())
            res["card"] = str(write_card(Path(args.report).expanduser(), reminder, res))
        lines = []
        for r in res["repos"]:
            lines.append(f"{r['path']}  mode={r['mode']}  {r['branches']} branches  {r['states']}")
            for row in r["status"]:
                if row["action"] not in ("unchanged", "left"):
                    lines.append(f"  orca {row['action']:<12} {row['branch']}  {row['from']} -> {row['to']}")
            for row in r["parentImported"] + r["nested"]:
                if row["action"] not in ("unchanged", "user-edited", "left"):
                    lines.append(f"  parent {row['action']:<12} {row['branch']} -> {row['parent']}")
            for o in r["overdue"]:
                lines.append(f"  in test {o['days']}d  {o['branch']}")
            a = r["archives"]
            for key in ("removed", "wouldRemove"):
                for ref in a.get(key, []):
                    lines.append(f"  archive {key}  {ref}")
        moved = [row for row in res.get("primaries", []) if row["action"] not in ("unchanged", "left")]
        for row in moved:
            lines.append(f"  orca {row['action']:<12} primary {row['path']}  {row['from']} -> {row['to']}")
        for row in res.get("primaries", []):
            lab = row.get("label") or {}
            if lab.get("action") not in (None, "unchanged"):
                parts = [f"{k} {lab[k]['from']!r} -> {lab[k]['to']!r} ({lab[k]['action']})" for k in ("name", "comment")
                         if lab[k]["action"] not in ("unchanged", "left")]
                lines.append(f"  orca {lab['action']:<12} label {row['path']}  " + "; ".join(parts))
        # Last, because callers often keep only the tail of this output.
        for u in (u for r in res["repos"] for u in r["untitled"]):
            lines.append(f"  untitled card {u['title']!r}: give it a short task title with "
                         f"orca worktree set --worktree {shlex.quote('path:' + u['path'])} --display-name \"<title>\"")
        for r in res["repos"]:
            for n in r["noParent"]:
                lines.append(f"  no parent {n['branch']} (started from {n['base']}): record where it lands with "
                             f"set-parent {n['branch']} <branch> --repo {shlex.quote(r['path'])}")
        if res["dryRun"]:
            lines.append("dry run: nothing fetched, changed or deleted"
                         + ("; the --report file was still written" if args.report else ""))
        emit(args, res, "\n".join(lines))
        rows = [row for r in res["repos"] for row in r["status"] + r["nested"]] + res.get("primaries", [])
        rows += [row["label"] for row in res.get("primaries", []) if row.get("label")]
        return 0 if not any(row.get("error") for row in rows) else 1
    if args.command == "abandon":
        res = abandon(args.targets, args.repo, args.include_dirty, use_orca, args.yes)
        lines = []
        for r in res["results"]:
            if r.get("error"):
                lines.append(f"FAILED  {r['target']}: {r['error']}")
                continue
            verb = "would abandon" if res["dryRun"] else "abandoned"
            lines.append(f"{verb}  {r['branch']}  archive {r['archive']}" + (f"  dirty {r['dirtyArchive']}" if r.get("dirtyArchive") else ""))
            lines += ["  restore: " + c for c in r["restore"]]
        if res["dryRun"]:
            lines.append("dry run: add --yes to abandon")
        emit(args, res, "\n".join(lines))
        return 1 if res["failed"] else 0
    if not args.paths and not args.branch:
        print("remove: give worktree paths and/or --branch BRANCH...", file=sys.stderr)
        return 2
    result = remove(args.paths, days, args.delete_branch, use_orca, args.yes, args.allow_recent) if args.paths else \
        {"dryRun": not args.yes, "results": [], "warnings": [], "failed": 0}
    if args.branch:
        more = remove_branches(args.repo, args.branch, args.yes)
        result["results"] += more["results"]
        result["failed"] += more["failed"]
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for r in result["results"]:
            if r.get("error"):
                print(f"FAILED  {r['path'] or r['branch']}: {r['error']}")
            elif r["path"] is None:  # --branch
                if result["dryRun"]:
                    print(f"would delete branch  {r['branch']}" + (", archiving it first" if r.get("wouldArchive") else ""))
                else:
                    print(f"deleted branch  {r['branch']}" + (f" (archived as {r['archive']})" if r.get("archive") else ""))
            elif result["dryRun"]:
                tail = " (and its branch)" if r.get("wouldDeleteBranch") else ""
                tail += ", archiving it first" if r.get("wouldArchive") else ""
                tail += f"; {r['branchError']}" if r.get("branchError") else ""
                print(f"would remove  {r['path']}{tail}")
            else:
                tail = f"; branch {r['branch']} deleted" if r["branchDeleted"] else ""
                tail += f" (archived as {r['archive']})" if r.get("archive") else ""
                tail += f"; {r['branchError']}" if r.get("branchError") else ""
                print(f"removed  {r['path']}{tail}")
        if result["dryRun"]:
            print("dry run: add --yes to remove")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
