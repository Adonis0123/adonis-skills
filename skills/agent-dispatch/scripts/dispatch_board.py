#!/usr/bin/env python3
"""Run ledger and Board for agent-dispatch.

Only the Coordinator writes the ledger (through this script). Live activity is
derived from each Worker's event stream (Claude stream-json, Codex exec --json,
Grok streaming-json) and, in Orca mode, from `orca orchestration worker-list`; it is
printed by `show`. Live views and messaging belong to sideby's Panel, not to this script.

Usage (see references/run-board.md):
  dispatch_board.py init --objective TEXT [--orca-run RUN_ID]
  dispatch_board.py lane add --id B9 --title "看板卡片" --role write --account claude:003 --pool claude:003 --output PATH [--after ID,ID]
  dispatch_board.py lane set --id B9 --state done
  dispatch_board.py wait add --id deploy --title "正在部署测试环境（test）" --log PATH --stage "正在打包网页（web 构建中）"
  dispatch_board.py ask add --id A1 --question Q --recommend R --evidence E --blocks B
  dispatch_board.py ask answer --id A1 --answer TEXT
  dispatch_board.py grant add --scope S --words W [--outward]
  dispatch_board.py sync [--file PATH]
  dispatch_board.py show [--line] [--compact-pointer] [--html] [--all]
  dispatch_board.py open [--panel]   # opens live Panel /runs/<id> when up, else static Board report once
  dispatch_board.py close [--force]
  dispatch_board.py reopen --id RUN_ID | --run ARCHIVE_DIR

Layout under <base> (<repo>/.agent-dispatch or ~/.local/state/agent-dispatch):
  runs/<id>/run.json   active ledgers      archive/<id>/   closed Runs
The Board is a static report page outside any repository, under <state>/boards
(<state>: AGENT_DISPATCH_STATE_DIR, else $XDG_STATE_HOME/agent-dispatch, else
~/.local/state/agent-dispatch): <id>.html and <id>.<lane>.report.html (full reports).
init, milestone commands (step, lane add/set, wait add/set, decision/artifact/commit/grant add,
ask add/answer, sync, close, reopen), open and watch (when active content changes) write it,
only when content changes. show never writes files.
Every ledger change also rebuilds <state>/session-index.json, the session index other tools (sideby) read.
A STOP file in the Run directory pauses dispatch: new Lanes are refused and the Board says so.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import hashlib
import html
import http.client
import math
import re
import json
import os
import shutil
import subprocess
import sys
import time
from urllib.parse import quote

from sideby_sessions import session_label, SessionReader, detect_coordinator

SESSION_READER = SessionReader()

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

STALE_SECONDS = 300
# A session sideby still reports (busy, idle) whose output stream is this quiet is likely stuck on a foreground
# command that never exits, such as a dev or preview server (references/run-board.md § Lane states, row 6)
SESSION_STALE_SECONDS = 1200
LANE_STATES = ("queued", "working", "needs-you", "done", "failed", "stopped")
WAIT_STATES = ("running", "done", "failed", "stopped")
ACTIVE_LANE_STATES = ("queued", "working", "needs-you")
ENDED_LANE_STATES = ("done", "failed", "stopped")
# derive() shows one of these per Lane: the ended ledger states or a derived one (references/run-board.md § Lane states)
VIEW_LANE_STATES = ENDED_LANE_STATES + ("needs-you", "attention", "finished", "queued", "stale", "working")
LEDGER = "run.json"
STOP = "STOP"
MAX_ROUNDS = 3  # the first run plus 2 fix rounds (SKILL.md "Dispatching workers")
QUOTA_STOP_PERCENT = 80  # a subscription account past this share of a quota window takes no new Lane
CONTEXT_HANDOFF_TOKENS = 150_000  # a Lane whose context passes this finishes its step and hands off to a fresh session
TAIL_BYTES = 4_000_000
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DIR_NAME = ".agent-dispatch"
SESSION_LABELS = {"busy": "进行中", "idle": "等新活中", "needs-you": "等你回答", "unknown": "状态未知"}
STATE_LABELS = {
    "queued": "排队",
    "working": "进行中",
    "needs-you": "等你回答",
    "attention": "待主控 AI 处理",
    "finished": "待主控 AI 汇总",
    "stale": "久无动静",
    "done": "完成",
    "failed": "失败",
    "stopped": "已停止",
    "running": "进行中",
}


class BoardError(Exception):
    """A usage error whose message says how to fix it."""


# ---------- locations ----------


def state_dir() -> str:
    if os.environ.get("AGENT_DISPATCH_STATE_DIR"):
        return os.environ["AGENT_DISPATCH_STATE_DIR"]
    if os.environ.get("XDG_STATE_HOME"):
        return os.path.join(os.environ["XDG_STATE_HOME"], "agent-dispatch")
    return os.path.expanduser("~/.local/state/agent-dispatch")


def git(cwd: str, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def ensure_exclude(toplevel: str) -> None:
    """Add /.agent-dispatch/ to $GIT_COMMON_DIR/info/exclude (never .gitignore)."""
    common = git(toplevel, "rev-parse", "--git-common-dir")
    if not common:
        return
    if not os.path.isabs(common):
        common = os.path.join(toplevel, common)
    path = os.path.join(common, "info", "exclude")
    line = f"/{DIR_NAME}/"
    existing = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            existing = f.read()
    if line in existing.splitlines():
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(line + "\n")


def base_dir(cwd: str) -> str:
    toplevel = git(cwd, "rev-parse", "--show-toplevel")
    if toplevel:
        ensure_exclude(toplevel)
        return os.path.join(toplevel, DIR_NAME)
    return state_dir()


def atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def now_iso(now: float | None = None) -> str:
    return dt.datetime.fromtimestamp(now if now is not None else time.time(), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        return None


# ---------- registry ----------


def registry_path() -> str:
    return os.path.join(state_dir(), "runs.json")


def load_registry() -> list[dict]:
    try:
        with open(registry_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_registry(rows: list[dict]) -> None:
    atomic_write(registry_path(), json.dumps(rows, ensure_ascii=False, indent=2) + "\n")


@contextlib.contextmanager
def file_lock(path: str):
    """An exclusive advisory lock held for one read-modify-write cycle."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+b") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        else:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(lock, fcntl.LOCK_UN)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def registry_lock():
    """Several Coordinators share one registry; serialize its read-modify-write."""
    return file_lock(registry_path() + ".lock")


def ledger_lock(run_dir: str):
    """CLI mutations of one Run serialize their read-modify-write cycles."""
    return file_lock(os.path.join(run_dir, ".board.lock"))


def board_lock(run_dir: str):
    """Serialize writes to <state>/boards/<run_id>.html across watch, ledger commands, close and reopen."""
    return file_lock(os.path.join(boards_dir(), f".{run_id_of(run_dir)}.lock"))


def register(run: dict, run_dir: str, old_dir: str | None = None) -> None:
    drop = {os.path.realpath(d) for d in (run_dir, old_dir) if d}
    with registry_lock():
        rows = [r for r in load_registry() if os.path.realpath(r.get("dir") or "") not in drop]
        rows.append({"id": run["id"], "dir": os.path.abspath(run_dir), "objective": run["objective"], "state": run["state"]})
        save_registry(rows)


# ---------- ledger ----------


def load_run(run_dir: str) -> dict:
    path = os.path.join(run_dir, LEDGER)
    try:
        with open(path, encoding="utf-8") as f:
            run = json.load(f)
            run["_dir"] = os.path.abspath(run_dir)  # relative event paths resolve against the ledger, not the cwd
            return run
    except OSError as exc:
        raise BoardError(f"no ledger at {path}; run `dispatch_board.py init --objective ...` first or pass --run <dir>") from exc
    except ValueError as exc:
        raise BoardError(f"ledger {path} is not valid JSON ({exc}); restore it from the last good copy or start a new Run") from exc


def base_of(run_dir: str) -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(run_dir)))


def boards_dir() -> str:
    return os.path.join(state_dir(), "boards")


def run_id_of(run_dir: str) -> str:
    return os.path.basename(os.path.abspath(run_dir))


def board_path(run_dir: str) -> str:
    """Outside every repository: an editor or agent that read it once is not sent a diff on each change."""
    return os.path.join(boards_dir(), run_id_of(run_dir) + ".html")


def legacy_board_path(run_dir: str) -> str:
    return os.path.join(base_of(run_dir), "boards", run_id_of(run_dir) + ".html")


def report_path(run_dir: str, lane_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", lane_id)
    if safe != lane_id:
        safe += "-" + hashlib.sha256(lane_id.encode()).hexdigest()[:8]
    return os.path.join(boards_dir(), f"{run_id_of(run_dir)}.{safe}.report.html")


def archive_of(run_dir: str) -> str:
    return os.path.join(base_of(run_dir), "archive", os.path.basename(os.path.abspath(run_dir)))


def stopped(run_dir: str) -> bool:
    return os.path.exists(os.path.join(run_dir, STOP))


def learn_sessions(run_dir: str, run: dict) -> None:
    """Collect stream ids while the caller holds the ledger lock."""
    run["_dir"] = os.path.abspath(run_dir)
    for lane in run["lanes"]:
        if not lane.get("session") and lane.get("output"):
            session = summarize_events(read_tail(resolve(run, lane["output"]))).get("session")
            if session:
                lane["session"] = session


def save_run(run_dir: str, run: dict, now: float | None = None, *, report: bool = False,
             sessions: dict | None = None, orca: dict | None = None, old_dir: str | None = None,
             learn: bool = True) -> None:
    """Caller holds the ledger lock: save, publish the board, then rebuild the index.

    Each file is atomic; this is not a cross-file transaction.
    """
    if learn:
        learn_sessions(run_dir, run)
    run["updated_at"] = now_iso(now)
    stored = {k: v for k, v in run.items() if k != "_dir"}
    atomic_write(os.path.join(run_dir, LEDGER), json.dumps(stored, ensure_ascii=False, indent=2) + "\n")
    if run.get("state") != "closed" and (report or not os.path.exists(board_path(run_dir))):
        view = derive(run, now=now, orca=orca, sessions=sessions)
        view["paused"] = stopped(run_dir)
        write_board(run_dir, view, now)
    register(run, run_dir, old_dir=old_dir)
    rebuild_index(now)


def resolve_run_dir(explicit: str | None, cwd: str) -> str:
    if explicit:
        return os.path.abspath(explicit)  # the registry is read from other directories
    env = os.environ.get("AGENT_DISPATCH_RUN")
    if env:
        return os.path.abspath(env)
    runs = os.path.join(base_dir(cwd), "runs")
    active = []
    if os.path.isdir(runs):
        for name in os.listdir(runs):
            path = os.path.join(runs, name)
            if os.path.exists(os.path.join(path, LEDGER)):
                active.append(path)
    if len(active) == 1:
        return active[0]
    if not active:
        raise BoardError(f"no active Run under {runs}; run `dispatch_board.py init --objective ...` first")
    raise BoardError(f"{len(active)} active Runs under {runs}; pass --run <dir> or set AGENT_DISPATCH_RUN")


def init_run(objective: str, cwd: str, run_id: str | None = None, orca_run: str | None = None, account: str | None = None, now: float | None = None) -> str:
    stamp = dt.datetime.fromtimestamp(now if now is not None else time.time()).strftime("%Y%m%d-%H%M%S")
    rid = run_id or f"{stamp}-{os.urandom(2).hex()}"
    if not RUN_ID_RE.match(rid):
        raise BoardError(f"Run id {rid!r} must be 1-64 letters, digits, '.', '_' or '-', starting with a letter or digit")
    base = base_dir(cwd)
    run_dir = os.path.join(base, "runs", rid)
    for taken in (run_dir, os.path.join(base, "archive", rid)):
        if os.path.exists(taken):
            raise BoardError(f"Run id {rid} is already used at {taken}; pick another --run-id")
    other = next((r["dir"] for r in load_registry() if r.get("id") == rid), None)
    if other:  # boards are named by Run id alone, so a second Run would overwrite the first one's page
        raise BoardError(f"Run id {rid} is already used at {other}; pick another --run-id")
    run = {
        "version": 1,
        "id": rid,
        "objective": objective,
        "state": "active",
        "created_at": now_iso(now),
        "orca_run": orca_run,
        "coordinator": account,
        "lanes": [],
        "waits": [],
        "asks": [],
        "grants": [],
    }
    with ledger_lock(run_dir):
        save_run(run_dir, run, now, report=True)
    return run_dir


def find(rows: list[dict], key: str, kind: str) -> dict:
    for row in rows:
        if row.get("id") == key:
            return row
    existing = ", ".join(
        f"{r.get('id')}({r.get('state')})" if r.get("state") else str(r.get("id"))
        for r in rows if r.get("id")
    )
    hint = f" (existing: {existing})" if existing else ""
    raise BoardError(f"no {kind} with id {key}{hint}; list them with `dispatch_board.py show`")


PATH_FIELDS = ("output", "log", "worktree")


def apply_fields(row: dict, fields: dict) -> None:
    for key, value in fields.items():
        if value is None:
            continue
        if key in PATH_FIELDS and value:
            value = os.path.abspath(os.path.expanduser(value))  # the viewer may run from another directory
        if key in ("after", "files", "owns") and isinstance(value, str):
            value = [v.strip() for v in value.split(",") if v.strip()]
        row[key] = value


def validate_round(value: object, lane_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise BoardError(f"Lane {lane_id}: round must be an integer between 1 and {MAX_ROUNDS}, got {value!r}")
    if value > MAX_ROUNDS:
        raise BoardError(f"round {value} of {lane_id} is past the {MAX_ROUNDS}-round budget (the first run plus "
                         f"{MAX_ROUNDS - 1} fix rounds), which means the spec was wrong: rewrite the spec and start a new Lane "
                         f"(`lane add --id {lane_id}-v2`), or take the task back into the Coordinator")
    return value


def add_lane(run: dict, fields: dict, now: float | None = None, run_dir: str | None = None, *,
             check_rules: bool = True, check_budget: bool = True) -> dict:
    if run_dir and stopped(run_dir):
        raise BoardError(f"{os.path.join(run_dir, STOP)} exists: the Run is stopping, so no new Lane may start; delete the file to resume")
    if not fields.get("id"):
        raise BoardError("a Lane needs a non-empty --id")
    if any(w["id"] == fields["id"] for w in run["waits"]):
        raise BoardError(f"{fields['id']} is already a Wait; Lane and Wait ids share one namespace so --after stays unambiguous")
    if any(lane["id"] == fields["id"] for lane in run["lanes"]):
        raise BoardError(f"Lane {fields['id']} exists; use `lane set --id {fields['id']}` to change it")
    state = fields.get("state") or "queued"
    if state not in LANE_STATES:
        raise BoardError(f"unknown Lane state {state}; use one of {', '.join(LANE_STATES)}")
    if fields.get("round") is not None:
        validate_round(fields["round"], fields["id"])
    if fields.get("kind") == "subagent" and not fields.get("parent"):
        raise BoardError("a Subagent needs --parent <lane id or 'coordinator'>")
    if fields.get("kind") != "subagent":
        if isinstance(run.get("budget_usd"), (int, float)) and fields.get("billing") not in BILLINGS:
            raise BoardError("this Run has a dollar budget, and it counts only API accounts: pass --billing api or "
                             "--billing subscription (the `kind` that `sideby quota <account> --json` reports)")
        if check_budget:
            check_start(run, fields, f"Lane {fields['id']}")
    lane = {"kind": "lane", "round": 1, "started_at": now_iso(now)}
    apply_fields(lane, fields)
    lane["state"] = state
    lane["updated_at"] = now_iso(now)
    if state not in ACTIVE_LANE_STATES:
        lane["ended_at"] = now_iso(now)
    if check_rules:
        check_lane_rules(run, lane)
    run["lanes"].append(lane)
    return lane


def _strip_dot_slash(path: str) -> str:
    path = path.strip()
    while path.startswith("./"):
        path = path[2:]
    return path.strip("/")


def _pattern_base(pattern: str) -> str:
    """The literal directory part of a path or glob: `packages/core/**` -> `packages/core`."""
    parts = []
    for part in _strip_dot_slash(pattern).split("/"):
        if any(ch in part for ch in "*?["):
            break
        parts.append(part)
    return "/".join(parts)


def _literal_prefix(pattern: str) -> str:
    """Everything before the first wildcard: `src/core/title*` -> `src/core/title`."""
    m = re.search(r"[*?\[]", pattern)
    return pattern[: m.start()] if m else pattern


def _looks_like_file(entry: str) -> bool:
    # The Lane's worktree may not exist yet. An explicit directory like pkg.js/
    # has an empty last segment. A leading dot alone can name a directory (.github).
    leaf = entry.strip().rsplit("/", 1)[-1]
    return bool(os.path.splitext(leaf)[1]) or leaf in {
        ".env", ".gitignore", "CHANGELOG", "COPYING", "Dockerfile", "LICENSE", "Makefile", "NOTICE", "README",
    }


def owns_overlap(a: str, b: str) -> bool:
    """Conservative: two ownership entries overlap when one could match a file the other also covers."""
    raw_a, raw_b = a, b
    a, b = _strip_dot_slash(a), _strip_dot_slash(b)
    if not a or not b:
        return False
    a_glob, b_glob = _pattern_base(a) != a, _pattern_base(b) != b
    if not a_glob and not b_glob:  # files or directories
        return owns_covers(a, b) or owns_covers(b, a)
    if a_glob and b_glob:
        # A file both match starts with both literal prefixes, so one prefix extends the other.
        pa, pb = _literal_prefix(a), _literal_prefix(b)
        return pa.startswith(pb) or pb.startswith(pa)
    glob, plain = (a, b) if a_glob else (b, a)
    # The plain entry is the file the glob matches, or a directory the glob reaches into.
    prefix = _literal_prefix(glob)
    if owns_covers(glob, plain) or prefix.startswith(plain + "/"):
        return True
    # `**` can reach any depth below its prefix, so a directory there may hold a match.
    if "**" in glob and plain.startswith(prefix):
        return True
    # Only infer a directory for a strict glob prefix like src/x in src/*/foo.ts.
    # A shallower file like src/main.ts matches src/* too, but has no children.
    parts = glob.split("/")
    depth = plain.count("/") + 1
    if depth >= len(parts) or _looks_like_file(raw_b if a_glob else raw_a):
        return False
    return owns_covers("/".join(parts[:depth]), plain)


def _glob_regex(pattern: str) -> re.Pattern:
    """Path glob: `**` crosses directories (`a/**/b` also matches `a/b`), `*` and `?` stay inside one segment."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "[" and (end := pattern.find("]", i + 2)) != -1:
            body = pattern[i + 1:end]
            out.append("[" + ("^" + body[1:] if body.startswith("!") else body) + "]")
            i = end + 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def owns_covers(entry: str, path: str) -> bool:
    """A path is inside an ownership entry when it equals it, sits under it as a directory, or matches it as a glob."""
    entry, path = _strip_dot_slash(entry), _strip_dot_slash(path)
    if not entry or not path:
        return False
    if _pattern_base(entry) != entry:
        return bool(_glob_regex(entry).match(path))
    return path == entry or path.startswith(entry + "/")


def lane_changed_files(worktree: str, base: str | None) -> list[str]:
    """Files the Lane changed: uncommitted edits and untracked files, plus commits since `base` when given."""
    if git(worktree, "rev-parse", "--is-inside-work-tree") != "true":
        raise BoardError(f"{worktree} is not a Git worktree; register the Lane's real path with `lane set --worktree <path>`")
    # -z keeps non-ASCII and special paths unquoted, so they compare against --owns as written.
    lists = [git(worktree, "diff", "-z", "--name-only", "--no-renames", "HEAD"),
             git(worktree, "ls-files", "-z", "--others", "--exclude-standard")]
    if base:
        committed = git(worktree, "diff", "-z", "--name-only", "--no-renames", f"{base}...HEAD")
        if committed is None:
            raise BoardError(f"git cannot compare {base}...HEAD in {worktree}; pass the branch or commit the Lane started from as --base")
        lists.append(committed)
    if lists[0] is None or lists[1] is None:
        raise BoardError(f"git could not list changes in {worktree}; run `git -C {worktree} status` to see why")
    return sorted({name for out in lists for name in out.split("\0") if name})


def check_owns(lane: dict, base: str | None) -> tuple[list[str], list[str]]:
    """Return (changed files, files outside the Lane's --owns)."""
    if not lane.get("owns"):
        raise BoardError(f"Lane {lane['id']} has no --owns list; add the spec's May edit list with `lane set --id {lane['id']} --owns <globs>`")
    if not lane.get("worktree"):
        raise BoardError(f"Lane {lane['id']} has no --worktree; add it with `lane set --id {lane['id']} --worktree <path>`")
    changed = lane_changed_files(os.path.expanduser(lane["worktree"]), base)
    outside = [path for path in changed if not any(owns_covers(entry, path) for entry in lane["owns"])]
    return changed, outside


def check_lane_rules(run: dict, lane: dict) -> None:
    """Hard limits the harness enforces instead of trusting the prompt (writable sets, self-review)."""
    if lane.get("role") == "write" and lane.get("owns") and lane.get("state") in ACTIVE_LANE_STATES:
        for other in run["lanes"]:
            if other["id"] == lane["id"] or other.get("role") != "write" or other.get("state") not in ACTIVE_LANE_STATES:
                continue
            for mine in lane["owns"]:
                clash = next((theirs for theirs in other.get("owns") or [] if owns_overlap(mine, theirs)), None)
                if clash:
                    raise BoardError(f"{lane['id']} may edit {mine}, which overlaps {other['id']}'s {clash}: parallel writers need "
                                     "disjoint files, so merge the two into one Lane, or land the shared part first and fan out after")
    target = lane.get("reviews")
    if lane.get("role") == "review" and target and lane.get("session"):
        writer = next((l for l in run["lanes"] if l["id"] == target), None)
        if writer and writer.get("session") == lane["session"]:
            raise BoardError(f"{lane['id']} would review {target} in the writer's own session {lane['session']}: "
                             "the writer never reviews its own diff; start a fresh session (another account or product) for the review")


BILLINGS = ("api", "subscription")


def is_api(lane: dict) -> bool:
    """A Lane with no --billing counts as API: a budget then errs toward stopping, never toward overspending."""
    return lane.get("billing") != "subscription"


def account_quota(account: str | None) -> dict | None:
    """The fullest unnamed quota window of a subscription account, from `sideby quota --json`; None when unknown.

    Windows with a `name` (one model's own weekly limit) apply to that model only and are skipped.
    """
    if not account or not shutil.which("sideby"):
        return None
    try:
        out = subprocess.run(["sideby", "quota", account, "--json"], capture_output=True, text=True, timeout=20)
        data = json.loads(out.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    for acc in as_dict(data).get("accounts") or []:
        acc = as_dict(acc)
        if acc.get("kind") not in (None, "subscription"):
            continue
        windows = [w for w in as_dict(acc.get("quota")).get("windows") or []
                   if isinstance(w, dict) and not w.get("name") and isinstance(w.get("usedPercent"), (int, float))]
        if windows:
            w = max(windows, key=lambda w: w["usedPercent"])
            return {"account": acc.get("ref") or account, "used": w["usedPercent"], "window": w.get("label") or "?",
                    "resets_at": w.get("resetsAt")}
    return None


def check_start(run: dict, fields: dict, what: str, lane: dict | None = None) -> None:
    """Gate a new Lane or fix round before it starts; work already running is never stopped here.

    API Lanes stop at the dollar budget (real money, so the user decides). Subscription Lanes ignore dollars
    (their figure is token cost at list price, not money charged) and stop at the account's quota window,
    so a Lane never starts on an account that would hit its limit half way.
    """
    merged = {**(lane or {}), **fields}
    if not is_api(merged):
        if lane is not None and fields.get("account") in (None, lane.get("account")):
            return  # a fix round on the same account: finishing beats switching half way
        quota = account_quota(merged.get("account"))
        limit = run.get("quota_stop_percent", QUOTA_STOP_PERCENT)
        if quota and quota["used"] >= limit:
            resets = parse_iso(re.sub(r"\.\d+Z$", "Z", str(quota.get("resets_at") or "")))  # sideby sends milliseconds
            when = f", which resets at {local_time(resets)[:5]}" if resets else ""
            raise BoardError(f"{quota['account']} has used {quota['used']:g}% of its {quota['window']} quota window{when}, "
                             f"past the {limit:g}% line, so {what} may not start there: start it on the subscription account "
                             "with the most quota left among those the probe lists (with a non-empty `allow`, compare the "
                             "allowed accounts with `sideby quota <ref> --json` and start with `sideby run <ref> --`; only "
                             "when `allow` is empty, `sideby next <family> --dry-run --json` names it), or wait for the "
                             "reset; running Lanes are not stopped")
        return
    budget = run.get("budget_usd")
    if isinstance(budget, (int, float)):
        spent = run_spend(run, api_only=True)
        if spent >= budget:
            raise BoardError(f"the Run has spent ${spent:.2f} of real API money against its ${budget:.2f} budget, so {what} "
                             "may not start on an API account; finished and running work is kept. Start it on a subscription "
                             "account instead (`--billing subscription --account <account>`), or ask the user (an Ask with "
                             "the spend so far) before raising it with `run set --budget-usd <dollars>`")


def run_spend(run: dict, api_only: bool = False) -> float:
    """Known dollars across every Lane and archived round; unknown costs count as nothing, never as zero spend proof.

    api_only: only Lanes billed per call. A subscription Lane's figure is token cost at list price, not money charged.
    """
    total = 0.0
    for lane in run["lanes"]:
        info = summarize_events(read_tail(resolve(run, lane.get("output")))) if lane.get("output") else {}
        session = info.get("session") or lane.get("session")
        total += lane_cost(lane, lane.get("cost"), info.get("cost"), session, "api" if api_only else None) or 0.0
    return total


def set_lane(run: dict, key: str, fields: dict, now: float | None = None, *,
             check_rules: bool = True, check_budget: bool = True) -> dict:
    lane = find(run["lanes"], key, "Lane")
    if fields.get("state") and fields["state"] not in LANE_STATES:
        raise BoardError(f"unknown Lane state {fields['state']}; use one of {', '.join(LANE_STATES)}")
    current = int(lane.get("round") or 1) if str(lane.get("round") or 1).isdigit() else 1
    if fields.get("round") is not None:
        validate_round(fields["round"], lane["id"])
    if fields.get("round") is not None and fields["round"] > current:
        if check_budget:
            check_start(run, fields, f"round {fields['round']} of {lane['id']}", lane)
        archive_round(run, lane, current, fields, now)
    if fields.get("round") is not None and fields.get("note") is not None:
        lane.setdefault("history", []).append({"round": fields["round"], "note": fields["note"], "at": now_iso(now)})
    previous_state = lane["state"]
    candidate = dict(lane)
    apply_fields(candidate, fields)
    if check_rules:
        check_lane_rules(run, candidate)
    apply_fields(lane, fields)
    if lane["state"] not in ACTIVE_LANE_STATES:
        lane.setdefault("ended_at", lane.get("updated_at") if previous_state not in ACTIVE_LANE_STATES else now_iso(now))
    elif previous_state not in ACTIVE_LANE_STATES:
        lane.pop("ended_at", None)
    lane["updated_at"] = now_iso(now)
    return lane


def archive_round(run: dict, lane: dict, current: int, fields: dict, now: float | None = None) -> None:
    """A new round starts clean: the old round's result moves into history, so the Board never shows it as current.

    A resumed Worker writes a new stream; reusing the ended one keeps the Lane reading "做完了" with the old result.
    """
    if lane.get("output") and not lane.get("dispatch"):
        new = fields.get("output")
        if not new or os.path.abspath(os.path.expanduser(new)) == os.path.abspath(resolve(run, lane["output"]) or ""):
            raise BoardError(f"round {fields['round']} of {lane['id']} needs a new --output (e.g. {lane['id']}{fields['round']}.jsonl): "
                             f"the round-{current} stream has ended, so reusing it keeps showing the old result")
    info = summarize_events(read_tail(resolve(run, lane.get("output")))) if lane.get("output") else {}
    entry = {"round": current, "archived": True, "at": now_iso(now), "output": lane.get("output"),
             "session": info.get("session") or lane.get("session"), "tokens": info.get("tokens"),
             "billing": lane.get("billing")}  # each round keeps its own billing: a later switch must not reclassify it
    if isinstance(info.get("cost"), (int, float)):
        entry["cost"], entry["cost_source"] = info["cost"], "stream"
    else:
        entry["cost"], entry["cost_source"] = lane.get("cost"), "manual"
    for key in ("summary", "result"):
        if lane.get(key) is not None:
            entry[key] = lane[key]
    first = first_sentence(lane_summary(run, lane))
    entry["note"] = f"第 {current} 轮结果：{first}" if first else f"第 {current} 轮结束"
    lane.setdefault("history", []).append(entry)
    for key in ("summary", "result", "cost", "ended_at", "session"):  # the next stream reports its own session
        lane.pop(key, None)
    if fields.get("state") is None:
        fields["state"] = "working"


def prior_rounds(lane: dict, session: str | None) -> tuple[float, dict]:
    """Cost and tokens of archived rounds. A Claude resume reports a cumulative cost, so a round on the
    current session is already counted in the current stream; use `lane_cost` to combine the two."""
    cost, tokens = 0.0, {"input": 0, "output": 0}
    for row in lane.get("history", []):
        if not row.get("archived"):
            continue
        if isinstance(row.get("cost"), (int, float)) and not (session and row.get("session") == session):
            cost += row["cost"]
        for key in tokens:
            tokens[key] += int(as_dict(row.get("tokens")).get(key) or 0)
    return cost, tokens


def lane_cost(lane: dict, manual, stream_cost, session: str | None, billing: str | None = None) -> float | None:
    """Known dollars of one Lane across all rounds, or None when nothing is known.

    billing ("api" or "subscription"): count only rounds billed that way, each by the billing it ran under.

    A Claude stream reports `total_cost_usd` cumulatively per session (a resume keeps counting), so stream
    figures count once per session, as the largest one seen. Figures entered with `--cost` (Codex, Grok,
    or any round without a stream cost) are per round and add up. A round's own stream figure wins over a
    `--cost` entered for the same round, so a hand-entered copy of the stream total is not counted twice.
    """
    seen: dict[str, float] = {}  # the largest cumulative figure seen so far per session
    total, known = 0.0, False

    def counted(kind: str | None) -> bool:
        return billing is None or ("subscription" if kind == "subscription" else "api") == billing

    def add(cost, sess, source, kind):
        """Rounds are walked in order; a stream round adds only what its session spent beyond the figure
        seen before, so a session resumed under another billing is not counted twice in either bucket."""
        nonlocal total, known
        if not isinstance(cost, (int, float)):
            return
        if source == "stream" and sess:
            before = seen.get(sess, 0.0)
            seen[sess] = max(before, cost)
            cost = seen[sess] - before
        if counted(kind):
            known = True
            total += cost

    for row in lane.get("history", []):
        if row.get("archived"):
            add(row.get("cost"), row.get("session"),
                row.get("cost_source") or ("stream" if row.get("session") else "manual"), row.get("billing"))
    if isinstance(stream_cost, (int, float)):
        add(stream_cost, session, "stream", lane.get("billing"))
    else:
        add(manual, None, "manual", lane.get("billing"))
    return total if known else None


def add_wait(run: dict, fields: dict, now: float | None = None) -> dict:
    if not fields.get("id"):
        raise BoardError("a Wait needs a non-empty --id")
    if any(lane["id"] == fields["id"] for lane in run["lanes"]):
        raise BoardError(f"{fields['id']} is already a Lane; Lane and Wait ids share one namespace so --after stays unambiguous")
    if any(w["id"] == fields["id"] for w in run["waits"]):
        raise BoardError(f"Wait {fields['id']} exists; use `wait set --id {fields['id']}`")
    wait = {"state": "running", "started_at": now_iso(now)}
    apply_fields(wait, fields)
    wait["updated_at"] = now_iso(now)
    run["waits"].append(wait)
    return wait


def set_wait(run: dict, key: str, fields: dict, now: float | None = None) -> dict:
    wait = find(run["waits"], key, "Wait")
    if fields.get("state") and fields["state"] not in WAIT_STATES:
        raise BoardError(f"unknown Wait state {fields['state']}; use one of {', '.join(WAIT_STATES)}")
    apply_fields(wait, fields)
    wait["updated_at"] = now_iso(now)
    return wait


def add_ask(run: dict, fields: dict, now: float | None = None) -> dict:
    missing = [k for k in ("question", "recommend", "evidence", "blocks") if not fields.get(k)]
    if fields.get("outward"):
        missing += [k for k in ("recipient", "channel", "draft") if not fields.get(k)]
    if missing:
        flags = " ".join(f"--{k}" for k in missing)
        raise BoardError(f"an Ask needs {flags}: the user must see the recommendation, the evidence, what it blocks, and for outward actions the recipient, channel and full draft")
    if any(a["id"] == fields["id"] for a in run["asks"]):
        raise BoardError(f"Ask {fields['id']} exists; answer it with `ask answer --id {fields['id']}`")
    ask = {"state": "open", "asked_at": now_iso(now)}
    apply_fields(ask, fields)
    run["asks"].append(ask)
    return ask


def answer_ask(run: dict, key: str, answer: str, now: float | None = None) -> dict:
    ask = find(run["asks"], key, "Ask")
    ask.update({"state": "answered", "answer": answer, "answered_at": now_iso(now)})
    return ask


def add_grant(run: dict, scope: str, words: str, outward: bool, now: float | None = None) -> dict:
    if not scope or not words:
        raise BoardError("a Standing Grant needs --scope (exactly what it covers) and --words (the user's own words)")
    grant = {
        "id": f"G{len(run['grants']) + 1}",
        "scope": scope,
        "words": words,
        "outward": outward,
        "lasts": "this Run" if outward else "until the user withdraws it",
        "at": now_iso(now),
    }
    run["grants"].append(grant)
    return grant


def rewrite_run_paths(run: dict, old_dir: str, new_dir: str) -> None:
    """Rewrite local file paths stored in the ledger when moving a Run between runs/ and archive/."""
    olds = {os.path.abspath(old_dir) + os.sep, os.path.realpath(old_dir) + os.sep}  # /tmp and /private/tmp are one place
    for row in run["lanes"] + run["waits"] + run.get("artifacts", []) + [h for l in run["lanes"] for h in l.get("history", [])]:
        for key in (*PATH_FIELDS, "path"):  # local files move with the Run
            value = row.get(key)
            if not isinstance(value, str):
                continue
            for old in olds:
                for form in (value, os.path.realpath(value)):
                    if form.startswith(old):
                        row[key] = os.path.join(new_dir, form[len(old):])
                        break
                else:
                    continue
                break


def close_run(run_dir: str, run: dict, now: float | None = None) -> str:
    archive = archive_of(run_dir)
    if os.path.exists(archive):
        raise BoardError(f"{archive} already exists; move it away before closing this Run")
    learn_sessions(run_dir, run)
    run["state"] = "closed"
    rewrite_run_paths(run, run_dir, archive)
    save_run(run_dir, run, now)
    with board_lock(run_dir):
        os.makedirs(os.path.dirname(archive), exist_ok=True)
        shutil.move(run_dir, archive)
        register(run, archive, old_dir=run_dir)
        write_closed_board(archive, now, _locked=True)
    return archive


def _is_recoverable_run_dir(path: str) -> bool:
    if not os.path.isdir(path) or not os.path.exists(os.path.join(path, LEDGER)):
        return False
    try:
        run = load_run(path)
    except BoardError:
        return False
    if run.get("state") == "closed":
        return True
    rid = run.get("id")
    return any(r.get("id") == rid and r.get("state") == "closed" for r in load_registry())


def _is_closed_ledger_dir(path: str) -> bool:
    return _is_recoverable_run_dir(path)


def resolve_archive_dir(explicit: str | None, run_id: str | None, cwd: str) -> str:
    target_id = run_id
    if explicit:
        abs_explicit = os.path.abspath(explicit)
        if os.path.isdir(abs_explicit):
            return abs_explicit
        if os.path.basename(os.path.dirname(abs_explicit)) == "archive":
            sibling = os.path.join(base_of(abs_explicit), "runs", run_id_of(abs_explicit))
            if _is_closed_ledger_dir(sibling):
                return sibling
        if os.sep not in explicit and "/" not in explicit and not target_id:
            target_id = explicit
        else:
            raise BoardError(f"archive directory does not exist: {abs_explicit}")
    if not target_id:
        env = os.environ.get("AGENT_DISPATCH_RUN")
        if env:
            abs_env = os.path.abspath(env)
            if os.path.isdir(abs_env):
                return abs_env
            if os.path.basename(os.path.dirname(abs_env)) == "archive":
                sibling = os.path.join(base_of(abs_env), "runs", run_id_of(abs_env))
                if _is_closed_ledger_dir(sibling):
                    return sibling
            raise BoardError(f"archive directory does not exist: {abs_env}")
        raise BoardError("reopen requires --run <archive_dir_or_run_id> or --id <run_id>")
    for row in load_registry():
        if row.get("id") == target_id and row.get("dir"):
            row_dir = os.path.abspath(row["dir"])
            if os.path.isdir(row_dir):
                return row_dir
            if os.path.basename(os.path.dirname(row_dir)) == "archive":
                sibling = os.path.join(base_of(row_dir), "runs", run_id_of(row_dir))
                if _is_closed_ledger_dir(sibling):
                    return sibling
    for root in (base_dir(cwd), state_dir()):
        candidate = os.path.join(root, "archive", target_id)
        if os.path.isdir(candidate):
            return os.path.abspath(candidate)
        residual = os.path.join(root, "runs", target_id)
        if _is_closed_ledger_dir(residual):
            return os.path.abspath(residual)
    raise BoardError(f"no archived Run found for id {target_id}")


def reopen_run(target_dir: str, now: float | None = None, *,
               sessions: dict | None = None, orca: dict | None = None) -> str:
    target_dir = os.path.abspath(target_dir)
    os.makedirs(boards_dir(), exist_ok=True)
    reopen_lock = os.path.join(boards_dir(), f".{run_id_of(target_dir)}.reopen.lock")
    with file_lock(reopen_lock):
        if not os.path.isdir(target_dir):
            raise BoardError(f"archive directory does not exist: {target_dir}")
        run = load_run(target_dir)
        parent_name = os.path.basename(os.path.dirname(target_dir))
        rid = run.get("id")
        reg_closed = any(r.get("id") == rid and r.get("state") == "closed" for r in load_registry())
        if run.get("state") != "closed" and not (parent_name == "runs" and reg_closed):
            raise BoardError(f"Run {rid} is not closed (state={run.get('state')}); only closed Runs can be reopened")
        if parent_name == "archive":
            archive_dir = target_dir
            active_dir = os.path.join(base_of(archive_dir), "runs", run_id_of(archive_dir))
            if os.path.exists(active_dir):
                raise BoardError(f"active Run directory already exists: {active_dir}")
            need_move = True
        elif parent_name == "runs":
            active_dir = target_dir
            archive_dir = archive_of(active_dir)
            if os.path.exists(archive_dir):
                raise BoardError(f"both {active_dir} and {archive_dir} exist; resolve the conflict before reopening")
            need_move = False
        else:
            raise BoardError(f"{target_dir} is not under an archive/ or runs/ directory")
        orig_run = copy.deepcopy(run)
        with open(os.path.join(target_dir, LEDGER), "rb") as f:
            orig_ledger_bytes = f.read()
        rewrite_run_paths(run, archive_dir, active_dir)
        run["state"] = "active"
        moved = False
        if need_move:
            os.makedirs(os.path.dirname(active_dir), exist_ok=True)
            shutil.move(archive_dir, active_dir)
            moved = True
        try:
            save_run(active_dir, run, now, report=True, sessions=sessions, orca=orca, old_dir=archive_dir)
        except Exception:
            restored = False
            if os.path.isdir(active_dir):
                try:
                    tmp = f"{os.path.join(active_dir, LEDGER)}.rollback-{os.getpid()}"
                    with open(tmp, "wb") as f:
                        f.write(orig_ledger_bytes)
                    os.replace(tmp, os.path.join(active_dir, LEDGER))
                    restored = True
                except OSError:
                    restored = False
            if restored and moved and os.path.exists(active_dir) and not os.path.exists(archive_dir):
                with contextlib.suppress(OSError):
                    shutil.move(active_dir, archive_dir)
            if os.path.isdir(archive_dir):
                with contextlib.suppress(OSError, BoardError):
                    register(orig_run, archive_dir, old_dir=active_dir)
                with contextlib.suppress(OSError, BoardError):
                    write_closed_board(archive_dir, now)
            raise
        return active_dir


def write_closed_board(archive: str, now: float | None = None, *, _locked: bool = False) -> None:
    """Closing is a milestone: the final report stays at the Board path."""
    view = derive(load_run(archive))
    view["archive"] = archive
    write_board(archive, view, now, _locked=_locked)


# ---------- session index ----------


def index_path() -> str:
    return os.path.join(state_dir(), "session-index.json")


def file_url(path: str, fragment: str = "") -> str:
    return "file://" + quote(os.path.abspath(path)) + (f"#{quote(fragment, safe='-')}" if fragment else "")


def index_entries() -> dict:
    """session id -> {entries: [...]} for every active Run on this machine; a session may serve several."""
    sessions: dict[str, dict] = {}

    def add(session: object, entry: dict) -> None:
        if isinstance(session, str) and session:
            sessions.setdefault(session, {"entries": []})["entries"].append(entry)

    for row in load_registry():
        run_dir = row.get("dir") or ""
        if row.get("state") != "active" or not os.path.exists(os.path.join(run_dir, LEDGER)):
            continue
        try:
            run = load_run(run_dir)
        except BoardError:
            continue
        if run.get("state") != "active":
            continue
        board = board_path(run_dir)
        common = {"run": run["id"], "runTitle": run.get("objective") or "", "board": board}
        add(run.get("coordinator_session"), {**common, "lane": None, "laneTitle": None, "role": "coordinator", "url": file_url(board)})
        for lane in run["lanes"]:
            add(lane.get("session"), {**common, "lane": lane["id"], "laneTitle": str(lane.get("title") or lane["id"]),
                                      "role": lane.get("role") or ("subagent" if lane.get("kind") == "subagent" else "worker"),
                                      "url": file_url(board, "lane-" + lane["id"])})
    return sessions


def rebuild_index(now: float | None = None) -> bool:
    """Rewrite <state>/session-index.json from all active ledgers; the revision rises only when the content changes."""
    with file_lock(os.path.join(state_dir(), "index.lock")):
        sessions = index_entries()
        try:
            with open(index_path(), encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = {}
        old = old if isinstance(old, dict) else {}
        if old.get("schemaVersion") == 1 and old.get("sessions") == sessions:
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(state_dir(), "sessions.json"))
            return False
        revision = old.get("revision") if isinstance(old.get("revision"), int) else 0
        index = {"schemaVersion": 1, "revision": revision + 1, "generatedAt": now_iso(now), "sessions": sessions}
        atomic_write(index_path(), json.dumps(index, ensure_ascii=False, indent=2) + "\n")
        with contextlib.suppress(FileNotFoundError):
            os.remove(os.path.join(state_dir(), "sessions.json"))
        return True


# ---------- board files ----------

MOVED_MARK = '<meta name="agent-dispatch-moved"'
FINGERPRINT_RE = re.compile(r'<meta name="board-fingerprint" content="([0-9a-f]+)">')
CHANGED_CLOCK = "__BOARD_CHANGED_CLOCK__"  # replaced after fingerprinting: the time is not content


def moved_stub(new_path: str) -> str:
    url = html.escape("file://" + quote(os.path.abspath(new_path)), quote=True)
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'{MOVED_MARK} content="1"><meta http-equiv="refresh" content="0; url={url}">'
            '<title>看板已搬家</title></head><body style="font:15px/1.6 -apple-system,sans-serif;margin:40px">'
            f'<p>看板已搬到仓库外，避免打扰正在工作的 AI。<a href="{url}">打开新看板</a></p></body></html>\n')


def migrate_legacy_board(run_dir: str) -> None:
    """An old Board inside the repository becomes a static pointer once, and is never rewritten."""
    legacy = legacy_board_path(run_dir)
    if os.path.realpath(os.path.dirname(legacy)) == os.path.realpath(boards_dir()) or not os.path.isfile(legacy):
        return
    try:
        with open(legacy, encoding="utf-8", errors="replace") as f:
            if MOVED_MARK in f.read(4096):
                return
    except OSError:
        return
    atomic_write(legacy, moved_stub(board_path(run_dir)))


def stored_fingerprint(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            match = FINGERPRINT_RE.search(f.read(4096))
    except OSError:
        return None
    return match.group(1) if match else None


def content_fingerprint(markup: str) -> str:
    return hashlib.sha256(markup.encode("utf-8")).hexdigest()[:20]


def write_if_changed(path: str, page: str, now: float | None = None) -> bool:
    """Write `page` (carrying the CHANGED_* placeholders) only when its content differs from the file."""
    fingerprint = content_fingerprint(page)
    if stored_fingerprint(path) == fingerprint:
        return False
    moment = now if now is not None else time.time()
    page = page.replace(CHANGED_CLOCK, dt.datetime.fromtimestamp(moment).strftime("%m-%d %H:%M"))
    page = page.replace("<head>", f'<head><meta name="board-fingerprint" content="{fingerprint}">', 1)
    atomic_write(path, page)
    return True


LEFTOVERS = ("{boards}/{run_id}.alive.js", "{run_dir}/serve.json")  # from the retired live Board


def remove_leftovers(run_dir: str) -> None:
    for pattern in LEFTOVERS:
        path = pattern.format(boards=boards_dir(), run_id=run_id_of(run_dir), run_dir=os.path.abspath(run_dir))
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)


def write_board(run_dir: str, view: dict, now: float | None = None, *, _locked: bool = False) -> str:
    from board_render import render_report_page
    def _write() -> str:
        path = board_path(run_dir)
        migrate_legacy_board(run_dir)
        remove_leftovers(run_dir)
        reports = {}
        for lane in view["lanes"]:
            if has_full_report(view["run"], lane):
                target = report_path(run_dir, lane["id"])
                write_if_changed(target, render_report_page(view["run"], lane, back=os.path.basename(path)), now)
                reports[lane["id"]] = os.path.basename(target)
        write_if_changed(path, render_html(view, board_file=path, reports=reports), now)
        return path

    if _locked:
        return _write()
    with board_lock(run_dir):
        return _write()


# ---------- event streams ----------


def raw_line_before(f, end: int, limit: int = 64_000_000) -> tuple[int, bytes]:
    """The line ending at byte `end` (trailing newlines skipped), read backwards in full up to limit."""
    while end > 0:
        f.seek(end - 1)
        if f.read(1) not in (b"\n", b"\r"):
            break
        end -= 1
    start, chunk = end, 65536
    while start > 0 and end - start < limit:
        step = min(chunk, start)
        f.seek(start - step)
        cut = f.read(step).rfind(b"\n")
        if cut >= 0:
            start = start - step + cut + 1
            break
        start -= step
    f.seek(start)
    return start, f.read(end - start)


def last_event_line(f, size: int, max_lines: int = 50) -> bytes:
    """The last line that parses as a JSON object, skipping trailing blanks and diagnostics."""
    end = size
    for _ in range(max_lines):
        if end <= 0:
            break
        start, line = raw_line_before(f, end)
        try:
            if isinstance(json.loads(line.decode("utf-8", errors="replace")), dict):
                return line
        except ValueError:
            pass
        end = start
    return b""


_TAILS: dict[tuple, list[dict]] = {}


def read_tail(path: str, max_bytes: int = TAIL_BYTES) -> list[dict]:
    """Parsed events at the end of a stream; one command reads each stream several times, so unchanged files are cached."""
    try:
        stat = os.stat(path)
    except (OSError, TypeError, ValueError):
        return []
    key = (os.path.abspath(path), stat.st_size, stat.st_mtime_ns, max_bytes)
    if key not in _TAILS:
        if len(_TAILS) > 64:
            _TAILS.clear()
        _TAILS[key] = _read_tail(path, max_bytes)
    return _TAILS[key]


def _read_tail(path: str, max_bytes: int = TAIL_BYTES) -> list[dict]:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            raw = f.read()
            if size > max_bytes:
                raw = raw[raw.find(b"\n") + 1:] if b"\n" in raw else b""  # drop the cut first line
                last = last_event_line(f, size)
                if last and last.strip() not in raw:
                    raw = raw + b"\n" + last
    except OSError:
        return []
    data = raw.decode("utf-8", errors="replace")
    events = []
    for line in data.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            events.append(ev)
    return events


def short(text: object, limit: int = 60) -> str:
    """First meaningful line as plain text: Markdown tables, bullets and emphasis are dropped."""
    lines = [l.strip() for l in str(text or "").splitlines()]
    line = next((l for l in lines if l and not l.startswith("|") and set(l) - set("-|: ")), "")
    value = " ".join(line.replace("**", "").replace("`", "").lstrip("#>-* ").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def last_line(path: str | None, max_bytes: int = 8192) -> str | None:
    if not path:
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - max_bytes))
            lines = [l.strip() for l in f.read().decode("utf-8", errors="replace").splitlines() if l.strip()]
    except OSError:
        return None
    return short(lines[-1], 80) if lines else None


def short_path(path: str, limit: int = 50) -> str:
    """At most `limit` characters, always ending with the whole file name; the parent is cut from the left."""
    path = str(path).rstrip("/")
    if len(path) <= limit:
        return path
    parent, _, name = path.rpartition("/")
    if len(name) + 1 >= limit:
        return "…" + name[-(limit - 1):]
    room = limit - len(name) - 2  # "…" and "/"
    return "…" + parent[-room:] + "/" + name if room > 0 else "…/" + name


def tail_path(path: str | None) -> str:
    if not path:
        return "-"
    parts = path.rstrip("/").split("/")
    return path if len(parts) <= 3 else "…/" + "/".join(parts[-2:])


def local_time(now: float | None = None) -> str:
    return dt.datetime.fromtimestamp(now if now is not None else time.time()).strftime("%H:%M:%S")


def as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


OUTCOME_LINE = re.compile(r"\s*\**OUTCOME\**:\**\s*\**(\w+)\**[^\n]*(?:\n|$)", re.I)


def said(text: object) -> str:
    """What a Worker said, without the report's machine line `OUTCOME: ...`."""
    text = str(text or "")
    match = OUTCOME_LINE.match(text)
    rest = text[match.end():].strip() if match else text
    return f"AI 说：{short(rest, 50)}" if rest else "AI 交回了结果"


def summarize_events(events: list[dict]) -> dict:
    """Return {activity, ended, failed, subagents, cost} from any supported stream.

    A later event that shows new work (a resumed session appending to the same file)
    clears an earlier end, so a resumed Lane is not reported as finished.
    """
    info = {"activity": None, "ended": False, "failed": False, "subagents": [], "cost": None, "tokens": None, "context": None}
    grok_text: list[str] = []

    def working(activity: str) -> None:
        info["activity"] = activity
        info["ended"] = False
        info["failed"] = False

    for ev in events:
        etype = ev.get("type")
        # Claude stream-json
        if etype == "assistant":
            usage = as_dict(as_dict(ev.get("message")).get("usage"))
            context = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            if context:  # what the model re-reads on this turn: the session's current context size
                info["context"] = context
            content = as_dict(ev.get("message")).get("content")
            for part in content if isinstance(content, list) else []:
                part = as_dict(part)
                if part.get("type") == "tool_use":
                    name = str(part.get("name") or "tool")
                    inp = as_dict(part.get("input"))
                    if name in ("Task", "Agent"):
                        info["subagents"].append(str(inp.get("subagent_type") or "subagent"))
                    path = inp.get("file_path")
                    text = inp.get("description") or inp.get("command")
                    if text or not path:
                        detail = short(text or inp.get("pattern") or "", 50)
                    else:
                        detail = short_path(path)  # not passed through short(): its tail cut would drop the file name
                    working(f"{name}: {detail}" if detail else name)
                elif part.get("type") == "text" and part.get("text"):
                    working(said(part["text"]))
        elif etype == "result" and ("subtype" in ev or "is_error" in ev or "session_id" in ev):
            info["ended"] = True
            if isinstance(ev.get("session_id"), str):
                info["session"] = ev["session_id"]
            info["failed"] = bool(ev.get("is_error")) or ev.get("subtype") not in (None, "success")
            cost = ev.get("total_cost_usd")
            info["cost"] = cost if isinstance(cost, (int, float)) else None
        elif etype == "system" and isinstance(ev.get("session_id"), str):
            info["session"] = ev["session_id"]  # the init event: known while the Worker still runs
        # Codex exec --json (item.type; pre-0.44 used item_type and assistant_message)
        elif etype in ("item.started", "item.completed", "item.updated"):
            item = as_dict(ev.get("item"))
            itype = item.get("type") or item.get("item_type")
            if itype == "command_execution":
                working(f"运行了命令：{short(item.get('command'), 50)}")
            elif itype in ("agent_message", "assistant_message"):
                working(said(item.get("text")))
            elif itype == "file_change":
                changes = item.get("changes") if isinstance(item.get("changes"), list) else []
                paths = [str(as_dict(c).get("path")) for c in changes if as_dict(c).get("path")]
                working(f"修改了文件：{short(', '.join(paths), 50)}")
            elif itype in ("mcp_tool_call", "web_search"):
                working(f"{itype}: {short(item.get('tool') or item.get('query'), 50)}")
            elif itype in ("collab_tool_call", "subagent"):
                info["subagents"].append(str(item.get("agent") or "subagent"))
            # an item of type "error" is a warning (e.g. unstable-feature notice), not a failed run
        elif etype in ("turn.started", "thread.started"):
            if etype == "thread.started" and isinstance(ev.get("thread_id"), str):
                info["session"] = ev["thread_id"]  # what `codex exec resume` needs; no grepping the stream
            info["ended"] = False
            info["failed"] = False
        elif etype == "turn.completed":
            info["ended"] = True
            usage = as_dict(ev.get("usage"))
            if usage:  # Codex reports tokens, not dollars
                tokens = info["tokens"] or {"input": 0, "output": 0}
                tokens["input"] += int(usage.get("input_tokens") or 0)
                tokens["output"] += int(usage.get("output_tokens") or 0)
                info["tokens"] = tokens
        elif etype == "turn.failed":
            info["ended"] = True
            info["failed"] = True
        # Grok streaming-json (ACP session updates)
        elif etype == "tool_call":
            name = str(ev.get("toolName") or ev.get("title") or "tool")
            raw = as_dict(ev.get("rawInput"))
            if name == "spawn_subagent":
                info["subagents"].append(str(raw.get("agent") or "subagent"))
            detail = raw.get("command") or raw.get("path") or raw.get("pattern") or ""
            working(f"{name}: {short(detail, 50)}" if detail else name)
            grok_text = []
        elif etype == "text" and isinstance(ev.get("data"), str):
            if sum(map(len, grok_text)) < 2000:  # the card needs one line; joining a whole long answer per delta is quadratic
                grok_text.append(ev["data"])
                working(said("".join(grok_text)))
        elif etype == "end":
            info["ended"] = True
            info["failed"] = ev.get("stopReason") not in (None, "end_turn")
            grok_text = []
    return info


# ---------- Orca ----------


def orca_workers(orca_run: str | None) -> dict[str, dict]:
    if not orca_run or not shutil.which("orca"):
        return {}
    try:
        out = subprocess.run(
            ["orca", "orchestration", "worker-list", "--run", orca_run, "--json"],
            capture_output=True, text=True, timeout=15,
        )
        data = json.loads(out.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    rows = {}
    for worker in (data.get("result") or {}).get("workers") or []:
        proj = worker.get("projection") or {}
        observed = as_dict(proj.get("evidence")).get("lastObservedAt") or as_dict(proj.get("liveness")).get("observedAt")
        rows[worker.get("dispatchId")] = {
            "liveness": as_dict(proj.get("liveness")).get("verdict"),
            "activity": as_dict(proj.get("stage")).get("activity"),
            "outcome": proj.get("outcome"),
            "observed_at": observed / 1000 if isinstance(observed, (int, float)) else None,
        }
    return rows


# ---------- derived view ----------


def age(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h{(seconds % 3600) // 60:02d}m"


def order_lanes(lanes: list[dict]) -> list[dict]:
    """Each Lane followed by its Subagents; the Coordinator's own Subagents last."""
    ids = {l["id"] for l in lanes if l.get("kind") != "subagent"}
    children: dict[str, list[dict]] = {}
    for lane in lanes:
        if lane.get("kind") == "subagent":
            children.setdefault(lane.get("parent") if lane.get("parent") in ids else "coordinator", []).append(lane)
    ordered = []
    for lane in lanes:
        if lane.get("kind") != "subagent":
            ordered.append(lane)
            ordered.extend(children.get(lane["id"], []))
    return ordered + children.get("coordinator", [])


def plain_age(seconds: float | None) -> str:
    minutes = max(0, int(seconds or 0)) // 60
    if not minutes:
        return "不到 1 分钟"
    return f"{minutes // 60} 小时 {minutes % 60} 分钟" if minutes >= 60 else f"{minutes} 分钟"


def resolve(run: dict, path: str | None) -> str | None:
    if not path or os.path.isabs(path) or not run.get("_dir"):
        return path
    return os.path.join(run["_dir"], path)


def lane_outcome(run: dict, lane: dict) -> str | None:
    """The word on the report's machine line `OUTCOME: <word>` (task-spec.md): the full report first, else the summary."""
    for text in (report_text(run, lane), lane.get("summary")):
        match = OUTCOME_LINE.match(str(text or ""))
        if match:
            return match.group(1).lower()
    return None


def answered_this_round(run: dict, lane: dict) -> bool:
    """An Ask registered for this Lane (`ask add --lane`) was answered since the Lane's current round began."""
    rounds = [t for t in (parse_iso(h.get("at")) for h in lane.get("history", []) if h.get("archived")) if t]
    began = max(rounds) if rounds else parse_iso(lane.get("started_at")) or 0
    return any(a.get("lane") == lane["id"] and a.get("state") == "answered" and (parse_iso(a.get("answered_at")) or 0) >= began
               for a in run["asks"])


# Why a Lane needs the Coordinator: the Board's text for the user, and watch's text for the Coordinator.
ATTENTION_REASONS = {
    "stream_failed": ("这个任务跑报错了，等主控 AI 处理", "the run ended in an error; handle it"),
    "exited": ("这个 AI 窗口已关闭（Orca 进程退出），主控 AI 会接手检查", "its Orca window exited; check what it left"),
    "failed": ("没做完，等主控 AI 处理", "reported failed; handle it"),
    "handback": ("超出这个任务的范围，交回给主控 AI 重新安排", "handed back as out of scope; reassign it"),
    "blocked": ("你的回答已收到，等主控 AI 转给它继续", "the user has answered; relay the answer so it can continue"),
}
COORDINATOR_REASONS = dict(ATTENTION_REASONS.values())


def lane_state(facts: dict) -> tuple[str, str | None]:
    """The one state a Lane shows, and why it needs the Coordinator (a flag) or None.

    Follows the table in references/run-board.md § Lane states: read top-down, the first matching row wins.
    A `busy` session means the Worker runs now, so a report, a stream end or an exited Orca window is from an older turn.
    Silence counts after STALE_SECONDS without a usable session status, and after the Run's session_stale_seconds
    of a quiet output stream while sideby still reports the session (busy or idle).
    """
    busy = facts["session"] == "busy"
    outcome = None if busy else facts["outcome"]
    ended = not busy and facts["stream_ended"]
    exited = not busy and facts["orca_exited"]
    if facts["state"] in ENDED_LANE_STATES:
        return facts["state"], None
    if facts["open_asks"] or "needs-you" in (facts["state"], facts["session"]) or (outcome == "blocked" and not facts["answered"]):
        return "needs-you", None
    if ended and facts["stream_failed"]:
        return "attention", ATTENTION_REASONS["stream_failed"][0]
    if exited:
        return "attention", ATTENTION_REASONS["exited"][0]
    if outcome in ("failed", "handback", "blocked"):
        return "attention", ATTENTION_REASONS[outcome][0]
    if outcome == "succeeded" or ended:
        return "finished", "这部分做完了，等主控 AI 汇总验收"
    if facts["state"] == "queued" or facts["waiting_on"]:
        return "queued", None
    if facts["session"] in (None, "unknown") and facts["silent_for"] is not None and facts["silent_for"] >= STALE_SECONDS:
        return "stale", None
    quiet = facts.get("stream_silent_for")  # only the stream: a session-only Lane's ledger time does not move while it works
    if facts["session"] not in (None, "unknown") and quiet is not None and quiet >= facts.get("session_stale_after", SESSION_STALE_SECONDS):
        return "stale", None
    return "working", None


def derive(run: dict, now: float | None = None, orca: dict | None = None, sessions: dict | None = None) -> dict:
    now = now if now is not None else time.time()
    orca = orca or {}
    done_ids = {l["id"] for l in run["lanes"] if l["state"] == "done"} | {w["id"] for w in run["waits"] if w["state"] == "done"}
    pools = {lane["id"]: lane.get("pool") for lane in run["lanes"]}
    titles = {row["id"]: str(row.get("title") or row["id"]) for row in run["lanes"] + run["waits"]}
    lane_ids = {l["id"] for l in run["lanes"] if l.get("kind") != "subagent"}
    open_asks = [a for a in run["asks"] if a.get("state") == "open"]
    lanes = []
    for lane in order_lanes(run["lanes"]):
        view = dict(lane)
        view["_under_parent"] = lane.get("parent") in lane_ids
        out = resolve(run, lane.get("output"))
        events = read_tail(out) if out else []
        info = summarize_events(events)
        if info.get("session") and not lane.get("session"):
            view["session"] = info["session"]
        session = next((s for s in (sessions or {}).get("sessions", []) if s["sessionId"] == view.get("session")), None)
        if session:
            view["session_label"] = session_label(session, lane.get("title") or lane["id"])
            view["session_status"] = session["status"]
            view["resume_command"] = session.get("resumeCommand")
        live = orca.get(lane.get("dispatch")) if lane.get("dispatch") else None
        last_seen = os.path.getmtime(out) if out and os.path.exists(out) else None
        if last_seen is None and live and live.get("observed_at"):
            last_seen = live["observed_at"]
        if last_seen is None:
            last_seen = parse_iso(lane.get("updated_at"))
        finished = lane["state"] not in ACTIVE_LANE_STATES
        activity = info["activity"]
        if not activity and live and live.get("activity"):
            activity = f"Orca：{live['activity']}（{live.get('liveness') or '?'}）"
        if not activity and lane["state"] == "working" and not events:
            activity = "AI 刚接手，正在准备，几十秒后会有动静"
        if not activity and lane["state"] == "queued":
            activity = "排队中"
        view["activity"] = (lane.get("note") if finished else None) or activity or lane.get("note") or "-"
        view["activity_label"] = "结果" if finished else "正在"
        view["subagents"] = info["subagents"]
        _, prior_tokens = prior_rounds(lane, view.get("session"))
        cost_args = (lane, lane.get("cost"), info["cost"], info.get("session") or view.get("session"))
        view["cost"] = lane_cost(*cost_args)
        view["cost_api"], view["cost_folded"] = lane_cost(*cost_args, "api"), lane_cost(*cost_args, "subscription")
        tokens = {k: prior_tokens[k] + int(as_dict(info["tokens"]).get(k) or 0) for k in prior_tokens}
        view["tokens"] = tokens if any(tokens.values()) else None
        view["ended"] = info["ended"]
        view["stream_failed"] = info["failed"]
        view["silent_for"] = (now - last_seen) if last_seen else None
        view["waiting_on"] = [titles.get(a, a) for a in lane.get("after") or [] if a not in done_ids]
        view["open_asks"] = [a["id"] for a in open_asks if a.get("lane") == lane["id"]]
        view["ledger_state"] = lane["state"]
        facts = {
            "state": lane["state"], "open_asks": view["open_asks"], "session": session["status"] if session else None,
            "outcome": lane_outcome(run, lane), "answered": answered_this_round(run, lane),
            "stream_ended": info["ended"], "stream_failed": info["failed"],
            "orca_exited": bool(live) and live.get("liveness") == "exited",
            "waiting_on": view["waiting_on"], "silent_for": view["silent_for"],
            "stream_silent_for": (now - os.path.getmtime(out)) if out and os.path.exists(out) else None,
            "session_stale_after": run.get("session_stale_seconds", SESSION_STALE_SECONDS),
        }
        view["state"], view["reason"] = lane_state(facts)
        end = (parse_iso(lane.get("ended_at")) or parse_iso(lane.get("updated_at"))) if finished else (last_seen if view["state"] in ("finished", "attention") else now)
        view["elapsed"] = max(0, end - (parse_iso(lane.get("started_at")) or end)) if end else None
        view["round"] = int(lane.get("round") or 1) if str(lane.get("round") or 1).isdigit() else 1
        view["stale"] = view["state"] == "stale"
        flags = []
        target = lane.get("reviews")
        if lane.get("role") == "review" and target and lane.get("pool") and pools.get(target) == lane.get("pool"):
            flags.append("写代码和审代码用了同一个账号，自己审自己可能漏看问题")
        if view["reason"]:
            flags.append(view["reason"])
        view["context"] = info.get("context")
        handoff_at = run.get("context_handoff_tokens", CONTEXT_HANDOFF_TOKENS)
        if not finished and isinstance(view["context"], int) and view["context"] >= handoff_at:
            flags.append(f"上下文已到 {view['context'] / 10000:.0f} 万 token：做完手上这一步就让它写交接说明，换新会话接着做")
        if live:
            view["orca"] = live
        if view["stale"]:
            view["stale_flag"] = f"{plain_age(view['silent_for'])}没新进展，主控 AI 会去催问"
            if facts["session"] == "busy":
                view["stale_flag"] = (f"{plain_age(view['silent_for'])}没新输出，会话却还在进行中："
                                      "可能卡在一个不会自己退出的命令上（如预览服务），主控 AI 会去查")
            elif facts["session"] not in (None, "unknown"):
                view["stale_flag"] = f"{plain_age(view['silent_for'])}没新输出，会话已空闲却没交结果，主控 AI 会去查"
            view["silent_since"] = last_seen
            flags.append(view["stale_flag"])
        view["flags"] = flags
        lanes.append(view)
    waits = []
    for wait in run["waits"]:
        view = dict(wait)
        log = resolve(run, wait.get("log"))
        seen = os.path.getmtime(log) if log and os.path.exists(log) else parse_iso(wait.get("updated_at"))
        view["silent_for"] = (now - seen) if seen else None
        view["stale"] = wait["state"] == "running" and view["silent_for"] is not None and view["silent_for"] >= STALE_SECONDS
        view["last_line"] = last_line(log)
        view["waiting_on"] = [titles.get(a, a) for a in wait.get("after") or [] if a not in done_ids]
        waits.append(view)
    running = [l for l in lanes if l["state"] not in ENDED_LANE_STATES]
    unregistered = []
    if run.get("_dir") and os.path.isdir(run["_dir"]):
        known = {os.path.abspath(resolve(run, p)) for l in run["lanes"] for p in [l.get("output")] + [h.get("output") for h in l.get("history", [])] if p}
        unregistered = sorted(n for n in os.listdir(run["_dir"]) if n.endswith(".jsonl") and os.path.abspath(os.path.join(run["_dir"], n)) not in known)
    running_waits = [w for w in waits if w["state"] == "running"]
    return {"run": run, "lanes": lanes, "waits": waits, "open_asks": open_asks, "running": running, "running_waits": running_waits,
            "unregistered": unregistered, "paused": False}


def state_line(view: dict, board_path: str | None = None) -> str:
    n, m, k = len(view["running"]), len(view["running_waits"]), len(view["open_asks"])
    where = f" · 看板文件：{board_path}" if board_path else ""
    if view["run"].get("state") == "closed":
        return f"已全部结束：共 {len(view['lanes'])} 项任务；还有 {k} 个问题没答{where}"
    if view.get("paused"):
        return f"正在叫停：不再派新活，正等 {n} 个任务、{m} 个外部流程收尾；还有 {k} 个问题等你答复{where}"
    budget = view["run"].get("budget_usd")
    if isinstance(budget, (int, float)):
        api = sum(l.get("cost_api") or 0.0 for l in view["lanes"])
        folded = sum(l.get("cost_folded") or 0.0 for l in view["lanes"])
        where = (f" · API 实付 ${api:.2f} / 预算 ${budget:.2f}" + ("，已到上限，不再派新的 API 任务" if api >= budget else "")
                 + (f" · 订阅按 token 折算 ${folded:.2f}（不扣钱）" if folded else "")) + where
    if n or m or k:
        return f"正在忙：{n} 个任务在做 · {m} 项等外部结果 · {k} 个问题等你答复{where}"
    return f"目前没有正在跑的任务，也没有问题等你回答{where}"


def cost_label(lane: dict) -> str:
    """A finished Lane's dollars, split when its rounds ran under different billing."""
    if not isinstance(lane.get("cost"), (int, float)):
        return ""
    api, folded = lane.get("cost_api") or 0.0, lane.get("cost_folded") or 0.0
    if api and folded:
        return f"  ${api:.2f}（API 实付）+ ${folded:.2f}（订阅按 token 折算）"
    if lane.get("billing") is None and not lane.get("history"):
        return f"  ${lane['cost']:.2f}"
    return f"  ${lane['cost']:.2f}" + ("（订阅按 token 折算）" if folded else "（API 实付）")


def lane_name(lane: dict, shown: set | None = None) -> str:
    """shown: Lane ids already listed in the same section, so a Subagent can sit under its parent."""
    role = {"write": "正在改代码", "review": "审", "research": "研", "draft": "稿"}.get(lane.get("role") or "", lane.get("role") or "")
    title = str(lane.get("title") or lane["id"])
    account = str(lane.get("account") or "")
    existing = [p.strip() for p in title.split("·")]
    parts = [title] + [p for p in (role, account) if p and p not in existing]
    name = " · ".join(p for p in parts if p)
    if lane.get("kind") == "subagent":
        parent = lane.get("parent") or "coordinator"
        if shown is not None and parent in shown:
            return f"  └ {name}"
        return f"  └ {'主控 AI' if parent == 'coordinator' else parent} 派出的 {name}"
    return name


def render_text(view: dict, board_path: str | None = None) -> str:
    run = view["run"]
    out = [state_line(view, board_path), f"本次要做的事：{run['objective']}  (Run {run['id']})"]
    for name in view.get("unregistered", []):
        out.append(f"⚠ {name} 没有登记到任何任务：续跑或新开的 Worker 要先 lane add，或 lane set --round N --output {name}")
    if view["lanes"] and not run.get("steps") and run.get("state") != "closed":
        out.append("⚠ 看板还没有里程碑：用 step add 登记接下来几步（如 集成、审查、修复、验收），主人才看得出整体进度")
    out.append("")
    out.append("运行中")
    active = [l for l in view["lanes"] if l["state"] not in ENDED_LANE_STATES]
    if not active:
        out.append("  目前没有；有新动态时会显示在这里")
    shown: set = set()
    for lane in active:
        state = STATE_LABELS.get(lane["state"], lane["state"])
        sub = f" · 含 {len(lane['subagents'])} 个小任务" if lane["subagents"] else ""
        name = lane_name(lane, shown)
        shown.add(lane["id"])
        out.append(f"  {name}  [{state}]  第 {lane['round']} 次尝试（最多 3 次）  耗时 {age(lane['elapsed'])}  {age(lane['silent_for'])}前有动静{sub}")
        if lane.get("session_label"):
            status = SESSION_LABELS.get(lane["session_status"], "状态未知")
            out.append(f"      {lane['session_label']} · {status}")
        out.append(f"      {lane['activity_label']}：{lane['activity']}")
        if lane["waiting_on"]:
            out.append(f"      正等着：{'、'.join(lane['waiting_on'])}")
        meta = lane.get("branch") or ""
        if meta:
            out.append(f"      {meta}")
        for flag in lane["flags"]:
            out.append(f"      ⚠ {flag}")
    out.append("")
    out.append("正等外部流程跑完（如打包、测试、上线）")
    if not view["running_waits"]:
        out.append("  目前没有；有新动态时会显示在这里")
    for wait in view["running_waits"]:
        stale = f"  ⚠ {plain_age(wait['silent_for'])}没新进展，可能卡住了" if wait["stale"] else ""
        out.append(f"  {wait.get('title') or wait['id']}  当前第几步：{wait.get('stage') or '-'}{stale}")
        if wait["waiting_on"]:
            out.append(f"      正等着：{'、'.join(wait['waiting_on'])}")
        if wait.get("last_line"):
            out.append(f"      最新一行输出：{wait['last_line']}")
        out.append(f"      输出记录：{wait.get('log') or '-'}")
    out.append("")
    out.append("等你拿主意（可回主对话说「A1 按推荐」）")
    if not view["open_asks"]:
        out.append("  目前没有；有新动态时会显示在这里")
    for ask in view["open_asks"]:
        out.append(f"  {ask['id']}  {ask['question']}")
        out.append(f"      AI 建议：{ask['recommend']}")
        out.append(f"      依据：{ask['evidence']}")
        out.append(f"      卡住：{ask['blocks']}")
        if ask.get("outward"):
            out.append(f"      发给：{ask.get('recipient')}（{ask.get('channel')}）")
            out.append(f"      草稿：{ask.get('draft')}")
    if run["grants"]:
        out.append("")
        out.append("长期授权")
        for grant in run["grants"]:
            out.append(f"  {grant['id']}  {grant['scope']}（{'本 Run' if grant['outward'] else '直到撤回'}）原话：{grant['words']}")
    finished = [l for l in view["lanes"] if l["state"] in ENDED_LANE_STATES]
    if finished:
        out.append("")
        out.append("已结束")
        shown = set()
        for lane in finished:
            cost = cost_label(lane)
            name = lane_name(lane, shown)
            shown.add(lane["id"])
            out.append(f"  {name}  [{STATE_LABELS.get(lane['state'], lane['state'])}]{cost}")
    return "\n".join(out) + "\n"



def copy_button(label: str, text: str) -> str:
    return f'<button type="button" data-copy="{html.escape(text, quote=True)}">{html.escape(label)}</button>'


SUMMARY_LINES = 12


def lane_result(run: dict, lane: dict, limit: int | None = 25) -> str:
    """Explicit results are snapshots; automatic output previews stay bounded (limit=None: the whole report)."""
    cut = (lambda text: "\n".join(text.splitlines()[:limit])) if limit else (lambda text: text)
    if lane.get("result") is not None:
        return str(lane["result"])
    path = resolve(run, lane.get("output"))
    if not path:
        return ""
    events = read_tail(path)
    for event in reversed(events):
        if event.get("type") == "result" and isinstance(event.get("result"), str):
            return cut(event["result"])
    if events:  # Never expose event JSON as a final result.
        return ""
    if str(path).lower().endswith((".jsonl", ".json", ".ndjson")):
        return ""
    try:
        with open(path, encoding="utf-8", errors="replace") as source:
            return cut(source.read(65536))
    except OSError:
        return ""


def report_text(run: dict, lane: dict) -> str:
    """The Worker's full report: shown on its own page, never inline on the Board."""
    return lane_result(run, lane, limit=None)


def lane_summary(run: dict, lane: dict) -> str:
    """At most SUMMARY_LINES lines: the registered --summary, else the report's opening up to its first section."""
    text = str(lane["summary"]) if lane.get("summary") is not None else ""
    if not text.strip():
        lines = []
        for line in report_text(run, lane).strip().splitlines():
            if lines and line.lstrip().startswith(("#", "|")) and any(l.strip() for l in lines):
                break
            lines.append(line)
        text = "\n".join(lines)
    match = OUTCOME_LINE.match(text)
    if match:  # the machine line belongs to the report; the reader gets what follows, or a plain word
        text = text[match.end():] if text[match.end():].strip() else first_sentence(text)
    lines = text.strip().splitlines()
    while len(lines) > SUMMARY_LINES or (lines and not lines[-1].strip()):
        lines.pop()
    return "\n".join(lines)


def first_sentence(text: str, limit: int = 120) -> str:
    """One plain sentence for a card: Markdown marks dropped, cut at the first sentence end.

    A report opens with the machine line `OUTCOME: succeeded|failed|blocked|handback` (task-spec.md); the
    reader needs the sentence after it, or a plain word when that line is all there is."""
    match = OUTCOME_LINE.match(str(text or ""))
    if match:
        rest = str(text)[match.end():]
        if rest.strip():
            return first_sentence(rest, limit)
        return {
            "succeeded": "已完成。",
            "failed": "没做完，详见完整报告。",
            "blocked": "卡住了，等你决定。",
            "handback": "超出范围，交回给主控。",
        }.get(match.group(1).lower(), match.group(1))
    line = short(text, 10_000)
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).replace("__", "")
    match = re.search(r"[。！？!?](?=\s|$)|[。！？]|\.(?=\s|$)", line)
    if match:
        line = line[: match.end()]
    return line if len(line) <= limit else line[: limit - 1] + "…"


def has_full_report(run: dict, lane: dict) -> bool:
    report = report_text(run, lane).strip()
    return bool(report) and report != lane_summary(run, lane).strip()


def lane_produced(run: dict, lane: dict, board_file: str, report_url: str | None = None) -> str:
    e = lambda value: html.escape(str(value), quote=True)
    summary = lane_summary(run, lane)
    # A one-sentence summary is already the card's line; the disclosure adds only what the card lacks.
    content = f'<div class="md" data-md>{e(summary)}</div>' if summary.strip() and (lane.get("state") not in ENDED_LANE_STATES or summary.strip() != first_sentence(summary)) else ""
    if report_url:
        content += f'<a class="report-link" href="{e(report_url)}">查看完整报告<span aria-hidden="true"> ↗</span></a>'
    files = lane.get("files")
    worktree = resolve(run, lane.get("worktree"))
    if files is None and worktree and os.path.isdir(worktree):
        status = git(worktree, "status", "--short")
        files = status.splitlines() if status else []
    facts = ""
    cost = lane.get("cost")
    for label, value in (("验证依据", lane.get("evidence")), ("改动文件", files),
                         ("提交记录", lane.get("commits")), ("费用", f"${cost:.2f}" if isinstance(cost, (int, float)) else cost)):
        if value is not None:
            text = "\n".join(map(str, value)) if isinstance(value, list) else str(value)
            if text.strip():
                facts += f'<dt>{label}</dt><dd><pre>{e(text)}</pre></dd>'
    for row in lane.get("history", []):
        when = parse_iso(row.get("at"))
        stamp = dt.datetime.fromtimestamp(when).strftime("%m-%d %H:%M") if when else str(row.get("at", ""))
        facts += f'<dt>第 {e(row.get("round"))} 次 · {e(stamp)}</dt><dd><pre>{e(row.get("note", ""))}</pre></dd>'
    if facts:
        content += f'<dl class="facts">{facts}</dl>'
    for artifact in run.get("artifacts", []):
        if artifact.get("lane") != lane["id"]:
            continue
        path = resolve(run, artifact.get("path"))
        label = e(artifact.get("label", "成果文件"))
        if not path or not os.path.isfile(path):
            content += f'<div class="artifact missing">{label}（文件已被移走或删除）</div>'
            continue
        relative = os.path.relpath(os.path.abspath(path), os.path.dirname(os.path.abspath(board_file)))
        url = e(quote(relative.replace(os.sep, "/"), safe="/"))
        preview = f'<img class="thumbnail" src="{url}" alt="{label}" loading="lazy">' if os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif") else ""
        content += f'<div class="artifact"><a href="{url}">{preview}{label}</a></div>'
    return f'<div class="more produced" id="produced-{e(lane["id"])}"><h3>做出了什么</h3>{content}</div>' if content else ''


def render_html(view: dict, board_file: str | None = None, reports: dict | None = None) -> str:
    from board_render import render_page
    return render_page(view, board_file, reports=reports)


def render_all(rows: list[dict]) -> str:
    active = [r for r in rows if r.get("state") == "active" and os.path.exists(os.path.join(r.get("dir", ""), LEDGER))]
    if not active:
        return "现在没有正在跑的任务；派活后这里会显示进度。\n"
    lines = []
    for row in active:
        try:
            view = derive(load_run(row["dir"]))
        except BoardError:
            continue
        lines.append(f"{row['id']}  {state_line(view)}\n    要做的事：{row['objective']}\n    {row['dir']}")
    return "\n".join(lines) + "\n"


# ---------- CLI ----------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="agent-dispatch Run ledger and Board")
    p.add_argument("--run", help="Run directory (default: $AGENT_DISPATCH_RUN or the only active Run in this repo)")
    run_parent = argparse.ArgumentParser(add_help=False)
    run_parent.add_argument("--run", default=argparse.SUPPRESS,
                            help="Run directory (default: $AGENT_DISPATCH_RUN or the only active Run in this repo)")
    sub = p.add_subparsers(dest="cmd", required=True)

    init = sub.add_parser("init", help="start a Run ledger")
    init.add_argument("--objective", required=True)
    init.add_argument("--run-id")
    init.add_argument("--orca-run", help="Orca orchestration Run id, to read worker liveness")
    init.add_argument("--coordinator-session")
    init.add_argument("--budget-usd", type=float, help="only a figure the user gave: no new API Lane or round once real API spend reaches it")
    init.add_argument("--quota-stop-percent", type=float, help=f"a subscription account past this share of a quota window takes no new Lane (default {QUOTA_STOP_PERCENT})")
    init.add_argument("--context-handoff-tokens", type=int, help=f"flag a running Lane for handoff once its context passes this (default {CONTEXT_HANDOFF_TOKENS})")
    init.add_argument("--session-stale-seconds", type=int,
                      help=f"flag a Lane silent while sideby still reports its session (busy, idle) once its output stream is quiet this long (default {SESSION_STALE_SECONDS})")
    config = sub.add_parser("run", parents=[run_parent])
    config.add_argument("action", choices=("set",))
    config.add_argument("--coordinator-session")
    config.add_argument("--account", help="the Coordinator's account after a handoff, e.g. claude:main")
    config.add_argument("--budget-usd", type=float, help="raise or set the Run budget after the user agreed")
    config.add_argument("--quota-stop-percent", type=float)
    init.add_argument("--account", help="the Coordinator's account, e.g. claude:008")

    lane = sub.add_parser("lane", parents=[run_parent], help="add or update a Lane or Subagent")
    lane.add_argument("action", choices=("add", "set"))
    lane.add_argument("--id", required=True)
    for flag in ("title", "role", "account", "pool", "branch", "worktree", "output", "dispatch", "session", "note", "reviews", "parent", "evidence", "commits"):
        lane.add_argument(f"--{flag}")
    lane.add_argument("--after", help="comma-separated Lane or Wait ids this Lane waits on")
    lane.add_argument("--kind", choices=("lane", "subagent"))
    lane.add_argument("--state", choices=LANE_STATES)
    lane.add_argument("--round", type=int)
    result = lane.add_mutually_exclusive_group()
    result.add_argument("--result")
    result.add_argument("--result-file", help="read and persist a UTF-8 final result (including Codex -o)")
    summary = lane.add_mutually_exclusive_group()
    summary.add_argument("--summary", help=f"the Worker's short final summary; the Board shows at most {SUMMARY_LINES} lines")
    summary.add_argument("--summary-file", help="read and persist the short summary from a UTF-8 file")
    lane.add_argument("--files", help="comma-separated touched paths")
    lane.add_argument("--owns", help="comma-separated paths or globs a write Lane may edit; overlapping active write Lanes are refused")
    lane.add_argument("--cost", type=float)
    lane.add_argument("--billing", choices=BILLINGS, help="api: billed per call, counts against --budget-usd; subscription: gated by quota instead")

    step = sub.add_parser("step", parents=[run_parent], help="record overall milestones")
    step.add_argument("action", choices=("add", "set"))
    step.add_argument("--id", required=True)
    step.add_argument("--title")
    step.add_argument("--state", choices=("queued", "working", "done", "blocked"))
    step.add_argument("--note")
    for command, fields in (("decision", ("what", "choice", "why")),
                            ("artifact", ("lane", "path", "label")),
                            ("commit", ("repo", "hash", "subject"))):
        parser = sub.add_parser(command, parents=[run_parent])
        parser.add_argument("action", choices=("add",))
        for field in fields:
            parser.add_argument("--" + field, required=True)
        if command == "decision":
            parser.add_argument("--options")

    wait = sub.add_parser("wait", parents=[run_parent], help="add or update a Wait (deploy, CI, build, background shell)")
    wait.add_argument("action", choices=("add", "set"))
    wait.add_argument("--id", required=True)
    for flag in ("title", "stage", "log", "note"):
        wait.add_argument(f"--{flag}")
    wait.add_argument("--after", help="comma-separated Lane or Wait ids this Wait starts after")
    wait.add_argument("--state", choices=WAIT_STATES)

    ask = sub.add_parser("ask", parents=[run_parent], help="add or answer an Ask")
    ask.add_argument("action", choices=("add", "answer"))
    ask.add_argument("--id", required=True)
    for flag in ("question", "recommend", "evidence", "blocks", "recipient", "channel", "draft", "answer", "lane"):
        ask.add_argument(f"--{flag}")
    ask.add_argument("--outward", action="store_true", help="the Ask approves sending, publishing or deploying")

    grant = sub.add_parser("grant", parents=[run_parent], help="record a Standing Grant")
    grant.add_argument("action", choices=("add",))
    grant.add_argument("--scope", required=True)
    grant.add_argument("--words", required=True)
    grant.add_argument("--outward", action="store_true", help="covers deploy, send or publish; lasts this Run only")

    owns = sub.add_parser("check-owns", parents=[run_parent],
                          help="before integrating a write Lane, list the files it changed outside its --owns; exit 1 when any")
    owns.add_argument("--id", required=True)
    owns.add_argument("--base", help="the branch or commit the Lane started from; also checks the Lane's local commits")

    show = sub.add_parser("show", parents=[run_parent], help="print the Run's progress as text")
    show.add_argument("--line", action="store_true", help="print only the Run state line")
    show.add_argument("--html", action="store_true", help="deprecated compatibility flag; show is always read-only")
    show.add_argument("--all", action="store_true", help="list every active Run on this machine")
    show.add_argument("--json", action="store_true")
    show.add_argument("--compact-pointer", action="store_true", help="print a <=3-line recovery pointer for post-compaction context")

    watcher = sub.add_parser("watch", parents=[run_parent], help="block until a Lane ends, fails, needs the user or goes silent; run it in the background")
    watcher.add_argument("--timeout", type=int, default=3600, help="seconds before giving up (default 3600)")
    watcher.add_argument("--interval", type=int, default=15, help="seconds between checks (default 15)")

    opener = sub.add_parser("open", parents=[run_parent], help="write the Board report and open it once (live Panel, Orca tab, else the system browser)")
    opener.add_argument("--panel", action="store_true", help="also open sideby's Panel (`sideby ui`) for live sessions and messages")
    closer = sub.add_parser("close", parents=[run_parent], help="close the Run and move it to archive/")
    closer.add_argument("--force", action="store_true", help="close although steps are unfinished, an external wait still runs or a question is unanswered")

    reopener = sub.add_parser("reopen", parents=[run_parent], help="reopen a closed Run from archive/ back to runs/")
    reopener.add_argument("--id", help="Run id to reopen (looked up in runs.json or archive/<id>)")

    syncer = sub.add_parser("sync", parents=[run_parent], help="idempotently batch-upsert steps, lanes, waits, decisions, commits, artifacts, asks from JSON")
    syncer.add_argument("--file", help="path to JSON object file (reads stdin when omitted)")
    return p


def in_run_dir(run_dir: str, path: str) -> str:
    """A bare stream or log name lives in the Run directory, wherever the Coordinator's shell happens to be."""
    path = os.path.expanduser(path)
    return path if os.path.isabs(path) else os.path.join(os.path.abspath(run_dir), path)


def lane_fields(args: argparse.Namespace) -> dict:
    keys = ("id", "title", "role", "account", "pool", "branch", "worktree", "output", "dispatch", "session", "note", "reviews", "parent", "kind", "state", "round", "after", "result", "summary", "files", "owns", "evidence", "commits", "cost", "billing")
    return {k: getattr(args, k) for k in keys if getattr(args, k, None) is not None}


def orca_reachable() -> bool:
    if not shutil.which("orca"):
        return False
    try:
        out = subprocess.run(["orca", "status", "--json"], capture_output=True, text=True, timeout=10)
        result = as_dict(as_dict(json.loads(out.stdout)).get("result"))
        return bool(as_dict(result.get("runtime")).get("reachable") or result.get("runtimeReachable"))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def orca_json(*args: str) -> dict:
    out = subprocess.run(["orca", *args, "--json"], capture_output=True, text=True, timeout=20)
    data = as_dict(json.loads(out.stdout or "{}"))
    return data if out.returncode == 0 and data.get("ok") else {}


def open_in_orca(url: str) -> bool:
    """Reuse a tab already showing this file (navigating reloads it), else create one."""
    try:
        for tab in as_dict(orca_json("tab", "list", "--worktree", "all").get("result")).get("tabs") or []:
            page = as_dict(tab).get("browserPageId")
            if page and str(tab.get("url") or "").split("#")[0].split("?")[0] == url:
                if orca_json("goto", "--url", url, "--page", page):
                    orca_json("tab", "switch", "--page", page, "--focus")
                    return True
        return bool(orca_json("tab", "create", "--url", url))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


DEFAULT_SIDEBY_PANEL_PORT = 17420
SIDEBY_HEALTH_PATH = "/api/health"


def probe_sideby_panel(run_id: str) -> str | None:
    """Probe loopback sideby Panel: confirm the health endpoint returns app=='sideby', then confirm
    HEAD /runs/<run_id> returns HTTP 200 with Content-Type text/html. Else return None."""
    raw_port = os.environ.get("SIDEBY_PANEL_PORT", str(DEFAULT_SIDEBY_PANEL_PORT)).strip()
    try:
        port = int(raw_port)
        if not (1 <= port <= 65535):
            return None
    except ValueError:
        return None

    def _request(method: str, path: str, max_bytes: int = 0) -> tuple[int, str, bytes] | None:
        conn = None
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
            conn.request(method, path)
            resp = conn.getresponse()
            body = resp.read(max_bytes) if max_bytes else resp.read()
            ctype = str(resp.getheader("Content-Type") or "").lower()
            return resp.status, ctype, body
        except (OSError, http.client.HTTPException):
            return None
        finally:
            if conn is not None:
                with contextlib.suppress(OSError):
                    conn.close()

    health_res = _request("GET", SIDEBY_HEALTH_PATH, max_bytes=8192)
    if health_res is None or health_res[0] != 200:
        return None
    try:
        health = json.loads(health_res[2].decode("utf-8", errors="replace"))
    except ValueError:
        return None
    if not isinstance(health, dict) or health.get("app") != "sideby":
        return None

    run_path = f"/runs/{quote(run_id, safe='')}"
    run_res = _request("HEAD", run_path)
    if run_res is None:
        return None
    status, ctype, _ = run_res
    mime = ctype.split(";", 1)[0].strip()
    if status == 200 and mime == "text/html":
        return f"http://127.0.0.1:{port}{run_path}"
    return None


def open_board(target: str) -> str:
    """Open the Board for the user once: an Orca browser tab when Orca runs, else the system browser.

    Accepts either a local file path or a loopback http://127.0.0.1:... URL.
    """
    is_http = target.startswith(("http://127.0.0.1:", "http://localhost:"))
    url = target if is_http else file_url(target)
    if orca_reachable() and open_in_orca(url):
        return "orca"
    try:
        if sys.platform == "darwin":
            return "browser" if subprocess.run(["open", target], capture_output=True, timeout=20).returncode == 0 else "none"
        if sys.platform.startswith("win"):
            os.startfile(target)  # type: ignore[attr-defined]
            return "browser"
        if shutil.which("xdg-open"):
            return "browser" if subprocess.run(["xdg-open", target], capture_output=True, timeout=20).returncode == 0 else "none"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "none"


def existing_board(run_dir: str) -> str | None:
    """The Board path once a page exists, including a Run whose only page is still the in-repo one."""
    path = board_path(run_dir)
    return path if os.path.exists(path) or os.path.exists(legacy_board_path(run_dir)) else None



# The hints cap each wait at 10 minutes for the progress update in quick-card.md rule 9.
# The parser default stays 3600 for callers that pass no --timeout.
WATCH_AGAIN = "watch --timeout 600"


def watch_events(view: dict) -> dict[str, tuple[str, str]]:
    """What the Coordinator must act on, per Lane, as (kind, text): a stream end, a failure, a question, silence.
    watch compares kinds only: the silence text carries an age that changes every minute."""
    events = {}
    for lane in view["lanes"]:
        name = str(lane.get("title") or lane["id"])
        if lane["state"] == "needs-you":
            events[lane["id"]] = ("needs-you", f"{name}: waiting for an answer")
        elif lane["state"] == "attention":
            events[lane["id"]] = ("attention", f"{name}: {COORDINATOR_REASONS.get(lane.get('reason'), 'needs you to handle it')}")
        elif lane["state"] == "finished":
            events[lane["id"]] = ("ended", f"{name}: finished; integrate and verify")
        elif lane["state"] == "stale":
            events[lane["id"]] = ("stale", f"{name}: silent for {age(lane['silent_for'])}; check its log")
    return events


def watch(run_dir: str, timeout: int, interval: int) -> int:
    """Exit as soon as something changes, so a backgrounded watch wakes the Coordinator instead of a user reply."""
    def current() -> tuple[dict, dict, dict | None, dict | None]:
        run = load_run(run_dir)
        orca_map = orca_workers(run.get("orca_run")) if run.get("orca_run") else None
        sessions_map = SESSION_READER.read()
        view = derive(run, orca=orca_map, sessions=sessions_map)
        view["paused"] = stopped(run_dir)
        return view, watch_events(view), orca_map, sessions_map

    def refresh_board(orca_map: dict | None, sessions_map: dict | None) -> None:
        ledger_file = os.path.join(run_dir, LEDGER)
        if not os.path.exists(ledger_file):
            return
        try:
            with board_lock(run_dir):
                if not os.path.exists(ledger_file):
                    return
                fresh_run = load_run(run_dir)
                if fresh_run.get("state") == "closed":
                    return
                fresh_view = derive(fresh_run, orca=orca_map, sessions=sessions_map)
                fresh_view["paused"] = stopped(run_dir)
                write_board(run_dir, fresh_view, _locked=True)
        except (OSError, BoardError):
            pass

    view, before, orca_map, sessions_map = current()
    refresh_board(orca_map, sessions_map)
    watched = [l for l in view["lanes"] if l["ledger_state"] in ("working", "needs-you") and (l.get("output") or l.get("session") or l.get("dispatch"))]
    if not watched:
        print("Nothing to watch: no working task has --output, --session or --dispatch")
        return 0
    # Only a change wakes the Coordinator: things already pending at start were seen when it chose to wait.
    def report(events: dict) -> int:
        fresh = {k: v for k, v in events.items() if before.get(k, ("",))[0] != v[0]}
        print("\n".join(text for _, text in fresh.values()))
        pending = [text for k, (_, text) in events.items() if k not in fresh]
        if pending:
            print("Still pending: " + "; ".join(pending))
        return 0

    deadline = time.time() + max(1, timeout)
    while time.time() < deadline:
        time.sleep(max(1, min(interval, deadline - time.time())))
        if stopped(run_dir):
            view, _, orca_map, sessions_map = current()
            refresh_board(orca_map, sessions_map)
            print("Run stopped (STOP marker)")
            return 0
        view, now_events, orca_map, sessions_map = current()
        refresh_board(orca_map, sessions_map)
        if any(before.get(k, ("",))[0] != v[0] for k, v in now_events.items()):
            return report(now_events)
    refresh_board(orca_map, sessions_map)
    print(f"No task ended within {age(timeout)}; {state_line(view)}. Re-arm if needed: {WATCH_AGAIN}")
    return 0


def next_step_hint(run_dir: str, view: dict) -> str | None:
    """After dispatching or asking, the Coordinator must keep watching Lanes, not wait for the user."""
    if any(l.get("ledger_state", l["state"]) == "working" and (l.get("output") or l.get("session") or l.get("dispatch")) for l in view["lanes"]):
        script = os.path.abspath(__file__)
        return (f"Next: run in the background: python3 {script} --run {run_dir} {WATCH_AGAIN} (Claude Code: run_in_background). "
                "It exits when a task ends, fails, needs an answer or goes silent, or after 10 minutes without an event; do not sit waiting for a user reply")
    return None


def compact_pointer(run_dir: str, view: dict) -> str:
    run = view["run"]
    board = existing_board(run_dir) or board_path(run_dir)
    steps = run.get("steps", [])
    unfinished = [f"{s['id']}({s.get('state', '?')})" for s in steps if s.get("state") != "done"]
    steps_str = ", ".join(unfinished) if unfinished else ("all done" if steps else "none")
    active_lanes = [f"{l['id']}({l['state']})" for l in view["lanes"] if l["state"] not in ENDED_LANE_STATES]
    lanes_str = ", ".join(active_lanes) if active_lanes else "none"
    asks_str = ", ".join(a["id"] for a in view["open_asks"]) if view["open_asks"] else "none"
    script = os.path.abspath(__file__)
    abs_dir = os.path.abspath(run_dir)
    return "\n".join([
        f"Run {run['id']} ({run.get('state', '?')}) | dir: {abs_dir} | board: {board}",
        f"Steps: {steps_str} | Lanes: {lanes_str} | Asks: {asks_str}",
        f"Sync: echo '{{\"steps\":[...]}}' | python3 {script} --run {abs_dir} sync",
    ]) + "\n"


def show_once(run_dir: str, args: argparse.Namespace) -> None:
    run = load_run(run_dir)
    view = derive(run, orca=orca_workers(run.get("orca_run")), sessions=SESSION_READER.read())
    view["paused"] = stopped(run_dir)
    board = existing_board(run_dir)
    if getattr(args, "compact_pointer", False):
        sys.stdout.write(compact_pointer(run_dir, view))
    elif args.json:
        print(json.dumps({k: v for k, v in view.items() if k != "run"} | {"line": state_line(view), "board": board}, ensure_ascii=False, default=str))
    elif args.line:  # leads a reply as is, so no file path (the user never gets one)
        print(state_line(view))
    else:
        sys.stdout.write(render_text(view, board))


STEP_STATES = ("queued", "working", "done", "blocked")
SYNC_KEYS = frozenset(("steps", "lanes", "waits", "decisions", "commits", "artifacts", "asks"))
STEP_SYNC_KEYS = frozenset(("id", "title", "state", "note"))
LANE_SYNC_KEYS = frozenset((
    "id", "title", "role", "account", "pool", "branch", "worktree", "output", "dispatch", "session",
    "note", "reviews", "parent", "kind", "state", "round", "after", "result", "result_file",
    "summary", "summary_file", "files", "owns", "evidence", "commits", "cost", "billing",
))
WAIT_SYNC_KEYS = frozenset(("id", "title", "stage", "log", "note", "state", "after"))
ASK_SYNC_KEYS = frozenset(("id", "question", "recommend", "evidence", "blocks", "recipient", "channel", "draft", "answer", "lane", "outward"))


DECISION_SYNC_KEYS = frozenset(("what", "choice", "why", "options"))
COMMIT_SYNC_KEYS = frozenset(("repo", "hash", "subject"))
ARTIFACT_SYNC_KEYS = frozenset(("lane", "path", "label"))
LANE_STR_FIELDS = frozenset((
    "id", "title", "role", "account", "pool", "branch", "worktree", "output", "dispatch",
    "session", "note", "reviews", "parent", "result", "result_file", "summary", "summary_file", "evidence",
))
WAIT_STR_FIELDS = frozenset(("id", "title", "stage", "log", "note"))
ASK_EDITABLE_STR_FIELDS = frozenset(("question", "recommend", "evidence", "blocks", "recipient", "channel", "draft", "lane"))


def _read_utf8_field(path: str, label: str) -> str:
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as source:
            return source.read()
    except (OSError, UnicodeError) as exc:
        raise BoardError(f"cannot read {label}: {exc}") from exc


def _require_str(value: object, field: str, ctx: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise BoardError(f"{ctx}: {field} must be a string, got {type(value).__name__}")
    if not allow_empty and not value.strip():
        raise BoardError(f"{ctx}: {field} must be a non-empty string")
    return value


def _require_str_list(value: object, field: str, ctx: str) -> list[str]:
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return [v.strip() for v in value if v.strip()]
    raise BoardError(f"{ctx}: {field} must be a comma-separated string or a list of strings")


def _require_bool(value: object, field: str, ctx: str) -> bool:
    if not isinstance(value, bool):
        raise BoardError(f"{ctx}: {field} must be a boolean, got {type(value).__name__}")
    return value


def _require_number(value: object, field: str, ctx: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise BoardError(f"{ctx}: {field} must be a finite number")
    return value


def sync_run(run_dir: str, run: dict, payload: object, now: float | None = None) -> bool:
    """Idempotently batch-upsert steps, lanes, waits, decisions, commits, artifacts and asks.

    Executes all changes on a deepcopy and validates schema, hard limits, and derive() before
    committing back to `run`. Returns True if any business field changed, False on pure replay.
    """
    if not isinstance(payload, dict):
        raise BoardError("sync payload must be a JSON object")
    unknown = sorted(set(payload) - SYNC_KEYS)
    if unknown:
        raise BoardError(f"unknown sync keys: {', '.join(unknown)}; allowed: {', '.join(sorted(SYNC_KEYS))}")

    def items_of(section: str) -> list[dict]:
        if section not in payload or payload[section] is None:
            return []
        rows = payload[section]
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise BoardError(f"sync.{section} must be a list of objects")
        return rows

    candidate = copy.deepcopy(run)
    candidate["_dir"] = os.path.abspath(run_dir)
    changed = False

    # 1. steps
    for item in items_of("steps"):
        bad = sorted(set(item) - STEP_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown step fields in sync: {', '.join(bad)}")
        sid = _require_str(item.get("id"), "id", "sync.steps")
        ctx = f"step {sid}"
        fields: dict = {"id": sid}
        if item.get("title") is not None:
            fields["title"] = _require_str(item["title"], "title", ctx)
        if item.get("state") is not None:
            state = _require_str(item["state"], "state", ctx)
            if state not in STEP_STATES:
                raise BoardError(f"unknown Step state {state}; use one of {', '.join(STEP_STATES)}")
            fields["state"] = state
        if item.get("note") is not None:
            fields["note"] = _require_str(item["note"], "note", ctx, allow_empty=True)
        steps = candidate.setdefault("steps", [])
        existing = next((s for s in steps if s.get("id") == sid), None)
        if existing is not None:
            if any(existing.get(k) != v for k, v in fields.items()):
                apply_fields(existing, fields)
                changed = True
        else:
            if not fields.get("title") or not fields.get("state"):
                raise BoardError(f"new step {sid} in sync requires title and state")
            steps.append(fields)
            changed = True

    # 2. lanes (defer cross-lane rules and budget/quota checks until the full batch is applied)
    budget_checks: list[tuple[str, dict, str, dict | None]] = []
    for item in items_of("lanes"):
        bad = sorted(set(item) - LANE_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown lane fields in sync: {', '.join(bad)}")
        lid = _require_str(item.get("id"), "id", "sync.lanes")
        ctx = f"lane {lid}"
        if item.get("result") is not None and item.get("result_file") is not None:
            raise BoardError(f"{ctx}: result and result_file are mutually exclusive")
        if item.get("summary") is not None and item.get("summary_file") is not None:
            raise BoardError(f"{ctx}: summary and summary_file are mutually exclusive")
        fields = {"id": lid}
        for key, value in item.items():
            if value is None or key == "id":
                continue
            if key in LANE_STR_FIELDS:
                allow_empty = key in ("note", "result", "summary", "evidence")
                fields[key] = _require_str(value, key, ctx, allow_empty=allow_empty)
            elif key == "commits":
                if isinstance(value, str):
                    fields[key] = value
                elif isinstance(value, list) and all(isinstance(v, str) for v in value):
                    fields[key] = value
                else:
                    raise BoardError(f"{ctx}: commits must be a string or list of strings")
            elif key in ("after", "files", "owns"):
                fields[key] = _require_str_list(value, key, ctx)
            elif key == "state":
                state = _require_str(value, "state", ctx)
                if state not in LANE_STATES:
                    raise BoardError(f"unknown Lane state {state}; use one of {', '.join(LANE_STATES)}")
                fields[key] = state
            elif key == "round":
                fields[key] = validate_round(value, lid)
            elif key == "cost":
                fields[key] = _require_number(value, "cost", ctx)
            elif key == "kind":
                kind = _require_str(value, "kind", ctx)
                if kind not in ("lane", "subagent"):
                    raise BoardError(f"{ctx}: unknown kind {kind}; use lane or subagent")
                fields[key] = kind
            elif key == "billing":
                billing = _require_str(value, "billing", ctx)
                if billing not in BILLINGS:
                    raise BoardError(f"{ctx}: unknown billing {billing}; use one of {', '.join(BILLINGS)}")
                fields[key] = billing
        if "result_file" in fields:
            fields["result"] = _read_utf8_field(fields.pop("result_file"), f"{ctx} result_file")
        if "summary_file" in fields:
            fields["summary"] = _read_utf8_field(fields.pop("summary_file"), f"{ctx} summary_file")
        if fields.get("output"):
            fields["output"] = in_run_dir(run_dir, fields["output"])
        for pkey in PATH_FIELDS:
            if fields.get(pkey):
                fields[pkey] = os.path.abspath(os.path.expanduser(fields[pkey]))
        existing = next((l for l in candidate["lanes"] if l.get("id") == lid), None)
        if existing is not None:
            # Skip no-op replay so updated_at and history stay untouched
            if all(existing.get(k) == v for k, v in fields.items()):
                continue
            cur = int(existing.get("round") or 1) if str(existing.get("round") or 1).isdigit() else 1
            if fields.get("round") is not None and fields["round"] > cur:
                budget_checks.append((lid, dict(fields), f"round {fields['round']} of {lid}", copy.deepcopy(existing)))
            if fields.get("round") is not None and fields.get("note") is not None:
                if fields["round"] == cur and any(
                    h.get("round") == cur and h.get("note") == fields["note"]
                    for h in existing.get("history", [])
                ):
                    fields.pop("round")
            set_lane(candidate, lid, fields, now=now, check_rules=False, check_budget=False)
            changed = True
        else:
            if fields.get("kind") != "subagent":
                budget_checks.append((lid, dict(fields), f"Lane {lid}", None))
            add_lane(candidate, fields, now=now, run_dir=run_dir, check_rules=False, check_budget=False)
            changed = True

    # 3. waits
    for item in items_of("waits"):
        bad = sorted(set(item) - WAIT_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown wait fields in sync: {', '.join(bad)}")
        wid = _require_str(item.get("id"), "id", "sync.waits")
        ctx = f"wait {wid}"
        fields = {"id": wid}
        for key, value in item.items():
            if value is None or key == "id":
                continue
            if key in WAIT_STR_FIELDS:
                fields[key] = _require_str(value, key, ctx, allow_empty=(key in ("stage", "note")))
            elif key == "state":
                state = _require_str(value, "state", ctx)
                if state not in WAIT_STATES:
                    raise BoardError(f"unknown Wait state {state}; use one of {', '.join(WAIT_STATES)}")
                fields[key] = state
            elif key == "after":
                fields[key] = _require_str_list(value, "after", ctx)
        if fields.get("log"):
            fields["log"] = os.path.abspath(os.path.expanduser(in_run_dir(run_dir, fields["log"])))
        existing = next((w for w in candidate["waits"] if w.get("id") == wid), None)
        if existing is not None:
            if all(existing.get(k) == v for k, v in fields.items()):
                continue
            set_wait(candidate, wid, fields, now=now)
            changed = True
        else:
            add_wait(candidate, fields, now=now)
            changed = True

    # 4. decisions
    for item in items_of("decisions"):
        bad = sorted(set(item) - DECISION_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown decision fields in sync: {', '.join(bad)}")
        what = _require_str(item.get("what"), "what", "sync.decisions")
        choice = _require_str(item.get("choice"), "choice", "sync.decisions")
        why = _require_str(item.get("why"), "why", "sync.decisions")
        rows = candidate.setdefault("decisions", [])
        if not any(d.get("what") == what and d.get("choice") == choice for d in rows):
            rec = {"what": what, "choice": choice, "why": why}
            if item.get("options") is not None:
                rec["options"] = _require_str(item["options"], "options", "sync.decisions", allow_empty=True)
            rows.append(rec)
            changed = True

    # 5. commits
    for item in items_of("commits"):
        bad = sorted(set(item) - COMMIT_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown commit fields in sync: {', '.join(bad)}")
        repo = _require_str(item.get("repo"), "repo", "sync.commits")
        commit_hash = _require_str(item.get("hash"), "hash", "sync.commits")
        subject = _require_str(item.get("subject"), "subject", "sync.commits")
        abs_repo = os.path.abspath(os.path.expanduser(repo))
        rows = candidate.setdefault("commits", [])
        if not any(c.get("repo") == abs_repo and c.get("hash") == commit_hash for c in rows):
            rows.append({"repo": abs_repo, "hash": commit_hash, "subject": subject})
            changed = True

    # 6. artifacts
    for item in items_of("artifacts"):
        bad = sorted(set(item) - ARTIFACT_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown artifact fields in sync: {', '.join(bad)}")
        lane_id = _require_str(item.get("lane"), "lane", "sync.artifacts")
        path = _require_str(item.get("path"), "path", "sync.artifacts")
        label = _require_str(item.get("label"), "label", "sync.artifacts")
        find(candidate["lanes"], lane_id, "Lane")
        abs_path = os.path.abspath(os.path.expanduser(path))
        rows = candidate.setdefault("artifacts", [])
        if not any(
            a.get("lane") == lane_id and os.path.abspath(resolve(candidate, a.get("path")) or "") == abs_path
            for a in rows
        ):
            rows.append({"lane": lane_id, "path": abs_path, "label": label})
            changed = True

    # 7. asks
    for item in items_of("asks"):
        bad = sorted(set(item) - ASK_SYNC_KEYS)
        if bad:
            raise BoardError(f"unknown ask fields in sync: {', '.join(bad)}")
        aid = _require_str(item.get("id"), "id", "sync.asks")
        ctx = f"ask {aid}"
        meta_fields: dict = {}
        for key in ASK_EDITABLE_STR_FIELDS:
            if item.get(key) is not None:
                meta_fields[key] = _require_str(item[key], key, ctx)
        if item.get("outward") is not None:
            meta_fields["outward"] = _require_bool(item["outward"], "outward", ctx)
        answer = _require_str(item["answer"], "answer", ctx) if item.get("answer") is not None else None
        existing = next((a for a in candidate["asks"] if a.get("id") == aid), None)
        if existing is not None:
            if existing.get("state") == "answered":
                meta_diff = any(existing.get(k) != v for k, v in meta_fields.items())
                ans_diff = answer is not None and existing.get("answer") != answer
                if meta_diff or ans_diff:
                    raise BoardError(f"Ask {aid} is already answered and cannot be modified")
                continue
            # Existing open Ask: allow in-place field updates while preserving completeness
            if meta_fields:
                merged = {**existing, **meta_fields}
                missing = [k for k in ("question", "recommend", "evidence", "blocks") if not merged.get(k)]
                if merged.get("outward"):
                    missing += [k for k in ("recipient", "channel", "draft") if not merged.get(k)]
                if missing:
                    flags = " ".join(f"--{k}" for k in missing)
                    raise BoardError(f"Ask {aid} is missing required fields {flags}")
                if any(existing.get(k) != v for k, v in meta_fields.items()):
                    apply_fields(existing, meta_fields)
                    changed = True
            if answer is not None:
                answer_ask(candidate, aid, answer, now=now)
                changed = True
        else:
            fields = {"id": aid, **meta_fields}
            fields.setdefault("outward", False)
            add_ask(candidate, fields, now=now)
            if answer is not None:
                answer_ask(candidate, aid, answer, now=now)
            changed = True

    # Learn sessions from Worker streams before order-independent cross-lane and budget checks
    learn_sessions(run_dir, candidate)

    # Order-independent cross-lane invariant check (owns overlap, same-session self-review)
    for lane in candidate["lanes"]:
        check_lane_rules(candidate, lane)

    # Order-independent API budget / subscription quota check for every newly started Lane or fix round
    for lid, _orig_fields, what, prev_lane in budget_checks:
        final_lane = find(candidate["lanes"], lid, "Lane")
        if prev_lane is None:
            check_run = {**candidate, "lanes": [l for l in candidate["lanes"] if l["id"] != lid]}
        else:
            lanes_for_check = [
                ({k: v for k, v in l.items() if k != "cost"} if l["id"] == lid else l)
                for l in candidate["lanes"]
            ]
            check_run = {**candidate, "lanes": lanes_for_check}
        check_start(check_run, final_lane, what, prev_lane)

    # Confirm the resulting ledger can be derived cleanly before committing
    try:
        derive(candidate, now=now)
    except Exception as exc:
        raise BoardError(f"sync produced invalid ledger state: {exc}") from exc

    if changed:
        run.clear()
        run.update(candidate)
    return changed


def is_milestone(args: argparse.Namespace) -> bool:
    """Commands that change what the report says; the rest only update the ledger and the index."""
    if args.cmd in ("step", "decision", "artifact", "commit", "ask", "grant", "sync"):
        return True
    if args.cmd in ("lane", "wait") and args.action == "add":
        return True
    if args.cmd == "lane" and args.action == "set":
        return any(
            getattr(args, flag, None) is not None
            for flag in ("state", "note", "result", "result_file", "summary", "summary_file",
                         "round", "evidence", "files", "commits", "cost", "title")
        )
    if args.cmd == "wait" and args.action == "set":
        return any(
            getattr(args, flag, None) is not None
            for flag in ("state", "stage", "note", "title", "log")
        )
    return False


def _main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cwd = os.getcwd()
    try:
        if args.cmd == "init":
            run_dir = init_run(args.objective, cwd, args.run_id, args.orca_run, args.account)
            with ledger_lock(run_dir):
                run = load_run(run_dir)
                run["coordinator_session"] = args.coordinator_session or detect_coordinator()
                for key in ("budget_usd", "quota_stop_percent", "context_handoff_tokens", "session_stale_seconds"):
                    if getattr(args, key) is not None:
                        run[key] = getattr(args, key)
                save_run(run_dir, run, report=True)
            print(run_dir)
            return 0
        if args.cmd == "show" and args.all:
            sys.stdout.write(render_all(load_registry()))
            return 0
        if args.cmd == "reopen":
            archive_dir = resolve_archive_dir(args.run, args.id, cwd)
            with ledger_lock(archive_dir):
                run = load_run(archive_dir)
                sessions = SESSION_READER.read()
                orca = orca_workers(run.get("orca_run")) if run.get("orca_run") else None
                active_dir = reopen_run(archive_dir, sessions=sessions, orca=orca)
            print(active_dir)
            return 0
        run_dir = resolve_run_dir(args.run, cwd)
        if args.cmd == "check-owns":
            lane = find(load_run(run_dir)["lanes"], args.id, "Lane")
            changed, outside = check_owns(lane, args.base)
            if outside:
                print(f"Lane {args.id}: {len(outside)} of {len(changed)} changed files are outside --owns:")
                for path in outside:
                    print(f"  {path}")
                print("Do not integrate these: send them back as a fix round, or widen the spec and `lane set --owns` "
                      "when no other active writer owns them.")
                return 1
            print(f"Lane {args.id}: {len(changed)} changed files, all inside --owns")
            return 0
        if args.cmd == "show":
            show_once(run_dir, args)
            return 0
        if args.cmd == "watch":
            return watch(run_dir, args.timeout, args.interval)
        if args.cmd == "open":
            with ledger_lock(run_dir):
                run = load_run(run_dir)
                sessions = SESSION_READER.read()
                orca = orca_workers(run.get("orca_run")) if run.get("orca_run") else None
                view = derive(run, orca=orca, sessions=sessions)
                view["paused"] = stopped(run_dir)
                write_board(run_dir, view)
            show_once(run_dir, build_parser().parse_args(["show", "--line"]))
            live_url = probe_sideby_panel(run["id"])
            target = live_url or board_path(run_dir)
            where = open_board(target)
            if live_url:
                msgs = {"orca": "已在 Orca 浏览器里打开实时看板", "browser": "已在系统浏览器打开实时看板",
                        "none": "看板没打开；请直接在对话里贴出文字进度（show 的输出），别让主人自己找文件"}
            else:
                msgs = {"orca": "已在 Orca 浏览器里打开静态看板", "browser": "已在系统浏览器打开静态看板",
                        "none": "看板没打开；请直接在对话里贴出文字进度（show 的输出），别让主人自己找文件"}
            print(msgs[where])
            if args.panel and shutil.which("sideby"):
                try:  # the Panel stays up on its own; `sideby ui --background` returns once it is listening
                    subprocess.run(["sideby", "ui", "--background"], capture_output=True, timeout=30)
                    print("已打开 sideby 面板：在「会话」页看谁在做什么、给某个 AI 发消息")
                except (OSError, subprocess.TimeoutExpired):
                    print("sideby 面板没打开；请让主人自己运行 sideby ui")
            return 0 if where != "none" else 3
        run = load_run(run_dir)
        if args.cmd == "close":
            view = derive(run)
            unfinished_steps = [f"步骤 {s.get('id')}({s.get('state') or '?'})" for s in run.get("steps", []) if s.get("state") != "done"]
            blocking = (
                [f"外部等待 {w['id']}" for w in view["running_waits"]]
                + [f"问题 {a['id']}" for a in view["open_asks"]]
                + unfinished_steps
            )
            if blocking and not args.force:
                raise BoardError(f"not closed: {'、'.join(blocking)} still open; settle them (step set / wait set / ask answer) and "
                                 "tell the user what blocks the close, or pass --force when the user asked to close anyway")
            print(close_run(run_dir, run))
            return 0
        need_save = True
        if args.cmd == "sync":
            raw = _read_utf8_field(args.file, "--file") if args.file else sys.stdin.read()
            if not raw.strip():
                raise BoardError("sync expects a JSON object via --file or stdin")
            try:
                payload = json.loads(raw)
            except ValueError as exc:
                raise BoardError(f"sync payload is not valid JSON: {exc}") from exc
            need_save = sync_run(run_dir, run, payload)
        elif args.cmd == "run":
            if args.coordinator_session is None and args.account is None and args.budget_usd is None and args.quota_stop_percent is None:
                raise BoardError("run set needs --coordinator-session, --account, --budget-usd or --quota-stop-percent")
            if args.quota_stop_percent is not None:
                run["quota_stop_percent"] = args.quota_stop_percent
            if args.coordinator_session is not None:
                run["coordinator_session"] = args.coordinator_session
            if args.account is not None:
                run["coordinator"] = args.account
            if args.budget_usd is not None:
                run["budget_usd"] = args.budget_usd
        elif args.cmd == "lane":
            fields = lane_fields(args)
            if fields.get("output"):
                fields["output"] = in_run_dir(run_dir, fields["output"])
            for flag, key in (("result_file", "result"), ("summary_file", "summary")):
                if getattr(args, flag):
                    fields[key] = _read_utf8_field(getattr(args, flag), f"--{flag.replace('_', '-')}")
            lane = add_lane(run, fields, run_dir=run_dir) if args.action == "add" else set_lane(run, args.id, fields)
            if lane["state"] == "done" and lane.get("summary") is None and lane.get("result") is None and not lane.get("output"):
                print(f"dispatch_board: warning: {lane['id']} is done but has no result. Add one: lane set --id {lane['id']} --summary-file <summary>, "
                      "otherwise the Board only says “完成”; register subagents with lane add before dispatch too", file=sys.stderr)
        elif args.cmd in ("step", "decision", "artifact", "commit"):
            record = {k: v for k, v in vars(args).items() if k not in ("run", "cmd", "action") and v is not None}
            rows = run.setdefault({"step": "steps", "decision": "decisions", "artifact": "artifacts", "commit": "commits"}[args.cmd], [])
            if args.cmd == "step":
                if args.action == "set":
                    apply_fields(find(rows, args.id, "Step"), record)
                else:
                    if not args.title or not args.state:
                        raise BoardError("step add requires --title and --state")
                    if any(row["id"] == args.id for row in rows):
                        raise BoardError("Step exists; use step set")
                    rows.append(record)
            else:
                if args.cmd == "artifact":
                    find(run["lanes"], args.lane, "Lane")
                    record["path"] = os.path.abspath(os.path.expanduser(args.path))
                if args.cmd == "commit":
                    record["repo"] = os.path.abspath(os.path.expanduser(args.repo))
                rows.append(record)
        elif args.cmd == "wait":
            fields = {k: getattr(args, k) for k in ("id", "title", "stage", "log", "note", "state", "after") if getattr(args, k) is not None}
            if fields.get("log"):
                fields["log"] = in_run_dir(run_dir, fields["log"])
            (add_wait(run, fields) if args.action == "add" else set_wait(run, args.id, fields))
        elif args.cmd == "ask":
            if args.action == "add":
                fields = {k: getattr(args, k) for k in ("id", "question", "recommend", "evidence", "blocks", "recipient", "channel", "draft", "lane") if getattr(args, k)}
                fields["outward"] = args.outward
                add_ask(run, fields)
            else:
                if not args.answer:
                    raise BoardError("pass --answer with the user's reply")
                answer_ask(run, args.id, args.answer)
        elif args.cmd == "grant":
            add_grant(run, args.scope, args.words, args.outward)
        sessions = SESSION_READER.read()
        orca = orca_workers(run.get("orca_run")) if run.get("orca_run") else None
        if need_save:
            save_run(run_dir, run, report=is_milestone(args), sessions=sessions, orca=orca,
                     learn=(args.cmd != "sync"))
        else:
            # Pure idempotent sync replay: keep run.json & timestamps intact, while healing
            # Board HTML and session-index if an earlier publish failed after run.json wrote.
            if run.get("state") != "closed":
                heal_view = derive(run, orca=orca, sessions=sessions)
                heal_view["paused"] = stopped(run_dir)
                write_board(run_dir, heal_view)
            rebuild_index()
        view = derive(run, orca=orca, sessions=sessions)
        view["paused"] = stopped(run_dir)
        print(state_line(view, existing_board(run_dir)))
        if (args.cmd in ("lane", "ask") and args.action in ("add", "set") or args.cmd == "sync") and (hint := next_step_hint(run_dir, view)):
            print(hint)
        return 0
    except BoardError as exc:
        print(f"dispatch_board: {exc}", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd in ("init", "show", "open", "watch", "reopen"):  # watch sleeps; reopen locks archive_dir itself
        return _main(argv)
    try:
        run_dir = resolve_run_dir(args.run, os.getcwd())
        with ledger_lock(run_dir):
            return _main(argv)
    except (BoardError, OSError) as exc:
        print(f"dispatch_board: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
