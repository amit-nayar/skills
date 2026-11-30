---
name: project-update
description: Draft and post a short status update on one of my Linear projects, written for a manager scanning every project. Use when I ask for a project update, a status update, or a summary for a Linear project's overview.
---

# Project update

A status update that a manager scanning all projects can read in ten seconds: three or four
plain sentences, no headings or lists.

## 1. Gather

From the Linear MCP tools, for the project I name (a URL, name or slug):

- `get_project`: status, target date, progress, description.
- `get_status_updates`: the last update, so this one says what changed since.
- `list_issues` for the project: what was completed since the last update, what is in
  progress, what is left.
- The work behind it when it is in this conversation or linked: merged PRs, runs, results.

Don't ask me for facts Linear or the conversation already has.

## 2. Draft

Three or four sentences, in this order:

1. **What works now**: the outcome a manager cares about, not the parts built to get there.
2. **The key result or finding**, if there is one, with its number (for example a baseline).
3. **What's next**, including a change of direction if there was one, in one sentence.
4. **What remains and the target date.**

Rules:

- Plain words. No issue keys, PR numbers, file names or internal tool names unless the reader
  needs one to understand the point; a product or team name is fine.
- No lists, no "Done / Next / Risks" sections, no implementation detail.
- Health goes in the update's health field, not in the text.
- Follow my technical writing rules: normal capitalization, no emoji, no em dashes.

Show me the draft and the health you'd set (on track, at risk, off track), with one line on why
if it isn't on track. Wait for my answer.

## 3. Post

Only when I say to post it, call `save_status_update` with `type: project`, the project, the
text as `body` and the health as `health` (`onTrack`, `atRisk` or `offTrack`). Reply with the
update's link. If I ask for changes, redraft and show it again; don't post a version I haven't
seen.

## Example

For "Code reviewer improvement loop", posted on 30 Nov 2026 (health: on track):

> We can now replay the code reviewer's past misses on Buildkite. The first run shows today's
> reviewer still catches none of the 6 confirmed misses, which gives us a baseline. Next,
> robocop will turn each confirmed miss into a small `REVIEW.md` change for the folder
> involved, and a replay of that miss will show whether the change helps before the owner
> merges it. Remaining work is the first `REVIEW.md` experiment and the robocop side, by the
> 24 Dec target.

A first draft with "Done", "Direction change", "Next" and "Risks" sections and about twenty
bullets was too long for this audience; the four sentences above are the right length.
