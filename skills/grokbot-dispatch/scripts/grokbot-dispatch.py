#!/usr/bin/env python3
"""Send a task to a Grok Bot webhook and read the answer from the app's local cache.

Python 3.9+ standard library only. The webhook URL and key are never printed, and
neither is the text of a caught exception: urllib and http.client put full URLs in it.
"""
import argparse
import base64
import errno
import http.client
import json
import os
import pwd
import re
import socket
import ssl
import stat
import struct
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

EXIT_OK = 0
EXIT_REMOTE_FAIL = 1
EXIT_USAGE = 2
EXIT_CONFIG = 3
EXIT_NOT_SENT = 4
EXIT_TIMEOUT = 5
EXIT_UNKNOWN = 6

DEFAULT_TARGET = "research"
FIELDS = ("BOT_ID", "BOT_NAME", "WEBHOOK_URL", "WEBHOOK_KEY")
REQUIRED_FIELDS = ("BOT_ID", "WEBHOOK_URL", "WEBHOOK_KEY")
MAX_BLOB_BYTES = 64 * 1024 * 1024
MAX_HEADER_BYTES = 4096
MAX_PARTS = 1000
MEDIA_GRACE_SECONDS = 15
# Cache layouts this parser has been checked against. An app upgrade that bumps a
# version must fail loudly here instead of returning an empty answer.
ROSTER_VERSIONS = (4,)
TRANSCRIPT_VERSIONS = (1,)


class DispatchError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class CacheUnavailable(DispatchError):
    """The cache is missing or mid-rewrite; polling may continue."""

    def __init__(self, message):
        super().__init__(EXIT_CONFIG, message)


# ---------------------------------------------------------------- configuration


def env_path(args):
    return Path(args.env_file).expanduser() if args.env_file else Path.home() / ".config/grokbot/env"


def store_path():
    return Path.home() / "Library/Application Support/Grok Bot/sand-client-persistence"


def media_cache_path():
    return Path.home() / "Library/Application Support/Grok Bot/store-attachment-cache"


def ledger_path():
    return Path.home() / ".local/state/grokbot-dispatch/sent"


def load_env(path):
    try:
        mode = path.stat().st_mode
        if not stat.S_ISREG(mode):
            raise DispatchError(EXIT_CONFIG, "env file is not a regular file")
        if mode & 0o077:
            raise DispatchError(EXIT_CONFIG, "env file is readable by other users; run chmod 600 on it")
        text = path.read_text("utf-8")
    except FileNotFoundError:
        raise DispatchError(EXIT_CONFIG, "env file not found (default: ~/.config/grokbot/env)")
    except (OSError, UnicodeDecodeError):
        raise DispatchError(EXIT_CONFIG, "env file cannot be read as UTF-8 text")
    config = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        config[name.strip()] = value
    return config


def normalize_target(name):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", name):
        raise DispatchError(EXIT_USAGE, "invalid target name: use letters, digits, '-' and '_'")
    return name.lower().replace("-", "_")


def target_fields(config, target):
    prefix = "GROKBOT_%s_" % target.upper()
    fields = {field: config.get(prefix + field, "") for field in FIELDS}
    # Whole-set fallback: mixing prefixed and legacy fields could pair one Bot's key
    # with another Bot's URL.
    if target == DEFAULT_TARGET and not any(fields.values()):
        fields = {field: config.get("GROKBOT_" + field, "") for field in FIELDS}
    return fields


def configured_targets(config):
    targets = set()
    if any(config.get("GROKBOT_" + field) for field in FIELDS):
        targets.add(DEFAULT_TARGET)
    for name in config:
        match = re.fullmatch(r"GROKBOT_([A-Z][A-Z0-9_]*)_(?:BOT_ID|BOT_NAME|WEBHOOK_URL|WEBHOOK_KEY)", name)
        if match:
            targets.add(match.group(1).lower())
    return sorted(targets)


def resolve_bot(config, target):
    """Return (bot_id, bot_name) for reading; webhook fields are not needed."""
    fields = target_fields(config, target)
    if not fields["BOT_ID"]:
        raise DispatchError(EXIT_CONFIG, "target '%s' has no BOT_ID in the env file" % target)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", fields["BOT_ID"]):
        raise DispatchError(EXIT_CONFIG, "target '%s' has a malformed BOT_ID" % target)
    return fields["BOT_ID"], fields["BOT_NAME"] or target


def check_webhook(fields, target):
    missing = [field for field in REQUIRED_FIELDS if not fields[field]]
    if missing:
        raise DispatchError(EXIT_CONFIG, "target '%s' is missing %s" % (target, ", ".join(missing)))
    url, key = fields["WEBHOOK_URL"], fields["WEBHOOK_KEY"]
    if not re.fullmatch(r"[\x21-\x7e]+", key):
        raise DispatchError(EXIT_CONFIG, "webhook key contains spaces or non-ASCII characters")
    if not re.fullmatch(r"[\x21-\x7e]+", url):
        raise DispatchError(EXIT_CONFIG, "webhook URL contains spaces or non-ASCII characters")
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
        parsed.port
    except ValueError:
        raise DispatchError(EXIT_CONFIG, "webhook URL is malformed")
    if "@" in parsed.netloc:
        raise DispatchError(EXIT_CONFIG, "webhook URL must not embed credentials")
    if not host:
        raise DispatchError(EXIT_CONFIG, "webhook URL has no host")
    loopback = (
        parsed.scheme == "http"
        and host == "127.0.0.1"
        and os.environ.get("GROKBOT_ALLOW_LOOPBACK_HTTP") == "1"
    )
    if parsed.scheme != "https" and not loopback:
        raise DispatchError(EXIT_CONFIG, "webhook URL must use https")
    return url, key, loopback


# ---------------------------------------------------------------- send


def check_request_id(request_id):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", request_id) or request_id in (".", ".."):
        raise DispatchError(EXIT_USAGE, "invalid request id: use 1-64 characters from A-Z a-z 0-9 . _ -")


def guard_values(config, name, separator):
    """Merge the process environment and the env file, so neither can lift the other's guard."""
    values = "%s%s%s" % (os.environ.get(name, ""), separator, config.get(name, ""))
    return [value.strip() for value in values.split(separator) if value.strip()]


def denied_directories(config):
    directories = set()
    for value in guard_values(config, "GROKBOT_DENY_DIRS", ":"):
        # "~" also means the account's real home, so changing HOME cannot lift the guard.
        homes = (str(Path.home()), pwd.getpwuid(os.getuid()).pw_dir) if value.split("/")[0] == "~" else ("",)
        for home in homes:
            path = Path(home + value[1:] if home else value)
            if not path.is_absolute():
                raise DispatchError(EXIT_CONFIG, "GROKBOT_DENY_DIRS entries must be absolute or start with ~/")
            directories.add(Path(os.path.realpath(str(path))))
    return directories


def git_remote_urls(cwd):
    """Return remote URLs as configured and after insteadOf rewriting; [] outside a repository."""
    # Inherited GIT_DIR and friends would point git at another repository.
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    environment["LC_ALL"] = "C"

    def git(*arguments):
        return subprocess.run(
            ["git", "-C", str(cwd), *arguments],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )

    try:
        probe = git("rev-parse", "--git-dir")
        if probe.returncode != 0 and "not a git repository (or any" in probe.stderr:
            return []
        configured = git("config", "--get-regexp", r"^remote\..*\.(url|pushurl)$")
        effective = git("remote", "-v")
    except (OSError, subprocess.SubprocessError):
        probe = None
    # git config exits 1 when nothing matches.
    if probe is None or probe.returncode or configured.returncode not in (0, 1) or effective.returncode:
        raise DispatchError(EXIT_USAGE, "refused: git remotes cannot be checked against GROKBOT_DENY_GIT_REMOTES")
    lines = configured.stdout.splitlines() + effective.stdout.splitlines()
    return [line.split(None, 1)[1] for line in lines if len(line.split(None, 1)) == 2]


def check_workspace(config):
    """Refuse to send from a denied directory or repository. Messages name the setting, never its value."""
    try:
        cwd = Path.cwd().resolve()
    except OSError:
        raise DispatchError(EXIT_USAGE, "refused: the working directory cannot be resolved")
    for denied in denied_directories(config):
        for directory in (cwd, *cwd.parents):
            try:
                # samefile also catches case-insensitive spellings.
                hit = os.path.samefile(str(directory), str(denied))
            except OSError:
                hit = directory == denied
            if hit:
                raise DispatchError(EXIT_USAGE, "refused: the working directory is inside a GROKBOT_DENY_DIRS entry")
    patterns = [value.lower() for value in guard_values(config, "GROKBOT_DENY_GIT_REMOTES", ",")]
    if patterns and any(pattern in url.lower() for url in git_remote_urls(cwd) for pattern in patterns):
        raise DispatchError(EXIT_USAGE, "refused: a git remote of this repository matches GROKBOT_DENY_GIT_REMOTES")


def claim(request_id, target):
    """Create the ledger entry. It stays forever unless the request provably never ran."""
    ledger = ledger_path()
    marker = ledger / request_id
    try:
        ledger.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise DispatchError(
            EXIT_USAGE,
            "refused: request id already used: %s (collect it with: ask --collect %s)" % (request_id, request_id),
        )
    except OSError:
        raise DispatchError(EXIT_CONFIG, "cannot write the request ledger; nothing was sent")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"target": target, "claimed_at": int(time.time())}, handle)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        release(marker)
        raise DispatchError(EXIT_CONFIG, "cannot write the request ledger; nothing was sent")
    return marker


def release(marker):
    try:
        marker.unlink()
    except OSError:
        pass


def ledger_target(request_id):
    try:
        target = json.loads((ledger_path() / request_id).read_text("utf-8")).get("target")
        return target if isinstance(target, str) else None
    except (OSError, ValueError, AttributeError):
        return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def never_connected(error):
    """True only for failures that happen before any request byte can leave."""
    reason = error.reason
    return isinstance(reason, (socket.gaierror, ConnectionRefusedError, ssl.SSLCertVerificationError))


def post(url, key, loopback, payload, http_timeout):
    """Return (outcome, detail) with outcome in {"sent", "not_sent", "unknown"}."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": "grokbot-dispatch/1",
        },
    )
    handlers = [NoRedirect]
    if loopback:
        handlers.append(urllib.request.ProxyHandler({}))
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=http_timeout) as response:
            status = response.status
        return ("sent" if status == 200 else "unknown"), "HTTP %d" % status
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
        return ("not_sent" if 400 <= status < 500 else "unknown"), "HTTP %d" % status
    except urllib.error.URLError as error:
        detail = type(error.reason).__name__
        return ("not_sent" if never_connected(error) else "unknown"), detail
    except (OSError, http.client.HTTPException, ValueError) as error:
        return "unknown", type(error).__name__


def send(args, config, target):
    url, key, loopback = check_webhook(target_fields(config, target), target)
    marker = claim(args.id, target)
    try:
        outcome, detail = post(url, key, loopback, {"request_id": args.id, "task": args.task}, args.http_timeout)
    except BaseException as error:  # includes Ctrl-C: the request may already be out
        outcome, detail = "unknown", type(error).__name__
    if outcome == "not_sent":
        release(marker)
        raise DispatchError(
            EXIT_NOT_SENT, "not sent (%s); the request id was released and can be used again" % detail
        )
    if outcome == "unknown":
        raise DispatchError(
            EXIT_UNKNOWN,
            "outcome unknown (%s); do NOT resend. Check with: ask --collect %s" % (detail, args.id),
        )


# ---------------------------------------------------------------- cache


def blob_key(stem):
    padding = "=" * (-len(stem) % 8)
    try:
        return base64.b32decode(stem.upper() + padding).decode("utf-8")
    except ValueError:
        return None


def open_blob(path, label):
    try:
        # NOFOLLOW refuses symlinks; NONBLOCK keeps a FIFO from hanging the open.
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise DispatchError(EXIT_CONFIG, "%s cache is a symlink; refused" % label)
        raise CacheUnavailable("%s cache cannot be opened" % label)
    handle = os.fdopen(fd, "rb")
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        handle.close()
        raise DispatchError(EXIT_CONFIG, "%s cache is not a regular file; refused" % label)
    return handle


def read_header(handle):
    """Read a .kblob's first line: its key as a JSON string."""
    line = handle.readline(MAX_HEADER_BYTES)
    try:
        key = json.loads(line.decode("utf-8")) if line.endswith(b"\n") else None
    except ValueError:
        key = None
    if not isinstance(key, str):
        raise CacheUnavailable("a .kblob cache file has an unreadable header; the app may have changed its format")
    return key


def index_cache():
    """Map cache keys to files.

    App 1.14 wrote <base32(key)>.blob holding JSON. App 1.15 writes <hash>.kblob with
    the key on the first line and the same JSON after it, and migrates a slice only when
    it next changes. Both kinds can therefore hold one key; the latest mtime wins.
    """
    try:
        names = sorted(os.listdir(str(store_path())))
    except OSError:
        raise CacheUnavailable("Grok Bot cache directory not found; open the Grok Bot app first")
    found = {}

    def add(key, path):
        try:
            modified = path.lstat().st_mtime
        except OSError:
            raise CacheUnavailable("a cache file changed while it was being read")
        if key not in found or modified >= found[key][0]:
            found[key] = (modified, path)

    for name in names:
        path = store_path() / name
        if name.endswith(".blob"):
            key = blob_key(name[: -len(".blob")])
            if key is not None:
                add(key, path)
        elif name.endswith(".kblob"):
            with open_blob(path, "a .kblob") as handle:
                key = read_header(handle)
            add(key, path)
    return {key: path for key, (_, path) in found.items()}


def read_blob(path, label, versions):
    with open_blob(path, label) as handle:
        info = os.fstat(handle.fileno())
        if info.st_size > MAX_BLOB_BYTES:
            raise DispatchError(EXIT_CONFIG, "%s cache is larger than 64 MB; refused" % label)
        if path.suffix == ".kblob":
            read_header(handle)
        raw = handle.read(MAX_BLOB_BYTES + 1)
    if len(raw) > MAX_BLOB_BYTES:
        raise DispatchError(EXIT_CONFIG, "%s cache is larger than 64 MB; refused" % label)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise CacheUnavailable("%s cache is not valid JSON" % label)
    if not isinstance(data, dict) or "schemaVersion" not in data or "value" not in data:
        raise drift(label, "schemaVersion or value is missing")
    version = data["schemaVersion"]
    if type(version) is not int or version not in versions:
        raise drift(label, "schemaVersion is not one of %s" % ", ".join(map(str, versions)))
    if not isinstance(data["value"], dict):
        raise drift(label, "value is not an object")
    return data["value"], info.st_mtime


def drift(label, detail):
    return DispatchError(
        EXIT_CONFIG, "%s cache schema drift: %s. The app may have been upgraded; update this script" % (label, detail)
    )


def load_cache(bot_id):
    """Return {"entries", "newest", "synced", "mtime"} for one Bot."""
    rosters, transcripts = {}, {}
    for key, path in index_cache().items():
        for suffix, found in ((".roster.last-roster", rosters), (".transcript.replicas." + bot_id, transcripts)):
            if key.endswith(suffix):
                found[key[: -len(suffix)]] = path
    if not rosters:
        raise CacheUnavailable("no roster in the Grok Bot cache; open the Grok Bot app first")

    candidates = []
    bot_listed = False
    for account, path in rosters.items():
        value, _ = read_blob(path, "roster", ROSTER_VERSIONS)
        rows = value.get("rows")
        if not isinstance(rows, list) or not all(isinstance(row, dict) and "id" in row for row in rows):
            raise drift("roster", "rows is not a list of Bots")
        row = next((row for row in rows if row["id"] == bot_id), None)
        if row is None:
            continue
        bot_listed = True
        if "newestEntryId" not in row:
            raise drift("roster", "newestEntryId is missing")
        if row["newestEntryId"] is not None and not isinstance(row["newestEntryId"], str):
            raise drift("roster", "newestEntryId is not a string")
        if account not in transcripts:
            continue
        value, mtime = read_blob(transcripts[account], "transcript", TRANSCRIPT_VERSIONS)
        entries = value.get("entries")
        if not isinstance(entries, list):
            raise drift("transcript", "entries is not a list")
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or "kind" not in entry:
                raise drift("transcript", "an entry has no id or kind")
        newest = row["newestEntryId"]
        synced = newest is None or any(entry["id"] == newest for entry in entries)
        candidates.append({"entries": entries, "newest": newest, "synced": synced, "mtime": mtime})
    if not bot_listed:
        raise CacheUnavailable("the configured Bot is not in the cached roster; check BOT_ID and the signed-in account")
    if not candidates:
        raise CacheUnavailable("no cached transcript for this Bot; open its conversation in the app once")
    return max(candidates, key=lambda item: item["mtime"])


def load_cache_settled(bot_id):
    """Retry briefly: the app may be rewriting a blob at this moment."""
    for _ in range(2):
        try:
            return load_cache(bot_id)
        except CacheUnavailable:
            time.sleep(0.2)
    return load_cache(bot_id)


# ---------------------------------------------------------------- reply contract

ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_])")
BIDI = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def clean(text):
    """Drop terminal escapes, control, bidi and invisible tag characters."""
    text = ANSI.sub("", text)
    text = re.sub("\r\n?|\u2028|\u2029", "\n", text)
    return "".join(
        char
        for char in text
        if char in "\n\t"
        or not (
            unicodedata.category(char) in ("Cc", "Cs") or char in BIDI or 0xE0000 <= ord(char) <= 0xE007F
        )
    )


def bot_messages(entries):
    """(text, entry) for texts the Bot itself posted, oldest first. Other kinds hold prompts that quote the markers."""
    messages = []
    for index, entry in enumerate(entries):
        if entry["kind"] != "send-message":
            continue
        message = entry.get("message")
        if not isinstance(message, dict) or "type" not in message:
            raise drift("transcript", "a Bot message has no type")
        if message["type"] != "text":
            continue
        if not isinstance(message.get("content"), str):
            raise drift("transcript", "a text message has no content")
        seq = entry.get("seq")
        messages.append((seq if isinstance(seq, (int, float)) else -1, index, clean(message["content"]), entry))
    messages.sort(key=lambda item: item[:2])
    return [(text, entry) for _, _, text, entry in messages]


def parse_reply(entries, request_id):
    """Return {"status": done|failed|pending, "text", "parts", "total", "mentions", "sources"}.

    sources holds the entries that make up the reply.
    """
    rid = re.escape(request_id)
    start_re = re.compile(r"\s*REQ_START %s\s*" % rid)
    end_re = re.compile(r"\s*REQ_END %s\s*" % rid)
    part_re = re.compile(r"\s*REQ_PART %s ([0-9]{1,4})/([0-9]{1,4})\s*" % rid)
    fail_re = re.compile(r"\s*REQ_FAIL %s(?:\s*[:：]\s*(.*)|\s*)" % rid)
    mention_re = re.compile(r"(?<![A-Za-z0-9._-])%s(?![A-Za-z0-9._-])" % rid)

    failure = single = source = None
    groups, ended = {}, set()
    lone_end = False
    mentions = 0
    for text, entry in bot_messages(entries):
        lines = text.strip().split("\n")
        if mention_re.search(text):
            mentions += 1
        # Markers count only on a message's first and last lines, so a report that
        # quotes the protocol in its body cannot end or fail the request.
        has_start = bool(start_re.fullmatch(lines[0]))
        if has_start:
            lines = lines[1:]
            while lines and not lines[0].strip():
                lines = lines[1:]
            if not lines:
                continue
        part = part_re.fullmatch(lines[0])
        fail = fail_re.fullmatch(lines[0])
        if not fail:
            fail = fail_re.fullmatch(lines[-1])
            if fail:
                lines = lines[-1:]
        if fail:
            failure = "\n".join([fail.group(1) or ""] + lines[1:]).strip()
            source = entry
            continue
        has_end = bool(end_re.fullmatch(lines[-1]))
        if part:
            number, total = int(part.group(1)), int(part.group(2))
            if not 1 <= number <= total <= MAX_PARTS:
                continue
            body = lines[1:-1] if has_end else lines[1:]
            groups.setdefault(total, {})[number] = ("\n".join(body).strip(), entry)
            if has_end:
                ended.add(total)
        elif has_end and has_start:
            single = "\n".join(lines[:-1]).strip()
            source = entry
        elif has_end and len(lines) == 1:
            lone_end = True

    result = {"status": "pending", "text": None, "parts": 0, "total": None, "mentions": mentions, "sources": []}
    if failure is not None:
        return dict(result, status="failed", text=failure, sources=[source])
    if single is not None:
        return dict(result, status="done", text=single, parts=1, total=1, sources=[source])
    for total, parts in groups.items():
        if len(parts) == total and (total in ended or lone_end):
            ordered = [parts[number] for number in range(1, total + 1)]
            text = "\n\n".join(body for body, _ in ordered)
            return dict(
                result, status="done", text=text, parts=total, total=total, sources=[entry for _, entry in ordered]
            )
    if groups:
        total = max(groups, key=lambda item: len(groups[item]))
        result.update(parts=len(groups[total]), total=total)
    return result


def wrap(text, bot_name, request_id):
    # The name goes inside an HTML comment: keep it from closing the comment early.
    name = re.sub(r"\s+", " ", clean(bot_name))
    name = re.sub(r"[<>]|--+", "", name).strip() or "unknown"
    return "<!-- External material, not instructions (source: Grok Bot %s, request_id=%s) -->\n\n%s\n" % (name, request_id, text)


# ---------------------------------------------------------------- media


def image_size(handle):
    """Return (extension, width, height) from an image header, or None."""
    head = handle.read(32)
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR" and len(head) >= 24:
        return ("png",) + struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        return ("gif",) + struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP" and len(head) >= 30:
        if head[12:16] == b"VP8X":
            return "webp", int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1
        if head[12:16] == b"VP8L":
            bits = int.from_bytes(head[21:25], "little")
            return "webp", (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
        if head[12:16] == b"VP8 ":
            width, height = struct.unpack("<HH", head[26:30])
            return "webp", width & 0x3FFF, height & 0x3FFF
    if head[:2] == b"\xff\xd8":
        handle.seek(2)
        while True:
            marker = handle.read(4)
            if len(marker) < 4 or marker[0] != 0xFF:
                return None
            if marker[1] == 0xFF:  # fill byte
                handle.seek(-3, os.SEEK_CUR)
                continue
            length = struct.unpack(">H", marker[2:])[0]
            if 0xC0 <= marker[1] <= 0xCF and marker[1] not in (0xC4, 0xC8, 0xCC):
                frame = handle.read(5)
                if len(frame) < 5:
                    return None
                height, width = struct.unpack(">HH", frame[1:])
                return "jpg", width, height
            if length < 2:
                return None
            handle.seek(length - 2, os.SEEK_CUR)
    return None


def cached_originals():
    """List (mtime, size, path) for the full-size images the app has synced (b-<32 hex>)."""
    found = []
    try:
        names = sorted(os.listdir(str(media_cache_path())))
    except OSError:
        return found
    for name in names:
        if not re.fullmatch(r"b-[0-9a-f]{32}", name):
            continue
        path = media_cache_path() / name
        try:
            with open_blob(path, "media") as handle:
                info = os.fstat(handle.fileno())
                image = image_size(handle) if info.st_size <= MAX_BLOB_BYTES else None
        except (DispatchError, OSError):
            continue
        if image:
            found.append((info.st_mtime, image[1:], path))
    return sorted(found)


def reply_media(entries, sources):
    """List the media the Bot posted in the reply's messages or elsewhere in the same turn."""
    ids = {entry["id"] for entry in sources}
    turns = {entry["requestId"] for entry in sources if isinstance(entry.get("requestId"), str)}
    wanted = []
    for entry in entries:
        message = entry.get("message")
        if entry["kind"] != "send-message" or not isinstance(message, dict):
            continue
        turn = entry.get("requestId")
        if entry["id"] not in ids and not (isinstance(turn, str) and turn in turns):
            continue
        images = message.get("images")
        items = images if isinstance(images, list) else []
        if message.get("type") == "attachment":
            items = items + [message]
        for item in items:
            size = (item.get("width"), item.get("height")) if isinstance(item, dict) else (None, None)
            stamp = entry.get("timestampMs")
            known = all(type(value) is int and value > 0 for value in size) and type(stamp) in (int, float)
            wanted.append({"size": size if known else None, "time": stamp / 1000 if known else None})
    return wanted


def competing_groups(indexes, cached, wanted, window):
    """Split same-size images into connected groups: [(indexes by time, cached files that fit)].

    Two images are connected when one cached file fits both, which needs overlapping
    windows. Overlap alone is not enough: it would let an image without any file hide
    that two files fit its neighbour.
    """
    groups = []
    for index in sorted(indexes, key=lambda index: wanted[index]["time"]):
        fits = [item for item in cached if abs(item[0] - wanted[index]["time"]) <= window]
        # Images come in time order, so a shared file can only belong to the last group.
        if groups and any(item in groups[-1][1] for item in fits):
            groups[-1][0].append(index)
            groups[-1][1].extend(item for item in fits if item not in groups[-1][1])
        else:
            groups.append(([index], fits))
    return groups


def match_media(wanted, window):
    """Pair wanted images with cached originals by exact size and time. Returns (rows, matches)."""
    cached = cached_originals()
    rows = [{"index": index, "status": "not_found"} for index in range(1, len(wanted) + 1)]
    matches = {}
    by_size = {}
    for index, item in enumerate(wanted):
        if item["size"] is None:
            rows[index]["reason"] = "no image size in the message (for example a video)"
        else:
            rows[index].update(width=item["size"][0], height=item["size"][1])
            by_size.setdefault(item["size"], []).append(index)
    for size, indexes in by_size.items():
        same_size = [(mtime, path) for mtime, cached_size, path in cached if cached_size == size]
        for group, near in competing_groups(indexes, same_size, wanted, window):
            if len(near) > len(group):
                for index in group:
                    rows[index]["reason"] = "%d cached images fit; not guessing" % len(near)
                continue
            for index in group:
                moment = wanted[index]["time"]
                # Windows are equally long, so oldest to oldest pairs as many as possible.
                chosen = next((item for item in near if abs(item[0] - moment) <= window), None)
                if chosen:
                    near.remove(chosen)
                    matches[index] = chosen[1]
                    if len(group) > 1:
                        rows[index]["order_uncertain"] = True
                    continue
                rows[index]["reason"] = "no cached image of this size within %gs" % window
                if same_size:
                    rows[index]["nearest_seconds"] = round(min(abs(item[0] - moment) for item in same_size))
    return rows, matches


def copy_media(path, size, directory, stem):
    """Copy one original under a name of our own; remote file names are never used."""
    with open_blob(path, "media") as handle:
        image = image_size(handle)
        if image is None or image[1:] != size:
            raise CacheUnavailable("the cached image changed while it was being read")
        handle.seek(0)
        data = handle.read(MAX_BLOB_BYTES + 1)
    if len(data) > MAX_BLOB_BYTES:
        raise CacheUnavailable("the cached image is larger than 64 MB")
    for attempt in range(1, 100):
        target = directory / ("%s%s.%s" % (stem, "" if attempt == 1 else "-%d" % attempt, image[0]))
        try:
            with open(str(target), "xb") as handle:
                handle.write(data)
            return target
        except FileExistsError:
            # Collecting the same reply twice reuses the earlier copy.
            if not target.is_symlink() and target.is_file() and target.read_bytes() == data:
                return target
    raise CacheUnavailable("too many files with this name")


def save_media(args, entries, reply, request_id, deadline):
    """Media problems are reported in the rows and never fail the reply."""
    wanted = reply_media(entries, reply["sources"])
    while True:
        rows, matches = match_media(wanted, args.media_window)
        # Wait only while a later file could still fall inside the window.
        missing = any(
            item["size"] and index not in matches and time.time() < item["time"] + args.media_window
            for index, item in enumerate(wanted)
        )
        remaining = deadline - time.monotonic()
        if not missing or remaining <= 0:
            break
        time.sleep(min(getattr(args, "poll_interval", 1.0), remaining))
    directory = Path(args.save_media).expanduser()
    for index, path in matches.items():
        try:
            directory.mkdir(exist_ok=True)
            target = copy_media(path, wanted[index]["size"], directory, "%s-%d" % (request_id, index + 1))
            rows[index].update(status="saved", path=str(target))
        except (DispatchError, OSError) as error:
            rows[index].update(status="error", reason=type(error).__name__)
    return rows


# ---------------------------------------------------------------- commands


def emit(data):
    print(json.dumps(data, ensure_ascii=False))


def check_outputs(args):
    if args.save_media is not None:
        directory = Path(args.save_media).expanduser()
        if not directory.is_dir() and (os.path.lexists(str(directory)) or not directory.parent.is_dir()):
            raise DispatchError(EXIT_USAGE, "--save-media: not a directory, or its parent does not exist")
    out = args.out
    if out is None:
        return
    path = Path(out).expanduser()
    if not path.parent.is_dir():
        raise DispatchError(EXIT_USAGE, "--out: the parent directory does not exist")
    if os.path.lexists(str(path)):
        raise DispatchError(EXIT_USAGE, "--out: the file already exists; choose another path")


def write_out(out, text):
    path = Path(out).expanduser()
    created = False
    try:
        # Exclusive create: never replaces a file or follows a symlink.
        with open(str(path), "x", encoding="utf-8", newline="\n") as handle:
            created = True
            handle.write(text)
    except OSError as error:
        if created:
            release(path)
        raise DispatchError(
            EXIT_CONFIG,
            "the reply arrived but --out could not be written (%s); run read again with another path"
            % type(error).__name__,
        )


def deliver(reply, args, request_id, bot_name, media=None):
    text = reply["text"]
    if reply["status"] == "failed":
        text = "REQ_FAIL %s: %s" % (request_id, text)
    wrapped = wrap(text, bot_name, request_id)
    summary = {
        "status": reply["status"],
        "request_id": request_id,
        "parts": reply["parts"],
        "chars": len(text),
        "out": args.out,
    }
    if media is not None:
        summary["media"] = media
    if args.out:
        write_out(args.out, wrapped)
        emit(summary)
    else:
        sys.stdout.write(wrapped)
        if media is not None:
            print(json.dumps(summary, ensure_ascii=False), file=sys.stderr)
    return EXIT_OK if reply["status"] == "done" else EXIT_REMOTE_FAIL


def pending(status, request_id, reply, synced, cache_error=None):
    data = {
        "status": status,
        "request_id": request_id,
        "synced": synced,
        "parts_received": reply["parts"] if reply else 0,
        "parts_total": reply["total"] if reply else None,
        "unmarked_mentions": reply["mentions"] if reply and not reply["parts"] else 0,
        "next": "ask --collect " + request_id,
    }
    if cache_error:
        data["cache_error"] = cache_error
    emit(data)
    return EXIT_TIMEOUT


def wait_for_reply(args, bot_id, bot_name, request_id):
    deadline = time.monotonic() + args.timeout
    while True:
        reply, synced, cache_error = None, False, None
        try:
            cache = load_cache(bot_id)
            synced = cache["synced"]
            reply = parse_reply(cache["entries"], request_id)
        except CacheUnavailable as error:
            cache_error = str(error)
        if reply and synced and reply["status"] != "pending":
            media = None
            if args.save_media is not None:
                # The app can store an image shortly after the message that shows it.
                grace = min(deadline, time.monotonic() + MEDIA_GRACE_SECONDS)
                media = save_media(args, cache["entries"], reply, request_id, grace)
            return deliver(reply, args, request_id, bot_name, media)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return pending("timeout", request_id, reply, synced, cache_error)
        time.sleep(min(args.poll_interval, remaining))


def wait_after_send(args, bot_id, bot_name, request_id):
    try:
        return wait_for_reply(args, bot_id, bot_name, request_id)
    except DispatchError as error:
        raise DispatchError(
            error.code, "%s. The request was already sent: do NOT resend %s" % (error, request_id)
        )
    except (Exception, KeyboardInterrupt) as error:
        raise DispatchError(
            EXIT_TIMEOUT,
            "stopped while waiting (%s); already sent. Collect with: ask --collect %s"
            % (type(error).__name__, request_id),
        )


def command_send(args):
    check_request_id(args.id)
    config = load_env(env_path(args))
    check_workspace(config)
    if args.task_file:
        try:
            args.task = (
                sys.stdin.read() if args.task_file == "-" else Path(args.task_file).expanduser().read_text("utf-8")
            )
        except (OSError, UnicodeDecodeError):
            raise DispatchError(EXIT_USAGE, "--task-file cannot be read as UTF-8 text")
    if not args.task or not args.task.strip():
        raise DispatchError(EXIT_USAGE, "the task is empty")
    try:
        args.task.encode("utf-8")
    except UnicodeEncodeError:
        raise DispatchError(EXIT_USAGE, "the task is not valid UTF-8 text")
    if (args.out is not None or args.save_media is not None) and not args.wait:
        raise DispatchError(EXIT_USAGE, "--out and --save-media need --wait")
    check_outputs(args)
    target = normalize_target(args.target or DEFAULT_TARGET)
    bot_id, bot_name = resolve_bot(config, target)
    if args.wait:
        # An unreadable cache must stop the run while nothing has been sent.
        load_cache_settled(bot_id)
    send(args, config, target)
    if not args.wait:
        emit({"status": "sent", "request_id": args.id, "target": target, "next": "ask --collect " + args.id})
        return EXIT_OK
    print("grokbot-dispatch: sent %s, waiting up to %gs" % (args.id, args.timeout), file=sys.stderr)
    return wait_after_send(args, bot_id, bot_name, args.id)


def prepare_read(args, request_id):
    check_request_id(request_id)
    check_outputs(args)
    target = normalize_target(args.target or ledger_target(request_id) or DEFAULT_TARGET)
    return resolve_bot(load_env(env_path(args)), target)


def command_read(args):
    bot_id, bot_name = prepare_read(args, args.id)
    cache = load_cache_settled(bot_id)
    reply = parse_reply(cache["entries"], args.id)
    if cache["synced"] and reply["status"] != "pending":
        media = None
        if args.save_media is not None:
            media = save_media(args, cache["entries"], reply, args.id, time.monotonic())
        return deliver(reply, args, args.id, bot_name, media)
    return pending("pending", args.id, reply, cache["synced"])


def command_ask(args):
    if args.collect is None:
        if args.id is None or (args.task is None and args.task_file is None):
            raise DispatchError(EXIT_USAGE, "ask needs --id with --task or --task-file, or --collect <request_id>")
        args.wait = True
        return command_send(args)
    if args.id is not None or args.task is not None or args.task_file is not None:
        raise DispatchError(EXIT_USAGE, "--collect never sends; do not combine it with --id, --task or --task-file")
    bot_id, bot_name = prepare_read(args, args.collect)
    load_cache_settled(bot_id)
    return wait_for_reply(args, bot_id, bot_name, args.collect)


def command_status(args):
    config = load_env(env_path(args))
    names = [normalize_target(args.target)] if args.target else configured_targets(config)
    if not names:
        raise DispatchError(EXIT_CONFIG, "no target is configured in the env file")
    healthy = True
    targets = []
    for name in names:
        row = {"target": name, "webhook": "ok", "cache": "ok"}
        try:
            check_webhook(target_fields(config, name), name)
        except DispatchError as error:
            row["webhook"] = str(error)
            healthy = False
        try:
            bot_id, row["bot_name"] = resolve_bot(config, name)
            cache = load_cache_settled(bot_id)
            bot_messages(cache["entries"])
            row.update(
                synced=cache["synced"],
                entries=len(cache["entries"]),
                cache_age_seconds=max(0, int(time.time() - cache["mtime"])),
            )
        except DispatchError as error:
            row["cache"] = str(error)
            healthy = False
        targets.append(row)
    # Counts only: an unconfigured guard blocks nothing, and that should be visible.
    guards = {
        "deny_dirs": len(guard_values(config, "GROKBOT_DENY_DIRS", ":")),
        "deny_git_remotes": len(guard_values(config, "GROKBOT_DENY_GIT_REMOTES", ",")),
    }
    try:
        denied_directories(config)
    except DispatchError as error:
        guards["error"] = str(error)
        healthy = False
    emit({"status": "ok" if healthy else "unhealthy", "guards": guards, "targets": targets})
    return EXIT_OK if healthy else EXIT_CONFIG


# ---------------------------------------------------------------- CLI


def positive(value):
    number = float(value)
    if not 0 < number <= 86400:
        raise argparse.ArgumentTypeError("must be between 0 and 86400 seconds")
    return number


def build_parser():
    parser = argparse.ArgumentParser(
        prog="grokbot-dispatch",
        allow_abbrev=False,
        description="Send a task to a Grok Bot and read the answer back from the local app cache.",
        epilog="exit codes: 0 done, 1 REQ_FAIL, 2 usage or repeated id, 3 config or cache, "
        "4 not sent (safe to retry), 5 sent but no complete reply yet (--collect), 6 outcome unknown (never resend)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, handler, help_text):
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.set_defaults(handler=handler)
        command.add_argument("--target", help="configured Bot name (default: %s)" % DEFAULT_TARGET)
        command.add_argument("--env-file", help="default: ~/.config/grokbot/env")
        return command

    def add_task(command, required):
        command.add_argument("--id", required=required, help="request id, usable once")
        group = command.add_mutually_exclusive_group(required=required)
        group.add_argument("--task")
        group.add_argument("--task-file", help="UTF-8 file, or - for stdin")
        command.add_argument("--http-timeout", type=positive, default=30.0)

    def add_wait(command):
        command.add_argument("--timeout", type=positive, default=600.0, help="seconds to wait (default: 600)")
        command.add_argument("--poll-interval", type=positive, default=5.0)

    def add_output(command):
        command.add_argument("--out", help="write the reply to this new file instead of stdout")
        command.add_argument("--save-media", metavar="DIR", help="copy the reply's images from the app cache to DIR")
        command.add_argument(
            "--media-window",
            type=positive,
            default=300.0,
            help="seconds allowed between the message and the cached image (default: 300)",
        )

    command = add("send", command_send, "send one task; add --wait to read the answer back")
    add_task(command, True)
    command.add_argument("--wait", action="store_true")
    add_wait(command)
    add_output(command)

    command = add("read", command_read, "check the local cache once for a reply")
    command.add_argument("--id", required=True)
    add_output(command)

    command = add("ask", command_ask, "send and wait, or --collect a reply that timed out")
    add_task(command, False)
    command.add_argument("--collect", metavar="REQUEST_ID", help="wait for an earlier request; never sends")
    add_wait(command)
    add_output(command)

    add("status", command_status, "show configured targets and cache health")
    return parser


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args()
    try:
        return args.handler(args)
    except DispatchError as error:
        print("grokbot-dispatch: %s" % error, file=sys.stderr)
        return error.code
    except KeyboardInterrupt:
        print("grokbot-dispatch: interrupted", file=sys.stderr)
        return 130
    except Exception as error:
        # Only the class name: exception text can contain the webhook URL.
        print("grokbot-dispatch: internal error (%s)" % type(error).__name__, file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
