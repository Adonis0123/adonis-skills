#!/bin/zsh
# Send the worktree-flow sync reminder (branches stuck in test) to Feishu.
# Usage: zsh notify.zsh [--dry-run] [--config <file>] <report-file>
#   --dry-run  show the target and the message (card JSON or text); sends nothing
#   --config   worktree-flow config (default: $XDG_CONFIG_HOME/worktree-flow/config.json)
# Target: the group chat in config `notify.chat`, posted by the Feishu app whose FEISHU_APP_ID /
# FEISHU_APP_SECRET (and optional FEISHU_DOMAIN=lark) lines are in the file `notify.appEnv`; that app
# must be a member of the chat. Without that config, or when the group send fails, lark-cli's app bot
# DMs the logged-in Feishu user instead, and only after lark-cli's dry-run confirms receive_id == that
# user. Recipients come from the config file only: no option or environment variable sets one.
# The message is the card in <report>.json when sync wrote it for this exact report, else the text.
# An empty report (nothing overdue) sends nothing and exits 0.
# After a successful send it runs `worktree_flow.py ack-reminder --report <file>`, so a
# `sync --changes-only` list counts as sent only once it really was (a failed send is retried).
set -u

usage() { sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; }

dry=0
cfgargs=()
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    --config) [ $# -ge 2 ] || { echo "notify: --config needs a file" >&2; exit 2; }; cfgargs=(--config "$2"); shift 2 ;;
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
flow="$(cd "$(dirname "$0")" && pwd)/worktree_flow.py"
timeout_s=30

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
  # A dry run still proves where a message would go; the real run sends nothing for an empty report.
  empty=1
  text="(empty report: nothing overdue)"
fi
digest="$(printf '%s' "$text" | shasum -a 256 | cut -c1-12)"
idem="worktree-flow-$(date +%Y-%m-%d)-$digest"

# Target and card come from worktree_flow.py, so the config path and the card/report pairing live in one place.
# A real run also asks for the per-repo buttons (config notify.launchLink); creating those links is a
# side effect, so a dry run only says whether they would be added.
planargs=(--report "$report")
[ "$dry" = "1" ] || planargs+=(--buttons)
plan="$(python3 -I "$flow" "${cfgargs[@]}" notify-plan "${planargs[@]}" 2>/dev/null)"
pget() {
  printf '%s' "$plan" | python3 -I -c 'import json,sys
try: v=json.load(sys.stdin).get(sys.argv[1])
except Exception: v=None
print("" if v is None else ("\n".join(v) if isinstance(v,list) else v))' "$1"
}
target="$(pget target)"; chat="$(pget chat)"; appenv="$(pget appEnv)"; card="$(pget card)"
card_plain="$(pget cardPlain)"  # the same card without buttons; set only when buttons were added
[ -n "$plan" ] || echo "notify: could not read the notify plan from $flow (bad config?); using the DM" >&2
[ "$empty" = "1" ] && card=""
pget notes | sed '/^$/d; s/^/notify: /' >&2
[ "$target" = "chat" ] || target="dm"
chat_masked="${chat:0:8}…(${#chat} chars)"

# app_token: sets $api and $tok, a tenant token of the app in $appenv. The id and secret are read by
# python from the file and go to curl on stdin, the token goes to curl on stdin too: none of them is
# ever in argv (ps), on screen or in a log.
app_token() {
  api="$(python3 -I -c 'import sys
d=""
for line in open(sys.argv[1], encoding="utf-8"):
    k,_,v=line.strip().removeprefix("export ").partition("=")
    if k=="FEISHU_DOMAIN": d=v.strip().strip("\"'"'"'")
print("https://open.larksuite.com" if d=="lark" else "https://open.feishu.cn")' "$appenv" 2>/dev/null)"
  [ -n "$api" ] || { tok_err="cannot read $appenv"; return 1; }
  tok="$(python3 -I -c 'import json,sys
e={}
for line in open(sys.argv[1], encoding="utf-8"):
    k,_,v=line.strip().removeprefix("export ").partition("=")
    if k in ("FEISHU_APP_ID","FEISHU_APP_SECRET"): e[k]=v.strip().strip("\"'"'"'")
if not (e.get("FEISHU_APP_ID") and e.get("FEISHU_APP_SECRET")): sys.exit(1)
print(json.dumps({"app_id":e["FEISHU_APP_ID"],"app_secret":e["FEISHU_APP_SECRET"]}))' "$appenv" 2>/dev/null \
    | curl -s -m "$timeout_s" "$api/open-apis/auth/v3/tenant_access_token/internal" \
        -H 'Content-Type: application/json' -d @- 2>/dev/null \
    | python3 -I -c 'import json,sys
try: print(json.load(sys.stdin).get("tenant_access_token") or "")
except Exception: pass')"
  [ -n "$tok" ] || { tok_err="no tenant token (FEISHU_APP_ID / FEISHU_APP_SECRET missing in $appenv, or rejected)"; return 1; }
}

# feishu_brief: one line from an open-platform response: "ok <om_id>", "ok <chat name>" or "code=<n> msg=<text>".
feishu_brief() {
  python3 -I -c 'import json,sys
t=sys.stdin.read()
try: d=json.loads(t)
except Exception: print("no JSON response: " + " ".join(t.split())[:200]); sys.exit()
data=d.get("data") or {}
if d.get("code")==0 and str(data.get("message_id","")).startswith("om_"): print("ok " + data["message_id"])
elif d.get("code")==0 and sys.argv[1]=="chat":
    names=data.get("i18n_names") or {}
    print("ok " + str(data.get("name") or names.get("zh_cn") or next((v for v in names.values() if v), "") or "(name not returned)"))
else: print("code=%s msg=%s" % (d.get("code"), str(d.get("msg",""))[:200]))' "$1"
}

# send_chat: post to $chat as the configured app; prints the result line, returns 0 only on code 0 + om_ id.
# Any other outcome, a timeout included, counts as failed and the caller falls back to the DM (a
# timed-out post that still landed means one duplicate in the DM, which beats losing the reminder).
send_chat() {
  app_token || { chat_res="$tok_err"; return 1; }
  if [ -n "$card" ]; then kind=interactive; else kind=text; fi
  req="$(CARD="$card" TEXT="$text" python3 -I -c 'import json,os,sys
kind=sys.argv[2]
content=os.environ["CARD"] if kind=="interactive" else json.dumps({"text":os.environ["TEXT"]},ensure_ascii=False)
print(json.dumps({"receive_id":sys.argv[1],"msg_type":kind,"content":content,"uuid":sys.argv[3]},ensure_ascii=False))' "$chat" "$kind" "$idem")"
  out="$(curl -s -m "$timeout_s" -X POST "$api/open-apis/im/v1/messages?receive_id_type=chat_id" \
           -H @- -H 'Content-Type: application/json; charset=utf-8' -d "$req" 2>/dev/null <<EOF
Authorization: Bearer $tok
EOF
)"; rc=$?
  chat_res="$(printf '%s' "$out" | feishu_brief send)"
  [ -n "$out" ] || chat_res="no response (curl rc=$rc)"
  case "$chat_res" in "ok om_"*) return 0 ;; *) return 1 ;; esac
}

# chat_name: dry-run check that the app can see the chat (it must be a member to post); sets $chat_res.
chat_name() {
  app_token || { chat_res="$tok_err"; return 1; }
  out="$(curl -s -m "$timeout_s" "$api/open-apis/im/v1/chats/$chat" -H @- 2>/dev/null <<EOF
Authorization: Bearer $tok
EOF
)"
  chat_res="$(printf '%s' "$out" | feishu_brief chat)"
  case "$chat_res" in "ok "*) return 0 ;; *) return 1 ;; esac
}

# dm_prepare: find lark-cli and the logged-in user's open_id, and confirm with lark-cli's dry-run that
# the recipient is that user. Fields relied on (lark-cli 1.0.100): data.api[0].body.receive_id and
# data.context.user_open_id; stdout only, any banner before the JSON object is skipped.
dm_prepare() {
  lark="$(command -v lark-cli 2>/dev/null)"
  [ -n "$lark" ] || lark="$(find "$HOME/.nvm/versions/node" -path '*/bin/lark-cli' 2>/dev/null | tail -1)"
  [ -n "$lark" ] || { dm_err="lark-cli not found (install it or add it to PATH)"; return 1; }
  oid="$("$lark" auth status --json 2>/dev/null | python3 -I -c 'import json,sys
try: print(json.load(sys.stdin)["identities"]["user"]["openId"])
except Exception: pass')"
  case "$oid" in ou_*) ;; *) dm_err="no Feishu open_id for the logged-in user (run: lark-cli auth login)"; return 1 ;; esac
  masked="${oid:0:5}…(${#oid} chars)"
  req="$("$lark" im +messages-send --as bot --user-id "$oid" --text "$text" --idempotency-key "$idem" --dry-run 2>/dev/null)"
  self_ok="$(printf '%s' "$req" | python3 -I -c 'import json,sys
t=sys.stdin.read()
try:
    d=json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
    a=d["data"]["api"][0]["body"]; me=d["data"].get("context",{}).get("user_open_id")
    print("1" if me and a.get("receive_id")==me else "0")
except Exception: print("0")')"
  [ "$self_ok" = "1" ] || { dm_err="refusing to send: cannot confirm the recipient is the logged-in Feishu user (lark-cli dry-run output lacked data.api[0].body.receive_id == data.context.user_open_id; check \`lark-cli --version\`, tested with 1.0.100)"; return 1; }
}

# lark_ok: 1 when lark-cli's stdout (parsed from the first `{`) reports success, else 0.
lark_ok() {
  python3 -I -c 'import json,sys
t=sys.stdin.read()
try:
    d=json.JSONDecoder().raw_decode(t[t.index("{"):])[0]
    print("1" if d.get("ok") or d.get("code")==0 else "0")
except Exception: print("0")'
}

# send_dm: the card first (when there is one), then the plain text if the card is refused.
send_dm() {
  dm_prepare || { echo "notify: $dm_err" >&2; return 1; }
  errf="$(mktemp "${TMPDIR:-/tmp}/notify-err.XXXXXX")"
  ok=0
  if [ -n "$card" ]; then
    out="$("$lark" im +messages-send --as bot --user-id "$oid" --msg-type interactive --content "$card" \
             --idempotency-key "$idem" --json 2>"$errf")"
    ok="$(printf '%s' "$out" | lark_ok)"
    [ "$ok" = "1" ] || echo "notify: DM card refused, sending the text instead" >&2
  fi
  if [ "$ok" != "1" ]; then
    out="$("$lark" im +messages-send --as bot --user-id "$oid" --text "$text" --idempotency-key "$idem-t" \
             --json 2>"$errf")"
    ok="$(printf '%s' "$out" | lark_ok)"
  fi
  err="$(cat "$errf" 2>/dev/null)"
  rm -f "$errf"
  if [ "$ok" = "1" ]; then
    echo "sent to self ($masked) by lark-cli's bot"
    return 0
  fi
  echo "notify: DM send failed; lark-cli said:" >&2
  printf '%s\n%s\n' "$out" "$err" | sed -E 's/ou_[A-Za-z0-9]+/ou_***/g' | head -20 >&2
  return 1
}

if [ "$dry" = "1" ]; then
  echo "DRY RUN — nothing is sent"
  if [ "$target" = "chat" ]; then
    echo "target: group chat $chat, posted by the app in $appenv"
    if chat_name; then echo "chat check: ok, the app can read this chat (name: ${chat_res#ok })"
    else echo "chat check: FAILED ($chat_res); a real run would fall back to the DM"; fi
  else
    echo "target: DM to the logged-in Feishu user (no notify.chat / notify.appEnv in the config)"
  fi
  if dm_prepare; then echo "DM fallback: self (open_id $masked), lark-cli dry-run ok, receive_id == logged-in user"
  else echo "DM fallback: unavailable: $dm_err"; fi
  echo "idempotency key: $idem"
  if [ "$(pget launchLink)" = "True" ]; then echo "buttons: a real run adds one per repository from notify.callbackButton or notify.launchLink (left out when it fails)"
  else echo "buttons: none (no notify.callbackButton or notify.launchLink in the config)"; fi
  if [ "$empty" = "1" ]; then
    echo "report is empty: nothing overdue, a real run sends nothing"
  elif [ -n "$card" ]; then
    echo "card:"
    printf '%s' "$card" | python3 -I -m json.tool --no-ensure-ascii
  else
    echo "text:"
    echo "$text"
  fi
  exit 0
fi

sent=0
if [ "$target" = "chat" ]; then
  if send_chat; then
    echo "sent to group chat $chat_masked, message ${chat_res#ok }, buttons $(pget buttons)"
    sent=1
  elif [ -n "$card_plain" ]; then
    # A refused button (e.g. a link Feishu will not open) must not cost the group post: retry without.
    echo "notify: group send with buttons failed ($chat_res); retrying without buttons" >&2
    card="$card_plain"; card_plain=""; idem="$idem-p"
    if send_chat; then
      echo "sent to group chat $chat_masked, message ${chat_res#ok }, no buttons"
      sent=1
    else
      echo "notify: group send failed ($chat_res); falling back to the DM" >&2
    fi
  else
    echo "notify: group send failed ($chat_res); falling back to the DM" >&2
  fi
fi
# A callback button is answered only by the chat's app; the DM may come from another one, so drop it there.
[ "$sent" = "0" ] && [ "$(pget callback)" = "True" ] && [ -n "$card_plain" ] && card="$card_plain"
if [ "$sent" = "0" ] && send_dm; then
  sent=1
fi
[ "$sent" = "1" ] || exit 1
if ! python3 -I "$flow" ack-reminder --report "$report" >/dev/null; then
  echo "notify: sent, but could not record it as sent; the same reminder may come again" >&2
fi
