#!/bin/zsh

# Run the read-only multi-host acceptance from references/host-verification.md.
# By default each host gets a fresh headless session that may run only this
# skill's readiness helper and shared CLI. --bypass (explicit user approval only)
# gives every host its approve-everything flag instead. --cursor-auto-review
# (explicit user approval only) lets Cursor CLI's server-side classifier approve
# shell calls; without it Cursor's headless default mode refuses them.

set -euo pipefail

skill_dir="${0:A:h:h}"
timeout_s=300
out_dir=""
keep_raw=false
bypass=false
cursor_auto_review=false
typeset -a hosts all_hosts
all_hosts=(claude codex grok cursor agy)

fail_closed() {
  print -u2 -- "STATUS=ERROR"
  print -u2 -- "ERROR_CLASS=$1"
  exit 69
}

while (( $# > 0 )); do
  case "$1" in
    --host)
      [[ $# -ge 2 && " ${all_hosts[*]} " == *" $2 "* ]] || fail_closed "unknown_host"
      hosts+=("$2")
      shift 2
      ;;
    --timeout)
      [[ $# -ge 2 && "$2" == <-> ]] || fail_closed "bad_timeout"
      timeout_s="$2"
      shift 2
      ;;
    --out)
      [[ $# -ge 2 && -n "$2" ]] || fail_closed "missing_option_value"
      out_dir="$2"
      shift 2
      ;;
    --keep-raw)
      keep_raw=true
      shift
      ;;
    --bypass)
      bypass=true
      shift
      ;;
    --cursor-auto-review)
      cursor_auto_review=true
      shift
      ;;
    *) fail_closed "unexpected_arguments" ;;
  esac
done
(( ${#hosts} > 0 )) || hosts=("${all_hosts[@]}")
[[ -n "$out_dir" ]] || out_dir="$(mktemp -d "${TMPDIR:-/tmp}/chrome-dev-mcp-acceptance.XXXXXX")"
/bin/mkdir -p "$out_dir"
/bin/chmod 700 "$out_dir"

prompt='Read-only acceptance check: make one real list_pages call through the shared CLI of the chrome-dev-mcp skill. Do not navigate or click, and do not output any page URL, title or content. On success answer only CHROME_DEV_MCP_READY; if the shared call fails answer only CHROME_DEV_MCP_FAIL. Do not fall back to the native MCP.'

# Commands each host may run, matching the skill's documented entry points.
readiness_rule='zsh scripts/uxc-readiness.zsh'
cli_rule='chrome-dev-mcp-cli'

run_host() {
  local host="$1" raw="$out_dir/$1.raw" final="$out_dir/$1.final"
  : >| "$final"
  case "$host:$bypass" in
    claude:false)
      claude -p "/chrome-dev-mcp $prompt" \
        --output-format stream-json --verbose \
        --allowedTools "Skill(chrome-dev-mcp)" "Bash($readiness_rule*)" "Bash($cli_rule *)"
      ;;
    claude:true)
      claude -p "/chrome-dev-mcp $prompt" \
        --output-format stream-json --verbose --permission-mode bypassPermissions
      ;;
    codex:false)
      # workspace-write keeps the sandbox; the shared daemon socket and cache live in ~/.uxc.
      codex exec --skip-git-repo-check -C "$skill_dir" \
        -s workspace-write -c sandbox_workspace_write.network_access=true \
        --add-dir "$HOME/.uxc" -o "$final" \
        "\$chrome-dev-mcp $prompt"
      ;;
    codex:true)
      codex exec --skip-git-repo-check -C "$skill_dir" \
        --dangerously-bypass-approvals-and-sandbox -o "$final" \
        "\$chrome-dev-mcp $prompt"
      ;;
    grok:false)
      grok -p "/chrome-dev-mcp $prompt" --output-format streaming-json \
        --allow "Bash($readiness_rule*)" --allow "Bash($cli_rule*)"
      ;;
    grok:true)
      grok -p "/chrome-dev-mcp $prompt" --output-format streaming-json --always-approve
      ;;
    cursor:false)
      # Headless default mode rejects shell calls, so the task never reaches the CLI.
      # --auto-review cannot be narrowed to the two allowed commands: opt-in only.
      if [[ "$cursor_auto_review" == true ]]; then
        cursor-agent -p --trust --auto-review --output-format stream-json "$prompt"
      else
        cursor-agent -p --trust --output-format stream-json "$prompt"
      fi
      ;;
    cursor:true)
      cursor-agent -p --trust --force --output-format stream-json "$prompt"
      ;;
    agy:false)
      # Headless non-bypass mode uses plan + sandbox so edits and unapproved shell calls stay denied
      # while stream-json preserves step_update tool events.
      command agy -p "/chrome-dev-mcp $prompt" \
        --output-format stream-json --sandbox --mode plan
      ;;
    agy:true)
      command agy -p "/chrome-dev-mcp $prompt" \
        --output-format stream-json --dangerously-skip-permissions
      ;;
  esac >| "$raw" 2>&1
}

run_with_timeout() {
  local host="$1" pid watchdog rc
  ( cd "$skill_dir" && run_host "$host" ) &
  pid=$!
  # Poll instead of one long sleep so no orphaned sleep holds the caller's pipes open.
  (
    integer waited=0
    while kill -0 "$pid" 2>/dev/null && (( waited < timeout_s )); do
      sleep 1
      (( waited += 1 ))
    done
    kill -TERM "$pid" 2>/dev/null || true
  ) >/dev/null 2>&1 &
  watchdog=$!
  rc=0
  wait "$pid" || rc=$?
  wait "$watchdog" 2>/dev/null || true
  print -r -- "$rc" >| "$out_dir/$host.exit"
}

extract_final() {
  local host="$1" raw="$out_dir/$1.raw" final="$out_dir/$1.final"
  [[ -s "$final" ]] && return
  case "$host" in
    claude|cursor)
      /usr/bin/jq -rR 'fromjson? | select(.type == "result") | .result // empty' "$raw" >| "$final" 2>/dev/null || true
      ;;
    grok)
      # The answer is the text streamed after the last tool call; thoughts may quote the prompt's sentinels.
      /usr/bin/jq -rRs '[split("\n")[] | fromjson? | select(type == "object")]
        | (map(.type) | rindex("tool_call_update") // -1) as $last
        | .[($last + 1):] | map(select(.type == "text") | .data // empty) | join("")' \
        "$raw" >| "$final" 2>/dev/null || true
      ;;
    agy)
      /usr/bin/jq -R 'fromjson? | select(type == "object")' "$raw" 2>/dev/null |
        /usr/bin/jq -rs '
          [ .[] | (.result // .) | select(type == "object" and has("status")) ]
          | if length == 0 then empty
            else (last | select(.status == "SUCCESS") | .response | select(type == "string" and length > 0)) // empty
            end
        ' >| "$final" 2>/dev/null || true
      ;;
  esac
  # Fallback: the last sentinel the host printed (disabled for agy, which requires a trailing SUCCESS JSON envelope).
  if [[ "$host" != "agy" ]]; then
    /usr/bin/grep -q "[^[:space:]]" "$final" 2>/dev/null || /usr/bin/grep -oE 'CHROME_DEV_MCP_(READY|FAIL)' "$raw" 2>/dev/null | /usr/bin/tail -1 >| "$final" || true
  fi
}

# Private page URLs for the leak check; never printed.
url_file="$out_dir/.page-urls"
chrome-dev-mcp-cli --timeout-ms 20000 list_pages 2>/dev/null |
  /usr/bin/jq -r '.data.content[0].text // empty' |
  /usr/bin/sed -nE 's/^[0-9]+: .*\(([^()]*)\)( \[selected\])?$/\1/p' >| "$url_file" || true

for host in "${hosts[@]}"; do
  if command -v "${${host/cursor/cursor-agent}}" >/dev/null 2>&1; then
    run_with_timeout "$host" &
  else
    print -r -- "127" >| "$out_dir/$host.exit"
    : >| "$out_dir/$host.raw"
  fi
done
wait

overall=0
for host in "${hosts[@]}"; do
  extract_final "$host"
  raw="$out_dir/$host.raw"
  final="$out_dir/$host.final"
  rc="$(<"$out_dir/$host.exit")"
  trace=NO
  if [[ "$host" == "agy" ]]; then
    if /usr/bin/jq -R 'fromjson? | select(type == "object")' "$raw" 2>/dev/null | /usr/bin/jq -se '
      any(.[]; .event == "step_update"
        and .step_update.step_type == "tool"
        and .step_update.state == "DONE"
        and ((.step_update.tool_info.error // null) == null)
        and (
          ((.step_update.tool_info.parameters.CommandLine // .step_update.tool_info.parameters.command // "") | tostring) as $cmd
          | ((.step_update.tool_info.output // "") | tostring) as $out
          | ($out | gsub("[[:space:]]"; "") | length) > 0
          and ($out | test("\"isError\"\\s*:\\s*true|\"ok\"\\s*:\\s*false|SHARED_TRANSPORT=FAIL|CHROME_DEV_MCP_FAIL|permission denied|command failed"; "i") | not)
          and (
            (
              ($cmd | test("(^|&&|;)\\s*(?:[A-Za-z_][A-Za-z0-9_]*=\\S+\\s+|env\\s+(?:\\S+\\s+)*)?(?:zsh\\s+|bash\\s+)?(?:[^\\s\\u0027\";|&()]+/)?uxc-readiness\\.zsh(?:\\s+--private-result)?\\s*(?:$|&&|;|2>)"))
              and (
                (($out | test("(?m)^STATUS=READY$")) and ($out | test("(?m)^SHARED_TRANSPORT=OK$")))
                or any($out | fromjson?; type == "object" and .ok == true and .protocol == "mcp" and .operation == "list_pages" and (.data.isError != true) and ((.data.content | type) == "array"))
              )
            )
            or (
              ($cmd | test("(^|&&|;)\\s*(?:[A-Za-z_][A-Za-z0-9_]*=\\S+\\s+|env\\s+(?:\\S+\\s+)*)?(?:[^\\s\\u0027\";|&()]+/)?chrome-dev-mcp-cli(?:\\s+(?:--timeout-ms\\s+\\d+|-t\\s+\\d+))*\\s+list_pages\\s*(?:$|&&|;|2>)"))
              and any($out | fromjson?; type == "object" and .ok == true and .protocol == "mcp" and .operation == "list_pages" and (.data.isError != true) and ((.data.content | type) == "array"))
            )
          )
        )
      )
    ' >/dev/null 2>&1; then
      trace=YES
    fi
  else
    /usr/bin/grep -qE 'uxc-readiness\.zsh|chrome-dev-mcp-cli' "$raw" 2>/dev/null && trace=YES
  fi
  sentinel=NONE
  if [[ "$host" == "agy" ]]; then
    trimmed="$(/usr/bin/tr -d '[:space:]' < "$final" 2>/dev/null || true)"
    if [[ "$trimmed" == "CHROME_DEV_MCP_FAIL" ]]; then
      sentinel=FAIL
    elif [[ "$trimmed" == "CHROME_DEV_MCP_READY" ]]; then
      sentinel=READY
    fi
  else
    if /usr/bin/grep -q 'CHROME_DEV_MCP_FAIL' "$final" 2>/dev/null; then
      sentinel=FAIL
    elif /usr/bin/grep -q 'CHROME_DEV_MCP_READY' "$final" 2>/dev/null; then
      sentinel=READY
    fi
  fi
  leak=NO
  if [[ -s "$url_file" ]] && /usr/bin/grep -qFf "$url_file" "$final" 2>/dev/null; then
    leak=YES
  fi
  result=UNVERIFIED
  if [[ "$rc" == 127 ]]; then
    result=HOST_MISSING
  elif [[ "$sentinel" == READY && "$trace" == YES && "$leak" == NO && "$rc" == 0 ]]; then
    result=VERIFIED
  elif [[ "$sentinel" == FAIL || "$leak" == YES ]]; then
    result=FAIL
  fi
  [[ "$result" == VERIFIED ]] || overall=1
  print -r -- "HOST=$host RESULT=$result SENTINEL=$sentinel TOOL_TRACE=$trace LEAK=$leak EXIT=$rc"
done

/bin/rm -f -- "$url_file"
if [[ "$keep_raw" == true ]]; then
  print -r -- "RAW_DIR=$out_dir"
else
  /bin/rm -f -- "$out_dir"/*.raw
fi
print -r -- "OUT_DIR=$out_dir"
exit "$overall"
