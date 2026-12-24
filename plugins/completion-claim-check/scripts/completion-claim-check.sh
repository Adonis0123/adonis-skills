#!/bin/sh
# completion-claim-check.sh — Stop hook: block once when the agent claims "done" without verification evidence.
#
# Works as a synchronous Stop hook in Claude Code and Codex (plugin hooks/hooks.json) and Grok Build.
# Blocks only when ALL hold:
#   - the stop flag is not active (stop_hook_active / stopHookActive), so it blocks at most once per turn
#   - cwd is inside a git worktree with uncommitted changes (git status --porcelain non-empty)
#   - one of those changed files was written during this turn: its mtime or ctime is newer than this session's
#     previous Stop (a marker under $TMPDIR/completion-claim-check), or, on the session's first Stop,
#     newer than the transcript's creation. Changes left by other sessions or earlier turns do not count.
#     Without a session id, a readable baseline or perl, every uncommitted change counts, as before.
#   - the last assistant message claims completion (已完成 / 改完 / done / fixed ...; "未完成" is not a claim)
#   - the message carries no verification evidence (验证 / 测试 / pytest / PASS / UNVERIFIED / ``` ...)
#   - the reply does not name what it is waiting for (等待后台任务 / 子 agent 还在跑 / waiting for the
#     subagent ...), on every host. "已完成，等你确认", "等待人工验收结果" and "无需等待后台任务" name no
#     running work and are still checked; "等待你刚启动的后台任务" names one.
# Antigravity only: also allows while background work runs (fullyIdle=false; without the field, the
# transcript shows a background task `task id: ...` or subagent `conversationId` with no end message yet).
# Block = one JSON object on stdout: {"decision":"block","reason":"..."} (same protocol on all three hosts).
# Anything else, including every error, allows the stop: exit 0, no output. No network, no model.
# While work is still running (a waiting reply, fullyIdle=false, a pending agy task) every allow keeps the
# turn open, so the final Stop still sees files written before it.
#
# The host is read from the payload itself: Claude Code and Codex send snake_case fields
# (last_assistant_message, stop_hook_active, cwd), Grok sends camelCase (lastAssistantMessage,
# stopHookActive, workspaceRoot). Both namings are read on every call, so --agent is optional; it is
# kept for existing hook files that pass it.
#
# Usage: completion-claim-check.sh [--agent claude|codex|grok]
# Needs: sh, jq, git; perl (optional) bounds git status by a timeout.
# Env:
#   COMPLETION_CHECK=0                  disable entirely
#   COMPLETION_CHECK_GIT_TIMEOUT=3      seconds for both git status scans together (then allow)

agent=""
while [ $# -gt 0 ]; do
  case $1 in
    --agent) agent="${2:-}"; shift ;;
    --agent=*) agent="${1#--agent=}" ;;
  esac
  shift
done
case $agent in claude|codex|grok|agy|"") ;; *) exit 0 ;; esac

umask 077
is_agy=0
[ "$agent" = "agy" ] && is_agy=1
marker=""
busy=0
# allow_stop: the turn really ends, so the next turn is measured from now (touch the marker), unless work is
# still running (busy: waiting reply, fullyIdle=false, pending task).
# allow_keep: files written so far stay inside the turn (busy, or a non-final agy stop).
# A block moves nothing; its continuation Stop allows and moves it.
allow_keep() {
  [ "$is_agy" = "1" ] && printf '%s\n' '{"decision":""}'
  exit 0
}
allow_stop() {
  [ "$busy" = "0" ] && [ -n "$marker" ] && [ ! -L "$marker" ] && touch "$marker" 2>/dev/null
  allow_keep
}

[ "${COMPLETION_CHECK:-1}" = "0" ] && allow_stop
command -v jq >/dev/null 2>&1 || allow_stop
command -v git >/dev/null 2>&1 || allow_stop

input="$(cat 2>/dev/null)" || allow_stop
[ -n "$input" ] || allow_stop

# Detect Antigravity Stop payloads (terminationReason / conversationId) and extract last PLANNER_RESPONSE from transcriptPath when needed.
meta="$(printf '%s' "$input" | jq -r '
  [
    (if (has("terminationReason") or has("conversationId")) then "1" else "0" end),
    ((.terminationReason // "-") | tostring | if length == 0 then "-" else . end),
    ((.last_assistant_message // .lastAssistantMessage // "") | if type == "string" and length > 0 then "1" else "0" end),
    ((.transcriptPath // "-") | tostring | if length == 0 then "-" else . end),
    (if (.fullyIdle | type) == "boolean" then (.fullyIdle | tostring) else "-" end),
    ((.session_id // .sessionId // .conversationId // "-") | tostring | if length == 0 then "-" else . end),
    ((.transcript_path // "-") | tostring | if length == 0 then "-" else . end)
  ] | @tsv
' 2>/dev/null)" || allow_stop
tab="$(printf '\t')"
IFS="$tab" read -r detected_agy term_reason has_msg transcript_path fully_idle session_id claude_transcript <<EOF
$meta
EOF

# Turn baseline: the session marker's mtime (or, on the first Stop, the transcript's creation time).
# allow_stop touches the marker so the next turn is measured from then.
baseline=""
if [ "$session_id" != "-" ] && command -v perl >/dev/null 2>&1; then
  if [ -n "${TMPDIR:-}" ]; then state_dir="$TMPDIR/completion-claim-check"
  else state_dir="/tmp/completion-claim-check-$(id -u 2>/dev/null)"; fi
  [ -d "$state_dir" ] || mkdir -p "$state_dir" 2>/dev/null
  if [ -d "$state_dir" ] && [ -O "$state_dir" ] && [ ! -L "$state_dir" ]; then
    marker="$state_dir/$(printf '%s' "$session_id" | tr -c 'A-Za-z0-9._-' '_')"
    [ -L "$marker" ] && marker=""
  fi
fi
if [ -n "$marker" ]; then
  if [ -f "$marker" ]; then
    baseline="$(perl -MTime::HiRes=stat -e 'my @s = stat shift; print $s[9] if @s' "$marker" 2>/dev/null)"
  else
    tp="$claude_transcript"; [ "$tp" = "-" ] && tp="$transcript_path"
    if [ "$tp" != "-" ] && [ -r "$tp" ]; then
      # BSD stat -f %B is the creation time; GNU stat -f means file-system mode, so try each on its own.
      baseline="$(stat -f %B "$tp" 2>/dev/null)"
      case $baseline in ''|0|-*|*[!0-9]*) baseline="$(stat -c %W "$tp" 2>/dev/null)" ;; esac
      case $baseline in ''|0|-*|*[!0-9]*) baseline="" ;; esac
    fi
    find "$state_dir" -type f -mtime +7 -exec rm -f {} + 2>/dev/null
  fi
fi
[ "$detected_agy" = "1" ] && is_agy=1
if [ "$term_reason" != "-" ] && [ "$term_reason" != "NO_TOOL_CALL" ]; then
  allow_keep
fi

agy_msg=""
if [ "$has_msg" = "0" ] && [ "$transcript_path" != "-" ] && [ -r "$transcript_path" ]; then
  agy_msg="$(jq -rs '[.[] | select(.type == "PLANNER_RESPONSE" and (.content | type == "string") and (.content | length > 0)) | .content] | last // ""' "$transcript_path" 2>/dev/null)" || agy_msg=""
fi

# One jq pass: snake_case (Claude, Codex) or camelCase (Grok, Antigravity) fields -> "<active>\t<claim>\t<evidence>\t<waiting>\t<cwd>".
verdict="$(printf '%s' "$input" | jq -r --arg fallback_msg "$agy_msg" '
  def flag: if . == true or . == "true" then "1" else "0" end;
  ((.last_assistant_message // .lastAssistantMessage // $fallback_msg) | if type == "string" then . else "" end) as $msg
  | ($msg
     | gsub("(未|没有|没|尚未|还没有|还没|并未|不算|待)(全部|完全)?(完成|改完|修复|修好|搞定)"; "")
     | gsub("完成(条件|标准|度|情况|进度|前|后|时)"; "")
     | gsub("(not|n.t)( yet| quite)? (done|fixed|all set)"; ""; "i")) as $claimtext
  | ((.stop_hook_active // .stopHookActive // .continuationActive // false) | flag) as $active
  | ($claimtext | test("已完成|完成了|已经完成|全部完成|改完|已修复|修复了|修好了|搞定|\\bdone\\b|\\bfixed\\b|\\ball set\\b"; "i")) as $claim
  | ($msg | test("验证|测试|\\btests?\\b|pytest|vitest|jest|pnpm|npm|yarn|cargo test|go test|zsh [^\n]*test|\\bPASS|\\bFAIL|UNVERIFIED|未验证|跑了|exit code|退出码|(?<![未没不有])(?:已核对|核对过)|```"; "i")) as $evidence
  | ($msg
     | gsub("(?:等待|正在等|在等|等着|等)[^。，,\n]{0,16}(?:确认|验收|审核|审批|评审|拍板|回复)[^。，,\n]{0,16}"; "")
     | gsub("\\bwaiting (?:for|on)\\b[^.,\n]{0,40}\\b(?:confirm|review|approv|sign.?off|feedback)\\w*[^.,\n]{0,40}"; ""; "i")
     | gsub("(?:等待|正在等|在等|等着|等)(?:你|您|用户|老板)(?![^。，,\n]{0,24}(?:后台|子 ?agent|subagent|worker|任务))[^。，,\n]{0,24}"; "")
     | gsub("\\bwaiting (?:for|on) (?:you|your|the user)\\b(?![^.,\n]{0,40}\\b(?:background|sub-?agents?|tasks?|workers?|jobs?)\\b)[^.,\n]{0,40}"; ""; "i")
     | gsub("(?:无需|无须|不用|不必|不需要|没必要|不再|没有在|没在)(?:再|继续)?(?:等待|等着|等)"; "")
     | gsub("(?:没有|并无|不再有)(?:任何)?(?:后台|子 ?agent|subagent|worker|任务)"; "")
     | gsub("\\b(?:no need to|don.t need to|do not need to|not|no longer)[ \\t]+(?:\\w+[ \\t]+){0,2}?(?:wait|waiting)\\b"; ""; "i")
     | gsub("\\bno (?:background|tasks?|sub-?agents?|workers?|jobs?)\\b"; ""; "i")
     | test("(?:等待|正在等|在等|等着)[^。，,\n]{0,16}(?:后台|子 ?agent|subagent|worker|任务|CI|构建|流水线|返回|回来|跑完|完成|结束|收尾|通知)|等(?:后台|子 ?agent|subagent|worker)|(?:后台|子 ?agent|subagent|worker|任务)[^。，,\n]{0,12}(?:还在|仍在|正在)(?:跑|运行|执行|进行)|\\bwaiting (?:for|on)\\b[^.,\n]{0,40}\\b(?:background|sub-?agents?|tasks?|workers?|jobs?|CI|builds?|pipelines?)\\b|\\b(?:background|tasks?|sub-?agents?|workers?|jobs?)\\b[^.,\n]{0,30}\\bstill running\\b"; "i")) as $waiting
  | [$active, ($claim | tostring), ($evidence | tostring), ($waiting | tostring), ((.cwd // .workspaceRoot // "") | tostring)] | @tsv
' 2>/dev/null)" || allow_stop

IFS="$tab" read -r active claim evidence waiting cwd <<EOF
$verdict
EOF

# Work still running keeps the turn open even when this Stop allows for another reason.
[ "$waiting" = "true" ] && busy=1
[ "$is_agy" = "1" ] && [ "$fully_idle" = "false" ] && busy=1

[ "$active" = "0" ] || allow_stop
[ "$claim" = "true" ] || allow_stop
[ "$evidence" = "false" ] || allow_stop
[ -n "$cwd" ] && [ -d "$cwd" ] || allow_stop

[ "$busy" = "1" ] && allow_keep

if [ "$is_agy" = "1" ]; then
  # fullyIdle is the host's own answer (false while background commands or async tasks run); the
  # transcript is read only when an older agy leaves the field out.
  [ "$fully_idle" = "false" ] && allow_keep
  if [ "$fully_idle" = "-" ] && [ "$transcript_path" != "-" ] && [ -r "$transcript_path" ]; then
    # Started ids minus ids that a later message reports as finished, canceled, idle or replying.
    # `schedule` timers are left out: their firing is not written to the transcript, so one would
    # count as running for the rest of the session; a reply waiting on a timer says so in its text.
    # "still running after Ns" reminders carry the task id as sender but do not end it.
    pending="$(jq -rs '
      def txt: (.content // "") | tostring;
      ([.[] | select(type == "object" and .type == "GENERIC") | txt | select(test("Task Description: Timer:") | not)
        | (scan("running as a background task with task id: ([^\\s|]+)"),
           scan("Created the following subagent:\\s*\\{\\s*\"conversationId\":\\s*\"([^\"]+)\"")) | .[0]]) as $started
      | ([.[] | select(type == "object") | select(.type == "SYSTEM_MESSAGE" or .type == "GENERIC") | txt
        | (scan("Task id \"([^\"]+)\""), scan("Task \"([^\"]+)\" cancel"), scan("Subagent (\\S+) has gone idle"),
           (if test("still running") then empty else scan("sender=(\\S+)") end)) | .[0]]) as $ended
      | $started - $ended | length
    ' "$transcript_path" 2>/dev/null)" || pending=0
    [ "${pending:-0}" -gt 0 ] 2>/dev/null && busy=1 && allow_keep
  fi
fi

# git status bounded by a perl alarm (macOS ships no timeout(1)); a timeout or any git error allows the stop.
secs="${COMPLETION_CHECK_GIT_TIMEOUT:-3}"
case $secs in ''|0*|*[!0-9]*) secs=3 ;; esac
deadline="$(perl -MTime::HiRes=time -e 'printf "%.3f", time + shift' "$secs" 2>/dev/null)"
if command -v perl >/dev/null 2>&1; then
  dirty="$(perl -e 'alarm shift; exec @ARGV or exit 1' "$secs" git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null)" || allow_stop
else
  dirty="$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null)" || allow_stop
fi
[ -n "$dirty" ] || allow_stop

# Did this turn write any of the uncommitted files? exit 1 = none newer than the baseline -> allow.
# A deleted path has no mtime and counts as written; a timeout or git error keeps the old behavior.
if [ -n "$baseline" ]; then
  top="$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null)"
  [ -n "$top" ] || allow_stop   # git error: allow, as on every error
  if [ -n "$top" ]; then
    perl -MTime::HiRes=lstat,time,alarm -e '
      my ($deadline, $root, $base) = @ARGV;
      my $left = $deadline - time; exit 2 if !$deadline || $left <= 0;   # both scans share one deadline
      my $pid = open(my $fh, "-|", "git", "-C", $root, "--no-optional-locks", "status", "--porcelain", "-z", "-uall") or exit 2;
      $SIG{ALRM} = sub { kill "TERM", $pid; exit 2 }; alarm $left;
      local $/ = "\0"; my @e = <$fh>; close $fh or exit 2; chomp @e;
      for (my $i = 0; $i < @e; $i++) {
        my $x = $e[$i]; next if length($x) < 4;
        my ($xy, $p) = (substr($x, 0, 2), substr($x, 3));
        my $old = $xy =~ /[RC]/ ? $e[++$i] : undef;   # -z prints "XY new\0old\0"
        my @s = lstat("$root/$p");   # lstat: a retargeted symlink changes the link, not its target
        exit 0 if !@s || $s[9] > $base || $s[10] > $base;   # ctime: a rename keeps mtime
        if (defined $old) {   # a directory move keeps every child time; the moved node gets a new ctime
          # Strip the common tail: the moved node is the last differing part of the new path, or, when it kept
          # its name, the first common part (dest/inner/box for source/box/child -> dest/inner/box/child).
          my @n = split m{/}, $p; my @o = split m{/}, $old; my $t = 0;
          $t++ while $t < $#n && $t < $#o && $n[-1 - $t] eq $o[-1 - $t];
          for my $len (@n - $t, @n - $t + 1) {
            next if $len > @n;
            my @d = lstat("$root/" . join("/", @n[0 .. $len - 1]));
            exit 0 if @d && $d[10] > $base;
          }
        }
      }
      exit 1' "$deadline" "$top" "$baseline" 2>/dev/null
    rc=$?
    [ $rc -eq 1 ] && allow_stop
    [ $rc -eq 2 ] && allow_stop   # timeout or git error: the script allows on every error
  fi
fi

if [ "$is_agy" = "1" ]; then
  printf '%s\n' '{"decision":"continue","reason":"You claimed completion, but the working tree has uncommitted changes and the reply has no verification evidence. Reply again with the verification commands and their results, or mark what was not verified as UNVERIFIED. If the user reads this reply, write it in Chinese."}'
else
  printf '%s\n' '{"decision":"block","reason":"You claimed completion, but the working tree has uncommitted changes and the reply has no verification evidence. Reply again with the verification commands and their results, or mark what was not verified as UNVERIFIED. If the user reads this reply, write it in Chinese."}'
fi
exit 0
