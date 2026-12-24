#!/bin/zsh
# Tests for completion-claim-check.sh (temp git repos).
# Run: zsh plugins/completion-claim-check/tests/completion-claim-check.test.zsh   (needs sh, jq and git)

set -u
zmodload zsh/datetime
script_dir="${0:A:h}"
hook="${script_dir:h}/scripts/completion-claim-check.sh"
fail() { print -u2 -- "FAIL: $1"; exit 1 }
assert_equal() { [[ "$2" == "$1" ]] || fail "$3 (expected=$1 actual=$2)" }
assert_grep() { grep -q -- "$1" "$2" || fail "$3 (missing: $1)" }

[[ -f $hook ]] || fail "missing $hook"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/completion-check-test.XXXXXX"); trap 'rm -rf "$TMP"' EXIT
TMP=${TMP:A}

dirty="$TMP/dirty"; clean="$TMP/clean"; plain="$TMP/plain"
for r in $dirty $clean; do
  git init -q "$r"; git -C "$r" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
done
print change > "$dirty/file.txt"; mkdir -p "$plain"

# run <agent> <message> <cwd> [active] -> stdout of the hook; exit code must always be 0
run() {
  local agent=$1 msg=$2 cwd=$3 active=${4:-false} payload rc
  if [[ $agent == grok || $agent == auto-grok ]]; then
    payload=$(jq -nc --arg m "$msg" --arg c "$cwd" --argjson a "$active" '{hookEventName:"stop",lastAssistantMessage:$m,cwd:$c,stopHookActive:$a}')
  else
    payload=$(jq -nc --arg m "$msg" --arg c "$cwd" --argjson a "$active" '{hook_event_name:"Stop",last_assistant_message:$m,cwd:$c,stop_hook_active:$a,transcript_path:"/nonexistent"}')
  fi
  if [[ $agent == auto || $agent == auto-grok ]]; then
    out=$(print -rn -- "$payload" | sh "$hook"); rc=$?
  else
    out=$(print -rn -- "$payload" | sh "$hook" --agent "$agent"); rc=$?
  fi
  assert_equal 0 $rc "hook exit code ($agent: $msg)"
  print -rn -- "$out"
}
blocks() { [[ "$(run "$@" | jq -r '.decision' 2>/dev/null)" == block ]] }

# ── 1. each agent's field naming: claim without evidence in a dirty tree blocks ─
for agent in claude codex grok; do
  blocks $agent '已完成修改。' "$dirty" || fail "$agent: claim w/o evidence must block"
done
reason=$(run claude '改完了' "$dirty" | jq -r .reason)
assert_equal 'You claimed completion, but the working tree has uncommitted changes and the reply has no verification evidence. Reply again with the verification commands and their results, or mark what was not verified as UNVERIFIED. If the user reads this reply, write it in Chinese.' "$reason" "block reason text"
blocks codex 'All done, the bug is fixed.' "$dirty" || fail "English claim must block"
# camelCase message must be read even when --agent says claude (no cross-field loss)
out=$(jq -nc --arg c "$dirty" '{lastAssistantMessage:"搞定",cwd:$c,stopHookActive:false}' | sh "$hook" --agent claude)
assert_equal block "$(print -r -- "$out" | jq -r .decision)" "camelCase fields read for any agent"

# ── 1b. no --agent (plugin hooks.json): the payload's field naming is enough ─
blocks auto '已完成修改。' "$dirty" || fail "no --agent, snake_case payload must block"
blocks auto-grok '已完成修改。' "$dirty" || fail "no --agent, camelCase payload must block"
assert_equal '' "$(run auto '已完成' "$dirty" true)" "no --agent: stop_hook_active true allows"
assert_equal '' "$(run auto-grok '已完成' "$dirty" true)" "no --agent: stopHookActive true allows"
assert_equal '' "$(run auto '已完成' "$clean")" "no --agent: clean tree allows"
out=$(jq -nc --arg c "$dirty" '{hookEventName:"stop",lastAssistantMessage:"搞定",workspaceRoot:$c,stopHookActive:false}' | sh "$hook")
assert_equal block "$(print -r -- "$out" | jq -r .decision)" "no --agent: Grok workspaceRoot is the cwd"

# ── 2. stop flag active -> allow (block at most once per turn) ───────────────
for agent in claude codex grok; do
  assert_equal '' "$(run $agent '已完成' "$dirty" true)" "$agent: stop_hook_active true allows"
done

# ── 3. clean tree / non-git cwd / missing cwd -> allow ───────────────────────
assert_equal '' "$(run claude '已完成' "$clean")" "clean tree allows"
assert_equal '' "$(run codex '已完成' "$plain")" "non-git dir allows"
assert_equal '' "$(run grok '已完成' "$TMP/nope")" "missing cwd allows"

# ── 4. claim + evidence -> allow ─────────────────────────────────────────────
for msg in '已完成，跑了 `zsh scripts/tests/a.test.zsh`，PASS' '已修复，测试通过' 'Done. Ran pnpm test: all green' \
           "已完成。\n\`\`\`\nok\n\`\`\`" '改完了，浏览器部分 UNVERIFIED' 'fixed; exit code 0'; do
  assert_equal '' "$(run claude "${(g::)msg}" "$dirty")" "evidence allows: $msg"
done

# ── 5. negations and non-claims are not completion claims ────────────────────
for msg in '还未完成，下一步改 B。' '没完成：缺配置' '完成条件是 X' '尚未修复' 'not done yet' "It isn't fixed yet" '我先看一下代码'; do
  assert_equal '' "$(run codex "$msg" "$dirty")" "not a claim: $msg"
done

# ── 6. malformed / empty / null input -> allow; disabled -> allow ────────────
for payload in '{' 'not json' '' '[]' '{"last_assistant_message":null,"cwd":"'$dirty'"}' '{"last_assistant_message":42,"cwd":"'$dirty'"}'; do
  out=$(print -rn -- "$payload" | sh "$hook" --agent codex); rc=$?
  assert_equal 0 $rc "malformed exit code: $payload"; assert_equal '' "$out" "malformed allows: $payload"
done
out=$(jq -nc --arg c "$dirty" '{last_assistant_message:"已完成",cwd:$c}' | COMPLETION_CHECK=0 sh "$hook" --agent claude)
assert_equal '' "$out" "COMPLETION_CHECK=0 disables"
out=$(jq -nc --arg c "$dirty" '{last_assistant_message:"已完成",cwd:$c}' | sh "$hook" --agent bogus)
assert_equal '' "$out" "unknown agent allows"

# ── 7. Antigravity: a running background task or subagent, or a reply waiting on one, allows ──
tr="$TMP/agy.jsonl"; : > "$tr"; print later >> "$dirty/file.txt"   # the change is newer than the transcript
step() { jq -nc --arg t "$1" --arg c "$2" '{type:$t,content:$c}' >> "$tr" }
reply() { step PLANNER_RESPONSE "$1" }
# agy [continuationActive] [fullyIdle: true|false; omitted = field absent]
agy() {
  local out rc idle=${2:-null}
  out=$(jq -nc --arg p "$tr" --arg c "$dirty" --argjson a "${1:-false}" --argjson i "$idle" \
    '{conversationId:"c1",terminationReason:"NO_TOOL_CALL",transcriptPath:$p,cwd:$c,continuationActive:$a} + (if $i == null then {} else {fullyIdle:$i} end)' \
    | TMPDIR="$(mktemp -d "$TMP/agy-state.XXXXXX")" sh "$hook" --agent agy); rc=$?   # fresh state: no turn marker
  assert_equal 0 $rc "agy hook exit code"
  print -rn -- "$out" | jq -r .decision
}
step USER_INPUT '跑一下扫描'
reply '主扫描已完成。'
assert_equal continue "$(agy)" "agy claim without evidence blocks"
assert_equal '' "$(agy true)" "agy continuationActive allows"
reply '已完成，等你确认。'
assert_equal continue "$(agy)" "agy waiting for the user is a final reply and blocks"
reply '任务已完成，服务正在运行。'
assert_equal continue "$(agy)" "a running service in a final reply is not a wait"
reply 'Done. The dev server is still running on :3000.'
assert_equal continue "$(agy)" "still running without a task subject is not a wait"
reply '主扫描已完成，等待后台任务跑完再汇总。'
assert_equal '' "$(agy)" "agy reply waiting for a background task allows"
reply '已完成，无需等待后台任务。'
assert_equal continue "$(agy)" "negated wait (无需等待后台任务) blocks"
reply 'Done. I am no longer actively waiting for the build task.'
assert_equal continue "$(agy)" "an adverb between the negation and wait is still a negation"
reply $'已完成一半。Build not ready\nWaiting for the build task.'
assert_equal '' "$(agy)" "a negation does not reach across a line break"
reply '主扫描已完成。'
assert_equal '' "$(agy false false)" "fullyIdle=false allows"
step GENERIC $'Tool is running as a background task with task id: c1/task-32\nTask Description: python3 mine.py'
reply '主扫描已完成。'
assert_equal '' "$(agy)" "agy running background task allows"
assert_equal continue "$(agy false true)" "fullyIdle=true overrides a stale task launch in the transcript"
step SYSTEM_MESSAGE '[Message] sender=c1/task-32 priority=MESSAGE_PRIORITY_HIGH content=Background command is still running after 60s: python3 mine.py'
assert_equal '' "$(agy)" "a still-running reminder does not end the task"
step SYSTEM_MESSAGE '[Message] sender=c1/task-32 content=Task id "c1/task-32" finished with result: Command exited with code 0.'
assert_equal continue "$(agy)" "agy finished background task blocks again"
step GENERIC $'Created the following subagent:\n{\n  "conversationId":  "sub-1",\n  "logAbsoluteUri": "file:///x"\n}'
assert_equal '' "$(agy)" "agy running subagent allows"
step SYSTEM_MESSAGE '[Message] sender=system content=Subagent sub-1 has gone idle. This was the subagent'"'"'s most recent response:'
assert_equal continue "$(agy)" "agy idle subagent blocks again"
step GENERIC $'Tool is running as a background task with task id: c1/task-40\nTask Description: Timer: 45s, Prompt: check'
assert_equal continue "$(agy)" "a schedule timer is not counted as a running task"

# ── 8. a reply naming what it waits for allows on every host; more evidence words ──
assert_equal '' "$(run claude '主扫描已完成，等待后台任务跑完再汇总。' "$dirty")" "Claude reply waiting for a background task allows"
assert_equal '' "$(run codex '盘点已完成，子 agent 还在跑另外 3 个方向。' "$dirty")" "Codex reply waiting for a subagent allows"
assert_equal block "$(run claude '已完成，无需等待后台任务。' "$dirty" | jq -r .decision)" "negated wait still blocks on Claude"
assert_equal block "$(run claude '已完成，请你核对。' "$dirty" | jq -r .decision)" "asking the user to check is not evidence"
assert_equal block "$(run claude '已完成，等待你确认结果。' "$dirty" | jq -r .decision)" "waiting on the user is not waiting on work"
assert_equal block "$(run codex 'Done, waiting for your review of the results.' "$dirty" | jq -r .decision)" "waiting for you (English) is not waiting on work"
assert_equal block "$(run claude '已完成，等待人工验收结果。' "$dirty" | jq -r .decision)" "waiting for human acceptance is not waiting on work"
assert_equal block "$(run claude '已完成，等待产品经理确认结果。' "$dirty" | jq -r .decision)" "waiting for a PM to confirm is not waiting on work"
assert_equal block "$(run codex 'Done, waiting for QA to confirm the results.' "$dirty" | jq -r .decision)" "waiting for QA (English) is not waiting on work"
assert_equal '' "$(run claude '已完成，等待你刚启动的后台任务跑完。' "$dirty")" "waiting for a background task the user started allows"
assert_equal '' "$(run codex 'Done, waiting for your background task to finish.' "$dirty")" "waiting for your background task (English) allows"
assert_equal '' "$(run claude '已完成。已核对产物，cmp -s expected.json actual.json 返回 0，两份内容一致。' "$dirty")" "a check already run (已核对) is evidence"
assert_equal block "$(run claude '已完成，尚未核对过产物。' "$dirty" | jq -r .decision)" "a negated check is not evidence"
assert_equal block "$(run claude '已完成，还没有核对过产物。' "$dirty" | jq -r .decision)" "a negated check (还没有) is not evidence"
assert_equal '' "$(run claude '已完成，提交已经在 origin/master 里，我刚核对过。' "$dirty")" "a check just done (核对过) is evidence"
assert_equal block "$(run claude '已完成，请在核对无误后发布。' "$dirty" | jq -r .decision)" "a check still to do is not evidence"
assert_equal '' "$(run claude '已完成，等待 CI 的构建结果。' "$dirty")" "waiting for a CI build allows"
assert_equal '' "$(run codex 'Done. Waiting for CI results.' "$dirty")" "waiting for CI (English) allows"

# ── 9. only files written during this turn count (session marker / transcript birth) ──
state="$TMP/state"; mkdir -p "$state"
turn="$TMP/turn"; git init -q "$turn"
print a > "$turn/old.txt"; print b > "$turn/中文 文件.txt"; git -C "$turn" add -A
git -C "$turn" -c user.name=t -c user.email=t@t commit -q -m init
print stale > "$turn/old.txt"; touch -t 202601010000 "$turn/old.txt"   # left by another session
# srun <session> <message> [transcript] -> decision ('' = allow); a non-zero hook exit prints "RC=<n>"
srun() {
  local out rc
  out=$(jq -nc --arg m "$2" --arg c "$turn" --arg s "$1" --arg t "${3:-/nonexistent}" \
    '{hook_event_name:"Stop",last_assistant_message:$m,cwd:$c,stop_hook_active:false,session_id:$s,transcript_path:$t}' \
    | TMPDIR="$state" sh "$hook"); rc=$?
  (( rc == 0 )) || { print -rn -- "RC=$rc"; return }
  print -rn -- "$out" | jq -r '.decision // empty'
}
perl -e 'select(undef, undef, undef, 1.2)'   # transcript birth time has 1 s resolution
tr1="$TMP/t1.jsonl"; : > "$tr1"
cont() {  # the continuation Stop after a block (stop_hook_active) ends the turn and moves the marker
  jq -nc --arg c "$turn" --arg s "$1" '{hook_event_name:"Stop",last_assistant_message:"补上验证",cwd:$c,stop_hook_active:true,session_id:$s}' \
    | TMPDIR="$state" sh "$hook" >/dev/null
}
assert_equal '' "$(srun s1 '已完成' "$tr1")" "first Stop: change older than the transcript allows"
assert_equal '' "$(srun s1 '已完成')" "later Stop: change older than the marker allows"
print new >> "$turn/中文 文件.txt"
assert_equal block "$(srun s1 '已完成')" "a file written this turn blocks (quoted non-ASCII path)"
cont s1
assert_equal '' "$(srun s1 '已完成')" "the next turn without writes allows again"
git -C "$turn" mv "中文 文件.txt" renamed.txt
assert_equal block "$(srun s1 '已完成')" "a rename this turn blocks"
git -C "$turn" mv renamed.txt "中文 文件.txt"; srun s1 '我先看一下' >/dev/null
rm "$turn/old.txt"
assert_equal block "$(srun s1 '已完成')" "a deleted file has no mtime and counts as written"
git -C "$turn" checkout -q -- old.txt; touch -t 202601010000 "$turn/old.txt"; print x > "$turn/old.txt"; touch -t 202601010000 "$turn/old.txt"
mkdir -p "$turn/newdir/deep"; srun s1 '我先看一下' >/dev/null; print n > "$turn/newdir/deep/f.txt"
assert_equal block "$(srun s1 '已完成')" "a new untracked file inside a new directory blocks"
assert_equal block "$(srun s2 '已完成')" "no marker and no transcript: every change counts, as before"

# a Stop that allows because work is still running keeps the turn open
srun s1 '我先看一下' >/dev/null; print w1 >> "$turn/old.txt"
assert_equal '' "$(srun s1 '主体已改完，等待后台任务跑完再汇总。')" "waiting reply allows"
assert_equal block "$(srun s1 '已完成')" "the turn's earlier write still counts after a waiting Stop"
srun s1 '我先看一下' >/dev/null; print w1b >> "$turn/old.txt"
assert_equal '' "$(srun s1 '等待后台任务跑完。')" "a waiting reply without a claim allows"
assert_equal block "$(srun s1 '已完成')" "a waiting reply without a claim keeps the turn open too"
agyrun() {  # agyrun <fullyIdle> <message>
  local tr2="$TMP/agy-turn.jsonl"
  jq -nc --arg m "$2" '{type:"PLANNER_RESPONSE",content:$m}' >> "$tr2"
  jq -nc --arg p "$tr2" --arg c "$turn" --argjson i "$1" \
    '{conversationId:"agy-s",terminationReason:"NO_TOOL_CALL",transcriptPath:$p,cwd:$c,continuationActive:false,fullyIdle:$i}' \
    | TMPDIR="$state" sh "$hook" --agent agy > "$TMP/agy.out"; local rc=$?
  (( rc == 0 )) || { print -rn -- "RC=$rc"; return }
  jq -r .decision < "$TMP/agy.out"
}
agyrun true '我先看一下' >/dev/null; print w2 >> "$turn/old.txt"
assert_equal '' "$(agyrun false '主扫描已完成。')" "agy busy Stop allows"
assert_equal continue "$(agyrun true '主扫描已完成。')" "agy idle Stop after a busy one still sees the turn's write"
agyrun true '我先看一下' >/dev/null; print w2b >> "$turn/old.txt"
assert_equal '' "$(agyrun false '还在运行。')" "agy busy Stop without a claim allows"
assert_equal '' "$(agyrun false '主扫描已完成，测试通过。')" "agy busy Stop with evidence allows"
assert_equal continue "$(agyrun true '已完成。')" "busy Stops that allow for other reasons keep the turn open"

# directory rename and symlink retarget leave child / target times alone
srun s1 '我先看一下' >/dev/null
mkdir -p "$turn/dirA"; print d > "$turn/dirA/x.txt"; ln -s old.txt "$turn/link"; git -C "$turn" add -A
git -C "$turn" -c user.name=t -c user.email=t@t commit -q -m more; srun s1 '我先看一下' >/dev/null
git -C "$turn" mv dirA dirB
assert_equal block "$(srun s1 '已完成')" "a directory rename this turn blocks"
git -C "$turn" mv dirB dirA; git -C "$turn" -c user.name=t -c user.email=t@t commit -q -m back --allow-empty; srun s1 '我先看一下' >/dev/null
ln -sfn "中文 文件.txt" "$turn/link"
assert_equal block "$(srun s1 '已完成')" "a retargeted symlink this turn blocks"
ln -sfn old.txt "$turn/link"; srun s1 '我先看一下' >/dev/null
mkdir -p "$turn/top/nested"; print c > "$turn/top/nested/child"; git -C "$turn" add -A
git -C "$turn" -c user.name=t -c user.email=t@t commit -q -m nested; srun s1 '我先看一下' >/dev/null
git -C "$turn" mv top moved
assert_equal block "$(srun s1 '已完成')" "a rename of a directory holding only a subdirectory blocks"
git -C "$turn" mv moved top; git -C "$turn" mv old.txt old-renamed.txt; srun s1 '我先看一下' >/dev/null
print '*.tmp' > "$turn/.git/info/exclude"; print t > "$turn/cache.tmp"
assert_equal '' "$(srun s1 '已完成')" "an ignored file next to an earlier rename does not revive it"
git -C "$turn" mv old-renamed.txt old.txt; srun s1 '我先看一下' >/dev/null
mkdir -p "$turn/source/box" "$turn/dest/inner"; print b > "$turn/source/box/child"; print k > "$turn/dest/inner/keep"
git -C "$turn" add -A; git -C "$turn" -c user.name=t -c user.email=t@t commit -q -m move; srun s1 '我先看一下' >/dev/null
git -C "$turn" mv source/box dest/inner/box
assert_equal block "$(srun s1 '已完成')" "moving a directory into another existing directory blocks"
git -C "$turn" mv dest/inner/box source/box; srun s1 '我先看一下' >/dev/null

# rev-parse fails between the two scans: allow, as on every error
fake0="$TMP/fakebin0"; mkdir -p "$fake0"; real_git="$(command -v git)"
print -r -- '#!/bin/sh
case " $* " in *" rev-parse "*) exit 23 ;; esac
exec '"$real_git"' "$@"' > "$fake0/git"; chmod +x "$fake0/git"
print w4 >> "$turn/old.txt"; srun s1 '我先看一下' >/dev/null   # an older change: the turn scan would allow
out=$(jq -nc --arg c "$turn" '{hook_event_name:"Stop",last_assistant_message:"已完成",cwd:$c,stop_hook_active:false,session_id:"s1",transcript_path:"/nonexistent"}' \
  | PATH="$fake0:$PATH" TMPDIR="$state" sh "$hook") || out="RC=$?"
assert_equal '' "$out" "a rev-parse error allows"

# the second git scan times out: git is stopped and the stop is allowed, as on every error
fake="$TMP/fakebin"; mkdir -p "$fake"; real_git="$(command -v git)"
print -r -- '#!/bin/sh
case " $* " in *" -z "*) sleep 4 ;; esac
exec '"$real_git"' "$@"' > "$fake/git"; chmod +x "$fake/git"
srun s1 '我先看一下' >/dev/null; print w3 >> "$turn/old.txt"
t0=$EPOCHREALTIME
out=$(jq -nc --arg c "$turn" '{hook_event_name:"Stop",last_assistant_message:"已完成",cwd:$c,stop_hook_active:false,session_id:"s1",transcript_path:"/nonexistent"}' \
  | PATH="$fake:$PATH" TMPDIR="$state" COMPLETION_CHECK_GIT_TIMEOUT=1 sh "$hook")
assert_equal '' "$out" "a timed-out turn scan allows"
(( EPOCHREALTIME - t0 < 3 )) || fail "timed-out scan must not wait for git ($(( EPOCHREALTIME - t0 ))s)"

print -r -- "PASS: completion-claim-check tests"
