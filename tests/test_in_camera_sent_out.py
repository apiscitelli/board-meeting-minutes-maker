# SPDX-License-Identifier: AGPL-3.0-or-later
"""Boards that never say "in camera": the public or staff are sent out, and called back in. Everything is made up."""

import pytest

from minutes import incamera

BEFORE = "Ann: The roof is leaking again.\nBob: I move we take the cheaper quote.\nCy: Second.\nAnn: Carried.\n"
AFTER = "\nBob: The gala is on the ninth.\nAnn: We're adjourned."
PRIVATE = "Bob: SECRET has to go.\nCy: So we wait and let SECRET come back to us?\nAnn: Yes."
SENT_OUT = ("Ann: Could I ask everyone who isn't a director to leave us now?\nJen: That's me.\n"
            "Ann: Thank you. Okay, they've gone.")


def _read(talk):
    text = incamera.by_sentence(BEFORE + talk + AFTER)
    found = incamera.find_sessions(text)
    return incamera.split(text, found.sessions)[0] if found.sessions else str(text), found


@pytest.mark.parametrize("start", [
    SENT_OUT,
    "Ann: I propose we exclude the press and public for the next item. Agreed?\nCy: Agreed.\n"
    "Ann: If visitors could make their way out, thank you.",
    "Cy: I'd like to move we meet without management present.\nBob: Second.\nAnn: In favour? Good.",
    "Ann: Carried. The meeting is closed to the public at 7:55 p.m.",
    "Ann: yeah lets um motion to go into closed\nCy: moved\nBob: seconded\nAnn: okay were in closed",
    "Cy: Can the directors have ten minutes on our own?\nAnn: Of course. Jen, would you mind?\nJen: Not at all.\n"
    "Ann: Okay, it's just the four directors now.",
])
def test_going_in(start):
    opened, found = _read(f"{start}\n{PRIVATE}\nAnn: We're back in open session.")
    assert "SECRET" not in opened and "roof" in opened and "gala" in opened
    assert len(found.sessions) == 1


@pytest.mark.parametrize("back", [
    "Ann: Staff may now rejoin us. Thank you for waiting.\nJen: Thank you.",
    "Ann: The meeting is reopened to the public at 8:20 p.m.",
    "Ann: I'll go get Jen.\nJen: Hi again.",
    "Ann: That concludes the confidential business.",
    "Ann: Jen, come back in for a moment.\nJen: Hi.\nBob: SECRET again.\nAnn: We're back in open session.",
])
def test_coming_back(back):
    opened, _ = _read(f"{SENT_OUT}\n{PRIVATE}\n{back}")
    assert "SECRET" not in opened and "gala" in opened


@pytest.mark.parametrize("talk", [
    "Bob: I have a conflict on the roof bids, so I'll step out.\nAnn: Any questions on the bids? No. All in favour? "
    "Carried.\nAnn: Cy, could you fetch Bob?\nBob: I'm back.",
    "Ann: Thank you for the presentation, Jen. You're welcome to stay or go.\nJen: I'll head out. Good night.",
    "Ann: Let's take ten minutes.\nAnn: Okay, everyone's back. The heating bill is next.",
    "Bob: The pool is closed to the public on Mondays, and staff are back on Tuesday.",
])
def test_ordinary_business(talk):
    _, found = _read(talk)
    assert not found.sessions and not found.unclear


@pytest.mark.parametrize("start,back", [
    ("Ann: Jen, could you give us about fifteen minutes?\nJen: Sure.\nAnn: All right, Jen has left the room.",
     "Ann: Bob, would you let Jen know she can come back?\nJen: Hi, everyone."),
    ("Ann: id like to ask staff to leave the meeting at this point so the board can meet on its own\nJen: okay",
     "Ann: cy could you bring the staff back in please\nCy: here they are"),
])
def test_casual_wordings(start, back):
    opened, found = _read(f"{start}\n{PRIVATE}\n{back}")
    assert "SECRET" not in opened and "gala" in opened
    assert found.unclear


def test_a_note_when_people_were_sent_out_and_nothing_shows_why():
    _, found = _read("Ann: Jen, would you mind stepping outside?\nJen: Sure.\nBob: The rent is late again.")
    assert found.unclear


def test_no_note_when_a_director_leaves_for_a_conflict():
    _, found = _read("Bob: I have a conflict on the roof.\nAnn: Then would you mind stepping outside, Bob?\nBob: Sure.\n"
                     "Ann: Questions on the bids? No. Carried.\nAnn: Cy, could you get Bob back in?\nBob: Hello again.")
    assert not found.sessions and not found.unclear
