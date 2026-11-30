#!/usr/bin/env python3
"""Gather Linear + GitHub data for the weekly mobile cycles report.

Prints one JSON document to stdout. Needs $LINEAR_API_KEY (from ~/.zprofile) and `gh`.
Fails loudly: any Linear error exits non-zero; per-PR gh failures are recorded in `errors`.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request

CONFIG = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.json")))
TEAMS = CONFIG["cycle_teams"]  # teams whose weekly cycles we report on
ALL_TEAMS = CONFIG["mobile_teams"]  # includes the MOB parent for triage/prioritization
MEMBERS = CONFIG["members"]
PRIO_GROUPS = CONFIG["prioritization_label_groups"]
PR_RE = re.compile(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)")

ISSUE_FIELDS = """
  identifier title url priority priorityLabel createdAt updatedAt completedAt startedAt
  state { name type }
  assignee { name email }
  project { name url }
  team { key }
  cycle { id number }
  labels { nodes { name parent { name } } }
  attachments { nodes { url title } }
"""


def gql(query, variables=None):
    key = os.environ.get("LINEAR_API_KEY")
    if not key:
        sys.exit("LINEAR_API_KEY is not set; source ~/.zprofile first")
    req = urllib.request.Request(
        "https://api.linear.app/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    if body.get("errors"):
        sys.exit(f"Linear GraphQL error: {body['errors']}")
    return body["data"]


def issues(filter_, first=250):
    out, after = [], None
    while True:
        data = gql(
            f"query($f: IssueFilter, $a: String) {{ issues(filter: $f, first: {first}, after: $a) "
            f"{{ nodes {{ {ISSUE_FIELDS} }} pageInfo {{ hasNextPage endCursor }} }} }}",
            {"f": filter_, "a": after},
        )["issues"]
        out += data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return [flatten(i) for i in out]
        after = data["pageInfo"]["endCursor"]


def flatten(i):
    labels = i.pop("labels")["nodes"]
    i["labels"] = [l["name"] for l in labels]
    i["prioritization"] = [l["name"] for l in labels if l["parent"] and l["parent"]["name"] in PRIO_GROUPS]
    i["status"] = i["state"]["name"]
    i["statusType"] = i.pop("state")["type"]
    a = i.pop("assignee")
    i["assignee"] = a["name"] if a else None
    i["assigneeEmail"] = a["email"] if a else None
    proj = i.pop("project") or {}
    i["project"], i["projectUrl"] = proj.get("name"), proj.get("url")
    i["team"] = i["team"]["key"]
    i["prs"] = sorted({m.group(0) for att in i.pop("attachments")["nodes"] for m in [PR_RE.match(att["url"] or "")] if m})
    return i


def cycles():
    data = gql(
        """query($keys: [String!]) { teams(filter: {key: {in: $keys}}) { nodes { key
             cycles(filter: {or: [{isActive: {eq: true}}, {isNext: {eq: true}}]}) {
               nodes { id number name startsAt endsAt isActive isNext } } } } }""",
        {"keys": TEAMS},
    )["teams"]["nodes"]
    found = {t["key"]: t["cycles"]["nodes"] for t in data}
    missing = [k for k in TEAMS if not any(c["isActive"] for c in found.get(k, []))]
    if missing:
        sys.exit(f"No active cycle for team(s) {missing}")
    return found


def pr_status(url):
    m = PR_RE.match(url)
    res = subprocess.run(
        ["gh", "pr", "view", m.group(2), "-R", m.group(1), "--json",
         "state,isDraft,reviewDecision,updatedAt,author,latestReviews,reviewRequests"],
        capture_output=True, text=True, timeout=60,
    )
    if res.returncode:
        raise RuntimeError(res.stderr.strip())
    pr = json.loads(res.stdout)
    return {
        "url": url,
        "state": pr["state"],
        "draft": pr["isDraft"],
        "reviewDecision": pr["reviewDecision"],
        "updatedAt": pr["updatedAt"],
        "author": pr["author"]["login"],
        "reviews": [{"by": r["author"]["login"], "state": r["state"]} for r in pr["latestReviews"]],
        "reviewRequests": [r.get("login") or r.get("name") for r in pr["reviewRequests"]],
    }


def main():
    errors = []
    now = dt.datetime.now(dt.timezone.utc)
    team_cycles = cycles()
    active = {k: next(c for c in v if c["isActive"]) for k, v in team_cycles.items()}
    nxt = {k: next((c for c in v if c["isNext"]), None) for k, v in team_cycles.items()}
    start = min(c["startsAt"] for c in active.values())
    emails = [m["email"] for m in MEMBERS]
    open_types = ["backlog", "unstarted", "started", "triage"]

    current = issues({"cycle": {"id": {"in": [c["id"] for c in active.values()]}}})
    upcoming = issues({"cycle": {"id": {"in": [c["id"] for c in nxt.values() if c]}}})

    # Work outside the mobile cycles (members on other teams, or mobile issues with no cycle):
    # anything they finished since the cycle started, plus what they have in progress or review.
    outside = issues({
        "assignee": {"email": {"in": emails}},
        "or": [{"completedAt": {"gte": start}}, {"state": {"type": {"eq": "started"}}}],
    })
    in_cycles = {i["identifier"] for i in current + upcoming}
    outside = [i for i in outside if i["identifier"] not in in_cycles]

    prio = issues({
        "team": {"key": {"in": ALL_TEAMS}},
        "labels": {"parent": {"name": {"in": PRIO_GROUPS}}},
        "or": [{"state": {"type": {"in": open_types}}},
               {"completedAt": {"gte": (now - dt.timedelta(days=30)).isoformat()}}],
    })
    triage = issues({"team": {"key": {"in": ALL_TEAMS}}, "state": {"type": {"eq": "triage"}}})
    # High/Urgent customer issues nobody owns or has planned.
    orphans = issues({
        "team": {"key": {"in": ALL_TEAMS}},
        "labels": {"name": {"eq": "Customer Issue"}},
        "priority": {"gte": 1, "lte": 2},
        "state": {"type": {"in": ["backlog", "unstarted", "started"]}},
        "or": [{"assignee": {"null": True}}, {"cycle": {"null": True}}],
    })

    prs = {}
    for i in prio:
        if i["statusType"] in open_types:
            for url in i["prs"]:
                try:
                    prs[url] = pr_status(url)
                except Exception as e:  # recorded, reported in the post; never silently dropped
                    errors.append(f"gh pr view {url}: {e}")

    json.dump({
        "generatedAt": now.isoformat(),
        "members": MEMBERS,
        "cycles": {"current": active, "next": nxt},
        "currentCycleIssues": current,
        "nextCycleIssues": upcoming,
        "outsideCycleWork": outside,
        "prioritization": prio,
        "prioritizationPRs": prs,
        "triage": triage,
        "unownedHighPriorityCustomerIssues": orphans,
        "errors": errors,
    }, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
