"""Tests for live watch HTML refresh, milestone gaps, --run placement, find hints,
close step guard, reopen, idempotent sync, show --compact-pointer, live Panel open,
and R1-01..R1-08 concurrency/validation/rollback regressions."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import dispatch_board as board
from test_dispatch_board import BoardTestCase, write_jsonl


class BoardLiveAndSyncTests(BoardTestCase):
    def init_run_cli(self, run_id: str = "live1", objective: str = "测试看板可靠性") -> str:
        code, out, err = self.run_cli("init", "--objective", objective, "--run-id", run_id,
                                      "--coordinator-session", "coord-sess")
        self.assertEqual(code, 0, err)
        return out.strip()

    # 1. watch() updates HTML board when stream changes / finishes, skips if closed
    def test_watch_updates_html_on_stream_change_and_skips_closed(self):
        rd = self.init_run_cli("w1")
        stream = os.path.join(rd, "A.jsonl")
        write_jsonl(stream, [{"type": "assistant", "message": {"content": [{"type": "text", "text": "刚开始改代码"}]}}])
        code, _, err = self.run_cli("--run", rd, "lane", "add", "--id", "A", "--title", "卡片",
                                    "--account", "claude:003", "--output", stream, "--state", "working")
        self.assertEqual(code, 0, err)
        page_path = board.board_path(rd)
        before_html = Path(page_path).read_text(encoding="utf-8")
        self.assertIn("刚开始改代码", before_html)
        self.assertNotIn("待主控 AI 汇总", before_html)

        def finish_stream(_seconds):
            write_jsonl(stream, [
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "跑完测试了"}]}},
                {"type": "result", "subtype": "success", "session_id": "s-w1", "total_cost_usd": 1.25,
                 "result": "OUTCOME: succeeded\n\n看板自动刷新已修好。"},
            ])

        with mock.patch.object(board.time, "sleep", side_effect=finish_stream):
            code, out, err = self.run_cli("--run", rd, "watch", "--timeout", "60", "--interval", "1")
        self.assertEqual(code, 0, err)
        self.assertIn("卡片: finished", out)
        after_html = Path(page_path).read_text(encoding="utf-8")
        self.assertIn("待主控 AI 汇总", after_html)
        self.assertIn("看板自动刷新已修好", after_html)

        # Closed run must not be overwritten by watch
        run = board.load_run(rd)
        run["state"] = "closed"
        board.atomic_write(os.path.join(rd, board.LEDGER),
                           json.dumps({k: v for k, v in run.items() if k != "_dir"}, ensure_ascii=False))
        clock = iter(range(0, 1000, 20))
        with mock.patch.object(board, "write_board") as wb, \
                mock.patch.object(board.time, "sleep"), \
                mock.patch.object(board.time, "time", side_effect=lambda: next(clock)):
            code, _, _ = self.run_cli("--run", rd, "watch", "--timeout", "10", "--interval", "1")
        self.assertEqual(code, 0)
        wb.assert_not_called()

    def test_watch_ignores_transient_oserror_when_writing_board(self):
        rd = self.init_run_cli("w2")
        stream = os.path.join(rd, "A.jsonl")
        write_jsonl(stream, [{"type": "assistant", "message": {"content": [{"type": "text", "text": "在写"}]}}])
        self.run_cli("--run", rd, "lane", "add", "--id", "A", "--title", "卡片", "--output", stream, "--state", "working")

        def finish(_seconds):
            write_jsonl(stream, [{"type": "result", "subtype": "success", "result": "完成。"}])

        with mock.patch.object(board, "write_board", side_effect=OSError("disk full")), \
                mock.patch.object(board.time, "sleep", side_effect=finish):
            code, out, _ = self.run_cli("--run", rd, "watch", "--timeout", "60", "--interval", "1")
        self.assertEqual(code, 0)
        self.assertIn("卡片: finished", out)

    # R1-02: watch + close race must never overwrite archived/closed board or recreate runs/<id>
    def test_r1_02_watch_cannot_overwrite_closed_board_on_concurrent_close(self):
        rd = self.init_run_cli("race1")
        stream = os.path.join(rd, "A.jsonl")
        write_jsonl(stream, [{"type": "assistant", "message": {"content": [{"type": "text", "text": "进行中"}]}}])
        self.run_cli("--run", rd, "lane", "add", "--id", "A", "--title", "卡片", "--output", stream, "--state", "working")
        page_path = board.board_path(rd)

        # Simulate close happening right after watch's current() derives a stale active view,
        # right before watch enters board_lock to refresh_board().
        real_board_lock = board.board_lock
        closed_once = {"done": False}
        derive_calls = {"n": 0}
        real_derive = board.derive

        def trigger_close_before_second_lock(target_dir):
            if derive_calls["n"] >= 2 and not closed_once["done"]:
                closed_once["done"] = True
                # Close the run completely while watch holds a stale pre-lock view
                code, _, err = self.run_cli("--run", rd, "close")
                self.assertEqual(code, 0, err)
            return real_board_lock(target_dir)

        def counting_derive(*a, **kw):
            derive_calls["n"] += 1
            return real_derive(*a, **kw)

        def finish(_seconds):
            write_jsonl(stream, [{"type": "result", "subtype": "success", "result": "好了。"}])

        with mock.patch.object(board, "derive", side_effect=counting_derive), \
                mock.patch.object(board, "board_lock", side_effect=trigger_close_before_second_lock), \
                mock.patch.object(board.time, "sleep", side_effect=finish):
            code, _, _ = self.run_cli("--run", rd, "watch", "--timeout", "60", "--interval", "1")
        self.assertEqual(code, 0)
        # Closed board MUST remain intact and runs/<id> must NOT be recreated
        self.assertIn("本次任务已结束", Path(page_path).read_text(encoding="utf-8"))
        self.assertFalse(os.path.exists(rd))

    # 2. is_milestone() writes HTML for wait add, wait set --stage, lane set --note, grant add, and uses live sessions
    def test_is_milestone_gaps_and_live_sessions_in_save_run(self):
        rd = self.init_run_cli("m-gaps")
        page = board.board_path(rd)
        self.run_cli("--run", rd, "lane", "add", "--id", "L1", "--title", "主任务", "--state", "working", "--session", "sess-1")

        # wait add
        self.run_cli("--run", rd, "wait", "add", "--id", "W1", "--title", "部署测试环境", "--stage", "拉镜像")
        self.assertIn("部署测试环境", Path(page).read_text(encoding="utf-8"))
        self.assertIn("拉镜像", Path(page).read_text(encoding="utf-8"))

        # wait set --stage
        self.run_cli("--run", rd, "wait", "set", "--id", "W1", "--stage", "构建前端中")
        self.assertIn("构建前端中", Path(page).read_text(encoding="utf-8"))

        # lane set --note + live sessions passed to save_run
        live_sessions = {"sessions": [{"sessionId": "sess-1", "status": "busy", "accountLabel": "Claude 003"}]}
        with mock.patch.object(board.SESSION_READER, "read", return_value=live_sessions) as reader:
            code, _, err = self.run_cli("--run", rd, "lane", "set", "--id", "L1", "--note", "正在跑集成测试")
        self.assertEqual(code, 0, err)
        self.assertEqual(reader.call_count, 1)  # read once, shared between save_run and final derive
        html_text = Path(page).read_text(encoding="utf-8")
        self.assertIn("正在跑集成测试", html_text)
        self.assertIn("Claude 003", html_text)

        # grant add
        self.run_cli("--run", rd, "grant", "add", "--scope", "部署到 test", "--words", "以后直接部署")
        self.assertIn("以后直接部署", Path(page).read_text(encoding="utf-8"))

    # 3. --run works both before and after subcommands
    def test_run_flag_accepted_before_and_after_subcommands(self):
        rd = self.init_run_cli("pos1")
        self.init_run_cli("pos2")

        code, _, err = self.run_cli("step", "add", "--run", rd, "--id", "S1", "--title", "设计", "--state", "working")
        self.assertEqual(code, 0, err)
        code, _, err = self.run_cli("--run", rd, "step", "set", "--id", "S1", "--state", "done")
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("show", "--line", "--run", rd)
        self.assertEqual(code, 0, err)
        self.assertIn("目前没有正在跑的任务", out)
        code, _, err = self.run_cli("lane", "add", "--run", rd, "--id", "L1", "--title", "实现", "--state", "done", "--summary", "完成。")
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("show", "--all")
        self.assertEqual(code, 0, err)
        self.assertIn("pos1", out)
        self.assertIn("pos2", out)

    # 4. find() error lists existing IDs with their states
    def test_find_error_lists_existing_ids(self):
        rd = self.init_run_cli("find1")
        self.run_cli("--run", rd, "step", "add", "--id", "P0", "--title", "调研", "--state", "done")
        self.run_cli("--run", rd, "step", "add", "--id", "P2", "--title", "验收", "--state", "queued")
        code, _, err = self.run_cli("--run", rd, "step", "set", "--id", "P1", "--state", "done")
        self.assertEqual(code, 2)
        self.assertIn("no Step with id P1", err)
        self.assertIn("existing: P0(done), P2(queued)", err)

    # 5. close refuses unfinished steps without --force and succeeds with --force or all done
    def test_close_checks_unfinished_steps(self):
        rd = self.init_run_cli("cls1")
        self.run_cli("--run", rd, "step", "add", "--id", "S1", "--title", "开发", "--state", "done")
        self.run_cli("--run", rd, "step", "add", "--id", "S2", "--title", "验收", "--state", "queued")
        code, _, err = self.run_cli("--run", rd, "close")
        self.assertEqual(code, 2)
        self.assertIn("步骤 S2(queued)", err)

        self.run_cli("--run", rd, "step", "set", "--id", "S2", "--state", "done")
        code, out, err = self.run_cli("--run", rd, "close")
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isdir(out.strip()))

        rd2 = self.init_run_cli("cls2")
        self.run_cli("--run", rd2, "step", "add", "--id", "S1", "--title", "未完", "--state", "working")
        code, out, err = self.run_cli("--run", rd2, "close", "--force")
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isdir(out.strip()))

    # 6. reopen restores archived run, rewrites paths, updates registry & session-index & HTML
    def test_reopen_restores_archive_paths_registry_index_and_board(self):
        rd = self.init_run_cli("reo1")
        stream = os.path.join(rd, "L1.jsonl")
        log = os.path.join(rd, "deploy.log")
        art = os.path.join(rd, "shot.png")
        write_jsonl(stream, [{"type": "result", "subtype": "success", "session_id": "worker-reo1", "result": "好了。"}])
        Path(log).write_text("ok\n", encoding="utf-8")
        Path(art).write_bytes(b"PNG")
        self.run_cli("--run", rd, "lane", "add", "--id", "L1", "--title", "任务1", "--output", stream, "--state", "done", "--summary", "好了。")
        self.run_cli("--run", rd, "wait", "add", "--id", "W1", "--title", "部署", "--log", log)
        self.run_cli("--run", rd, "wait", "set", "--id", "W1", "--state", "done")
        self.run_cli("--run", rd, "artifact", "add", "--lane", "L1", "--path", art, "--label", "截图")

        code, arch_out, err = self.run_cli("--run", rd, "close")
        self.assertEqual(code, 0, err)
        archive_dir = arch_out.strip()
        self.assertFalse(os.path.exists(rd))
        self.assertIn("本次任务已结束", Path(board.board_path(archive_dir)).read_text(encoding="utf-8"))

        code, active_out, err = self.run_cli("reopen", "--id", "reo1")
        self.assertEqual(code, 0, err)
        restored = active_out.strip()
        self.assertEqual(os.path.realpath(restored), os.path.realpath(rd))
        self.assertFalse(os.path.exists(archive_dir))
        run = board.load_run(restored)
        self.assertEqual(run["state"], "active")
        self.assertTrue(run["lanes"][0]["output"].startswith(restored))
        self.assertTrue(run["waits"][0]["log"].startswith(restored))
        self.assertTrue(run["artifacts"][0]["path"].startswith(restored))

        reg = [r for r in board.load_registry() if r["id"] == "reo1"]
        self.assertEqual(len(reg), 1)
        self.assertEqual(reg[0]["state"], "active")
        self.assertEqual(os.path.realpath(reg[0]["dir"]), os.path.realpath(restored))
        idx = json.loads(Path(board.index_path()).read_text(encoding="utf-8"))
        self.assertIn("coord-sess", idx["sessions"])
        self.assertIn("worker-reo1", idx["sessions"])

        html_text = Path(board.board_path(restored)).read_text(encoding="utf-8")
        self.assertNotIn("本次任务已结束", html_text)

        # Error cases
        code, _, err = self.run_cli("reopen", "--run", restored)
        self.assertEqual(code, 2)
        self.assertIn("is not closed", err)

        code, _, err = self.run_cli("reopen", "--id", "does-not-exist")
        self.assertEqual(code, 2)
        self.assertIn("no archived Run", err)

        code, arch2_out, _ = self.run_cli("--run", restored, "close")
        self.assertEqual(code, 0)
        os.makedirs(restored)
        code, _, err = self.run_cli("reopen", "--run", arch2_out.strip())
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    # R1-03: reopen rollback on atomic_write / write_board / rebuild_index failures + residual recovery
    def test_r1_03_reopen_rolls_back_all_save_stages_and_recovers_residual_dir(self):
        rd = self.init_run_cli("reo-rb")
        stream = os.path.join(rd, "L1.jsonl")
        write_jsonl(stream, [{"type": "result", "subtype": "success", "session_id": "w-rb", "result": "ok"}])
        self.run_cli("--run", rd, "lane", "add", "--id", "L1", "--title", "任务", "--output", stream, "--state", "done", "--summary", "ok")

        # 1) Inject failures at each stage of save_run: atomic_write (ledger), write_board, rebuild_index
        real_atomic_write = board.atomic_write

        def fail_ledger_write(path, text):
            if os.path.basename(path) == board.LEDGER:
                raise OSError("ledger write failed")
            return real_atomic_write(path, text)

        for label, target, side_effect in (
            ("atomic_write", "atomic_write", fail_ledger_write),
            ("write_board", "write_board", OSError("board write failed")),
            ("rebuild_index", "rebuild_index", OSError("index write failed")),
        ):
            code, arch_out, err = self.run_cli("--run", rd, "close")
            self.assertEqual(code, 0, f"{label}: {err}")
            archive_dir = arch_out.strip()

            with mock.patch.object(board, target, side_effect=side_effect):
                with self.assertRaises(OSError):
                    board.reopen_run(archive_dir)

            # After rollback: archive_dir intact with state="closed", active dir gone, registry closed -> archive_dir
            self.assertTrue(os.path.isdir(archive_dir), label)
            self.assertFalse(os.path.exists(rd), label)
            rolled = board.load_run(archive_dir)
            self.assertEqual(rolled["state"], "closed", label)
            self.assertTrue(rolled["lanes"][0]["output"].startswith(archive_dir), label)
            reg_after_rb = [r for r in board.load_registry() if r["id"] == "reo-rb"]
            self.assertEqual(len(reg_after_rb), 1, label)
            self.assertEqual(reg_after_rb[0]["state"], "closed", label)
            self.assertEqual(os.path.realpath(reg_after_rb[0]["dir"]), os.path.realpath(archive_dir), label)

            # Clear fault and retry exact same reopen -> 100% consistent
            code, out, err = self.run_cli("reopen", "--id", "reo-rb")
            self.assertEqual(code, 0, f"{label} retry: {err}")
            self.assertEqual(os.path.realpath(out.strip()), os.path.realpath(rd), label)
            reopened = board.load_run(rd)
            self.assertEqual(reopened["state"], "active", label)
            self.assertTrue(reopened["lanes"][0]["output"].startswith(rd), label)
            reg_ok = [r for r in board.load_registry() if r["id"] == "reo-rb"]
            self.assertEqual(len(reg_ok), 1, label)
            self.assertEqual(reg_ok[0]["state"], "active", label)
            self.assertEqual(os.path.realpath(reg_ok[0]["dir"]), os.path.realpath(rd), label)
            idx_ok = json.loads(Path(board.index_path()).read_text(encoding="utf-8"))
            self.assertIn("w-rb", idx_ok["sessions"], label)
            self.assertNotIn("本次任务已结束", Path(board.board_path(rd)).read_text(encoding="utf-8"), label)

        # 2) Simulate hard crash (SIGKILL) between shutil.move and save_run:
        # directory sits at runs/<id> while run.json still has state="closed" and archive/ paths
        code, arch2_out, err = self.run_cli("--run", rd, "close")
        self.assertEqual(code, 0, err)
        archive2 = arch2_out.strip()
        shutil.move(archive2, rd)
        self.assertEqual(board.load_run(rd)["state"], "closed")
        self.assertIn("/archive/", board.load_run(rd)["lanes"][0]["output"])

        # Reopen recovers it idempotently by --id
        code, out, err = self.run_cli("reopen", "--id", "reo-rb")
        self.assertEqual(code, 0, err)
        self.assertEqual(os.path.realpath(out.strip()), os.path.realpath(rd))
        recovered = board.load_run(rd)
        self.assertEqual(recovered["state"], "active")
        self.assertTrue(recovered["lanes"][0]["output"].startswith(rd))
        reg = [r for r in board.load_registry() if r["id"] == "reo-rb"]
        self.assertEqual(len(reg), 1)
        self.assertEqual(reg[0]["state"], "active")
        idx = json.loads(Path(board.index_path()).read_text(encoding="utf-8"))
        self.assertIn("w-rb", idx["sessions"])
        self.assertNotIn("本次任务已结束", Path(board.board_path(rd)).read_text(encoding="utf-8"))

    # 7. sync idempotently upserts everything & enforces hard limits
    def test_sync_idempotent_batch_upsert_and_hard_limits(self):
        rd = self.init_run_cli("sync1")
        summary_file = os.path.join(rd, "L1-summary.md")
        Path(summary_file).write_text("OUTCOME: succeeded\n\n批量同步已跑通。", encoding="utf-8")
        art_file = os.path.join(rd, "demo.png")
        Path(art_file).write_bytes(b"PNG")
        payload = {
            "steps": [
                {"id": "S1", "title": "实现", "state": "working", "note": "刚开工"},
                {"id": "S2", "title": "审查", "state": "queued"},
            ],
            "lanes": [
                {"id": "L1", "title": "核心模块", "role": "write", "account": "claude:001", "pool": "claude:001",
                 "owns": "src/core/**", "output": "L1.jsonl", "state": "working"},
            ],
            "waits": [
                {"id": "W1", "title": "构建检查", "stage": "编译中", "log": "build.log"},
            ],
            "decisions": [
                {"what": "同步接口", "choice": "单次 sync", "why": "减少上下文轮次", "options": "逐条命令"},
            ],
            "commits": [
                {"repo": self.root, "hash": "abc1234", "subject": "feat: add sync"},
            ],
            "artifacts": [
                {"lane": "L1", "path": art_file, "label": "效果图"},
            ],
            "asks": [
                {"id": "A1", "question": "继续吗？", "recommend": "继续", "evidence": "测试全过", "blocks": "收尾"},
            ],
        }
        payload_file = os.path.join(rd, "sync.json")
        Path(payload_file).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        code, out, err = self.run_cli("--run", rd, "sync", "--file", payload_file)
        self.assertEqual(code, 0, err)
        self.assertIn("正在忙：1 个任务在做", out)
        self.assertIn("watch --timeout 600", out)

        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload, ensure_ascii=False))):
            code, _, err = self.run_cli("sync", "--run", rd)
        self.assertEqual(code, 0, err)
        run = board.load_run(rd)
        self.assertEqual(len(run["steps"]), 2)
        self.assertEqual(len(run["lanes"]), 1)
        self.assertEqual(len(run["waits"]), 1)
        self.assertEqual(len(run["decisions"]), 1)
        self.assertEqual(len(run["commits"]), 1)
        self.assertEqual(len(run["artifacts"]), 1)
        self.assertEqual(len(run["asks"]), 1)

        # Hard limit: overlapping --owns is refused and does not mutate ledger
        overlap = {
            "lanes": [
                {"id": "L2", "title": "冲突写手", "role": "write", "owns": "src/core/util.py", "state": "working"}
            ]
        }
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(overlap))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 2)
        self.assertIn("overlaps", err)
        self.assertEqual(len(board.load_run(rd)["lanes"]), 1)

        # Hard limit: round 4 is refused
        round4 = {"lanes": [{"id": "L1", "round": 4, "output": "L1-4.jsonl"}]}
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(round4))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 2)
        self.assertIn("round 4", err)

        # Unknown top-level key is rejected
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps({"bogus": []}))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 2)
        self.assertIn("unknown sync keys", err)

        # Update existing step, lane (with summary_file), wait, and answer ask in one sync
        update = {
            "steps": [{"id": "S1", "state": "done"}],
            "lanes": [{"id": "L1", "state": "done", "summary_file": summary_file}],
            "waits": [{"id": "W1", "state": "done"}],
            "asks": [{"id": "A1", "answer": "按推荐"}],
        }
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(update))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 0, err)
        run = board.load_run(rd)
        self.assertEqual(run["steps"][0]["state"], "done")
        self.assertEqual(run["lanes"][0]["state"], "done")
        self.assertIn("批量同步已跑通", run["lanes"][0]["summary"])
        self.assertEqual(run["waits"][0]["state"], "done")
        self.assertEqual(run["asks"][0]["state"], "answered")

    # R1-01: sync executes on deepcopy, validates all field types & enums atomically without mutating ledger
    def test_r1_01_sync_strict_validation_and_atomic_rollback(self):
        rd = self.init_run_cli("val1")
        self.run_cli("--run", rd, "step", "add", "--id", "S1", "--title", "初始", "--state", "queued")
        ledger_before = Path(os.path.join(rd, board.LEDGER)).read_text(encoding="utf-8")
        html_before = Path(board.board_path(rd)).read_text(encoding="utf-8")

        bad_payloads = [
            # Valid step change paired with invalid lane after type (dict instead of list/str)
            {"steps": [{"id": "S1", "state": "done"}], "lanes": [{"id": "L1", "after": {"bad": 1}}]},
            # Invalid lane owns element type
            {"steps": [{"id": "S1", "state": "done"}], "lanes": [{"id": "L1", "owns": [123]}]},
            # Invalid lane title type
            {"lanes": [{"id": "L1", "title": ["not-a-str"]}]},
            # Invalid wait state enum
            {"steps": [{"id": "S1", "state": "done"}], "waits": [{"id": "W1", "title": "x", "state": "bogus"}]},
            # Invalid ask outward type (string instead of bool)
            {"asks": [{"id": "A1", "question": "q", "recommend": "r", "evidence": "e", "blocks": "b", "outward": "yes"}]},
            # Invalid step state enum
            {"steps": [{"id": "S1", "state": "finished"}]},
            # Invalid lane cost (bool or NaN/string)
            {"lanes": [{"id": "L1", "cost": True}]},
            {"lanes": [{"id": "L1", "cost": "1.5"}]},
        ]
        for payload in bad_payloads:
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, err = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2, f"expected failure for {payload}")
            self.assertTrue(err.strip(), payload)
            # Ledger and HTML completely untouched
            self.assertEqual(Path(os.path.join(rd, board.LEDGER)).read_text(encoding="utf-8"), ledger_before)
            self.assertEqual(Path(board.board_path(rd)).read_text(encoding="utf-8"), html_before)

    # R1-04: new Lane (via CLI lane add OR sync) cannot bypass 1..MAX_ROUNDS
    def test_r1_04_new_lane_cannot_bypass_round_bounds(self):
        rd = self.init_run_cli("rnd1")
        for bad_round in ("0", "-1", "4"):
            code, _, err = self.run_cli("--run", rd, "lane", "add", "--id", f"L{bad_round}", "--round", bad_round)
            self.assertEqual(code, 2, bad_round)
            self.assertTrue(err.strip())
        self.assertEqual(board.load_run(rd)["lanes"], [])

        for bad_round in (0, -2, 4, True):
            payload = {"steps": [{"id": "S1", "title": "不应该写入", "state": "working"}],
                       "lanes": [{"id": "L1", "title": "坏轮次", "round": bad_round}]}
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, _ = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2, bad_round)
        run = board.load_run(rd)
        self.assertEqual(run["lanes"], [])
        self.assertEqual(run.get("steps", []), [])

    # R1-05: sync self-review check learns sessions from streams and is order-independent (both collision & valid swap)
    def test_r1_05_sync_self_review_stream_sessions_and_order_independence(self):
        # (1) Same session learned from .jsonl streams is caught and rejected
        rd_stream = self.init_run_cli("rev-stream")
        w_log = os.path.join(rd_stream, "W1.jsonl")
        r_log = os.path.join(rd_stream, "R1.jsonl")
        write_jsonl(w_log, [{"type": "system", "subtype": "init", "session_id": "stream-same"}])
        write_jsonl(r_log, [{"type": "system", "subtype": "init", "session_id": "stream-same"}])
        stream_payload = {
            "lanes": [
                {"id": "R1", "title": "审查", "role": "review", "reviews": "W1", "output": w_log, "state": "working"},
                {"id": "W1", "title": "写代码", "role": "write", "output": r_log, "state": "done"},
            ]
        }
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(stream_payload))):
            code, _, err = self.run_cli("--run", rd_stream, "sync")
        self.assertEqual(code, 2)
        self.assertIn("writer's own session", err)
        self.assertEqual(board.load_run(rd_stream)["lanes"], [])

        # (2) Valid swap in same batch: writer s1->s3 & reviewer s2->s1 passes in BOTH array orders
        for idx, swap_lanes in enumerate((
            [{"id": "R1", "session": "s1"}, {"id": "W1", "session": "s3"}],
            [{"id": "W1", "session": "s3"}, {"id": "R1", "session": "s1"}],
        )):
            rd_swap = self.init_run_cli(f"rev-swap-{idx}")
            self.run_cli("--run", rd_swap, "lane", "add", "--id", "W1", "--role", "write", "--session", "s1", "--state", "done")
            self.run_cli("--run", rd_swap, "lane", "add", "--id", "R1", "--role", "review", "--reviews", "W1", "--session", "s2", "--state", "working")
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps({"lanes": swap_lanes}))):
                code, _, err = self.run_cli("--run", rd_swap, "sync")
            self.assertEqual(code, 0, f"order {idx}: {err}")
            lanes_by_id = {l["id"]: l for l in board.load_run(rd_swap)["lanes"]}
            self.assertEqual(lanes_by_id["W1"]["session"], "s3")
            self.assertEqual(lanes_by_id["R1"]["session"], "s1")

        # (3) Final collision in same batch is rejected in BOTH array orders without saving
        for idx, bad_lanes in enumerate((
            [
                {"id": "R1", "title": "审查", "role": "review", "reviews": "W1", "session": "same-sess", "state": "working"},
                {"id": "W1", "title": "写代码", "role": "write", "session": "same-sess", "state": "done"},
            ],
            [
                {"id": "W1", "title": "写代码", "role": "write", "session": "same-sess", "state": "done"},
                {"id": "R1", "title": "审查", "role": "review", "reviews": "W1", "session": "same-sess", "state": "working"},
            ],
        )):
            rd = self.init_run_cli(f"rev-ord-{idx}")
            payload = {"steps": [{"id": "S1", "title": "不应落盘", "state": "working"}], "lanes": bad_lanes}
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, err = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2, idx)
            self.assertIn("writer's own session", err)
            run = board.load_run(rd)
            self.assertEqual(run["lanes"], [])
            self.assertEqual(run.get("steps", []), [])

    # R2-01: replaying identical sync heals Board HTML and session-index after a post-ledger publish failure without moving timestamps
    def test_r2_01_sync_replay_heals_board_and_index_preserving_timestamps(self):
        for label, target in (("write_board", "write_board"), ("rebuild_index", "rebuild_index")):
            rd = self.init_run_cli(f"heal-{label}")
            payload = {
                "lanes": [
                    {"id": "L1", "title": f"任务-{label}", "role": "write", "session": f"sess-{label}", "state": "working"},
                ]
            }
            # First sync writes run.json at t=1_700_000_000, then fails during board or index publish
            with mock.patch.object(board.time, "time", return_value=1_700_000_000.0), \
                    mock.patch.object(board, target, side_effect=OSError(f"{label} boom")), \
                    mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, _ = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2, label)

            saved = board.load_run(rd)
            self.assertEqual(len(saved["lanes"]), 1, label)
            if label == "write_board":
                self.assertNotIn(f"任务-{label}", Path(board.board_path(rd)).read_text(encoding="utf-8"))
            idx_before = json.loads(Path(board.index_path()).read_text(encoding="utf-8"))
            self.assertNotIn(f"sess-{label}", idx_before["sessions"], label)

            # Clear fault and replay exact same sync 1 hour later -> exits 0, heals board + index, preserves timestamps
            with mock.patch.object(board.time, "time", return_value=1_700_003_600.0), \
                    mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, err = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 0, f"{label}: {err}")
            after = board.load_run(rd)
            self.assertEqual(after["updated_at"], saved["updated_at"], label)
            self.assertEqual(after["lanes"][0]["updated_at"], saved["lanes"][0]["updated_at"], label)
            self.assertIn(f"任务-{label}", Path(board.board_path(rd)).read_text(encoding="utf-8"), label)
            idx_after = json.loads(Path(board.index_path()).read_text(encoding="utf-8"))
            self.assertIn(f"sess-{label}", idx_after["sessions"], label)

    # R2-02: sync API budget check is order-independent when existing Lane cost update and new API Lane share a batch
    def test_r2_02_sync_api_budget_check_is_order_independent(self):
        for idx, lanes_order in enumerate((
            [
                {"id": "L1", "cost": 5.0},
                {"id": "L2", "title": "新任务", "role": "write", "billing": "api", "state": "working"},
            ],
            [
                {"id": "L2", "title": "新任务", "role": "write", "billing": "api", "state": "working"},
                {"id": "L1", "cost": 5.0},
            ],
        )):
            code, out, err = self.run_cli("init", "--objective", "预算测试", "--run-id", f"bud-{idx}", "--budget-usd", "5")
            self.assertEqual(code, 0, err)
            rd = out.strip()
            self.assertEqual(
                self.run_cli("--run", rd, "lane", "add", "--id", "L1", "--title", "已完成", "--billing", "api", "--state", "done", "--summary", "done")[0],
                0,
            )
            ledger_before = Path(os.path.join(rd, board.LEDGER)).read_text(encoding="utf-8")

            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps({"lanes": lanes_order}))):
                code, _, err = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2, f"order {idx}")
            self.assertIn("budget", err)
            self.assertEqual(Path(os.path.join(rd, board.LEDGER)).read_text(encoding="utf-8"), ledger_before, idx)

    # R1-07: idempotent sync replay preserves updated_at / answered_at timestamps
    def test_r1_07_sync_replay_preserves_timestamps(self):
        rd = self.init_run_cli("ts1")
        payload = {
            "steps": [{"id": "S1", "title": "开发", "state": "working", "note": "n1"}],
            "lanes": [{"id": "L1", "title": "任务", "role": "write", "owns": ["src/a.py"], "output": "L1.jsonl", "state": "working"}],
            "waits": [{"id": "W1", "title": "部署", "stage": "s1", "log": "w1.log"}],
            "asks": [{"id": "A1", "question": "q", "recommend": "r", "evidence": "e", "blocks": "b", "answer": "ok"}],
        }
        with mock.patch.object(board.time, "time", return_value=1_700_000_000.0):
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
                code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 0, err)
        first = board.load_run(rd)

        # Replay identical payload 1 hour later (including comma-string owns): timestamps MUST NOT move
        replay = dict(payload)
        replay["lanes"] = [dict(payload["lanes"][0], owns="src/a.py")]
        with mock.patch.object(board.time, "time", return_value=1_700_003_600.0):
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(replay))):
                code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 0, err)
        second = board.load_run(rd)
        self.assertEqual(second["updated_at"], first["updated_at"])
        self.assertEqual(second["lanes"][0]["updated_at"], first["lanes"][0]["updated_at"])
        self.assertEqual(second["waits"][0]["updated_at"], first["waits"][0]["updated_at"])
        self.assertEqual(second["asks"][0]["answered_at"], first["asks"][0]["answered_at"])

    # R1-08: sync updates open Ask fields in place, validates completeness, and blocks editing answered Asks
    def test_r1_08_sync_open_ask_update_and_answered_ask_guard(self):
        rd = self.init_run_cli("ask-upd")
        create = {"asks": [{"id": "A1", "question": "原问题", "recommend": "原建议", "evidence": "原依据", "blocks": "原阻塞"}]}
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(create))):
            self.assertEqual(self.run_cli("--run", rd, "sync")[0], 0)

        # Update open Ask in place
        edit_open = {"asks": [{"id": "A1", "question": "修正后的问题", "recommend": "新建议", "evidence": "新依据"}]}
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(edit_open))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 0, err)
        ask = board.load_run(rd)["asks"][0]
        self.assertEqual(ask["state"], "open")
        self.assertEqual(ask["question"], "修正后的问题")
        self.assertEqual(ask["recommend"], "新建议")
        self.assertEqual(ask["blocks"], "原阻塞")

        # Switching open Ask to outward without recipient/channel/draft is rejected
        bad_outward = {"asks": [{"id": "A1", "outward": True}]}
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(bad_outward))):
            code, _, err = self.run_cli("--run", rd, "sync")
        self.assertEqual(code, 2)
        self.assertIn("--recipient", err)

        # Answer A1
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps({"asks": [{"id": "A1", "answer": "按新建议"}]}))):
            self.assertEqual(self.run_cli("--run", rd, "sync")[0], 0)

        # Idempotent replay with same answer succeeds
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps({"asks": [{"id": "A1", "answer": "按新建议"}]}))):
            self.assertEqual(self.run_cli("--run", rd, "sync")[0], 0)

        # Modifying an answered Ask (either question or answer) is refused
        for bad in ({"asks": [{"id": "A1", "question": "篡改已答问题"}]},
                    {"asks": [{"id": "A1", "answer": "改成别的答复"}]}):
            with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(bad))):
                code, _, err = self.run_cli("--run", rd, "sync")
            self.assertEqual(code, 2)
            self.assertIn("already answered", err)

    # 8. show --compact-pointer outputs <=3 concise lines and writes no files
    def test_show_compact_pointer(self):
        rd = self.init_run_cli("ptr1")
        self.run_cli("--run", rd, "step", "add", "--id", "S1", "--title", "开发", "--state", "done")
        self.run_cli("--run", rd, "step", "add", "--id", "S2", "--title", "测试", "--state", "working")
        self.run_cli("--run", rd, "lane", "add", "--id", "L1", "--title", "任务", "--state", "working")
        self.run_cli("--run", rd, "ask", "add", "--id", "A1", "--question", "q", "--recommend", "r", "--evidence", "e", "--blocks", "b")

        with mock.patch.object(board, "write_board") as wb:
            code, out, err = self.run_cli("--run", rd, "show", "--compact-pointer")
        self.assertEqual(code, 0, err)
        wb.assert_not_called()
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("Run ptr1 (active)", lines[0])
        self.assertIn(rd, lines[0])
        self.assertIn("Steps: S2(working)", lines[1])
        self.assertIn("Lanes: L1(working)", lines[1])
        self.assertIn("Asks: A1", lines[1])
        self.assertIn("sync", lines[2])

    # 9 & R1-06. open probes /api/health (app=='sideby') + HEAD /runs/<id> (200 text/html), else static fallback
    def test_open_prefers_live_panel_and_falls_back_to_static_html(self):
        rd = self.init_run_cli("open1")

        def make_conn(status: int, ctype: str, body: bytes = b""):
            resp = mock.Mock(status=status)
            resp.read.return_value = body
            resp.getheader.side_effect = lambda name, default=None: ctype if name.lower() == "content-type" else default
            conn = mock.Mock()
            conn.getresponse.return_value = resp
            return conn

        # Case 1: healthy sideby + HEAD 200 text/html -> opens live Panel URL
        health_conn = make_conn(200, "application/json", b'{"app":"sideby","version":"0.49.0"}')
        head_conn = make_conn(200, "text/html; charset=utf-8")
        with mock.patch.dict(os.environ, {"SIDEBY_PANEL_PORT": "18888"}), \
                mock.patch.object(board.http.client, "HTTPConnection", side_effect=[health_conn, head_conn]) as conn_cls, \
                mock.patch.object(board, "open_board", return_value="orca") as ob:
            code, out, err = self.run_cli("--run", rd, "open")
        self.assertEqual(code, 0, err)
        self.assertEqual(conn_cls.call_count, 2)
        health_conn.request.assert_called_once_with("GET", board.SIDEBY_HEALTH_PATH)
        head_conn.request.assert_called_once_with("HEAD", "/runs/open1")
        ob.assert_called_once_with(f"http://127.0.0.1:{18888}/runs/open1")
        self.assertIn("已在 Orca 浏览器里打开实时看板", out)

        # Case 2: non-sideby local server on same port -> falls back to static HTML
        other_app_conn = make_conn(200, "application/json", b'{"app":"other-service"}')
        with mock.patch.object(board.http.client, "HTTPConnection", side_effect=[other_app_conn]), \
                mock.patch.object(board, "open_board", return_value="orca") as ob:
            code, out, err = self.run_cli("--run", rd, "open")
        self.assertEqual(code, 0, err)
        ob.assert_called_once_with(board.board_path(rd))
        self.assertIn("已在 Orca 浏览器里打开静态看板", out)

        # Case 3: sideby Panel returns 200 JSON (non-HTML) on /runs/<id> -> falls back to static HTML
        health_conn2 = make_conn(200, "application/json", b'{"app":"sideby"}')
        json_head_conn = make_conn(200, "application/json")
        with mock.patch.object(board.http.client, "HTTPConnection", side_effect=[health_conn2, json_head_conn]), \
                mock.patch.object(board, "open_board", return_value="browser") as ob:
            code, out, err = self.run_cli("--run", rd, "open")
        self.assertEqual(code, 0, err)
        ob.assert_called_once_with(board.board_path(rd))
        self.assertIn("已在系统浏览器打开静态看板", out)

        # Case 4: older sideby returns 404 on /runs/<id> -> falls back to static HTML
        health_conn3 = make_conn(200, "application/json", b'{"app":"sideby"}')
        not_found_conn = make_conn(404, "text/html")
        with mock.patch.object(board.http.client, "HTTPConnection", side_effect=[health_conn3, not_found_conn]), \
                mock.patch.object(board, "open_board", return_value="browser") as ob:
            code, out, err = self.run_cli("--run", rd, "open")
        self.assertEqual(code, 0, err)
        ob.assert_called_once_with(board.board_path(rd))
        self.assertIn("已在系统浏览器打开静态看板", out)

        # open_board itself handles http://127.0.0.1:... cleanly in both Orca and system browser
        calls = []
        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout='{"ok": true}', stderr="")

        with mock.patch.object(board, "orca_reachable", return_value=True), \
                mock.patch.object(board.subprocess, "run", side_effect=fake_run):
            self.assertEqual(board.open_board(f"http://127.0.0.1:{board.DEFAULT_SIDEBY_PANEL_PORT}/runs/open1"), "orca")
        self.assertEqual(calls[1], ["orca", "tab", "create", "--url", f"http://127.0.0.1:{board.DEFAULT_SIDEBY_PANEL_PORT}/runs/open1", "--json"])

        calls.clear()
        with mock.patch.object(board, "orca_reachable", return_value=False), \
                mock.patch.object(board.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(board.sys, "platform", "darwin"):
            self.assertEqual(board.open_board(f"http://127.0.0.1:{board.DEFAULT_SIDEBY_PANEL_PORT}/runs/open1"), "browser")
        self.assertEqual(calls[0], ["open", f"http://127.0.0.1:{board.DEFAULT_SIDEBY_PANEL_PORT}/runs/open1"])

        # Case 5: connection refused -> falls back to static HTML
        with mock.patch.object(board.http.client, "HTTPConnection", side_effect=OSError("refused")), \
                mock.patch.object(board, "open_board", return_value="browser") as ob:
            code, out, err = self.run_cli("--run", rd, "open")
        self.assertEqual(code, 0, err)
        ob.assert_called_once_with(board.board_path(rd))
        self.assertIn("已在系统浏览器打开静态看板", out)

    # Round-3 micro-fixes: R1-03 (crash/ENOSPC recovery), R1-05 (no post-validation re-learn),
    # R2-02 (same-batch subscription->api billing switch), R3-01 (reopen serialization)
    def test_r3_microfixes_reopen_crash_recovery_and_sync_invariants(self):
        # 1. R1-03: crash after ledger written active while registry still closed -> reopen --id recovers cleanly
        rd = self.init_run_cli("reopen-crash")
        self.assertEqual(self.run_cli("--run", rd, "close")[0], 0)
        arch = board.archive_of(rd)
        # Simulate move + ledger written active before process died prior to register()
        os.rename(arch, rd)
        data = board.load_run(rd)
        data["state"] = "active"
        Path(os.path.join(rd, board.LEDGER)).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, out, err = self.run_cli("reopen", "--id", "reopen-crash")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), os.path.abspath(rd))
        reg = next(r for r in board.load_registry() if r["id"] == "reopen-crash")
        self.assertEqual(reg["state"], "active")
        self.assertEqual(reg["dir"], os.path.abspath(rd))
        self.assertFalse(os.path.exists(arch))

        # 2. R3-01: second reopen after already active exits 2 and never leaves an archive dir behind
        code2, _, err2 = self.run_cli("reopen", "--id", "reopen-crash")
        self.assertEqual(code2, 2)
        self.assertFalse(os.path.exists(arch))
        self.assertEqual(self.run_cli("--run", rd, "close")[0], 0)

        # 3. R2-02: same-batch create as subscription then switch same ID to api respects exhausted budget
        code, out, err = self.run_cli("init", "--objective", "预算切换", "--run-id", "bud-switch", "--budget-usd", "5")
        self.assertEqual(code, 0, err)
        rd2 = out.strip()
        self.assertEqual(
            self.run_cli("--run", rd2, "lane", "add", "--id", "L1", "--title", "已用完", "--billing", "api", "--cost", "5", "--state", "done", "--summary", "done")[0],
            0,
        )
        payload = {
            "lanes": [
                {"id": "L2", "title": "先订阅", "role": "write", "billing": "subscription", "state": "working"},
                {"id": "L2", "billing": "api"},
            ]
        }
        with mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload))):
            code, _, err = self.run_cli("--run", rd2, "sync")
        self.assertEqual(code, 2)
        self.assertIn("budget", err)
        self.assertEqual(len(board.load_run(rd2)["lanes"]), 1)

        # 4. R1-05: save_run(learn=False) from sync does not re-read streams after check_lane_rules
        rd3 = self.init_run_cli("sync-nolearn")
        w_out = os.path.join(rd3, "W.jsonl")
        r_out = os.path.join(rd3, "R.jsonl")
        write_jsonl(w_out, [{"type": "system", "subtype": "init", "session_id": "s-w"}])
        write_jsonl(r_out, [{"type": "system", "subtype": "init", "session_id": "s-r"}])
        orig_learn = board.learn_sessions
        calls = []
        def spy_learn(d, r):
            calls.append(1)
            return orig_learn(d, r)
        payload3 = {
            "lanes": [
                {"id": "W", "title": "写", "role": "write", "output": w_out, "state": "working"},
                {"id": "R", "title": "审", "role": "review", "reviews": "W", "output": r_out, "state": "working"},
            ]
        }
        with mock.patch.object(board, "learn_sessions", side_effect=spy_learn), \
                mock.patch.object(board.sys, "stdin", io.StringIO(json.dumps(payload3))):
            code, _, err = self.run_cli("--run", rd3, "sync")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
