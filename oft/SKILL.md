---
name: oft
description: Generate and post a sectioned "Out for Today" summary (GitHub PRs + Claude session work + Slack discussions) to your personal Slack DM as a draft for #mobile: a short handwritten-style summary, with the detailed post as a reply in its thread. Groups work by workstream, writes outcome + why-it-matters bullets, and filters out small follow-ups on already-reported PRs.
user-invocable: true
allowed-tools: Bash, Read, Agent
---

# Out for Today

Generate an "Out for Today" (OFT) post from GitHub PR activity, Claude Code session history and
Slack discussions, then post it to my personal Slack DM as two messages: a short summary, and the
detailed post as a reply in the summary's thread. I edit both and repost them to #mobile
(`C0273MG80J2`) the same way: the summary as the channel message, the detailed post in its thread.
Write for that audience: the mobile team and engineering leads, who want to know what moved and
why it matters, not what I touched.

## The bar: what an OFT is for

A reader should be able to skim the post in 20 seconds and come away knowing what changed for
customers, the SDK, the release, or the team. Every bullet has to earn its place.

**Include**
- Work that produced a new PR that day (fix, feature, refactor, docs, tooling), summarised as an outcome.
- A substantial rework of an existing PR (new approach, big scope change), phrased as "Reworked …".
- Investigations, benchmarks, root causes and design decisions that shaped what we will build, even without a PR.
- Decisions with consequences: release scope, backport calls, API shape, ownership.
- Blockers, hand-offs and agreements ("X agreed to take Y").
- Customer-facing threads where I did the analysis or made the call.
- A review where I found something substantive (a real defect, a design concern). Plain approvals are not listed.

**Exclude**
- Small follow-ups to PRs that already exist: review feedback, a small bug fixed on an open branch, CI nudges, rebases, merges, version bumps.
- PRs already reported in a recent OFT unless the target day added genuinely new scope.
- Minor decisions nobody outside the thread will care about tomorrow.
- Coordination noise: review requests, FYIs, ticket assignments, meetings, acknowledgements.
- "Looked into / worked on" filler with no outcome.

Litmus test: if a lead read only this bullet, would it change what they know about the product,
the release or the team? If not, cut it or fold it into a sibling bullet.

## Arguments

Optional date argument: `$ARGUMENTS`

- No argument: **today**.
- Otherwise a natural-language date ("yesterday", "last friday", "2 days ago", "thursday and friday").
- **"last business day"**: yesterday, rolled back over the weekend. Tuesday to Friday this is the previous day. On **Monday** it is the preceding Friday **plus Saturday and/or Sunday, but only a weekend day on which I did any work** (see "Weekend work" below). No weekend work means Friday alone.

## Steps

Steps 2, 3 and 4 are independent and should be run together. Step 4b links each candidate to its
Slack thread and Linear project. Step 5 filters, Step 6 groups and
writes the detailed post, Step 6b writes the short summary from it, Step 7 posts both. **Do not end the turn until Step 7 has posted or you have decided there is
nothing to post.** Never hand work to a background subagent in this skill: a routine run (`claude -p`)
that ends its turn while an agent is still working is killed after 600s, the post is lost, and the
run still exits 0 and is marked done for the day. Everything here is done inline with the two helper
scripts in `scripts/`.

### 1. Determine the target date(s) FIRST

```bash
TARGET_ISO=$(date +"%Y-%m-%d")                 # today
TARGET_ISO=$(date -v-1d +"%Y-%m-%d")           # yesterday
# last business day
TARGET_ISO=$(date -v-1d +"%Y-%m-%d")
while [ "$(date -j -f "%Y-%m-%d" "$TARGET_ISO" +%u)" -gt 5 ]; do
  TARGET_ISO=$(date -j -v-1d -f "%Y-%m-%d" "$TARGET_ISO" +"%Y-%m-%d")
done
NEXT_ISO=$(date -j -v+1d -f "%Y-%m-%d" "$TARGET_ISO" +"%Y-%m-%d")
DAY_NAME=$(LC_TIME=en_US.UTF-8 date -j -f "%Y-%m-%d" "$TARGET_ISO" +"%A")
SCRATCH=<the session scratchpad directory>   # all intermediate files go here
```

**Header label** (never include a date in parentheses):
- Target is today: `Out for today:`
- Target is yesterday: `Out for yesterday:`. Use it only when `TARGET_ISO` equals today minus one calendar day (`date -v-1d +%Y-%m-%d`). On a Monday run, Friday is not yesterday.
- Any other single day: `Out for <DAY_NAME>:`, for example `Out for Friday:`. This includes a "last business day" run on Monday.
- A range: `Out for Thursday & Friday:` or `Out for Monday, Tuesday & Wednesday:`

The header reflects the **target** day(s), not the current day. **Never name a weekday from
memory.** Run `date +%A` for today and the `DAY_NAME` command above for each target date, and use
only those outputs, in the header and in any bullet that mentions a day ("landed Wednesday").

#### Weekend work (Monday runs of "last business day")

Set `TARGET_ISO` to Friday as above, then check Saturday and Sunday (`date -j -v+1d` / `+2d` from Friday)
for any sign of work: a PR commit authored that day, a Claude session with user text that day
(`extract_sessions.py <day>` prints at least one real, non-routine session), or a Slack message of mine
(`search.messages` `on:<day>`). Ignore the routines (OFT, branch cleanup, review sweep, triage report):
they run on weekdays or are not my work. A weekend day with none of these is dropped.

The target days are then Friday plus each weekend day with work. Run Steps 2 to 4 once per target day
(`TARGET_ISO` and `NEXT_ISO` for that day) and combine the results before Step 5; treat the weekend work
as part of the same Out-for post, so a PR opened Saturday and polished Sunday is one story. The
header is the range form: `Out for Friday & Saturday:`, `Out for Friday & Sunday:` or
`Out for Friday, Saturday & Sunday:`. Day names still come from `date`, never from memory.

### 2. Gather GitHub PR activity

```bash
gh api search/issues --paginate -X GET -f per_page=100 -f q="author:@me is:pr updated:>=${TARGET_ISO}" --jq '{total_count, incomplete_results, items: [.items[] | {title, html_url, number, repository_url, draft, state}]}'
```

For each PR:
- `gh api repos/{owner}/{repo}/pulls/{number}/commits --paginate -X GET -f per_page=100 --jq '.[] | {sha: .sha[0:7], date: .commit.author.date, msg: .commit.message}'`
  and keep only commits whose author date (in local time) falls on the target day.
- `gh api repos/{owner}/{repo}/pulls/{number}` for `created_at`, `merged_at`, `state`, `draft`, body.
- Classify:
  - **New PR** (`created_at` on the target day): candidate for a bullet.
  - **Existing PR, substantial new work** (new approach, large diff, scope change): candidate, phrased as "Reworked …" or "Extended …".
  - **Existing PR, small follow-up** (review fixes, a small bug, CI, rebase, merge only): **drop**. Do not list it, do not add a sub-bullet for it.
- Mark **RTR** only when `state: open`, `draft: false`, and `merged_at: null`. Closed or merged PRs never get RTR.
- Reviews I gave that day: `gh api search/issues --paginate -X GET -f per_page=100 -f q="commenter:<login> org:PSPDFKit is:pr updated:>=${TARGET_ISO}"`, then `repos/{owner}/{repo}/pulls/{n}/reviews` and `repos/{owner}/{repo}/pulls/{n}/comments`, each with `--paginate -X GET -f per_page=100`, filtered to my login and the target date. Keep only reviews with substantive findings.
- Read the PR body and commits to understand the *effect* of the change, and the motivation (customer report, dogfooding, release, flaky CI). That is what the bullet should say.

Fetch every page before filtering. Keep the search's lower bound for historical runs: a PR
worked on that day may have been updated again later. If GitHub reports `incomplete_results`
or more than its 1,000-result search limit, split the search by repository or date interval
and combine the results before classifying activity.

### 3. Scan Claude Code session history

PRs and Slack miss investigations, benchmarks, decisions and unfinished work. Recover them from
sessions with the bundled digest script (streams the JSONL files, keeps only user/assistant text
timestamped on the target day in Europe/Vienna, and prints a head + tail per session):

```bash
python3 ~/dev/me/skills/oft/scripts/extract_sessions.py ${TARGET_ISO} --per-file 40 --max-chars 300 > "$SCRATCH/sessions.txt"
grep -n '^SESSION' "$SCRATCH/sessions.txt"     # one line per session: project, time span, PR/ticket refs
```

Read the digest (it is ~30 KB for a normal day; read it in one or two `sed -n` chunks). Ignore the
routine sessions (the OFT run itself, branch cleanup, triage report). For each real session note:
what was asked, the outcome, any root cause / benchmark / comparison with numbers, any decision and
its reasoning, any blocker or hand-off, and whether it was new work, a rework, or a small follow-up
on an existing PR. Match sessions to PRs by branch name or PR number.

If the digest leaves an outcome unclear, grep the specific transcript for the PR number, ticket or
keyword rather than reading it whole. Only if a day has many long sessions and the digest is still
ambiguous, dispatch an `Agent` (sonnet) with the same extraction rules and keep working on Steps 2
and 4 while it runs; do not finish the turn before its result is in.

### 4. Gather Slack activity

- **Token**: `SLACK_API_TOKEN_OFT` from `~/.zprofile` (`set -a && . ~/.zprofile >/dev/null 2>&1; set +a`). Do NOT use the `slack` CLI; it is broken on this machine.
- **Identity**: `curl -s https://slack.com/api/auth.test --header "Authorization: Bearer $SLACK_API_TOKEN_OFT"`. Use `.user_id` as `USER_ID` (post target: posting to your own id opens the self-DM) and `.user` (username for search).
- **My messages that day**:
  ```bash
  curl -s "https://slack.com/api/search.messages?query=from%3A<username>+on%3A${TARGET_ISO}&count=100&page=1" --header "Authorization: Bearer $SLACK_API_TOKEN_OFT"
  ```
- For every `search.messages` query, including dedup searches, check `ok` and fetch pages `1` through `messages.paging.pages`; `count=100` is a page size, not a total limit. Combine matches before filtering or grouping.
- Group by thread (`thread_ts` in the permalink); fetch `conversations.replies` for threads where I wrote more than a one-liner, to get the question, the alternatives and the outcome. Follow `response_metadata.next_cursor` until empty and combine every page before summarising.
- Keep only threads where I contributed analysis or made a call (customer investigations, technical decisions, release scope, ownership). Drop announcements, review requests, assignments, meetings, chit-chat, and my own OFT posts.
- **Keep every candidate thread's permalink** in `$SCRATCH/threads.txt` (one line: permalink, channel, one-line topic). Use the search match's `permalink` and point it at the thread root: when it carries `?thread_ts=`, that query string is the thread; for a root message the plain permalink is enough. Step 4b and the outline need these.

### 4b. Find the thread and Linear project behind every bullet

A bullet that came from a PR or a session often has a Slack thread behind it: the customer
question that prompted it, the review discussion, the release call. Link it. For each candidate
bullet, before writing:

- Reuse `threads.txt` and any `slack.com/archives/...` permalink in the session digest's `refs:`
  line or in the PR body.
- Otherwise run one `search.messages` query for the strongest handle: the PR URL
  (`github.com/<owner>/<repo>/pull/<n>`), the customer or company name, the Linear key, or the
  feature name, bounded `after:<TARGET_ISO minus 8 days> before:<NEXT_ISO>`. Do not restrict it to
  `from:me`: the thread that prompted the work is often someone else's.
- Keep a thread only when it is clearly about this piece of work (same PR, same customer ask,
  same decision). One best thread per bullet; two only when they are different stories (the
  customer ask and the internal decision).
- Anything the bullet says was **prompted by**, **agreed with**, **asked by** or **decided in**
  a conversation names that conversation, so it must carry its `Thread` link. If the search
  finds nothing, rephrase the bullet so it does not refer to a conversation the reader cannot open.

Then find the Linear project the work belongs to. `$LINEAR_API_KEY` goes in the `Authorization`
header with no `Bearer` prefix:

```bash
linear() { curl -s https://api.linear.app/graphql --header "Authorization: $LINEAR_API_KEY" \
  --header 'Content-Type: application/json' --data "$1"; }
# issue key from the PR body, branch, commits or digest refs -> its project
linear '{"query":"query($id:String!){issue(id:$id){identifier url project{name url}}}","variables":{"id":"AND-2300"}}'
# no key: search issues by feature or customer name, or projects by name
linear '{"query":"query($q:String!){searchIssues(term:$q,first:5){nodes{identifier url project{name url}}}}","variables":{"q":"Reader View reflow"}}'
linear '{"query":"query($q:String!){projects(first:5,filter:{name:{containsIgnoreCase:$q}}){nodes{name url state}}}","variables":{"q":"iLovePDF"}}'
```

- Link the **project** when the work belongs to one; link the **issue** only when it has no
  project. Never link generic catch-all projects (backlog, maintenance) that tell the reader nothing.
- Keep a match only when it is clearly this work (same issue key, or the issue title matches the
  PR or thread). Never guess a key; see `~/.claude/docs/linear-keys.md`.

### 5. Dedup and filter

- Search my OFT posts in the self-DM and #mobile with `query=from:<username> "Out for" after:<start-minus-8-days> before:<end-plus-1-day>`, using exclusive date bounds to cover the seven days before the earliest requested date through the last requested date. Anchor this window to the requested dates, not today, and fetch every page.
- Only dedup against OFTs covering days strictly before the earliest requested day. Resolve relative headers against each post's local timestamp. Exclude posts covering the requested or later days, so regenerating an old summary does not suppress its own work; skip ambiguous dates.
- Collect canonical PR URLs (`https://github.com/<owner>/<repo>/pull/<number>`) from message links, including Block Kit link elements. Use repository plus number as the identity, never a bare `#number`; different repositories can have the same number. Ignore unresolvable bare references.
- Drop any PR in that set unless the target day added genuinely new scope (see Step 2). When in doubt about new scope, drop.
- Apply the include/exclude bar from the top of this file to everything: PRs, session work, threads.
- **Merge siblings**: several PRs that are one story (three flaky-test fixes, a stack of PRs for one feature, migration guide + release notes) become **one bullet with several links**. Do not list them separately.

### 6. Group and write

#### Sections

Group bullets under **bold workstream headers**. Pick names a reader of #mobile recognises; derive
them from the actual work, do not force the list. Typical ones:

- `Android SDK` (or a feature name when a day is dominated by one: `Keyboard handling`, `Document grid`)
- `Viewer app` (dogfooding fixes surface here)
- `Release` (patch/minor scope, migration guide, release notes, backport decisions)
- `Website & docs`
- `Tooling & CI`
- `Discussions` (customer threads, ownership, cross-team calls that have no PR)

Rules:
- 2 to 5 sections. A section may hold a single bullet if it is a distinct workstream (Nick does this).
- When the whole day is one workstream and there are 3 or fewer bullets, skip headers and post a flat list.
- Order sections by importance to the reader: customer or release impact first, tooling and discussions last.

#### Bullets

Each top-level bullet is **one or two sentences**: the outcome, then, when it adds signal, why it
matters or what triggered it. Link(s) go at the **end**. Numbers stay when they exist (test count,
timings, sizes, percentages).

- Lead with the effect: "Fixed", "Added", "Made", "Kept", "Removed", "Reworked", "Decided", "Settled on". For in-progress work use "Drafting", "Continuing", "Building".
- Say what the reader gains: "so custom layouts keep the document above the keyboard", "found while dogfooding the viewer, not from a customer report", "unblocks the 11.7 release".
- Plain words over identifiers. A code identifier (in `code` style) is fine when it is the clearest name for the thing.
- No mechanism, file names, or repro steps on the bullet line; the PR carries them.
- Mark open, non-draft, unmerged PRs with bold **RTR** after the link.
- Never show PR numbers. Links are words: `PR`, or a one- or two-word summary per PR when a bullet has several, and `Thread` for a related Slack thread. See the link conventions under Block Kit structure.
- **Every bullet in `Discussions` ends with a `Thread` link**, and so does any bullet that mentions a conversation ("prompted by iLovePDF's questions", "Erhard agreed", "decided with QA"). Any bullet whose work belongs to a Linear project (or, failing that, an issue) also gets a `Linear` link (Step 4b). The builder rejects a `Discussions` bullet with no thread and warns on any bullet with no link at all; resolve each warning by finding the thread (Step 4b) or confirming there is none.

**Sub-bullets** (`indent: 1`) are for a second layer of signal only:
- a finding from a session (root cause, benchmark result, "turned out X had already built this");
- a decision and its one-line reasoning;
- a blocker, hand-off or next step ("Erhard agreed to take it before the gateway goes to master", "Next: QA next week").

Never add a sub-bullet to restate the PR, and never add one for a small follow-up.

#### Example (rendered)

```
Out for yesterday:

Keyboard handling
• Made the document and its editing toolbars follow the keyboard's slide animation instead of jumping to the final position; this was the most visible rough edge in the viewer app Animation · Toolbars RTR
    ◦ Audited every text-entry surface for the same jump; content editing's bar sync only works by timing luck, left as a follow-up risk
• Kept the document visible above the keyboard in custom layouts that handle their own window insets PR

Document grid & rendering
• Fixed a blank flash when scrolling back to an already-rendered page PR
• Fixed a background flash and page drift during grid zoom transitions PR RTR

Release
• Decided against backporting two changes into the 11.7 patch: the Instant Comments feature adds public API a patch shouldn't carry, and the grid-zoom fix only exists in Compose-only 12.0 code
• Settled on the immersive-mode status bar design: a surface-tinted scrim built into the SDK, not left to viewer apps

Website & docs
• Exposed the latest product versions on the website so Kapa can answer version questions PR

Viewer app
• Started rebuilding the document tab bar in Compose for Material 3, then dropped it after finding Akshay had already built the same thing PR
```

#### Block Kit structure

Write the post as a small Markdown outline and let the bundled builder emit the Block Kit JSON:

```bash
cat > "$SCRATCH/outline.md" <<'OUTLINE'
Out for yesterday:

## Release 11.7.0
- Backported the five fixes queued for 11.7.0 onto the release branch and handed a new draft to QA [PR](https://github.com/PSPDFKit/PSPDFKit/pull/58726) · [Thread](https://pspdfkit.slack.com/archives/C0C37TMJJ6A/p1790159475183769?thread_ts=1790095447.022169)

## Android SDK
- Added Reader View reflow callbacks and fixed five reflow bugs, prompted by iLovePDF's upgrade questions [PR](https://github.com/PSPDFKit/PSPDFKit/pull/62455) **RTR** · [Linear](https://linear.app/nutrient/project/ilovepdf-mobile-asks-68fc8bcc53ce)

## Sepia page appearance
- Reworked the sepia tone to match iOS's measured tone curve; paper colour now matches the iOS app [PR](https://github.com/PSPDFKit/PSPDFKit/pull/58678)
  - Two variants sit on the branch to test before deciding: two-pass render with a new core flag, or a single pass with no core change
OUTLINE
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/outline.md" "$USER_ID" --preview   # eyeball it
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/outline.md" "$USER_ID" > "$SCRATCH/oft.json"
```

Outline rules: first line is the header label; `## Name` starts a section; `- ` is a bullet and
`  - ` (two leading spaces) a sub-bullet; inline `[label](url)` for links, `` `code` `` for
identifiers, `**RTR**` for bold. Leave out the `## ` lines for a flat post.

The builder emits one `rich_text` block: each section is a `rich_text_section` holding a newline,
the bold header and a newline, followed by a `rich_text_list` (`indent: 0`); sub-bullets are a
following `rich_text_list` with `indent: 1`. This is the structure Nick's posts use and it renders
with a blank line between sections. The top-level `text` also contains the full outline with
link URLs for notifications and screen readers.

Conventions the outline must follow:
- **Never print PR numbers** (`#58726`, `ansible#96`): they mean nothing to the reader.
- One PR on a bullet: label it `PR`.
- Several PRs on a bullet: label each with a one- or two-word summary of what that PR does (`Draft fix`, `Pi proposals`, `Replay fix`, `Version labels`), never `PR 1`/`PR 2` or the repo name.
- A related Slack thread: label it `Thread`, whatever channel it is in. Use the thread root's permalink (keep `?thread_ts=` when the permalink has one). Never link my self-DM.
- The related Linear project (or issue when there is no project): label it `Linear`. At most one per bullet.
- Separate links with ` · ` (space, middle dot, space). Order: PR links, then `Thread`, then `Linear`.
- One **RTR** at the end only if every PR is open, non-draft and unmerged. For mixed sets, put **RTR** immediately after each qualifying PR's link.
- No emoji.

### 6b. Write the short summary

The channel message is a short summary in my own voice; the detailed post goes in its thread.
I add the parts only I know (calls, opinions, plans) before reposting, so this is a skeleton to
edit, not a finished post. Derive it from the detailed outline; do not gather anything new.

Examples of mine:

```
Out for yesterday
• A lot of reviewer tasks - speeding up runs, fixing small issues, improving the PR comment with costs etc.
• Merged the viewer promote to publishing automation
• Worked on iLovePDF issues to try to get a bunch in for the 12.2 release
• Got the encrypted library feature ready to review with examples. Will ship in 12.3.
```

```
Out for yesterday:
• Continue the text extraction memory reduction. Split to 2 prs. One makes a patch on PDFium, the other is our loading. Memory fix · Parser fix
• Code review tooling. Handling REVIEW.md files and others. Cont. with the eval work :thread:
• Copy board automation improvements and fixes
```

Rules:
- Same header label as the detailed post.
- One bullet per section of the detailed post, at most 5; merge small sections. A day with a single story is one bullet.
- About 15 words. Plain and casual: lead with the topic or "Worked on", "Merged", "Started", "Continued"; lowercase fragments are fine. No mechanism, no numbers unless the number is the story (a version shipped, 5.7 GiB to 639 MiB).
- At most one link per bullet, only when the bullet is about one PR, issue or thread; usually none.
- End the bullet with the most detail behind it with ` :thread:`.
- Never invent opinions, meetings, people or plans; I add those.
- Finish with a `## Today` section holding one `- …` bullet as the placeholder for my plans.

```bash
cat > "$SCRATCH/short.md" <<'OUTLINE'
Out for yesterday:
- Reviewer work: faster runs, small fixes, review cost in the PR comment :thread:
- Merged the Viewer release automation
- iLovePDF Reader View fixes for 12.2

## Today
- …
OUTLINE
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/short.md" "$USER_ID" --summary --preview
```

### 7. Post to the personal DM

Post the summary, then the detailed post as a reply in its thread:

```bash
post() { curl -s https://slack.com/api/chat.postMessage --header "Authorization: Bearer $SLACK_API_TOKEN_OFT" \
  --header "Content-Type: application/json; charset=utf-8" --data @"$1"; }
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/short.md" "$USER_ID" --summary > "$SCRATCH/short.json"
post "$SCRATCH/short.json" > "$SCRATCH/short.out"
DM=$(jq -er 'select(.ok) | .channel' "$SCRATCH/short.out") && PARENT_TS=$(jq -er '.ts' "$SCRATCH/short.out")
python3 ~/dev/me/skills/oft/scripts/build_message.py "$SCRATCH/outline.md" "$DM" --thread-ts "$PARENT_TS" > "$SCRATCH/oft.json"
post "$SCRATCH/oft.json" | jq -e '.ok'
```

- The reply goes to the self-DM's `D…` channel id from the first response, not `$USER_ID`.
- Stop if either response lacks `"ok": true`; if only the reply failed, say the summary is in the DM without its thread.
- Use `--header`, not `-H`.
- Before posting, read the builder's stderr: an error means a `Discussions` bullet lacks its thread, or the summary has sub-bullets or too many bullets; a warning means a detailed bullet has no link. Fix the outline or confirm there is no related thread.
- Confirm to the user that both were posted and include both `--preview` texts in the reply so the routine log shows what went out.
- If nothing meets the bar, post nothing and say so.

## Pitfalls

1. **Never end the turn with a background agent still running.** Use the digest script; if you must use an Agent, wait for its result before finishing. The routine run gets killed after 600s and reports success with no post.
2. **Don't list small follow-ups on existing PRs.** A review fix, a small bug on an open branch, a CI nudge or a rebase is not a bullet and not a sub-bullet.
3. **Don't re-report a PR from a recent OFT** unless the day added real new scope.
4. **Don't split one story across bullets.** Three flaky-test fixes are one bullet with three links.
5. **Don't describe mechanism.** The bullet says what changed for the reader; the PR says how.
6. **Don't pad sections.** No header for a single throwaway bullet; fold it into the nearest workstream or drop it.
7. **Don't use the `slack` CLI or Node helper scripts.** curl + `SLACK_API_TOKEN_OFT` + Block Kit JSON only.
8. **Don't put a date in the header.**
9. **Don't guess weekday names.** Every day name in the post comes from `date`; a wrong day name in the header is the most visible mistake possible.
10. **Don't summarise a conversation without linking it.** Discussions bullets and any "prompted by / agreed / decided" bullet need a `Thread` link, and work that belongs to a Linear project needs a `Linear` link (Step 4b); a reader who wants the context must be one click from it.
11. **Don't turn the summary into a shorter detailed post.** One casual line per workstream, no mechanism, no invented opinions or plans; it is a skeleton I finish.
12. **Slack search results HTML-escape `&`** ("Out for Tuesday &amp; Wednesday"). Match on the timestamp or unescape before comparing when looking up an earlier post (for example to `chat.update` it).
