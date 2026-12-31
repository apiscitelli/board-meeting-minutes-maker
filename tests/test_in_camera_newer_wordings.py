# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wordings that let private words into the open part before 31 Dec 2026. All meetings are made up."""

import pytest

from minutes import incamera

BEFORE = "Ann: The roof is leaking again.\nBob: I move we take the cheaper quote.\nCy: Second.\nAnn: Carried.\n"
AFTER = "\nBob: The gala is on the ninth.\nAnn: We're adjourned."


def _open_part(start, back):
    text = incamera.by_sentence(BEFORE + start + "\nBob: SECRET has to go.\n" + back + AFTER)
    found = incamera.find_sessions(text)
    return incamera.split(text, found.sessions)[0] if found.sessions else str(text), found


@pytest.mark.parametrize("start", [
    "Ann: Would someone move that we meet in closed session?\nCy: So moved.\nBob: Second.\nAnn: Carried.",
    "Ann: I'll need a mover to take us in camera.\nCy: I'll move it.\nBob: Second.\nAnn: All in favour? Carried.",
    "Ann: I'm closing the meeting to the public at this point. Guests, thank you.",
    "Ann: Could I have a motion?\nBob: I move that we go in camera.\nCy: Seconded.\n"
    "Ann: All agreed? Okay. Door's shut, it's seven forty-six.",
])
def test_going_in(start):
    opened, found = _open_part(start, "Ann: We're back in open session.")
    assert "SECRET" not in opened and "roof" in opened and "gala" in opened
    assert len(found.sessions) == 1 and not found.sessions[0].no_return


@pytest.mark.parametrize("back", [
    "Ann: This is an open session again.",
    "Ann: The closed session is now complete.",
    "Ann: I'm calling the public meeting back to order.",
    "Bob: I move we go back into open session.\nCy: Second, and then I've got to run.\nAnn: In favour? Good. It's 8:09.",
])
def test_coming_back(back):
    opened, found = _open_part("Ann: We're now in camera.", back)
    assert "SECRET" not in opened and "gala" in opened
    assert not found.sessions[0].no_return


def test_time_is_found_after_the_vote_to_come_out():
    _, found = _open_part("Ann: We're now in camera.", "Bob: I move we go back to open session.\nCy: Second.\n"
                          "Ann: All agreed. We're in open session again at 6:19.")
    assert found.sessions[0].end_time == "6:19"


def test_a_seconder_who_says_more_keeps_it_private():
    opened, _ = _open_part("Ann: We're now in camera.", "Bob: I move we go back into open session.\n"
                           "Cy: Second, and tell Gadsby the offer stands.\nAnn: In favour? Good.")
    assert "Gadsby" not in opened


@pytest.mark.parametrize("words", [
    "Ann: Tonight it's reports, then the picnic, then in camera.",
    "Bob: I move we go into closed session.\nAnn: Is there a seconder? No seconder. The motion fails.",
])
def test_not_going_in(words):
    text = incamera.by_sentence(BEFORE + words + AFTER)
    assert not incamera.find_sessions(text).sessions


def test_a_time_with_a_hyphen():
    _, found = _open_part("Ann: We're now in camera. It's eight-sixteen.", "Ann: We're back in open session at 8:29.")
    assert (found.sessions[0].start_time, found.sessions[0].end_time) == ("8:16", "8:29")
