#!/usr/bin/env bash
# Print the cross-invocation ledger path for the current repository and a
# content digest of the given scope.
#
#   scope-state.sh <path>... -> JSON {ledger, repoKey, digest, fileCount, originId?, legacyLedger?}
#
# The digest hashes path + blob id of every tracked or untracked (not ignored)
# file under the scope, so it is independent of HEAD, branch and worktree:
# two worktrees with identical scope contents get the same digest. This is why
# it is used instead of `review-loop evidence`, whose digest is a diff against
# baseSha and changes whenever HEAD moves.
set -euo pipefail

if [ "$#" -eq 0 ]; then
  echo "usage: scope-state.sh <path>... (fix: pass the frozen scope paths, e.g. packages/core)" >&2
  exit 2
fi

# A frozen path like pages/[id]/index.ts must not select pages/i/index.ts.
# Leave actual patterns (including src/*/**) for Git to resolve.
args=()
for p in "$@"; do
  if [[ -z "$p" || "$p" == '/*' || "$p" == '/**' ]]; then
    echo "scope-state.sh: empty scope path (fix: pass an explicit path)" >&2
    exit 2
  fi
  if [[ ( "$p" == */\* || "$p" == */\*\* ) && ! -L "$p" && ! -e "$p" && -d "${p%/*}" ]]; then
    p=${p%/*}
  fi
  case "${GIT_LITERAL_PATHSPECS:-0}" in
    0|[Ff][Aa][Ll][Ss][Ee]|[Nn][Oo]|[Oo][Ff][Ff])
      if [[ -L "$p" || -e "$p" ]]; then p=":(literal)$p"; fi ;;
  esac
  args+=("$p")
done
set -- "${args[@]}"

root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "scope-state.sh: not inside a git repository (fix: cd into the repo first)" >&2
  exit 2
}

cwd=$PWD
cd "$root"

# Repo key is shared by every worktree of the same repository: prefer the
# origin URL, fall back to the directory that holds the common .git dir.
origin=$(git remote get-url origin 2>/dev/null || true)
origin_id=
if [ -n "$origin" ]; then
  # Derive the legacy filename from the raw value, before normalizing identity.
  key=$(printf '%s' "$origin" | sed -E 's#^[a-z]+://##; s#^[^@]*@##; s#/+$##; s#\.git$##; s#[:/]+#-#g')

  # Local names can contain @, :, ?, # and a literal .git suffix. Keep
  # relative paths distinct from remote host/path pairs with the same text.
  if [[ "$origin" == file:///* || ! "$origin" =~ ^[^/:]+: ]]; then
    identity=$(printf '%s' "${origin#file://}" | sed -E 's|/+|/|g; s|(.+)/$|\1|')
    if [[ "$identity" != /* ]]; then identity="./$identity"; fi
  else
    # Only git@host:path is the conventional alias for https://host/path.
    # Other relative scp paths depend on the user's home directory.
    identity=$origin
    if [[ ! "$origin" =~ ^[A-Za-z][A-Za-z0-9+.-]*:// &&
          "$origin" =~ ^([^/@:]+@)?(\[[^]]+\]|[^/:]+):(.*)$ ]]; then
      user=${BASH_REMATCH[1]}
      host=${BASH_REMATCH[2]}
      path=${BASH_REMATCH[3]}
      if [[ "$path" == /* ]]; then
        identity="ssh://$user$host$path"
      elif [[ "$user" == git@ ]]; then
        identity="https://$host/$path"
      fi
    fi
    identity=$(printf '%s' "$identity" | sed -E '
      /[?#]/!s|/+$||
      /^(https?|git):\/\// {
        s#^[a-z]+://##
        s|^[^/?#]*@||
        /[?#]/!s|\.git$||
      }
      s#^(git\+ssh|ssh\+git)://#ssh://#')
  fi
  origin_id=$(printf '%s' "$identity" | git hash-object --stdin)
else
  common=$(git rev-parse --path-format=absolute --git-common-dir)
  # Path hash keeps two origin-less repos with the same folder name apart.
  key="$(basename "$(dirname "$common")")-$(printf '%s' "$common" | git hash-object --stdin | cut -c1-8)"
fi
key=$(printf '%s' "$key" | tr -c 'A-Za-z0-9._-' '-' | sed -E 's/-+/-/g; s/^-|-$//g')

state_dir="${AGENT_STATE_DIR:-$HOME/.local/state}/architecture-hardening-loop/ledgers"
legacy_key=$key
# The old spelling is authoritative until a recorded origin proves a collision.
# A literal origin-<hash> path can also claim the first fallback.
attempt=0
while [[ -n "$origin_id" && -f "$state_dir/$key.md" ]] &&
  owner=$(LC_ALL=C grep -Em1 '^ORIGIN \| ([0-9a-f]{40}|[0-9a-f]{64})$' "$state_dir/$key.md") &&
  [[ "$owner" != "ORIGIN | $origin_id" ]]; do
  key="origin-$origin_id"
  if (( attempt > 0 )); then key+="-$attempt"; fi
  attempt=$((attempt + 1))
done

# Preserve the existing "path blob-id" rows for ordinary files. A leading
# slash cannot occur in Git's root-relative output, so reserve it for tagged
# rows whose paths need quoting or whose type would otherwise be ambiguous.
hash_batch() {
  local ids id path i=0 IFS=$'\n'
  [ "${#batch[@]}" -gt 0 ] || return 0
  ids=$(git hash-object -- "${batch[@]}") || return 1
  for id in $ids; do
    path=${batch[$i]}
    if [[ "$path" == *$'\n'* ]]; then
      printf '/file %q %s\n' "$path" "$id"
    else
      printf '%s %s\n' "$path" "$id"
    fi
    i=$((i + 1))
  done
  if (( i != ${#batch[@]} )); then
    echo "scope-state.sh: incomplete Git digest list (fix: check files and retry)" >&2
    return 1
  fi
  batch=()
  bytes=0
}

scope_rows() {
  local f parent id bytes=0
  local -a batch=()
  while IFS= read -r -d '' f; do
    # The index can still list children after a directory became a link.
    parent=$f
    while [[ "$parent" == */* ]]; do
      parent=${parent%/*}
      if [ -L "$parent" ]; then continue 2; fi
    done
    if [ -L "$f" ]; then
      hash_batch || return 1
      id=$(readlink -n "./$f" | git hash-object --stdin) || return 1
      printf '/link %q %s\n' "$f" "$id"
    elif [ -f "$f" ]; then
      batch+=("$f")
      bytes=$((bytes + ${#f} + 1))
      if (( bytes >= 65536 || ${#batch[@]} >= 512 )); then
        hash_batch || return 1
      fi
    fi
  done
  hash_batch
}

# Resolve selectors relative to the caller, hash from the root, and retain
# NUL delimiters until each complete path is in a Bash array.
rows=$(git -C "$cwd" ls-files -z --full-name --cached --others --exclude-standard -- "$@" |
  LC_ALL=C sort -zu | LC_ALL=C scope_rows)
case "$rows" in
  '') count=0 ;;
  *$'\n'*) rows+=$'\n'; count=$(printf '%s' "$rows" | wc -l) ;;
  *) rows+=$'\n'; count=1 ;;
esac
digest=$(printf '%s' "$rows" | git hash-object --stdin)

state_dir=${state_dir//\\/\\\\}
state_dir=${state_dir//\"/\\\"}
while [[ "$state_dir" =~ [[:cntrl:]] ]]; do
  char=${BASH_REMATCH[0]}
  printf -v escape '\\u%04x' "'$char"
  state_dir=${state_dir//"$char"/$escape}
done
extra=
if [[ -n "$origin_id" ]]; then extra=",\"originId\":\"$origin_id\""; fi
if [[ "$key" != "$legacy_key" ]]; then extra+=",\"legacyLedger\":\"$state_dir/$legacy_key.md\""; fi
printf '{"ledger":"%s/%s.md","repoKey":"%s","digest":"%s","fileCount":%d%s}\n' "$state_dir" "$key" "$key" "$digest" "$count" "$extra"
