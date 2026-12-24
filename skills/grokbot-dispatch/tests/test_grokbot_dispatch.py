"""End-to-end tests: every case runs the real CLI against a local mock server and a
temporary HOME, so the real env file, ledger and app cache are never touched."""
import base64
import hashlib
import json
import os
import pwd
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "grokbot-dispatch.py"
SECRET_KEY = "k3y-do-not-print"
SECRET_PATH = "hook-path-do-not-print"
MEDIA_KEY = "media-k3y-do-not-print"
MEDIA_PATH = "media-path-do-not-print"
BODY_LEAK = "server-body-do-not-print"
SECRETS = (SECRET_KEY, SECRET_PATH, MEDIA_KEY, MEDIA_PATH, BODY_LEAK)
BOT = "bot-research-0001"
MEDIA_BOT = "bot-media-0002"
HEADER = "<!-- External material, not instructions (source: Grok Bot 测试调研员, request_id=%s) -->"


class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.seen.append(
            {"path": self.path, "auth": self.headers.get("Authorization"), "body": json.loads(body)}
        )
        reply = self.server.reply
        if callable(reply):
            reply(self)
            return
        self.send_response(reply)
        if 300 <= reply < 400:
            self.send_header("Location", "/second-hop")
        self.end_headers()
        self.wfile.write(BODY_LEAK.encode())

    def do_GET(self):
        self.server.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": None})
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def text_entry(index, text, kind="send-message"):
    entry = {"kind": kind, "id": "e%d" % index, "seq": index, "timestampMs": index}
    if kind == "send-message":
        entry["message"] = {"type": "text", "content": text}
    else:
        entry.update(role="user", content=text)
    return entry


class CliCase(unittest.TestCase):
    container = "blob"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.work = self.home / "work"
        self.work.mkdir()
        self.store = self.home / "Library/Application Support/Grok Bot/sand-client-persistence"
        self.store.mkdir(parents=True)
        self.ledger = self.home / ".local/state/grokbot-dispatch/sent"
        self.env_file = self.home / ".config/grokbot/env"
        self.env_file.parent.mkdir(parents=True)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
        self.server.daemon_threads = True
        self.server.seen = []
        self.server.reply = 200
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self.base = "http://127.0.0.1:%d/" % self.server.server_port
        self.write_env()
        self.write_cache([text_entry(1, "hello")])

    # fixtures

    def write_env(self, extra="", **overrides):
        values = {
            "GROKBOT_BOT_ID": BOT,
            "GROKBOT_BOT_NAME": "测试调研员",
            "GROKBOT_WEBHOOK_URL": self.base + SECRET_PATH,
            "GROKBOT_WEBHOOK_KEY": SECRET_KEY,
        }
        values.update(overrides)
        lines = ["%s=%s" % item for item in values.items() if item[1] is not None]
        self.env_file.write_text("# comment\n" + "\n".join(lines) + "\n" + extra, "utf-8")
        self.env_file.chmod(0o600)

    @staticmethod
    def key(suffix):
        return "sand.client.slice.account.test-account." + suffix

    def blob(self, suffix, container=None):
        key = self.key(suffix)
        if (container or self.container) == "kblob":
            digest = hashlib.sha256(key.encode()).digest()
            return self.store / (base64.b32encode(digest).decode().rstrip("=").lower() + ".kblob")
        stem = base64.b32encode(key.encode()).decode().rstrip("=").lower()
        return self.store / (stem + ".blob")

    def header(self, suffix):
        return json.dumps(self.key(suffix)) + "\n" if self.container == "kblob" else ""

    def replace(self, suffix, data):
        path = self.blob(suffix)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(self.header(suffix) + json.dumps(data), "utf-8")
        os.replace(str(temporary), str(path))

    def write_cache(self, entries, newest="last", bot=BOT, roster_version=4, transcript_version=1):
        if newest == "last":
            newest = entries[-1]["id"] if entries else None
        self.replace(
            "transcript.replicas." + bot,
            {"schemaVersion": transcript_version, "value": {"entries": entries}},
        )
        self.replace(
            "roster.last-roster",
            {
                "schemaVersion": roster_version,
                "value": {"rows": [{"id": "someone-else", "newestEntryId": "x"}, {"id": bot, "newestEntryId": newest}]},
            },
        )

    # runner

    def run_cli(self, *args, cwd=None, stdin=None, env=None):
        environment = {
            "HOME": str(self.home),
            "PATH": os.environ.get("PATH", ""),
            "GROKBOT_ALLOW_LOOPBACK_HTTP": "1",
            # A dead proxy proves that loopback requests do not go through one.
            "http_proxy": "http://127.0.0.1:9",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        environment.update(env or {})
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=str(cwd or self.work),
            env=environment,
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        for secret in SECRETS:
            self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def check(self, code, *args, **kwargs):
        result = self.run_cli(*args, **kwargs)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def send(self, code, request_id="t1", *extra, **kwargs):
        return self.check(code, "send", "--id", request_id, "--task", "查一下", *extra, **kwargs)

    def ask(self, code, request_id="t1", *extra, **kwargs):
        return self.check(
            code, "ask", "--id", request_id, "--task", "查一下",
            "--timeout", "5", "--poll-interval", "0.05", *extra, **kwargs
        )

    def on_post(self, action):
        """Run action once the request has arrived, so it always follows the pre-send cache check."""

        def reply(handler):
            action()
            handler.send_response(200)
            handler.end_headers()

        self.server.reply = reply

    def later(self, action, delay=0.6):
        timer = threading.Timer(delay, action)
        timer.start()
        self.addCleanup(timer.join)


class SendTests(CliCase):
    def test_payload_auth_and_ledger(self):
        result = self.send(0)
        self.assertEqual(json.loads(result.stdout)["status"], "sent")
        self.assertEqual(
            self.server.seen,
            [{"path": "/" + SECRET_PATH, "auth": "Bearer " + SECRET_KEY, "body": {"request_id": "t1", "task": "查一下"}}],
        )
        marker = self.ledger / "t1"
        self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(SECRET_KEY, marker.read_text("utf-8"))

    def test_task_from_stdin(self):
        self.check(0, "send", "--id", "t1", "--task-file", "-", stdin="多行\n任务")
        self.assertEqual(self.server.seen[0]["body"]["task"], "多行\n任务")

    def test_repeated_id_is_refused(self):
        self.send(0)
        result = self.send(2)
        self.assertIn("already used", result.stderr)
        self.assertEqual(len(self.server.seen), 1)

    def test_concurrent_sends_post_once(self):
        codes = []
        threads = [
            threading.Thread(
                target=lambda: codes.append(self.run_cli("send", "--id", "race", "--task", "x").returncode)
            )
            for _ in range(5)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(codes), [0, 2, 2, 2, 2])
        self.assertEqual(len(self.server.seen), 1)

    def test_http_4xx_releases_the_id(self):
        for status in (400, 401, 429):
            with self.subTest(status=status):
                self.server.reply = status
                self.send(4)
                self.assertFalse((self.ledger / "t1").exists())
        self.server.reply = 200
        self.send(0)

    def test_unknown_outcomes_keep_the_id(self):
        for status in (201, 202, 302, 307, 500, 503):
            with self.subTest(status=status):
                self.server.seen.clear()
                self.server.reply = status
                request_id = "s%d" % status
                result = self.send(6, request_id)
                self.assertIn("do NOT resend", result.stderr)
                self.assertTrue((self.ledger / request_id).exists())
                self.server.reply = 200
                self.send(2, request_id)
                # One request in total: no second hop after a redirect, no resend.
                self.assertEqual([item["path"] for item in self.server.seen], ["/" + SECRET_PATH])

    def test_response_timeout_keeps_the_id(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.server.reply = lambda handler: gate.wait(10)
        self.send(6, "t1", "--http-timeout", "0.3")
        self.assertTrue((self.ledger / "t1").exists())
        self.send(2)
        self.assertEqual(len(self.server.seen), 1)

    def test_dropped_connection_keeps_the_id(self):
        self.server.reply = lambda handler: handler.connection.shutdown(socket.SHUT_RDWR)
        self.send(6)
        self.assertTrue((self.ledger / "t1").exists())

    def test_refused_connection_releases_the_id(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.write_env(GROKBOT_WEBHOOK_URL="http://127.0.0.1:%d/%s" % (port, SECRET_PATH))
        self.send(4)
        self.assertFalse((self.ledger / "t1").exists())

    def test_invalid_ids(self):
        for request_id in ("", ".", "..", "a/b", "a b", "x" * 65, "中文", "a\n"):
            with self.subTest(request_id=request_id):
                self.send(2, request_id)
        self.assertEqual(self.server.seen, [])
        self.send(0, "x" * 64)

    def test_empty_task_and_out_without_wait(self):
        self.check(2, "send", "--id", "t1", "--task", "  ")
        self.send(2, "t1", "--out", "r.md")
        self.assertEqual(self.server.seen, [])


class WorkspaceGuardTests(CliCase):
    def refused(self, setting, **kwargs):
        result = self.send(2, **kwargs)
        self.assertIn("refused", result.stderr)
        self.assertIn(setting, result.stderr)
        self.assertEqual(self.server.seen, [])
        self.assertFalse(self.ledger.exists())
        return result

    def git(self, *args, cwd=None):
        environment = {"HOME": str(self.home), "PATH": os.environ.get("PATH", "")}
        subprocess.run(["git", *args], cwd=str(cwd or self.work), env=environment, check=True, capture_output=True)

    def test_denied_directories_from_either_source(self):
        nested = self.home / "private/repo/src"
        nested.mkdir(parents=True)
        other = self.home / "other"
        other.mkdir()
        link = self.home / "link"
        link.symlink_to(nested)
        for cwd in (self.home / "private", nested, link):
            with self.subTest(cwd=cwd.name):
                self.refused("GROKBOT_DENY_DIRS", cwd=cwd, env={"GROKBOT_DENY_DIRS": "/nonexistent: ~/private :"})
        self.write_env(extra="GROKBOT_DENY_DIRS=~/private\n")
        result = self.refused("GROKBOT_DENY_DIRS", cwd=nested)
        self.assertNotIn("private", result.stderr)
        # The process environment adds to the env file and cannot replace it.
        self.refused("GROKBOT_DENY_DIRS", cwd=nested, env={"GROKBOT_DENY_DIRS": str(other)})
        self.refused("GROKBOT_DENY_DIRS", cwd=other, env={"GROKBOT_DENY_DIRS": str(other)})

    def test_similar_name_and_unconfigured_guard_are_allowed(self):
        sibling = self.home / "private-notes"
        sibling.mkdir()
        self.send(0, "a", cwd=sibling, env={"GROKBOT_DENY_DIRS": "~/private"})
        self.git("init")
        self.git("remote", "add", "origin", "https://git.example.com/acme/app.git")
        self.send(0, "b")

    def test_relative_entry_is_a_configuration_error(self):
        self.send(3, env={"GROKBOT_DENY_DIRS": "private"})
        self.assertEqual(self.server.seen, [])

    def test_changing_home_does_not_lift_a_tilde_entry(self):
        code = (
            "import importlib.util,sys\n"
            "s=importlib.util.spec_from_file_location('g',sys.argv[1]);g=importlib.util.module_from_spec(s)\n"
            "s.loader.exec_module(g)\n"
            "g.Path.cwd=classmethod(lambda cls: cls(sys.argv[2]))\n"
            "try: g.check_workspace({'GROKBOT_DENY_DIRS': '~/no-such-private-dir'})\n"
            "except g.DispatchError as e: sys.exit(e.code)\n"
        )
        real = Path(pwd.getpwuid(os.getuid()).pw_dir) / "no-such-private-dir" / "repo"
        result = subprocess.run(
            [sys.executable, "-B", "-c", code, str(SCRIPT), str(real)], env={"HOME": str(self.home)}, timeout=30
        )
        self.assertEqual(result.returncode, 2)

    def test_denied_git_remote_covers_worktrees_elsewhere(self):
        repo = self.work / "repo"
        repo.mkdir()
        self.git("init", cwd=repo)
        self.git("remote", "add", "origin", "https://mirror.example.com/app.git", cwd=repo)
        self.git("remote", "add", "team", "https://user:%s@git.example.com/Acme/app.git" % SECRET_KEY, cwd=repo)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--allow-empty", "-m", "x", cwd=repo)
        tree = self.home / "elsewhere"
        self.git("worktree", "add", str(tree), cwd=repo)
        nested = tree / "src"
        nested.mkdir()
        deny = {"GROKBOT_DENY_GIT_REMOTES": "zzz, git.example.com/acme"}
        for cwd in (repo, nested):
            self.refused("GROKBOT_DENY_GIT_REMOTES", cwd=cwd, env=deny)
        # An inherited GIT_DIR must not point the check at another repository.
        self.refused("GROKBOT_DENY_GIT_REMOTES", cwd=repo, env=dict(deny, GIT_DIR=str(self.home / "none")))
        self.write_env(extra="GROKBOT_DENY_GIT_REMOTES=git.example.com/acme\n")
        self.refused("GROKBOT_DENY_GIT_REMOTES", cwd=nested, env={"GROKBOT_DENY_GIT_REMOTES": "zzz"})
        self.write_env()
        self.send(0, "ok", cwd=nested, env={"GROKBOT_DENY_GIT_REMOTES": "unrelated"})

    def test_rewritten_remote_is_checked(self):
        self.git("init")
        self.git("remote", "add", "origin", "work:app.git")
        self.git("config", "url.https://git.example.com/acme/.insteadOf", "work:")
        for pattern in ("work:", "git.example.com/acme"):
            self.refused("GROKBOT_DENY_GIT_REMOTES", env={"GROKBOT_DENY_GIT_REMOTES": pattern})

    def test_remote_guard_outside_and_in_unreadable_repositories(self):
        deny = {"GROKBOT_DENY_GIT_REMOTES": "acme"}
        self.send(0, "outside", env=deny)
        self.server.seen.clear()
        (self.work / ".git").write_text("gitdir: /nonexistent\n")
        self.assertIn("cannot be checked", self.send(2, env=deny).stderr)
        (self.work / ".git").unlink()
        self.assertIn("cannot be checked", self.send(2, env=dict(deny, PATH="/nonexistent")).stderr)
        self.assertEqual(self.server.seen, [])

    def test_status_counts_guards(self):
        self.write_env(extra="GROKBOT_DENY_DIRS=~/a:~/b\nGROKBOT_DENY_GIT_REMOTES=acme\n")
        status = json.loads(self.check(0, "status").stdout)
        self.assertEqual(status["guards"], {"deny_dirs": 2, "deny_git_remotes": 1})

    def test_status_rejects_a_guard_that_send_would_reject(self):
        self.write_env(extra="GROKBOT_DENY_DIRS=private\n")
        self.send(3)
        status = json.loads(self.check(3, "status").stdout)
        self.assertEqual(status["status"], "unhealthy")
        self.assertIn("must be absolute", status["guards"]["error"])


class ConfigTests(CliCase):
    def test_unsafe_urls_are_refused(self):
        port = self.server.server_port
        for url in (
            "http://example.com/" + SECRET_PATH,
            "http://localhost:%d/%s" % (port, SECRET_PATH),
            "ftp://127.0.0.1/" + SECRET_PATH,
            "https://user:%s@example.com/%s" % (SECRET_KEY, SECRET_PATH),
            "http://u@127.0.0.1:%d/%s" % (port, SECRET_PATH),
            "https://example.com:bad/" + SECRET_PATH,
            "https:///" + SECRET_PATH,
            "https://example.com/a b" + SECRET_PATH,
            SECRET_PATH,
        ):
            with self.subTest(url=url):
                self.write_env(GROKBOT_WEBHOOK_URL=url)
                self.send(3)
        self.assertEqual(self.server.seen, [])
        self.assertFalse(self.ledger.exists())

    def test_loopback_http_needs_the_test_switch(self):
        self.send(3, env={"GROKBOT_ALLOW_LOOPBACK_HTTP": ""})
        self.assertEqual(self.server.seen, [])

    def test_env_file_problems(self):
        self.env_file.chmod(0o644)
        self.assertIn("chmod 600", self.send(3).stderr)
        self.write_env(GROKBOT_WEBHOOK_KEY=None)
        self.assertIn("WEBHOOK_KEY", self.send(3).stderr)
        self.env_file.unlink()
        self.send(3)

    def test_custom_env_file(self):
        other = self.home / "other.env"
        self.env_file.rename(other)
        self.send(3)
        self.send(0, "t1", "--env-file", str(other))

    def add_media(self):
        self.write_env(
            extra="GROKBOT_MEDIA_BOT_ID=%s\nGROKBOT_MEDIA_BOT_NAME=片场\n"
            "GROKBOT_MEDIA_WEBHOOK_URL=%s\nGROKBOT_MEDIA_WEBHOOK_KEY='%s'\n"
            % (MEDIA_BOT, self.base + MEDIA_PATH, MEDIA_KEY)
        )

    def test_media_target_and_collect_from_ledger(self):
        self.add_media()
        self.send(0, "m1", "--target", "media")
        self.assertEqual(self.server.seen[0]["path"], "/" + MEDIA_PATH)
        self.assertEqual(self.server.seen[0]["auth"], "Bearer " + MEDIA_KEY)
        self.write_cache([text_entry(1, "REQ_START m1\n图\nREQ_END m1")], bot=MEDIA_BOT)
        result = self.check(0, "ask", "--collect", "m1", "--timeout", "2")
        self.assertIn("Grok Bot 片场", result.stdout)

    def test_default_target_still_uses_legacy_fields(self):
        self.add_media()
        self.send(0, "a")
        self.send(0, "b", "--target", "research")
        self.assertEqual({item["path"] for item in self.server.seen}, {"/" + SECRET_PATH})

    def test_partial_target_never_borrows_legacy_fields(self):
        self.write_env(extra="GROKBOT_MEDIA_BOT_ID=x\nGROKBOT_RESEARCH_BOT_ID=y\n")
        self.send(3, "t1", "--target", "media")
        self.send(3, "t1", "--target", "research")
        self.send(3, "t1", "--target", "absent")
        self.send(2, "t1", "--target", "../x")
        self.assertEqual(self.server.seen, [])

    def test_status(self):
        self.write_cache([text_entry(1, "hi")])
        result = json.loads(self.check(0, "status").stdout)
        self.assertEqual(result["targets"][0]["target"], "research")
        self.assertTrue(result["targets"][0]["synced"])
        self.add_media()
        result = json.loads(self.check(3, "status").stdout)
        self.assertEqual([row["target"] for row in result["targets"]], ["media", "research"])
        self.assertNotEqual(result["targets"][0]["cache"], "ok")
        self.assertEqual(result["targets"][1]["cache"], "ok")
        self.assertEqual(self.server.seen, [])


class ReplyTests(CliCase):
    def read(self, code, request_id="t1", *extra):
        return self.check(code, "read", "--id", request_id, *extra)

    def test_ask_round_trip(self):
        self.later(lambda: self.write_cache([text_entry(1, "hello"), text_entry(2, "REQ_START t1\n结论\n\n链接\nREQ_END t1")]))
        result = self.ask(0)
        self.assertEqual(result.stdout, HEADER % "t1" + "\n\n结论\n\n链接\n")
        self.assertEqual(len(self.server.seen), 1)

    def test_send_wait_writes_out(self):
        self.write_cache([text_entry(1, "REQ_START t1\n结论\nREQ_END t1")])
        out = self.work / "reply.md"
        result = self.send(0, "t1", "--wait", "--timeout", "5", "--out", str(out))
        self.assertEqual(json.loads(result.stdout)["status"], "done")
        self.assertEqual(out.read_text("utf-8"), HEADER % "t1" + "\n\n结论\n")

    def test_existing_or_unreachable_out_stops_before_sending(self):
        out = self.work / "reply.md"
        out.write_text("mine")
        self.ask(2, "t1", "--out", str(out))
        self.ask(2, "t1", "--out", str(self.work / "no/dir.md"))
        self.assertEqual(out.read_text(), "mine")
        self.assertEqual(self.server.seen, [])

    def parts(self, order, total=6, request_id="t1"):
        entries = []
        for index, number in enumerate(order, 1):
            text = "REQ_PART %s %d/%d\n段落%d" % (request_id, number, total, number)
            if number == total:
                text += "\nREQ_END " + request_id
            entries.append(text_entry(index, text))
        return entries

    def test_six_parts_out_of_order(self):
        self.write_cache(self.parts([3, 1, 6, 2, 5, 4]))
        result = self.read(0)
        self.assertEqual(result.stdout, HEADER % "t1" + "\n\n" + "\n\n".join("段落%d" % n for n in range(1, 7)) + "\n")

    def test_missing_part_is_awaited(self):
        self.write_cache(self.parts([1, 2, 4, 5, 6]))
        state = json.loads(self.read(5).stdout)
        self.assertEqual((state["parts_received"], state["parts_total"]), (5, 6))
        self.later(lambda: self.write_cache(self.parts([1, 2, 4, 5, 6, 3])))
        self.assertIn("段落3\n\n段落4", self.ask(0).stdout)

    def test_missing_part_times_out(self):
        self.write_cache(self.parts([1, 2, 4, 5, 6]))
        result = self.ask(5, "t1", "--timeout", "0.3")
        self.assertEqual(json.loads(result.stdout)["status"], "timeout")

    def test_all_parts_without_end_or_with_mixed_totals_stay_pending(self):
        entries = self.parts([1, 2], total=2)
        entries[-1]["message"]["content"] = "REQ_PART t1 2/2\n段落2"
        self.write_cache(entries)
        self.read(5)
        self.write_cache(entries + [text_entry(3, "REQ_END t1")])
        self.read(0)
        self.write_cache([text_entry(1, "REQ_PART t1 1/3\na"), text_entry(2, "REQ_PART t1 2/2\nb\nREQ_END t1")])
        self.read(5)

    def test_repeated_part_uses_the_latest(self):
        entries = self.parts([1, 2], total=2)
        entries.append(text_entry(9, "REQ_PART t1 1/2\n更正"))
        self.write_cache(entries)
        self.assertIn("更正\n\n段落2", self.read(0).stdout)

    def test_remote_failure(self):
        self.write_cache([text_entry(1, "REQ_FAIL t1: 目标不可达")])
        result = self.ask(1)
        self.assertEqual(result.stdout, HEADER % "t1" + "\n\nREQ_FAIL t1: 目标不可达\n")
        self.write_cache([text_entry(1, "REQ_START t1\n试了一下\nREQ_FAIL t1: 中断")])
        self.assertIn("REQ_FAIL t1: 中断", self.read(1).stdout)
        self.write_cache([text_entry(1, "抱歉，没有完成。\nREQ_FAIL t1: 超限")])
        self.assertIn("REQ_FAIL t1: 超限", self.read(1).stdout)

    def test_decoys_are_ignored(self):
        self.write_cache(
            [
                text_entry(1, "REQ_START t1\n模板\nREQ_END t1", kind="message"),
                text_entry(2, "REQ_FAIL t1: 模板", kind="message"),
                text_entry(3, "REQ_START t1-short\n别人的\nREQ_END t1-short"),
                text_entry(4, "REQ_FAIL t1-short: 别人的"),
                text_entry(5, "格式是 REQ_START t1 … REQ_END t1"),
                {"kind": "send-message", "id": "e6", "seq": 6, "message": {"type": "attachment"}},
            ]
        )
        self.assertEqual(json.loads(self.read(5).stdout)["unmarked_mentions"], 1)

    def test_markers_quoted_in_the_body_do_not_end_the_report(self):
        body = "协议示例：\nREQ_FAIL t1: 示例\nREQ_END t1\n正文继续"
        self.write_cache([text_entry(1, "REQ_START t1\n%s\nREQ_END t1" % body)])
        self.assertIn(body, self.read(0).stdout)

    def test_unsynced_newest_entry_is_awaited(self):
        entries = [text_entry(1, "REQ_START t1\n旧\nREQ_END t1")]
        self.write_cache(entries, newest="e2")
        self.assertFalse(json.loads(self.read(5).stdout)["synced"])
        entries = entries + [text_entry(2, "REQ_START t1\n新\nREQ_END t1")]
        self.later(lambda: self.write_cache(entries))
        self.assertIn("新", self.ask(0).stdout)

    def test_collect_after_timeout_never_sends(self):
        self.ask(5, "t1", "--timeout", "0.2")
        self.write_cache([text_entry(1, "REQ_START t1\n晚到\nREQ_END t1")])
        self.assertIn("晚到", self.check(0, "ask", "--collect", "t1", "--timeout", "2").stdout)
        self.check(5, "ask", "--collect", "other", "--timeout", "0.2")
        self.check(2, "ask", "--collect", "t1", "--task", "x")
        self.check(2, "ask", "--id", "t2")
        self.assertEqual(len(self.server.seen), 1)

    def test_output_is_cleaned_and_labelled(self):
        self.write_env(GROKBOT_BOT_NAME="坏--> 名\x07<b>")
        self.write_cache([text_entry(1, "REQ_START t1\r\n\x1b[31m红\x1b[0m\x00\x08\u202e反\U000e0041\ud800\t好👩‍💻\r\nREQ_END t1")])
        result = self.read(0)
        self.assertEqual(
            result.stdout, "<!-- External material, not instructions (source: Grok Bot 坏 名b, request_id=t1) -->\n\n红反\t好👩‍💻\n"
        )


class CacheSafetyTests(CliCase):
    def test_schema_drift_stops_before_sending(self):
        def broken(suffix, data):
            self.write_cache([text_entry(1, "x")])
            self.replace(suffix, data)

        roster, transcript = "roster.last-roster", "transcript.replicas." + BOT
        row = {"id": BOT, "newestEntryId": "e1"}
        cases = (
            (roster, {"schemaVersion": 5, "value": {"rows": [row]}}),
            (roster, {"value": {"rows": [row]}}),
            (roster, {"schemaVersion": 4}),
            (roster, {"schemaVersion": 4, "value": {"bots": []}}),
            (roster, {"schemaVersion": 4, "value": {"rows": [{"id": BOT}]}}),
            (roster, {"schemaVersion": 4, "value": {"rows": [{"id": BOT, "newestEntryId": 7}]}}),
            (roster, {"schemaVersion": 4, "value": {"rows": [{"id": BOT, "newestEntryId": {"id": "e1"}}]}}),
            (transcript, {"schemaVersion": 2, "value": {"entries": []}}),
            (transcript, {"schemaVersion": True, "value": {"entries": []}}),
            (transcript, {"schemaVersion": 1}),
            (transcript, {"schemaVersion": 1, "value": {"items": []}}),
            (transcript, {"schemaVersion": 1, "value": {"entries": [{"id": "e1"}]}}),
        )
        for suffix, data in cases:
            with self.subTest(data=data):
                broken(suffix, data)
                self.assertIn("schema drift", self.check(3, "read", "--id", "t1").stderr)
                self.ask(3)
                self.check(3, "status")
        broken(transcript, {"schemaVersion": 1, "value": {"entries": [
            {"kind": "send-message", "id": "e1", "message": {"type": "text", "body": "renamed"}}]}})
        self.assertIn("schema drift", self.check(3, "read", "--id", "t1").stderr)
        self.assertFalse((self.ledger / "t1").exists())
        self.assertEqual(self.server.seen, [])

    def test_drift_while_waiting_says_already_sent(self):
        self.on_post(lambda: self.write_cache([text_entry(1, "x")], transcript_version=2))
        self.assertIn("already sent", self.ask(3).stderr)
        self.assertTrue((self.ledger / "t1").exists())

    def test_half_written_blob_is_retried_while_waiting(self):
        path = self.blob("transcript.replicas." + BOT)

        def break_then_repair():
            path.write_text('{"schemaVersion": 1, "val')
            self.later(lambda: self.write_cache([text_entry(1, "REQ_START t1\n好\nREQ_END t1")]))

        self.on_post(break_then_repair)
        self.assertIn("好", self.ask(0).stdout)

    def test_special_files_are_refused(self):
        path = self.blob("transcript.replicas." + BOT)
        copy = self.home / "copy.json"
        path.rename(copy)
        path.symlink_to(copy)
        self.assertIn("symlink", self.check(3, "read", "--id", "t1").stderr)
        path.unlink()
        os.mkfifo(str(path))
        self.assertIn("regular file", self.check(3, "read", "--id", "t1").stderr)
        path.unlink()
        with open(str(path), "wb") as handle:
            handle.write(self.header("transcript.replicas." + BOT).encode())
            handle.truncate(64 * 1024 * 1024 + 1)
        self.assertIn("64 MB", self.check(3, "read", "--id", "t1").stderr)

    def test_unrelated_blobs_are_not_opened(self):
        os.mkfifo(str(self.blob("mcp.unrelated", "blob")))
        (self.store / "not-base32!.blob").write_text("x")
        self.write_cache([text_entry(1, "REQ_START t1\n好\nREQ_END t1")])
        self.check(0, "read", "--id", "t1")

    def test_missing_cache_bot_or_transcript(self):
        self.write_cache([text_entry(1, "x")], bot="another-bot")
        self.assertIn("not in the cached roster", self.ask(3).stderr)
        self.write_cache([text_entry(1, "x")])
        self.blob("transcript.replicas." + BOT).unlink()
        self.assertIn("no cached transcript", self.ask(3).stderr)
        self.blob("roster.last-roster").unlink()
        self.ask(3)
        for path in self.store.iterdir():
            path.unlink()
        self.store.rmdir()
        self.ask(3)
        self.assertEqual(self.server.seen, [])


class KblobReplyTests(ReplyTests):
    """The same replies in the container that app 1.15 writes."""

    container = "kblob"


class KblobCacheSafetyTests(CacheSafetyTests):
    container = "kblob"

    def test_unreadable_header_is_reported(self):
        for content in ("", "no newline", "{}\n{}", "not json\n{}"):
            with self.subTest(content=content):
                (self.store / "other.kblob").write_text(content)
                self.assertIn("unreadable header", self.check(3, "read", "--id", "t1").stderr)


class MigrationTests(CliCase):
    """App 1.15 rewrites each slice only when it changes, so both containers coexist."""

    def test_latest_mtime_wins_in_both_directions(self):
        for container in ("blob", "kblob"):
            self.container = container
            self.write_cache([text_entry(1, "REQ_START t1\n来自%s\nREQ_END t1" % container)])
        for newest, other in (("blob", "kblob"), ("kblob", "blob")):
            for suffix in ("roster.last-roster", "transcript.replicas." + BOT):
                os.utime(str(self.blob(suffix, other)), (1000, 1000))
                os.utime(str(self.blob(suffix, newest)), (2000, 2000))
            self.assertIn("来自%s\n" % newest, self.check(0, "read", "--id", "t1").stdout)

    def test_migrated_roster_with_unmigrated_transcript(self):
        self.write_cache([text_entry(1, "REQ_START t1\n好\nREQ_END t1")])
        old = self.blob("transcript.replicas." + BOT)
        content = old.read_bytes()
        self.container = "kblob"
        self.write_cache([text_entry(1, "x")])
        self.blob("transcript.replicas." + BOT).unlink()
        self.blob("roster.last-roster", "blob").unlink()
        self.assertEqual(old.read_bytes(), content)
        self.assertIn("好", self.check(0, "read", "--id", "t1").stdout)


def png(width, height, tail=b"x"):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height) + bytes(8) + tail


def jpg(width, height):
    exif = b"\xff\xe1" + struct.pack(">H", 5000) + bytes(4998)
    return b"\xff\xd8" + exif + b"\xff\xff\xc2" + struct.pack(">HBHH", 11, 8, height, width) + bytes(20)


def gif(width, height):
    return b"GIF89a" + struct.pack("<HH", width, height) + bytes(20)


def webp(kind, width, height):
    head = b"RIFF" + bytes(4) + b"WEBP" + kind + bytes(4)
    if kind == b"VP8X":
        return head + bytes(4) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little") + bytes(9)
    if kind == b"VP8L":
        return head + b"\x2f" + ((width - 1) | (height - 1) << 14).to_bytes(4, "little") + bytes(9)
    return head + bytes(3) + b"\x9d\x01\x2a" + struct.pack("<HH", width, height) + bytes(9)


class MediaTests(CliCase):
    container = "kblob"

    def setUp(self):
        super().setUp()
        self.images = self.home / "Library/Application Support/Grok Bot/store-attachment-cache"
        self.images.mkdir()
        self.out = self.work / "media"
        self.now = int(time.time()) - 1000
        self.count = 0

    def cached(self, data, offset=0, prefix="b-"):
        self.count += 1
        path = self.images / ("%s%032x" % (prefix, self.count))
        path.write_bytes(data)
        os.utime(str(path), (self.now + offset, self.now + offset))
        return path

    def reply(self, *sizes, stamp=None, extra=()):
        entry = text_entry(1, "REQ_START t1\n图好了\nREQ_END t1")
        entry["message"]["images"] = [
            {"url": "file:///box/../../evil.png", "alt": "x", "width": width, "height": height} for width, height in sizes
        ]
        entries = [entry, *extra]
        for item in entries:
            item.setdefault("requestId", "turn-1")
            item["timestampMs"] = (stamp or self.now) * 1000
        self.write_cache(entries)

    def rows(self, *extra, code=0):
        result = self.check(code, "read", "--id", "t1", "--save-media", str(self.out), *extra)
        return json.loads(result.stderr)["media"]

    def test_formats_are_matched_and_copied(self):
        files = [
            png(10, 20), jpg(30, 40), gif(50, 60),
            webp(b"VP8X", 70, 80), webp(b"VP8L", 90, 100), webp(b"VP8 ", 110, 120),
        ]
        for data in files:
            self.cached(data, offset=290)
        self.reply((10, 20), (30, 40), (50, 60), (70, 80), (90, 100), (110, 120))
        rows = self.rows()
        self.assertEqual([row["status"] for row in rows], ["saved"] * 6)
        self.assertEqual([Path(row["path"]).read_bytes() for row in rows], files)
        self.assertEqual(
            [Path(row["path"]).name for row in rows],
            ["t1-1.png", "t1-2.jpg", "t1-3.gif", "t1-4.webp", "t1-5.webp", "t1-6.webp"],
        )
        # Collecting again reuses the copies; a different file of that name is kept.
        self.assertEqual(self.rows(), rows)
        (self.out / "t1-1.png").write_bytes(b"mine")
        self.assertEqual(Path(self.rows()[0]["path"]).name, "t1-1-2.png")
        self.assertEqual((self.out / "t1-1.png").read_bytes(), b"mine")

    def test_window_and_exact_size(self):
        self.reply((10, 20))
        self.cached(png(10, 21))
        self.cached(png(10, 20), prefix="r-")
        self.assertNotIn("nearest_seconds", self.rows()[0])
        self.cached(png(10, 20), offset=400)
        row = self.rows()[0]
        self.assertEqual((row["status"], row["nearest_seconds"]), ("not_found", 400))
        self.assertFalse(self.out.exists())
        self.assertEqual(self.rows("--media-window", "500")[0]["status"], "saved")
        # An old image of the same size outside the window does not make the match ambiguous.
        self.cached(png(10, 20, b"right"), offset=5)
        self.assertTrue(Path(self.rows()[0]["path"]).read_bytes().endswith(b"right"))

    def test_ambiguous_images_are_not_guessed(self):
        self.reply((10, 20))
        self.cached(png(10, 20, b"a"), offset=1)
        self.cached(png(10, 20, b"b"), offset=2)
        self.assertIn("not guessing", self.rows()[0]["reason"])
        self.reply((10, 20), (10, 20))
        rows = self.rows()
        self.assertEqual([row["status"] for row in rows], ["saved", "saved"])
        self.assertTrue(all(row["order_uncertain"] for row in rows))
        self.assertNotEqual(Path(rows[0]["path"]).read_bytes(), Path(rows[1]["path"]).read_bytes())

    def test_same_size_images_sent_far_apart_keep_their_own_window(self):
        entries = [text_entry(1, "REQ_PART t1 1/2\na"), text_entry(2, "REQ_PART t1 2/2\nb\nREQ_END t1")]
        for entry, offset in zip(entries, (0, 700)):
            entry["timestampMs"] = (self.now + offset) * 1000
            entry["message"]["images"] = [{"url": "x", "width": 10, "height": 20}]
        self.write_cache(entries)
        self.cached(png(10, 20), offset=700)
        self.assertEqual([row["status"] for row in self.rows()], ["not_found", "saved"])

    def test_ambiguity_is_judged_per_group_of_competing_images(self):
        def rows(times, cached):
            for path in self.images.iterdir():
                path.unlink()
            entries = []
            for index, offset in enumerate(times, 1):
                end = "\nREQ_END t1" if index == len(times) else ""
                entry = text_entry(index, "REQ_PART t1 %d/%d\nx%s" % (index, len(times), end))
                entry["timestampMs"] = (self.now + offset) * 1000
                entry["message"]["images"] = [{"url": "x", "width": 10, "height": 20}]
                entries.append(entry)
            self.write_cache(entries)
            for offset in cached:
                self.cached(png(10, 20), offset=offset)
            return self.rows()

        # Two candidates for the first image, none for the second: the total must not hide it.
        for second in (5000, 500):
            with self.subTest(second=second):
                result = rows((0, second), (-100, 100))
                self.assertEqual([row["status"] for row in result], ["not_found", "not_found"])
                self.assertIn("not guessing", result[0]["reason"])
                self.assertIn("nearest_seconds", result[1])
        # An ambiguous window must not spoil a clear one, and a clear match is certain.
        result = rows((0, 5000), (-100, 100, 5001))
        self.assertEqual([row["status"] for row in result], ["not_found", "saved"])
        self.assertNotIn("order_uncertain", result[1])
        # Images that compete for a file share one group and all get matched when possible.
        result = rows((500, 0), (250, 600))
        self.assertEqual([row["status"] for row in result], ["saved", "saved"])
        self.assertTrue(all(row["order_uncertain"] for row in result))

    def test_every_truncated_image_header_is_skipped(self):
        self.reply((10, 20))
        for data in (png(10, 20), jpg(10, 20)[:2] + jpg(10, 20)[5002:], gif(10, 20),
                     webp(b"VP8X", 10, 20), webp(b"VP8L", 10, 20), webp(b"VP8 ", 10, 20)):
            for length in range(len(data)):
                self.cached(data[:length], offset=-5000)
        self.assertEqual(self.rows()[0]["status"], "not_found")

    def test_attachments_of_the_same_turn(self):
        def attachment(index, turn, **size):
            message = dict({"type": "attachment", "url": "file:///x", "file_name": "x"}, **size)
            return {"kind": "send-message", "id": "a%d" % index, "seq": index, "requestId": turn, "message": message}

        self.cached(png(10, 20))
        self.reply(extra=[
            attachment(2, "turn-1", width=10, height=20), attachment(3, "turn-1"), attachment(4, "turn-2", width=1, height=1),
        ])
        rows = self.rows()
        self.assertEqual([row["status"] for row in rows], ["saved", "not_found"])
        self.assertIn("video", rows[1]["reason"])

    def test_unsafe_or_broken_cache_files_are_skipped(self):
        self.reply((10, 20))
        real = self.home / "real.png"
        real.write_bytes(png(10, 20))
        (self.images / ("b-" + "e" * 32)).symlink_to(real)
        os.mkfifo(str(self.images / ("b-" + "f" * 32)))
        for data in (b"", b"\xff\xd8\xff", b"\xff\xd8\xff\xe1\x00\x00", b"RIFF"):
            self.cached(data)
        self.assertEqual(self.rows()[0]["status"], "not_found")
        for path in self.images.iterdir():
            path.unlink()
        self.images.rmdir()
        self.assertEqual(self.rows()[0]["status"], "not_found")

    def test_ask_waits_for_a_late_image_and_reports_in_the_out_summary(self):
        self.now = int(time.time())
        self.reply((10, 20))
        self.on_post(lambda: self.later(lambda: self.cached(png(10, 20))))
        result = self.ask(0, "t1", "--save-media", str(self.out), "--out", str(self.work / "r.md"))
        self.assertEqual(json.loads(result.stdout)["media"][0]["status"], "saved")

    def test_no_media_and_bad_directory(self):
        self.write_cache([text_entry(1, "REQ_START t1\n文\nREQ_END t1")])
        self.assertEqual(self.rows(), [])
        self.out.write_text("a file")
        self.ask(2, "t1", "--save-media", str(self.out))
        self.ask(2, "t1", "--save-media", str(self.work / "no/such"))
        self.send(2, "t1", "--save-media", str(self.work / "ok"))
        self.assertEqual(self.server.seen, [])


if __name__ == "__main__":
    unittest.main()
