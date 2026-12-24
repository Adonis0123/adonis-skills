#!/bin/zsh
# Tests for worktree-guard.py (shell hook for Claude Code, Codex, Grok, agy, Cursor and pi that denies raw
# worktree commands and force branch deletes, and points the agent to the worktree-flow skill).
# Run: zsh plugins/worktree-guard/tests/worktree-guard.test.zsh   (needs python3 and jq)

set -u
script_dir="${0:A:h}"
hook="${script_dir:h}/scripts/worktree-guard.py"
fail() { print -u2 -- "FAIL: $1"; exit 1 }
count=0

[[ -f $hook ]] || fail "missing $hook"
unset WORKTREE_GUARD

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
# decision <format> <tool> <command> -> "deny" or "" ; exit code must always be 0
decision() {
  local out rc
  out=$(payload "$1" "$2" "$3" | python3 "$hook"); rc=$?
  [[ $rc == 0 ]] || fail "exit code $rc for: $3"
  [[ -z $out ]] && return
  if [[ $1 == agy ]]; then
    print -rn -- "$out" | jq -r '.decision'
  elif [[ $1 == cursor ]]; then
    print -rn -- "$out" | jq -r '.permission'
  else
    print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision'
  fi
}
reason() { payload claude Bash "$1" | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason' }
denies() { (( count++ )); [[ "$(decision claude Bash "$1")" == deny ]] || fail "should deny: $1" }
allows() { (( count++ )); [[ -z "$(decision claude Bash "$1")" ]] || fail "should allow: $1" }

# ── 1. raw git worktree add / remove ─────────────────────────────────────────
denies 'git worktree add -b x .worktrees/x'
denies 'git worktree add ../x main'
denies 'git worktree remove .worktrees/x'
denies 'git worktree remove --force .worktrees/x'
denies 'git -C ~/repo worktree add -b feat/x ../x'
denies 'git -c core.hooksPath=/dev/null -C ~/repo worktree remove ../x'
denies 'git --git-dir=.git worktree add ../x'
denies '/usr/bin/git worktree add ../x'

# ── 2. force branch deletes ──────────────────────────────────────────────────
denies 'git branch -D feat/x'
denies 'git branch --delete --force feat/x'
denies 'git branch -d -f feat/x'
denies 'git branch -df feat/x'
denies 'git branch -fd feat/x'
denies 'git branch --delete -f feat/x'
denies 'git branch -d --force feat/x'
denies 'git branch --del --force feat/x'
denies 'git -C ~/repo branch -D feat/x'
denies 'git branch -rD origin/feat/x'
denies 'git branch --color -D feat/x'
denies 'git branch --abbrev -d -f feat/x'
denies 'git branch --sort refname -D x'
denies "git branch '--format=%(refname)' -d -f x"

# ── 3. Orca's worktree rm, through every launcher ────────────────────────────
denies 'orca worktree rm --worktree x'
denies 'orca-dev worktree rm --worktree x'
denies 'orca-ide worktree rm --worktree x'
denies '"$ORCA_CLI_COMMAND" worktree rm --worktree x'
denies '${ORCA_CLI_COMMAND} worktree rm --worktree x'
denies '$ORCA_CLI_COMMAND worktree rm --worktree x'
denies '"${ORCA_CLI_COMMAND:-orca}" worktree rm --worktree x'
denies '${ORCA_CLI_COMMAND-orca} worktree rm --worktree x'
denies 'orca --host remote worktree rm --worktree x'
denies 'orca --environment prod worktree rm --worktree x'
denies 'orca --pairing-code abc worktree rm --worktree x'
denies 'orca worktree remove --worktree x'
denies 'orca worktree rm --worktree path:/x'
denies '/Applications/Orca.app/Contents/Resources/bin/orca worktree rm --worktree x'

# ── 4. env prefixes, wrappers, chains, substitutions and shell -c ────────────
denies 'FOO=1 git worktree add ../x'
denies 'env -i git worktree add ../x'
denies 'sudo git branch -D x'
denies 'command git worktree remove ../x'
denies 'cd ~/repo && git worktree add ../x'
denies 'git status; git worktree remove ../x'
denies 'false || git branch -D x'
denies 'git branch --list | xargs git branch -D'
denies $'git status\ngit worktree add ../x'
denies 'echo $(git worktree add ../x)'
denies 'echo `git branch -D x`'
denies "bash -c 'git worktree add ../x'"
denies "zsh -lc 'cd ~/repo && orca worktree rm --worktree x'"
denies 'eval "git branch -D x"'
denies $'cat <<EOF\n$(git worktree remove ../x)\nEOF'
# the off switch is read from the hook's own environment, never from the agent's command
denies 'WORKTREE_GUARD=0 git worktree add ../x'
denies 'env WORKTREE_GUARD=0 git branch -D x'

# ── 5. safe forms pass ───────────────────────────────────────────────────────
allows 'git worktree list'
allows 'git worktree list --porcelain'
allows 'git -C ~/repo worktree list'
allows 'git worktree prune'
allows 'git worktree prune --dry-run'
allows 'git worktree lock ../x'
allows 'git worktree repair'
allows 'git branch -d feat/x'
allows 'git branch --delete feat/x'
allows 'git branch -f feat/x origin/main'
allows 'git branch --force feat/x origin/main'
allows 'git branch -u origin/main'
allows "git branch '--format=%(refname)' -d"
allows 'git branch --sort refname -d x'
# --contains takes the next word as its value (git parse-options), so this -D names a commit, not a delete
allows 'git branch --contains -D'
allows 'git branch'
allows 'git branch -a'
allows 'orca worktree list'
allows 'orca worktree ps'
allows 'orca search worktree'
allows 'orca search worktree rm'
allows 'orca search worktree create'
# worktree create passes only when the same command also titles the card (agent-dispatch's Orca mode does)
denies 'orca worktree create --name x'
denies 'orca-ide worktree create --name x'
denies '"$ORCA_CLI_COMMAND" worktree create --name x --base-branch main'
denies 'OUT=$(orca worktree create --name x --json); echo "$OUT"'
denies 'orca worktree create --name x && orca worktree set --worktree name:x --workspace-status todo'
denies 'orca worktree create --name x && orca worktree set --worktree name:x --display-name ""'
denies 'orca worktree create --name x; orca worktree create --name y; orca worktree set --worktree name:x --display-name "X task"'
allows 'orca worktree create --name x && orca worktree set --worktree name:x --display-name "X task"'
allows 'W=$(orca worktree create --name x --json | jq -r .result.worktree.path); orca worktree set --worktree "path:$W" --display-name="X task" --json'
denies 'orca worktree set --worktree path:/old --display-name "Keep"; orca worktree create --name x'
allows 'orca worktree set --worktree "path:$(orca worktree create --name x --json | jq -r .result.worktree.path)" --display-name "X task"'
allows 'orca worktree create --help'
allows 'grep -rn "orca worktree create" docs'
allows 'git worktree move .worktrees/x ../y'
allows 'git -C ~/repo worktree move ../x ../y'
allows 'orca --json search worktree rm'
allows 'orca --json worktree list'
allows 'orca worktree set --worktree x --workspace-status done'
allows 'python3 scripts/worktree_flow.py new feat/x'
allows 'python3 scripts/worktree_flow.py remove ../x --yes'
allows 'git status'

# ── 6. text that is not run passes ───────────────────────────────────────────
allows 'grep -n "git worktree add" docs/x.md'
allows "echo 'git branch -D x'"
allows "git commit -m 'block git worktree remove and git branch -D'"
allows '# git worktree add ../x'
allows $'cat > /tmp/notes.md <<\'EOF\'\ngit worktree add ../x\ngit branch -D x\nEOF'
allows 'command -v git'

# ── 7. EnterWorktree and other tools ─────────────────────────────────────────
(( count++ )); out=$(jq -nc '{hook_event_name:"PreToolUse",tool_name:"EnterWorktree",tool_input:{name:"x"}}' | python3 "$hook")
[[ "$(print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision')" == deny ]] || fail "EnterWorktree must deny"
(( count++ )); out=$(jq -nc '{tool_name:"EnterWorktree"}' | python3 "$hook")
[[ "$(print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision')" == deny ]] || fail "EnterWorktree without input must deny"
(( count++ )); [[ -z "$(decision claude ExitWorktree 'x')" ]] || fail "ExitWorktree must allow"
(( count++ )); [[ -z "$(decision claude Read 'git worktree add ../x')" ]] || fail "non-shell tools must allow"

# ── 8. Codex, Grok, agy and Cursor payloads ──────────────────────────────────────────
(( count++ )); [[ "$(decision codex Bash 'git worktree add ../x')" == deny ]] || fail "codex payload must deny"
(( count++ )); [[ -z "$(decision codex Bash 'git worktree list')" ]] || fail "codex list must allow"
(( count++ )); [[ "$(decision grok run_terminal_command 'git branch -D x')" == deny ]] || fail "grok payload must deny"
(( count++ )); [[ -z "$(decision grok run_terminal_command 'git branch -d x')" ]] || fail "grok safe delete must allow"
(( count++ )); [[ "$(decision agy run_command 'orca worktree rm --worktree x')" == deny ]] || fail "agy payload must deny"
(( count++ )); [[ -z "$(decision agy run_command 'git worktree prune')" ]] || fail "agy prune must allow"
(( count++ )); out=$(payload agy run_command 'git worktree add ../x' | python3 "$hook")
[[ "$(print -rn -- "$out" | jq -r '.reason')" == '[worktree-guard] '* ]] || fail "agy reason must open with the label"
(( count++ )); [[ "$(decision cursor - 'git worktree add -b x .worktrees/x')" == deny ]] || fail "cursor payload must deny"
(( count++ )); [[ "$(decision cursor - "bash -c 'git branch -D x'")" == deny ]] || fail "cursor nested shell must deny"
(( count++ )); [[ -z "$(decision cursor - 'git worktree list')" ]] || fail "cursor list must allow"
(( count++ )); out=$(payload cursor - 'git worktree remove ../x' | python3 "$hook")
[[ "$(print -rn -- "$out" | jq -r '.agent_message')" == '[worktree-guard] `git worktree remove` bypasses'*'`remove` subcommand'* ]] || fail "cursor agent_message must carry the English reason"
[[ "$(print -rn -- "$out" | jq -r '.user_message')" == '[worktree-guard] `git worktree remove` 绕过了'*'`remove` 子命令'* ]] || fail "cursor user_message must carry the Chinese reason"
[[ "$(print -rn -- "$out" | jq -r 'has("hookSpecificOutput")')" == false ]] || fail "cursor output must not use the Claude shape"
(( count++ )); out=$(print -rn -- '{"hook_event_name":"beforeShellExecution","command":42}' | python3 "$hook"); [[ $? == 0 && -z $out ]] || fail "cursor bad command must allow"

# ── 9. reasons are English, open with the label and say how to proceed ───────
(( count++ )); [[ "$(reason 'git worktree add ../x')" == '[worktree-guard] `git worktree add` '*"worktree-flow's \`new\` subcommand"* ]] || fail "add reason must point to new"
(( count++ )); [[ "$(reason 'git worktree remove ../x')" == '[worktree-guard] '*"worktree-flow's \`remove\` subcommand"*'--yes'* ]] || fail "remove reason must point to remove"
(( count++ )); [[ "$(reason 'git branch -D x')" == '[worktree-guard] '*'`remove` subcommand'*'--delete-branch'* ]] || fail "branch reason must point to remove --delete-branch"
(( count++ )); [[ "$(reason 'git branch -D x')" == *'`worktree-flow remove --branch <branch>`'* ]] || fail "branch reason must name remove --branch for a branch without a worktree"
(( count++ )); [[ "$(reason 'git branch -D x')" == *'`worktree-flow abandon`'* ]] || fail "branch reason must name abandon for unmerged work"
(( count++ )); [[ "$(reason 'orca worktree rm --worktree x')" == '[worktree-guard] `orca worktree rm` '*'`remove` subcommand'*'abandon'* ]] || fail "orca rm reason must point to remove and abandon"
(( count++ )); [[ "$(reason 'orca worktree create --name x')" == '[worktree-guard] `orca worktree create` '*'--display-name'* ]] || fail "orca create reason must ask for a title"
(( count++ )); [[ "$(decision agy run_command 'orca worktree create --name x')" == deny ]] || fail "agy untitled create must deny"
(( count++ )); [[ "$(reason 'git worktree add ../x')" == *'worktree-flow skill docs'* ]] || fail "reason must name the skill's docs"
(( count++ )); [[ "$(reason 'git worktree add ../x')" != *WORKTREE_GUARD* ]] || fail "reason must not reveal the off switch"
(( count++ )); [[ "$(reason 'git worktree add ../x')" != *$'\n'* ]] || fail "reason must be one line"

# ── 10. bad input, oversized input and the off switch allow (fail-open) ──────
for bad in '' 'not json' '[]' '{"tool_name":"Bash"}' '{"tool_name":"Bash","tool_input":{"command":42}}' \
           '{"tool_name":"Bash","tool_input":"git worktree add ../x"}'; do
  (( count++ )); out=$(print -rn -- "$bad" | python3 "$hook"); [[ $? == 0 && -z $out ]] || fail "bad input must allow: $bad"
done
(( count++ )); out=$(payload claude Bash 'git worktree add ../x' | WORKTREE_GUARD=0 python3 "$hook")
[[ -z $out ]] || fail "WORKTREE_GUARD=0 disables"
(( count++ )); out=$(jq -nc '{tool_name:"EnterWorktree"}' | WORKTREE_GUARD=0 python3 "$hook")
[[ -z $out ]] || fail "WORKTREE_GUARD=0 disables the EnterWorktree check"

# ── 11. default branch inside a linked worktree (temp repo; main worktree on a PR branch) ──
tmp=$(mktemp -d)
git -C "$tmp" init -q -b main repo && git -C "$tmp/repo" -c user.name=t -c user.email=t@t commit -q --allow-empty -m init
git -C "$tmp/repo" switch -q -c pr-1
git -C "$tmp/repo" worktree add -q -b fix/x "$tmp/repo/.worktrees/fix/x" main
mkdir -p "$tmp/sub/inner" && git -C "$tmp/sub" init -q -b main
wt="$tmp/repo/.worktrees/fix/x"
at() { jq -nc --arg c "$2" --arg d "$1" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecision // empty' }
denies_at() { (( count++ )); [[ "$(at "$1" "$2")" == deny ]] || fail "should deny in $1: $2" }
allows_at() { (( count++ )); [[ -z "$(at "$1" "$2")" ]] || fail "should allow in $1: $2" }
denies_at "$wt" 'git switch main'
denies_at "$wt" 'git checkout main'
denies_at "$wt" 'git switch -C main'
denies_at "$wt" 'git checkout -B main origin/main'
denies_at "$wt" 'git checkout master'
denies_at "$wt/sub" 'git switch main'
denies_at "$tmp/repo" "git -C $wt switch main"
denies_at "$tmp/repo" "cd $wt && git switch main"
denies_at "$tmp/repo" "bash -c 'cd $wt && git checkout main'"
allows_at "$wt" 'git checkout main -- README.md'
allows_at "$wt" 'git checkout main README.md'
allows_at "$wt" 'git switch --detach main'
allows_at "$wt" 'git checkout --detach origin/main'
allows_at "$wt" 'git switch -c feat/y main'
allows_at "$wt" 'git checkout -b feat/y main'
allows_at "$wt" 'git checkout origin/main'
allows_at "$wt" 'git switch feat/other'
allows_at "$wt" 'git switch test-rd'
allows_at "$tmp/repo" 'git switch main'
allows_at "$tmp/repo" 'git checkout main'
allows_at "$tmp/sub/inner" 'git switch main'
# the deny says to go to the main worktree; a folder in a variable is unknown, so these pass
allows_at "$wt" 'git -C "$MAIN" switch main'
allows_at "$wt" 'cd "$MAIN" && git switch main'
allows_at "$wt" 'cd $(git rev-parse --show-toplevel)/../.. && git switch main'
allows_at "$wt" 'cd - && git switch main'
allows_at "$wt" 'popd && git switch main'
allows_at "$wt" "cd $tmp/repo && git switch main"
allows_at "$wt" 'git checkout -d main'
(( count++ )); [[ "$(jq -nc --arg c 'git switch main' --arg d "$wt" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason')" == '[worktree-guard] `git switch main (in a linked worktree)` would make this worktree hold the default branch'*'in the main worktree'*'--detach'*'Wrap-up'* ]] || fail "main reason must say where to go"
(( count++ )); [[ "$(jq -nc --arg c 'git switch main' --arg d "$wt" '{hook_event_name:"beforeShellExecution",command:$c,cwd:"",workspace_roots:[$d]}' | python3 "$hook" | jq -r '.permission')" == deny ]] || fail "cursor workspace_roots must count as cwd"
(( count++ )); [[ "$(cd "$wt" && jq -nc '{toolCall:{name:"run_command",args:{CommandLine:"git switch main"}}}' | python3 "$hook" | jq -r '.decision')" == deny ]] || fail "agy falls back to the hook cwd"
rm -rf -- "${tmp:?}"  # mktemp folder

print -- "PASS: worktree-guard ($count checks)"
