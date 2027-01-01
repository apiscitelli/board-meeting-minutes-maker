# SPDX-License-Identifier: AGPL-3.0-or-later
"""Words that only sound like coming back from in camera mustn't let private talk into the open part."""

import pytest

from minutes import incamera

START = "Ann Lee: Welcome, everyone.\nDee Fox: The building needs work.\nBob Roy: It does.\n"


def _open_part(talk: str) -> tuple[str, incamera.Detection]:
    lines = incamera.by_sentence(START + talk)
    found = incamera.find_sessions(lines)
    return (incamera.split(lines, found.sessions)[0] if found.sessions else str(lines)), found


@pytest.mark.parametrize("said", [
    "Bob Roy: She told me about her diagnosis. That's the confidential part.",
    "Ann Lee: Everyone has a folder. That's the confidential papers.",
    "Bob Roy: We've finished the confidential report on the complaint.",
    "Ann Lee: One at a time. I'm calling the meeting back to order.",
    "Ann Lee: Short break.\nAnn Lee: The board has reconvened.",
    "Bob Roy: How long will this take? The press and public can come back at nine.",
    "Bob Roy: Then the press and the public may return.",
    "Omar Diaz: Ex camera operator Jeff is suing us.",
])
def test_a_plain_return_later_counts_for_more(said):
    shown, _ = _open_part(f"Ann Lee: Let's go in camera.\n{said}\nOmar Diaz: SECRET salary.\n"
                          "Ann Lee: We're back in open session.\nBob Roy: The fair is on the ninth.")
    assert "SECRET" not in shown
    assert "ninth" in shown


@pytest.mark.parametrize("said, is_over", [
    ("Ann Lee: The board has reconvened.", False),
    ("Ann Lee: One at a time. I'm calling the meeting back to order.", False),
    ("Bob Roy: That's the confidential part.", False),
    ("Ann Lee: That's it for the confidential items.", True),
    ("Ann Lee: Okay, that's the confidential stuff. Item nine, the fair.", True),
    ("Ann Lee: We've finished the confidential report. Next, item nine.", True),
    ("Ann Lee: The press and public may now return.", True),
])
def test_without_a_plain_return_it_ends_only_when_the_words_or_the_next_item_say_so(said, is_over):
    shown, found = _open_part(f"Ann Lee: Let's go in camera.\nOmar Diaz: The salary is settled.\n{said}\n"
                              "Bob Roy: The fair is on the ninth.")
    assert ("ninth" in shown) is is_over
    assert "salary" not in shown
    assert found.unclear


@pytest.mark.parametrize("what, is_private", [
    ("our discussion of the staff matter", True), ("this item", True),
    ("the following part of the meeting", True), ("the meeting", True), ("the pool", False),
])
def test_the_public_is_excluded_from_a_discussion_or_from_the_pool(what, is_private):
    shown, _ = _open_part(f"Ann Lee: Can I have a motion to exclude the public from {what}?\nBob Roy: So moved.\n"
                          "Omar Diaz: Second.\nAnn Lee: Carried.\nOmar Diaz: SECRET salary.\nAnn Lee: We're adjourned.")
    assert ("SECRET" not in shown) is is_private


@pytest.mark.parametrize("said", [
    "I'd like to close this part of the meeting by thanking Dee.",
    "I'd like to close this part of the meeting with a thank you.",
    "The board is not willing to exclude the public from the pool.",
])
def test_ordinary_business_stays_open(said):
    _, found = _open_part(f"Ann Lee: {said}\nOmar Diaz: The fair is on the ninth.\nAnn Lee: We're adjourned.")
    assert not found.sessions


@pytest.mark.parametrize("what", [
    "the discussion of property matters", "the discussion on parking", "the session on property",
    "the discussion of office staffing", "the building discussion", "the conversation about the lawsuit",
    "discussing the lawsuit", "what follows", "this point on", "the next item", "this property item", "the rest of the meeting",
])
def test_the_public_can_be_excluded_from_a_discussion_about_a_place(what):
    shown, _ = _open_part(f"Ann Lee: Can I have a motion to exclude the public from {what}?\nBob Roy: So moved.\n"
                          "Omar Diaz: Second.\nAnn Lee: Carried.\nDee Fox: SECRET offer.\nAnn Lee: We're adjourned.")
    assert "SECRET" not in shown


@pytest.mark.parametrize("said", [
    "We can't exclude the public from the fair.", "Should we exclude the public from voting on the mural?",
    "I think we should exclude the public from the volunteer dinner.",
    "I think we should exclude the public from the silent auction items.",
    "I move that we exclude the public from the Tuesday skating session.",
    "We'd exclude the public from the craft room on Mondays.", "We exclude the public from part of the parking lot.",
    "I move that we exclude the public from the members' sale.",
])
def test_excluding_the_public_from_an_event_is_not_going_in_camera(said):
    shown, found = _open_part(f"Ann Lee: {said}\nDee Fox: Second.\nAnn Lee: Carried.\nBob Roy: The fair is on the ninth.")
    assert "ninth" in shown and not found.sessions


@pytest.mark.parametrize("weak", [
    "That's the confidential part.\nBob Roy: I didn't know that.\nDee Fox: The cook wants to move on.",
    "We've finished with the confidential report on the complaint. Now the salary.",
    "That's it for the private stuff, now the lawyer's letter.",
    "We'll vote on this and then the press and public can come back in.",
    "I'm calling the meeting back to order. Let's move on to her salary.",
])
def test_a_plain_return_later_always_counts_for_more(weak):
    shown, found = _open_part(f"Ann Lee: Let's go in camera.\nDee Fox: {weak}\nOmar Diaz: SECRET settlement.\n"
                              "Ann Lee: Okay, we're in open session now. The fair is on the ninth.")
    assert "SECRET" not in shown and "ninth" in shown
    assert found.unclear
