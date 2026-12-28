#!/usr/bin/env python3
"""Tests for worktree_flow.py: real temporary git repositories, hosts and Orca faked in-process."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent / "worktree_flow.py"
SPEC = importlib.util.spec_from_file_location("worktree_flow", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
WT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WT)
REAL_PROCESS_CWDS = WT.process_cwds  # Base patches it out; the in-use tests need the real one

OLD = time.time() - 30 * 86400
ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def sh(*args: str, cwd: str, date: float = OLD) -> str:
    stamp = f"@{int(date)} +0000"
    env = {**os.environ, **ENV, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
    return subprocess.run(args, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


class Repo:
    """A main repository with one old commit; worktrees are aged to look idle unless told otherwise."""

    def __init__(self, base: Path, name: str = "app"):
        self.path = str(base / name)
        os.makedirs(self.path)
        sh("git", "init", "-q", "-b", "main", cwd=self.path)
        Path(self.path, "a.txt").write_text("a")
        sh("git", "add", ".", cwd=self.path)
        sh("git", "commit", "-qm", "init", cwd=self.path)

    def worktree(self, name: str, *, branch: bool = True, idle: bool = True) -> str:
        wt = str(Path(self.path) / ".worktrees" / name)
        if branch:
            sh("git", "worktree", "add", "-q", "-b", name, wt, cwd=self.path)
        else:
            sh("git", "worktree", "add", "-q", "--detach", wt, cwd=self.path)
        if idle:
            self.age(wt)
        return wt

    def commit(self, wt: str, name: str, text: str = "x", msg: str = "") -> str:
        Path(wt, name).write_text(text)
        sh("git", "add", name, cwd=wt)
        sh("git", "commit", "-qm", msg or "add " + name, cwd=wt)
        return sh("git", "rev-parse", "HEAD", cwd=wt).strip()

    def squash_into_main(self, branch: str) -> None:
        """Land a branch the way a squash merge does: same content, new commit, no ancestry."""
        sh("git", "merge", "--squash", "-q", branch, cwd=self.path)
        sh("git", "commit", "-qm", "squash " + branch, cwd=self.path)

    @staticmethod
    def age(wt: str, when: float = OLD) -> None:
        gitdir = sh("git", "rev-parse", "--absolute-git-dir", cwd=wt).strip()
        for p in (Path(gitdir) / "logs" / "HEAD", Path(gitdir) / "index"):
            if p.exists():
                os.utime(p, (when, when))


def by_path(report: dict) -> dict:
    return {w["path"]: w for r in report["repos"] for w in r["worktrees"]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(os.path.realpath(self.tmp.name))
        patches = [mock.patch.dict(os.environ, {"WORKTREE_FLOW_ORCA": "", "XDG_CONFIG_HOME": str(self.base / "cfg"),
                                                "XDG_STATE_HOME": str(self.base / "state")}),
                   mock.patch.object(WT, "process_cwds", return_value=[]),
                   mock.patch.object(WT, "host_login", return_value=None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Repo(self.base)

    def scan(self, **kw) -> dict:
        return WT.scan([self.repo.path], kw.pop("days", 7), remote=kw.pop("remote", False),
                       use_orca=kw.pop("use_orca", False), **kw)


class ScanTests(Base):
    def test_idle_clean_worktree_is_removable_and_main_is_never_listed(self):
        wt = self.repo.worktree("idle")
        report = self.scan()
        rows = by_path(report)
        self.assertEqual(list(rows), [wt])
        self.assertTrue(rows[wt]["removable"], rows[wt]["blockers"])
        self.assertEqual(report["summary"]["removable"], 1)

    def test_parallel_scan_matches_serial_order_and_results(self):
        other = Repo(self.base, "other")
        mine = [self.repo.worktree(f"w{i}", idle=i % 2 == 0) for i in range(6)]
        theirs = [other.worktree(f"o{i}") for i in range(3)]
        Path(mine[1], "new.txt").write_text("x")
        repos = [self.repo.path, other.path]
        with mock.patch.object(WT, "SCAN_WORKERS", 4):
            report = WT.scan(repos, 7, remote=False, use_orca=False)
        serial = [WT.scan_repo(r, {}, report["generatedAt"], 7, False, False) for r in repos]
        self.assertEqual([r["path"] for r in report["repos"]], repos)
        self.assertEqual([[w["path"] for w in r["worktrees"]] for r in report["repos"]], [mine, theirs])
        strip = lambda rs: [[{k: v for k, v in w.items() if k not in ("ageDays",)} for w in r["worktrees"]] for r in rs]
        self.assertEqual(strip(report["repos"]), strip(serial))

    def test_recent_activity_blocks_removal(self):
        wt = self.repo.worktree("busy", idle=False)
        self.assertEqual(by_path(self.scan())[wt]["blockers"], ["recent"])

    def test_threshold_follows_days(self):
        wt = self.repo.worktree("idle")
        self.assertIn("recent", by_path(self.scan(days=60))[wt]["blockers"])

    def test_uncommitted_changes_block_and_count_as_activity(self):
        wt = self.repo.worktree("dirty")
        Path(wt, "new.txt").write_text("x")
        os.utime(Path(wt, "new.txt"), (OLD, OLD))
        row = by_path(self.scan())[wt]
        self.assertEqual(row["blockers"], ["dirty"])
        self.assertEqual(row["dirty"], 1)
        Path(wt, "new.txt").write_text("y")  # fresh edit
        self.assertEqual(by_path(self.scan())[wt]["blockers"], ["dirty", "recent"])

    def test_scanning_does_not_make_a_worktree_look_active(self):
        wt = self.repo.worktree("idle")
        self.scan()
        self.assertTrue(by_path(self.scan())[wt]["removable"])

    def test_missing_folder_is_pruned_and_dry_run_only_reports(self):
        wt = self.repo.worktree("gone")
        subprocess.run(["rm", "-rf", wt], check=True)
        report = self.scan(dry_run=True)
        self.assertEqual(report["repos"][0]["pruned"], ["gone"])
        self.assertEqual(by_path(report)[wt]["blockers"], ["missing"])
        report = self.scan()
        self.assertEqual(report["repos"][0]["pruned"], ["gone"])
        self.assertEqual(by_path(self.scan()), {})

    def test_detached_head_needs_a_ref(self):
        saved = self.repo.worktree("saved", branch=False)
        self.assertTrue(by_path(self.scan())[saved]["removable"])
        orphan = self.repo.worktree("orphan", branch=False)
        Path(orphan, "b.txt").write_text("b")
        sh("git", "add", ".", cwd=orphan)
        sh("git", "commit", "-qm", "only here", cwd=orphan)
        Repo.age(orphan)
        self.assertEqual(by_path(self.scan())[orphan]["blockers"], ["unsaved-head"])

    def test_locked_worktree_is_kept(self):
        wt = self.repo.worktree("locked")
        sh("git", "worktree", "lock", wt, cwd=self.repo.path)
        self.assertIn("locked", by_path(self.scan())[wt]["blockers"])

    def test_orca_pin_blocks_and_orca_activity_counts(self):
        wt = self.repo.worktree("idle")
        fake = {os.path.realpath(wt): {"pinned": True, "activity": 0.0}}
        with mock.patch.object(WT, "orca_worktrees", return_value=fake):
            self.assertEqual(by_path(self.scan(use_orca=True))[wt]["blockers"], ["pinned"])
        fake = {os.path.realpath(wt): {"pinned": False, "activity": time.time()}}
        with mock.patch.object(WT, "orca_worktrees", return_value=fake):
            self.assertEqual(by_path(self.scan(use_orca=True))[wt]["blockers"], ["recent"])

    def test_branch_deletable_only_when_landed_in_default(self):
        landed = self.repo.worktree("landed")
        self.repo.commit(landed, "l.txt")
        self.repo.squash_into_main("landed")
        open_ = self.repo.worktree("open")
        self.repo.commit(open_, "o.txt")
        for wt in (landed, open_):
            Repo.age(wt)
        # A merged request alone never makes a branch deletable (R1): only its Landing state does.
        with mock.patch.object(WT, "request_states", side_effect=lambda repo, bs, since=0: {b: {"state": "merged", "url": None} for b in bs}):
            rows = by_path(self.scan(remote=True))
        self.assertEqual(rows[landed]["landing"], "in-default")
        self.assertTrue(rows[landed]["branchDeletable"])
        self.assertEqual(rows[open_]["landing"], "in-progress")
        self.assertFalse(rows[open_]["branchDeletable"])

    def test_unknown_host_means_unknown_request(self):
        wt = self.repo.worktree("idle")
        self.assertEqual(by_path(self.scan(remote=True))[wt]["request"]["state"], "unknown")


class RemoveTests(Base):
    def test_dry_run_changes_nothing(self):
        wt = self.repo.worktree("idle")
        res = WT.remove([wt], 7, delete_branch=False, use_orca=False, yes=False)
        self.assertTrue(res["dryRun"])
        self.assertTrue(res["results"][0]["wouldRemove"])
        self.assertTrue(os.path.isdir(wt))

    def test_remove_keeps_the_branch_by_default(self):
        wt = self.repo.worktree("idle")
        res = WT.remove([wt], 7, delete_branch=False, use_orca=False, yes=True)
        self.assertTrue(res["results"][0]["removed"])
        self.assertFalse(os.path.exists(wt))
        self.assertIn("idle", sh("git", "branch", "--list", "idle", cwd=self.repo.path))

    def test_remove_rechecks_and_refuses_dirty_or_recent(self):
        dirty = self.repo.worktree("dirty")
        Path(dirty, "x.txt").write_text("x")
        busy = self.repo.worktree("busy", idle=False)
        res = WT.remove([dirty, busy, str(self.base / "nope")], 7, delete_branch=False, use_orca=False, yes=True)
        self.assertEqual(res["failed"], 3)
        self.assertTrue(os.path.isdir(dirty) and os.path.isdir(busy))
        self.assertIn("dirty", res["results"][0]["error"])
        self.assertIn("recent", res["results"][1]["error"])

    def test_main_worktree_is_never_removed(self):
        res = WT.remove([self.repo.path], 0, delete_branch=False, use_orca=False, yes=True)
        self.assertEqual(res["failed"], 1)
        self.assertTrue(os.path.isdir(self.repo.path))

    def test_branch_deleted_only_when_in_default(self):
        merged = self.repo.worktree("merged")
        self.repo.commit(merged, "m.txt")
        self.repo.squash_into_main("merged")
        Repo.age(merged)
        opened = self.repo.worktree("opened")
        self.repo.commit(opened, "o.txt")
        Repo.age(opened)
        with mock.patch.object(WT, "request_states",
                               side_effect=lambda repo, bs, since=0: {b: {"state": "merged", "url": None} for b in bs}):
            res = WT.remove([merged, opened], 7, delete_branch=True, use_orca=False, yes=True)
        r1, r2 = res["results"]
        self.assertTrue(r1["removed"] and r1["branchDeleted"])
        self.assertTrue(r2["removed"] and not r2["branchDeleted"])
        self.assertIn("not in-default or in-parent", r2["branchError"])
        branches = sh("git", "branch", "--format=%(refname:short)", cwd=self.repo.path).split()
        self.assertNotIn("merged", branches)
        self.assertIn("opened", branches)


class AllowRecentTests(Base):
    def remove(self, wt, **kw):
        return WT.remove([wt], 7, kw.pop("delete_branch", False), kw.pop("use_orca", False),
                         kw.pop("yes", True), allow_recent=True)["results"][0]

    def test_recent_requires_opt_in_and_keeps_branch(self):
        wt = self.repo.worktree("recent", idle=False)
        self.assertEqual(by_path(self.scan())[wt]["blockers"], ["recent"])
        self.assertEqual(WT.remove([wt], 7, False, False, True)["failed"], 1)
        self.assertTrue(self.remove(wt, yes=False)["wouldRemove"])
        self.assertTrue(Path(wt).exists())
        self.assertTrue(self.remove(wt)["removed"])
        self.assertFalse(Path(wt).exists())
        self.assertIn("recent", sh("git", "branch", "--list", "recent", cwd=self.repo.path))

    def test_other_blockers_still_refuse_with_recent(self):
        for blocker in ("dirty", "ignored", "unsaved-head", "locked", "pinned", "unreadable"):
            with self.subTest(blocker=blocker):
                wt = self.repo.worktree(blocker, idle=False, branch=blocker != "unsaved-head")
                if blocker == "dirty":
                    Path(wt, "a.txt").write_text("keep edit")
                if blocker == "ignored":
                    Path(self.repo.path, ".git/info/exclude").write_text("local-data/\n")
                    Path(wt, "local-data").mkdir()
                    Path(wt, "local-data/notes.txt").write_text("keep data")
                if blocker == "unsaved-head":
                    sh("git", "commit", "--allow-empty", "-qm", "only here", cwd=wt)
                if blocker == "locked":
                    sh("git", "worktree", "lock", wt, cwd=self.repo.path)
                orca = {wt: {"pinned": blocker == "pinned", "activity": time.time()}}
                original = WT.dirty_paths
                with mock.patch.object(WT, "orca_worktrees", return_value=orca), mock.patch.object(
                        WT, "dirty_paths", side_effect=lambda path: None if blocker == "unreadable" else original(path)):
                    row = by_path(self.scan(use_orca=True))[wt]
                    self.assertIn(blocker, row["blockers"])
                    self.assertIn("recent", row["blockers"])
                    result = self.remove(wt, use_orca=True)
                self.assertIn(blocker, result["error"])
                self.assertFalse(result["removed"])
                self.assertTrue(Path(wt).exists())

    def test_main_missing_and_locked_alone_refuse(self):
        self.assertFalse(self.remove(self.repo.path)["removed"])
        self.assertFalse(self.remove(str(self.base / "missing"))["removed"])
        wt = self.repo.worktree("locked")
        sh("git", "worktree", "lock", wt, cwd=self.repo.path)
        self.assertEqual(by_path(self.scan())[wt]["blockers"], ["locked"])
        self.assertIn("locked", self.remove(wt)["error"])

    def test_rescan_changes_to_stale_or_dirty(self):
        stale = self.repo.worktree("stale", idle=False)
        dirty = self.repo.worktree("dirty", idle=False)
        self.assertEqual(by_path(self.scan())[stale]["blockers"], ["recent"])
        Repo.age(stale)
        Path(dirty, "new.txt").write_text("keep me")
        self.assertTrue(self.remove(stale)["removed"])
        self.assertIn("dirty", self.remove(dirty)["error"])
        self.assertEqual(Path(dirty, "new.txt").read_text(), "keep me")

    def test_change_during_request_lookup_refuses(self):
        for ignored in (False, True):
            with self.subTest(ignored=ignored):
                wt = self.repo.worktree("late" + str(ignored), idle=False)
                Path(self.repo.path, ".git/info/exclude").write_text(".env\n")
                target = Path(wt, ".env" if ignored else "new.txt")
                def late(repo, branches, since=0):
                    target.write_text("keep me")
                    return {b: {"state": "merged", "url": None} for b in branches}
                with mock.patch.object(WT, "request_states", side_effect=late):
                    result = self.remove(wt, delete_branch=True)
                self.assertEqual(result["error"], "not removable: changed since it was checked")
                self.assertEqual(target.read_text(), "keep me")

    def test_branch_deletion_follows_landing_not_request(self):
        for state, landed, deleted in (("open", True, True), ("unknown", True, True),
                                       ("merged", False, False), ("closed", False, False)):
            with self.subTest(state=state, landed=landed):
                name = state + str(landed)
                wt = self.repo.worktree(name, idle=False)
                self.repo.commit(wt, name + ".txt")
                if landed:
                    self.repo.squash_into_main(name)
                with mock.patch.object(WT, "request_states", return_value={name: {"state": state, "url": None}}):
                    result = self.remove(wt, delete_branch=True)
                self.assertTrue(result["removed"])
                self.assertEqual(result["branchDeleted"], deleted)
                exists = bool(sh("git", "branch", "--list", name, cwd=self.repo.path).strip())
                self.assertEqual(exists, not deleted)

    def test_cli_flag_and_empty_paths(self):
        wt = self.repo.worktree("cli", idle=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):  # in-process: process_cwds stays patched, no real lsof
            rc = WT.main(["--no-orca", "--json", "remove", wt, "--allow-recent", "--yes"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertTrue(json.loads(out.getvalue())["results"][0]["removed"])
        self.assertEqual(WT.remove([], 7, False, False, True, allow_recent=True)["results"], [])


class SafetyContractTests(Base):
    def ignored_worktree(self, name, paths):
        exclude = Path(self.repo.path, ".git", "info", "exclude")
        exclude.write_text(".env\nnode_modules/\n*.log\n.husky/_/\nsrc/generated/\nlocal-assets/\nbuild/\n")
        wt = self.repo.worktree(name)
        for path in paths:
            target = Path(wt, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("test")
        return wt

    def test_ignored_env_blocks_scan_and_remove(self):
        wt = self.ignored_worktree("env", [".env"])
        row = by_path(self.scan())[wt]
        self.assertEqual(row["ignored"], 1)
        self.assertEqual(row["ignoredFiles"], [".env"])
        self.assertEqual(row["dirtyFiles"], [])
        self.assertEqual(row["blockers"], ["ignored"])
        res = WT.remove([wt], 7, False, False, True)["results"][0]
        self.assertIn("ignored", res["error"])
        self.assertTrue(Path(wt, ".env").exists())

    def test_regenerable_ignored_paths_do_not_block(self):
        wt = self.ignored_worktree("cache", ["node_modules/pkg/index.js", "debug.log"])
        row = by_path(self.scan())[wt]
        self.assertEqual(row["ignoredFiles"], [])
        self.assertEqual(row["ignored"], 0)
        self.assertTrue(row["removable"])

    def test_tool_generated_paths_do_not_block(self):
        wt = self.ignored_worktree("gen", [".husky/_/pre-commit", "src/generated/index.json"])
        row = by_path(self.scan())[wt]
        self.assertEqual((row["ignored"], row["removable"]), (0, True))

    def test_config_adds_regenerable_names_and_prefixes(self):
        wt = self.ignored_worktree("cfg", ["local-assets/a.png"])
        self.assertEqual(by_path(self.scan())[wt]["ignored"], 1)
        saved = (set(WT.REGENERABLE_DIRS), set(WT.REGENERABLE_PREFIXES))
        try:
            WT.add_regenerable(["local-assets/"])
            self.assertEqual(by_path(self.scan())[wt]["ignored"], 0)
        finally:
            WT.REGENERABLE_DIRS.clear(); WT.REGENERABLE_DIRS.update(saved[0])
            WT.REGENERABLE_PREFIXES.clear(); WT.REGENERABLE_PREFIXES.update(saved[1])

    def test_secrets_inside_regenerable_folders_still_block(self):
        wt = self.ignored_worktree("sec", ["build/.env", "src/generated/deploy.pem", "build/app.js"])
        row = by_path(self.scan())[wt]
        self.assertEqual(sorted(row["ignoredFiles"]), ["build/.env", "src/generated/deploy.pem"])
        self.assertIn("ignored", row["blockers"])

    def test_secrets_in_dependency_folders_do_not_block(self):
        wt = self.ignored_worktree("dep", ["node_modules/pkg/.env"])
        self.assertTrue(by_path(self.scan())[wt]["removable"])

    def test_regenerable_config_must_be_a_list(self):
        with self.assertRaises(SystemExit):
            WT.add_regenerable("generated")

    def test_remove_rechecks_ignored_files_right_before_deleting(self):
        wt = self.ignored_worktree("late", [])
        def late_env(repo, names, since=0):
            Path(wt, ".env").write_text("SECRET")
            return {n: {"state": "merged", "url": None} for n in names}
        with mock.patch.object(WT, "request_states", side_effect=late_env):
            res = WT.remove([wt], 7, delete_branch=True, use_orca=False, yes=True)["results"][0]
        self.assertEqual(res.get("error"), "not removable: changed since it was checked")
        self.assertFalse(res["removed"])
        self.assertTrue(Path(wt, ".env").exists())

    def pushed_worktree(self):
        remote = str(self.base / "remote.git")
        sh("git", "init", "--bare", "-q", remote, cwd=self.repo.path)
        sh("git", "remote", "add", "origin", remote, cwd=self.repo.path)
        wt = self.repo.worktree("topic")
        self.repo.commit(wt, "topic.txt", msg="published")
        sh("git", "push", "-qu", "origin", "topic", cwd=wt)
        Repo.age(wt)
        return wt

    @staticmethod
    def done(repo, branches, since=0):
        return {b: {"state": "merged", "url": None} for b in branches}

    def test_pushed_and_unsaved_branch_and_unpushed(self):
        wt = self.pushed_worktree()
        with mock.patch.object(WT, "request_states", side_effect=self.done):
            row = by_path(self.scan(remote=True))[wt]
            self.assertTrue(row["branchSaved"])
            self.assertTrue(row["saved"])  # its own non-mr remote branch keeps it
            self.assertEqual(row["unpushed"], 0)
            self.assertEqual(row["subject"], "published")
            self.assertEqual(row["shortHead"], row["head"][:7])
            self.repo.commit(wt, "local.txt", msg="local only")
            Repo.age(wt)
            row = by_path(self.scan(remote=True))[wt]
        self.assertFalse(row["branchSaved"])
        self.assertFalse(row["saved"])
        self.assertFalse(row["branchDeletable"])  # merged request, but not Landed
        self.assertTrue(row["removable"])
        self.assertEqual(row["unpushed"], 1)

    def test_unpushed_is_null_without_remote_refs(self):
        wt = self.repo.worktree("topic")
        self.assertIsNone(by_path(self.scan())[wt]["unpushed"])

    def test_remove_rechecks_landing_right_before_deleting_the_branch(self):
        wt = self.repo.worktree("topic")
        self.repo.commit(wt, "t.txt")
        before = sh("git", "rev-parse", "main", cwd=self.repo.path).strip()
        self.repo.squash_into_main("topic")
        Repo.age(wt)
        real, calls = WT.landing, []

        def first_then_unland(ctx, branch, has_worktree, ref=None):
            got = real(ctx, branch, has_worktree, ref)
            calls.append(got["state"])
            if len(calls) == 1:  # after remove()'s own check, before the deletion re-check
                sh("git", "reset", "-q", "--hard", before, cwd=ctx.repo)
            return got

        with mock.patch.object(WT, "request_states", side_effect=self.done), \
                mock.patch.object(WT, "landing", side_effect=first_then_unland):
            res = WT.remove([wt], 7, True, False, True)["results"][0]
        self.assertEqual(calls[0], "in-default")
        self.assertEqual(len(calls), 2)
        self.assertTrue(res["removed"])
        self.assertFalse(res["branchDeleted"])
        self.assertIn("not in-default or in-parent; kept", res["branchError"])
        self.assertTrue(sh("git", "branch", "--list", "topic", cwd=self.repo.path).strip())

    def test_archive_ref_is_written_before_deleting_an_unsaved_branch(self):
        wt = self.repo.worktree("topic")
        tip = self.repo.commit(wt, "t.txt")
        self.repo.squash_into_main("topic")  # squash: the branch's own commit is on no other ref
        Repo.age(wt)
        dry = WT.remove([wt], 7, True, False, False)["results"][0]
        self.assertTrue(dry["wouldDeleteBranch"] and dry["wouldArchive"])
        res = WT.remove([wt], 7, True, False, True)["results"][0]
        self.assertTrue(res["removed"] and res["branchDeleted"])
        ref = res["archive"]
        self.assertRegex(ref, r"^refs/archive/\d{4}-\d{2}-\d{2}/topic-" + tip[:7] + "$")
        self.assertEqual(sh("git", "rev-parse", ref, cwd=self.repo.path).strip(), tip)
        self.assertFalse(sh("git", "branch", "--list", "topic", cwd=self.repo.path).strip())

    def test_path_samples_counts_rename_and_status_call_budget(self):
        wt = self.ignored_worktree("samples", [".env"])
        sh("git", "mv", "a.txt", "renamed.txt", cwd=wt)
        for n in range(12):
            Path(wt, "file-%02d" % n).write_text("test")
        with mock.patch.object(WT, "run", wraps=WT.run) as run:
            row = by_path(self.scan())[wt]
        self.assertEqual(row["dirty"], 13)
        self.assertEqual(len(row["dirtyFiles"]), 10)
        self.assertIn("renamed.txt", row["dirtyFiles"])
        calls = [c.args[0] for c in run.call_args_list if wt in c.args[0]]
        self.assertLessEqual(len(calls), 6)  # previous four calls plus saved-ref and unpushed checks
        statuses = [c for c in calls if "status" in c]
        self.assertEqual(len(statuses), 1)
        self.assertIn("--no-optional-locks", statuses[0])
        self.assertIn("--ignored=matching", statuses[0])

    def test_missing_and_unreadable_facts_are_safe(self):
        wt = self.repo.worktree("missing")
        with mock.patch.object(WT, "dirty_paths", return_value=None):
            self.assertIn("unreadable", by_path(self.scan())[wt]["blockers"])
        with mock.patch.object(WT.os.path, "isdir", return_value=False):
            row = WT.assess({"path": wt, "branch": "missing"}, {}, time.time(), 7)
        for key, value in {"shortHead": "", "subject": "", "dirtyFiles": [], "ignored": 0,
                           "ignoredFiles": [], "branchSaved": False, "unpushed": None,
                           "liveTerminals": 0, "commitTime": 0, "upstream": None}.items():
            self.assertEqual(row[key], value)
        self.assertIn("dirMismatch", row)  # every documented JSON fact exists for a missing folder too


class LandingTests(Base):
    def ctx(self, **kw):
        return WT.RepoCtx(self.repo.path, **kw)

    def land(self, branch, has_worktree=True):
        return WT.landing(self.ctx(), branch, has_worktree)

    def test_squash_landed_branch_is_in_default_and_pinned(self):
        wt = self.repo.worktree("feat/a")
        self.repo.commit(wt, "a1.txt")
        self.repo.commit(wt, "a2.txt")
        self.assertEqual(self.land("feat/a")["state"], "in-progress")
        self.repo.squash_into_main("feat/a")
        got = self.land("feat/a")
        self.assertEqual((got["state"], got["targets"]["main"]), ("in-default", "noop"))
        self.assertFalse(got["saved"])  # the squash left the branch's own commits on no other ref
        main = sh("git", "rev-parse", "main", cwd=self.repo.path).strip()
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/a.landed"), main)
        # Later default-branch edits to the same file break merge-tree's noop; the pin still holds.
        Path(self.repo.path, "a1.txt").write_text("changed later")
        sh("git", "commit", "-qam", "later edit", cwd=self.repo.path)
        self.assertEqual(self.land("feat/a")["state"], "in-default")

    def test_merge_commit_with_conflict_resolution_is_not_equivalent(self):
        Path(self.repo.path, "b.txt").write_text("b")
        sh("git", "add", ".", cwd=self.repo.path)
        sh("git", "commit", "-qm", "b", cwd=self.repo.path)
        wt = self.repo.worktree("feat/m")
        b1 = self.repo.commit(wt, "b.txt", "b1", "change b")
        Path(self.repo.path, "a.txt").write_text("main")
        sh("git", "commit", "-qam", "main changes a", cwd=self.repo.path)
        sh("git", "merge", "-q", "--no-commit", "main", cwd=wt)
        Path(wt, "a.txt").write_text("resolved")  # content that exists only in the merge commit
        sh("git", "commit", "-qam", "merge main", cwd=wt)
        sh("git", "cherry-pick", b1, cwd=self.repo.path)  # every non-merge commit is now on main
        got = self.land("feat/m")
        self.assertNotIn(got["targets"]["main"], ("equiv", "noop"))
        self.assertNotEqual(got["state"], "in-default")

    def test_no_own_commits_is_in_progress(self):
        self.repo.worktree("feat/empty")
        got = self.land("feat/empty")
        self.assertEqual((got["state"], got.get("why")), ("in-progress", "no own commits"))
        sh("git", "branch", "feat/idle", cwd=self.repo.path)
        self.assertEqual(self.land("feat/idle", has_worktree=False)["state"], "in-progress")

    def test_revert_on_default_needs_review_and_clears_pin(self):
        wt = self.repo.worktree("feat/r")
        self.repo.commit(wt, "r.txt", msg="add r")
        sh("git", "merge", "-q", "--no-ff", "-m", "merge feat/r", "feat/r", cwd=self.repo.path)
        self.assertEqual(self.land("feat/r")["state"], "in-default")
        self.assertTrue(WT.cfg_get(self.repo.path, "branch.feat/r.landed"))
        sh("git", "revert", "--no-edit", "-m", "1", "HEAD", cwd=self.repo.path)  # Revert "merge feat/r"
        got = self.land("feat/r")
        self.assertEqual(got["state"], "needs-review")
        self.assertIsNone(WT.cfg_get(self.repo.path, "branch.feat/r.landed"))

    def fast_forward_then_revert(self, name, unrelated):
        wt = self.repo.worktree(name)
        r1 = self.repo.commit(wt, name.replace("/", "-") + ".txt", msg="add " + name)
        sh("git", "merge", "-q", "--ff-only", name, cwd=self.repo.path)  # git's default when it can
        self.assertEqual(self.land(name)["state"], "in-default")
        self.assertTrue(WT.cfg_get(self.repo.path, f"branch.{name}.landed"))
        if unrelated:
            Path(self.repo.path, "other.txt").write_text("other")
            sh("git", "add", "other.txt", cwd=self.repo.path)
            sh("git", "commit", "-qm", "unrelated", cwd=self.repo.path)
        sh("git", "revert", "--no-edit", r1, cwd=self.repo.path)
        Repo.age(wt)
        return wt

    def assert_reverted(self, name, wt):
        got = self.land(name)
        self.assertEqual(got["state"], "needs-review")
        self.assertIn("main", got["reverted"])
        self.assertIsNone(WT.cfg_get(self.repo.path, f"branch.{name}.landed"))
        self.assertFalse(by_path(self.scan())[wt]["branchDeletable"])

    def test_fast_forward_then_revert_needs_review(self):
        wt = self.fast_forward_then_revert("feat/ff", unrelated=False)
        self.assert_reverted("feat/ff", wt)

    def test_fast_forward_then_unrelated_commit_then_revert_needs_review(self):
        wt = self.fast_forward_then_revert("feat/ff2", unrelated=True)
        self.assert_reverted("feat/ff2", wt)

    def test_fast_forward_revert_without_reflog_still_seen(self):
        wt = self.fast_forward_then_revert("feat/ff3", unrelated=True)
        sh("git", "reflog", "expire", "--expire=now", "--all", cwd=self.repo.path)
        self.assertTrue(WT.cfg_get(self.repo.path, "branch.feat/ff3.landed"))  # pinned before the revert
        self.assert_reverted("feat/ff3", wt)
        # With neither reflog nor pin the tip on main's first-parent line reads as "no own commits":
        # in-progress, which is never deletable.
        self.assertEqual(self.land("feat/ff3")["state"], "in-progress")
        self.assertFalse(by_path(self.scan())[wt]["branchDeletable"])

    def test_mr_branches_are_not_saved(self):
        remote = str(self.base / "remote.git")
        sh("git", "init", "--bare", "-q", remote, cwd=self.repo.path)
        sh("git", "remote", "add", "origin", remote, cwd=self.repo.path)
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        wt = self.repo.worktree("feat/s")
        self.repo.commit(wt, "s.txt")
        sh("git", "push", "-q", "origin", "feat/s:mr/test/feat/s", cwd=wt)
        sh("git", "fetch", "-q", "origin", cwd=self.repo.path)
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/remotes/origin/mr/test/feat/s"))
        self.assertFalse(self.land("feat/s")["saved"])
        self.assertTrue(WT.head_saved(self.repo.path, "feat/s"))  # the old check would call it saved
        sh("git", "push", "-q", "origin", "feat/s", cwd=wt)
        sh("git", "fetch", "-q", "origin", cwd=self.repo.path)
        self.assertTrue(self.land("feat/s")["saved"])

    def test_in_test_and_sub_branch_in_parent(self):
        sh("git", "branch", "test", cwd=self.repo.path)
        wt = self.repo.worktree("feat/t")
        self.repo.commit(wt, "t.txt")
        tw = str(self.base / "testwt")
        sh("git", "worktree", "add", "-q", tw, "test", cwd=self.repo.path)
        sh("git", "merge", "-q", "--no-ff", "-m", "to test", "feat/t", cwd=tw)
        self.assertEqual(self.land("feat/t")["state"], "in-test")
        integ = self.repo.worktree("feat/topic")
        self.repo.commit(integ, "i.txt")
        sub = self.repo.worktree("feat/topic-part")
        sh("git", "reset", "-q", "--hard", "feat/topic", cwd=sub)
        self.repo.commit(sub, "p.txt")
        sh("git", "config", "branch.feat/topic-part.parent", "feat/topic", cwd=self.repo.path)
        self.assertEqual(self.land("feat/topic-part")["state"], "in-progress")
        sh("git", "merge", "-q", "--no-ff", "-m", "sub back", "feat/topic-part", cwd=integ)
        self.assertEqual(self.land("feat/topic-part")["state"], "in-parent")

    def test_archive_expiry_keeps_unlanded(self):
        wt = self.repo.worktree("feat/done")
        done = self.repo.commit(wt, "d.txt")
        self.repo.squash_into_main("feat/done")
        other = self.repo.worktree("feat/abandoned")
        dropped = self.repo.commit(other, "x.txt")
        old_day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 40 * 86400))
        refs = {"done": WT.archive_ref("feat/done", done, old_day),
                "dropped": WT.archive_ref("feat/abandoned", dropped, old_day),
                "young": WT.archive_ref("feat/abandoned", dropped)}
        for name, ref in refs.items():
            sh("git", "update-ref", ref, done if name == "done" else dropped, cwd=self.repo.path)
        res = WT.expire_archives(self.ctx(), 30, dry_run=True, now=time.time())
        self.assertEqual(res["wouldRemove"], [refs["done"]])
        res = WT.expire_archives(self.ctx(), 30, dry_run=False, now=time.time())
        self.assertEqual(res["removed"], [refs["done"]])
        self.assertEqual(res["keptUnlanded"], [refs["dropped"]])
        self.assertEqual(res["notExpired"], 1)
        self.assertFalse(WT.ref_exists(self.repo.path, refs["done"]))
        self.assertTrue(WT.ref_exists(self.repo.path, refs["dropped"]))


class ModeTests(Base):
    def test_unknown_owner_is_branch_and_not_cached(self):
        sh("git", "remote", "add", "origin", "git@github.com:someone/app.git", cwd=self.repo.path)
        self.assertEqual(WT.repo_mode(self.repo.path), ("branch", "unknown: could not ask the host who is signed in"))
        self.assertIsNone(WT.cfg_get(self.repo.path, "worktree-flow.mode"))
        with mock.patch.object(WT, "host_login", return_value="SomeOne"):  # owner compared case-insensitively
            self.assertEqual(WT.repo_mode(self.repo.path)[0], "trunk")
        self.assertEqual(WT.cfg_get(self.repo.path, "worktree-flow.mode"), "trunk")

    def test_upstream_or_test_branch_means_branch_mode(self):
        sh("git", "remote", "add", "origin", "git@github.com:me/app.git", cwd=self.repo.path)
        sh("git", "branch", "test", cwd=self.repo.path)
        with mock.patch.object(WT, "host_login", return_value="me"):
            self.assertEqual(WT.repo_mode(self.repo.path, write=False)[0], "branch")
        self.assertEqual(WT.repo_mode(Repo(self.base, "plain").path)[0], "branch")

    def test_trunk_mode_has_only_three_states(self):
        sh("git", "config", "worktree-flow.mode", "trunk", cwd=self.repo.path)
        sh("git", "branch", "side", cwd=self.repo.path)
        side = str(self.base / "side")
        sh("git", "worktree", "add", "-q", side, "side", cwd=self.repo.path)
        self.repo.commit(side, "s.txt")
        sh("git", "worktree", "remove", side, cwd=self.repo.path)
        got = WT.landing(WT.RepoCtx(self.repo.path), "side", False)
        self.assertEqual(got["state"], "stray")
        sh("git", "merge", "-q", "--no-ff", "-m", "land side", "side", cwd=self.repo.path)
        self.assertEqual(WT.landing(WT.RepoCtx(self.repo.path), "side", False)["state"], "in-default")


class LegacyNameTests(Base):
    def test_former_name_is_read_until_migrated(self):
        old = WT.LEGACY_NAME
        sh("git", "config", old + ".mode", "trunk", cwd=self.repo.path)
        sh("git", "config", old + ".trunk", "main", cwd=self.repo.path)
        self.assertEqual(WT.repo_mode(self.repo.path), ("trunk", "git config worktree-flow.mode"))
        self.assertEqual(WT.RepoCtx(self.repo.path).trunk, "main")
        sh("git", "config", "worktree-flow.mode", "branch", cwd=self.repo.path)  # the new key wins
        self.assertEqual(WT.repo_mode(self.repo.path)[0], "branch")
        legacy_cfg = self.base / "cfg" / old / "config.json"
        legacy_cfg.parent.mkdir(parents=True)
        legacy_cfg.write_text("{}")
        self.assertEqual(WT.config_path(), legacy_cfg)
        new_cfg = self.base / "cfg" / "worktree-flow" / "config.json"
        new_cfg.parent.mkdir(parents=True)
        new_cfg.write_text("{}")
        self.assertEqual(WT.config_path(), new_cfg)
        legacy_state = self.base / "state" / old / "orca-status.json"
        legacy_state.parent.mkdir(parents=True)
        legacy_state.write_text(json.dumps({"/x": {"branch": "b", "status": "completed"}}))
        self.assertEqual(WT.load_state()["/x"]["status"], "completed")
        WT.save_state({})
        self.assertTrue((self.base / "state" / "worktree-flow" / "orca-status.json").is_file())
        self.assertEqual(WT.load_state(), {})


class SyncTests(Base):
    def test_status_sync_does_not_overwrite_a_user_edit(self):
        wt = self.repo.worktree("feat/done")
        self.repo.commit(wt, "d.txt")
        self.repo.squash_into_main("feat/done")
        orca = {"status": "in-progress"}
        writes = []

        def fake_set(path, status):
            writes.append(status)
            orca["status"] = status

        def run_sync():
            with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                    mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {os.path.realpath(wt): dict(orca)}), \
                    mock.patch.object(WT, "orca_set_status", side_effect=fake_set):
                return WT.sync([self.repo.path], dry_run=False, fetch=False, overdue_days=7, archive_days=30, use_orca=True)

        row = run_sync()["repos"][0]["status"][0]
        self.assertEqual((row["action"], row["to"]), ("written", "completed"))
        self.assertEqual(writes, ["completed"])
        orca["status"] = "in-review"  # the user moves the card by hand
        row = run_sync()["repos"][0]["status"][0]
        self.assertEqual(row["action"], "user-edited")
        self.assertEqual(writes, ["completed"])
        state = json.loads((self.base / "state" / "worktree-flow" / "orca-status.json").read_text())
        self.assertEqual(state[os.path.realpath(wt)]["status"], "completed")

    def ack(self, text):
        report = self.base / "report.txt"
        report.write_text(text, encoding="utf-8")
        return WT.ack_reminder(str(report))

    def test_changes_only_reminder_is_sent_once_per_overdue_set(self):
        res = {"repos": [{"path": "/r", "overdue": [{"branch": "feat/a", "days": 9, "exact": True}]}], "overdueDays": 7}
        text = WT.reminder_text(res)
        self.assertTrue(text)
        self.assertEqual(WT.only_if_changed(res, text, save=True), text)
        self.assertTrue(self.ack(text)["acked"])
        self.assertEqual(WT.only_if_changed(res, text, save=True), "")
        res["repos"][0]["overdue"].append({"branch": "feat/b", "days": 8, "exact": True})
        self.assertEqual(WT.only_if_changed(res, WT.reminder_text(res), save=False), WT.reminder_text(res))
        self.assertEqual(WT.only_if_changed(res, WT.reminder_text(res), save=True), WT.reminder_text(res))

    def test_failed_send_keeps_the_reminder_for_the_next_run(self):
        res = {"repos": [{"path": "/r", "overdue": [{"branch": "feat/a", "days": 9, "exact": True}]}], "overdueDays": 7}
        text = WT.reminder_text(res)
        self.assertEqual(WT.only_if_changed(res, text, save=True), text)
        # notify.zsh failed, so nothing acknowledged it: the same list must come back.
        self.assertEqual(WT.only_if_changed(res, text, save=True), text)
        self.assertFalse(self.ack("some other text\n")["acked"])  # only the pending report's text counts
        self.assertEqual(WT.only_if_changed(res, text, save=True), text)
        self.assertTrue(self.ack(text)["acked"])
        self.assertEqual(WT.only_if_changed(res, text, save=True), "")
        # The list empties (nothing to send), then the same branch is overdue again: remind again.
        empty = {"repos": [{"path": "/r", "overdue": []}], "overdueDays": 7}
        self.assertEqual(WT.only_if_changed(empty, WT.reminder_text(empty), save=True), "")
        self.assertEqual(WT.only_if_changed(res, text, save=True), text)

    def test_dry_run_with_report_names_the_report_in_its_output(self):
        report = self.base / "dry-report.txt"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = WT.main(["--no-orca", "sync", "--repo", self.repo.path, "--dry-run", "--report", str(report)])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertTrue(report.exists())
        self.assertIn("--report file was still written", out.getvalue())
        self.assertFalse((self.base / "state").exists())
        saved = json.loads((self.base / "dry-report.txt.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["digest"], WT.reminder_digest(report.read_text(encoding="utf-8")))

    def test_dry_run_writes_nothing_and_report_lists_overdue(self):
        sh("git", "branch", "test", cwd=self.repo.path)
        wt = self.repo.worktree("feat/slow")
        self.repo.commit(wt, "s.txt")
        tw = str(self.base / "testwt")
        sh("git", "worktree", "add", "-q", tw, "test", cwd=self.repo.path)
        sh("git", "merge", "-q", "--no-ff", "-m", "to test", "feat/slow", cwd=tw)  # dated 30 days ago by sh()
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_worktrees", return_value={os.path.realpath(wt): {"status": "in-progress"}}), \
                mock.patch.object(WT, "orca_set_status") as setter:
            res = WT.sync([self.repo.path], dry_run=True, fetch=True, overdue_days=7, archive_days=30, use_orca=True)
        setter.assert_not_called()
        repo = res["repos"][0]
        self.assertFalse(repo["fetch"]["fetched"])
        self.assertEqual([o["branch"] for o in repo["overdue"]], ["feat/slow"])
        self.assertEqual(repo["status"][0]["action"], "would-write")
        self.assertIn("feat/slow  已在 test 30 天", WT.reminder_text(res))
        self.assertFalse((self.base / "state").exists())
        self.assertIsNone(WT.cfg_get(self.repo.path, "worktree-flow.mode"))


class PrimaryStatusTests(Base):
    def test_primary_worktree_status_follows_activity_and_keeps_user_edits(self):
        home = os.path.realpath(self.repo.path)
        orca = {"status": "in-progress", "main": True, "activity": 0.0, "live": 0, "working": 0}
        writes = []

        def fake_set(path, status):
            writes.append((path, status))
            orca["status"] = status

        def run_sync():
            with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                    mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {home: dict(orca)}), \
                    mock.patch.object(WT, "orca_set_status", side_effect=fake_set):
                res = WT.sync([self.repo.path], dry_run=False, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
            return [r for r in res["primaries"] if r["path"] == home][0]

        row = run_sync()  # idle home: moved out of in-progress
        self.assertEqual((row["action"], row["to"]), ("written", "todo"))
        orca["live"] = 1  # an agent opens a terminal there
        row = run_sync()
        self.assertEqual((row["action"], row["to"]), ("written", "in-progress"))
        orca["live"] = 0
        orca["status"] = "in-review"  # the user moves the card by hand
        row = run_sync()
        self.assertEqual(row["action"], "user-edited")
        self.assertEqual([s for _, s in writes], ["todo", "in-progress"])

    def test_unchanged_runs_keep_the_time_of_our_last_real_write(self):
        home = os.path.realpath(self.repo.path)
        orca = {"status": "in-progress", "main": True, "activity": 0.0, "live": 0, "working": 0}
        clock = [1_000_000.0]

        def fake_set(path, status):
            orca["status"] = status

        def run_sync():
            with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                    mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {home: dict(orca)}), \
                    mock.patch.object(WT, "orca_set_status", side_effect=fake_set), \
                    mock.patch.object(WT.time, "time", side_effect=lambda: clock[0]):
                res = WT.sync([self.repo.path], dry_run=False, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
            return [r for r in res["primaries"] if r["path"] == home][0]

        self.assertEqual(run_sync()["to"], "todo")  # idle home
        orca["live"] = 1
        clock[0] += 100
        self.assertEqual(run_sync()["action"], "written")  # in-progress while a terminal is open
        orca["live"], orca["activity"] = 0, clock[0] + 3600  # used an hour later, then the terminal closed
        clock[0] += 7200
        self.assertEqual(run_sync()["action"], "unchanged")
        clock[0] += 600
        row = run_sync()  # the hour-old activity still counts: no write happened in between
        self.assertEqual((row["action"], row["to"]), ("unchanged", "in-progress"))

    def test_activity_right_after_our_own_write_is_not_counted(self):
        now = 1_000_000.0
        self.assertEqual(WT.primary_status({"activity": now - 3600}, 0, now), "in-progress")
        self.assertEqual(WT.primary_status({"activity": now - 3600}, now - 3610, now), "todo")
        # activity before our write is real use, not an echo of the write
        self.assertEqual(WT.primary_status({"activity": now - 3600}, now - 600, now), "in-progress")
        # an echo stamped just before `at` (taken after the call returns) is still ignored
        self.assertEqual(WT.primary_status({"activity": now - 3600.5}, now - 3600, now), "todo")
        self.assertEqual(WT.primary_status({"activity": now - 3 * 86400}, 0, now), "todo")


class PrimaryLabelTests(Base):
    def test_owner_tag_takes_the_longest_folder_prefix_on_segment_boundaries(self):
        home = self.base / "home"
        for d in ("work/app", "work-x/app", "oss/lib", "dots/.agents"):
            (home / d).mkdir(parents=True)
        tags = {str(home): "home", str(home / "work"): "work", str(home / "oss"): "oss"}
        self.assertEqual(WT.owner_tag(str(home / "work/app"), tags), "work")
        self.assertEqual(WT.owner_tag(str(home / "work-x/app"), tags), "home")
        self.assertEqual(WT.owner_tag(str(home / "oss/lib"), tags), "oss")
        self.assertEqual(WT.owner_tag(str(home / "dots/.agents"), tags), "home")
        self.assertIsNone(WT.owner_tag(str(self.base / "elsewhere"), tags))
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            self.assertEqual(WT.owner_tag(str(home / "work/app"), {"~/work": "work", "~": "home"}), "work")

    def test_label_action_only_replaces_automatic_or_own_values(self):
        self.assertEqual(WT.label_action("master", "app", None, True), "write")  # automatic title
        self.assertEqual(WT.label_action("My app", "app", None, False), "user-edited")  # hand-set, no record
        self.assertEqual(WT.label_action("old", "app", "old", False), "write")  # our own earlier value
        self.assertEqual(WT.label_action("", "app", "app", True), "user-edited")  # cleared by the user
        self.assertEqual(WT.label_action("app", "app", None, False), "unchanged")
        self.assertEqual(WT.label_action("note", None, None, False), "left")  # no tag configured

    def test_sync_sets_title_and_tag_on_main_worktrees_and_keeps_user_values(self):
        home = os.path.realpath(self.repo.path)
        name = os.path.basename(home)
        orca = {"status": "todo", "main": True, "activity": 0.0, "live": 0, "working": 0,
                "displayName": "main", "displayNameMode": "fixed", "comment": "", "branch": "main"}
        sets = []

        def fake_json(args, timeout=30):
            if args[:2] == ["worktree", "set"]:
                sets.append(args[4:])
                flags = dict(zip(args[4::2], args[5::2]))
                orca["displayName"] = flags.get("--display-name", orca["displayName"])
                orca["comment"] = flags.get("--comment", orca["comment"])
                return {}
            return None

        def run_sync(dry_run=False):
            with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                    mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {home: dict(orca)}), \
                    mock.patch.object(WT, "orca_set_status", return_value=None), \
                    mock.patch.object(WT, "orca_json", side_effect=fake_json), \
                    mock.patch.dict(WT.OWNER_TAGS, {str(self.base): "work"}, clear=True):
                res = WT.sync([self.repo.path], dry_run=dry_run, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
            return [r for r in res["primaries"] if r["path"] == home][0]["label"]

        label = run_sync(dry_run=True)
        self.assertEqual(label["action"], "would-write")
        self.assertEqual(sets, [])
        self.assertFalse((self.base / "state").exists())
        label = run_sync()  # title follows the branch: replaced by the repo name, tag added
        self.assertEqual((label["action"], label["tag"]), ("written", "work"))
        self.assertEqual(sets, [["--display-name", name, "--comment", "work"]])
        self.assertEqual(run_sync()["action"], "unchanged")
        orca["comment"] = "deploy box"  # the user writes their own comment
        orca["displayName"] = "Main app"  # and renames the card
        label = run_sync()
        self.assertEqual((label["action"], label["name"]["action"], label["comment"]["action"]),
                         ("user-edited", "user-edited", "user-edited"))
        self.assertEqual(len(sets), 1)
        state = json.loads((self.base / "state" / "worktree-flow" / "orca-status.json").read_text())
        self.assertEqual({k: v for k, v in state[WT.LABEL_STATE_KEY][home].items() if k != "at"},
                         {"name": name, "comment": "work"})
        self.assertEqual(state[home]["branch"], WT.PRIMARY_KEY)  # status entry kept apart

    def test_activity_echoing_our_label_write_does_not_mark_the_home_busy(self):
        home = os.path.realpath(self.repo.path)
        orca = {"status": "todo", "main": True, "activity": 0.0, "live": 0, "working": 0,
                "displayName": "", "displayNameMode": "automatic", "comment": "", "branch": "main"}
        clock = [1_000_000.0]
        status_writes = []

        def fake_json(args, timeout=30):
            if args[:2] == ["worktree", "set"]:
                orca["activity"] = clock[0]  # Orca may count the write as activity
                return {}
            return None

        def run_sync():
            with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                    mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {home: dict(orca)}), \
                    mock.patch.object(WT, "orca_set_status", side_effect=lambda p, s: status_writes.append(s)), \
                    mock.patch.object(WT, "orca_json", side_effect=fake_json), \
                    mock.patch.object(WT.time, "time", side_effect=lambda: clock[0]), \
                    mock.patch.dict(WT.OWNER_TAGS, {str(self.base): "work"}, clear=True):
                res = WT.sync([self.repo.path], dry_run=False, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
            return [r for r in res["primaries"] if r["path"] == home][0]

        self.assertEqual(run_sync()["label"]["action"], "written")
        clock[0] += 600
        row = run_sync()
        self.assertEqual(row["to"], "todo")
        self.assertEqual(status_writes, [])

    def test_hand_set_values_without_a_record_and_no_tags_configured_are_left(self):
        home = os.path.realpath(self.repo.path)
        row = {"main": True, "displayName": "Pretty", "displayNameMode": "fixed", "comment": "mine", "branch": "main"}
        with mock.patch.object(WT, "orca_json", side_effect=AssertionError("no write expected")), \
                mock.patch.dict(WT.OWNER_TAGS, {}, clear=True):
            label = WT.sync_label(home, row, {}, dry_run=False)
        self.assertEqual((label["name"]["action"], label["comment"]["action"]), ("user-edited", "left"))


class RoundThreeTests(Base):
    def test_lsof_exit_1_with_stderr_still_reads_stdout(self):
        wt = self.repo.worktree("busy")
        real_sub, real_which = WT.subprocess.run, WT.shutil.which

        def fake_sub(cmd, *a, **kw):
            if cmd[0] == "lsof":  # some process unreadable: exit 1, warning on stderr, list on stdout
                return subprocess.CompletedProcess(cmd, 1, stdout=f"p123\nfcwd\nn{wt}/src\n", stderr="lsof: WARNING: can't stat()\n")
            return real_sub(cmd, *a, **kw)

        with mock.patch.object(WT, "process_cwds", REAL_PROCESS_CWDS), \
                mock.patch.object(WT.shutil, "which", side_effect=lambda n: "/usr/sbin/lsof" if n == "lsof" else real_which(n)), \
                mock.patch.object(WT.subprocess, "run", side_effect=fake_sub):
            self.assertIn(os.path.join(os.path.realpath(wt), "src"), WT.process_cwds())
            res = WT.remove([wt], 7, False, False, True)["results"][0]
        self.assertIn("in-use", res["error"])
        self.assertTrue(Path(wt).is_dir())

    def test_no_default_branch_keeps_branch_with_error(self):
        sh("git", "branch", "-m", "main", "work", cwd=self.repo.path)
        sh("git", "checkout", "-q", "--detach", cwd=self.repo.path)
        wt = self.repo.worktree("topic")
        self.assertIsNone(WT.default_branch(self.repo.path))
        res = WT.remove([wt], 7, True, False, True)["results"][0]
        self.assertTrue(res["removed"])
        self.assertFalse(res["branchDeleted"])
        self.assertEqual(res["branchError"], "landing unknown (no default branch); kept")

    def test_failing_orca_cli_is_a_warning(self):
        self.repo.worktree("idle")
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), mock.patch.object(WT, "orca_json", return_value=None):
            self.assertIn(WT.ORCA_FAILED, self.scan(use_orca=True)["warnings"])
            self.assertIn(WT.ORCA_FAILED, WT.remove([], 7, False, True, False)["warnings"])
        with mock.patch.object(WT, "orca_cli", return_value=None):
            self.assertEqual(self.scan(use_orca=True)["warnings"], [])  # Orca not installed: nothing to warn

    def notify(self, report, sent_ok=True, *flags):
        stub_dir = self.base / "stub"
        stub_dir.mkdir(exist_ok=True)
        stub = stub_dir / "lark-cli"
        stub.write_text("""#!/bin/zsh
if [ "$1" = auth ]; then echo '{"identities":{"user":{"openId":"ou_test"}}}'; exit 0; fi
for a in "$@"; do
  if [ "$a" = --dry-run ]; then
    echo '{"data":{"api":[{"body":{"receive_id":"ou_test"}}],"context":{"user_open_id":"ou_test"}}}'; exit 0
  fi
done
echo "notice: a newer lark-cli is available" >&2
""" + ("echo '{\"ok\":true}'\n" if sent_ok else "echo '{\"ok\":false,\"code\":99991663}'\nexit 1\n"))
        stub.chmod(0o755)
        env = {**os.environ, "PATH": f"{stub_dir}:/usr/bin:/bin", "HOME": str(self.base)}
        return subprocess.run(["/bin/zsh", str(SCRIPT.parent / "notify.zsh"), *flags, str(report)],
                              capture_output=True, text=True, env=env)

    def test_notify_reads_only_stdout_of_the_real_send(self):
        report = self.base / "report.txt"
        report.write_text("worktree-flow: 1 branch\n")
        proc = self.notify(report)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("sent to self", proc.stdout)

    def test_notify_acknowledges_the_reminder_only_after_a_real_send(self):
        res = {"repos": [{"path": "/r", "overdue": [{"branch": "feat/a", "days": 9, "exact": True}]}], "overdueDays": 7}
        text = WT.reminder_text(res)
        report = self.base / "report.txt"
        report.write_text(WT.only_if_changed(res, text, save=True), encoding="utf-8")
        for flags, sent_ok in (((), False), (("--dry-run",), True)):
            with self.subTest(flags=flags, sent_ok=sent_ok):
                proc = self.notify(report, sent_ok, *flags)
                self.assertEqual(proc.returncode, 0 if flags else 1, proc.stdout + proc.stderr)
                self.assertNotIn("overdueReported", WT.load_state())
                self.assertEqual(WT.only_if_changed(res, text, save=True), text)  # still due tomorrow
        proc = self.notify(report)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(WT.load_state().get("overdueReported"), ["/r::feat/a"])
        self.assertNotIn("overduePending", WT.load_state())
        self.assertEqual(WT.only_if_changed(res, text, save=True), "")


class ExistingBranchAndAbandonTests(Base):
    def branch_with_commit(self, name, landed=False):
        side = str(self.base / ("side-" + name.replace("/", "-")))
        sh("git", "worktree", "add", "-q", "-b", name, side, cwd=self.repo.path)
        tip = self.repo.commit(side, name.replace("/", "-") + ".txt")
        sh("git", "worktree", "remove", side, cwd=self.repo.path)
        if landed:
            self.repo.squash_into_main(name)
        return tip

    def test_new_checks_out_an_existing_local_branch(self):
        tip = self.branch_with_commit("feat/pr")
        res = WT.new_worktree(self.repo.path, "feat/pr", None, None, None, use_orca=False)
        self.assertTrue(res["created"], res)
        self.assertEqual(res["existing"], "local")
        wt = str(Path(self.repo.path, ".worktrees", "feat/pr"))
        self.assertEqual(sh("git", "rev-parse", "HEAD", cwd=wt).strip(), tip)
        self.assertIsNone(WT.cfg_get(self.repo.path, "branch.feat/pr.base"))  # lineage only when given
        again = WT.new_worktree(self.repo.path, "feat/pr", None, None, None, use_orca=False)
        self.assertIn("already checked out", again["error"])
        self.branch_with_commit("feat/pr2")
        res = WT.new_worktree(self.repo.path, "feat/pr2", "feat/pr", "main", None, use_orca=False)
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/pr2.base"), "refs/heads/main")
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/pr2.parent"), "feat/pr")
        self.branch_with_commit("feat/busy")
        Path(self.repo.path, ".worktrees", "feat/busy").mkdir(parents=True)
        self.assertIn("occupied", WT.new_worktree(self.repo.path, "feat/busy", None, None, None, False)["error"])

    def test_new_refuses_the_default_branch_even_when_the_main_worktree_left_it(self):
        sh("git", "switch", "-q", "-c", "pr-1", cwd=self.repo.path)
        res = WT.new_worktree(self.repo.path, "main", None, None, None, use_orca=False)
        self.assertFalse(res["created"], res)
        self.assertIn("default branch", res["error"])
        self.assertFalse(Path(self.repo.path, ".worktrees", "main").exists())

    def test_sync_reports_a_main_worktree_left_off_main_and_who_holds_main(self):
        sync = lambda: WT.sync([self.repo.path], dry_run=True, fetch=False, overdue_days=7, archive_days=30,
                               use_orca=False)["repos"][0]["offTrunk"]
        self.assertIsNone(sync())
        sh("git", "switch", "-q", "-c", "pr-1", cwd=self.repo.path)
        wt = str(Path(self.repo.path, ".worktrees", "fix"))
        sh("git", "worktree", "add", "-q", wt, "main", cwd=self.repo.path)
        Path(self.repo.path, "a.txt").write_text("changed")
        off = sync()
        self.assertEqual((off["branch"], off["want"], off["holder"], off["dirty"]), ("pr-1", "main", wt, True))
        text = WT.reminder_text({"overdueDays": 7, "repos": [{"path": self.repo.path, "overdue": [], "offTrunk": off}]})
        self.assertIn("1 个仓库主目录不在主分支", text)
        sh("git", "remote", "add", "upstream", "https://example.com/u/app.git", cwd=self.repo.path)
        self.assertIsNone(sync())  # forks are skipped
        sh("git", "config", "worktree-flow.home", "pr-1", cwd=self.repo.path)
        self.assertIsNone(sync())  # unless a home branch is set, and then only when off it
        sh("git", "config", "worktree-flow.home", "dev", cwd=self.repo.path)
        self.assertEqual(sync()["want"], "dev")
        self.assertIn(f"主目录停在 pr-1，不在 main（main 被 worktree {wt} 占着；有未提交改动）", text)

    def test_new_checks_out_a_branch_that_exists_only_on_origin(self):
        remote = str(self.base / "remote.git")
        sh("git", "init", "--bare", "-q", remote, cwd=self.repo.path)
        sh("git", "remote", "add", "origin", remote, cwd=self.repo.path)
        tip = self.branch_with_commit("feat/review")
        sh("git", "push", "-q", "origin", "feat/review", cwd=self.repo.path)
        sh("git", "branch", "-D", "feat/review", cwd=self.repo.path)
        sh("git", "fetch", "-q", "origin", cwd=self.repo.path)
        res = WT.new_worktree(self.repo.path, "feat/review", None, None, None, use_orca=False)
        self.assertEqual((res.get("error"), res["existing"]), (None, "remote"))
        self.assertEqual(sh("git", "rev-parse", "feat/review", cwd=self.repo.path).strip(), tip)

    def test_remove_branch_without_worktree_follows_landing(self):
        tip = self.branch_with_commit("feat/landed", landed=True)
        self.branch_with_commit("feat/open")
        wt = self.repo.worktree("feat/held")
        dry = WT.remove_branches(self.repo.path, ["feat/landed", "feat/open", "feat/held"], yes=False)
        landed, open_, held = dry["results"]
        self.assertTrue(landed["wouldDeleteBranch"] and landed["wouldArchive"])
        self.assertIn("not in-default or in-parent", open_["error"])
        self.assertIn("remove it by path", held["error"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/feat/landed"))  # dry run
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = WT.main(["--no-orca", "--json", "remove", "--branch", "feat/landed", "--repo", self.repo.path, "--yes"])
        res = json.loads(out.getvalue())["results"][0]
        self.assertEqual(rc, 0)
        self.assertTrue(res["branchDeleted"])
        self.assertEqual(sh("git", "rev-parse", res["archive"], cwd=self.repo.path).strip(), tip)
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/feat/open"))
        self.assertTrue(Path(wt).is_dir())

    def test_abandon_archives_dirty_work_then_removes(self):
        wt = self.repo.worktree("feat/drop")
        tip = self.repo.commit(wt, "kept.txt")
        Path(wt, "a.txt").write_text("edited, not committed")
        Path(wt, "new.txt").write_text("untracked")
        refused = WT.abandon([wt], None, include_dirty=False, use_orca=False, yes=True)["results"][0]
        self.assertIn("--include-dirty", refused["error"])
        self.assertTrue(Path(wt, "new.txt").exists())
        dry = WT.abandon([wt], None, include_dirty=True, use_orca=False, yes=False)["results"][0]
        self.assertTrue(dry["wouldArchive"].startswith("refs/archive/abandoned/"))
        self.assertTrue(Path(wt).is_dir())
        res = WT.abandon([wt], None, include_dirty=True, use_orca=False, yes=True)["results"][0]
        self.assertNotIn("error", res)
        self.assertRegex(res["archive"], r"^refs/archive/abandoned/\d{4}-\d{2}-\d{2}/feat/drop-" + tip[:7] + "$")
        self.assertEqual(sh("git", "rev-parse", res["archive"], cwd=self.repo.path).strip(), tip)
        self.assertRegex(res["dirtyArchive"], r"^refs/archive/abandoned/\d{4}-\d{2}-\d{2}/feat/drop-dirty-[0-9a-f]{7}$")
        self.assertEqual(sh("git", "show", res["dirtyArchive"] + ":new.txt", cwd=self.repo.path), "untracked")
        self.assertEqual(sh("git", "show", res["dirtyArchive"] + ":a.txt", cwd=self.repo.path), "edited, not committed")
        self.assertIn(f"git branch feat/drop {res['archive']}", res["restore"])
        self.assertFalse(Path(wt).exists())
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/feat/drop"))

    def test_abandon_refuses_in_use_and_takes_branch_names(self):
        wt = self.repo.worktree("feat/busy")
        self.repo.commit(wt, "b.txt")
        with mock.patch.object(WT, "process_cwds", return_value=[wt]):
            dry = WT.abandon([wt], None, include_dirty=True, use_orca=False, yes=False)["results"][0]
            res = WT.abandon([wt], None, include_dirty=True, use_orca=False, yes=True)["results"][0]
        self.assertIn("in-use", dry["error"])
        self.assertIn("in-use", res["error"])
        self.assertTrue(Path(wt).is_dir())
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/feat/busy"))
        tip = self.branch_with_commit("feat/gone")
        res = WT.abandon(["feat/gone"], self.repo.path, include_dirty=False, use_orca=False, yes=True)["results"][0]
        self.assertTrue(res["branchDeleted"])
        self.assertEqual(sh("git", "rev-parse", res["archive"], cwd=self.repo.path).strip(), tip)

    def test_archive_expiry_touches_only_its_own_shape(self):
        tip = self.branch_with_commit("feat/done", landed=True)
        old_day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 40 * 86400))
        others = [f"refs/archive/abandoned/{old_day}/feat/done-{tip[:7]}",
                  f"refs/archive/clone3/{old_day}/feat/done-{tip[:7]}", "refs/archive/clone3/feat/done"]
        own = WT.archive_ref("feat/done", tip, old_day)
        for ref in others + [own]:
            sh("git", "update-ref", ref, tip, cwd=self.repo.path)
        res = WT.expire_archives(WT.RepoCtx(self.repo.path), 30, dry_run=False, now=time.time())
        self.assertEqual(res["removed"], [own])
        self.assertEqual(res["otherShapes"], 3)
        for ref in others:
            self.assertTrue(WT.ref_exists(self.repo.path, ref), ref)


class OrcaLocationTests(Base):
    def orca_worktree(self, branch, folder):
        root = self.base / "orca" / "workspaces"
        path = str(root / "app" / folder)
        sh("git", "worktree", "add", "-q", "-b", branch, path, cwd=self.repo.path)
        return path

    def test_orca_location_is_scanned_and_never_dir_mismatch(self):
        with mock.patch.object(WT, "ORCA_WORKSPACES", str(self.base / "orca" / "workspaces")):
            orca_wt = self.orca_worktree("feat/session-restart", "app-restart")
            elsewhere = str(self.base / "loose" / "named-differently")
            sh("git", "worktree", "add", "-q", "-b", "feat/loose", elsewhere, cwd=self.repo.path)
            rows = by_path(self.scan())
            report = self.scan()
        self.assertIn(orca_wt, rows)  # git worktree list already covers Orca's own folders
        self.assertFalse(rows[orca_wt]["dirMismatch"])
        self.assertTrue(rows[elsewhere]["dirMismatch"])
        text = WT.describe(report)
        self.assertRegex(text, r"dir\s+branch\s+base\s+state")
        self.assertRegex(text, r"app-restart\s+feat/session-restart\s+base unknown\s+in-progress")

    def test_sync_imports_orca_base_ref_only_when_missing(self):
        sh("git", "branch", "release-base", cwd=self.repo.path)
        missing = self.repo.worktree("feat/missing")
        kept = self.repo.worktree("feat/kept")
        sh("git", "config", "branch.feat/kept.base", "refs/heads/main", cwd=self.repo.path)
        orca = {os.path.realpath(p): {"status": "in-progress", "baseRef": "refs/heads/release-base"}
                for p in (missing, kept)}
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_worktrees", return_value=orca), \
                mock.patch.object(WT, "orca_set_status"):
            dry = WT.sync([self.repo.path], dry_run=True, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
            self.assertEqual(dry["repos"][0]["baseImported"],
                             [{"branch": "feat/missing", "base": "refs/heads/release-base", "action": "would-import"}])
            self.assertIsNone(WT.cfg_get(self.repo.path, "branch.feat/missing.base"))
            WT.sync([self.repo.path], dry_run=False, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/missing.base"), "refs/heads/release-base")
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/kept.base"), "refs/heads/main")  # never overwritten


class CardTitleTests(Base):
    def test_code_title_tells_task_titles_from_branch_and_folder_names(self):
        for title in (None, "", "  ", "feat/space-browse", "space-browse", "lane-sp-space-browse", "oss-release", "folder"):
            self.assertTrue(WT.code_title(title, "feat/space-browse", "/r/folder"), title)
        for title in ("MCP shell", "Topic › api", "try: canvas", "资源库卡片 › 分类补满", "sideby 100★ 推广", "修复 re-render"):
            self.assertFalse(WT.code_title(title, "feat/space-browse", "/r/folder"), title)

    def new(self, title, where, tab="[cc1 · Fix cards · ab12]"):
        calls = []

        def fake_json(args, timeout=30):
            calls.append(args)
            return {"terminal": {"worktreePath": where, "title": tab}} if args[:2] == ["terminal", "show"] else {}

        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_json", side_effect=fake_json), \
                mock.patch.dict(os.environ, {"ORCA_TERMINAL_HANDLE": "term_1"}):
            res = WT.new_worktree(self.repo.path, "feat/cards", None, None, title, use_orca=True)
        return res, next((a for a in calls if a[:2] == ["worktree", "set"]), [])

    def test_new_refuses_a_missing_or_coded_title_before_creating_anything(self):
        for title in (None, "feat/cards", "lane-a-cards"):
            res, _ = self.new(title, self.repo.path)
            self.assertIn("--display-name", res["error"])
            self.assertFalse(res["created"])
        self.assertFalse(Path(self.repo.path, ".worktrees").exists())
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/feat/cards"))

    def test_new_writes_title_and_where_the_conversation_is(self):
        res, args = self.new("Cards › fix", self.repo.path)
        self.assertTrue(res["created"], res)
        self.assertEqual(args[args.index("--display-name") + 1], "Cards › fix")
        self.assertEqual(args[args.index("--comment") + 1], "对话在 app › cc1 · Fix cards · ab12")

    def test_new_leaves_the_comment_alone_when_the_session_runs_in_the_card(self):
        _, args = self.new("Cards › fix", str(Path(self.repo.path, ".worktrees", "feat/cards")))
        self.assertIn("--display-name", args)
        self.assertNotIn("--comment", args)

    def test_sync_lists_cards_without_a_task_title(self):
        bad, good = self.repo.worktree("feat/bad"), self.repo.worktree("feat/good")
        cards = {os.path.realpath(p): {"status": "in-progress", "displayName": n}
                 for p, n in ((bad, "feat/bad"), (good, "Good task"))}
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_worktrees", return_value=cards), \
                mock.patch.object(WT, "orca_set_status", return_value=None):
            res = WT.sync([self.repo.path], dry_run=True, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
        self.assertEqual([u["branch"] for u in res["repos"][0]["untitled"]], ["feat/bad"])


class LandingBranchTests(Base):
    """Every branch cut from another task's branch has a known Landing branch."""

    def setUp(self):
        super().setUp()
        remote = str(self.base / "remote.git")
        sh("git", "init", "--bare", "-q", remote, cwd=self.repo.path)
        sh("git", "remote", "add", "origin", remote, cwd=self.repo.path)
        self.topic = self.repo.worktree("feat/topic")
        self.repo.commit(self.topic, "t1.txt")
        sh("git", "push", "-q", "origin", "main", "feat/topic", cwd=self.repo.path)

    def new(self, branch, parent=None, base=None, **kw):
        return WT.new_worktree(self.repo.path, branch, parent, base, None, use_orca=False, **kw)

    def conf(self, branch, key):
        return WT.cfg_get(self.repo.path, f"branch.{branch}.{key}")

    def test_new_refuses_a_task_base_without_a_landing_branch(self):
        for base in ("origin/feat/topic", "feat/topic", "refs/remotes/origin/feat/topic"):
            res = self.new("feat/fix", base=base)
            self.assertIn("--parent feat/topic", res["error"])
            self.assertIn("--parent main", res["error"])
            self.assertFalse(res["created"])
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/feat/fix"))
        for base in (None, "main", "origin/main"):
            res = self.new("feat/ok-" + (base or "none").replace("/", "-"), base=base)
            self.assertTrue(res["created"], res)

    def test_parent_alone_starts_from_the_newer_copy(self):
        sh("git", "push", "-q", "origin", "feat/topic", cwd=self.repo.path)
        newer = self.repo.commit(self.topic, "t2.txt")
        sh("git", "push", "-q", "origin", "feat/topic", cwd=self.repo.path)
        sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=self.topic)
        res = self.new("feat/a", "origin/feat/topic")
        self.assertEqual((res.get("error"), res["base"]), (None, "refs/remotes/origin/feat/topic"))
        self.assertEqual(WT.rev(self.repo.path, "feat/a"), newer)
        self.assertEqual(self.conf("feat/a", "parent"), "feat/topic")
        self.repo.commit(self.topic, "local-only.txt")  # diverged: the local copy wins
        self.assertEqual(self.new("feat/b", "feat/topic")["base"], "refs/heads/feat/topic")

    def test_parent_may_exist_only_on_origin_and_landing_reads_it(self):
        sh("git", "worktree", "remove", "--force", self.topic, cwd=self.repo.path)
        sh("git", "branch", "-D", "feat/topic", cwd=self.repo.path)
        res = self.new("feat/part", "feat/topic")
        self.assertTrue(res["created"], res)
        self.repo.commit(res["path"], "p.txt")
        land = lambda: WT.landing(WT.RepoCtx(self.repo.path), "feat/part", True)["state"]
        self.assertEqual(land(), "in-progress")
        sh("git", "push", "-q", "origin", "feat/part:feat/topic", cwd=self.repo.path)
        self.assertEqual(land(), "in-parent")
        self.assertIn("neither locally nor", self.new("feat/x", "feat/gone")["error"])

    def test_base_that_carries_foreign_commits_into_the_parent_is_refused(self):
        other = self.repo.worktree("feat/other")
        self.repo.commit(other, "o1.txt")
        self.repo.commit(other, "o2.txt")
        for parent in ("feat/topic", "main"):
            res = self.new("feat/menu", parent, "feat/other")
            self.assertIn("2 commits that origin/" + parent, res["error"])
            self.assertFalse(res["created"])
        res = self.new("feat/menu", "feat/topic", "feat/other", carry_base=True)
        self.assertTrue(res["created"], res)
        self.assertEqual(self.conf("feat/menu", "parent"), "feat/topic")
        self.assertTrue(self.new("feat/same", "feat/topic", "origin/feat/topic")["created"])

    def test_direct_landing_is_recorded_but_is_not_an_integration_branch(self):
        res = self.new("feat/solo", "main", "feat/topic", carry_base=True)
        self.assertEqual(self.conf("feat/solo", "parent"), "main")
        self.repo.commit(res["path"], "s.txt")
        sh("git", "merge", "-q", "--no-ff", "-m", "solo", "feat/solo", cwd=self.repo.path)  # local main only
        self.assertNotEqual(WT.landing(WT.RepoCtx(self.repo.path), "feat/solo", True)["state"], "in-parent")

    def test_set_parent_updates_git_and_orca_and_refuses_cycles(self):
        fix = self.repo.worktree("feat/fix")
        calls = []
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_json", side_effect=lambda a, timeout=30: calls.append(a) or {}):
            res = WT.set_parent(self.repo.path, "feat/fix", "origin/feat/topic", True)
            self.assertIsNone(res.get("error"), res)
            self.assertEqual(self.conf("feat/fix", "parent"), "feat/topic")
            self.assertEqual([os.path.realpath(a.removeprefix("path:")) for a in calls[-1] if a.startswith("path:")],
                             [os.path.realpath(fix), os.path.realpath(self.topic)])
            self.assertIn("lands in feat/topic itself", WT.set_parent(self.repo.path, "feat/topic", "feat/fix", True)["error"])
            self.assertIn("itself", WT.set_parent(self.repo.path, "feat/fix", "feat/fix", True)["error"])
            WT.set_parent(self.repo.path, "feat/fix", "main", True)
            self.assertIn("--no-parent", calls[-1])
            for name in ("test", "prerelease"):
                sh("git", "branch", name, cwd=self.repo.path)
                self.assertIn("for testing", WT.set_parent(self.repo.path, "feat/fix", name, True)["error"])
                self.assertIn("for testing", self.new("feat/t", name)["error"])
            self.assertEqual(self.conf("feat/fix", "parent"), "main")
        self.assertIn("long-lived", WT.set_parent(self.repo.path, "main", "feat/fix", False)["error"])

    def sync(self, cards, dry=False, now=None):
        nest = mock.Mock(side_effect=lambda p, q: cards[os.path.realpath(p)].update(parent=os.path.realpath(q) if q else None) or True)
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), \
                mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {k: dict(v) for k, v in cards.items()}), \
                mock.patch.object(WT, "orca_set_status", return_value=None), \
                mock.patch.object(WT, "orca_card_parent", side_effect=now or (lambda p: (True, cards[os.path.realpath(p)]["parent"]))), \
                mock.patch.object(WT, "orca_nest", nest):
            res = WT.sync([self.repo.path], dry_run=dry, fetch=False, overdue_days=7, archive_days=30, use_orca=True)
        return res["repos"][0], nest

    def test_sync_nests_recorded_parents_and_respects_a_move_by_hand(self):
        fix, other = self.repo.worktree("feat/fix"), self.repo.worktree("feat/other")
        self.repo.commit(fix, "f.txt")
        sh("git", "config", "branch.feat/fix.parent", "feat/topic", cwd=self.repo.path)
        f = os.path.realpath(fix)
        cards = {os.path.realpath(p): {"status": "in-progress", "displayName": "T", "parent": None}
                 for p in (fix, other, self.topic)}
        self.assertEqual(self.sync(cards, dry=True)[0]["nested"][0]["action"], "would-nest")
        self.assertEqual(self.sync(cards)[0]["nested"][0]["action"], "nested")
        self.assertEqual(cards[f]["parent"], os.path.realpath(self.topic))
        self.assertEqual(self.sync(cards)[0]["nested"][0]["action"], "unchanged")
        for moved in (os.path.realpath(other), None):
            cards[f]["parent"] = moved
            repo, nest = self.sync(cards)
            self.assertEqual(repo["nested"][0]["action"], "user-edited")
            nest.assert_not_called()

    def test_sync_imports_explicit_nesting_only_and_lists_unknown_landing(self):
        for name in ("feat/hand", "feat/auto"):
            self.repo.commit(self.repo.worktree(name), name[5:] + ".txt")
            sh("git", "config", f"branch.{name}.base", "refs/remotes/origin/feat/topic", cwd=self.repo.path)
        self.repo.commit(self.repo.worktree("feat/from-sha"), "s.txt")
        sh("git", "config", "branch.feat/from-sha.base", WT.rev(self.repo.path, "main"), cwd=self.repo.path)  # no branch to name
        cards = {os.path.realpath(str(Path(self.repo.path, ".worktrees", n))):
                 {"status": "in-progress", "displayName": "T", "parent": os.path.realpath(self.topic) if n != "feat/topic" else None,
                  "parentExplicit": n == "feat/hand"} for n in ("feat/hand", "feat/auto", "feat/topic")}
        dry, _ = self.sync(cards, dry=True)
        self.assertEqual([p["action"] for p in dry["parentImported"]], ["would-import"])
        self.assertIsNone(self.conf("feat/hand", "parent"))
        repo, _ = self.sync(cards)
        self.assertEqual([(p["branch"], p["parent"]) for p in repo["parentImported"]], [("feat/hand", "feat/topic")])
        self.assertEqual(self.conf("feat/hand", "parent"), "feat/topic")
        self.assertEqual(repo["noParent"], [{"branch": "feat/auto", "base": "feat/topic"}])

    def test_origin_only_landing_is_confirmed_before_a_branch_is_deleted(self):
        part = self.new("feat/part", "feat/topic")["path"]
        self.repo.commit(part, "p.txt")
        old = WT.rev(self.repo.path, "refs/remotes/origin/feat/topic")
        sh("git", "push", "-q", "origin", "feat/part:feat/topic", cwd=self.repo.path)
        sh("git", "worktree", "remove", part, cwd=self.repo.path)
        remote = str(self.base / "remote.git")
        landed = sh("git", "rev-parse", "feat/topic", cwd=remote).strip()
        sh("git", "update-ref", "refs/heads/feat/topic", old, cwd=remote)  # reset after our last fetch
        self.assertIn("not in-default or in-parent", WT.remove_branches(self.repo.path, ["feat/part"], True)["results"][0]["error"])
        sh("git", "update-ref", "refs/remotes/origin/feat/topic", landed, cwd=self.repo.path)
        sh("git", "update-ref", "-d", "refs/heads/feat/topic", cwd=remote)
        res = {}
        WT.delete_finished_branch(self.repo.path, "feat/part", res)
        self.assertIn("could not be fetched", res["branchError"])
        sh("git", "update-ref", "refs/heads/feat/topic", landed, cwd=remote)
        self.assertTrue(WT.remove_branches(self.repo.path, ["feat/part"], True)["results"][0]["branchDeleted"])

    def test_long_lived_base_merges_and_unpushed_landing_count_as_carried(self):
        sh("git", "branch", "test", cwd=self.repo.path)
        tw = str(self.base / "testwt")
        sh("git", "worktree", "add", "-q", tw, "test", cwd=self.repo.path)
        self.repo.commit(tw, "only-test.txt")
        for parent in (None, "main"):
            self.assertIn("commits that origin/main lacks", self.new("feat/x", parent, "test")["error"])
        sh("git", "merge", "-q", "--no-ff", "-m", "local only", "feat/topic", cwd=self.repo.path)  # not pushed
        self.assertIn("1 commits that origin/main", self.new("feat/x", "main", "feat/topic")["error"])

    def test_merge_only_changes_count_and_squashed_content_does_not(self):
        side = self.repo.worktree("feat/side")
        sh("git", "merge", "-q", "--no-ff", "--no-commit", "feat/topic", cwd=side)
        Path(side, "resolution.txt").write_text("only in the merge")
        sh("git", "add", ".", cwd=side)
        sh("git", "commit", "-qm", "merge", cwd=side)
        self.assertIn("1 commits that origin/feat/topic", self.new("feat/y", "feat/topic", "feat/side")["error"])
        self.repo.squash_into_main("feat/side")
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        self.assertTrue(self.new("feat/z", "main", "feat/side")["created"])

    def test_new_stops_when_git_cannot_compare(self):
        real = WT.git
        self.repo.commit(self.repo.worktree("feat/other"), "o.txt")
        for answer in ((124, "timed out"), (128, "fatal"), (0, "garbage")):
            with mock.patch.object(WT, "git", side_effect=lambda r, *a, **k: answer if a[:2] == ("rev-list", "--count") else real(r, *a, **k)):
                self.assertIn("could not compare", self.new("feat/c", "feat/topic", "feat/other")["error"])
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/feat/c"))

    def test_default_branch_start_follows_origin(self):
        self.repo.commit(self.repo.path, "m.txt")
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        tip = WT.rev(self.repo.path, "main")
        sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=self.repo.path)  # local main is behind
        for branch, parent in (("feat/a", "main"), ("feat/b", None)):
            self.assertIsNone(self.new(branch, parent).get("error"))
            self.assertEqual(WT.rev(self.repo.path, branch), tip)

    def test_a_move_by_hand_right_after_our_write_survives_the_first_sync(self):
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), mock.patch.object(WT, "orca_json", return_value={}):
            path = WT.new_worktree(self.repo.path, "feat/fix", "feat/topic", None, "Fix it", use_orca=True)["path"]
            other = self.repo.worktree("feat/other")
            WT.set_parent(self.repo.path, "feat/other", "feat/topic", True)
        cards = {os.path.realpath(p): {"status": "in-progress", "displayName": "T", "parent": None} for p in (path, other)}
        repo, nest = self.sync(cards)
        self.assertEqual([r["action"] for r in repo["nested"]], ["user-edited"] * 2)
        nest.assert_not_called()

    def test_a_failed_unnest_is_retried_by_sync(self):
        fix = self.repo.worktree("feat/fix")
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), mock.patch.object(WT, "orca_nest", return_value=False), \
                mock.patch.object(WT, "orca_json", return_value={"worktree": {"parentWorktreeId": "r::" + self.topic}}):
            self.assertIn("sync tries again", WT.set_parent(self.repo.path, "feat/fix", "main", True)["warnings"][0])
        cards = {os.path.realpath(fix): {"status": "in-progress", "displayName": "T", "parent": os.path.realpath(self.topic)}}
        f, other = os.path.realpath(fix), self.repo.worktree("feat/other")
        cards[f]["parent"] = os.path.realpath(other)  # the user moved it after the failure
        repo, nest = self.sync(cards)
        self.assertEqual(repo["nested"][0]["action"], "user-edited")
        nest.assert_not_called()
        cards[f]["parent"] = os.path.realpath(self.topic)
        repo, nest = self.sync(cards)
        self.assertEqual(repo["nested"][0]["action"], "nested")
        self.assertIsNone(nest.call_args.args[1])

    def test_sync_does_not_write_over_a_move_it_has_not_seen(self):
        fix = self.repo.worktree("feat/fix")
        self.repo.commit(fix, "f.txt")
        sh("git", "config", "branch.feat/fix.parent", "feat/topic", cwd=self.repo.path)
        cards = {os.path.realpath(fix): {"status": "in-progress", "displayName": "T", "parent": None}}
        for now in ((True, "/moved/during/the/fetch"), (False, None)):
            repo, nest = self.sync(cards, now=lambda p: now)
            self.assertEqual(repo["nested"][0]["action"], "left")
            nest.assert_not_called()
        with mock.patch.object(WT, "orca_cli", return_value="/x/orca"), mock.patch.object(WT, "orca_json", return_value=None):
            self.assertIn("run set-parent again", WT.set_parent(self.repo.path, "feat/fix", "feat/topic", True)["warnings"][0])
        repo, nest = self.sync(cards)  # at the top level, but nobody knows whether the user put it there
        self.assertEqual(repo["nested"][0]["action"], "user-edited")
        nest.assert_not_called()

    def test_an_unknown_default_branch_needs_an_explicit_parent(self):
        with mock.patch.object(WT, "default_branch", return_value=None):
            res = self.new("hotfix/unknown", None, "main")
        self.assertIn("default branch is unknown", res["error"])
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/hotfix/unknown"))

    def test_a_branch_that_moves_right_before_deletion_keeps_its_new_commit(self):
        wt = self.repo.worktree("feat/done")
        self.repo.commit(wt, "d.txt")
        self.repo.squash_into_main("feat/done")
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        sh("git", "worktree", "remove", wt, cwd=self.repo.path)
        real, topic = WT.git, WT.rev(self.repo.path, "feat/topic")

        def late(r, *a, **k):
            if a[:2] == ("update-ref", "-d"):
                real(r, "update-ref", "refs/heads/feat/done", topic)
            return real(r, *a, **k)

        res = {"branchDeleted": False}
        with mock.patch.object(WT, "git", side_effect=late):
            WT.delete_finished_branch(self.repo.path, "feat/done", res)
        self.assertFalse(res["branchDeleted"])
        self.assertIn("branch moved", res["branchError"])
        self.assertEqual(WT.rev(self.repo.path, "feat/done"), topic)
        sh("git", "update-ref", "refs/heads/feat/done", "main", cwd=self.repo.path)
        sh("git", "config", "branch.feat/done.landed", "main", cwd=self.repo.path)
        WT.delete_finished_branch(self.repo.path, "feat/done", res)
        self.assertTrue(res["branchDeleted"])
        self.assertIsNone(self.conf("feat/done", "landed"))

    def test_same_parent_warns_when_it_went_back_and_a_lost_cut_point_is_reported(self):
        self.new("feat/took", "feat/topic")
        old = WT.rev(self.repo.path, "main")
        for ref in ("refs/heads/feat/topic", "refs/remotes/origin/feat/topic"):
            sh("git", "update-ref", ref, old, cwd=self.repo.path)
        self.assertIn("with 1 commits", WT.set_parent(self.repo.path, "feat/took", "feat/topic", False)["warnings"][0])
        real = WT.cfg_set
        with mock.patch.object(WT, "cfg_set", side_effect=lambda r, k, v: False if k.endswith(".basecommit") else real(r, k, v)):
            self.assertIn("basecommit", self.new("feat/z", "feat/topic")["warnings"][0])

    def test_dry_run_uses_the_parent_it_would_import(self):
        hand = self.repo.worktree("feat/hand")
        self.repo.commit(hand, "h.txt")
        sh("git", "merge", "-q", "--no-ff", "-m", "back", "feat/hand", cwd=self.topic)
        cards = {os.path.realpath(hand): {"status": "in-progress", "displayName": "T", "parent": os.path.realpath(self.topic),
                                          "parentExplicit": True}}
        for dry in (True, False):
            row = next(r for r in self.sync(cards, dry=dry)[0]["status"] if r["branch"] == "feat/hand")
            self.assertEqual((row["landing"], row["to"]), ("in-parent", "completed"))

    def test_reported_parent_is_the_recorded_one(self):
        path = self.new("feat/part", "feat/topic")["path"]
        sh("git", "worktree", "remove", path, cwd=self.repo.path)
        self.assertEqual(self.new("feat/part")["parent"], "feat/topic")
        real = WT.cfg_set
        with mock.patch.object(WT, "cfg_set", side_effect=lambda r, k, v: False if k.endswith(".parent") else real(r, k, v)):
            res = self.new("feat/q", "feat/topic")
        self.assertEqual((res["created"], res["parent"]), (True, None))
        self.assertIn("set-parent feat/q feat/topic", res["warnings"][0])
        with mock.patch.object(WT, "cfg_set", side_effect=lambda r, k, v: False if k.endswith(".base") else real(r, k, v)):
            res = self.new("feat/r", "feat/topic")
        self.assertIn("branch.feat/r.base", res["warnings"][0])
        self.assertEqual(WT.landing(WT.RepoCtx(self.repo.path), "feat/r", True)["state"], "in-progress")

    def test_default_target_follows_the_repository_mode_and_compares_real_copies(self):
        sh("git", "branch", "develop", cwd=self.repo.path)
        dev = str(self.base / "dev")
        sh("git", "worktree", "add", "-q", dev, "develop", cwd=self.repo.path)
        self.repo.commit(dev, "d.txt")
        sh("git", "config", "worktree-flow.trunk", "develop", cwd=self.repo.path)  # mode is branch
        for parent in (None, "main"):
            self.assertIn("lacks", self.new("feat/d", parent, "develop")["error"])
        self.repo.commit(self.repo.path, "unpushed.txt")
        self.assertIn("main has 1 commits that origin/main lacks", self.new("feat/e", "main", "main")["error"])

    def test_reverted_cherry_pick_is_still_carried(self):
        src = self.repo.worktree("feat/src")
        pick = self.repo.commit(src, "c.txt")
        self.repo.commit(self.repo.path, "between.txt")  # another parent, so the pick is another commit
        sh("git", "cherry-pick", pick, cwd=self.repo.path)
        sh("git", "revert", "--no-edit", "HEAD", cwd=self.repo.path)
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        self.assertIn("lacks", self.new("feat/again", "main", "feat/src")["error"])

    def test_the_checked_commit_is_the_one_created_from(self):
        checked, real = WT.rev(self.repo.path, "feat/topic"), WT.carried

        def moves(*a):
            n = real(*a)
            self.repo.commit(self.topic, "late.txt")
            return n

        with mock.patch.object(WT, "carried", side_effect=moves):
            self.assertTrue(self.new("feat/p", "feat/topic", "feat/topic")["created"])
        self.assertEqual(WT.rev(self.repo.path, "feat/p"), checked)

    def test_deletion_stops_when_the_parent_or_branch_changes_during_the_check(self):
        part = self.new("feat/part", "feat/topic")["path"]
        self.repo.commit(part, "p.txt")
        sh("git", "push", "-q", "origin", "feat/part:feat/topic", "feat/part:feat/b", cwd=self.repo.path)
        sh("git", "worktree", "remove", part, cwd=self.repo.path)
        real, tip = WT.git, WT.rev(self.repo.path, "feat/part")

        def swap(r, *a, **k):
            out = real(r, *a, **k)
            if a[0] == "fetch":
                real(r, "config", "branch.feat/part.parent", "feat/b")
            return out

        res = {}
        with mock.patch.object(WT, "git", side_effect=swap):
            WT.delete_finished_branch(self.repo.path, "feat/part", res)
        self.assertIn("parent changed", res["branchError"])
        real_land = WT.landing

        def land_then_move(*a, **k):
            info = real_land(*a, **k)
            sh("git", "update-ref", "refs/heads/feat/part", "main", cwd=self.repo.path)
            return info

        self.repo.squash_into_main("feat/part")
        sh("git", "push", "-q", "origin", "main", cwd=self.repo.path)
        with mock.patch.object(WT, "landing", side_effect=land_then_move):
            WT.delete_finished_branch(self.repo.path, "feat/part", res)
        self.assertIn("branch moved", res["branchError"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/feat/part") and tip)

    def test_nesting_records_survive_interleaved_writers(self):
        stale = WT.load_state()
        with WT.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda i: WT.remember_nesting(f"/w/{i}", f"b{i}", "/w/top"), range(24)))
        stale["/w/x"] = {"branch": "x", "status": "todo"}
        WT.save_state(stale)  # a long sync saves what it loaded before
        state = WT.load_state()
        self.assertEqual((len(state["(parents)"]), state["/w/x"]["status"]), (24, "todo"))

    def test_dry_run_uses_an_imported_base_and_parent_together(self):
        path = self.new("feat/new", "feat/topic")["path"]
        for key in ("base", "parent"):
            sh("git", "config", "--unset", f"branch.feat/new.{key}", cwd=self.repo.path)
        cards = {os.path.realpath(path): {"status": "in-progress", "displayName": "T", "baseRef": "refs/heads/feat/topic",
                                          "parent": os.path.realpath(self.topic), "parentExplicit": True}}
        for dry in (True, False):
            row = next(r for r in self.sync(cards, dry=dry)[0]["status"] if r["branch"] == "feat/new")
            self.assertEqual(row["landing"], "in-progress")

    def test_set_parent_says_when_the_cut_point_is_unknown(self):
        self.new("feat/took", "feat/topic")
        sh("git", "config", "--unset", "branch.feat/took.basecommit", cwd=self.repo.path)
        with mock.patch.object(WT, "created_at", return_value=None):  # reflog expired
            self.assertIn("could not tell", WT.set_parent(self.repo.path, "feat/took", "main", False)["warnings"][0])

    def test_set_parent_warning_follows_what_the_branch_took(self):
        self.new("feat/clean", "main")
        sh("git", "config", "branch.feat/clean.base", "refs/heads/feat/topic", cwd=self.repo.path)  # base moved on
        self.assertEqual(WT.set_parent(self.repo.path, "feat/clean", "main", False)["warnings"], [])
        self.new("feat/took", "feat/topic")
        sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=self.topic)  # base went back
        self.assertIn("with 1 commits", WT.set_parent(self.repo.path, "feat/took", "main", False)["warnings"][0])


class NewAndInUseTests(Base):
    def test_new_creates_worktree_with_lineage_and_refuses_conflicts(self):
        res = WT.new_worktree(self.repo.path, "feat/topic", None, None, None, use_orca=False)
        self.assertTrue(res["created"], res)
        wt = Path(self.repo.path, ".worktrees", "feat/topic")
        self.assertTrue(wt.is_dir())
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/topic.base"), "refs/heads/main")
        self.assertIsNone(WT.cfg_get(self.repo.path, "branch.feat/topic.merge"))  # --no-track
        sub = WT.new_worktree(self.repo.path, "feat/topic-part", "feat/topic", None, None, use_orca=False)
        self.assertEqual(WT.cfg_get(self.repo.path, "branch.feat/topic-part.parent"), "feat/topic")
        self.assertEqual(sub["base"], "refs/heads/feat/topic")
        self.assertIn("conflicts with refs/heads/feat/topic",
                      WT.new_worktree(self.repo.path, "feat/topic/part", None, None, None, False)["error"])
        Path(self.repo.path, ".worktrees", "feat/busy").mkdir(parents=True)
        self.assertIn("occupied", WT.new_worktree(self.repo.path, "feat/busy", None, None, None, False)["error"])
        self.assertFalse(WT.ref_exists(self.repo.path, "refs/heads/feat/busy"))

    def test_new_excludes_the_worktrees_folder_once(self):
        WT.new_worktree(self.repo.path, "feat/one", None, None, None, use_orca=False)
        WT.new_worktree(self.repo.path, "feat/two", None, None, None, use_orca=False)
        self.assertNotIn(".worktrees", sh("git", "status", "--porcelain", cwd=self.repo.path))
        exclude = Path(self.repo.path, ".git", "info", "exclude").read_text().splitlines()
        self.assertEqual(exclude.count("/.worktrees/"), 1)

    def test_unknown_process_list_refuses_real_removal(self):
        wt = self.repo.worktree("idle")
        real_run = WT.run

        def lsof_times_out(cmd, cwd=None, timeout=60, both=False, **kw):
            return (127, "timed out") if cmd[0] == "lsof" else real_run(cmd, cwd, timeout, both, **kw)

        with mock.patch.object(WT, "process_cwds", REAL_PROCESS_CWDS), \
                mock.patch.object(WT.shutil, "which", side_effect=lambda n: "/usr/sbin/lsof" if n == "lsof" else None), \
                mock.patch.object(WT, "run", side_effect=lsof_times_out):
            self.assertIsNone(WT.process_cwds())
            self.assertTrue(self.scan()["warnings"])
            dry = WT.remove([wt], 7, False, False, False)["results"][0]
            res = WT.remove([wt], 7, False, False, True)["results"][0]
        self.assertIn("--yes will refuse", dry["warning"])
        self.assertIn("in-use unknown", res["error"])
        self.assertFalse(res["removed"])
        self.assertTrue(Path(wt).is_dir())

    def test_in_use_blocks_even_with_allow_recent(self):
        wt = self.repo.worktree("busy", idle=False)
        with mock.patch.object(WT, "process_cwds", return_value=[os.path.join(wt, "src")]):
            self.assertEqual(by_path(self.scan())[wt]["blockers"], ["in-use", "recent"])
            res = WT.remove([wt], 7, False, False, True, allow_recent=True)["results"][0]
        self.assertIn("in-use", res["error"])
        self.assertTrue(Path(wt).is_dir())
        orca = {os.path.realpath(wt): {"pinned": False, "activity": 0.0, "live": 1}}
        with mock.patch.object(WT, "orca_worktrees", return_value=orca):
            self.assertIn("in-use", by_path(self.scan(use_orca=True))[wt]["blockers"])

    def test_scan_reports_stray_branches_and_primary(self):
        sh("git", "config", "worktree-flow.mode", "trunk", cwd=self.repo.path)
        side = self.repo.worktree("side")
        self.repo.commit(side, "s.txt")
        sh("git", "worktree", "remove", side, cwd=self.repo.path)
        repo = self.scan()["repos"][0]
        self.assertEqual((repo["mode"], repo["strayBranches"]), ("trunk", ["side"]))
        self.assertFalse(repo["primary"]["offDefault"])


class DiscoveryAndHostTests(Base):
    def test_roots_list_first_level_main_repos_only(self):
        other = Repo(self.base, "other")
        self.repo.worktree("idle")
        Path(self.base, "plain").mkdir()
        self.assertEqual(WT.repos_under(str(self.base)), [self.repo.path, other.path])

    def test_repo_argument_resolves_a_linked_worktree_to_its_main_repo(self):
        wt = self.repo.worktree("idle")
        self.assertEqual(WT.discover_repos([], [wt, self.repo.path]), [self.repo.path])

    def test_config_supplies_roots_and_days(self):
        self.repo.worktree("idle")
        cfg = self.base / "cfg" / "worktree-flow" / "config.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(json.dumps({"roots": [str(self.base)], "days": 60}))
        out = subprocess.run([sys.executable, str(SCRIPT), "--json", "scan", "--no-remote"], capture_output=True,
                             text=True, env={**os.environ}, cwd=str(self.base), check=True).stdout
        report = json.loads(out)
        self.assertEqual(report["days"], 60)
        self.assertEqual(report["summary"], {"repos": 1, "worktrees": 1, "removable": 0,
                                             "branchDeletable": 0, "pruned": 0})

    def test_remote_parsing(self):
        cases = {
            "git@github.com:owner/repo.git": ("github", "owner/repo"),
            "https://github.com/owner/repo": ("github", "owner/repo"),
            "https://cnb.cool/org/group/repo.git": ("cnb", "org/group/repo"),
            "git@gitlab.com:group/sub/repo.git": ("gitlab", "group/sub/repo"),
            "https://example.com/a/b.git": (None, None),
        }
        sh("git", "remote", "add", "origin", "x", cwd=self.repo.path)
        for url, want in cases.items():
            sh("git", "remote", "set-url", "origin", url, cwd=self.repo.path)
            self.assertEqual(WT.remote_of(self.repo.path), want, url)

    def test_cnb_pages_until_every_branch_is_found(self):
        pages = {
            "1": {"data": [{"number": "9", "state": "open", "is_merged": False, "head": {"ref": "refs/heads/a"}},
                           {"number": "8", "state": "closed", "is_merged": True, "head": {"ref": "refs/heads/a"}}]},
            "2": {"data": [{"number": "5", "state": "closed", "is_merged": True, "head": {"ref": "refs/heads/b"}}]},
            "3": {"data": []},
        }
        calls = []

        def fake_run(cmd, cwd=None, timeout=60):
            if cmd[1] == "users":
                return 0, json.dumps({"data": {"username": "me"}})
            self.assertEqual(cmd[cmd.index("--authors") + 1], "me")
            page = cmd[cmd.index("--page") + 1]
            calls.append(page)
            return 0, json.dumps(pages[page])

        with mock.patch.object(WT, "run", side_effect=fake_run), mock.patch.object(WT, "_cnb_user", []):
            got = WT.cnb_states("org/repo", ["a", "b", "c"])
        self.assertEqual(got["a"]["state"], "open")  # newest request wins
        self.assertEqual(got["b"], {"state": "merged", "url": "https://cnb.cool/org/repo/-/pulls/5"})
        self.assertEqual(got["c"]["state"], "none")
        self.assertEqual(calls, ["1", "2", "3"])

    def test_failing_cnb_cli_leaves_branches_unknown(self):
        with mock.patch.object(WT, "run", return_value=(1, "env: node: No such file or directory")), \
                mock.patch.object(WT, "_cnb_user", []):
            self.assertEqual(WT.cnb_states("org/repo", ["a"]), {})
        sh("git", "remote", "add", "origin", "https://cnb.cool/org/repo.git", cwd=self.repo.path)
        with mock.patch.object(WT, "run", return_value=(1, "")), mock.patch.object(WT.shutil, "which", return_value="/x/cnb"), \
                mock.patch.object(WT, "_cnb_user", []):
            self.assertEqual(WT.request_states(self.repo.path, ["a"]), {"a": {"state": "unknown", "url": None}})

    def test_pick_state_prefers_open_then_merged(self):
        self.assertEqual(WT.pick_state([("closed", "c"), ("merged", "m")])["state"], "merged")
        self.assertEqual(WT.pick_state([("merged", "m"), ("open", "o")])["state"], "open")
        self.assertEqual(WT.pick_state([])["state"], "none")


class RoundFourTests(Base):
    def test_long_lived_branch_is_never_deleted_and_never_saves_itself(self):
        sh("git", "config", "worktree-flow.mode", "trunk", cwd=self.repo.path)
        self.repo.commit(self.repo.path, "only-main.txt", msg="only on main")  # on no other ref
        sh("git", "checkout", "-q", "--detach", cwd=self.repo.path)
        self.assertFalse(WT.landing(WT.RepoCtx(self.repo.path), "main", False)["saved"])
        res = WT.remove_branches(self.repo.path, ["main"], yes=True)["results"][0]
        self.assertIn("long-lived", res["error"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/main"))
        res = WT.abandon(["main"], self.repo.path, include_dirty=False, use_orca=False, yes=True)["results"][0]
        self.assertIn("long-lived", res["error"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/main"))
        wt = str(self.base / "trunk-wt")
        sh("git", "worktree", "add", "-q", wt, "main", cwd=self.repo.path)
        Repo.age(wt)
        dry = WT.remove([wt], 7, delete_branch=True, use_orca=False, yes=False)["results"][0]
        self.assertFalse(dry["wouldDeleteBranch"])
        res = WT.remove([wt], 7, delete_branch=True, use_orca=False, yes=True)["results"][0]
        self.assertTrue(res["removed"], res)
        self.assertFalse(res["branchDeleted"])
        self.assertIn("long-lived", res["branchError"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/main"))
        kept = {}
        WT.delete_finished_branch(self.repo.path, "main", kept)  # the last guard on its own
        self.assertIn("long-lived", kept["branchError"])
        self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/main"))

    def test_abandon_rechecks_ignored_and_unreadable_right_before_forcing(self):
        Path(self.repo.path, ".git", "info", "exclude").write_text(".env\n")
        for late in ("ignored", "unreadable"):
            with self.subTest(late=late):
                wt = self.repo.worktree("feat/late-" + late)
                self.repo.commit(wt, late + ".txt")
                calls, real_dirty = [], WT.dirty_paths
                late_status = []

                def cwds():
                    calls.append(1)
                    if len(calls) == 2:  # abandon's own re-check, after its first status read
                        if late == "ignored":
                            Path(wt, ".env").write_text("SECRET")
                        else:
                            late_status.append(None)
                    return []

                def dirty(path):
                    return None if late_status else real_dirty(path)

                with mock.patch.object(WT, "process_cwds", side_effect=cwds), \
                        mock.patch.object(WT, "dirty_paths", side_effect=dirty):
                    res = WT.abandon([wt], None, include_dirty=True, use_orca=False, yes=True)["results"][0]
                self.assertEqual(res.get("error"), "not abandoned: changed since it was checked")
                self.assertFalse(res["removed"])
                self.assertTrue(Path(wt).is_dir())
                if late == "ignored":
                    self.assertEqual(Path(wt, ".env").read_text(), "SECRET")
                self.assertTrue(WT.ref_exists(self.repo.path, "refs/heads/feat/late-" + late))

    @staticmethod
    def merged(repo, branches, since=0):
        return {b: {"state": "merged", "url": None} for b in branches}

    def test_remove_rechecks_locked_right_before_deleting(self):
        wt = self.repo.worktree("late-lock")

        def lock(repo, branches, since=0):
            sh("git", "worktree", "lock", wt, cwd=self.repo.path)
            return self.merged(repo, branches)

        with mock.patch.object(WT, "request_states", side_effect=lock):
            res = WT.remove([wt], 7, delete_branch=True, use_orca=False, yes=True)["results"][0]
        # git itself refuses a locked worktree too; the script's own re-check must refuse first.
        self.assertEqual(res.get("error"), "not removable: locked")
        self.assertTrue(Path(wt).is_dir())

    def test_remove_rechecks_orca_pin_and_live_terminal_right_before_deleting(self):
        for key, value, blocker in (("pinned", True, "pinned"), ("live", 1, "in-use")):
            with self.subTest(key=key):
                wt = self.repo.worktree("late-" + key)
                orca = {os.path.realpath(wt): {"pinned": False, "activity": 0.0}}

                def late(repo, branches, since=0):
                    orca[os.path.realpath(wt)][key] = value
                    return self.merged(repo, branches)

                with mock.patch.object(WT, "request_states", side_effect=late), \
                        mock.patch.object(WT, "orca_worktrees", side_effect=lambda: {k: dict(v) for k, v in orca.items()}):
                    res = WT.remove([wt], 7, delete_branch=True, use_orca=True, yes=True)["results"][0]
                self.assertEqual(res.get("error"), "not removable: " + blocker)
                self.assertFalse(res["removed"])
                self.assertTrue(Path(wt).is_dir())

    def test_old_git_is_reported_as_a_version_problem(self):
        self.assertIsNone(WT.git_too_old())  # the git running these tests
        with mock.patch.object(WT, "run", return_value=(0, "git version 2.30.1\n")):
            self.assertIn("2.38", WT.git_too_old())
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = WT.main(["--no-orca", "scan", "--repo", self.repo.path])
        self.assertEqual(rc, 1)
        self.assertIn("git >= 2.38", err.getvalue())
        self.assertIn("2.30.1", err.getvalue())
        with mock.patch.object(WT, "run", return_value=(0, "git version (unparsable)\n")):
            self.assertIsNone(WT.git_too_old())  # unknown is not refused

    def test_new_on_existing_branch_prints_no_none_and_docstring_lists_every_command(self):
        sh("git", "branch", "feat/old", cwd=self.repo.path)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = WT.main(["--no-orca", "new", "feat/old", "--repo", self.repo.path])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertNotIn("None", out.getvalue())
        self.assertIn("existing branch, no base recorded", out.getvalue())
        commands = WT.build_parser()._subparsers._group_actions[0].choices
        for name in commands:
            self.assertRegex(WT.__doc__, r"(?m)^  " + re.escape(name) + r"\s", name)


class ReminderCardTests(unittest.TestCase):
    """The Feishu card notify.zsh sends, and how it picks the target; pure logic, no network."""

    RES = {"overdueDays": 7, "repos": [
        {"path": "/w/zeta", "overdue": [{"branch": "feat/a_b", "days": 9, "exact": False, "url": None}]},
        {"path": "/w/alpha", "overdue": [
            {"branch": "fix/x", "days": 8, "exact": True, "url": "https://cnb.cool/o/g/alpha/-/tree/fix/x"},
            {"branch": "fix/y", "days": 20, "exact": True, "url": None}]},
        {"path": "/w/empty", "overdue": []}]}

    def test_tree_link_per_host(self):
        self.assertEqual(WT.tree_link("git@cnb.cool:o/g/r.git", "feat/a"), "https://cnb.cool/o/g/r/-/tree/feat/a")
        self.assertEqual(WT.tree_link("https://cnb.cool/o/g/r", "feat/a#1"), "https://cnb.cool/o/g/r/-/tree/feat/a%231")
        self.assertEqual(WT.tree_link("git@github.com:o/r.git", "x"), "https://github.com/o/r/tree/x")
        self.assertEqual(WT.tree_link("ssh://git@gitlab.example.com:2222/g/r.git", "x"),
                         "https://gitlab.example.com/g/r/-/tree/x")
        self.assertIsNone(WT.tree_link("git@example.com:o/r.git", "x"))

    def test_card_groups_by_repo_with_links_and_one_accent_colour(self):
        card = WT.reminder_card(self.RES)
        self.assertEqual(card["schema"], "2.0")
        self.assertEqual(card["header"]["template"], "blue")
        self.assertEqual(card["header"]["title"]["content"], "worktree 提醒：3 个分支进 test 超过 7 天")
        blocks = [e["content"] for e in card["body"]["elements"]]
        self.assertEqual(len(blocks), 3)  # alpha, zeta, then the check line; the empty repo is left out
        self.assertTrue(blocks[0].startswith("**alpha**"))
        self.assertLess(blocks[0].index("fix/y"), blocks[0].index("fix/x"))  # longest in test first
        self.assertIn("[fix/x](https://cnb.cool/o/g/alpha/-/tree/fix/x)", blocks[0])
        self.assertIn("fix/y　<font color='grey'>已在 test 20 天</font>", blocks[0])
        self.assertIn("feat/a&#95;b　<font color='grey'>已在 test 约 9 天</font>", blocks[1])  # no link, escaped
        self.assertIn("landed --repo &#60;仓库&#62; &#60;分支&#62;", blocks[2])
        self.assertNotIn("color='red'", json.dumps(card, ensure_ascii=False))
        self.assertEqual(WT.reminder_card({"overdueDays": 7, "repos": [{"path": "/w/a", "overdue": []}]}), {})

    def test_notify_plan_pairs_card_with_report_and_reads_target_from_config(self):
        with tempfile.TemporaryDirectory() as d:
            report = Path(d) / "r.txt"
            text = WT.reminder_text(self.RES)
            report.write_text(text, encoding="utf-8")
            WT.write_card(report, text, self.RES)
            env = Path(d) / "app.env"
            env.write_text("", encoding="utf-8")
            plan = WT.notify_plan(str(report), {})
            self.assertEqual((plan["target"], plan["chat"]), ("dm", None))  # no config: the DM, as before
            self.assertEqual(json.loads(plan["card"]), WT.reminder_card(self.RES))
            plan = WT.notify_plan(str(report), {"notify": {"chat": "oc_abc123", "appEnv": str(env)}})
            self.assertEqual((plan["target"], plan["chat"], plan["appEnv"]), ("chat", "oc_abc123", str(env)))
            for bad in ({"chat": "ou_abc", "appEnv": str(env)}, {"chat": "oc_abc", "appEnv": str(env) + ".x"}, "oc_abc"):
                plan = WT.notify_plan(str(report), {"notify": bad})
                self.assertEqual(plan["target"], "dm", bad)
                self.assertTrue(plan["notes"], bad)
            report.write_text("another report\n", encoding="utf-8")  # a card left from another run is not sent
            plan = WT.notify_plan(str(report), {})
            self.assertIsNone(plan["card"])
            self.assertIn("another report", plan["notes"][0])
            report.write_text("", encoding="utf-8")  # --changes-only emptied it: empty card, nothing to send
            WT.write_card(report, "", self.RES)
            self.assertEqual(json.loads(WT.card_path(report).read_text())["card"], {})
            self.assertIsNone(WT.notify_plan(str(report), {})["card"])

    def test_button_per_repo_only_when_the_launch_command_gives_a_url(self):
        card = WT.reminder_card(self.RES, {"/w/alpha": "http://127.0.0.1:9/l/1"})
        buttons = [e for e in card["body"]["elements"] if e["tag"] == "button"]
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0]["text"]["content"], "在 Orca 处理")
        self.assertEqual(buttons[0]["behaviors"], [{"type": "open_url", "default_url": "http://127.0.0.1:9/l/1"}])
        self.assertEqual(card["body"]["elements"][1], buttons[0])  # right under alpha's block
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_STATE_HOME": d}):
            report = Path(d) / "r.txt"
            text = WT.reminder_text(self.RES)
            report.write_text(text, encoding="utf-8")
            WT.write_card(report, text, self.RES)
            env = Path(d) / "app.env"
            env.write_text("", encoding="utf-8")
            calls = Path(d) / "calls.txt"
            ok = Path(d) / "ok.sh"
            ok.write_text('#!/bin/sh\necho "$@" >> "%s"\necho \'{"url":"http://127.0.0.1:9/l/x","id":"x"}\'\n' % calls)
            ok.chmod(0o755)
            cfg = {"notify": {"chat": "oc_abc", "appEnv": str(env), "launchLink": [str(ok), "--agent", "claude"]}}
            plan = WT.notify_plan(str(report), cfg, buttons=True)
            self.assertEqual(plan["buttons"], 2)
            self.assertEqual(json.loads(plan["card"])["body"]["elements"][1]["tag"], "button")
            alpha = [a for a in calls.read_text().splitlines() if "--repo /w/alpha " in a]
            self.assertEqual(len(alpha), 1)
            self.assertTrue(alpha[0].startswith("--agent claude --repo /w/alpha --prompt-file "))
            self.assertIn("--title alpha worktree 收尾 --ttl-days 7 --json", alpha[0])
            prompt = Path(alpha[0].split("--prompt-file ")[1].split(" ")[0]).read_text(encoding="utf-8")
            self.assertIn("--json landed --repo /w/alpha fix/x fix/y", prompt)
            self.assertIn("不要自己合并", prompt)
            self.assertEqual(WT.notify_plan(str(report), cfg)["buttons"], 0)  # no --buttons (dry run)
            for broken in ([str(Path(d) / "missing")], ["false"], ["echo", "not json"]):
                cfg["notify"]["launchLink"] = broken
                plan = WT.notify_plan(str(report), cfg, buttons=True)
                self.assertEqual(plan["buttons"], 0, broken)
                self.assertNotIn('"button"', plan["card"], broken)
                self.assertTrue(plan["card"])  # the card still goes out


    def test_main_worktree_off_main_gets_a_card_line_and_orca_buttons(self):
        off = {"path": "/w/solo", "branch": None, "head": "8651e79", "want": "main", "dirty": False, "holder": None}
        res = {"overdueDays": 7, "repos": [{"path": "/w/solo", "overdue": [], "offTrunk": off}]}
        card = WT.reminder_card(res)
        self.assertEqual(card["header"]["title"]["content"], "worktree 提醒：1 个仓库主目录不在主分支")
        self.assertIn("主目录是游离 HEAD 8651e79，不在 main", card["body"]["elements"][0]["content"])
        self.assertNotIn("test 里的分支", card["body"]["elements"][-1]["content"])
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_STATE_HOME": d}):
            report = Path(d) / "r.txt"
            text = WT.reminder_text(res)
            report.write_text(text, encoding="utf-8")
            WT.write_card(report, text, res)
            env = Path(d) / "app.env"
            env.write_text("", encoding="utf-8")
            cfg = {"notify": {"chat": "oc_abc", "appEnv": str(env), "callbackButton": "worktree_orca"}}
            plan = WT.notify_plan(str(report), cfg, buttons=True)
            self.assertEqual(plan["buttons"], 1)
            elements = json.loads(plan["card"])["body"]["elements"]
            self.assertEqual([e["text"]["content"] for e in elements if e["tag"] == "button"],
                             ["Orca · agy", "Orca · Claude"])
            task = elements[1]["behaviors"][0]["value"]["task"]
            prompt = json.loads((Path(d) / "worktree-flow" / "prompts" / f"{task}.json").read_text())["prompt"]
            self.assertIn("git switch main", prompt)
            self.assertIn("orca worktree ps", prompt)
            self.assertIn("不要用 `git checkout --detach` 绕开", prompt)
        self.assertEqual(WT.only_if_changed(res, text, save=False), text)

    def test_callback_button_carries_only_the_task_stem(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_STATE_HOME": d}):
            report = Path(d) / "r.txt"
            text = WT.reminder_text(self.RES)
            report.write_text(text, encoding="utf-8")
            WT.write_card(report, text, self.RES)
            env = Path(d) / "app.env"
            env.write_text("", encoding="utf-8")
            cfg = {"notify": {"chat": "oc_abc", "appEnv": str(env), "callbackButton": "worktree_orca",
                              "launchLink": ["false"]}}  # callbackButton wins; launchLink is never run
            plan = WT.notify_plan(str(report), cfg, buttons=True)
            self.assertEqual(plan["buttons"], 2)
            self.assertTrue(plan["callback"])
            self.assertNotIn('"button"', plan["cardPlain"])  # what the DM fallback sends
            elements = json.loads(plan["card"])["body"]["elements"]
            agy, claude = elements[1], elements[2]
            self.assertEqual([(agy["text"]["content"], agy["type"]), (claude["text"]["content"], claude["type"])],
                             [("Orca · agy", "primary"), ("Orca · Claude", "default")])
            self.assertEqual(claude["behaviors"][0]["value"]["agent"], "claude")
            behavior = agy["behaviors"][0]
            self.assertEqual(behavior["type"], "callback")
            self.assertEqual(set(behavior["value"]), {"wa", "task", "agent"})
            self.assertEqual(behavior["value"]["agent"], "antigravity")
            self.assertEqual(behavior["value"]["wa"], "worktree_orca")
            self.assertRegex(behavior["value"]["task"], r"^\d{4}-\d{2}-\d{2}-alpha-[0-9a-f]{8}$")
            task = json.loads((Path(d) / "worktree-flow" / "prompts" / f"{behavior['value']['task']}.json")
                              .read_text(encoding="utf-8"))
            self.assertEqual(task["repo"], "/w/alpha")
            self.assertIn("--json landed --repo /w/alpha fix/x fix/y", task["prompt"])
            self.assertEqual(WT.notify_plan(str(report), cfg)["buttons"], 0)  # no --buttons (dry run)
            cfg["notify"]["callbackButton"] = "Bad Key!"  # an odd key falls back to launchLink
            self.assertEqual(WT.notify_plan(str(report), cfg, buttons=True)["buttons"], 0)


if __name__ == "__main__":
    unittest.main()
