#!/usr/bin/env bash
# Print the cross-invocation ledger path for the current repository and a
# content digest of the given scope.
#
#   scope-state.sh <path>...      -> JSON {ledger, repoKey, digest, fileCount}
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

# Accept the scope as users write it ("packages/core/**"): a quoted trailing
# glob means the whole directory, same as git's own pathspec for "packages/core".
args=()
for p in "$@"; do
  p=${p%/\*\*}; p=${p%/\*}
  args+=("${p:-.}")
done
set -- "${args[@]}"

root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "scope-state.sh: not inside a git repository (fix: cd into the repo first)" >&2
  exit 2
}

# List from the caller's cwd so relative scope paths keep their meaning, but
# record repo-root paths (--full-name) so the digest is the same from any cwd.
list=$(git ls-files -z --full-name --cached --others --exclude-standard -- "$@" | tr '\0' '\n' | LC_ALL=C sort -u)
cd "$root"

# Repo key is shared by every worktree of the same repository: prefer the
# origin URL, fall back to the directory that holds the common .git dir.
origin=$(git remote get-url origin 2>/dev/null || true)
if [ -n "$origin" ]; then
  key=$(printf '%s' "$origin" | sed -E 's#^[a-z]+://##; s#^[^@]*@##; s#/+$##; s#\.git$##; s#[:/]+#-#g')
else
  common=$(git rev-parse --path-format=absolute --git-common-dir)
  # Path hash keeps two origin-less repos with the same folder name apart.
  key="$(basename "$(dirname "$common")")-$(printf '%s' "$common" | git hash-object --stdin | cut -c1-8)"
fi
key=$(printf '%s' "$key" | tr -c 'A-Za-z0-9._-' '-' | sed -E 's/-+/-/g; s/^-|-$//g')

state_dir="${AGENT_STATE_DIR:-$HOME/.local/state}/architecture-hardening-loop/ledgers"
ledger="$state_dir/$key.md"

count=0
digest_input=""
if [ -n "$list" ]; then
  while IFS= read -r f; do
    [ -f "$f" ] || continue  # deleted in the worktree
    digest_input+="$f $(git hash-object -- "$f")"$'\n'
    count=$((count + 1))
  done <<< "$list"
fi
digest=$(printf '%s' "$digest_input" | git hash-object --stdin)

printf '{"ledger":"%s","repoKey":"%s","digest":"%s","fileCount":%d}\n' "$ledger" "$key" "$digest" "$count"
