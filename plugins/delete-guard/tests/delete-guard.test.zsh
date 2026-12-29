#!/bin/zsh
# Tests for delete-guard.py (PreToolUse hook for Claude Code, Codex and Grok that denies
# recursive deletes outside temp dirs and git commands that discard uncommitted work).
# Run: zsh plugins/delete-guard/tests/delete-guard.test.zsh   (needs python3 and jq)

set -u
script_dir="${0:A:h}"
hook="${script_dir:h}/scripts/delete-guard.py"
fail() { print -u2 -- "FAIL: $1"; exit 1 }
count=0

[[ -f $hook ]] || fail "missing $hook"

export TMPDIR=/private/var/folders/zz/test-tmpdir/T/
cwd=$HOME/delete-guard-test-project

# decision <format> <tool> <command> [cwd] -> "deny" or "" ; exit code must always be 0
decision() {
  local fmt=$1 tool=$2 cmd=$3 dir=${4-$cwd} payload out rc
  case $fmt in
    claude|codex) payload=$(jq -nc --arg t "$tool" --arg c "$cmd" --arg d "$dir" \
      '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:{command:$c},cwd:$d}') ;;
    grok) payload=$(jq -nc --arg t "$tool" --arg c "$cmd" --arg d "$dir" \
      '{hookEventName:"pre_tool_use",hook_event_name:"PreToolUse",toolName:$t,toolInput:{command:$c},cwd:$d,toolInputTruncated:false}') ;;
  esac
  out=$(print -rn -- "$payload" | python3 "$hook"); rc=$?
  [[ $rc == 0 ]] || fail "exit code $rc for: $cmd"
  [[ -z $out ]] && return
  print -rn -- "$out" | jq -r '.hookSpecificOutput.permissionDecision'
}
reason() {
  jq -nc --arg c "$1" --arg d "$cwd" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' | python3 "$hook" \
    | jq -r '.hookSpecificOutput.permissionDecisionReason'
}
# reason_as <format> <tool> <command> -> the deny reason for that host's payload shape
reason_as() {
  local payload
  case $1 in
    claude|codex) payload=$(jq -nc --arg t "$2" --arg c "$3" --arg d "$cwd" \
      '{hook_event_name:"PreToolUse",tool_name:$t,tool_input:{command:$c},cwd:$d}') ;;
    grok) payload=$(jq -nc --arg t "$2" --arg c "$3" --arg d "$cwd" \
      '{hookEventName:"pre_tool_use",hook_event_name:"PreToolUse",toolName:$t,toolInput:{command:$c},cwd:$d,toolInputTruncated:false}') ;;
  esac
  print -rn -- "$payload" | python3 "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason'
}
typeset -a positive_cmds positive_cwds
denies() { (( count++ )); [[ "$(decision claude Bash "$1" "${2-$cwd}")" == deny ]] || fail "should deny: $1" }
allows() {
  (( count++ ))
  local dir=${2-$cwd} out rc
  out=$(decision claude Bash "$1" "$dir"); rc=$?
  [[ $rc == 0 && -z $out ]] || fail "should allow (rc=$rc): $1"
  positive_cmds+=("$1")
  positive_cwds+=("$dir")
}

# ── 1. recursive rm in every spelling ────────────────────────────────────────
denies 'rm -r build'
denies 'rm -R build'
denies 'rm -rf ~/delete-guard-probe'
denies 'rm -fr ~/x'
denies 'rm -Rf ~/x'
denies 'rm -r -f ~/x'
denies 'rm -f -r ~/x'
denies 'rm --recursive --force ~/x'
denies 'rm ~/x -rf'
denies '/bin/rm -rf ~/x'
denies 'sudo rm -rf /opt/x'
denies 'sudo -u root rm -rf /opt/x'
denies 'command rm -rf ~/x'
denies '\rm -rf ~/x'
denies 'find . -name node_modules | xargs rm -r'
denies 'git ls-files -o | xargs -0 rm -rf'
denies 'FOO=1 rm -rf ~/x'
denies 'env -i rm -rf ~/x'
denies 'rm -rf node_modules 2>/dev/null'
denies 'rm -rf /'

# ── 2. git commands that discard uncommitted work ────────────────────────────
denies 'git reset --hard'
denies 'git reset --hard HEAD~1'
denies 'git -C ~/repo reset --hard origin/main'
denies 'git clean -f'
denies 'git clean -fdx'
denies 'git clean --force -d'
denies 'git checkout -- src/a.ts'
denies 'git checkout HEAD -- src/a.ts'
denies 'git checkout .'
denies 'git restore src/a.ts'
denies 'git restore .'
denies 'git restore --staged --worktree src/a.ts'
denies 'git stash drop'
denies 'git stash drop stash@{1}'
denies 'git stash clear'

# ── 3. find that deletes ─────────────────────────────────────────────────────
denies 'find . -name "*.log" -delete'
denies 'find ~/x -type f -delete'
denies 'find ~ -name "*.bak" -exec rm {} \;'
denies 'find . -exec rm -rf {} +'
denies 'find . -execdir rm -f {} \;'
denies "find . -type d -exec sh -c 'rm -rf {}' \\;"

# ── 4. commands split by operators, newlines, substitutions and shell -c ─────
denies 'echo ok; rm -rf ~/x'
denies 'true && rm -rf ~/x'
denies 'false || rm -rf ~/x'
denies 'echo a | rm -rf ~/x'
denies 'sleep 1 & rm -rf ~/x'
denies $'echo a\nrm -rf ~/x'
denies 'echo $(rm -rf ~/x)'
denies 'echo `rm -rf ~/x`'
denies "bash -c 'rm -rf ~/x'"
denies 'sh -c "cd ~ && rm -rf x"'
denies "zsh -lc 'git reset --hard'"
denies "bash -c \"sh -c 'rm -rf ~/x'\""
denies 'eval "rm -rf ~/x"'
denies '(cd /tmp); rm -rf build'
denies 'cd ~ && rm -rf build'

# ── 5. targets that cannot be resolved count as outside temp dirs ────────────
denies 'rm -rf "$HOME/x"'
denies 'rm -rf $DIR'
denies 'rm -rf "${D:?}"/*'
denies 'rm -rf "$(mktemp -d)"'
denies 'rm -rf /tm*'
denies 'rm -rf /tmp/../Users/you'
denies 'rm -rf /tmp/*/../../etc'
denies 'rm -rf /tmp'
denies 'rm -rf build' ''
denies 'rm -rf ~user/x'
denies 'rm -rf {a,b}'

# ── 6. recursive deletes inside temp dirs pass ───────────────────────────────
allows 'rm -rf /tmp/delete-guard-probe'
allows 'rm -rf /private/tmp/a /tmp/b'
allows 'rm -rf /tmp/build/*'
allows 'rm -rf /tmp/*'
allows 'rm -rf "$TMPDIR/x"'
allows 'rm -rf ${TMPDIR}/x'
allows 'rm -rf /private/var/folders/ab/cd/T/x'
allows 'rm -rf /var/folders/ab/cd/T/x'
allows 'rm -rf build' /private/tmp/delete-guard-test/scratch
allows 'cd /tmp/work && rm -rf build'
allows 'find /tmp/x -name "*.log" -delete'
allows 'find /tmp -exec rm -rf {} +'
allows "bash -c 'rm -rf /tmp/x'"
allows 'TMPDIR= rm -rf /tmp/x'

# ── 7. non-recursive rm, trash and safe git forms pass ───────────────────────
allows 'rm a.txt'
allows 'rm -f ~/a.txt'
allows 'rm -- -weird-name'
allows 'rm *.pyc'
allows 'find . -name "*.pyc" | xargs rm'
allows 'trash ~/x'
allows '/usr/bin/trash ~/delete-guard-probe'
allows 'git restore --staged src/a.ts'
allows 'git restore -S .'
allows 'git clean -n'
allows 'git clean -fn'
allows 'git clean --dry-run -d'
allows 'git checkout -b feat/x'
allows 'git checkout main'
allows 'git reset HEAD~1'
allows 'git reset --soft HEAD~1'
allows 'git stash'
allows 'git stash list'
allows 'git stash pop'
allows 'git rm --cached a.txt'
allows 'find . -name "*.ts" -exec grep -l foo {} \;'
allows 'rmdir ~/empty'

# ── 8. text that is not run passes ───────────────────────────────────────────
allows 'grep -n "rm -rf ~" docs/x.md'
allows "echo 'git reset --hard'"
allows '# rm -rf ~/x'
allows $'cat > /tmp/notes.md <<\'EOF\'\nrm -rf ~\ngit reset --hard\nEOF'
allows 'command -v rm'

# ── 8b. gaps found in review (Codex), each with a neighbouring form that still passes ─
# 1) find -exec sub-commands are always checked; only `{}` is exempt, and only under safe start points
denies 'find /tmp -exec rm -rf /Users/you \;'
denies 'find /tmp -name a -exec sh -c "rm -rf ~/x" \;'
allows 'find /tmp -exec rm -rf {} \;'
allows 'find /tmp -name a -exec rm -rf /tmp/other \;'
# 2) $'...' escapes and brace expansion in a recursive rm target
denies $'rm -rf $\'/tmp/\\x2e\\x2e/Users/you\''
denies 'rm -rf /tmp/{a,../Users/you}'
denies 'rm -rf /tmp/{a,b}'
allows 'rm -rf /tmp/a /tmp/b'
allows "bash -c \$'rm -rf /tmp/x'"
# 3) cd that may fail: after `;`, `||` or a newline the old cwd is still possible
denies 'cd /tmp/nonexistent; rm -rf build'
denies $'cd /tmp/w\nrm -rf build'
denies 'cd /tmp/w || exit 1; rm -rf build'
denies 'cd /tmp/w && echo hi; rm -rf build'
allows 'cd /tmp/w && rm -rf build'
allows 'cd /tmp/w; rm -rf build' /tmp
allows 'cd /tmp/w && echo hi && rm -rf build'
# 4) a command substitution is checked with the cwd where it appears
denies 'echo $(rm -rf build); cd /tmp'
denies 'echo "$(rm -rf build)" && cd /tmp'
allows 'cd /tmp && echo $(rm -rf build)'
# 5) env -C / --chdir and sudo -D set the inner command's cwd
denies 'env -C /Users rm -rf build' /tmp
denies 'env --chdir=/Users rm -rf build' /tmp
denies 'env -C/Users rm -rf build' /tmp
denies 'sudo -D /Users rm -rf build' /tmp
allows 'env -C /tmp/w rm -rf build'
allows 'env FOO=1 rm -rf build' /tmp/w
# 6) an unquoted heredoc body runs $(...) and backticks; a quoted one does not
denies $'cat <<EOF\n$(rm -rf ~/x)\nEOF'
denies $'cat <<EOF > /tmp/out\n`git reset --hard`\nEOF'
denies $'cat <<-EOF\n\tline $(rm -rf ~/x)\n\tEOF'
allows $'cat <<\'EOF\'\n$(rm -rf ~/x)\nEOF'
allows $'cat <<"EOF"\n`rm -rf ~/x`\nEOF'
allows $'cat <<\\EOF\n$(rm -rf ~/x)\nEOF'
allows $'cat <<EOF\n\\$(rm -rf ~/x) $((1 + 2))\nEOF'
# 7) git options are parsed by meaning: after `--` all are paths, -e/-s take a value
denies 'git clean -f -- -notes'
denies 'git clean -f -e notes'
denies 'git clean -f -en'
allows 'git clean -fn'
allows 'git clean -f -n -e notes'
denies 'git restore -sSNAP file'
denies 'git restore --source SNAP file'
allows 'git restore -s HEAD -S file'
allows 'git restore --source=HEAD --staged file'
denies 'git checkout -f -- -b'
allows 'git checkout -b feat/x -- '
denies 'git reset -q --hard'
allows 'git reset -- --hard'
# 8) any unique prefix of --recursive
denies 'rm --rec /Users/you'
denies 'rm --r /Users/you'
denies 'rm --recursive=x ~/x'
allows 'rm --re /tmp/x'
allows 'rm --force ~/a.txt'

# ── 8c. linear safe temp variable allowlist (fail-closed on complex syntax) ──
# Allowed linear idioms
allows 'TMP=$(mktemp -d /tmp/foo.XXXXXX) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d) && rm -rf "${TMP}"'
allows 'TMP=$(mktemp -d) && rm -rf "$TMP/sub"'
allows 'TMP=$(mktemp -d) && rm -rf "${TMP}/sub"'
allows 'TMP=$(mktemp -d) && rm -rf "$TMP"/*'
allows 'TMP=$(mktemp -d) && rm -rf $TMP'
allows 'TMP=$(mktemp -d -t foo) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -dt foo) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d -p /tmp) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d --tmpdir=/tmp) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d --tmpdir) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d -p /tmp project/build.XXXXXX) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d --tmpdir=/tmp project/build.XXXXXX) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d --tmpdir project/build.XXXXXX) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d "$TMPDIR/foo.XXXXXX") && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d 2>/dev/null) && rm -rf "$TMP/sub"'
allows 'TMP=$(mktemp -d) || exit 1; rm -rf "$TMP/sub"'
allows 'TMP=$(mktemp -d) || exit 1; find "$TMP" -delete'
allows 'TMP=$(mktemp -d); rm -rf "$TMP"'
allows $'TMP=$(mktemp -d)\necho hi\nrm -rf "$TMP"'
allows 'TMP=$(mktemp -d); rm -rf "${TMP:?}/sub"'
allows 'TMP=$(mktemp -d); rm -rf "${TMP:?missing}/sub"'
allows 'TMP=$(mktemp -d); rm -rf "${TMP:?}"/*'
allows 'TMP="$(mktemp -d /tmp/foo.XXXXXX)" && rm -rf "$TMP"'
allows 'TMP=`mktemp -d` && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d) && echo hi > "$TMP/a" && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d) && cp a "$TMP" && rm -rf "$TMP/sub"'
allows 'TMP=$(mktemp -d) && cd "$TMP" && rm -rf build'
allows 'TMP=$(mktemp -d) && find "$TMP" -delete'
allows 'dir=/tmp/bar; rm -rf "$dir"'
allows 'dir=/tmp/bar; rm -rf "$dir/sub"'
allows 'dir=/tmp; rm -rf "$dir/sub"'
allows 'dir="$TMPDIR/bar"; rm -rf "$dir"'
allows 'base=/tmp/; TMP=$(mktemp -d "${base}foo.XXXXXX") && rm -rf "$TMP"'
allows 'export TMPDIR=/tmp/; TMP=$(mktemp -d "${TMPDIR}foo.XXXXXX") && rm -rf "$TMP"'
allows 'dir=/tmp/bar other=/tmp/baz; rm -rf "$dir" "$other"'
allows 'a=/tmp/1 b="$a/2"; rm -rf "$a" "$b"'
allows 'TMP=$(mktemp -d) && SUB="$TMP/sub" && rm -rf "$SUB"'
allows 'dir="/tmp/my dir"; rm -rf "$dir"'
allows 'd="/tmp/a b"; TMP=$(mktemp -d -p "$d") && rm -rf "$TMP"'
allows 'export dir=/tmp/bar; rm -rf "$dir"'
allows 'dir=/tmp/bar; export dir; rm -rf "$dir"'
allows 'IFS=/; a=$TMPDIR/sub; rm -rf "$a"'
allows 'IFS=/; TMP=$(mktemp -d) && rm -rf "$TMP/sub"'
allows 'TMPDIR=""; rm -rf "${TMPDIR:-/tmp}/sub"'
allows 'unset TMPDIR; rm -rf "${TMPDIR-/tmp}/sub"'
allows 'TMPDIR=""; unset TMPDIR; rm -rf "${TMPDIR-/tmp}/sub"'
allows 'unset TMPDIR; TMP=$(mktemp -d) && rm -rf "$TMP"'
allows 'TMP=$(mktemp -d) && trap -p && rm -rf "$TMP/sub"'

# Denied: unset/unknown/non-temp/relative vars and temp roots themselves
denies 'rm -rf "$TMP"'
denies 'rm -rf "${TMP}"'
denies 'rm -rf "$TMP/sub"'
denies 'rm -rf "$TMPDIR"'
denies 'dir=$HOME/foo; rm -rf "$dir"'
denies 'dir=~/foo; rm -rf "$dir"'
denies 'dir=/opt/project/foo; rm -rf "$dir"'
denies 'dir=build; rm -rf "$dir"'
denies 'cd /tmp/w && dir=build && cd ~ && rm -rf "$dir"'
denies 'dir=/tmp; rm -rf "$dir"'
denies 'dir=/private/tmp; rm -rf "$dir"'
denies 'dir="$TMPDIR"; rm -rf "$dir"'
denies 'base=/tmp/; rm -rf "$base"'
denies 'export TMPDIR=/tmp/; rm -rf "$TMPDIR"'
denies 'TMP=$(mktemp -d); TMP=/tmp; rm -rf "$TMP"'

# Denied: unsafe reassignment, traversal, unguarded empty suffixes, word-splitting
denies 'TMP=$(mktemp -d); TMP=/opt/project; rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && TMP=/opt/project && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && rm -rf "$TMP" ~/x'
denies 'TMP=$(mktemp -d) && rm -rf "$TMP/../Users"'
denies 'TMP=$(mktemp -d /tmp/foo.XXXXXX) && rm -rf "$TMP/../Users"'
denies 'TMP=$(mktemp -d) && rm -rf "$TMP/.."'
denies 'TMP=$(mktemp -d) && rm -rf "${TMP}../Users"'
denies 'TMP=$(mktemp -d) && rm -rf "${TMP}foo"'
denies 'TMP=$(mktemp -d) && rm -rf "${TMP:-/opt/project}"'
denies 'dir=/tmp/bar; rm -rf "$dir/../Users"'
denies 'TMP=$(mktemp -d) && cd "$TMP" && rm -rf ../Users'
denies 'TMP=$(mktemp -d) && SUB="$TMP/../Users" && rm -rf "$SUB"'
denies 'TMP=$(mktemp -d); rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d); rm -rf "$TMP/"'
denies 'TMP=$(mktemp -d); rm -rf "$TMP"/*'
denies 'TMP=$(mktemp -d); rm -rf "${TMP?}/sub"'
denies 'TMP=$(mktemp -d); echo hi && rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d) && echo hi; rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d); cd "$TMP" && rm -rf build'
denies 'TMP=$(mktemp -d); find "$TMP" -delete'
denies 'dir="/tmp/a /opt/project"; rm -rf $dir'
denies 'TMP=$(mktemp -d "/tmp/a b.XXXXXX") && rm -rf $TMP'
denies 'd="/tmp/a b"; TMP=$(mktemp -d -p "$d") && rm -rf $TMP'
denies 't="/tmp/a b.XXXXXX"; TMP=$(mktemp -d "$t") && rm -rf $TMP'

# Denied: unsafe mktemp forms, relative templates, non-2>/dev/null redirs, non-mktemp subs
denies 'TMP=$(mktemp -d "$HOME/x.XXXXXX") && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d /opt/project/x.XXXXXX) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d -p /opt/project) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d --tmpdir=/opt/project) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d -p "$UNKNOWN") && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d "/tmp/$UNKNOWN.XXXXXX") && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d /tmp/../opt/x.XXXXXX) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d -p /tmp ../../opt/x.XXXXXX) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d foo.XXXXXX) && rm -rf "$TMP"'
denies 'cd /tmp/work && TMP=$(mktemp -d foo.XXXXXX) && rm -rf "$TMP"'
denies 'cd /tmp/work && TMP=$(mktemp -d foo.XXXXXX) && cd /opt/project && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d -t ../Users) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d -t foo /opt/project/x.XXXXXX) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d /tmp/a.XXXXXX /tmp/b.XXXXXX) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d /tmp) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d >/dev/null) && rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d 1>/dev/null) && rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d &>/dev/null) && rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d "2">/dev/null) && rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d 2>&1) && rm -rf "$TMP"'
denies 'TMP=$(TMPDIR=/opt/project mktemp -d) && rm -rf "$TMP"'
denies 'TMP=$(pwd) && rm -rf "$TMP"'
denies 'TMP=$(echo /tmp/foo) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d; echo /opt/project) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d | cat) && rm -rf "$TMP"'
denies 'a=$(mktemp -d) b=$(mktemp -d) && rm -rf "$a/sub"'
denies 'a=$(mktemp -d) b=$(mktemp -d) && rm -rf "$b/sub"'

# Denied: complex syntax & barrier builtins (fail-closed reset)
denies 'false && TMP=/tmp/foo; rm -rf "$TMP"'
denies 'false && TMP=$(mktemp -d); rm -rf "$TMP"'
denies 'false && TMP=$(mktemp -d) || exit 1; rm -rf "$TMP/sub"'
denies 'true || TMP=/tmp/foo; rm -rf "$TMP"'
denies 'true || TMP=/tmp/foo && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) || TMP=/opt/project; rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) || command exit 1; rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d) || builtin exit 1; rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d) || exit 1 >/tmp/x; rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d) || (exit 1); rm -rf "$TMP/sub"'
denies 'TMP=$(mktemp -d) || exit 1 & rm -rf "$TMP/sub"'
denies '! TMP=$(mktemp -d) && rm -rf "$TMP/Users"'
denies '! cd /tmp/work && rm -rf foo'
denies 'if cond; then TMP=/tmp/foo; fi; rm -rf "$TMP"'
denies 'if true; then TMP=/tmp/a; else TMP=/tmp/b; fi; rm -rf "$TMP"'
denies 'case "$x" in a) d=/tmp/a;; *) d=/tmp/b;; esac; rm -rf "$d"'
denies 'for i in 1 2; do TMP=/tmp/a; done; rm -rf "$TMP"'
denies 'TMP=/tmp/foo; for i in 1 2; do rm -rf "$TMP"; TMP=/opt/project; done'
denies '(TMP=/tmp/foo); rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && (cd "$TMP" && pwd) && rm -rf "$TMP/build"'
denies '{ TMP=$(mktemp -d); } | cat && rm -rf "$TMP/sub"'
denies 'TMP=/tmp/foo & rm -rf "$TMP"'
denies 'TMP=/tmp/foo | rm -rf "$TMP"'
denies 'echo hi | TMP=/tmp/foo; rm -rf "$TMP"'
denies 'TMP=/tmp/foo echo hi; rm -rf "$TMP"'
denies 'TMP=/tmp/foo rm -rf "$TMP"'
denies 'f() { TMP=/tmp/foo; }; rm -rf "$TMP"'
denies 'export TMP=$(mktemp -d) && rm -rf "$TMP"'
denies 'a=/opt/project; export a=/tmp/ok b="$a/build"; rm -rf "$b"'
denies 'local TMP=/tmp/ok; rm -rf "$TMP"'
denies 'readonly TMP=/opt/project; TMP=/tmp/ok; rm -rf "$TMP"'
denies 'declare -r TMP=/opt/project; TMP=/tmp/ok; rm -rf "$TMP"'
denies 'typeset -r TMP=/opt/project; TMP=/tmp/ok; rm -rf "$TMP"'
denies 'trap "TMP=/opt/project" ERR; TMP=$(mktemp -d) && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d); trap "TMP=/opt/project" ERR; false; rm -rf "$TMP"'
denies 'IFS=/; TMP=$(mktemp -d) && rm -rf ${TMP}/sub'
denies 'IFS=/; rm -rf $TMPDIR/sub'
denies 'IFS=/; a=$TMPDIR/sub; rm -rf $a'
denies 'TMPDIR=/opt/project; TMP=$(mktemp -d) && rm -rf "$TMP"'
denies 'TMPDIR=/opt/project; rm -rf "$TMPDIR/foo"'
denies 'TMPDIR=/opt/project; eval "rm -rf \$TMPDIR/sub"'
denies 'eval "TMPDIR=/opt/project"; rm -rf "$TMPDIR/sub"'
denies 'eval "TMPDIR=/opt/project"; TMP=$(mktemp -d) && rm -rf "$TMP"'
denies 'TMPDIR=""; rm -rf "${TMPDIR-/tmp}/sub"'
denies 'TMPDIR=""; rm -rf "${TMPDIR:-build}"'
denies 'TMPDIR=""; unset -f TMPDIR; rm -rf "${TMPDIR-/tmp}/sub"'
denies 'dir=/tmp/bar; unset dir; rm -rf "$dir"'
denies 'dir=/tmp/bar; read dir; rm -rf "$dir"'
denies 'dir=/tmp/bar; dir+=/../Users; rm -rf "$dir"'
denies 'TMP=$(mktemp -d) && builtin unset TMP && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && command unset TMP && rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && printf -v TMP /opt/project && rm -rf "$TMP"'
denies 'TMP=/tmp/a; TMP=/opt/project : ; rm -rf "$TMP"'
denies 'TMP=/tmp/a; source /tmp/x.sh; rm -rf "$TMP"'
denies 'TMP=$(mktemp -d) && eval "rm -rf \$TMP"'
denies 'env TMP=/tmp/a; rm -rf "$TMP"'

# ── 8d. Round 4 review fixes (DG-R01..DG-R12) ───────────────────────────────
# DG-R01: popd & wrapped cd/pushd cwd tracking
denies 'd=$(mktemp -d) && pushd "$d" && popd && rm -rf build'
denies 'd=/tmp; env cd "$d" && rm -rf build'
denies 'd=/tmp; command cd "$d" && rm -rf build'
denies 'd=/tmp; builtin cd "$d" && rm -rf build'
denies 'd=/tmp; sudo cd "$d" && rm -rf build'
denies 'd=$(mktemp -d) && pushd "$d" && pushd +1 && rm -rf build'
allows 'd=$(mktemp -d) && pushd "$d" && rm -rf build'
# DG-R02: nested bash -c / eval with caller-side expansions
denies 'd=build; bash -c "d=/tmp/x; rm -rf $d"'
denies 'd=build; eval "d=/tmp/x; rm -rf $d"'
allows "bash -c 'd=/tmp/x; rm -rf \"\$d\"'"
# DG-R03: conditional assignment after ) / && / || leaking past ;
denies 'd=build; (false) && d=/tmp/x; rm -rf "$d"'
denies 'd=build; (true) || d=/tmp/x; rm -rf "$d"'
denies '(false) && d=$(mktemp -d); rm -rf "$d"'
allows '(false) && TMP=$(mktemp -d) && rm -rf "$TMP"'
# DG-R04: compound-interior TMPDIR assignments cannot overwrite parent TMPDIR
denies 'TMPDIR=build; (TMPDIR=/tmp); d="$TMPDIR/cache"; rm -rf "$d"'
denies 'TMPDIR=build; if false; then :; TMPDIR=/tmp; fi; d="$TMPDIR/cache"; rm -rf "$d"'
denies 'TMPDIR=build; { TMPDIR=/tmp; }; d="$TMPDIR/cache"; rm -rf "$d"'
denies 'for TMPDIR in /opt/project; do :; done; rm -rf "$TMPDIR/sub"'
allows 'TMPDIR=build; if false; then :; fi; TMPDIR=/tmp; d="$TMPDIR/cache"; rm -rf "$d"'
# DG-R05: child shell subprocess inheriting invalid/local/unexported TMPDIR
denies "TMPDIR=build sh -c 'd=\"\$TMPDIR/cache\"; rm -rf \"\$d\"'"
denies "env TMPDIR=build sh -c 'd=\"\$TMPDIR/cache\"; rm -rf \"\$d\"'"
denies "unset TMPDIR; TMPDIR=/tmp; sh -c 'd=\"\$TMPDIR/cache\"; rm -rf \"\$d\"'"
allows "sh -c 'd=/tmp/cache; rm -rf \"\$d\"'"
allows "export TMPDIR=/tmp; sh -c 'd=\"\$TMPDIR/cache\"; rm -rf \"\$d\"'"
# DG-R06: nested expansion inside ${TMPDIR:-...} default
denies 'unset TMPDIR; part=..; d="${TMPDIR:-/tmp/$part}"; rm -rf "$d/cache"'
denies 'unset TMPDIR; d="${TMPDIR:-/tmp/../Users}"; rm -rf "$d/cache"'
# DG-R07: mutating parameter & arithmetic expansions in ordinary command args
denies 'd=$(mktemp -d); : "${d:=build}"; rm -rf "$d"'
denies 'd=/tmp/x; : "$((d=1))"; rm -rf "$d"'
denies 'd=/tmp/x; ((d=1)); rm -rf "$d"'
denies 'd=/tmp/x; : $[d=1]; rm -rf "$d"'
# DG-R09: function definitions disable subsequent variable inference
denies 'prepare() { d=build; }; d=/tmp/x; prepare; rm -rf "$d"'
denies 'prepare() { TMPDIR=/opt/project; }; prepare; TMP=$(mktemp -d) && rm -rf "$TMP"'
denies 'function prepare { d=build; }; d=/tmp/x; prepare; rm -rf "$d"'
# DG-R10: let and printf %n / dynamic format
denies 'd=/tmp/x; let d=12; rm -rf "$d"'
denies 'd=/tmp/x; printf "%s%n" x d; rm -rf "$d"'
denies 'd=/tmp/x; fmt="%s%n"; printf "$fmt" x d; rm -rf "$d"'
allows 'TMP=$(mktemp -d) && printf "%s\n" ok > "$TMP/a" && rm -rf "$TMP"'
# DG-R11: shell-maintained special variables excluded
denies '_=/tmp/ok; : build; rm -rf "$_"'
denies 'OLDPWD=/tmp/old; cd . && rm -rf "$OLDPWD/cache"'
denies '_=$(mktemp -d) && rm -rf "$_"'
# DG-R12: lexical provenance for assignment prefix NAME=
denies 'd=build; d\=/tmp/x; rm -rf "$d"'
denies "d=build; 'd'=/tmp/x; rm -rf \"\$d\""
denies 'd=build; "d"=/tmp/x; rm -rf "$d"'
allows 'd="/tmp/my dir"; rm -rf "$d"'
# DG-R14: unrelated non-deleting command preserves tracked vars
allows 'TMP=$(mktemp -d) && find "$UNKNOWN" -print && rm -rf "$TMP"'

# ── 8e. Round 5 review fixes (DG-R5-01..DG-R5-12) ───────────────────────────
# DG-R5-01: assignment-prefixed cd invalidates cwds
denies 'cd /tmp && CDPATH= cd "$OLDPWD" && rm -rf build'
allows 'cd /tmp && rm -rf build'
# DG-R5-02: pushd -n does not change cwd
denies 'd=/tmp; pushd -n "$d" && rm -rf build'
allows 'd=$(mktemp -d) && pushd -- "$d" && rm -rf build'
# DG-R5-03: || before cd can skip cd
(( count++ ))
[[ "$(env -u TMPDIR zsh -c 'jq -nc --arg c "$1" --arg d "$2" "{hook_event_name:\"PreToolUse\",tool_name:\"Bash\",tool_input:{command:\$c},cwd:\$d}" | python3 "$3" | jq -r .hookSpecificOutput.permissionDecision' _ 'TMPDIR=/tmp; true || cd "$TMPDIR" && rm -rf build' "$cwd" "$hook")" == deny ]] || fail "DG-R5-03: || before cd with unset TMPDIR must deny"
denies 'TMPDIR=/tmp; true || cd "$TMPDIR" && rm -rf build'
# DG-R5-04: loop entry must taint TMPDIR
denies 'TMPDIR=/tmp; for i in 1 2; do rm -rf "$TMPDIR/cache"; TMPDIR=work; done'
denies "export TMPDIR=/tmp; for i in 1 2; do sh -c 'rm -rf \"\$TMPDIR/cache\"'; TMPDIR=work; done"
denies 'TMPDIR=/tmp; while true; do rm -rf "$TMPDIR/cache"; TMPDIR=work; done'
# DG-R5-05: prefix assignments on eval
denies "TMPDIR=work eval 'd=\"\$TMPDIR/cache\"; rm -rf \"\$d\"'"
denies "IFS=/ eval 'd=/tmp/x; rm -rf \$d'"
allows "sh -c 'd=/tmp/x; rm -rf \"\$d\"'"
# DG-R5-06: persistent effects of eval on caller (functions & cwd)
denies "eval 'prepare() { d=build; }'; d=/tmp/x; prepare; rm -rf \"\$d\""
denies "d=\$(mktemp -d) && cd \"\$d\" && eval 'cd /work' && rm -rf build"
# DG-R5-07: quoted assignment arguments to export / mutating builtins
denies 'export TMPDIR=/tmp; export "TMPDIR=work"; d="$TMPDIR/cache"; rm -rf "$d"'
denies 'export "IFS=/"; TMP=$(mktemp -d) && rm -rf $TMP/sub'
# DG-R5-08: mutating expansions in redirection operands
denies 'd=/tmp/x; : <&"$((d=0))"; rm -rf "$d"'
denies 'd=$(mktemp -d); : > "${d:=build}"; rm -rf "$d"'
denies 'd=$(mktemp -d); > "${d:=build}"; rm -rf "$d"'
# DG-R5-12: zsh tied path parameters excluded
denies 'cdpath=/tmp/sample; CDPATH=build; rm -rf "$cdpath"'
denies 'path=/tmp/sample; PATH=build; rm -rf "$path"'

# ── 9. Codex and Grok payloads ───────────────────────────────────────────────
(( count++ )); [[ "$(decision codex Bash 'rm -rf ~/x')" == deny ]] || fail "codex payload must deny"
(( count++ )); [[ -z "$(decision codex Bash 'rm -rf /tmp/x')" ]] || fail "codex temp delete must allow"
(( count++ )); [[ "$(decision grok run_terminal_command 'rm -rf ~/x')" == deny ]] || fail "grok payload must deny"
(( count++ )); [[ "$(decision grok run_terminal_command 'git reset --hard')" == deny ]] || fail "grok git must deny"
(( count++ )); [[ -z "$(decision grok run_terminal_command 'rm -rf /tmp/x')" ]] || fail "grok temp delete must allow"
(( count++ )); [[ -z "$(decision claude Read 'rm -rf ~/x')" ]] || fail "non-shell tools must allow"
(( count++ )); out=$(jq -nc '{toolName:"run_terminal_command",toolInput:{command:"rm -rf build",cwd:"/tmp/w"},cwd:"/Users/you"}' | python3 "$hook")
[[ -z $out ]] || fail "grok toolInput.cwd must win over the session cwd"

# ── 10. reasons are English and name the fix for this system ─────────────────
# The rm reason on this machine, with PATH limited to a scratch bin dir so the result does not
# depend on which trash commands are installed. reason_with_bin <bin dir> <command>
py=$(python3 -c 'import sys; print(sys.executable)')
reason_with_bin() {
  jq -nc --arg c "$2" --arg d "$cwd" '{tool_name:"Bash",tool_input:{command:$c},cwd:$d}' \
    | PATH=$1 "$py" "$hook" | jq -r '.hookSpecificOutput.permissionDecisionReason'
}
# TMPDIR above is a fake path for the temp-dir rules, so the scratch dir goes under /tmp.
bins=$(mktemp -d /tmp/delete-guard-bins.XXXXXX) || fail "cannot create a scratch dir"
trap 'rm -rf -- "$bins"' EXIT
# DG-28: allows() must fail if hook exits nonzero with empty stdout
(( count++ ))
bad_hook="$bins/fail-empty-hook.py"
print 'import sys; sys.exit(1)' > "$bad_hook"
if ( hook="$bad_hook"; allows 'rm -rf /tmp/x' ) >/dev/null 2>&1; then
  fail "allows() must fail when hook exits nonzero with empty stdout"
fi
mkdir -p "$bins/none" "$bins/trash" "$bins/realdir" "$bins/parent"
ln -s "$cwd" "$bins/outlink"
ln -s "$cwd" "$bins/parent/outlink"
# DG-R08: directory traversal symlink checks for glob bases, trailing /, find -L, and mktemp -p
denies "d=\"$bins/outlink\"; rm -rf \"\$d\"/*"
denies "d=\"$bins/outlink\"; rm -rf \"\$d\"/"
denies "d=\"$bins/outlink\"; TMP=\$(mktemp -d -p \"\$d\") && rm -rf \"\$TMP\""
denies "d=\"$bins/outlink\"; TMP=\$(mktemp -d --tmpdir=\"\$d\") && rm -rf \"\$TMP\""
denies "TMPDIR=\"$bins/outlink\"; TMP=\$(mktemp -d) && rm -rf \"\$TMP\""
denies "d=\"$bins/outlink\"; find -L \"\$d\" -delete"
allows "d=\"$bins/outlink\"; rm -rf \"\$d\""
allows "d=\"$bins/realdir\"; rm -rf \"\$d\"/*"
# DG-R5-09: /. traversal & cd into outward symlink followed by ..
denies "d=\"$bins/outlink\"; find \"\$d/.\" -delete"
denies "d=\"$bins/outlink\"; cd \"\$d\" && rm -rf ../build"
# DG-R5-10: globs with path components after a wildcard
denies "d=\"$bins/parent\"; rm -rf \"\$d\"/*/build"
denies "d=\"$bins/parent\"; rm -rf \"\$d\"/*/"
allows "d=\"$bins/parent\"; rm -rf \"\$d\"/*"
# DG-R5-11: find -L / -follow recursive symlink following on deleting actions
denies "find -L \"$bins/parent\" -delete"
denies "find -L \"$bins/parent\" -exec rm -rf {} +"
denies "find \"$bins/parent\" -follow -delete"
allows "find \"$bins/parent\" -delete"
allows "find -H \"$bins/parent\" -delete"
allows "find -L \"$bins/parent\" -print"
for name in trash trash-put; do print '#!/bin/sh' > "$bins/trash/$name"; chmod +x "$bins/trash/$name"; done
(( count++ )); [[ "$(reason_with_bin "$bins/trash" 'rm -rf ~/x')" == *'Use `'*' <path>` instead: files in the trash can be recovered.'*'macOS and Linux, including WSL'*'github.com/Adonis0123/adonis-skills'* ]] || fail "rm reason must suggest a trash command when one is on PATH"
(( count++ )); [[ "$(reason_with_bin "$bins/none" 'rm -rf ~/x')" == *'No trash command was found on this machine: move the files to a temp directory with `mv <path> /tmp/`'*'macOS and Linux, including WSL'*'github.com/Adonis0123/adonis-skills'* ]] || fail "rm reason without a trash command must still give a <path> command"
(( count++ )); [[ "$(reason 'rm -rf ~/x')" == *'<path>`'* ]] || fail "rm reason must give a command with <path> on this machine"
(( count++ )); [[ "$(reason 'git reset --hard')" == *'git diff --'*'ask the user in Chinese to confirm'*'drop is denied too'* ]] || fail "git reason must suggest saving a patch and warn against stash drop"
(( count++ )); [[ "$(reason 'find ~ -delete')" == *trash* ]] || fail "find reason must suggest trash"
# hint <platform> <commands on PATH...> -> the alternative the reason gives on that system
hint() {
  local platform=$1; shift
  python3 - "$hook" "$platform" "$@" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("delete_guard", sys.argv[1])
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
found = set(sys.argv[3:])
print(mod.alternative(sys.argv[2], lambda name: "/bin/" + name if name in found else None))
PY
}
(( count++ )); [[ "$(hint darwin trash)" == 'Use `trash <path>` instead'* ]] || fail "macOS suggests trash"
(( count++ )); [[ "$(hint linux gio trash-put)" == 'Use `trash-put <path>` instead'* ]] || fail "Linux with both prefers trash-put"
(( count++ )); [[ "$(hint linux trash-put)" == 'Use `trash-put <path>` instead'* ]] || fail "Linux with trash-cli suggests trash-put"
(( count++ )); [[ "$(hint linux gio)" == 'Use `gio trash <path>` instead'* ]] || fail "Linux with only gio suggests gio trash"
(( count++ )); [[ "$(hint linux)" == 'No trash command was found on this machine'*'`mv <path> /tmp/`'*'ask the user in Chinese to delete them'* ]] || fail "Linux without a trash command says to move or ask"
(( count++ )); [[ "$(hint darwin)" == 'No trash command was found on this machine'* ]] || fail "macOS without trash says to move or ask"
(( count++ )); [[ "$(hint win32 trash gio)" == 'No trash command was found on this machine'*'PRs for other systems are welcome'* ]] || fail "other systems fall back and invite a PR"

# ── 10b. every reason opens with the hook's label, for all three hosts ───────
(( count++ )); [[ "$(reason 'rm -rf ~/x')" == '[delete-guard] This command recursively deletes'* ]] || fail "rm reason must open with the label"
(( count++ )); [[ "$(reason 'git reset --hard')" == '[delete-guard] `git reset --hard`'* ]] || fail "git reason must open with the label"
(( count++ )); [[ "$(reason 'find ~ -delete')" == '[delete-guard] This `find` deletes'* ]] || fail "find reason must open with the label"
(( count++ )); [[ "$(reason_as codex Bash 'rm -rf ~/x')" == '[delete-guard] '* ]] || fail "codex reason must open with the label"
(( count++ )); [[ "$(reason_as grok run_terminal_command 'rm -rf ~/x')" == '[delete-guard] '* ]] || fail "grok rm reason must open with the label"
(( count++ )); [[ "$(reason_as grok run_terminal_command 'git reset --hard')" == '[delete-guard] '* ]] || fail "grok git reason must open with the label"
(( count++ )); [[ "$(reason_as grok run_terminal_command 'find ~ -delete')" == '[delete-guard] '* ]] || fail "grok find reason must open with the label"

# ── 11. bad input, oversized input and the off switch allow (fail-open) ──────
for bad in '' 'not json' '[]' '{"tool_name":"Bash"}' '{"tool_name":"Bash","tool_input":{"command":42}}' \
           '{"tool_name":"Bash","tool_input":"rm -rf ~"}'; do
  (( count++ )); out=$(print -rn -- "$bad" | python3 "$hook"); [[ $? == 0 && -z $out ]] || fail "bad input must allow: $bad"
done
(( count++ )); out=$(jq -nc '{tool_name:"Bash",tool_input:{command:"rm -rf ~/x"}}' | DELETE_GUARD=0 python3 "$hook")
[[ -z $out ]] || fail "DELETE_GUARD=0 disables"

# ── 12. direct exception-transparent deny_reason() checks + DG-R13 scaling ───
python3 - "$hook" "${#positive_cmds[@]}" "${positive_cmds[@]}" "${positive_cwds[@]}" <<'PY' || fail "direct deny_reason / perf check failed"
import importlib.util, os, sys, time
hook_path = sys.argv[1]
n = int(sys.argv[2])
cmds = sys.argv[3:3 + n]
cwds = sys.argv[3 + n:3 + 2 * n]
assert len(cmds) == n and len(cwds) == n, f"fixture count mismatch: {n} vs {len(cmds)}/{len(cwds)}"
spec = importlib.util.spec_from_file_location("delete_guard", hook_path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
for cmd, d in zip(cmds, cwds):
    res = mod.deny_reason(cmd, d or None)
    if res is not None:
        sys.stderr.write(f"FAIL direct deny_reason unexpectedly denied {cmd!r} (cwd={d!r}): {res}\n")
        sys.exit(1)

orig_realpath = os.path.realpath
def measure(cmd, proj_cwd="/opt/project/delete-guard-test-project"):
    calls = 0
    def counted(p):
        nonlocal calls
        calls += 1
        return orig_realpath(p)
    mod.os.path.realpath = counted
    try:
        t0 = time.monotonic()
        res = mod.deny_reason(cmd, proj_cwd)
        elapsed = time.monotonic() - t0
    finally:
        mod.os.path.realpath = orig_realpath
    return res, elapsed, calls

# Warm root cache once before counting per-command realpath calls
mod._root_info()

# DG-45: 7,500 simple linear assignments must complete well under 1.0s with 0 extra realpath calls
big = "; ".join(f"v{i}=/tmp/d{i}" for i in range(7500)) + '; rm -rf "$v7499"'
res, elapsed, calls = measure(big)
if res is not None or elapsed >= 1.0 or calls != 0:
    sys.stderr.write(f"FAIL 7500-assign perf: res={res!r} elapsed={elapsed:.3f}s calls={calls}\n")
    sys.exit(1)

# DG-R13: growing path chains (100/200/400x d=$d/x) must stay O(1) bounded in realpath calls and fail closed
for reps in (100, 200, 400):
    chain = "d=/tmp/x; " + "; ".join("d=$d/x" for _ in range(reps)) + '; rm -rf "$d"'
    res, elapsed, calls = measure(chain)
    if res is None or elapsed >= 1.0 or calls > mod.MAX_REALPATH_CALLS:
        sys.stderr.write(f"FAIL chain-{reps}: res={res!r} elapsed={elapsed:.3f}s calls={calls}\n")
        sys.exit(1)

# DG-R13: 7,500 aliases sharing a 450-component base must stay bounded (< 1.0s) and fail closed
deep_base = "/tmp" + "/a" * 450
aliases = f"b={deep_base}; " + "; ".join(f"a{i}=$b" for i in range(7500)) + '; rm -rf "$a7499"'
res, elapsed, calls = measure(aliases)
if res is None or elapsed >= 1.0 or calls > mod.MAX_REALPATH_CALLS:
    sys.stderr.write(f"FAIL 7500-deep-aliases: res={res!r} elapsed={elapsed:.3f}s calls={calls}\n")
    sys.exit(1)

# DG-R5-13: literal placeholder path must go through normal root/symlink checks while inferred mktemp passes
synth = mod.MKTEMP_SYNTH
def mocked_realpath(p):
    if p == synth or p == "/private" + synth:
        return "/work/outside"
    return orig_realpath(p)
mod.os.path.realpath = mocked_realpath
try:
    if mod.deny_reason(f"rm -rf {synth}/cache", "/work") is None:
        sys.stderr.write("FAIL DG-R5-13: literal placeholder outward symlink child must deny\n")
        sys.exit(1)
    if mod.deny_reason('TMP=$(mktemp -d) && rm -rf "$TMP/cache"', "/work") is not None:
        sys.stderr.write("FAIL DG-R5-13: inferred mktemp cleanup must still allow\n")
        sys.exit(1)
finally:
    mod.os.path.realpath = orig_realpath

old_td = os.environ.get("TMPDIR")
os.environ["TMPDIR"] = synth
mod._ROOT_CACHE = (None, None, None)
try:
    if mod.deny_reason('rm -rf "$TMPDIR"', "/work") is None:
        sys.stderr.write("FAIL DG-R5-13: TMPDIR equal to literal placeholder must deny deleting root\n")
        sys.exit(1)
finally:
    if old_td is None:
        os.environ.pop("TMPDIR", None)
    else:
        os.environ["TMPDIR"] = old_td
    mod._ROOT_CACHE = (None, None, None)
PY
(( count += ${#positive_cmds[@]} + 8 ))

print -- "PASS: delete-guard ($count checks)"
