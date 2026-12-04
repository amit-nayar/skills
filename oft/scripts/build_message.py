#!/usr/bin/env python3
"""Turn a small text outline into a Slack Block Kit rich_text payload for an OFT post.

Usage:
    build_message.py OUTLINE.md CHANNEL_ID > payload.json
    build_message.py OUTLINE.md CHANNEL_ID --preview      # print the rendered text instead
    build_message.py SHORT.md CHANNEL_ID --summary        # the short parent post (see below)
    build_message.py OUTLINE.md CHANNEL_ID --thread-ts TS # post as a reply in the thread of TS

Outline format (Markdown subset):

    Out for yesterday:

    ## Release 11.7.0
    - Backported the five queued fixes onto the release branch [PR](https://github.com/PSPDFKit/PSPDFKit/pull/58726) · [Thread](https://pspdfkit.slack.com/archives/C.../p...)
      - Sub-bullet: a finding, decision, blocker or next step

    ## Sepia page appearance
    - Reworked the tone to match iOS [PR](https://github.com/PSPDFKit/PSPDFKit/pull/58678) **RTR**

Rules:
- First non-empty line is the header label (rendered bold).
- `## Name` starts a section (bold header with a blank line before it). Omit sections for a flat list.
- `- ` starts a bullet; two leading spaces (`  - `) make it a sub-bullet.
- Inline: `[label](url)` link, `` `code` `` code style, `**text**` bold.

Link checks (stderr):
- A top-level bullet in a `Discussions` section without a `[Thread](https://<team>.slack.com/archives/...)`
  link is an error: the post is not built.
- Any other top-level bullet with no link at all prints a warning: look for its related thread.

--summary (the short, handwritten-style parent post):
- No link checks: a summary bullet usually has no link.
- Sub-bullets are an error, and so are more than SUMMARY_MAX_BULLETS bullets outside a `## Today` section.
"""
import json
import re
import sys

INLINE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)|`([^`]+)`|\*\*([^*]+)\*\*")


def inline(text):
    els, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            els.append({"type": "text", "text": text[pos:m.start()]})
        if m.group(1):
            els.append({"type": "link", "url": m.group(2), "text": m.group(1)})
        elif m.group(3):
            els.append({"type": "text", "text": m.group(3), "style": {"code": True}})
        else:
            els.append({"type": "text", "text": m.group(4), "style": {"bold": True}})
        pos = m.end()
    if pos < len(text):
        els.append({"type": "text", "text": text[pos:]})
    return els


def section(*els):
    return {"type": "rich_text_section", "elements": list(els)}


def bold(text):
    return {"type": "text", "text": text, "style": {"bold": True}}


def plain(text):
    return {"type": "text", "text": text}


SUMMARY_MAX_BULLETS = 5

SLACK_THREAD = re.compile(r"\[Thread\]\(https://[\w-]+\.slack\.com/archives/")


def check_links(section_name, text):
    if section_name and section_name.lower() == "discussions":
        if not SLACK_THREAD.search(text):
            return "error", f"Discussions bullet has no [Thread](slack permalink) link: {text!r}"
    elif "](" not in text:
        return "warning", f"bullet has no link; add its related Slack thread if one exists: {text!r}"
    return None, None


def build(outline, summary=False):
    lines = [l.rstrip() for l in outline.splitlines()]
    lines = [l for l in lines if l.strip()]
    header, body = lines[0].strip(), lines[1:]

    elements = []
    pending_header = [bold(header)]          # first section carries the label and maybe the first header
    current = None                            # current rich_text_list (indent 0 or 1)
    section_name = None
    errors = []
    summary_bullets = 0

    def flush_header():
        nonlocal pending_header
        if pending_header:
            elements.append(section(*pending_header))
            pending_header = None

    def add_item(indent, text):
        nonlocal current
        flush_header()
        if current is None or current["indent"] != indent:
            current = {"type": "rich_text_list", "style": "bullet", "indent": indent, "elements": []}
            elements.append(current)
        current["elements"].append(section(*inline(text)))

    for raw in body:
        if raw.startswith("## "):
            name = raw[3:].strip()
            section_name = name
            current = None
            if pending_header is not None:      # header label + first section share one block
                pending_header += [plain("\n\n"), bold(name), plain("\n")]
            else:
                elements.append(section(plain("\n"), bold(name), plain("\n")))
        elif raw.lstrip().startswith("- "):
            indent = 1 if raw.startswith("  ") else 0
            text = raw.lstrip()[2:].strip()
            if summary:
                if indent:
                    errors.append(f"summary posts have no sub-bullets: {text!r}")
                elif (section_name or "").lower() != "today":
                    summary_bullets += 1
            elif indent == 0:
                level, message = check_links(section_name, text)
                if level == "error":
                    errors.append(message)
                elif level:
                    print(f"warning: {message}", file=sys.stderr)
            add_item(indent, text)
        else:
            raise SystemExit(f"unrecognised line: {raw!r}")
    flush_header()
    if summary_bullets > SUMMARY_MAX_BULLETS:
        errors.append(f"summary has {summary_bullets} bullets; keep it to {SUMMARY_MAX_BULLETS}, one per workstream")
    if errors:
        raise SystemExit("\n".join(f"error: {e}" for e in errors))
    return elements, header


def preview(elements, include_urls=False):
    def render(sec):
        return "".join(
            e["text"] if e["type"] != "link" else
            (f"{e['text']} ({e['url']})" if include_urls else f"<{e['text']}>")
            for e in sec["elements"]
        )
    out = []
    for e in elements:
        if e["type"] == "rich_text_section":
            out.append(render(e).rstrip("\n") + "\n")
        else:
            for item in e["elements"]:
                out.append(("    ◦ " if e["indent"] else "• ") + render(item) + "\n")
    return "".join(out)


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    outline = open(sys.argv[1]).read()
    elements, _ = build(outline, summary="--summary" in sys.argv)
    if "--preview" in sys.argv:
        print(preview(elements))
        return
    payload = {
        "channel": sys.argv[2],
        "text": preview(elements, include_urls=True).rstrip(),
        "blocks": [{"type": "rich_text", "elements": elements}],
    }
    if "--thread-ts" in sys.argv:
        index = sys.argv.index("--thread-ts") + 1
        if index >= len(sys.argv) or not re.fullmatch(r"\d+\.\d+", sys.argv[index]):
            raise SystemExit("--thread-ts needs the parent message's ts, e.g. 1795769291.604889")
        payload["thread_ts"] = sys.argv[index]
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
