---
name: mobile-cycles
description: Prepare the Monday mobile cycles meeting. Adds a dated section to the top of the Mobile Cycles Agenda, a Linear document (each person's done and next work from the weekly cycles, plus links to the customer views and each team's triage inbox), then DMs me the link plus private discussion points. Runs Fridays 17:00 via launchd so the agenda is ready before Monday; run /mobile-cycles any time.
user-invocable: true
argument-hint: "[--dry-run]"
allowed-tools: Bash, Read, Write
---

# Mobile cycles meeting prep

The weekly mobile cycles meeting is **Mondays 11:00 Europe time**. The scheduled run is **Friday
17:00**, so the agenda is in the document for anyone to read and add to before Monday. The Monday
"Mobile team plan" Slack message links to the document. Its URL never changes, so keep it that way:
never recreate or rename the document.

The Linear cycles for Android, iOS and Hybrids are weekly, Monday to Monday, and close at 23:00 UTC
on Monday. A Friday (or Monday-morning) run sees the ending cycle as *current*: that is the retro,
and what is next is whatever rolls over plus anything already in the *next* cycle.

**Meeting date:** the section is dated for the meeting it prepares, not the run day: today if today
is Monday before 11:00, otherwise the next Monday. Use that date wherever these steps say
"meeting date".

Two outputs, with different audiences:

| Output | Audience | Content |
| --- | --- | --- |
| New dated section at the top of the Linear document | Whole team, who edit it | Facts from Linear only |
| Slack DM to me | Me only | Document link plus my discussion points (judgement calls) |

Config (members, helpers, teams, the document and view links) lives in `config.json` next to this file. Edit it there, not here.

**Do not end the turn until both outputs are done or have failed visibly.** No background agents:
a routine that ends with one still running is killed and reports success with nothing posted.

## Arguments

- `--dry-run`: gather and print the section and the DM, run `linear_doc.py insert --dry-run`, but
  write and post nothing.

To redo a week's section, delete it in Linear first, then run again.

## Steps

### 1. Gather

```bash
set -a && . ~/.zprofile >/dev/null 2>&1; set +a
python3 ~/dev/me/skills/mobile-cycles/scripts/gather.py > "$SCRATCH/mc.json"
```

`SCRATCH` is the session scratchpad. If the script exits non-zero, stop and DM me the error (step 5)
instead of writing a partial section. `errors` lists `gh` lookups that failed; mention them under the
section's Notes and in the DM, never drop them silently.

The JSON holds:
- `cycles.current` / `cycles.next`: per team (`AND`, `IOS`, `HYB`).
- `currentCycleIssues`, `nextCycleIssues`: every issue in those cycles.
- `outsideCycleWork`: each member's issues outside these cycles (other teams like `XT`, `SER`,
  `CORE`, `REV`, or mobile issues with no cycle) that they finished since the cycle started or
  have in progress.
- `prioritization`: issues on Mobile teams with a CS-, SUP- or SALES-Prioritization label, open
  or closed within 30 days. `prioritizationPRs` has GitHub state for each open issue's linked PRs.
- `unownedHighPriorityCustomerIssues`: High or Urgent `Customer Issue` with no assignee or no cycle.
- `triage`: everything in Triage on Mobile teams.

### 2. Check the document for the meeting date's section

The document is `linear_agenda` in `config.json`. `scripts/linear_doc.py` reads and writes it with
`LINEAR_API_KEY`. Don't use a Linear or Notion connector: connectors don't load in headless runs.

```bash
python3 ~/dev/me/skills/mobile-cycles/scripts/linear_doc.py check <meeting date>
```

Exit 3 means the document already has a `## <meeting date>` section: stop without writing or
DMing anything and say so in the output. A weekend or Monday wake catch-up after Friday's run lands
here, so it must stay silent. Any other non-zero exit is a failure: carry on, skip the write and
report it in the DM (step 5).

### 3. Write the section (facts only)

Write the section to `$SCRATCH/section.md`, then:

```bash
python3 ~/dev/me/skills/mobile-cycles/scripts/linear_doc.py insert "$SCRATCH/section.md"
```

The script puts it at the top, below Meeting details, as a plain section so everyone sees it
open, and folds last week's into a collapsible section (`+++ ## <date> …` to `+++`). Linear keeps a
fold's open state per viewer, so this is the only way to open the current week for everyone. It
writes the document back without
touching other sections, so the team's edits there stay. It moves sections older than eight weeks
into an "Archive YYYY Qn" sub-document, because Linear caps a document at 250,000 characters, and it
keeps @mentions working. If it fails, nothing in the document has changed except, possibly, an
archive that now also holds old sections; report the error.

Use exactly this shape. Linear renders an issue link as a chip with its title and status, so a key
link replaces any title or status text:

```
## YYYY-MM-DD · W<current> → W<next>

### Agenda items

* 

### Team

<one line on cycle state, e.g. whether the next cycle is planned yet>

* **<short name>**
  * Done: [<task group>](<project or issue url>), ...
  * In progress: [<task group>](<url>) (in review), ...
  * Todo: [<task group>](<url>), ... or none
...

### Customer issues

* [Customer prioritisation](<views.customer_prioritisation>): <n> open, [KEY](url) (<owner>, <status in a few words>), ... <n> closed in the last 30 days.
* [High priority, no owner or cycle](<views.unowned_high_priority_customer_issues>): [KEY](url) (<owner/state>), ...

### Triage

* [Mobile](https://linear.app/nutrient/team/MOB/triage) <n>, [Android](https://linear.app/nutrient/team/AND/triage) <n>, [iOS](https://linear.app/nutrient/team/IOS/triage) <n>, [Hybrids](https://linear.app/nutrient/team/HYB/triage) <n>
* Crashes, data loss or security: [KEY](url), ... (or "none")

### Notes

* 
```

The heading's date is the meeting date, and it must start the heading: the script finds sections
by it. Write the section without `+++` lines: the script folds it next week, and Linear can't nest one
collapsible section inside another.

Rules:
- People: the `members` in `config.json` are the core team and **always** get a bullet, in that
  order, using `short` names. A core member with nothing in any state gets "No issues in Linear
  this cycle". After them come `helpers` in `config.json` (people outside the team who often help),
  in that order with `short` names, **only** if they have issues in `currentCycleIssues` or
  `nextCycleIssues`. Then anyone else with issues there, by first name, in the same format.
- **High level, not a ticket list.** Linear has the details, so the document must not duplicate them.
  Each of Done / In progress / Todo is one line of task groups (for example "iLovePDF fixes
  (Reader View, content editing)", "remaining dialogs to adaptive sheets"), roughly 2-5 groups,
  with **no visible issue keys**. Make each task group's words an inline link instead: to its
  Linear project when the group is (part of) one project, otherwise to its main issue; split a
  group like "crash and memory fixes" so each word links its own issue. Every group gets a link,
  so readers can click through without the document listing tickets. Map Linear state types: completed → Done,
  started → In progress (In Review included), unstarted/backlog → Todo.
- No counts of how much someone did, no adjectives about pace or load.
- Customer issues link the saved views in `config.json` instead of repeating their lists: the
  views stay current, a pasted list is stale by Monday. Triage links each team's own Triage
  inbox with its count from `triage` (grouped by `team`), not a saved view: Linear keeps each
  inbox to its own team, and a combined custom view hides triage issues by default. Name an issue only where it
  needs a word of context the chip doesn't show (owner, blocked, PRs merged). In triage, name only
  the issues that look like a crash, data loss or security problem, or carry a customer label.
- A member with nothing in the mobile cycles still gets a line from `outsideCycleWork`, with their
  team in brackets (for example "**Nishant** (Data Extraction / Server)").
- An issue that already has an open PR is **status only** (for example "PRs up"). Don't turn it into an action or agenda item unless it is critical: a customer
  blocked, data loss, security, or a hard external deadline.
- Empty subsections stay with a single "None" bullet, so the shape stays the same every week.
- Bullets are `*`, nested by two spaces: Linear stores them that way, so the section reads back
  the way it was written.

### 4. Discussion points for the DM (my judgement)

3–6 bullets, only things worth raising, each with linked keys. Examples of what qualifies:
- Untriaged issues that look like data loss, corruption, crashes, security, or carry a customer label.
- Unowned High or Urgent customer issues, or ones blocked with no update for weeks.
- Open customer-prioritised work at risk of slipping (unstarted, no owner), or work with an
  external deadline.
- Load or focus questions (someone with many issues in flight, a project with nothing closing),
  phrased as questions to ask, not verdicts.

- My own work counts too (I'm in `members`), for example my PRs waiting on another team's review.

Not a discussion point: "get PR X merged" when the engineer is clearly finishing it.

### 5. DM me

Post to my own DM with the OFT builder (same transport as `work-status`):

```bash
cat > "$SCRATCH/outline.md" <<'OUTLINE'
Mobile cycles prep

## Summary
- [Agenda](<linear_agenda.url>)
- <2-4 bullets: what closed, what rolls over, state of customer-prioritised work and triage>

## To raise
- ...

## Open questions
- ...
OUTLINE
USER_ID=$(curl -s https://slack.com/api/auth.test --header "Authorization: Bearer $SLACK_API_TOKEN_OFT" | python3 -c 'import json,sys;print(json.load(sys.stdin)["user_id"])')
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/outline.md" "$USER_ID" --preview
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/outline.md" "$USER_ID" > "$SCRATCH/mc-msg.json"
curl -s https://slack.com/api/chat.postMessage --header "Authorization: Bearer $SLACK_API_TOKEN_OFT" --header "Content-Type: application/json; charset=utf-8" --data @"$SCRATCH/mc-msg.json"
```

**Open questions** are things only I can decide about the report or the meeting, for example: people
with issues in the mobile cycles who are in neither `members` nor `helpers`, data that looks wrong or contradictory,
`gh` or Linear lookups that failed, or a section I should check before the meeting. Omit the
heading when there are none.

The first line is the message header: the builder prints it as plain bold text, so a link there shows
up as raw `[text](url)`. Links only work in bullets.

Check `"ok": true`. If the check or the write failed, the DM says so on its first line, quotes the
script's error and carries the full section text, so I can paste it. Never report success when the
document was not updated.

## Reporting

End with: the transport used, the document URL, whether the section was added, the DM `--preview` text,
and any errors.
