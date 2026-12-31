# SPDX-License-Identifier: AGPL-3.0-or-later
"""Marks typed into the transcript, and the note when no in-camera session was found."""
import pytest

from minutes import incamera

MEETING = ("Ann: The roof leaks. It's 7:20.\nBob: I'll call Jen.\n{}\nBob: SECRET has to go.\nCy: Sorry to see it.\n{}\n"
           "Ann: It's 7:40. The gala is on the ninth.")


def split(text):
    sentences = incamera.by_sentence(text)
    found = incamera.find_sessions(sentences)
    return incamera.split(sentences, found.sessions)[0], found


@pytest.mark.parametrize("start, end", [
    ("[In camera starts]", "[In camera ends]"), ("[IN CAMERA STARTS HERE]", "[in-camera session ended]."),
    ("[Start of in camera]", "[End of the in-camera part]"), ("Ann: Bye, Jen. [In camera begins]", "Ann: [In camera ends]"),
    ("Ann: We are now in camera.\n[In camera starts]", "[In camera ends]\nAnn: We're back in open session.")])
def test_marks_decide_where_the_session_is(start, end):
    text, found = split(MEETING.format(start, end))
    assert "SECRET" not in text and "Sorry" not in text and "gala" in text and "roof" in text
    assert "[" not in text and "\0" not in text
    assert [(s.start_time, s.end_time, s.no_return) for s in found.sessions] == [("7:20", "7:40", False)]
    assert not found.unclear


def test_a_missing_mark_keeps_things_private_or_asks():
    text, found = split(MEETING.format("[In camera starts]", ""))
    assert "SECRET" not in text and "gala" not in text and found.sessions[0].no_return
    _, found = split(MEETING.format("", "[In camera ends]"))
    assert found.unclear and not found.sessions


def test_words_only_said_are_not_marks():
    text, found = split("Ann: The policy on when in camera starts is on page 4.\nBob: The roof leaks.")
    assert "page 4" in text and not found.sessions
