"""Tests for linear_doc.py's pure functions. Run: python3 -m pytest scripts/test_linear_doc.py"""

import pytest

import linear_doc as ld

HEADER = "### Meeting details\n\n* Owner: Amit\n\n---\n"


def section(date: str, body: str = "* x") -> str:
    return f"## {date} · W1 → W2\n\n{body}\n"


def folded(date: str, body: str = "* x") -> str:
    return f"+++ ## {date} · W1 → W2\n\n{body}\n\n+++\n"


def doc(*dates: str) -> str:
    return ld.join(HEADER, [(d, folded(d)) for d in dates])


def test_split_round_trips():
    content = doc("2026-12-07", "2026-11-30")
    header, sections = ld.split(content)
    assert header == HEADER
    assert [d for d, _ in sections] == ["2026-12-07", "2026-11-30"]
    assert ld.join(header, sections) == content


def test_split_keeps_subheadings_inside_a_section():
    text = section("2026-12-07", "### Team\n\n* **Amit**\n  * Done: a\n\n### Notes\n\n* ")
    _, sections = ld.split(HEADER + "\n" + text)
    assert sections == [("2026-12-07", text)]


def test_split_accepts_a_folded_header():
    header = "+++ ### Meeting details\n\n* Owner: Amit\n\n---\n\n+++\n"
    content = ld.join(header, [("2026-12-07", folded("2026-12-07"))])
    assert ld.split(content) == (header, [("2026-12-07", folded("2026-12-07"))])
    new, _ = ld.add_section(content, section("2026-12-14"))
    assert new == header + "\n" + section("2026-12-14") + "\n" + folded("2026-12-07")


def test_split_of_a_document_without_sections():
    assert ld.split(HEADER) == (HEADER, [])


def test_add_section_goes_on_top_and_keeps_old_text_exactly():
    content = doc("2026-12-07", "2026-11-30")
    new, archive = ld.add_section(content, section("2026-12-14"))
    assert new == HEADER + "\n" + section("2026-12-14") + content[len(HEADER):]
    assert archive == {}


def test_add_section_rejects_duplicate_date():
    with pytest.raises(SystemExit):
        ld.add_section(doc("2026-12-07"), section("2026-12-07"))


def test_add_section_archives_past_keep_weeks_by_quarter():
    dates = ["2027-01-25", "2027-01-18", "2027-01-11", "2027-01-04", "2026-12-28",
             "2026-12-21", "2026-12-14", "2026-12-07", "2026-11-30"]
    new, archive = ld.add_section(doc(*dates), section("2027-02-01"))
    _, kept = ld.split(new)
    assert [d for d, _ in kept] == ["2027-02-01"] + dates[:7]
    assert {t: [d for d, _ in s] for t, s in archive.items()} == {"Archive 2026 Q4": ["2026-12-07", "2026-11-30"]}


def test_merge_archive_creates_header_and_skips_duplicates():
    first = ld.merge_archive("", [("2026-11-30", section("2026-11-30"))], "Archive 2026 Q4")
    again = ld.merge_archive(first, [("2026-12-07", section("2026-12-07")), ("2026-11-30", section("2026-11-30"))], "Archive 2026 Q4")
    assert [d for d, _ in ld.split(again)[1]] == ["2026-12-07", "2026-11-30"]


def test_quarter():
    assert ld.quarter("2026-12-07") == "Archive 2026 Q4"
    assert ld.quarter("2027-01-04") == "Archive 2027 Q1"


def test_restore_mentions_only_touches_known_handles():
    text = "* @akshay.sharma ping, mail amit@nutrient.io, @nobody, see @akshay.sharma."
    out = ld.restore_mentions(text, {"akshay.sharma"})
    assert out == ("* https://linear.app/nutrient/profiles/akshay.sharma ping, mail amit@nutrient.io, @nobody, "
                   "see https://linear.app/nutrient/profiles/akshay.sharma.")


def test_split_reads_unfolded_sections_too():
    _, sections = ld.split(HEADER + "\n" + folded("2026-12-07") + "\n" + section("2026-11-30"))
    assert [d for d, _ in sections] == ["2026-12-07", "2026-11-30"]


def test_section_with_its_own_collapsible_is_rejected():
    with pytest.raises(SystemExit):
        ld.add_section(doc("2026-12-07"), section("2026-12-14", "+++ Triage\n\n* a\n\n+++"))


def test_new_week_stays_open_and_last_week_is_folded():
    content = ld.join(HEADER, [("2026-12-07", section("2026-12-07")), ("2026-11-30", folded("2026-11-30"))])
    new, _ = ld.add_section(content, section("2026-12-14"))
    assert new == ld.join(HEADER, [("2026-12-14", section("2026-12-14")),
                                   ("2026-12-07", folded("2026-12-07")),
                                   ("2026-11-30", folded("2026-11-30"))])


def test_old_week_with_its_own_collapsible_is_left_open():
    old = section("2026-11-30", "+++ Triage\n\n* a\n\n+++")
    new, _ = ld.add_section(ld.join(HEADER, [("2026-11-30", old)]), section("2026-12-07"))
    assert new == ld.join(HEADER, [("2026-12-07", section("2026-12-07")), ("2026-11-30", old)])


def test_older_week_than_the_newest_is_rejected():
    with pytest.raises(SystemExit):
        ld.add_section(doc("2026-12-07"), section("2026-11-30"))


def test_already_folded_input_is_rejected():
    with pytest.raises(SystemExit):
        ld.add_section(doc("2026-12-07"), folded("2026-12-14"))
