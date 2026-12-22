# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recording timestamps are never meeting times (all made-up meetings)."""

import re
from pathlib import Path

import pytest

from minutes import checks, incamera
from minutes.pipeline import MeetingInfo
from minutes.readers import read_document
from minutes.transcripts import join_pieces, normalize_transcript, strip_timestamps

FIXTURES = Path(__file__).parent / "fixtures"
# Anything that still looks like a recording position after tidying.
LEFTOVER = re.compile(r"\d{1,2}:\d{2}(?::\d{2}|[.,]\d{3})|-->|\[\s*\d{1,2}:\d{2}|\(\s*\d{1,2}:\d{2}\s*\)")


@pytest.mark.parametrize("line, expected", [
    ("[00:01:02] Maria Lopez: Let's begin.", "Maria Lopez: Let's begin."),
    ("00:01:02 Let's begin.", "Let's begin."),
    ("(0:15) Let's begin.", "Let's begin."),
    ("[0:15] Let's begin.", "Let's begin."),
    ("[00:00:01.000 --> 00:00:04.000] Let's begin.", "Let's begin."),
    ("00:00:01,000 --> 00:00:04,000 Let's begin.", "Let's begin."),
    ("1:02:03 - Let's begin.", "Let's begin."),
    ("[00:01:02]: Let's begin.", "Let's begin."),
])
def test_leading_timestamps_go(line, expected):
    assert strip_timestamps(line) == expected


@pytest.mark.parametrize("line", ["[00:01:02]", "00:01:02", "(0:15)", "00:50.000 --> 01:33.620",
                                  "  [00:00:01.000 --> 00:00:04.000]  ", "1:02:03.500"])
def test_timestamp_only_lines_go(line):
    assert strip_timestamps(f"Before.\n{line}\nAfter.") == "Before.\nAfter."


@pytest.mark.parametrize("line", [
    "We're going in camera at 8:15.",
    "Okay everyone, it's 7:30, I move that we approve the budget.",
    "7:30, so let's call the meeting to order.",  # a Vibe piece can start with a time said aloud
    "7:30 is when we start.",
    "Ana Reyes: It's 8:05, we're back in open session.",
    "The vote was 5-3.",
])
def test_times_said_aloud_stay(line):
    assert strip_timestamps(line) == line


def test_in_camera_time_said_in_a_sentence_still_counts():
    text = normalize_transcript("[00:41:10] Let's move in camera. We're going in camera at 8:15.\n"
                                "[00:42:00] The coordinator's contract is up for renewal.\n"
                                "[00:58:30] We're back in open session at 8:40.")
    session = incamera.find_sessions(text).sessions[0]
    assert (session.start_time, session.end_time) == ("8:15", "8:40")


def test_timestamps_alone_give_no_meeting_times():
    raw = ("[00:00:04] Let's call the meeting to order.\n"
           "[00:00:09] I move we approve the agenda. Second. Carried.\n"
           "[00:45:00] Can I have a motion to move in camera? So moved. We are now in camera.\n"
           "[00:46:12] The coordinator's contract is up for renewal.\n"
           "[01:10:00] Motion to come out of camera? So moved. We're back in open session.\n"
           "[01:20:30] Motion to adjourn? So moved. We're adjourned.")
    text = normalize_transcript(raw)
    assert not LEFTOVER.search(text)
    session = incamera.find_sessions(text).sessions[0]
    assert (session.start_time, session.end_time) == ("", "")
    assert incamera.times_sentence(session) == (f"The board met in camera from {incamera.TIME_TBC} "
                                                f"to {incamera.TIME_TBC}.")
    info = MeetingInfo()
    checks.fill_recorder_and_start(info, checks._Lines(join_pieces(text), unlabelled=True))
    assert info.called_to_order_time == ""  # shown as [to be confirmed]


@pytest.mark.parametrize("path", sorted((FIXTURES / "variants").glob("*.timestamped.txt"))
                         + [FIXTURES / "vibe" / name for name in
                            ("timestamps.txt", "default.srt", "default.docx", "default.txt")],
                         ids=lambda p: p.name)
def test_no_timestamp_survives_or_becomes_a_meeting_time(path):
    text = normalize_transcript(read_document(path))
    assert not LEFTOVER.search(text)
    # The same words with the timing lines simply deleted must give exactly the same times.
    plain = "\n".join(line for line in read_document(path).split("\n")
                      if not re.match(r"^\s*(?:\d+|\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->.*)\s*$", line))
    found, expected = join_pieces(text), join_pieces(normalize_transcript(plain))
    assert found == expected
    a, b = incamera.find_sessions(found).sessions, incamera.find_sessions(expected).sessions
    assert [(s.start_time, s.end_time) for s in a] == [(s.start_time, s.end_time) for s in b]
    info_a, info_b = MeetingInfo(), MeetingInfo()
    checks.fill_recorder_and_start(info_a, checks._Lines(found, unlabelled=True))
    checks.fill_recorder_and_start(info_b, checks._Lines(expected, unlabelled=True))
    assert info_a.called_to_order_time == info_b.called_to_order_time


def test_vibe_timestamped_text_keeps_its_words():
    text = normalize_transcript(read_document(FIXTURES / "vibe" / "timestamps.txt"))
    assert "it's 7:05" in text and "Meeting adjourned at 7:05." in text


@pytest.mark.parametrize("path", [p for p in sorted((FIXTURES / "synthetic").glob("*"))
                                  if p.suffix in (".txt", ".docx") and "agenda" not in p.name
                                  and p.name != "terms.txt"]
                         + sorted((FIXTURES / "in_camera").glob("*transcript.txt")),
                         ids=lambda p: p.name)
def test_transcripts_without_timestamps_are_unchanged(path):
    raw = read_document(path)
    assert strip_timestamps(raw) == raw


def test_meeting_times_nobody_said_are_left_out():
    from minutes.checks import drop_unsaid_times, times_said
    from minutes.pipeline import MeetingInfo

    transcript = ("Marta: Okay, it's seven o'clock, let's get going.\n"
                  "Gus: I move we adjourn.\nMarta: Thank you, Gus. We're adjourned at seven twenty.")
    assert times_said(transcript) == {"7:00", "7:20"}
    info = MeetingInfo(called_to_order_time="7:00 p.m.", adjourned_time="7:22 p.m.")
    assert drop_unsaid_times(info, transcript) == 1
    assert (info.called_to_order_time, info.adjourned_time) == ("7:00 p.m.", "")
    # Digits count, and so do 24-hour times for the same clock time.
    info = MeetingInfo(called_to_order_time="19:05", adjourned_time="7:50")
    assert drop_unsaid_times(info, "It's 7:05, let's start. ... Meeting adjourned at 7:50.") == 0
    # Text that isn't a clock time is left alone.
    info = MeetingInfo(adjourned_time="after the vote")
    assert drop_unsaid_times(info, "We adjourned after the vote.") == 0


def test_lets_get_going_starts_the_meeting():
    from minutes.checks import _START
    assert _START.search("Okay, it's seven o'clock, let's get going.")
