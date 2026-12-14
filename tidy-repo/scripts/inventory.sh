#!/bin/bash
# Print the facts tidy-repo decides on, for the git repo containing the current directory.
# Read-only apart from `git fetch --prune`, `git worktree prune` and fetching PR heads.
#
# Output, one line per item, '|'-separated:
#   REPO|<main clone path>|<default ref>|<main clone branch>|<main clone dirty count>
#   WORKTREE|<path>|<branch>|<dirty count>|<deletions only: yes|no>|<in use: pid list or ->|<unpushed count or no-upstream>
#   BRANCH|<name>|<upstream or ->|<on origin: same|differs|gone|none>|<unmerged patches vs default>|<content merged: yes|no>|<last commit date>|<days idle>|<PR: state #n or none>|<commits beyond PR head: count, unknown or ->|<git-spice base or ->|<subject of tip>
#   FOREIGN|<path>|<git dir it belongs to>|<git dir: exists|missing>   a worktree that isn't one of this
#     clone's: another clone's, or an orphan whose metadata was pruned (missing)
#   STRAY|<path>   a non-git entry in a worktree parent folder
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

# Working directories of every running process, to spot worktrees a session is still in.
cwds="$(lsof -a -d cwd -F pn 2>/dev/null | awk '/^p/{p=substr($0,2)} /^n/{print p"\t"substr($0,2)}' || true)"

parents=()
while IFS='|' read -r path branch; do
  [[ "$path" == "$main" ]] && continue
  status="$(git -C "$path" status --porcelain)"
  dirty="$(printf '%s' "$status" | grep -c . || true)"
  # A half-deleted checkout: every change is a tracked file deleted, nothing modified or new.
  deletions_only=no
  [[ "$dirty" -gt 0 ]] && ! printf '%s\n' "$status" | grep -qv '^ D ' && deletions_only=yes
  in_use="$(printf '%s\n' "$cwds" | awk -F'\t' -v p="$path" '$2==p || index($2, p"/")==1 {print $1}' | sort -u | paste -sd, -)"
  unpushed="$(git -C "$path" rev-list --count '@{u}..HEAD' 2>/dev/null || echo no-upstream)"
  echo "WORKTREE|$path|$branch|$dirty|$deletions_only|${in_use:--}|$unpushed"
  parents+=("$(dirname "$path")")
done < <(git worktree list --porcelain | awk '/^worktree /{p=substr($0,10)} /^branch /{sub("refs/heads/","",$2); print p"|"$2} /^detached/{print p"|(detached)"}')

# git-spice base of each tracked branch, when the repo uses git-spice.
spice_base() {
  git show-ref --verify --quiet refs/spice/data || return 0
  git show "refs/spice/data:branches/$1" 2>/dev/null | sed -n '/"base"/,/}/s/.*"name": *"\([^"]*\)".*/\1/p' | head -1
}

now="$(date +%s)"
while IFS='|' read -r b up sha epoch subject; do
  remote="none"
  if rsha="$(git rev-parse --verify --quiet "refs/remotes/origin/$b")"; then
    [[ "$rsha" == "$sha" ]] && remote=same || remote=differs
  elif [[ -n "$up" ]] && ! git rev-parse --verify --quiet "$up" >/dev/null; then
    remote=gone
  fi
  unmerged="$(git cherry "$default" "$b" | grep -c '^+' || true)"

  # git cherry misses squash merges of several commits. Content counts as merged when every
  # file the branch changed is identical on the default branch.
  # A branch with no history in common with the default one (gh-pages) has nothing merged.
  content=no
  if mb="$(git merge-base "$default" "$b")"; then
    content=yes
    files=()
    while IFS= read -r f; do files+=("$f"); done < <(git diff --name-only "$mb" "$b")
    [[ ${#files[@]} -eq 0 ]] || git diff --quiet "$default" "$b" -- "${files[@]}" || content=no
  fi

  # Most recent PR from this branch, by anyone. A branch named pr-123 or pr123 is a local
  # checkout of PR 123 under another name.
  prjson=""
  # Fork PRs from a branch named like the default one would match it.
  [[ "$b" == "${default#origin/}" ]] \
    || prjson="$(gh pr list --head "$b" --state all --limit 1 --json state,number,headRefOid --jq '.[0] // empty' 2>/dev/null || true)"
  if [[ -z "$prjson" && "$b" =~ ^pr-?([0-9]+)$ ]]; then
    prjson="$(gh pr view "${BASH_REMATCH[1]}" --json state,number,headRefOid 2>/dev/null || true)"
  fi
  pr=none; beyond=-
  if [[ -n "$prjson" ]]; then
    pr="$(jq -r '"\(.state) #\(.number)"' <<<"$prjson")"
    head="$(jq -r .headRefOid <<<"$prjson")"
    git cat-file -e "$head^{commit}" 2>/dev/null \
      || git fetch --quiet origin "pull/$(jq -r .number <<<"$prjson")/head" 2>/dev/null || true
    # Commits on the local branch that the PR never had: work added after it merged or closed.
    beyond="$(git rev-list --count "$head..$b" 2>/dev/null || echo unknown)"
  fi

  sbase="$(spice_base "$b" || true)"
  echo "BRANCH|$b|${up:--}|$remote|$unmerged|$content|$(date -r "$epoch" +%F)|$(( (now-epoch)/86400 ))|$pr|$beyond|${sbase:--}|$subject"
done < <(git for-each-ref --format='%(refname:short)|%(upstream:short)|%(objectname)|%(committerdate:unix)|%(subject)' refs/heads)

# Entries next to this repo's worktrees. Skip the folder holding the main clone itself: its
# siblings are other repos, not leftovers.
printf '%s\n' "${parents[@]+"${parents[@]}"}" | sort -u | while IFS= read -r p; do
  # A worktree inside the main clone has the clone itself as parent: its entries are the repo's own files.
  [[ -n "$p" && "$p" != "$(dirname "$main")" && "$p" != "$main" ]] || continue
  for e in "$p"/*; do
    [[ -e "$e" ]] || continue
    git worktree list --porcelain | grep -qxF "worktree $e" && continue
    if [[ -f "$e/.git" ]]; then
      gitdir="$(sed -n 's/^gitdir: //p' "$e/.git")"
      # worktree.useRelativePaths writes the path relative to the worktree.
      [[ "$gitdir" == /* ]] || gitdir="$e/$gitdir"
      [[ -d "$gitdir" ]] && state=exists || state=missing
      echo "FOREIGN|$e|$gitdir|$state"
    elif [[ ! -d "$e/.git" ]]; then
      echo "STRAY|$e"
    fi
  done
done
