#!/bin/zsh
# Send the worktree-flow sync reminder (branches stuck in test) to the owner's own Feishu DM.
# Usage: zsh notify.zsh [--dry-run] <report-file>
#   --dry-run  print recipient and text, and run lark-cli's own --dry-run; sends nothing
# The app bot DMs the logged-in Feishu user: open_id from `lark-cli auth status --json`.
# There is no option or environment variable to send to anyone else; if that id cannot be
# resolved, or lark-cli's dry-run does not confirm receive_id == the logged-in user, nothing is sent.
# An empty report (nothing overdue) sends nothing and exits 0.
# After a successful send it runs `worktree_flow.py ack-reminder --report <file>`, so a
# `sync --changes-only` list counts as sent only once it really was (a failed send is retried).
set -u

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; }

dry=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; break ;;
    -*) echo "notify: unknown option $1 (see --help)" >&2; exit 2 ;;
    *) break ;;
  esac
done
report="${1:-}"
if [ -z "$report" ] || [ ! -f "$report" ]; then
  echo "notify: report not found: ${report:-<missing>} (run: worktree_flow.py sync --report <file>)" >&2; exit 2
fi
as=bot  # the app bot DMs the owner, as weekly-review and the attention-notify hook do

# At most 40 lines; mask anything that looks like a credential before it leaves the machine.
text="$(head -n 40 "$report" | python3 -I -c 'import re,sys
t=sys.stdin.read()
t=re.sub(r"(?i)\b(gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})\b","***",t)
t=re.sub(r"(?i)((?:token|secret|password|passwd|api[_-]?key)\s*[=:]\s*)\S+",r"\1***",t)
t=re.sub(r"\bou_[A-Za-z0-9]+","ou_***",t)
sys.stdout.write(t.strip())')"
if [ "$(grep -c '' "$report")" -gt 40 ]; then
  text="$text
(report truncated to 40 lines: $report)"
fi
empty=0
if [ -z "$text" ]; then
  [ "$dry" = "1" ] || exit 0
  # A dry run still proves who would receive a message; the real run sends nothing for an empty report.
  empty=1
  text="(empty report: nothing overdue)"
fi

lark="$(command -v lark-cli 2>/dev/null)"
if [ -z "$lark" ]; then
  lark="$(find "$HOME/.nvm/versions/node" -path '*/bin/lark-cli' 2>/dev/null | tail -1)"
fi
if [ -z "$lark" ]; then
  echo "notify: lark-cli not found (install it or add it to PATH)" >&2; exit 1
fi

oid="$("$lark" auth status --json 2>/dev/null | python3 -I -c 'import json,sys
try: print(json.load(sys.stdin)["identities"]["user"]["openId"])
except Exception: pass')"
case "$oid" in ou_*) ;; *) oid="" ;; esac
if [ -z "$oid" ]; then
  echo "notify: no Feishu open_id for the logged-in user (run: lark-cli auth login)" >&2; exit 1
fi
masked="${oid:0:5}…(${#oid} chars)"
digest="$(printf '%s' "$text" | shasum -a 256 | cut -c1-12)"
idem="worktree-flow-$(date +%Y-%m-%d)-$digest"

# Ask lark-cli (dry-run, sends nothing) which user is logged in and confirm the recipient is that user.
# Fields relied on (lark-cli 1.0.100): data.api[0].body.receive_id and data.context.user_open_id.
# stdout only, and any banner before the JSON object is skipped, so notices on stderr cannot break it.
req="$("$lark" im +messages-send --as "$as" --user-id "$oid" --text "$text" --idempotency-key "$idem" --dry-run 2>/dev/null)"
self_ok="$(printf '%s' "$req" | python3 -I -c 'import json,sys
t=sys.stdin.read()
try:
    d=json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
    a=d["data"]["api"][0]["body"]; me=d["data"].get("context",{}).get("user_open_id")
    print("1" if me and a.get("receive_id")==me else "0")
except Exception: print("0")')"
if [ "$self_ok" != "1" ]; then
  echo "notify: refusing to send: cannot confirm the recipient is the logged-in Feishu user (lark-cli dry-run output lacked data.api[0].body.receive_id == data.context.user_open_id; check \`lark-cli --version\`, tested with 1.0.100)" >&2; exit 1
fi

if [ "$dry" = "1" ]; then
  echo "DRY RUN — nothing is sent"
  echo "recipient: self (open_id $masked, the logged-in Feishu user)"
  echo "identity: $as"
  echo "idempotency key: $idem"
  if [ "$empty" = "1" ]; then
    echo "report is empty: nothing overdue, a real run sends nothing"
  else
    echo "text:"
    echo "$text"
  fi
  echo "lark-cli dry-run: ok, receive_id == logged-in user"
  exit 0
fi

# stdout only, parsed from the first `{` like the dry-run: a notice on stderr must not turn a
# delivered message into a reported failure. stderr is kept for the failure message.
errf="$(mktemp "${TMPDIR:-/tmp}/notify-err.XXXXXX")"
out="$("$lark" im +messages-send --as "$as" --user-id "$oid" --text "$text" --idempotency-key "$idem" --json 2>"$errf")"
err="$(cat "$errf" 2>/dev/null)"
rm -f "$errf"
ok="$(printf '%s' "$out" | python3 -I -c 'import json,sys
t=sys.stdin.read()
try:
    d=json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
    print("1" if d.get("ok") or d.get("code")==0 else "0")
except Exception: print("0")')"
if [ "$ok" = "1" ]; then
  echo "sent to self ($masked) as $as"
  flow="$(cd "$(dirname "$0")" && pwd)/worktree_flow.py"
  if ! python3 -I "$flow" ack-reminder --report "$report" >/dev/null; then
    echo "notify: sent, but could not record it as sent; the same reminder may come again" >&2
  fi
else
  echo "notify: send failed; lark-cli said:" >&2
  printf '%s\n%s\n' "$out" "$err" | sed -E 's/ou_[A-Za-z0-9]+/ou_***/g' | head -20 >&2
  exit 1
fi
