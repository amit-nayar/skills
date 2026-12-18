---
name: tidy-repo
description: Tidy the git repo I'm in. Delete stale local branches (merged or closed PRs, branches already on the default branch, idle pushed branches with no PR) and fold worktrees back into the main clone. Keeps a branch that is still in progress and deletes the rest. Use when I ask to clean up branches or worktrees in this repo, or "tidy this repo".
user-invocable: true
allowed-tools: Bash
---

# Tidy this repo

Clean up local branches and worktrees in the repo containing the current directory. This
is the one-repo, on-demand version. `cleanup-branches` is the scheduled sweep across every
clone under `~/dev/nutrient`. It deliberately never reaps my own branches, which is what
this skill is for.

Act, then report. Don't ask for confirmation of anything the rules below decide. Every
deletion is recoverable: the branch is on origin, its PR keeps its commits, or the report
gives its SHA.

## 1. Gather the facts

```bash
set -a && . ~/.zprofile >/dev/null 2>&1; set +a
~/.claude/skills/tidy-repo/scripts/inventory.sh
```

It fetches with `--prune`, prunes worktree metadata, then prints one line per item. The
format is in the script header.

- `unmerged` counts commits whose patch is not yet on the default branch (`git cherry`).
  This catches rebased work but not a squash merge of several commits.
- `content merged` is `yes` when every file the branch changed is identical on the default
  branch. This catches squash merges, including work that landed through another branch.
- The PR is the newest one from the branch, by anyone. A branch named `pr-123` or `pr123`
  is matched to PR 123.
- `beyond PR` counts local commits the PR head never had. These are commits added after
  the PR merged or closed, or new work on a reused branch name.

## 2. Decide each branch

Never touch the default branch or the main clone's checked-out branch.

Release branches, such as `android-12.2-stable`, `release/android-12.2.0` and
`release/android-12.2.0-update-master`, are only needed locally while a release runs. A
leftover one also breaks the release script, which refuses to start when it finds only
one of a release's branches. So delete them whatever their PR or idle time. A release still
in progress is protected by the worktree rules: a dirty or in-use worktree keeps its branch.
`git rev-list --count <branch> --not --remotes=origin` counts the commits no origin branch has.

Use the first row that matches.

| Facts | Action |
|---|---|
| Release branch: `<platform>-X.Y-stable` or under `release/` | Delete. If it has commits on no origin branch, note its SHA |
| PR open | Keep |
| PR merged or closed, `beyond PR` above 0 or `unknown` | Ask, listing the commits the PR doesn't have |
| PR merged, or `unmerged` is 0, or `content merged` is `yes` | Delete |
| PR closed, any `on origin` value | Delete. If the remote copy is `gone` or `differs`, note the local SHA |
| No PR, local only, every commit's subject is on another kept branch | Delete as superseded and note the SHA |
| No PR, `on origin` is `same`, idle 14 days or more | Delete. The remote copy stays |
| No PR, idle under 14 days | Keep |
| No PR, unpushed work (`none` or `differs`) and not superseded | Ask, listing the commits. This is the only case to ask about |

Check a closed PR's last comment (`gh pr view <n> --json comments`) only when it might say
the branch is being reopened or continued. If it is, keep the branch.

## 3. Decide each worktree

- **In use:** if `in use` lists process IDs, a session is still working there. Leave it
  and its branch alone, and report it.
- **Dirty worktree:** leave it alone and report it. The one exception is `deletions only`
  `yes`: every change is a deleted tracked file, so nothing can be lost. Remove it with
  `git worktree remove --force`. Never use `--force` otherwise.
- **Branch is kept:** fold the worktree back into the main clone. Refs are shared, so the
  branch is already here: just `git worktree remove <path>`. If its commits aren't pushed,
  that's fine, they stay on the branch. Don't switch the main clone to that branch. Give
  the `git checkout` command in the report instead, because the main clone may hold
  uncommitted work.
- **Branch is deleted:** `git worktree remove <path>` first, then delete the branch.
- **Detached worktree:** remove it if `git -C <path> branch --contains HEAD` names a kept
  branch or the commit is on origin. Otherwise ask.

## 4. Act

Run from the main clone, in this order:

1. `git worktree remove` for each worktree.
2. If a branch to delete has a git-spice base, run `gs branch untrack <branch> --no-prompt`
   first. Its tracked children then move onto its base. A plain `git branch -D` would leave
   them based on a branch that no longer exists. Don't restack them: that rewrites pushed PR
   branches. Report each child that `gs ls -a` now marks `(needs restack)`.
3. A single `git branch -D` for every branch to delete.

Delete only local refs. Never push, never delete remote branches, never fast-forward or reset
the main clone.

Report `STRAY` entries (non-git files left in a worktree parent folder) but don't delete
them. Offer to move them or delete them. Report `FOREIGN` entries but never offer to delete
them: one marked `exists` belongs to another clone, so say which. One marked `missing` is an
orphan whose metadata was pruned. Git can no longer read it, so any uncommitted work in it
can't be checked. Report it as a plain folder for me to look at.

## 5. Report

Start with the counts: worktrees removed and branches deleted. Then:

- **Worktrees:** one line each, saying what happened and why.
- **Deleted branches:** a table with columns branch and reason. Give the SHA for any branch
  not on origin.
- **Kept:** branch names with their open PR numbers.
- **Not touched:** dirty and in-use worktrees, branches you asked about, stray files and
  other clones' worktrees.
- **git-spice:** stack children that moved to a new base, and whether they need a restack.
- If the main clone is behind its upstream or has uncommitted changes, say so in one line.
  Don't fix either.
