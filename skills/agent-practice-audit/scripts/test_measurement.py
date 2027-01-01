#!/usr/bin/env python3
"""Measurement-validity regressions (review letters A-H). All inputs are synthetic and live in temp dirs."""

from __future__ import annotations

import importlib.util
import json
import os
import plistlib
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


EX = load("extract")
AG = load("aggregate")
CS = load("config_scan")
CO = load("consensus")
PJ = load("prejudge")
PRACTICES_DOC = json.loads((HERE.parent / "references" / "practices.json").read_text(encoding="utf-8"))
PRACTICES = PRACTICES_DOC["practices"]


def write_jsonl(path: Path, rows: list) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n",
                    encoding="utf-8")
    return str(path)


def tags(*calls) -> dict:
    """Tool counter after the given (name, args) calls on a fresh row."""
    r = EX.new_row("claude", "/x/s.jsonl")
    for name, args in calls:
        EX.tool_call(r, name, args)
    return dict(r["tools"])


def claude_entry(kind, ts, **kw):
    return {"type": kind, "timestamp": ts, "entrypoint": kw.pop("entry", "cli"), "cwd": kw.pop("cwd", "/w/app"), **kw}


def claude_session(prompt="fix it", tools=(), entry="cli", cwd="/w/app", start="2026-10-01T10:00:00Z",
                   end="2026-10-01T10:30:00Z") -> list:
    rows = [claude_entry("user", start, entry=entry, cwd=cwd, message={"role": "user", "content": prompt})]
    if tools:
        rows.append(claude_entry("assistant", start, entry=entry, cwd=cwd, message={"model": "m", "content": [
            {"type": "tool_use", "name": n, "input": a} for n, a in tools]}))
    rows.append(claude_entry("user", end, entry=entry, cwd=cwd, message={"content": [{"type": "tool_result", "content": "ok"}]}))
    return rows


class TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()


# ---------------------------------------------------------------- A: keyword tagging

class A_Tagging(TmpCase):
    def test_only_shell_tools_at_command_position(self):
        self.assertEqual(tags(("Bash", {"command": "echo pytest"})), {"Bash": 1})
        self.assertEqual(tags(("Bash", {"command": "git commit -m \"run pytest and eslint\""})),
                         {"Bash": 1, "bash:commit": 1})
        self.assertEqual(tags(("Bash", {"command": "cat <<'EOF'\npytest -q\nEOF"}))["Bash"], 1)
        self.assertNotIn("bash:test", tags(("Bash", {"command": "cat <<'EOF'\npytest -q\nEOF"})))
        for cmd, tag in (("cd app && pnpm -s test", "test"), ("ls | xargs -n1 eslint", "lint"),
                         ("npx vitest run", "test"), ("FOO=1 uv run pytest", "test"), ("python3 -m unittest t", "test"),
                         ("pnpm --filter web run typecheck", "typecheck"), ("bash -lc 'go test ./...'", "test"),
                         ("git -C repo diff", "git_diff"), ("claude -p 'hi'", "headless"), ("codex exec -", "headless")):
            self.assertEqual(tags(("Bash", {"command": cmd})).get("bash:" + tag), 1, cmd)
        # Non-shell tools never produce bash:* tags, even with a "command" or "input" argument.
        self.assertEqual(tags(("Monitor", {"command": "pytest"})), {"Monitor": 1})
        self.assertEqual(tags(("WebFetch", {"input": "pnpm test"})), {"WebFetch": 1})

    def test_codex_patch_and_code_cells(self):
        patch = "*** Begin Patch\n*** Update File: a.py\n+# run pytest here\n*** Add File: b.py\n+x\n*** End Patch"
        cell = ('const r = await tools.exec_command({cmd: "pnpm test && git diff"});\n'
                'await tools.apply_patch("' + patch.replace("\n", "\\n") + '");\ntext(r)')
        rows = [{"type": "session_meta", "timestamp": "2026-10-02T09:00:00Z", "payload": {"originator": "codex-tui"}},
                {"type": "event_msg", "payload": {"type": "user_message", "message": "go"}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "apply_patch", "input": patch}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": "echo pytest"}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input": cell}}]
        r = EX.codex(write_jsonl(self.tmp / "c.jsonl", rows))
        self.assertEqual(r["tools"]["bash:test"], 1)  # from the exec_command cmd only, not the patch or echo text
        self.assertEqual(r["tools"]["bash:git_diff"], 1)
        self.assertEqual((r["tools"]["exec_command"], r["tools"]["apply_patch"], r["tools"]["exec"]), (1, 2, 1))
        self.assertEqual(r["edited_files"], 2)

    def test_screenshots(self):
        self.assertNotIn("bash:screenshot", tags(("Read", {"file_path": "/tmp/design.png"})))
        self.assertNotIn("bash:screenshot", tags(("mcp__figma__get_screenshot", {})))
        self.assertEqual(tags(("mcp__browser__take_screenshot", {}))["bash:screenshot"], 1)
        self.assertEqual(tags(("mcp__claude-in-chrome__computer", {"action": "screenshot"}))["bash:screenshot"], 1)
        batch = {"actions": [{"name": "navigate", "input": {}}, {"name": "computer", "input": {"action": "screenshot"}}]}
        self.assertEqual(tags(("mcp__claude-in-chrome__browser_batch", batch))["bash:screenshot"], 1)
        # Reading back an image the session produced counts; any other image read does not.
        t = tags(("Bash", {"command": "npm run build && screencapture -x /tmp/shot.png"}),
                 ("Read", {"file_path": "/tmp/shot.png"}), ("Read", {"file_path": "/tmp/other.png"}))
        self.assertEqual(t["bash:screenshot"], 2)

    def test_worktree_sources(self):
        self.assertEqual(tags(("EnterWorktree", {"name": "x"}))["bash:worktree"], 1)
        self.assertEqual(tags(("Bash", {"command": "claude --worktree feat"}))["bash:worktree"], 1)
        self.assertNotIn("bash:worktree", tags(("Bash", {"command": "echo git worktree"})))
        r = EX.claude(write_jsonl(self.tmp / "w.jsonl", claude_session(cwd="/w/app/.claude/worktrees/feat")))
        self.assertEqual(r["tools"]["bash:worktree"], 1)
        s = AG.aggregate([EX.claude(write_jsonl(self.tmp / f"{i}.jsonl", claude_session(cwd=c)))
                          for i, c in enumerate(("/w/app/.claude/worktrees/feat", "/w/app/.worktrees/b", "/w/app"))])
        self.assertEqual(s["hosts"]["claude"]["cwd_top"], [["(outside ~)/app", 3]])


# ---------------------------------------------------------------- B: aggregate

class B_Aggregate(TmpCase):
    def test_subagent_concept(self):
        reads_output = EX.finish(dict(EX.new_row("grok", "/x"), prompts=1, prompt_chars=1))
        reads_output["tools"]["get_command_or_subagent_output"] += 1
        spawns = EX.finish(dict(EX.new_row("grok", "/y"), prompts=1, prompt_chars=1))
        spawns["tools"]["spawn_subagent"] += 1
        self.assertFalse(AG.has_concept(reads_output, "subagent"))
        self.assertTrue(AG.has_concept(spawns, "subagent"))

    def test_malformed_line_is_an_error_not_an_abort(self):
        good = EX.claude(write_jsonl(self.tmp / "a.jsonl", claude_session()))
        path = self.tmp / "sessions.jsonl"
        path.write_text(json.dumps(good, default=dict) + "\n{not json\n[1,2]\n" + json.dumps({"host": "x", "error": "E"}) + "\n")
        rows, errors = AG.load_rows(str(path))
        self.assertEqual((len(rows), errors), (1, 3))
        out = self.tmp / "summary.json"
        self.assertEqual(AG.main([str(path), "-o", str(out)]), 0)
        self.assertEqual(json.loads(out.read_text())["errors"], 3)

    def test_full_access_is_per_turn(self):
        def turn(approval, sandbox):
            return {"type": "turn_context", "payload": {"approval_policy": approval, "sandbox_policy": {"type": sandbox}}}
        base = [{"type": "session_meta", "payload": {"originator": "codex-tui"}},
                {"type": "event_msg", "payload": {"type": "user_message", "message": "go"}}]
        split = EX.codex(write_jsonl(self.tmp / "s.jsonl", base + [turn("never", "workspace-write"),
                                                                    turn("on-request", "danger-full-access")]))
        joint = EX.codex(write_jsonl(self.tmp / "j.jsonl", base + [turn("never", "danger-full-access")]))
        self.assertFalse(AG.full_access(split))
        self.assertTrue(AG.full_access(joint))


# ---------------------------------------------------------------- C: unknown entrypoints

class C_Entrypoints(TmpCase):
    def test_missing_entrypoint_is_unknown(self):
        rows = claude_session()
        for r in rows:
            r.pop("entrypoint")
        unknown = EX.claude(write_jsonl(self.tmp / "u.jsonl", rows))
        self.assertEqual(unknown["kind"], "unknown")
        self.assertEqual(EX.claude(write_jsonl(self.tmp / "n.jsonl", claude_session(entry="new-thing")))["kind"], "unknown")
        self.assertEqual(EX.claude(write_jsonl(self.tmp / "h.jsonl", claude_session(entry="sdk-cli")))["kind"], "headless")
        human = EX.claude(write_jsonl(self.tmp / "c.jsonl", claude_session()))
        s = AG.aggregate([json.loads(json.dumps(r, default=dict)) for r in (unknown, human)])
        self.assertEqual((s["hosts"]["claude"]["sessions"], s["headless"]["sessions"], s["unknown"]["sessions"]), (1, 0, 1))
        self.assertEqual(PJ.prejudge(s, {}, PRACTICES)["counts"]["claude"]["unknown"], 1)

    def test_extract_host_line_reports_unknown(self):
        proj = self.tmp / "c"
        rows = claude_session()
        for r in rows:
            r.pop("entrypoint")
            r["timestamp"] = "2099-01-01T00:00:00Z"
        write_jsonl(proj / "a.jsonl", rows)
        env = {k: v for k, v in os.environ.items() if not k.startswith("AGENT_PRACTICE_AUDIT")}
        env.update(HOME=str(self.tmp), AGENT_PRACTICE_AUDIT_CLAUDE_GLOBS=str(proj / "*.jsonl"))
        p = subprocess.run([sys.executable, str(HERE / "extract.py"), str(self.tmp / "out.jsonl"), "--hosts", "claude"],
                           capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("human=0", p.stdout)
        self.assertIn("headless=0", p.stdout)
        self.assertIn("unknown=1", p.stdout)

    def test_injected_claude_entries_are_not_prompts(self):
        rows = claude_session()
        rows.insert(1, claude_entry("user", "2026-10-01T10:01:00Z", isMeta=True,
                                    message={"content": [{"type": "text", "text": "Base directory for this skill: x\n不对"}]}))
        rows.insert(1, claude_entry("user", "2026-10-01T10:01:00Z",
                                    message={"content": "<task-notification>done, 不对</task-notification>"}))
        r = EX.claude(write_jsonl(self.tmp / "m.jsonl", rows))
        self.assertEqual((r["prompts"], r["corrections"]), (1, 0))

    def test_workbuddy_scheduled_automation_is_headless(self):
        text = ("<system><automation_system_reminder>The task instructions are provided in <user_query>.\nYou MUST"
                "</automation_system_reminder></system><user_query>summarise the morning news briefly</user_query>")
        rows = [{"type": "message", "role": "user", "timestamp": 1790000001000,
                 "content": [{"type": "input_text", "text": text}]}]
        r = EX.workbuddy(write_jsonl(self.tmp / "wb.jsonl", rows))
        self.assertEqual((r["kind"], r["shape"], r.get("scheduled")),
                         ("headless", EX.prompt_shape("summarise the morning news briefly"), True))

    def test_grok_subagent_session_kind(self):
        d = self.tmp / ".grok" / "sessions" / "p" / "1"
        write_jsonl(d / "chat_history.jsonl", [{"type": "user", "content": "<user_query>x</user_query>"}])
        (d / "summary.json").write_text(json.dumps({"session_kind": "subagent_fork"}))
        self.assertEqual(EX.grok(str(d / "chat_history.jsonl"))["kind"], "subagent")


# ---------------------------------------------------------------- D: config scan

class D_ConfigScan(TmpCase):
    def scan(self, repos=()):
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            return CS.scan([str(r) for r in repos], crontab=False)

    def test_non_object_settings_are_reported_unreadable(self):
        root = self.tmp / ".claude"
        root.mkdir()
        (root / "settings.json").write_text("[]")
        (root / "settings.local.json").write_text(json.dumps({"permissions": [], "hooks": {"PreToolUse": [1, {"hooks": "x"}]},
                                                              "env": ["A"]}))
        out = self.scan()["claude"][0]
        self.assertEqual(out["settings.json"], {"unreadable": True})
        self.assertEqual(out["settings.local.json"]["deny_count"], 0)
        self.assertEqual(out["settings.local.json"]["hook_entries"], 0)
        doc = PJ.prejudge({}, self.scan(), PRACTICES)  # prejudge skips the unreadable file
        self.assertEqual(len(doc["practices"]), len(PRACTICES))

    def test_command_mentions_and_must_rules(self):
        f = self.tmp / "AGENTS.md"
        f.write_text("Write a test for every change. Keep lint warnings low.\n")
        info = CS.instruction_file(str(f))
        self.assertEqual((info["mentions_test"], info["mentions_lint"], info["must_rules"]), (False, False, 0))
        f.write_text("Run `pnpm test` and `ruff check .` before you finish.\nNever push to main.\n## Compact instructions\n")
        info = CS.instruction_file(str(f))
        self.assertEqual((info["mentions_test"], info["mentions_lint"], info["must_rules"]), (True, True, 1))
        self.assertTrue(info["compact_instructions"])

    def test_dated_signals_are_positions_without_text(self):
        got = CS.dated_signals("CRITICAL: You MUST run it.\nThis is important and must stay.\n"
                               "If in doubt, use the search tool.\n```\nThink step by step\n```\n"
                               "不要偷懒，反复检查。\n每 3 次工具调用汇报一次\nRun `pnpm test`.\n")
        self.assertEqual(got, {"emphasis": {"lines": 1, "at": [1]}, "tool_push": {"lines": 1, "at": [3]},
                               "effort_booster": {"lines": 1, "at": [7]}, "self_check": {"lines": 1, "at": [7]},
                               "update_cadence": {"lines": 1, "at": [8]}})
        nested = "````md\n```\nBe thorough\n```\n````\nBe thorough\n"
        self.assertEqual(CS.dated_signals(nested), {"effort_booster": {"lines": 1, "at": [6]}})
        self.assertEqual(CS.dated_signals("claude-opus-5-6, gpt-5.6 and gpt-6 stay\n"), {})
        self.assertEqual(set(CS.dated_signals("Written for claude-3.5 and gpt-4o\n")), {"retired_model"})

    def test_skill_signals_dedupe_links_and_reach_the_judge(self):
        real = self.tmp / "hub" / "loud"
        real.mkdir(parents=True)
        (real / "SKILL.md").write_text("ALWAYS do this.\nBe thorough.\n")
        (self.tmp / "view").mkdir()
        (self.tmp / "view" / "loud").symlink_to(real)
        got = CS.skill_signals([str(self.tmp / "hub"), str(self.tmp / "view")])
        self.assertEqual(got, {"skills": 1, "with_signals": 1, "top": [
            {"skill": "loud", "hits": 2, "signals": {"emphasis": {"lines": 1, "at": [1]},
                                                 "effort_booster": {"lines": 1, "at": [2]}}}]})
        f = self.tmp / "AGENTS.md"
        f.write_text("NEVER push.\n")
        doc = PJ.prejudge({}, {"global_instructions": [CS.instruction_file(str(f))], "skill_signals": got}, PRACTICES)
        extra = json.loads(PJ.render(doc))["unscored"]["dated_instructions"]
        self.assertEqual((extra["files_with_signals"], extra["top_skills"]), (1, ["loud"]))
        self.assertEqual(len(doc["practices"]), len(PRACTICES))  # never a scored practice
        sub = {"path": "~/r/pkg/AGENTS.md", "subdir": True, "bytes": "unknown",
               "dated_signals": {"emphasis": {"lines": 1, "at": [3]}}}
        bad = PJ.dated_candidates({"skill_signals": {"top": "x"}, "repo_instructions": [sub, "x"]})
        self.assertEqual((bad["files"], bad["files_with_signals"], bad["top_skills"]), (1, 1, []))

    def test_enforcing_hooks_and_project_settings(self):
        deny = "echo '{\"hookSpecificOutput\":{\"permissionDecision\":\"deny\"}}'"
        hooks = {"SessionStart": [{"hooks": [{}, {"type": "command", "command": deny}]}], "Notification": [{"hooks": [{}]}],
                 "PreToolUse": [{"hooks": [{"type": "command", "command": deny}]}],
                 "Stop": [{"hooks": [{"type": "command", "command": "test -f x || exit 2"}]}]}
        repo = self.tmp / "repo"
        (repo / ".claude").mkdir(parents=True)
        (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": hooks}))
        out = self.scan([repo])
        proj = out["claude_projects"][0]["settings.json"]
        self.assertEqual((proj["hook_entries"], proj["enforcing_hook_entries"]), (5, 2))
        self.assertEqual(out["claude_projects"][0]["root"], "~/repo/.claude")

    def test_deny_coverage_needs_path_rules(self):
        cov = CS.deny_coverage(["Bash(echo secret)", "Bash(cat .env)", "Read(**/secrets/**)", "Read(~/.aws/**)"])
        self.assertTrue(cov["key_files"])
        self.assertTrue(cov["aws"])
        self.assertFalse(cov["env_files"])  # a Bash rule mentioning .env does not protect the file
        self.assertFalse(CS.deny_coverage(["Bash(grep -r secret .)"])["key_files"])

    def test_codex_instruction_chain_bytes(self):
        codex = self.tmp / ".codex"
        codex.mkdir()
        (codex / "AGENTS.md").write_text("g" * 1000)
        repo = self.tmp / "work" / "repo"
        sub = repo / "pkg"
        sub.mkdir(parents=True)
        (repo / ".git").mkdir()
        (repo / "AGENTS.md").write_text("r" * 300)
        (repo / "AGENTS.override.md").write_text("o" * 200)  # wins over AGENTS.md in the same directory
        (sub / "AGENTS.md").write_text("s" * 50)
        out = self.scan([sub])
        # Repository files only: the global file does not count toward project_doc_max_bytes.
        self.assertEqual(out["codex"][0]["instruction_chain_bytes_max"], 250)
        self.assertEqual(out["codex"][0]["global_instructions_bytes"], 1000)
        self.assertEqual(out["codex"][0]["instruction_chain_repo"], "~/work/repo/pkg")

    def test_schedulers_count_headless_jobs(self):
        agents = self.tmp / "Library" / "LaunchAgents"
        agents.mkdir(parents=True)
        script = self.tmp / "nightly.sh"
        script.write_text("#!/bin/sh\nclaude -p 'triage' --max-turns 5\n")
        with open(agents / "a.plist", "wb") as f:
            plistlib.dump({"Label": "a", "ProgramArguments": ["/bin/sh", str(script)]}, f)
        with open(agents / "b.plist", "wb") as f:
            plistlib.dump({"Label": "b", "ProgramArguments": ["/usr/bin/true"]}, f)
        repo = self.tmp / "repo"
        (repo / ".github" / "workflows").mkdir(parents=True)
        (repo / ".github" / "workflows" / "ai.yml").write_text("steps:\n  - run: codex exec 'review'\n")
        self.assertEqual(self.scan([repo])["schedulers"], {"launchd": 1, "cron": 0, "ci": 1, "with_limits": 1, "own": 0})
        # A scheduled run of this skill itself is not the user's automation.
        with open(agents / "c.plist", "wb") as f:
            plistlib.dump({"Label": "c", "ProgramArguments": ["claude", "-p", "/agent-practice-audit"]}, f)
        (repo / ".github" / "workflows" / "audit.yml").write_text("steps:\n  - run: python3 scripts/run_audit.py\n")
        self.assertEqual(self.scan([repo])["schedulers"], {"launchd": 1, "cron": 0, "ci": 1, "with_limits": 1, "own": 2})


# ---------------------------------------------------------------- E: privacy

SECRET_PROMPT = ("UNIQUEPROMPT 不对 use tok" "en=abcd1234efgh5678 and Bearer abcdefghijklmnop sk-live1234567890 "
                 "postgres://demo:shortpass@localhost/db")


class E_Privacy(TmpCase):
    def test_rows_and_summary_hold_no_prompt_text(self):
        r = EX.claude(write_jsonl(self.tmp / "a.jsonl", claude_session(prompt=SECRET_PROMPT)))
        row = json.dumps(r, default=dict, ensure_ascii=False)
        for text in ("UNIQUEPROMPT", "abcd1234efgh5678", "abcdefghijklmnop", "sk-live", "shortpass", "postgres"):
            self.assertNotIn(text, row)
        self.assertNotIn("first", r)
        self.assertEqual((r["shape"], r["corrections"]), (EX.prompt_shape(SECRET_PROMPT), 1))
        s = json.dumps(AG.aggregate([json.loads(row)]), ensure_ascii=False)
        self.assertNotIn("UNIQUEPROMPT", s)
        self.assertNotIn("corr_examples", s)
        self.assertEqual(AG.aggregate([json.loads(row)])["hosts"]["claude"]["correction_categories"], {"other": 1})

    def test_correction_buckets(self):
        r = EX.new_row("claude", "/x")
        for p in ("你没跑测试", "不是我要的", "重来", "撤回这个改动", "你又错了", "不对"):
            EX.add_prompt(r, p)
        self.assertEqual(dict(r["corr_cats"]), {"not_verified": 1, "misunderstood": 1, "redo": 1, "revert": 1,
                                                "broke_or_forgot": 1, "other": 1})

    def test_config_paths_outside_home(self):
        with mock.patch.object(CS, "HOME", "/home/u"):
            self.assertEqual(CS.tilde("/opt/work/app/AGENTS.md"), "(outside ~)/AGENTS.md")
            self.assertEqual(CS.tilde("/home/u/app/AGENTS.md"), "~/app/AGENTS.md")
            self.assertEqual(CS.tilde("/home/user2/AGENTS.md"), "(outside ~)/AGENTS.md")

    def test_prejudge_notes_never_point_at_prompt_text(self):
        doc = PJ.prejudge({"hosts": {"claude": {"sessions": 50}}}, {}, PRACTICES)
        notes = " ".join(str(p.get("note") or "") + str((p.get("draft") or {}).get("reason")) for p in doc["practices"])
        for word in ("sessions.jsonl", "first prompt", "corr_examples", "excerpt"):
            self.assertNotIn(word, notes)


# ---------------------------------------------------------------- F: applicability inputs

class F_Applicability(TmpCase):
    def row(self, i, cwd="/w/app", start="2026-10-01T10:00:00Z", end="2026-10-01T11:00:00Z", tools=(), prompt=None):
        r = EX.claude(write_jsonl(self.tmp / f"{i}.jsonl", claude_session(
            prompt=prompt or f"task number {i} with enough words", tools=tools, cwd=cwd, start=start, end=end)))
        return json.loads(json.dumps(r, default=dict))

    def test_parallel_sessions_and_worktrees(self):
        e = (("Edit", {"file_path": "/w/app/a.py"}),)  # only sessions that edit files can collide
        rows = [self.row(1, tools=e), self.row(2, cwd="/w/app/.claude/worktrees/b", start="2026-10-01T10:30:00Z", tools=e),
                self.row(3, start="2026-10-02T10:00:00Z", end="2026-10-02T10:10:00Z", tools=e),  # later, alone
                self.row(4, cwd="/w/other", start="2026-10-01T10:10:00Z", tools=e),  # same time, other repo
                self.row(5, start="2026-09-01T00:00:00Z", end="2026-10-03T00:00:00Z", tools=e)]  # resumed for days
        p = AG.aggregate(rows)["parallel"]
        self.assertEqual((p["sessions"], p["with_worktree"], p["repos"]), (2, 1, 1))
        self.assertEqual(p["isolated"], 2)  # the main-checkout partner of a worktree session is isolated too

    def test_repeated_shapes_exclude_own_verifier(self):
        head = [self.row(i, prompt=f"Nightly triage of issue #{i} in repo") for i in range(3)]
        own = [self.row(10 + i, prompt=CO.render_prompt([{"id": f"c{i}", "title": "T"}], f"page {i}"))
               for i in range(3)]
        for r in head + own:
            r["kind"] = "headless"
        s = AG.aggregate(head + own)["headless"]
        self.assertEqual((s["self_audit"], s["repeated"]), (3, {"shapes": 1, "sessions": 3}))

    def test_human_repeated_skips_program_written_openings(self):
        typed = [self.row(i, prompt=f"Look at this screenshot and find the bug, case {i}") for i in range(3)]
        orca = [self.row(10 + i, prompt=f"Please carry out this task from my Orca coordinator by following the brief {i}")
                for i in range(3)]
        hand = [self.row(20 + i, prompt=f"This task was handed over by sideby. Read ~/s/handoffs/h{i}/1.md first")
                for i in range(3)]
        self.assertEqual(AG.aggregate(typed + orca + hand)["human_repeated"], {"shapes": 1, "sessions": 3})

    def test_codex_fork_keeps_its_own_session_meta(self):
        rows = [{"type": "session_meta", "timestamp": "2026-10-02T09:00:00Z",
                 "payload": {"id": "child", "originator": "codex-tui", "thread_source": "subagent",
                             "parent_thread_id": "parent"}},
                {"type": "session_meta", "timestamp": "2026-10-02T08:00:00Z",
                 "payload": {"id": "parent", "originator": "codex-tui", "thread_source": "user"}},
                {"type": "event_msg", "payload": {"type": "user_message", "message": "go"}}]
        r = EX.codex(write_jsonl(self.tmp / "fork.jsonl", rows))
        self.assertEqual((r["kind"], r["sid"], r.get("parent")), ("subagent", "child", "parent"))

    def test_wide_and_complex_cohorts(self):
        reads = tuple(("Read", {"file_path": f"/w/app/f{i}.py"}) for i in range(30))
        edits = tuple(("Edit", {"file_path": f"/w/app/e{i}.py"}) for i in range(5))
        co = AG.aggregate([self.row(1, tools=reads), self.row(2, tools=edits + (("Agent", {}),)),
                           self.row(3)])["hosts"]["claude"]["cohorts"]
        self.assertEqual(co["wide"], {"n": 1, "subagent": 0})
        self.assertEqual(co["complex"]["n"], 1)


# ---------------------------------------------------------------- G: thresholds live in practices.json

class G_Rules(unittest.TestCase):
    def test_every_practice_has_rule_text_and_params(self):
        for p in PRACTICES:
            rule = p.get("rule")
            self.assertIsInstance(rule, dict, p["id"])
            self.assertTrue(rule.get("text"), p["id"])
            self.assertIsInstance(rule.get("params"), dict, p["id"])
            for k, v in rule["params"].items():
                self.assertIsInstance(v, (int, float), (p["id"], k))
                self.assertIn(str(v), rule["text"], (p["id"], k))  # the text states every number

    def test_no_thresholds_in_code(self):
        self.assertFalse(hasattr(AG, "RULE_DEFAULTS"))
        self.assertEqual(AG.load_rules(), {p["id"]: p["rule"]["params"] for p in PRACTICES})
        # Without params a cohort is left out instead of being computed from a code default.
        s = AG.aggregate([dict(EX.finish(dict(EX.new_row("claude", "/x"), prompts=1, prompt_chars=1)))], rules={})
        self.assertEqual((s["hosts"]["claude"]["cohorts"], s["parallel"], s["human_repeated"]), ({}, None, None))

    def test_prejudge_reads_params_from_practices(self):
        s = {"kinds": {"claude/human": 100}, "hosts": {"claude": {"sessions": 100, "coding_sessions": 50,
                                                                   "pct_coding_with_check": 60.0}}}
        item = next(p for p in PJ.prejudge(s, {}, PRACTICES)["practices"] if p["id"] == "verify-runnable-checks")
        self.assertEqual(item["draft"]["status"], "ok")
        strict = json.loads(json.dumps(PRACTICES))
        verify = next(p for p in strict if p["id"] == "verify-runnable-checks")
        verify["rule"]["params"]["ok_pct"] = 90
        item = next(p for p in PJ.prejudge(s, {}, strict)["practices"] if p["id"] == "verify-runnable-checks")
        self.assertEqual(item["draft"]["status"], "part")
        del verify["rule"]
        item = next(p for p in PJ.prejudge(s, {}, strict)["practices"] if p["id"] == "verify-runnable-checks")
        self.assertIsNone(item["draft"])
        self.assertIn("missing in practices.json", item["note"])


# ---------------------------------------------------------------- H: judge-input shape

class H_JudgeInput(unittest.TestCase):
    def test_every_item_keeps_detect_and_rule(self):
        s = {"kinds": {"claude/human": 100}, "hosts": {"claude": {"sessions": 100}}}
        doc = PJ.prejudge(s, {}, PRACTICES, 60)
        for p in doc["practices"]:
            self.assertTrue(p.get("detect"), p["id"])
            self.assertTrue(p.get("rule"), p["id"])
        self.assertTrue(any(p["draft"] for p in doc["practices"]))
        self.assertLess(len(PJ.render(doc).encode("utf-8")), 15 * 1024)


# ---------------------------------------------------------------- round 3 re-review items

def summary_with(hosts: dict, **extra) -> dict:
    s = {"kinds": {f"{h}/human": v["sessions"] for h, v in hosts.items()}, "hosts": hosts}
    s.update(extra)
    return s


def status_of(doc: dict, pid: str):
    d = next(p for p in doc["practices"] if p["id"] == pid)["draft"]
    return d and d["status"]


class Round3(TmpCase):
    def test_01_own_runs_are_marked(self):
        prompt = CO.render_prompt([{"id": "x", "title": "T"}], "page text")
        self.assertTrue(EX.SELF_MARKER and prompt.lstrip().startswith(EX.SELF_MARKER))
        r = EX.claude(write_jsonl(self.tmp / "v.jsonl", claude_session(prompt=prompt, entry="sdk-cli")))
        self.assertTrue(r.get("self_audit"))
        r = EX.claude(write_jsonl(self.tmp / "a.jsonl", claude_session(
            prompt="nightly job", entry="sdk-cli", tools=(("Bash", {"command": "python3 scripts/run_audit.py --days 7"}),))))
        self.assertTrue(r.get("self_audit"))

    def test_03_worktree_list_earns_nothing_and_folds_agree(self):
        self.assertNotIn("bash:worktree", tags(("Bash", {"command": "git worktree list"})))
        self.assertEqual(tags(("Bash", {"command": "git worktree add ../x -b x"}))["bash:worktree"], 1)
        home = os.path.expanduser("~")
        for cwd, root in ((f"{home}/.codex/worktrees/ab12/app", f"{home}/.codex/worktrees/*/app"),
                          ("/w/app/worktrees/feat", "/w/app"), ("/w/app/.claude/worktrees/x/pkg", "/w/app")):
            r = EX.claude(write_jsonl(self.tmp / "w.jsonl", claude_session(cwd=cwd)))
            self.assertEqual(r["tools"]["bash:worktree"], 1, cwd)
            self.assertEqual(r["repo"], EX.tilde(root), cwd)
            self.assertNotIn("/w/", json.dumps(r, default=dict))

    def test_04_unknown_codex_originator(self):
        rows = [{"type": "session_meta", "payload": {"originator": "something_new"}},
                {"type": "event_msg", "payload": {"type": "user_message", "message": "go"}}]
        self.assertEqual(EX.codex(write_jsonl(self.tmp / "c.jsonl", rows))["kind"], "unknown")

    def test_05_clear_successor_session(self):
        tools = tuple(("Read", {"file_path": f"/w/f{i}"}) for i in range(201))
        long_ = EX.claude(write_jsonl(self.tmp / "l.jsonl", claude_session(tools=tools, end="2026-10-01T11:00:00Z")))
        succ = claude_session(prompt="next task", start="2026-10-01T11:02:00Z", end="2026-10-01T11:30:00Z")
        succ.insert(0, claude_entry("user", "2026-10-01T11:01:00Z", message={"content": "<command-name>/clear</command-name>"}))
        s = EX.claude(write_jsonl(self.tmp / "s.jsonl", succ))
        self.assertEqual(s["started_by"], "clear")
        co = AG.aggregate([json.loads(json.dumps(r, default=dict)) for r in (long_, s)])["hosts"]["claude"]["cohorts"]
        self.assertEqual((co["long"]["n"], co["long"]["cleared"]), (1, 1))
        alone = AG.aggregate([json.loads(json.dumps(long_, default=dict))])["hosts"]["claude"]["cohorts"]["long"]
        self.assertEqual(alone["cleared"], 0)

    def test_06_subagent_reads_count_toward_wide_cohort(self):
        parent = EX.claude(write_jsonl(self.tmp / "p" / "sess1.jsonl", claude_session(tools=(("Agent", {}),))))
        side = claude_session(tools=tuple(("Read", {"file_path": f"/w/f{i}"}) for i in range(30)))
        child = EX.claude(write_jsonl(self.tmp / "p" / "sess1" / "subagents" / "agent-1.jsonl", side))
        self.assertEqual((child["kind"], child["parent"], parent["sid"]), ("subagent", "sess1", "sess1"))
        co = AG.aggregate([json.loads(json.dumps(r, default=dict)) for r in (parent, child)])["hosts"]["claude"]
        self.assertEqual(co["cohorts"]["wide"], {"n": 1, "subagent": 1})

    def test_08_must_rules_and_compact_focus(self):
        f = self.tmp / "AGENTS.md"
        f.write_text("Don't add comments.\nDo not rename files.\n不要写长句。\nNever commit .env files.\n")
        info = CS.instruction_file(str(f))
        self.assertEqual(info["must_rules"], 1)
        self.assertEqual(set(info["must_topics"]), {"secrets", "git_push"})

        def compact(cmds, focus, pct_long=60.0):
            h = {"sessions": 100, "long_sessions": 20, "pct_compaction_long": pct_long, "compact_cmds": cmds,
                 "compact_focus": focus}
            return status_of(PJ.prejudge(summary_with({"claude": h}), {}, PRACTICES), "ctx-compact-focus")
        # Judged on hand-typed /compact focus; auto-compaction share alone is never a verdict.
        self.assertEqual((compact(4, 2), compact(4, 1), compact(3, 0), compact(2, 0), compact(0, 0)),
                         ("ok", "part", "no", "na", "na"))

    def test_09_sandbox_setting_is_reported_not_applied_to_past_sessions(self):
        h = {"sessions": 20, "modes_sessions": [["bypassPermissions", 20]], "full_access_sessions": 20}
        plain = {"claude": [{"root": "~/.claude", "settings.json": {"hook_entries": 0, "deny_count": 0}}]}
        boxed = {"claude": [{"root": "~/.claude", "settings.json": {"sandbox_enabled": True}}]}
        doc = PJ.prejudge(summary_with({"claude": h}), plain, PRACTICES)
        self.assertEqual(status_of(doc, "safe-low-risk-preset"), "no")
        reason = next(p for p in doc["practices"] if p["id"] == "safe-low-risk-preset")["draft"]["reason"]
        self.assertIn("trusted repos and isolated machines are not logged", reason)
        doc = PJ.prejudge(summary_with({"claude": h}), boxed, PRACTICES)
        self.assertEqual(status_of(doc, "safe-low-risk-preset"), "no")
        reason = next(p for p in doc["practices"] if p["id"] == "safe-low-risk-preset")["draft"]["reason"]
        self.assertIn("now enabled (not applied to past sessions)", reason)
        r = self.tmp / ".claude"
        r.mkdir()
        (r / "settings.json").write_text(json.dumps({"sandbox": {"enabled": True}}))
        self.assertTrue(CS.claude_settings(str(r))["settings.json"]["sandbox_enabled"])

    def test_10_shared_definitions(self):
        self.assertIs(EX.EDIT_TOOLS, AG.EDIT_TOOLS)
        self.assertIs(AG.tilde, PJ.tilde)

    def test_11_fix_kind(self):
        for p in PRACTICES:
            self.assertIn(p.get("fix_kind"), ("config", "habit"), p["id"])

    def test_12_lead_is_two_sentences(self):
        text = (HERE.parent / "references" / "audit-files.md").read_text(encoding="utf-8")
        self.assertIn('"lead": "Two sentences', text)
        self.assertNotIn("Two or three sentences", text)

    def test_13_num_keeps_fractions(self):
        self.assertEqual((PJ.num("10.9"), PJ.num(3.0), PJ.num("x")), (10.9, 3, 0))

    def test_14_and_16_planning_applicability(self):
        def co(n, plan=0, sub=0, interview=0, logged=True):
            return {"sessions": 100, "cohorts": {"complex": {"n": n, "plan": plan, "plan_or_sub": sub,
                                                             "interview": interview, "plan_logged": logged}}}
        doc = PJ.prejudge(summary_with({"claude": co(30)}), {}, PRACTICES)
        self.assertEqual(status_of(doc, "plan-interview"), "na")  # no interviews: no evidence either way
        self.assertEqual(status_of(doc, "plan-mode-first"), "no")  # Claude logs plan mode
        doc = PJ.prejudge(summary_with({"codex": co(30, logged=False)}), {}, PRACTICES)
        self.assertEqual(status_of(doc, "plan-mode-first"), "na")  # Codex does not log plan mode
        doc = PJ.prejudge(summary_with({"codex": co(30, sub=5, logged=False)}), {}, PRACTICES)
        self.assertEqual(status_of(doc, "plan-mode-first"), "part")

    def test_15_image_generation_is_not_a_screenshot(self):
        self.assertNotIn("bash:screenshot", tags(("image_gen", {"mode": "image", "prompt": "a cat"})))
        self.assertEqual(tags(("mcp__kimi-cu__get_app_state", {"mode": "image"}))["bash:screenshot"], 1)

    def test_17_one_path_reducer(self):
        from audit_common import tilde
        self.assertEqual(tilde("/Use" "rs/youX/app", "/Use" "rs/you"), "(outside ~)/app")
        self.assertEqual(tilde("/Use" "rs/you/app", "/Use" "rs/you"), "~/app")
        long_ = EX.finish(dict(EX.new_row("claude", "/opt/logs/s.jsonl"), prompts=1, prompt_chars=1, cwd="/opt/app"))
        long_["tools"]["Read"] = 300
        s = json.dumps(AG.aggregate([long_]))
        self.assertNotIn("/opt/", s)


class Round4(TmpCase):
    def test_01_error_rows_hold_no_log_text(self):
        d = self.tmp / ".grok" / "sessions" / "p" / "1"
        write_jsonl(d / "chat_history.jsonl", [{"type": "user", "content": "<user_query>x</user_query>"}])
        (d / "signals.json").write_text(json.dumps({"compactionCount": "LEAKED-VALUE-123"}))
        r = EX.work(("grok", str(d / "chat_history.jsonl")))
        self.assertEqual(r["error"], "parse-ValueError")
        self.assertNotIn("LEAKED", json.dumps(r))
        self.assertEqual(EX.work(("claude", str(self.tmp / "missing.jsonl")))["error"], "unreadable")

    def test_02_code_cell_calls_are_normalised(self):
        cell = ('await tools.read_file({path: "/w/a.py"}); await tools.exec_command({cmd: "rg foo"});\n'
                'await tools.mcp__browser__take_screenshot({}); await tools.exec_command({cmd: "pnpm test"});')
        r = EX.new_row("codex", "/x")
        EX.codex_code_cell(r, cell)
        self.assertEqual((r["explore"], r["tools"]["bash:screenshot"], r["tools"]["bash:test"]), (2, 1, 1))

    def test_03_same_name_repos_stay_apart(self):
        rows = [EX.claude(write_jsonl(self.tmp / f"{i}.jsonl", claude_session(cwd=c)))
                for i, c in enumerate(("/one/app", "/two/app"))]
        p = AG.aggregate([json.loads(json.dumps(r, default=dict)) for r in rows])["parallel"]
        self.assertEqual(p["sessions"], 0)  # same time, same name, different repositories
        repo = self.tmp / "main"
        (repo / ".git" / "worktrees" / "wt").mkdir(parents=True)
        wt = self.tmp / ".codex" / "worktrees" / "ab12" / "main"
        wt.mkdir(parents=True)
        (wt / ".git").write_text(f"gitdir: {repo}/.git/worktrees/wt\n")
        from audit_common import repo_identity
        self.assertEqual(repo_identity(str(wt)), str(repo))  # linked worktree resolved to its main checkout

    def test_04_clear_successor_must_start_after(self):
        tools = tuple(("Read", {"file_path": f"/w/f{i}"}) for i in range(201))
        long_ = EX.claude(write_jsonl(self.tmp / "l.jsonl", claude_session(tools=tools, end="2026-10-01T11:00:00Z")))
        before = claude_session(prompt="x", start="2026-10-01T10:55:00Z", end="2026-10-01T10:58:00Z")
        before.insert(0, claude_entry("user", "2026-10-01T10:55:00Z", message={"content": "<command-name>/clear</command-name>"}))
        s = EX.claude(write_jsonl(self.tmp / "b.jsonl", before))
        co = AG.aggregate([json.loads(json.dumps(r, default=dict)) for r in (long_, s)])["hosts"]["claude"]["cohorts"]
        self.assertEqual(co["long"]["cleared"], 0)  # started before the long session ended

    def test_07_substitutes_can_reach_ok_on_hosts_without_plan_mode(self):
        h = {"sessions": 100, "cohorts": {"complex": {"n": 40, "plan": 0, "plan_or_sub": 12, "interview": 0,
                                                      "plan_logged": False}}}
        self.assertEqual(status_of(PJ.prejudge(summary_with({"grok": h}), {}, PRACTICES), "plan-mode-first"), "ok")

    def test_10_outer_limit_flag_survives_script_follow(self):
        script = self.tmp / "job.sh"
        script.write_text("claude -p 'triage'\n")
        hit, lim, own = CS.headless_hits(f"{script} --max-turns 5")
        self.assertEqual((hit, lim, own), (True, True, False))

    def test_11_inactive_roots_and_other_skills(self):
        cfg = {"claude": [{"root": "~/.claude", "settings.json": {"deny_count": 0, "deny_coverage": {}}},
                          {"root": "~/.claude-old", "settings.json": {"deny_count": 50, "hook_entries": 50,
                                                                      "enforcing_hook_entries": 50}}],
               "other_skills": {"codex": 4, "agents": 3}}
        h = {"sessions": 100, "accounts": [[".claude", 100]], "concepts_pct": {"skill": 30.0}}
        doc = PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES)
        item = next(p for p in doc["practices"] if p["id"] == "safe-small-enforced-set")
        self.assertEqual((item["draft"]["status"], item["metrics"]["inactive_roots"]), ("ok", 1))
        skills = next(p for p in doc["practices"] if p["id"] == "doc-skills-on-demand")
        self.assertEqual((skills["draft"]["status"], skills["metrics"]["skills"]["codex"]), ("ok", 4))
        codex = self.tmp / ".codex"
        (codex / "skills" / "s").mkdir(parents=True)
        (codex / "skills" / "s" / "SKILL.md").write_text("x")
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            self.assertEqual(CS.scan([], crontab=False)["other_skills"], {"codex": 1, "agents": 0})

    def test_12_no_stale_text(self):
        self.assertNotIn("RULE_DEFAULTS", PJ.__doc__)
        self.assertNotIn("prompt excerpts", (HERE / "safe_output.py").read_text(encoding="utf-8")[:400])

    def test_13_skill_use_needs_the_rate_bar(self):
        cfg = {"claude": [{"root": "~/.claude", "settings.json": {}, "skills": {"count": 20}}]}
        low = {"sessions": 100, "concepts_pct": {"skill": 2.0}}
        # Usage rate is context only: skills plus short CLAUDE.md files is ok, a long CLAUDE.md is part.
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": low}), cfg, PRACTICES), "doc-skills-on-demand"), "ok")
        cfg["repo_instructions"] = [{"path": "~/repo/CLAUDE.md", "lines": 260}]
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": low}), cfg, PRACTICES), "doc-skills-on-demand"), "part")
        cfg = {"repo_instructions": [{"path": "~/repo/AGENTS.md", "lines": 260}]}
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": low}), cfg, PRACTICES), "doc-skills-on-demand"), "na")
        wide = {"sessions": 100, "cohorts": {"wide": {"n": 40, "subagent": 1}}}
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": wide}), {}, PRACTICES), "ctx-subagent-offload"), "part")

    def test_14_all_low_sample_gives_no_verdict(self):
        h = {"sessions": 5, "full_access_sessions": 5, "modes_sessions": [["bypassPermissions", 5]],
             "coding_sessions": 5, "pct_coding_with_check": 0.0}
        doc = PJ.prejudge(summary_with({"claude": h}, parallel={"sessions": 30, "with_worktree": 0}), {}, PRACTICES)
        for pid in ("safe-low-risk-preset", "auto-worktrees", "verify-runnable-checks"):
            self.assertIn(status_of(doc, pid), (None, "na"), pid)
        few = {"sessions": 50, "coding_sessions": 4, "pct_coding_with_check": 0.0}
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": few}), {}, PRACTICES), "verify-runnable-checks"), "na")

    def test_15_deny_secrets_grades_every_active_setup(self):
        cov_none = {"deny_count": 0, "deny_coverage": {}}
        cov_full = {"deny_count": 2, "deny_coverage": {"env_files": True, "ssh": True}}
        cfg = {"claude": [{"root": "~/.claude", "settings.json": cov_full},
                          {"root": "~/.claude" "-2", "settings.json": cov_none}]}
        h = {"sessions": 100, "accounts": [[".claude", 60], [".claude-2", 40]], "bypass_by_account": {".claude": 30}}
        # Deny rules hold in every mode: the worst active setup decides, whichever ran bypass/auto.
        doc = PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES)
        self.assertEqual(status_of(doc, "safe-deny-secrets"), "no")
        setups = next(p for p in doc["practices"] if p["id"] == "safe-deny-secrets")["metrics"]["setups"]
        self.assertEqual(sorted(s["bypass_sessions"] for s in setups), [0, 30])  # reported, not used to pick
        h["accounts"] = [[".claude", 100]]
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES), "safe-deny-secrets"), "ok")

    def test_16_session_rows_reduce_outside_paths(self):
        r = EX.claude(write_jsonl(self.tmp / "s.jsonl", claude_session(cwd="/opt/secret-project/app")))
        row = json.dumps(r, default=dict)
        self.assertNotIn("/opt/", row)
        self.assertEqual((r["cwd"], r["repo"]), ("(outside ~)/app", "(outside ~)/app"))
        self.assertTrue(r["path"].startswith("(outside ~)/") or r["path"].startswith("~/"))


# ---------------------------------------------------------------- round 5: false positives from the 2026-11-01 run

def long_tools(n=201):
    return tuple(("Read", {"file_path": f"/w/f{i}"}) for i in range(n))


def plain(r: dict) -> dict:
    return json.loads(json.dumps(r, default=dict))


class Round5(TmpCase):
    # 1. Claude session end ignores late system lines.
    def test_01_claude_end_ignores_system_lines(self):
        rows = claude_session(start="2026-10-05T01:00:00Z", end="2026-10-05T05:35:57Z")
        rows.append(claude_entry("system", "2026-10-05T05:39:01Z", subtype="away_summary", content="recap"))
        rows.append(claude_entry("system", "2026-10-07T19:59:55Z", subtype="informational",
                                 content="Remote Control disconnected"))
        r = EX.claude(write_jsonl(self.tmp / "s.jsonl", rows))
        self.assertEqual((r["start"], r["end"]), ("2026-10-05T01:00:00Z", "2026-10-05T05:35:57Z"))
        # A compact boundary still counts, it just does not move the end.
        rows.insert(1, claude_entry("system", "2026-10-05T02:00:00Z", subtype="compact_boundary"))
        self.assertEqual(EX.claude(write_jsonl(self.tmp / "c.jsonl", rows))["compactions"], 1)
        # A transcript with system lines only keeps their times instead of none.
        only = [claude_entry("system", "2026-10-06T10:00:00Z", subtype="informational", content="x")]
        self.assertEqual(EX.claude(write_jsonl(self.tmp / "o.jsonl", only))["end"], "2026-10-06T10:00:00Z")

    # 2. Cleared = any new human session in the same directory within the gap, any account or host.
    def cleared(self, *succ_rows) -> int:
        long_ = EX.claude(write_jsonl(self.tmp / ".claude-001" / "l.jsonl",
                                      claude_session(tools=long_tools(), end="2026-10-01T11:00:00Z")))
        co = AG.aggregate([plain(long_)] + [plain(r) for r in succ_rows])["hosts"]["claude"]["cohorts"]["long"]
        return co["cleared"]

    def succ(self, name, prompt="next task", start="2026-10-01T11:02:00Z", cwd="/w/app", entry="cli"):
        return EX.claude(write_jsonl(self.tmp / name, claude_session(prompt=prompt, start=start, cwd=cwd, entry=entry,
                                                                    end="2026-10-01T11:40:00Z")))

    def test_02_new_human_session_clears(self):
        self.assertEqual(self.cleared(self.succ(".claude-002/s.jsonl")), 1)  # another account, no /clear
        self.assertEqual(self.cleared(self.succ(".claude-001/s.jsonl")), 1)  # same account, new window
        brief = "Continue from ~/.local/state/sideby/handoffs/mvwm9xb8-049e053c/brief.md"
        ho = self.succ(".claude-003/h.jsonl", prompt=brief, start="2026-10-01T10:59:20Z")
        self.assertTrue(ho.get("handoff"))
        self.assertEqual(self.cleared(ho), 1)  # a handoff may start just before the old session's last reply
        self.assertEqual(self.cleared(self.succ(".claude-002/x.jsonl", start="2026-10-01T10:59:20Z")), 0)
        self.assertEqual(self.cleared(self.succ(".claude-002/f.jsonl", start="2026-10-01T11:11:00Z")), 0)  # > 10 min
        self.assertEqual(self.cleared(self.succ(".claude-002/d.jsonl", cwd="/w/other")), 0)  # other directory
        self.assertEqual(self.cleared(self.succ(".claude-002/k.jsonl", entry="sdk-cli")), 0)  # headless is not fresh
        # Grok logs no /new: a new Grok session in the same directory clears too.
        g = dict(EX.finish(dict(EX.new_row("grok", "/g/1/chat_history.jsonl"), prompts=1, prompt_chars=5,
                                cwd="/w/app", start="2026-10-01T11:03:00Z", end="2026-10-01T11:30:00Z")))
        self.assertEqual(self.cleared(g), 1)

    # 3. Done-when keywords.
    def test_03_done_when_keywords(self):
        yes = ("修复之后要自己验证一下", "做完必须要真实验证", "改完要去验收", "修完再跑一次 doctor", "先把流程跑通",
               "并且需要测试通过", "改好后截图核对", "做完你自己验收", "要真实测试过", "fix it and verify the output",
               "验证通过后再跑 /ship")
        no = ("验证码收不到", "我要用身份验证器", "列出未验证项", "把状态改成待验证", "你真实验证了吗", "已验证与排障表",
              "先把功能做完吧，先做测试的", "截图呢", "我没写验证命令", "这个验证器有问题", "verify nothing here? no")
        for s in yes:
            self.assertTrue(EX.DONE_WHEN.search(s), s)
        for s in no:
            self.assertFalse(EX.DONE_WHEN.search(s), s)

    # 4. Parallel sessions: both edit, overlap >= 5 min, clones of one remote are isolated.
    def clone(self, name, url="git@git.example.com:org/app.git"):
        d = self.tmp / name
        (d / ".git").mkdir(parents=True)
        (d / ".git" / "config").write_text(f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {url}\n')
        return str(d)

    def par(self, *specs) -> dict:
        rows = []
        for i, (cwd, start, end, edits) in enumerate(specs):
            tools = (("Edit", {"file_path": f"{cwd}/a.py"}),) if edits else (("Read", {"file_path": "x"}),)
            rows.append(plain(EX.claude(write_jsonl(self.tmp / f"p{i}.jsonl", claude_session(
                prompt=f"task {i} with enough words here", tools=tools, cwd=cwd, start=start, end=end)))))
        return AG.aggregate(rows)["parallel"]

    def test_04_parallel_needs_edits_and_overlap(self):
        a = self.clone("app")
        p = self.par((a, "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (a, "2026-10-01T10:57:00Z", "2026-10-01T11:30:00Z", True))  # 3 min overlap
        self.assertEqual(p["sessions"], 0)
        p = self.par((a, "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (a, "2026-10-01T10:30:00Z", "2026-10-01T11:30:00Z", False))  # the other one only reads
        self.assertEqual(p["sessions"], 0)
        p = self.par((a, "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (a, "2026-10-01T10:30:00Z", "2026-10-01T11:30:00Z", True))
        self.assertEqual((p["sessions"], p["isolated"]), (2, 0))  # one checkout, no worktree

    def test_04_same_worktree_is_not_isolated(self):
        a = self.clone("app")
        wt1, wt2 = Path(a) / ".claude" / "worktrees" / "feat", Path(a) / ".claude" / "worktrees" / "fix"
        for w in (wt1, wt2):
            w.mkdir(parents=True)
            (w / ".git").write_text(f"gitdir: {a}/.git/worktrees/{w.name}\n")
        ids = {EX.claude(write_jsonl(self.tmp / f"{c}.jsonl", claude_session(cwd=str(c))))["checkout_id"]
               for c in (a, wt1, wt2)}
        self.assertEqual(len(ids), 3)  # each worktree checkout gets its own checkout_id
        # Two sessions editing in the same worktree: both carry the worktree tag, neither is isolated.
        p = self.par((str(wt1), "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (str(wt1), "2026-10-01T10:20:00Z", "2026-10-01T11:30:00Z", True))
        self.assertEqual((p["sessions"], p["with_worktree"], p["isolated"]), (2, 2, 0))
        # Different worktrees, or a worktree beside the main checkout, are isolated.
        p = self.par((str(wt1), "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (str(wt2), "2026-10-01T10:20:00Z", "2026-10-01T11:30:00Z", True),
                     (a, "2026-10-01T10:20:00Z", "2026-10-01T11:30:00Z", True))
        self.assertEqual((p["sessions"], p["isolated"], p["separate_clone"], p["isolated_worktree"]), (3, 3, 1, 2))

    def test_04_switched_into_worktree_counts_there(self):
        a = self.clone("app")
        wt = Path(a) / ".claude" / "worktrees" / "feat"
        wt.mkdir(parents=True)
        (wt / ".git").write_text(f"gitdir: {a}/.git/worktrees/feat\n")

        def session(i, tools, start="2026-10-01T10:00:00Z", end="2026-10-01T11:00:00Z"):
            return plain(EX.claude(write_jsonl(self.tmp / f"sw{i}.jsonl", claude_session(
                prompt=f"task {i} with enough words here", tools=tools, cwd=a, start=start, end=end))))
        main_edit = (("Edit", {"file_path": f"{a}/src/x.py"}),)
        entered = session(1, (("EnterWorktree", {"name": "feat"}), ("Edit", {"file_path": f"{wt}/src/a.py"}),
                              ("Write", {"file_path": "/tmp/scratch.txt"})))  # a file outside the project is ignored
        added_only = session(2, (("Bash", {"command": f"git worktree add {wt.parent / 'other'} -b other"}),) + main_edit)
        partner = session(3, main_edit, start="2026-10-01T10:20:00Z", end="2026-10-01T11:30:00Z")
        self.assertEqual(entered["edit_checkouts"], [EX.short_hash(str(wt))])
        self.assertEqual(added_only["edit_checkouts"], [entered["checkout_id"]])  # still the main checkout
        p = AG.aggregate([entered, partner])["parallel"]
        self.assertEqual((p["sessions"], p["isolated"]), (2, 2))  # the worktree session and its partner apart
        p = AG.aggregate([added_only, partner])["parallel"]
        self.assertEqual((p["sessions"], p["isolated"], p["with_worktree"]), (2, 0, 1))  # tag alone is not enough
        # A worktree removed from disk afterwards still maps to its own checkout, by path layout.
        from audit_common import file_checkout
        self.assertEqual(file_checkout(f"{a}/.worktrees/gone/src/b.py"), f"{a}/.worktrees/gone")
        # Branch names with a slash nest one level deeper; two of them are two checkouts, on disk or not.
        self.assertEqual(file_checkout(f"{a}/.worktrees/feat/one/src/b.py"), f"{a}/.worktrees/feat/one")
        self.assertEqual(EX.checkout_root(f"{a}/.worktrees/hotfix/two/src"), f"{a}/.worktrees/hotfix/two")
        live = Path(a) / ".worktrees" / "team" / "three"
        (live / "src").mkdir(parents=True)
        (live / ".git").write_text(f"gitdir: {a}/.git/worktrees/three\n")
        self.assertEqual(file_checkout(f"{live}/src/b.py"), str(live))
        # A session that only wrote outside its project does not compete for the checkout it started in.
        self.assertEqual(file_checkout(f"{a}/.claude/worktrees/fix/src/b.py"), f"{a}/.claude/worktrees/fix")
        one, two = (session(i, (("Edit", {"file_path": f"{a}/.worktrees/feat/{n}/x.py"}),)) for i, n in ((5, "one"), (6, "two")))
        p = AG.aggregate([one, two])["parallel"]
        self.assertEqual((p["sessions"], p["isolated_worktree"], p["separate_clone"]), (2, 2, 0))
        notes = session(4, (("Write", {"file_path": f"{self.tmp}/notes/brief.md"}),))
        self.assertEqual(AG.aggregate([notes, partner])["parallel"]["sessions"], 0)

    def test_04_clones_of_one_remote_are_isolated(self):
        a, b = self.clone("app"), self.clone("app2", "https://user:pw@git.example.com/org/app")
        c = self.clone("other", "git@git.example.com:org/other.git")
        p = self.par((a, "2026-10-01T10:00:00Z", "2026-10-01T11:00:00Z", True),
                     (b, "2026-10-01T10:20:00Z", "2026-10-01T11:30:00Z", True),
                     (c, "2026-10-01T10:20:00Z", "2026-10-01T11:30:00Z", True))
        self.assertEqual((p["sessions"], p["isolated"], p["separate_clone"], p["repos"]), (2, 2, 2, 1))
        from audit_common import normalise_remote
        self.assertEqual({normalise_remote(u) for u in ("git@git.example.com:org/app.git", "https://u:p@git.example.com/org/app/",
                                                         "ssh://git@git.example.com:22/org/app")}, {"git.example.com/org/app"})
        r = EX.claude(write_jsonl(self.tmp / "r.jsonl", claude_session(cwd=b)))
        self.assertIn("remote_id", r)
        self.assertNotIn("git.example.com", json.dumps(r, default=dict))  # the URL never reaches the row
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100}},
                                       parallel={"sessions": 20, "isolated": 12, "with_worktree": 2, "repos": 3}),
                          {}, PRACTICES)
        self.assertEqual(status_of(doc, "auto-worktrees"), "ok")

    # 5. Codex chain: repository files only; project_doc_max_bytes read from config.toml.
    def test_05_codex_chain_and_doc_limit(self):
        codex = self.tmp / ".codex"
        codex.mkdir()
        (codex / "AGENTS.md").write_text("g" * 20000)
        (codex / "config.toml").write_text("project_doc_max_bytes = 40000\n")
        repo = self.tmp / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "AGENTS.md").write_text("r" * 30000)
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            cfg = CS.scan([str(repo)], crontab=False)
        c = cfg["codex"][0]
        self.assertEqual((c["instruction_chain_bytes_max"], c["global_instructions_bytes"], c["project_doc_max_bytes"]),
                         (30000, 20000, 40000))
        item = next(p for p in PJ.prejudge(summary_with({"claude": {"sessions": 100}}), cfg, PRACTICES)["practices"]
                    if p["id"] == "doc-short-instructions")
        self.assertEqual(item["metrics"]["codex_chain"], {"bytes": 30000, "limit": 40000, "repo": "~/repo",
                                                          "global_bytes": 20000})
        self.assertNotEqual(item["draft"]["status"], "no")

    # 6. Blocking hooks are judged by what their scripts can return.
    def test_06_blocking_hooks_by_script_content(self):
        scripts = self.tmp / ".claude" / "scripts"
        scripts.mkdir(parents=True)
        (scripts / "guard.py").write_text('print(json.dumps({"hookSpecificOutput": {"permissionDecision": "deny"}}))\n')
        (scripts / "claim.sh").write_text("#!/bin/sh\nprintf '%s\\n' '{\"decision\":\"block\",\"reason\":\"x\"}'\n")
        (scripts / "gate.sh").write_text("#!/bin/sh\nif bad; then\n  exit 2\nfi\n")
        (scripts / "notify.sh").write_text("#!/bin/sh\n# print the classification decision; never blocks\nexit 0\n")
        (self.tmp / ".orca" / "agent-hooks").mkdir(parents=True)
        (self.tmp / ".orca" / "agent-hooks" / "claude-hook.sh").write_text("#!/bin/sh\ncurl -s localhost >/dev/null\n")
        orca = ('if [ -z "${ORCA_AGENT_HOOK_TOKEN-}" ]; then exit 0; fi; "${HOME-}/.orca/agent-hooks/claude-hook.sh"')
        hooks = {
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": '"$HOME/.claude/scripts/guard.py"'}]},
                           {"matcher": "*", "hooks": [{"type": "command", "command": orca}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "$HOME/.claude/scripts/claim.sh --agent claude"},
                                {"type": "command", "command": "~/.claude" "/scripts/gate.sh"},
                                {"type": "command", "command": '"$HOME/.claude/scripts/notify.sh" --agent claude'},
                                {"type": "command", "command": '"$HOME/.claude/scripts/gone.sh"'}]}],
            "SessionStart": [{"hooks": [{"type": "command", "command": '"$HOME/.claude/scripts/guard.py"'}]}],
        }
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({"hooks": hooks}))
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            cfg = CS.scan([], crontab=False)
        s = cfg["claude"][0]["settings.json"]
        self.assertEqual((s["hook_entries"], s["enforcing_hook_entries"], s["unreadable_hook_commands"]), (7, 3, 1))
        self.assertNotIn("secrets", s["enforcing_hook_topics"])  # ORCA_AGENT_HOOK_TOKEN is a variable name
        self.assertTrue(any("could not be read" in n for n in cfg["notes"]))
        self.assertNotIn("guard.py", json.dumps(cfg))  # command text is never reported
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100, "accounts": [[".claude", 100]]}}), cfg, PRACTICES)
        item = next(p for p in doc["practices"] if p["id"] == "safe-small-enforced-set")
        self.assertEqual(item["metrics"]["setups"][0]["hooks"], 3)  # only blocking hooks count toward the enforced set
        # A token variable in a blocking hook does not make it a secrets hook; a real secrets matcher does.
        self.assertEqual(CS.hook_counts({"PreToolUse": [{"matcher": "Read", "hooks": [
            {"type": "command", "command": 'GITHUB_TOKEN=x sh -c "exit 2"'}]}]})[3], [])
        self.assertEqual(CS.hook_counts({"PreToolUse": [{"matcher": "Read(.env)", "hooks": [
            {"type": "command", "command": "exit 2"}]}]})[3], ["secrets"])

    # 7. Repository instruction files include subdirectories; any file naming a command counts.
    def test_07_subdirectory_instruction_files(self):
        repo = self.tmp / "sideby"
        (repo / "packages" / "core").mkdir(parents=True)
        (repo / "node_modules" / "dep").mkdir(parents=True)
        (repo / "AGENTS.md").write_text("| All tests | `pnpm test` |\n")
        (repo / "CLAUDE.md").write_text("@AGENTS.md\n")
        (repo / "packages" / "core" / "AGENTS.md").write_text("Run `pnpm lint` here.\n")
        (repo / "node_modules" / "dep" / "AGENTS.md").write_text("Run `eslint`.\n")
        other = self.tmp / "tools"
        other.mkdir()
        (other / "AGENTS.md").write_text("Run `pnpm test`.\n")
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            cfg = CS.scan([str(repo), str(other)], crontab=False)
        paths = [f["path"] for f in cfg["repo_instructions"]]
        self.assertIn("~/sideby/packages/core/AGENTS.md", paths)
        self.assertFalse(any("node_modules" in p for p in paths))
        self.assertEqual({f["repo"] for f in cfg["repo_instructions"]}, {"~/sideby", "~/tools"})
        item = next(p for p in PJ.prejudge(summary_with({"claude": {"sessions": 100}}), cfg, PRACTICES)["practices"]
                    if p["id"] == "doc-test-commands")
        self.assertEqual((item["metrics"]["repos"], item["metrics"]["with_check"]), (2, 2))
        self.assertEqual(item["metrics"]["missing"], [{"repo": "~/sideby", "lacks": ["build"], "files": 3},
                                                      {"repo": "~/tools", "lacks": ["build", "lint"], "files": 1}])
        # Subdirectory files feed only this practice: line counts and must-rules still read root files.
        self.assertEqual([f["path"] for f in PJ.instruction_files(cfg)],
                         ["~/sideby/AGENTS.md", "~/sideby/CLAUDE.md", "~/tools/AGENTS.md"])
        self.assertTrue(CS.RE_LINT.search("Full gate (typecheck, biome, tests) | `pnpm check` |"))

    @unittest.skipUnless(__import__("shutil").which("git"), "git not installed")
    def test_07_git_repos_respect_gitignore_and_depth(self):
        repo = self.tmp / "mono"
        for d in ("apps/web", "reports/run", "a/b/c/d"):
            (repo / d).mkdir(parents=True)
            (repo / d / "AGENTS.md").write_text("Run `pnpm test`.\n")
        (repo / ".gitignore").write_text("reports/\n")
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            dirs = CS.sub_instruction_dirs(str(repo))
        self.assertEqual(dirs, [str(repo / "apps" / "web")])  # ignored and too-deep directories are left out

    # 8. Compaction notes without the heading give part, not no.
    def test_08_compaction_notes_give_part(self):
        f = self.tmp / "AGENTS.md"
        cases = {"靠自动压缩，压缩后先读账本再继续。": True, "压缩时保留当前任务和验收状态。": True,
                 "After compaction, re-read the ledger before you continue.": True,
                 "图片压缩后保留原图。": False, "Keep the output compact and preserve headings.": False,
                 "压缩视频时保留音轨。": False, "## Compact instructions\nKeep the plan.": True}
        for text, want in cases.items():
            f.write_text(text + "\n")
            info = CS.instruction_file(str(f))
            self.assertEqual(info["compact_notes"] or info["compact_instructions"], want, text)
        h = {"sessions": 100, "long_sessions": 20, "pct_compaction_long": 60.0, "compact_cmds": 5, "compact_focus": 0}
        cfg = {"global_instructions": [{"path": "~/.claude/AGENTS.md", "compact_notes": True}]}
        doc = PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES)
        self.assertEqual(status_of(doc, "ctx-compact-focus"), "part")
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": h}), {}, PRACTICES), "ctx-compact-focus"), "no")



# ---------------------------------------------------------------- round 6: 2026-11-11 refresh (rule fidelity)

def prompt_at(ts, text="go on"):
    return claude_entry("user", ts, message={"role": "user", "content": text})


def reply_at(ts):
    return claude_entry("assistant", ts, message={"model": "m", "content": [{"type": "text", "text": "done"}]})


def compact_cmd_at(ts, args=""):
    return claude_entry("user", ts, message={"content": "<command-name>/compact</command-name>\n"
                                                        f"<command-message>compact</command-message>\n<command-args>{args}</command-args>"})


class Round6(TmpCase):
    def gaps(self, rows, auto=False) -> tuple:
        r = EX.claude(write_jsonl(self.tmp / "g.jsonl", rows))
        return (r["idle_gaps"], r["idle_gaps_compacted"]) + ((r["idle_gaps_auto"],) if auto else ())

    def test_01_idle_gaps_and_compact_before_the_break(self):
        self.assertEqual(EX.IDLE_GAP_MINUTES, 60)  # read from practices.json, not set in code
        base = [prompt_at("2026-10-01T10:00:00Z", "fix it"), reply_at("2026-10-01T10:05:00Z")]
        # 59 minutes idle is not a gap; 61 is.
        self.assertEqual(self.gaps(base + [prompt_at("2026-10-01T11:04:00Z")]), (0, 0))
        self.assertEqual(self.gaps(base + [prompt_at("2026-10-01T11:06:00Z")]), (1, 0))
        # /compact right before stepping away counts; the idle time after it must still reach the gap.
        before = base + [compact_cmd_at("2026-10-01T10:06:00Z"),
                         claude_entry("system", "2026-10-01T10:06:30Z", subtype="compact_boundary"),
                         prompt_at("2026-10-01T12:00:00Z")]
        self.assertEqual(self.gaps(before), (1, 1))
        # An auto-compaction at the end of the turn is counted apart: it is not the user's /compact.
        auto = base + [claude_entry("system", "2026-10-01T10:06:30Z", subtype="compact_boundary",
                                    compactMetadata={"trigger": "auto"}), prompt_at("2026-10-01T12:00:00Z")]
        self.assertEqual(self.gaps(auto, auto=True), (1, 0, 1))
        manual = base + [claude_entry("system", "2026-10-01T10:06:30Z", subtype="compact_boundary",
                                      compactMetadata={"trigger": "manual"}), prompt_at("2026-10-01T12:00:00Z")]
        self.assertEqual(self.gaps(manual, auto=True), (1, 1, 0))
        # /compact typed after coming back does not count as compacting before the break.
        after = base + [compact_cmd_at("2026-10-01T11:58:00Z"), prompt_at("2026-10-01T12:00:00Z")]
        self.assertEqual(self.gaps(after), (1, 0))
        # A compaction boundary inside the turn, followed by more replies, is not "before the gap".
        mid = [prompt_at("2026-10-01T10:00:00Z"), reply_at("2026-10-01T10:01:00Z"),
               claude_entry("system", "2026-10-01T10:02:00Z", subtype="compact_boundary"),
               reply_at("2026-10-01T10:05:00Z"), prompt_at("2026-10-01T12:00:00Z")]
        self.assertEqual(self.gaps(mid), (1, 0))
        # A later --resume appends to the same transcript: its first prompt closes a gap too.
        resumed = base + [prompt_at("2026-10-01T10:10:00Z"), reply_at("2026-10-01T10:12:00Z"),
                          prompt_at("2026-10-03T09:00:00Z"), reply_at("2026-10-03T09:01:00Z")]
        self.assertEqual(self.gaps(resumed), (1, 0))
        # The end of a session with no later prompt is not a gap.
        self.assertEqual(self.gaps(base), (0, 0))

    def test_02_idle_gaps_reach_summary_and_draft(self):
        rows = []
        for i in range(12):
            rs = [prompt_at("2026-10-01T10:00:00Z"), reply_at("2026-10-01T10:05:00Z")]
            if i < 7:
                rs.append(compact_cmd_at("2026-10-01T10:06:00Z", "keep the plan" if i < 2 else ""))
            rs.append(prompt_at("2026-10-01T12:00:00Z"))
            rows.append(plain(EX.claude(write_jsonl(self.tmp / f"s{i}.jsonl", rs))))
        s = AG.aggregate(rows)
        h = s["hosts"]["claude"]
        self.assertEqual(h["idle_gaps"], {"n": 12, "compacted": 7, "auto": 0, "sessions": 12})
        self.assertEqual((h["compact_cmds"], h["compact_focus"]), (7, 2))
        doc = PJ.prejudge(s, {}, PRACTICES)
        item = next(p for p in doc["practices"] if p["id"] == "ctx-compact-before-break")
        self.assertEqual((item["draft"]["status"], item["metrics"]["claude"]), ("ok", [12, 7, 0]))  # 58%
        self.assertEqual(status_of(doc, "ctx-compact-focus"), "part")  # 2/7 /compact with a focus

    def test_03_compact_before_break_thresholds(self):
        def st(n, k):
            h = {"sessions": 100, "idle_gaps": {"n": n, "compacted": k, "auto": n - k, "sessions": n}}
            return status_of(PJ.prejudge(summary_with({"claude": h}), {}, PRACTICES), "ctx-compact-before-break")
        self.assertEqual((st(20, 10), st(20, 2), st(20, 1), st(9, 9)), ("ok", "part", "no", "na"))
        doc = PJ.prejudge(summary_with({"codex": {"sessions": 100}}), {}, PRACTICES)
        item = next(p for p in doc["practices"] if p["id"] == "ctx-compact-before-break")
        self.assertIsNone(item["draft"])  # no host logged idle gaps: no verdict
        self.assertIn("idle-gap", item["note"])

    def test_04_pre_edit_tracking(self):
        r = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r, "AskUserQuestion", {})
        EX.tool_call(r, "Skill", {"skill": "writing-plans"})
        EX.tool_call(r, "Edit", {"file_path": "/w/a.py"})
        EX.tool_call(r, "Skill", {"skill": "grilling"})
        self.assertEqual(EX.finish(r)["pre_edit"], ["Skill:writing-plans", "ask"])
        rows = [prompt_at("2026-10-01T10:00:00Z", "<command-name>/grill-me</command-name>"),
                prompt_at("2026-10-01T10:01:00Z", "plan it")]
        self.assertEqual(EX.claude(write_jsonl(self.tmp / "c.jsonl", rows))["pre_edit"], ["cmd:grill-me"])

    def test_05_offloading_needs_the_subagent_to_explore(self):
        parent = EX.claude(write_jsonl(self.tmp / "p" / "sess1.jsonl", claude_session(
            tools=(("Agent", {}),) + tuple(("Read", {"file_path": f"/w/f{i}"}) for i in range(30)))))
        child = EX.claude(write_jsonl(self.tmp / "p" / "sess1" / "subagents" / "agent-1.jsonl",
                                      claude_session(tools=(("Bash", {"command": "pytest -q"}),))))
        co = AG.aggregate([plain(parent), plain(child)])["hosts"]["claude"]["cohorts"]
        self.assertEqual(co["wide"], {"n": 1, "subagent": 0})  # the subagent ran tests, the main session read
        alone = AG.aggregate([plain(parent)])["hosts"]["claude"]["cohorts"]
        self.assertEqual(alone["wide"], {"n": 1, "subagent": 1})  # no linked transcript: the call counts

    def test_06_scan_build_commands_and_every_hook_topic(self):
        f = self.tmp / "AGENTS.md"
        f.write_text("Run `pnpm build` then `pnpm test`.\n")
        info = CS.instruction_file(str(f))
        self.assertEqual((info["mentions_build"], info["mentions_test"], info["mentions_lint"]), (True, True, False))
        f.write_text("Build the docs before release.\n")
        self.assertFalse(CS.instruction_file(str(f))["mentions_build"])
        hooks = {"PostToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo git push seen"}]}]}
        out = CS.hook_counts(hooks)
        self.assertEqual((out[2], out[3], out[5]), (0, [], ["git_push"]))  # not blocking, still a hook on the topic

    def test_07_non_blocking_hooks_enforce_must_topics(self):
        musts = [{"path": "~/repo/AGENTS.md", "must_rules": 2, "must_topics": {"git_push": 2}}]
        s = {"hook_entries": 1, "enforcing_hook_entries": 0, "enforcing_hook_topics": [], "hook_topics": ["git_push"],
             "deny_count": 0}
        cfg = {"claude": [{"root": "~/.claude", "settings.json": s}], "repo_instructions": musts}
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100}}), cfg, PRACTICES)
        self.assertEqual(status_of(doc, "safe-hooks-for-musts"), "ok")

    def test_08_custom_subagents_need_definitions(self):
        h = {"sessions": 100, "agent_types_calls": [["Explore", 5]]}
        cfg = {"claude": [{"root": "~/.claude", "settings.json": {}, "custom_subagents": 0}]}
        self.assertEqual(status_of(PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES), "ctx-custom-subagents"), "na")
        cfg["claude_projects"] = [{"root": "~/repo/.claude", "custom_subagents": 2}]  # no settings file needed
        doc = PJ.prejudge(summary_with({"claude": h}), cfg, PRACTICES)
        item = next(p for p in doc["practices"] if p["id"] == "ctx-custom-subagents")
        self.assertIsNone(item["draft"])
        self.assertEqual(item["metrics"]["project_custom_subagents"], 2)

    def test_09_low_risk_share_bands(self):
        def st(fa):
            h = {"sessions": 100, "modes_sessions": [["bypassPermissions", fa]], "full_access_sessions": fa}
            return status_of(PJ.prejudge(summary_with({"claude": h}), {}, PRACTICES), "safe-low-risk-preset")
        self.assertEqual((st(0), st(19), st(20), st(49), st(50)), ("ok", "ok", "part", "part", "no"))

    def test_10_doc_test_commands_accept_any_check(self):
        repos = [{"path": "~/a/AGENTS.md", "repo": "~/a", "mentions_build": True},
                 {"path": "~/b/AGENTS.md", "repo": "~/b", "mentions_lint": True},
                 {"path": "~/c/AGENTS.md", "repo": "~/c"}]
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100}}), {"repo_instructions": repos}, PRACTICES)
        self.assertEqual(status_of(doc, "doc-test-commands"), "part")
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100}}), {"repo_instructions": repos[:2]}, PRACTICES)
        self.assertEqual(status_of(doc, "doc-test-commands"), "ok")
        doc = PJ.prejudge(summary_with({"claude": {"sessions": 100}}), {"repo_instructions": repos[2:]}, PRACTICES)
        self.assertEqual(status_of(doc, "doc-test-commands"), "no")


class Round7(TmpCase):
    def test_01_quote_aware_shell_comment_stripping(self):
        self.assertEqual(EX._strip_shell_comments("# pytest -q\necho ok"), "\necho ok")
        self.assertEqual(EX._strip_shell_comments("# don't run pytest\necho 'ok'"), "\necho 'ok'")
        self.assertEqual(EX._strip_shell_comments('echo "fix #123" && pytest -q'), 'echo "fix #123" && pytest -q')
        self.assertEqual(EX._strip_shell_comments(r"echo '$#' \"${#x}\" \#not && pytest -q"),
                         r"echo '$#' \"${#x}\" \#not && pytest -q")
        self.assertNotIn("bash:test", tags(("Bash", {"command": "# pytest -q"})))
        self.assertNotIn("bash:test", tags(("Bash", {"command": "# don't run pytest\necho 'ok'"})))
        self.assertEqual(tags(("Bash", {"command": 'echo "fix #123" && pytest -q'})).get("bash:test"), 1)
        self.assertEqual(tags(("Bash", {"command": "echo $# && pytest -q"})).get("bash:test"), 1)

    def test_02_cross_host_skill_reads_and_agy_slash_skills(self):
        r1 = EX.new_row("claude", "/x/s1.jsonl")
        EX.tool_call(r1, "Read", {"file_path": "/Users/you/.agents/skills/my-skill/SKILL.md"})
        EX.tool_call(r1, "Edit", {"file_path": "/w/app/a.py"})
        self.assertEqual(r1["tools"]["Skill:my-skill"], 1)
        self.assertIn("Skill:my-skill", EX.finish(r1)["pre_edit"])
        self.assertTrue(AG.has_concept(plain(r1), "skill"))

        r2 = EX.new_row("agy", "/x/s2.jsonl")
        EX.tool_call(r2, "read_file", {"path": "/Users/you/.gemini/skills/read-skill/SKILL.md"})
        EX.tool_call(r2, "view_file", {"Path": "/Users/you/repo/skills/view_skill/SKILL.md"})
        EX.tool_call(r2, "run_command", {"CommandLine": 'cat "/Users/you/.agents/skills/quoted-skill/SKILL.md"'})
        EX.tool_call(r2, "run_command", {"CommandLine": "head -n 5 /Users/you/.claude/skills/plain-skill/SKILL.md"})
        EX.tool_call(r2, "run_command", {"CommandLine": 'echo "cat /Users/you/skills/fake-skill/SKILL.md"'})
        for sk in ("read-skill", "view_skill", "quoted-skill", "plain-skill"):
            self.assertEqual(r2["tools"][f"Skill:{sk}"], 1)
        self.assertNotIn("Skill:fake-skill", r2["tools"])

        home = self.tmp / "home"
        (home / ".gemini" / "antigravity-cli" / "skills" / "demo-skill").mkdir(parents=True)
        (home / ".gemini" / "antigravity-cli" / "skills" / "demo-skill" / "SKILL.md").write_text("# Demo\n")
        agy_log = write_jsonl(home / "ag.jsonl", [
            {"type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T10:00:00Z",
             "content": f"Command Working Directory: {home / 'app'}\n"},
            {"type": "USER_INPUT", "created_at": "2026-11-29T10:00:01Z",
             "content": "<USER_REQUEST>\n/demo-skill please audit\n</USER_REQUEST>"},
        ])
        with mock.patch.dict(os.environ, {"HOME": str(home)}), mock.patch.object(EX, "_AGY_SKILLS_CACHE", None):
            row = EX.agy(agy_log)
        self.assertEqual(row["tools"]["Skill:demo-skill"], 1)
        self.assertIn("Skill:demo-skill", row["pre_edit"])
        self.assertTrue(AG.has_concept(plain(row), "skill"))

    def test_03_pick_agy_workspace_recovers_git_root_from_edits(self):
        proj = self.tmp / "work" / "proj"
        (proj / ".git").mkdir(parents=True)
        (proj / "src").mkdir()
        tmp_ign = self.tmp / "tmp_dir"
        tmp_ign.mkdir()
        with mock.patch.object(EX, "_is_temp_dir", lambda p: str(p).startswith(str(tmp_ign))):
            recovered = EX._pick_agy_workspace(
                [str(self.tmp / ".gemini" / "antigravity" / "scratchpad")],
                {str(proj / "src" / "main.py"), str(tmp_ign / "scratch.py")},
            )
            self.assertEqual(recovered, str(proj))
            self.assertIsNone(EX._pick_agy_workspace([], {str(tmp_ign / "scratch.py")}))

    def test_04_stop_hook_blocking_and_agy_skill_dedup(self):
        gemini = self.tmp / ".gemini"
        (gemini / "config").mkdir(parents=True)
        (gemini / "antigravity-cli" / "skills" / "cli-only").mkdir(parents=True)
        (gemini / "antigravity-cli" / "skills" / "cli-only" / "SKILL.md").write_text("# CLI\n")
        (gemini / "skills" / "gem-only").mkdir(parents=True)
        (gemini / "skills" / "gem-only" / "SKILL.md").write_text("# Gem\n")
        (gemini / "config" / "skills" / "cfg-only").mkdir(parents=True)
        (gemini / "config" / "skills" / "cfg-only" / "SKILL.md").write_text("# Cfg\n")
        shared_dir = self.tmp / "shared_skills"
        (shared_dir / "shared-a").mkdir(parents=True)
        (shared_dir / "shared-a" / "SKILL.md").write_text("# Shared\n")
        custom_dir = self.tmp / "custom_skills"
        for name in ("keep-me", "drop-me"):
            (custom_dir / name).mkdir(parents=True)
            (custom_dir / name / "SKILL.md").write_text(f"# {name}\n")
        (gemini / "config" / "skills.json").write_text(json.dumps({
            "exclude": ["drop-me"],
            "entries": [{"path": str(shared_dir)}, {"path": str(custom_dir)}],
        }), encoding="utf-8")
        count = CS._agy_skill_count(str(gemini), {os.path.realpath(str(shared_dir))})
        self.assertEqual(count, 4)  # cli-only, gem-only, cfg-only, keep-me

        (gemini / "config" / "hooks.json").write_text(json.dumps({
            "continue_stop": {"enabled": True, "Stop": [{"hooks": [{"type": "command",
                                                                      "command": "echo '{\"decision\":\"continue\"}'"}]}]},
            "allow_stop": {"enabled": True, "Stop": [{"hooks": [{"type": "command",
                                                                   "command": "echo '{\"decision\":\"allow\"}'"}]}]},
            "exit2_stop": {"enabled": True, "Stop": [{"hooks": [{"type": "command", "command": "exit 2"}]}]},
        }), encoding="utf-8")
        with mock.patch.object(CS, "HOME", str(self.tmp)):
            agy_h = CS.agy_settings(str(self.tmp))["hooks.json"]
        self.assertEqual((agy_h["hook_entries"], agy_h["enforcing_hook_entries"], agy_h["blocking_stop_hooks"]),
                         (3, 1, 1))

        claude_root = self.tmp / ".claude"
        claude_root.mkdir()
        (claude_root / "settings.json").write_text(json.dumps({
            "hooks": {
                "Stop": [
                    {"hooks": [{"type": "command", "command": "echo '{\"decision\":\"block\"}'"}]},
                    {"hooks": [{"type": "command", "command": "echo '{\"decision\":\"continue\"}'"}]},
                ]
            }
        }), encoding="utf-8")
        claude_s = CS.claude_settings(str(claude_root))["settings.json"]
        self.assertEqual((claude_s["enforcing_hook_entries"], claude_s["blocking_stop_hooks"]), (1, 1))

    def test_05_fresh_review_extraction_and_review_cohort(self):
        counter = [0]

        def make_edit_row(prompt="/code-review", extra_tools=()):
            counter[0] += 1
            tools = tuple(("Edit", {"file_path": f"/w/f{i}.py"}) for i in range(3)) + tuple(extra_tools)
            return plain(EX.claude(write_jsonl(
                self.tmp / f"rev_{counter[0]}.jsonl",
                claude_session(prompt=prompt, tools=tools),
            )))

        rows = [
            make_edit_row(prompt="/code-review"),
            make_edit_row(prompt="/plugin:code-review check"),
            make_edit_row(prompt="/review"),  # plain /review excluded
            make_edit_row(prompt="check", extra_tools=(("Agent", {"subagent_type": "code-reviewer"}),)),
            make_edit_row(prompt="check", extra_tools=(
                ("Agent", {"subagent_type": "general-purpose", "prompt": "Review the diff read-only without edits"}),
            )),
            make_edit_row(prompt="check", extra_tools=(
                ("Agent", {"subagent_type": "fork", "prompt": "Review the diff read-only"}),
            )),
            make_edit_row(prompt="check", extra_tools=(("Bash", {"command": "codex review --base main"}),)),
            make_edit_row(prompt="check", extra_tools=(
                ("Bash", {"command": "sideby run codex:main -- exec -s read-only --add-dir ~/.agents/skills/open-code-review-delegate -"}),
            )),
            make_edit_row(prompt="check", extra_tools=(("Bash", {"command": "# codex review --base main"}),)),
            make_edit_row(prompt="check", extra_tools=(
                ("Bash", {"command": "# open-code-review-delegate\ncodex exec - \"say hi\""}),
            )),
        ]
        expected = [True, True, False, True, True, False, True, False, False, False]
        self.assertEqual([bool(r.get("fresh_review")) for r in rows], expected)
        rev = AG.aggregate(rows)["hosts"]["claude"]["cohorts"]["review"]
        self.assertEqual(rev, {"n": 10, "fresh_review": 5})


class Round8(TmpCase):
    def test_01_agy_real_tool_params_and_edit_tools(self):
        proj = self.tmp / "repo"
        (proj / ".git").mkdir(parents=True)
        (proj / "src").mkdir()
        rows = [
            {"type": "USER_INPUT", "created_at": "2026-11-29T10:00:00Z",
             "content": "<USER_REQUEST>\n/code-review inspect diff\n</USER_REQUEST>"},
            {"type": "PLANNER_RESPONSE", "created_at": "2026-11-29T10:01:00Z", "model": "gemini-3-pro",
             "tool_calls": [
                 {"name": "view_file", "args": {"AbsolutePath": "/Users/you/.agents/skills/demo/SKILL.md"}},
                 {"name": "write_to_file", "args": {"TargetFile": str(proj / "src" / "a.py")}},
                 {"name": "replace_file_content", "args": {"TargetFile": str(proj / "src" / "b.py")}},
                 {"name": "multi_replace_file_content", "args": {"TargetFile": str(proj / "src" / "c.py")}},
             ]},
        ]
        p = write_jsonl(self.tmp / "agy_real.jsonl", rows)
        with mock.patch.object(EX, "_is_temp_dir", lambda _p: False):
            out = plain(EX.agy(p))
        self.assertEqual(out["tools"]["Skill:demo"], 1)
        self.assertEqual(out["edited_files"], 3)
        self.assertTrue(out.get("fresh_review"))
        self.assertEqual(out["cwd"], EX.tilde(str(proj)))
        co = AG.aggregate([out])["hosts"]["agy"]["cohorts"]["review"]
        self.assertEqual(co, {"n": 1, "fresh_review": 1})

    def test_02_quoted_semicolons_do_not_split_commands(self):
        self.assertNotIn("bash:test", tags(("Bash", {"command": "printf '%s\\n' 'sample; pytest -q; text'"})))
        self.assertNotIn("bash:lint", tags(("Bash", {"command": 'echo "a && eslint ." | sed "s/a/b/"'})))
        self.assertEqual(tags(("Bash", {"command": "FOO=${#x} && pytest -q >/dev/null 2>&1"})).get("bash:test"), 1)

    def test_03_headless_review_scoped_to_segment_and_excludes_resume(self):
        for cmd in (
            "codex exec - 'say hi'; printf '%s\\n' 'ocr delegate'",
            "codex exec resume 123 'run open-code-review-delegate'",
            "claude --resume abc -p 'run open-code-review-delegate'",
        ):
            r = EX.new_row("claude", "/x/s.jsonl")
            EX.tool_call(r, "Bash", {"command": cmd})
            self.assertFalse(r.get("_fresh_review"), cmd)
        # A heredoc on stdin is the prompt itself, so this does dispatch a review.
        r_in = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r_in, "Bash", {"command": "codex exec - <<'EOF'\nrun open-code-review-delegate\nEOF"})
        self.assertTrue(r_in.get("_fresh_review"))
        r_ok = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r_ok, "Bash", {"command": "codex exec - 'run open-code-review-delegate'"})
        self.assertTrue(r_ok.get("_fresh_review"))

    def test_03_review_wrappers_prompt_files_and_other_jobs(self):
        def fresh(*calls):
            r = EX.new_row("claude", "/x/s.jsonl")
            for name, args in calls:
                EX.tool_call(r, name, args)
            return bool(r.get("_fresh_review"))

        def agent(title, prompt):
            return "Agent", {"subagent_type": "general-purpose", "description": title, "prompt": prompt}
        brief = ("Write", {"file_path": "/t/brief.md", "content": "只读，不改文件。审查未提交改动，只报问题。"})
        loop = "node ~/.claude/skills/agentic-review-handoff/scripts/review-loop.mjs"
        for calls in (
            (brief, ("Bash", {"command": "zsh ~/.claude/scripts/codex-exec.zsh - < /t/brief.md > /t/out.md"})),
            (brief, ("Bash", {"command": 'sideby run claude:main -- -p "$(cat /t/brief.md)"'})),
            (("Bash", {"command": "cat > $S/q.md <<'EOF'\nReview the uncommitted changes, read-only.\nEOF\n"
                                  "codex exec -s read-only - < $S/q.md"}),),
            (("Bash", {"command": f"{loop} run --repo . --reviewer=codex"}),),
            (("Bash", {"command": f'RL={loop[5:]}\nnode "$RL" run --repo .'}),),
            (agent("Codex 复审改动", "只读，不改文件。看工作区 diff，列出缺陷。"),),
            (agent("Review", "Review the diff read-only; do not fix any findings"),),
            (brief, ("Bash", {"command": "cat /t/brief.md | codex exec -"})),
            (("Bash", {"command": "codex exec -s read-only - <<EOF >/t/out\nReview the uncommitted diff.\nEOF"}),),
            (("Bash", {"command": "cat > /t/long.md <<'EOF'\nReview the diff, read-only.\n" + "x" * 4100
                                  + "\nEOF\ncodex exec - < /t/long.md"}),),
            (("Bash", {"command": 'zsh "$HOME/.claude/scripts/codex-exec.zsh" review --uncommitted'}),),
            (brief, ("Bash", {"command": "zsh /s/codex-exec.zsh -c model=x - < /t/brief.md"})),
            (("Bash", {"command": 'node "/t/review-loop.mjs" run'}),),
            (("apply_patch", {"_raw": "*** Begin Patch\n*** Add File: /t/q.md\n+Review the diff, read-only.\n*** End Patch"}),
             ("Bash", {"command": "codex exec - < /t/q.md"})),
            (("write_to_file", {"TargetFile": "/t/q.md", "CodeContent": "Review the diff, read-only."}),
             ("run_command", {"CommandLine": "codex exec - < /t/q.md"})),
            (("invoke_subagent", {"TypeName": "research", "Role": "Code Reviewer", "Prompt": "Look at the diff."}),),
        ):
            self.assertTrue(fresh(*calls), calls)
        for calls in (
            (("Bash", {"command": "codex exec - < /t/unknown.md"}),),  # prompt never seen
            (brief, ("Bash", {"command": "codex exec - < /other/brief.md"})),  # same name, another file
            (brief, ("Bash", {"command": "zsh /s/codex-exec.zsh resume --last - < /t/brief.md"})),
            (agent("Story", "Review story changes read-only"),),
            (agent("", "只读，审查视频改动"),),
            (agent("", "Research open-code-review-delegate alternatives"),),
            (("Agent", {"subagent_type": "story-reviewer", "prompt": "Review the story"}),),
            (("Agent", {"subagent_type": "verifier", "prompt": "Run the tests"}),),
            (("Agent", {"subagent_type": "code-reviewer", "prompt": "Fix the null check"}),),
            (("Bash", {"command": f"{loop} --version"}),),
            (("Bash", {"command": f"{loop} run -h"}),),
            (brief, ("Bash", {"command": "cat /t/brief.md | wc -c; codex exec 'hi'"})),
            (("Bash", {"command": "codex exec -s read-only --add-dir '/s/open-code-review-delegate' -"}),),
            (("Bash", {"command": f"{loop} prefs"}),),
            (("Bash", {"command": f"{loop} run --help"}),),
            (brief, ("Bash", {"command": "cat /t/brief.md"})),
            (agent("修 panel 审查发现", "按代码审查的发现修复 a.py，不修改测试"),),
            (agent("Research review tools", "Read-only. Compare code review tools."),),
            (agent("提交前审核 s01-s06", "只读，不改文件。这些镜头马上要提交视频生成，你是审核。"),),
            (agent("Story review", "只读，不改文件。逐镜挑错。"),),
            (agent("跑验证", "只读，不改文件。branch `feat/weekly-review` 的脚本跑一遍。"),),
        ):
            self.assertFalse(fresh(*calls), calls)
        review = ("Bash", {"command": "codex exec -s read-only - < /t/brief.md"})
        row = plain(EX.claude(write_jsonl(self.tmp / "w.jsonl", claude_session(tools=(brief, review)))))
        self.assertTrue(row["fresh_review"])
        self.assertNotIn("未提交改动", json.dumps(row, ensure_ascii=False))  # prompt text never reaches a row
        r = EX.new_row("codex", "/x/s.jsonl")
        EX.codex_code_cell(r, 'await tools.exec_command({cmd: "cat <<E\\n tools.Agent({subagent_type:\'PRIVATE\'})\\nE"})')
        self.assertNotIn("PRIVATE", json.dumps(dict(r["tools"])))
        began = time.monotonic()
        EX.shell_command(EX.new_row("claude", "/x/s.jsonl"), "cat " + "a" * 200_000)
        self.assertLess(time.monotonic() - began, 2)

    def test_04_codex_spawn_agent_fork_and_v2_isolation(self):
        cases = (
            ({"agent_type": "explorer", "fork_context": True, "message": "Review the diff read-only"}, False),
            ({"task_name": "r1", "fork_turns": "all", "message": "Review the diff read-only"}, False),
            ({"task_name": "r2", "message": "Review the diff read-only"}, False),
            ({"task_name": "r3", "fork_turns": "none", "message": "Review the diff read-only"}, True),
            ({"task_name": "r4", "fork_context": False, "message": "Review the diff read-only"}, False),
            ({"agent_type": "explorer", "message": "Review the diff read-only"}, True),
            ({"task_name": "code-review", "fork_turns": "none", "message": "Read-only."}, True),
        )
        for args, want in cases:
            r = EX.new_row("codex", "/x/s.jsonl")
            EX.tool_call(r, "spawn_agent", args)
            self.assertEqual(bool(r.get("_fresh_review")), want, args)

    def test_05_shell_skill_reads_ignore_backups_and_output_redirs(self):
        r = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r, "Bash", {"command": "head -n 1 skills/demo/SKILL.md.bak"})
        EX.tool_call(r, "Bash", {"command": "cat > skills/demo/SKILL.md"})
        EX.tool_call(r, "Bash", {"command": "cat 1> skills/demo/SKILL.md"})
        EX.tool_call(r, "Bash", {"command": "head -n 5 -o skills/demo/SKILL.md a.txt"})
        self.assertNotIn("Skill:demo", r["tools"])
        EX.tool_call(r, "Bash", {"command": "cat < skills/demo/SKILL.md"})
        EX.tool_call(r, "Bash", {"command": 'cat "skills/demo/SKILL.md"'})
        self.assertEqual(r["tools"]["Skill:demo"], 2)

    def test_06_agy_slash_skills_manifest_and_generic_slash_cmd(self):
        home = self.tmp / "home"
        extra_dir = self.tmp / "ext_skills"
        (extra_dir / "manifest-skill").mkdir(parents=True)
        (extra_dir / "manifest-skill" / "SKILL.md").write_text("# Manifest\n")
        (home / ".gemini" / "config").mkdir(parents=True)
        (home / ".gemini" / "config" / "skills.json").write_text(
            json.dumps({"entries": [{"path": str(extra_dir)}]}), encoding="utf-8"
        )
        log = write_jsonl(home / "agy_cmd.jsonl", [
            {"type": "USER_INPUT", "created_at": "2026-11-29T10:00:00Z",
             "content": "<ADDITIONAL_METADATA>\n/skills is a [Slash Command]: Manage skills\n</ADDITIONAL_METADATA>\n"
                        "<USER_REQUEST>\n/skills reload\n</USER_REQUEST>"},
            {"type": "USER_INPUT", "created_at": "2026-11-29T10:01:00Z",
             "content": "<USER_REQUEST>\n/manifest-skill check\n</USER_REQUEST>"},
        ])
        with mock.patch.dict(os.environ, {"HOME": str(home)}), mock.patch.object(EX, "_AGY_SKILLS_CACHE", None):
            out = EX.agy(log)
        self.assertEqual(out["cmds"]["skills"], 1)
        self.assertNotIn("Skill:skills", out["tools"])
        self.assertEqual(out["tools"]["Skill:manifest-skill"], 1)

    def test_07_other_skills_agy_inherits_dedup_and_cli_exclude(self):
        gemini = self.tmp / ".gemini"
        (gemini / "config").mkdir(parents=True)
        (gemini / "antigravity-cli" / "skills" / "cli-keep").mkdir(parents=True)
        (gemini / "antigravity-cli" / "skills" / "cli-keep" / "SKILL.md").write_text("# CLI Keep\n")
        (gemini / "config" / "skills" / "cfg-drop").mkdir(parents=True)
        (gemini / "config" / "skills" / "cfg-drop" / "SKILL.md").write_text("# Cfg Drop\n")

        shared_dir = self.tmp / "shared_skills"
        (shared_dir / "shared-one").mkdir(parents=True)
        (shared_dir / "shared-one" / "SKILL.md").write_text("# Shared One\n")

        team = self.tmp / "team"
        for name in ("inherited-skill", "skip-me"):
            (team / "tools" / name).mkdir(parents=True)
            (team / "tools" / name / "SKILL.md").write_text(f"# {name}\n")
        (team / ".agents").mkdir(parents=True)
        (team / ".agents" / "skills.json").write_text(json.dumps({
            "entries": [{"path": "tools"}]
        }), encoding="utf-8")

        (gemini / "config" / "skills.json").write_text(json.dumps({
            "exclude": ["cli-keep", "cfg-drop"],
            "entries": [{"path": str(shared_dir / "shared-one")}],
            "inherits": [{"path": str(team / ".agents" / "skills.json"), "exclude": ["skip-me"]}],
        }), encoding="utf-8")
        count = CS._agy_skill_count(str(gemini), {os.path.realpath(str(shared_dir))})
        self.assertEqual(count, 2)  # cli-keep (immune to exclude) + inherited-skill; shared-one deduped

    def test_08_stop_hook_top_level_json_decision(self):
        self.assertFalse(CS.can_block(
            'echo \'{"decision":"allow","reason":"never emit \\"decision\\": \\"continue\\""}\'',
            stop_mode="agy",
        ))
        self.assertFalse(CS.can_block(
            'echo \'{"decision":"allow","reason":"example {\\"decision\\": \\"continue\\"}"}\'',
            stop_mode="agy",
        ))
        self.assertTrue(CS.can_block(
            'if [ "$x" = 1 ]; then echo \'{"decision":"continue"}\'; else echo \'{"decision":"allow"}\'; fi',
            stop_mode="agy",
        ))
        self.assertTrue(CS.can_block('python3 -c \'print({"decision":"continue", "reason": msg})\'', stop_mode="agy"))

    def test_09_pick_agy_workspace_deterministic_tie_break(self):
        repo_a = self.tmp / "a_repo"
        repo_b = self.tmp / "b_repo"
        (repo_a / ".git").mkdir(parents=True)
        (repo_b / ".git").mkdir(parents=True)
        fa, fb = str(repo_a / "a.py"), str(repo_b / "b.py")
        with mock.patch.object(EX, "_is_temp_dir", lambda _p: False):
            w1 = EX._pick_agy_workspace([str(repo_b), str(repo_a)], {fb, fa})
            w2 = EX._pick_agy_workspace([str(repo_a), str(repo_b)], {fa, fb})
            self.assertEqual(w1, str(repo_a))
            self.assertEqual(w2, str(repo_a))
            self.assertEqual(EX._pick_agy_workspace([], {fb, fa}), str(repo_a))

    def test_10_cohort_params_contains_verify_fresh_review(self):
        s = AG.aggregate([])
        self.assertEqual(s["cohort_params"]["verify-fresh-review"],
                         {"min_edited_files": 3, "min_cohort": 10, "ok_pct": 25, "part_pct": 5})


class Round9(TmpCase):
    def test_01_malformed_skills_json_does_not_crash(self):
        gemini = self.tmp / ".gemini"
        (gemini / "config" / "skills" / "ok-skill").mkdir(parents=True)
        (gemini / "config" / "skills" / "ok-skill" / "SKILL.md").write_text("# OK\n")
        (gemini / "config" / "skills.json").write_text(
            json.dumps({"entries": True, "exclude": 1, "inherits": 42}), encoding="utf-8"
        )
        self.assertEqual(CS._agy_skill_count(str(gemini), set()), 1)

    def test_02_shell_c_allows_redirections_and_trailing_args(self):
        for cmd in (
            "bash -lc 'pytest -q' >/dev/null",
            "bash -lc 'pytest -q' bash",
            "bash -o pipefail -lc 'pytest -q' 2>&1",
        ):
            self.assertEqual(tags(("Bash", {"command": cmd})).get("bash:test"), 1, cmd)

    def test_03_codex_exec_quoted_resume_and_review_prompt(self):
        r_res = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r_res, "Bash", {"command": 'codex exec "resume" 123 \'run ocr delegate\''})
        self.assertFalse(r_res.get("_fresh_review"))

        r_ok = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r_ok, "Bash", {"command": "codex exec 'Review the diff read-only'"})
        self.assertTrue(r_ok.get("_fresh_review"))

    def test_04_codex_v2_rejected_and_failed_tool_calls_excluded(self):
        for args in (
            {"task_name": "r_fc", "fork_context": False, "message": "Review the diff read-only"},
            {"task_name": "r_zero", "fork_turns": "0", "message": "Review the diff read-only"},
        ):
            r = EX.new_row("codex", "/x/s.jsonl")
            EX.tool_call(r, "spawn_agent", args)
            self.assertFalse(r.get("_fresh_review"), args)

        meta = {"type": "session_meta", "timestamp": "2026-11-29T10:00:00Z",
                "payload": {"originator": "codex_cli_rs", "cwd": "/w/app"}}
        msg = {"type": "event_msg", "timestamp": "2026-11-29T10:00:01Z",
               "payload": {"type": "user_message", "message": "review"}}
        call = {"type": "response_item", "timestamp": "2026-11-29T10:00:02Z",
                "payload": {"type": "function_call", "name": "spawn_agent", "call_id": "c1",
                            "arguments": json.dumps({"task_name": "rev", "fork_turns": "none",
                                                     "message": "Review the diff read-only"})}}
        err_out = {"type": "response_item", "timestamp": "2026-11-29T10:00:03Z",
                   "payload": {"type": "function_call_output", "call_id": "c1",
                               "output": json.dumps({"error": "invalid fork_context"})}}
        ok_out = {"type": "response_item", "timestamp": "2026-11-29T10:00:03Z",
                  "payload": {"type": "function_call_output", "call_id": "c1",
                              "output": json.dumps({"agent_id": "a1"})}}
        p_fail = write_jsonl(self.tmp / "c_fail.jsonl", [meta, msg, call, err_out])
        p_ok = write_jsonl(self.tmp / "c_ok.jsonl", [meta, msg, call, ok_out])
        self.assertFalse(EX.codex(p_fail).get("fresh_review"))
        self.assertTrue(EX.codex(p_ok).get("fresh_review"))

    def test_05_heredoc_full_line_delimiter(self):
        for cmd in (
            "cat <<EOF\nintro\nEOF example\ncodex exec 'run ocr delegate'\nEOF",
            "cat <<-EOF\n\tcodex exec 'run ocr delegate'\n\tEOF",
        ):
            r = EX.new_row("claude", "/x/s.jsonl")
            EX.tool_call(r, "Bash", {"command": cmd})
            self.assertFalse(r.get("_fresh_review"), cmd)

    def test_06_here_string_and_sed_script_ignored(self):
        r = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r, "Bash", {"command": 'cat <<< "skills/demo/SKILL.md"'})
        EX.tool_call(r, "Bash", {"command": "sed -n '1w /tmp/skills/demo/SKILL.md' demo.txt"})
        EX.tool_call(r, "Bash", {"command": "sed -n -e '1w /tmp/skills/demo/SKILL.md' demo.txt"})
        self.assertNotIn("Skill:demo", r["tools"])
        EX.tool_call(r, "Bash", {"command": "sed -n '1,10p' skills/demo/SKILL.md"})
        self.assertEqual(r["tools"]["Skill:demo"], 1)

    def test_07_direct_skill_md_entry_and_workspace_manifest_skills(self):
        home = self.tmp / "home"
        extra = self.tmp / "extra" / "demo"
        extra.mkdir(parents=True)
        (extra / "SKILL.md").write_text("# Demo\n")
        (home / ".gemini" / "config").mkdir(parents=True)
        (home / ".gemini" / "config" / "skills.json").write_text(
            json.dumps({"entries": [{"path": str(extra / "SKILL.md")}]}), encoding="utf-8"
        )
        self.assertEqual(CS._agy_skill_count(str(home / ".gemini"), set()), 1)

        ws = self.tmp / "ws"
        (ws / ".git").mkdir(parents=True)
        (ws / "ext" / "ws-manifest").mkdir(parents=True)
        (ws / "ext" / "ws-manifest" / "SKILL.md").write_text("# WS\n")
        (ws / ".agents").mkdir(parents=True)
        (ws / ".agents" / "skills.json").write_text(
            json.dumps({"entries": [{"path": "ext"}]}), encoding="utf-8"
        )
        log = write_jsonl(home / "ws_agy.jsonl", [
            {"type": "SYSTEM_MESSAGE", "created_at": "2026-11-29T10:00:00Z",
             "content": f"Command Working Directory: {ws}\n"},
            {"type": "USER_INPUT", "created_at": "2026-11-29T10:00:01Z",
             "content": "<USER_REQUEST>\n/ws-manifest run\n</USER_REQUEST>"},
        ])
        with mock.patch.dict(os.environ, {"HOME": str(home)}), mock.patch.object(EX, "_AGY_SKILLS_CACHE", None):
            out = EX.agy(log)
        self.assertEqual(out["tools"]["Skill:ws-manifest"], 1)

    def test_08_stop_hook_nested_metadata_not_blocking(self):
        self.assertFalse(CS.can_block('echo \'{"metadata":{"decision":"continue"}}\'', stop_mode="agy"))
        self.assertFalse(CS.can_block(
            'python3 -c \'print({"metadata":{"decision":"continue"}, "reason": msg})\'',
            stop_mode="agy",
        ))

    def test_09_pick_agy_workspace_prefers_deeper_nested_repo(self):
        outer = self.tmp / "example"
        sub = outer / "sub"
        (outer / ".git").mkdir(parents=True)
        (sub / ".git").mkdir(parents=True)
        edits = {str(sub / "a.py"), str(sub / "b.py"), str(sub / "c.py")}
        with mock.patch.object(EX, "_is_temp_dir", lambda _p: False):
            self.assertEqual(EX._pick_agy_workspace([str(outer), str(sub)], edits), str(sub))
            self.assertEqual(EX._pick_agy_workspace([str(sub), str(outer)], edits), str(sub))


class Round10(TmpCase):
    def test_01_codex_exec_config_flag_review_subcmd_and_fork(self):
        cases = (
            ("codex exec -c model_reasoning_effort=high 'Review the diff read-only'", True),
            ("codex exec review --uncommitted", True),
            ("codex exec fork 'Review the diff read-only'", False),
            ("claude -c -p 'run open-code-review-delegate'", False),
        )
        for cmd, want in cases:
            r = EX.new_row("claude", "/x/s.jsonl")
            EX.tool_call(r, "Bash", {"command": cmd})
            self.assertEqual(bool(r.get("_fresh_review")), want, cmd)

    def test_02_codex_code_mode_and_chunk_exit_code_failures_revoke(self):
        meta = {"type": "session_meta", "timestamp": "2026-11-29T10:00:00Z",
                "payload": {"originator": "codex_cli_rs", "cwd": "/w/app"}}
        msg = {"type": "event_msg", "timestamp": "2026-11-29T10:00:01Z",
               "payload": {"type": "user_message", "message": "review"}}
        cm_call = {"type": "response_item", "timestamp": "2026-11-29T10:00:02Z",
                   "payload": {"type": "custom_tool_call", "name": "exec", "call_id": "cm1",
                               "input": 'await tools.exec_command({cmd: "codex exec \'Review the diff read-only\'"});'}}
        cm_fail = {"type": "response_item", "timestamp": "2026-11-29T10:00:03Z",
                   "payload": {"type": "custom_tool_call_output", "call_id": "cm1", "status": "failed"}}
        p1 = write_jsonl(self.tmp / "cm_fail.jsonl", [meta, msg, cm_call, cm_fail])
        self.assertFalse(EX.codex(p1).get("fresh_review"))

        sh_call = {"type": "response_item", "timestamp": "2026-11-29T10:00:02Z",
                   "payload": {"type": "function_call", "name": "exec_command", "call_id": "sh1",
                               "arguments": json.dumps({"cmd": "codex exec 'Review the diff read-only'"})}}
        sh_fail = {"type": "response_item", "timestamp": "2026-11-29T10:00:03Z",
                   "payload": {"type": "function_call_output", "call_id": "sh1",
                               "output": "Chunk ID: 12\nWall time: 0.1 seconds\nProcess exited with code 127"}}
        p2 = write_jsonl(self.tmp / "sh_fail.jsonl", [meta, msg, sh_call, sh_fail])
        self.assertFalse(EX.codex(p2).get("fresh_review"))

    def test_03_agy_invoke_subagent_subagents_array(self):
        r = EX.new_row("agy", "/x/s.jsonl")
        EX.tool_call(r, "invoke_subagent", {
            "Subagents": [{"TypeName": "research", "Role": "Code Reviewer", "Prompt": "Review diff read-only"}]
        })
        self.assertEqual(r["tools"]["Agent:research"], 1)
        self.assertTrue(r.get("_fresh_review"))

    def test_04_nested_heredoc_and_list_cmd_with_dollar0(self):
        r_hd = EX.new_row("claude", "/x/s.jsonl")
        EX.tool_call(r_hd, "Bash", {"command": "bash -lc \"cat <<'EOF'\ncodex exec 'Review the diff read-only'\nEOF\""})
        self.assertFalse(r_hd.get("_fresh_review"))

        r_lst = EX.new_row("claude", "/x/s.jsonl")
        EX.shell_command(r_lst, ["bash", "-lc", "pytest -q", "bash"])
        self.assertEqual(r_lst["tools"]["bash:test"], 1)

    def test_05_is_skill_file_and_edited_path_dedup(self):
        r = EX.new_row("agy", "/x/s.jsonl")
        r["cwd"] = "/repo"
        EX.tool_call(r, "view_file", {"AbsolutePath": "/repo/tools/agent-skills/demo/SKILL.md", "IsSkillFile": True})
        EX.tool_call(r, "edit_file", {"Path": "src/app.py"})
        EX.tool_call(r, "edit_file", {"Path": "./src/app.py"})
        EX.tool_call(r, "edit_file", {"Path": "/repo/src/app.py"})
        out = EX.finish(r)
        self.assertEqual(out["tools"]["Skill:demo"], 1)
        self.assertEqual(out["edited_files"], 1)


if __name__ == "__main__":
    unittest.main()
