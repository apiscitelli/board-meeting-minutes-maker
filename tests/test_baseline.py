# SPDX-License-Identifier: AGPL-3.0-or-later
"""Checks the baseline tool's scoring against an answer key."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from baseline import score  # noqa: E402
from minutes.pipeline import ActionItem, MeetingInfo, Minutes, Motion, Section  # noqa: E402

KEY = json.loads((ROOT / "tests/fixtures/synthetic/finance_committee.key.json").read_text())


def perfect_minutes():
    section = Section(number="", title="Reserve Fund Investment")
    section.motions = [Motion("That the committee recommend investing $70,000 of the reserve in a GIC ladder",
                              "Robert Fontaine", "Sam Osei", "Carried")]
    section.action_items = [
        ActionItem("Bring the recommendation to the November board meeting", "Grace Liu"),
        ActionItem("Write a one-page summary for the board package", "Robert Fontaine", "November 9"),
        ActionItem("Prepare the draft budget", "Jennifer", "January 15"),
        ActionItem("Book a committee meeting for the week of January 19", "Grace Liu"),
        ActionItem("Draft the audit RFP", "Jennifer", "end of November"),
    ]
    info = MeetingInfo(chair="Grace Liu", recorder="Grace Liu", called_to_order_time="12:05 p.m.",
                       adjourned_time="12:58 p.m.", present=["Grace Liu", "Robert Fontaine", "Sam"],
                       guests=["Jennifer (staff)"])
    return Minutes("", "Finance Committee", info, [section], used_agenda=False)


def test_perfect_minutes_score_100():
    result = score(perfect_minutes(), KEY, "Minutes text")
    assert result["percent"] == 100, result["failed"]


def test_mistakes_are_caught():
    minutes = perfect_minutes()
    minutes.sections[0].motions[0].seconded_by = "Grace Liu"
    minutes.sections[0].motions[0].result = "Defeated"
    minutes.sections[0].motions.append(Motion("That staff buy new chairs", "", "", "Carried"))  # invented
    minutes.info.regrets = ["Tyler"]
    result = score(minutes, KEY, "Speaker 2 said hello")
    failed = " | ".join(result["failed"])
    assert "Motion seconder" in failed and "Motion result" in failed
    assert "No one wrongly listed in regrets" in failed
    assert "Nothing in the minutes that must not be there" in failed
    assert result["extra_motions"] == ["That staff buy new chairs"]


def test_terms_file_has_names_and_acronyms_sections():
    import baseline
    assert baseline.read_terms_file(baseline.TERMS_TEMPLATE) == ("", "")
    text = baseline.TERMS_TEMPLATE + "\n".join([
        "NAMES:", "Ana Ruiz", "Oakline Fencing", "", "ACRONYMS:", "GFC = Garden Fence Committee", "AGM"])
    assert baseline.read_terms_file(text) == ("Ana Ruiz, Oakline Fencing", "GFC = Garden Fence Committee, AGM")
    assert baseline.read_terms_file("Old Style Name\nAnother") == ("Old Style Name, Another", "")


def test_acronyms_reach_the_model():
    from minutes import prompts
    note = prompts.known_names_note(["Ana Ruiz"], "Oakline Fencing", "GFC = Garden Fence Committee")
    assert "Oakline Fencing" in note and "GFC = Garden Fence Committee" in note
    assert "Acronyms" not in prompts.known_names_note([], "Oakline Fencing", "")


def test_same_acronym_with_two_meanings_is_combined_and_flagged():
    from minutes import prompts
    listed, ambiguous = prompts.group_acronyms(
        "CC = Community Council; GFC = Garden Fence Committee, cc = Credit Committee, CC = community council, AGM")
    assert listed == ["CC = Community Council or Credit Committee", "GFC = Garden Fence Committee", "AGM"]
    assert ambiguous == ["CC"]
    note = prompts.known_names_note([], "", "CC = Community Council, CC = Credit Committee, GFC = Garden Fence Committee")
    assert "CC = Community Council or Credit Committee" in note
    assert "more than one meaning in this organization: CC." in note
    assert "Never spell them out" in note


def test_unique_acronyms_are_not_flagged():
    from minutes import prompts
    note = prompts.known_names_note([], "", "GFC = Garden Fence Committee, AGM")
    assert "GFC = Garden Fence Committee, AGM" in note
    assert "more than one meaning" not in note
    assert "keep it in full" in note


def test_in_camera_document_checks():
    key = {"in_camera_includes": [["Motion in camera", ["warning", "course"]]]}
    empty = Minutes("", "Board of Directors", MeetingInfo(), [], used_agenda=False)
    ok = score(empty, key, "", False, "A written warning and the course were approved.")
    assert ok["failed"] == []
    missing = score(empty, key, "", False, "")
    assert "Separate in-camera document made" in missing["failed"]
    assert "Motion in camera" in missing["failed"]


def test_sensitive_flag_checks():
    key = {"sensitive_expected": [["Salary flagged", ["salary"]]], "sensitive_not_expected": ["gala"]}
    data = {"motions": [], "actions": [], "present": [], "regrets": [], "guests": [], "sections": [],
            "chair": "", "recorder": "", "date": "", "called_to_order": "", "adjourned": "", "quorum": "",
            "sensitive_flagged": ["4. Executive Director's Salary"]}
    assert score(data, key, "", True)["failed"] == []
    data["sensitive_flagged"] = ["10. Spring Fundraising Gala"]
    failed = score(data, key, "", True)["failed"]
    assert "Salary flagged" in failed and "Not flagged as sensitive: gala" in failed


def test_variants_are_found_and_scored_against_the_original_key():
    from baseline import find_meetings
    from make_transcript_variants import make_all

    variants = ROOT / "tests" / "fixtures" / "variants"
    meetings = {m["name"]: m for m in find_meetings(variants)}
    synthetic = {p.name[: -len(".key.json")] for p in (ROOT / "tests/fixtures/synthetic").glob("*.key.json")}
    assert set(meetings) == {f"{n}.{v}" for n in synthetic for v in ("unlabelled", "speakers", "timestamped")}
    assert not any("attendees" in name for name in meetings)
    original = json.loads((ROOT / "tests/fixtures/synthetic/garden_board.key.json").read_text())
    assert meetings["garden_board.unlabelled"]["key"] == original
    # The committed variants are exactly what the tool makes today.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        fresh = make_all(output=Path(tmp) / "v")
        assert sorted(p.name for p in fresh) == sorted(p.name for p in variants.iterdir())
        for p in fresh:
            # Line endings may differ on Windows checkouts (terms.txt is copied as it is).
            assert p.read_bytes().replace(b"\r\n", b"\n") == (variants / p.name).read_bytes().replace(b"\r\n", b"\n"), p.name


def test_unlabelled_variant_looks_like_vibe():
    text = (ROOT / "tests/fixtures/variants/garden_board.unlabelled.txt").read_text()
    pieces = text.strip().split("\n\n")
    assert "Marta Lindqvist:" not in text and "\n" not in pieces[0]
    sizes = [len(p.split()) for p in pieces]
    assert sum(5 <= s <= 12 for s in sizes) / len(sizes) > 0.8
    assert any(p.startswith("- ") for p in pieces)
    assert sum(not p.rstrip().endswith((".", "?", "!")) for p in pieces) / len(pieces) > 0.3


def test_speakers_variant_is_consistent():
    text = (ROOT / "tests/fixtures/variants/finance_committee.speakers.txt").read_text()
    labels = [line.split(":")[0] for line in text.splitlines()]
    assert all(re.fullmatch(r"Speaker \d+", lab) for lab in labels)
    assert labels[0] == "Speaker 1"
