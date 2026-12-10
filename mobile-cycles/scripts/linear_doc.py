#!/usr/bin/env python3
"""Read and write the Mobile Cycles Agenda, a Linear document with one section per meeting.

Usage:
  linear_doc.py check YYYY-MM-DD               exit 0 if there is no section for that date, 3 if there is
  linear_doc.py insert SECTION.md [--dry-run]  add the section at the top, then archive old sections

The document is a header (everything before the first dated section, in any form), then one
section per meeting, newest first. The newest is a plain `## YYYY-MM-DD ...` section, so everyone
sees it open. Older ones are collapsible (`+++ ## YYYY-MM-DD ...` to `+++`): `insert` folds them.
Linear can't nest collapsible sections, so a section must not contain a `+++` block.

Linear's API only replaces a document's whole content, so `insert` reads it, adds the section above
the newest one and writes it back. The document keeps its URL.

Sections past the newest KEEP_WEEKS move to an "Archive YYYY Qn" sub-document, newest first,
because Linear caps a document at 250,000 characters.

Needs $LINEAR_API_KEY (from ~/.zprofile).
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text())
DOC_ID = CONFIG["linear_agenda"]["document_id"]
KEEP_WEEKS = 8
MAX_CHARS = 250_000  # Linear rejects longer document content
SECTION_RE = re.compile(r"^(?:\+\+\+ )?## (\d{4}-\d{2}-\d{2})\b", re.M)
FENCE = "+++"
# A Markdown rewrite turns a person mention into plain "@handle" text. A profile URL turns it back.
MENTION_RE = re.compile(r"(?<![\w@./])@([a-z0-9][a-z0-9._-]*[a-z0-9])", re.I)


def fail(message: str) -> None:
    """Print an error and exit non-zero."""
    print(f"linear_doc.py: {message}", file=sys.stderr)
    sys.exit(1)


def gql(query: str, **variables: object) -> dict:
    """Run a Linear GraphQL query and return its data, failing on any error."""
    key = os.environ.get("LINEAR_API_KEY")
    if not key:
        fail("LINEAR_API_KEY is not set (source ~/.zprofile)")
    req = urllib.request.Request(
        "https://api.linear.app/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as err:
        fail(f"Linear HTTP {err.code}: {err.read().decode(errors='replace')[:2000]}")
    if body.get("errors"):
        fail(f"Linear GraphQL error: {json.dumps(body['errors'])[:2000]}")
    return body["data"]


# --- Pure functions (tested in test_linear_doc.py) ---------------------------------------------


def split(content: str) -> Tuple[str, List[Tuple[str, str]]]:
    """Split content into the header (everything before the first dated section) and (date, text) sections."""
    starts = [m.start() for m in SECTION_RE.finditer(content)]
    if not starts:
        return content.rstrip("\n") + "\n", []
    header, body = content[: starts[0]].rstrip("\n") + "\n", content[starts[0] :]
    bounds = [s - starts[0] for s in starts] + [len(body)]
    sections = [
        (SECTION_RE.match(body, s).group(1), body[s:e].strip("\n") + "\n")
        for s, e in zip(bounds, bounds[1:])
    ]
    return header, sections


def join(header: str, sections: List[Tuple[str, str]]) -> str:
    """Rebuild content from a header and sections."""
    return header + "".join("\n" + text for _, text in sections)


def quarter(date: str) -> str:
    """Return the archive title for a section date, e.g. "Archive 2026 Q4"."""
    year, month = int(date[:4]), int(date[5:7])
    return f"Archive {year} Q{(month - 1) // 3 + 1}"


def has_fence(text: str) -> bool:
    """Return whether text contains a `+++` line, i.e. a collapsible block of its own."""
    return any(line.startswith(FENCE) for line in text.splitlines())


def fold(section: str) -> str:
    """Return a section as a collapsible block. Leave it as is if it is folded or holds its own block."""
    body = section.strip("\n")
    if body.startswith(FENCE) or has_fence(body):  # Linear can't nest collapsible sections
        return body + "\n"
    return f"{FENCE} {body}\n\n{FENCE}\n"


def add_section(content: str, section: str) -> Tuple[str, Dict[str, List[Tuple[str, str]]]]:
    """Insert `section` at the top and return the new content plus sections to archive by title.

    The new section stays open and every older one is folded. Linear keeps a fold's open or closed
    state per viewer, so a plain section is the only way to show the current week to everyone.
    """
    m = SECTION_RE.match(section)
    if not m or section.startswith(FENCE):
        fail("the section must start with `## YYYY-MM-DD`")
    if has_fence(section):
        fail("the section contains a `+++` block; it would block folding it next week")
    header, sections = split(content)
    if any(date == m.group(1) for date, _ in sections):
        fail(f"the document already has a section for {m.group(1)}")
    if sections and sections[0][0] > m.group(1):
        fail(f"the document already has a newer section ({sections[0][0]})")
    sections = [(m.group(1), section.strip("\n") + "\n")] + [(d, fold(t)) for d, t in sections]
    archive: Dict[str, List[Tuple[str, str]]] = {}
    for date, text in sections[KEEP_WEEKS:]:
        archive.setdefault(quarter(date), []).append((date, text))
    return join(header, sections[:KEEP_WEEKS]), archive


def merge_archive(existing: str, moved: List[Tuple[str, str]], title: str) -> str:
    """Add moved sections to an archive document's content, newest first, skipping duplicates."""
    if existing.strip():
        header, sections = split(existing)
    else:
        header, sections = f"Sections of the Mobile Cycles Agenda moved here after {KEEP_WEEKS} weeks.\n", []
    have = {date for date, _ in sections}
    sections += [s for s in moved if s[0] not in have]
    sections.sort(key=lambda s: s[0], reverse=True)
    return join(header, sections)


def restore_mentions(content: str, handles: set) -> str:
    """Turn `@handle` text for workspace users back into profile links, which Linear renders as mentions."""
    def repl(m: re.Match) -> str:
        handle = m.group(1)
        if handle.lower() in handles:
            return f"https://linear.app/{CONFIG['linear_agenda']['workspace']}/profiles/{handle}"
        return m.group(0)

    return MENTION_RE.sub(repl, content)


# --- Linear I/O --------------------------------------------------------------------------------


def read(doc_id: str) -> Tuple[str, str]:
    """Return a document's content and updatedAt."""
    d = gql("query($id:String!){ document(id:$id){ content updatedAt } }", id=doc_id)["document"]
    return d["content"] or "", d["updatedAt"]


def write(doc_id: str, content: str) -> None:
    """Replace a document's content."""
    if len(content) > MAX_CHARS:
        fail(f"content is {len(content)} characters, over Linear's {MAX_CHARS} limit")
    gql("mutation($id:String!,$c:String!){ documentUpdate(id:$id, input:{content:$c}){ success } }", id=doc_id, c=content)


def handles() -> set:
    """Return every workspace user's lower-case display name."""
    out, after = set(), None
    while True:
        d = gql("query($a:String){ users(first:250, after:$a, includeDisabled:true){ nodes{ displayName } pageInfo{ hasNextPage endCursor } } }", a=after)["users"]
        out |= {u["displayName"].lower() for u in d["nodes"]}
        if not d["pageInfo"]["hasNextPage"]:
            return out
        after = d["pageInfo"]["endCursor"]


def archive_doc(title: str) -> Optional[dict]:
    """Return the agenda's archive sub-document with this title, if it exists."""
    nodes = gql(
        "query($p:ID!,$t:String!){ documents(filter:{parentDocument:{id:{eq:$p}}, title:{eq:$t}}){ nodes{ id url } } }",
        p=DOC_ID, t=title,
    )["documents"]["nodes"]
    if len(nodes) > 1:
        fail(f"more than one sub-document is titled {title!r}")
    return nodes[0] if nodes else None


def check(date: str) -> None:
    """Exit 3 if the agenda has a section for `date`, else 0."""
    _, sections = split(read(DOC_ID)[0])
    if any(d == date for d, _ in sections):
        print(f"section for {date} already exists")
        sys.exit(3)
    print(f"no section for {date}")


def insert(path: str, dry_run: bool) -> None:
    """Add the section, archive old sections, and write both documents."""
    section = Path(path).read_text()
    users = handles()
    content, updated = read(DOC_ID)
    new_content, archive = add_section(content, section)
    new_content = restore_mentions(new_content, users)
    if dry_run:
        print(f"would write {len(new_content)} characters; would archive {sum(map(len, archive.values()))} sections into {sorted(archive)}")
        return
    # Archive first: if the main write then fails, a section is in both places, never in neither.
    for title, moved in archive.items():
        doc = archive_doc(title)
        if doc:
            write(doc["id"], restore_mentions(merge_archive(read(doc["id"])[0], moved, title), users))
        else:
            gql(
                "mutation($i:DocumentCreateInput!){ documentCreate(input:$i){ success } }",
                i={"title": title, "parentDocumentId": DOC_ID, "content": restore_mentions(merge_archive("", moved, title), users)},
            )
        print(f"archived {len(moved)} section(s) into {title!r}")
    if read(DOC_ID)[1] != updated:
        fail("the agenda changed while the section was being prepared; run again")
    write(DOC_ID, new_content)
    print(f"inserted {SECTION_RE.match(section).group(1)}; the agenda now has {len(split(new_content)[1])} sections")


def main() -> None:
    """Dispatch the command line."""
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    if len(args) == 2 and args[0] == "check" and not dry_run:
        check(args[1])
    elif len(args) == 2 and args[0] == "insert":
        insert(args[1], dry_run)
    else:
        fail("usage: linear_doc.py check YYYY-MM-DD | insert SECTION.md [--dry-run]")


if __name__ == "__main__":
    main()
