#!/bin/bash
# Print the facts tidy-repo decides on, for the git repo containing the current directory.
# Read-only apart from `git fetch --prune` and `git worktree prune`.
#
# Output, one line per item, '|'-separated:
#   REPO|<main clone path>|<default ref>|<main clone branch>|<main clone dirty count>
#   WORKTREE|<path>|<branch>|<dirty count>|<unpushed count or no-upstream>
#   BRANCH|<name>|<upstream or ->|<on origin: same|differs|gone|none>|<unmerged patches vs default>|<last commit date>|<days idle>|<PR: state #n or none>|<subject of tip>
#   STRAY|<path>   a non-worktree entry in a worktree parent folder
set -euo pipefail

command -v gh >/dev/null || { echo "gh not on PATH: source ~/.zprofile or add /opt/homebrew/bin" >&2; exit 1; }
main="$(git rev-parse --path-format=absolute --git-common-dir)"; main="${main%/.git}"
cd "$main"
git fetch --prune --quiet
git worktree prune

default="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD || true)"
if [[ -z "$default" ]]; then
  for c in origin/main origin/master; do git show-ref --verify --quiet "refs/remotes/$c" && { default="$c"; break; }; done
fi
[[ -n "$default" ]] || { echo "no default branch found on origin" >&2; exit 1; }
echo "REPO|$main|$default|$(git branch --show-current)|$(git status --porcelain | wc -l | tr -d ' ')"

# PR state by head branch name, most recent PR per name. Empty map when not on GitHub.
prs="$(gh pr list --state all --author @me --limit 300 --json headRefName,state,number,updatedAt \
  --jq 'group_by(.headRefName)[] | max_by(.updatedAt) | "\(.headRefName)\t\(.state) #\(.number)"' 2>/dev/null || true)"

parents=()
while IFS='|' read -r path branch; do
  [[ "$path" == "$main" ]] && continue
  dirty="$(git -C "$path" status --porcelain | wc -l | tr -d ' ')"
  unpushed="$(git -C "$path" rev-list --count '@{u}..HEAD' 2>/dev/null || echo no-upstream)"
  echo "WORKTREE|$path|$branch|$dirty|$unpushed"
  parents+=("$(dirname "$path")")
done < <(git worktree list --porcelain | awk '/^worktree /{p=substr($0,10)} /^branch /{sub("refs/heads/","",$2); print p"|"$2} /^detached/{print p"|(detached)"}')

now="$(date +%s)"
while IFS='|' read -r b up sha epoch subject; do
  remote="none"
  if rsha="$(git rev-parse --verify --quiet "refs/remotes/origin/$b")"; then
    [[ "$rsha" == "$sha" ]] && remote=same || remote=differs
  elif [[ -n "$up" ]] && ! git rev-parse --verify --quiet "$up" >/dev/null; then
    remote=gone
  fi
  unmerged="$(git cherry "$default" "$b" | grep -c '^+' || true)"
  pr="$(printf '%s\n' "$prs" | awk -F'\t' -v b="$b" '$1==b{print $2}')"
  echo "BRANCH|$b|${up:--}|$remote|$unmerged|$(date -r "$epoch" +%F)|$(( (now-epoch)/86400 ))|${pr:-none}|$subject"
done < <(git for-each-ref --format='%(refname:short)|%(upstream:short)|%(objectname)|%(committerdate:unix)|%(subject)' refs/heads)

for p in $(printf '%s\n' "${parents[@]+"${parents[@]}"}" | sort -u); do
  for e in "$p"/*; do
    git worktree list --porcelain | grep -qxF "worktree $e" || echo "STRAY|$e"
  done
done
