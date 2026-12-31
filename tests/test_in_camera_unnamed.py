# SPDX-License-Identifier: AGPL-3.0-or-later
"""Boards that go private without calling it "in camera", and what speech-to-text makes of those words."""
import pytest

from minutes import incamera

OPENING = "Ann Lee: The roof is leaking.\nCy Orr: Again.\n"
PRIVATE = "\nBob Roy: The Volkov matter is serious.\nCy Orr: Volkov could sue us.\n"
CLOSING = "\nCy Orr: The gala is on the ninth."


def open_part(goes, returns):
    lines = incamera.by_sentence(OPENING + goes + PRIVATE + returns + CLOSING)
    found = incamera.find_sessions(lines)
    return (incamera.split(lines, found.sessions)[0] if found.sessions else lines), found


@pytest.mark.parametrize("goes, returns", [
    ("Ann Lee: Sam, Leila, could you give us the room for a bit?\nBob Roy: They've gone.",
     "Ann Lee: Sam and Leila have rejoined us."),
    ("Dee Fox: I'm pausing the recording here, folks.\nBob Roy: Good, because I didn't want this one on tape.",
     "Dee Fox: Recording's on again. Where were we?"),
    ("Bob Roy: Marta, could you leave us and take the laptop with you?\nAnn Lee: Thanks, Marta. Door's shut.",
     "Bob Roy: Marta, you can come in and start typing again."),
])
def test_two_signs_of_privacy_start_a_private_part_with_a_note(goes, returns):
    text, found = open_part(goes, returns)
    assert "Volkov" not in text
    assert "roof is leaking" in text and "gala is on the ninth" in text
    assert found.unclear


@pytest.mark.parametrize("goes, returns", [
    ("Bob Roy: The board now convenes in private to consider the report.",
     "Bob Roy: We've finished in private. We're reopening the public meeting."),
    ("Ann Lee: I now declare the meeting closed to the public.", "Ann Lee: I declare the meeting open to the public once more."),
    ("Dee Fox: ok were gonna go in to privet session now", "Dee Fox: ok parents are back privet session over"),
    ("Ann Lee: We are now in ink camera.", "Ann Lee: We're out of ink camera and back in open session."),
])
def test_other_names_and_misheard_words(goes, returns):
    text, _ = open_part(goes, returns)
    assert "Volkov" not in text
    assert "gala is on the ninth" in text


@pytest.mark.parametrize("said", [
    "Dee Fox: The recording stopped at the last meeting, so there's no tape.",
    "Bob Roy: Marta, could you leave us the keys on Friday?",
    "Ann Lee: Bob has a conflict, so could you step out for this one?\nBob Roy: Sure.\nCy Orr: He's gone.",
])
def test_one_sign_or_a_conflict_of_interest_is_not_going_private(said):
    lines = incamera.by_sentence(OPENING + said + "\nCy Orr: The heating bill went up." + CLOSING)
    assert not incamera.find_sessions(lines).sessions
