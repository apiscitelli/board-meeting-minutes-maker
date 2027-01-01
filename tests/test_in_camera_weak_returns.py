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


def test_without_a_plain_return_the_part_ends_there_and_is_flagged():
    shown, found = _open_part("Ann Lee: Let's go in camera.\nOmar Diaz: SECRET salary.\n"
                              "Ann Lee: The board has reconvened.\nBob Roy: The fair is on the ninth.")
    assert "SECRET" not in shown and "ninth" in shown
    assert found.unclear


@pytest.mark.parametrize("said", [
    "I'd like to close this part of the meeting by thanking Dee.",
    "I'd like to close this part of the meeting with a thank you.",
    "The board is not willing to exclude the public from the pool.",
])
def test_ordinary_business_stays_open(said):
    _, found = _open_part(f"Ann Lee: {said}\nOmar Diaz: The fair is on the ninth.\nAnn Lee: We're adjourned.")
    assert not found.sessions
