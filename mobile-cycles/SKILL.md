---
name: mobile-cycles
description: Prepare the Monday mobile cycles meeting. Adds a dated section to the shared Mobile Cycles Agenda page in Notion (each person's done and next work from the Linear weekly cycles, customer-prioritised issues, unowned high-priority customer issues, the triage queue), then DMs me the page link plus private discussion points. Runs Fridays 17:00 via launchd so the agenda is ready before Monday; run /mobile-cycles any time.
user-invocable: true
argument-hint: "[--dry-run] [--force]"
allowed-tools: Bash, Read, mcp__claude_ai_Notion__notion-fetch, mcp__claude_ai_Notion__notion-update-page
---

# Mobile cycles meeting prep

The weekly mobile cycles meeting is **Mondays 11:00 Europe time**. The scheduled run is **Friday
17:00**, so the agenda is on the page for anyone to read and add to before Monday. The Monday
"Mobile team plan" Slack message links to the page.

The Linear cycles for Android, iOS and Hybrids are weekly, Monday to Monday, and close at 23:00 UTC
on Monday. A Friday (or Monday-morning) run sees the ending cycle as *current*: that is the retro,
and what is next is whatever rolls over plus anything already in the *next* cycle.

**Meeting date:** the section is dated for the meeting it prepares, not the run day: today if today
is Monday before 11:00, otherwise the next Monday. Use that date wherever these steps say
"meeting date".

Two outputs, with different audiences:

| Output | Audience | Content |
| --- | --- | --- |
| New dated section at the top of the Notion page | Whole team, who edit it | Facts from Linear only |
| Slack DM to me | Me only | Page link plus my discussion points (judgement calls) |

Config (members, teams, page URL) lives in `config.json` next to this file. Edit it there, not here.

**Do not end the turn until both outputs are done or have failed visibly.** No background agents:
a routine that ends with one still running is killed and reports success with nothing posted.

## Arguments

- `--dry-run`: gather and print the Notion section and the DM, but write nothing.
- `--force`: add the section even if the page already has one for the meeting date. Manual runs only.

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

### 2. Check the page for the meeting date's section

Fetch the page in `config.json` (`notion_agenda_page`). If it already has a `## <date start="<meeting date>" />`
heading, stop without writing or DMing anything and say so in the output (unless `--force`). A
weekend or Monday wake catch-up after Friday's run lands here, so it must stay silent. This makes
the Friday run, a catch-up and a manual run safe to overlap.

### 3. Write the Notion section (facts only)

Insert it right **after the first `---` divider** (below Meeting details, above last week's
section), with `notion-update-page` `insert_content` and an `after_content` anchor of `---`. Never edit or
remove existing content: the team writes in older sections.

Match the existing sections exactly. Use the most recent dated section on the page as the template:

```
## <date start="YYYY-MM-DD" />

### Agenda items

- 

### Cycle W<current> → W<next>

<one line on cycle state, e.g. whether the next cycle is planned yet>

- **<short name>**
  - Done: [<task group>](<project or issue url>), ...
  - In progress: [<task group>](<url>) (in review), ...
  - Todo: [<task group>](<url>), ... or none
...

### Customer prioritisation (CS / SUP / SALES labels)

- <n> open (<labels>): [KEY](url) <two or three words> (<owner>), ... <one shared status if it fits, e.g. "all with PRs up">
- <n> closed in the last 30 days

### High-priority customer issues without an owner or cycle

- [KEY](url) <two or three words>, ... (<owner/state>)

<toggle heading="h3">
Triage queue (<n>)

- Android: [KEY](url) <short title> · ...
- iOS: ...
- Mobile: ...
</toggle>

### Notes

- 
```

Rules:
- People: the `members` in `config.json` are the core team and **always** get a bullet, in that
  order, using `short` names. A core member with nothing in any state gets "No issues in Linear
  this cycle". After them, add anyone else who has issues in `currentCycleIssues` or
  `nextCycleIssues` (usually support or someone helping out), by first name, in the same format.
- **High level, not a ticket list.** Linear has the details, so the page must not duplicate them.
  Each of Done / In progress / Todo is one line of task groups (for example "iLovePDF fixes
  (Reader View, content editing)", "remaining dialogs to adaptive sheets"), roughly 2-5 groups,
  with **no visible issue keys**. Make each task group's words an inline link instead: to its
  Linear project when the group is (part of) one project, otherwise to its main issue; split a
  group like "crash and memory fixes" so each word links its own issue. Every group gets a link,
  so readers can click through without the page listing tickets. Map Linear state types: completed → Done,
  started → In progress (In Review included), unstarted/backlog → Todo.
- No counts of how much someone did, no adjectives about pace or load.
- Customer prioritisation and unowned issues stay short too: link the issue keys there (they are
  the point of those sections) but one line each, no PR links, no titles beyond a few words.
- The triage toggle keeps its full linked list: it is collapsed, so detail there costs nothing.
- A member with nothing in the mobile cycles still gets a line from `outsideCycleWork`, with their
  team in brackets (for example "**Nishant** (Data Extraction / Server)").
- An issue that already has an open PR is **status only** (for example "PRs up"). Don't turn it into an action or agenda item unless it is critical: a customer
  blocked, data loss, security, or a hard external deadline.
- Empty subsections stay with a single "None" bullet, so the shape stays the same every week.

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
- [Agenda page](<page url>)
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
with issues in the mobile cycles who aren't in `config.json`, data that looks wrong or contradictory,
`gh` or Linear lookups that failed, or a section I should check before the meeting. Omit the
heading when there are none.

The first line is the message header: the builder prints it as plain bold text, so a link there shows
up as raw `[text](url)`. Links only work in bullets.

Check `"ok": true`. If the Notion write failed (for example the connector is unauthorized in a
headless run), the DM says so on its first line and carries the full section text, so I can paste
it. Never report success when the page was not updated.

## Reporting

End with: the transport used, the page URL, whether the section was added, the DM `--preview` text,
and any errors.
