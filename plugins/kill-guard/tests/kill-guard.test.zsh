#!/bin/zsh
# Tests for kill-guard.py (shell hook for Claude Code, Codex, Grok, agy, Cursor and pi that denies stopping
# processes by name, pattern or port, and points the agent to stopping by pid).
# Run: zsh plugins/kill-guard/tests/kill-guard.test.zsh   (needs python3 and jq)

set -u
script_dir="${0:A:h}"
hook="${script_dir:h}/scripts/kill-guard.py"
fail() { print -u2 -- "FAIL: $1"; exit 1 }
count=0

[[ -f $hook ]] || fail "missing $hook"
unset KILL_GUARD

# payload <format> <tool> <command> -> hook JSON in that host's shape
payload() {
  case $1 in
    claude|codex) jq -nc --arg t "$2" --arg c "$3" \
      '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:{command:$c},cwd:"/work"}' ;;
    grok) jq -nc --arg t "$2" --arg c "$3" \
      '{hookEventName:"pre_tool_use",hook_event_name:"PreToolUse",toolName:$t,toolInput:{command:$c},cwd:"/work",toolInputTruncated:false}' ;;
    agy) jq -nc --arg t "$2" --arg c "$3" '{toolCall:{name:$t,args:{CommandLine:$c}}}' ;;
    # Cursor beforeShellExecution, fields as captured from Cursor CLI 2026.12.02 (tool argument unused)
    cursor) jq -nc --arg c "$3" \
      '{conversation_id:"c",generation_id:"g",model:"m",command:$c,cwd:"",sandbox:false,tool_use_id:"t",session_id:"s",hook_event_name:"beforeShellExecution",cursor_version:"2026.12.02",workspace_roots:["/work"]}' ;;
  esac
}
# decision <format> <tool> <command> -> sets $dec to "deny" or "". Runs in this shell, not in $(...),
# so a non-zero hook exit reaches fail() here and stops the suite.
decision() {
  local out rc field=.hookSpecificOutput.permissionDecision
  out=$(payload "$1" "$2" "$3" | python3 "$hook"); rc=$?
  [[ $rc == 0 ]] || fail "exit code $rc for: $3"
  dec=""
  [[ -z $out ]] && return
  [[ $1 == agy ]] && field=.decision
  [[ $1 == cursor ]] && field=.permission
  dec=$(print -rn -- "$out" | jq -er "$field") || fail "unreadable hook output for: $3: $out"
  [[ $dec == deny ]] || fail "unexpected decision '$dec' for: $3"
}
denies() { decision claude Bash "$1"; [[ $dec == deny ]] || fail "should deny: $1"; (( count++ )) }
allows() { decision claude Bash "$1"; [[ -z $dec ]] || fail "should allow: $1"; (( count++ )) }

# ── 1. stopping by name or command-line pattern (commands agents ran on this machine, 2026-07..12) ─
denies 'pkill -f "next dev"'
denies 'pkill -f "next dev" ; pkill -f "turbo run dev"; sleep 3'
denies 'kill $(lsof -tiTCP:3000 -sTCP:LISTEN) 2>/dev/null; sleep 2; pkill -f "next dev" ; pkill -f "next-server"'
denies "pkill -f 'http.server 3917'"
denies 'pkill -f "harness.mjs --host-port 5291"'
denies 'pkill -f "tools/preview/server.ts" || true'
denies 'launchctl kill HUP gui/501/com.example.web || pkill -f "skills-manager/cli.ts web"'
denies 'pkill -x Glossa'
denies 'pkill -HUP -f foo'                          # -HUP is a signal, not -P
denies 'pkill -u adonis'
denies 'killall node'
denies 'sudo killall -9 node'
denies 'killall -m Dock'                            # a regex can match more than Dock
denies 'timeout 5 pkill -f x'
denies 'nohup pkill -f vite &'

# ── 2. kill fed by pgrep, pidof or ps ─
denies 'kill $(pgrep -f vite)'
denies 'kill `pgrep node`'
denies 'kill -s TERM $(pidof node)'
denies 'pgrep -f vite | xargs -r kill'
denies "ps aux | grep vite | awk '{print \$2}' | xargs kill -9"
denies 'for p in $(pgrep -f vite); do kill $p; done'
denies 'P=$(pgrep -f "^sleep 33"); [ -n "$P" ] && kill $P'
denies 'x=1; kill -- $(pgrep x)'
denies 'pgrep -f x | while read p; do kill $p; done'      # read binds the pipe's pids
denies 'local P=$(pgrep -f x); kill $P'
denies 'export P=$(lsof -ti :3000); kill $P'
denies 'ps -p $(pgrep x) -o pid= | xargs kill'              # a substitution inside the feeding command
denies 'if P=$(pgrep -f vite); then kill "$P"; fi'            # assignment after a keyword
denies '{ P=$(lsof -ti :3000); kill $P; }'
denies 'pgrep -f vite | while read -r; do kill "$REPLY"; done'  # read with no name fills REPLY
denies 'pgrep x | while read -r -d "" p; do kill $p; done'
denies 'P=$(pgrep vite); kill "${P:?}"'
denies 'kill $(lsof -tiTCP:3000 -sTCP:LISTEN,ESTABLISHED)'      # a state list also selects clients
denies 'pkill -f -- -P'                                     # after -- it is the pattern
denies 'pkill -PIPE node'
denies 'pkill -FPE node'
denies 'bash -euo pipefail -c "killall node"'               # -o takes a word before -c
denies 'bash -o pipefail -c "pkill -f vite"'
denies "printf '%s\\n' node | xargs killall Dock"             # xargs appends names
denies 'PIDS=$(pgrep -f vite); if [ -n "$PIDS" ]; then for pid in $PIDS; do kill "$pid"; done; fi'
denies 'for port in 3000 3001; do for p in $(lsof -ti :$port); do kill "$p"; done; done'
denies 'pgrep -f vite | { while read -r p; do kill "$p"; done; }'  # a group on the right still reads the pipe
denies 'lsof -ti :3000 | (xargs -r kill -9)'
denies 'pgrep -f x | xargs -Ipid kill -TERM pid'             # -I with its value attached
denies "trap 'pkill -f \"next dev\"' EXIT"                     # runs when the shell exits
denies "trap 'kill \$(lsof -ti :3000)' EXIT"
denies 'P=$(pgrep -f vite); kill ${=P}'
denies 'P=$(lsof -ti :3000); for p in ${(f)P}; do kill "$p"; done'

# ── 3. by port without -sTCP:LISTEN, fuser -k, kill-port ─
denies 'lsof -ti tcp:17442 | xargs kill'
denies 'kill $(lsof -ti :5211 -ti :5212)'
denies 'P=$(lsof -t -i:3000); kill $P'
denies 'fuser -k 3000/tcp'
denies 'fuser -km 3000/tcp'
denies 'npx kill-port 3000'
denies 'npx -y kill-port@2 3000'
denies 'pnpm dlx kill-port 3000'
denies 'fkill :3000'

# ── 4. target pid -1 (kill -9 -1, kill -- -1) signals every process the user may signal ─
denies 'kill -9 -1'
denies 'kill -- -1'

# ── 5. nested shells ─
denies "bash -c 'pkill -f vite'"
denies 'eval "pkill -f vite"'
denies 'echo "$(pkill -f vite)"'
denies $'cat <<EOF\n$(pkill -f vite)\nEOF'          # an unquoted heredoc body still runs $(...)

# ── 6. stopping by pid, listing, and text pass ─
allows 'kill 1234'
allows 'kill -TERM 1234 5678'
allows 'kill -9 $PID'
allows 'kill $!'
allows 'kill %1'
allows 'kill $(cat /tmp/x.pid)'
allows 'kill $(cat a.pid) $(cat b.pid)'
allows 'kill -- -4321'                              # a process group the agent started
allows 'kill -0 1234'
allows 'kill -0 $(pgrep -f x)'                      # signal 0 only checks existence
allows 'pgrep vite | xargs kill -0'
allows 'lsof -ti :3000 | xargs kill -s 0'
allows 'if P=$(cat app.pid); then kill "$P"; fi'
allows 'P=$(cat app.pid); kill "${P:?}"'
allows 'pkill -fP 1234 node'
allows 'pkill -Fserver.pid'
allows 'kill $(lsof -t -iTCP:3000 -s TCP:LISTEN)'
allows 'bash -o pipefail -c "echo killall node"'
allows 'kill -1 1234'                                  # -1 here is SIGHUP, the target is 1234
allows 'for p in 17495 17496; do lsof -ti tcp:$p -sTCP:LISTEN; done | xargs kill'
allows 'pgrep -f x >/dev/null && cat a.pid | xargs kill'     # pgrep only checks, the pids come from the file
allows "trap 'kill \$(cat app.pid)' EXIT"
allows "trap 'for p in \$PIDS; do kill \$p 2>/dev/null; done' EXIT INT TERM"
allows 'trap -p EXIT'
allows 'kill "${PID:-$(cat app.pid)}"'
allows 'pkill -FAppServer.pid'
allows 'pkill -P123,456 node'
allows 'kill -s 0 $P'
allows 'kill -l'
allows 'killall -l'
allows 'pkill -x kill-guard-probe-missing -P 1'
allows 'pkill -P 1234'
allows 'pkill -TERM -P "$P"'
allows 'pkill -P $$'
allows 'pkill -F /tmp/x.pid'
allows 'pgrep -P 123 | xargs kill'
allows 'P=1; PP=$(ps -o ppid= -p $P); kill $PP'     # ps -p looks up a known pid
allows 'pgrep -fl vite'
allows 'ps aux | grep vite'
allows 'lsof -nP -iTCP:3000 -sTCP:LISTEN'
allows 'kill $(lsof -nP -tiTCP:3000 -sTCP:LISTEN)'  # the listener only
allows 'lsof -tiTCP:5201 -sTCP:LISTEN | xargs kill'
allows 'P=$(lsof -tnP -iTCP:3004 -sTCP:LISTEN); for p in $P; do kill $p; done'
allows 'killall Dock'
allows 'killall -HUP SystemUIServer'
allows 'grep -n pkill README.md'
allows 'rg -n "killall node" docs'
allows 'echo "pkill -f x"'
allows 'git commit -m "stop using pkill -f"'
allows $'cat <<\'EOF\'\npkill -f vite\nEOF'
allows 'echo $(( 1 + 2 ))'

# ── 7. every host's input shape ─
for fmt tool in claude Bash codex Bash grok run_terminal_command agy run_command cursor Shell; do
  decision $fmt $tool 'pkill -f "next dev"'; [[ $dec == deny ]] || fail "$fmt should deny"
  decision $fmt $tool 'kill 1234'; [[ -z $dec ]] || fail "$fmt should allow"
  (( count += 2 ))
done
out=$(jq -nc '{tool_name:"exec_command",tool_input:{cmd:"pkill -f vite"}}' | python3 "$hook")
[[ $(print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision') == deny ]] || fail "codex exec_command cmd should deny"
out=$(jq -nc '{tool_name:"local_shell",tool_input:{command:["pkill","-f","vite"]}}' | python3 "$hook")
[[ $(print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision') == deny ]] || fail "argv list should deny"

# ── 8. the reason ─
reason=$(payload claude Bash 'lsof -ti tcp:3000 | xargs kill' | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason')
[[ $reason == "[kill-guard] \`lsof -ti tcp:3000 | xargs kill\`"* ]] || fail "reason must open with the label and the whole pipeline: $reason"
[[ $reason == *"-sTCP:LISTEN"* ]] || fail "port reason must name -sTCP:LISTEN"
reason=$(payload claude Bash 'pkill -f vite' | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason')
[[ $reason == *"TaskStop"* && $reason == *"kill_command_or_subagent"* && $reason == *'echo $!'* ]] || fail "pattern reason must name the stop tools and pid file"
cursor_out=$(payload cursor Shell 'pkill -f vite' | python3 "$hook")
[[ $(print -rn -- "$cursor_out" | jq -r '.agent_message') == "[kill-guard] \`pkill -f vite\` stops processes by matching"* ]] || fail "cursor agent_message must carry the English reason"
[[ $(print -rn -- "$cursor_out" | jq -r '.user_message') == "[kill-guard] \`pkill -f vite\` 按进程名或命令行匹配来停进程"*"Claude Code 用 TaskStop"* ]] || fail "cursor user_message must carry the Chinese reason"

# ── 9. other tools, bad input, size limit and the off switch ─
decision claude Read 'pkill -f vite'; [[ -z $dec ]] || fail "other tools must pass"
out=$(print -rn -- 'not json' | python3 "$hook"); [[ $? == 0 && -z $out ]] || fail "bad json must allow"
out=$(payload claude Bash 'pkill -f vite' | KILL_GUARD=0 python3 "$hook"); rc=$?
[[ $rc == 0 && -z $out ]] || fail "KILL_GUARD=0 must allow with exit 0 (rc=$rc)"
out=$(payload claude Bash 'KILL_GUARD=0 pkill -f vite' | python3 "$hook")
[[ $(print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision') == deny ]] || fail "a prefix on the command must not turn it off"
start=$SECONDS
out=$(python3 -c 'import json; print(json.dumps({"tool_name":"Bash","tool_input":{"command":"echo $(" * 20000 + "x" + ")" * 20000 + "; kill 1"}}))' | python3 "$hook"); rc=$?
[[ $rc == 0 ]] && (( SECONDS - start < 3 )) || fail "deeply nested input must finish fast with exit 0"

print "PASS kill-guard ($count cases)"
