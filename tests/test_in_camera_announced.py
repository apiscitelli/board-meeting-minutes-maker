# SPDX-License-Identifier: AGPL-3.0-or-later
"""Plain announcements of a private part that the word rules used to miss. All names are made up."""
import pytest

from minutes import incamera

STARTS = [
    "Una: The motion is that the remainder of the meeting, except for item 15, be held in camera. All in favour?\nBob: Aye.\nUna: Carried.",
    "Una: Are members content to exclude the press and public? Agreed. Thank you.",
    "Una: Right, that's Part One done. Part Two, so governors only, please.",
    "Una: On the agenda as item 9, is the move. Let's move us into closed session now.",
    "Una: The record should show council passed a resolution to close this part of the meeting.",
]
ENDS = [
    "Una: Okay. Ex camera. Item 15 is the annual meeting.",
    "Una: No, so that's the confidential items finished. The fair is on the ninth.",
    "Una: Good evening. Committee has finished with the exempt report.",
    "Una: The press and public may come back in. The fair is on the ninth.",
    "Una: It's 7:40 and I'm calling the meeting back to order. Item seven is the fair.",
]


def split(start, end):
    text = incamera.by_sentence(f"Una: The budget is fine.\nBob: Agreed.\n{start}\nBob: Volkov took the cash.\n{end}\nBob: The picnic is in June.")
    found = incamera.find_sessions(text)
    return incamera.split(text, found.sessions)[0] if found.sessions else str(text)


@pytest.mark.parametrize("start", STARTS)
def test_start(start):
    assert "Volkov" not in split(start, "Una: We're back in open session.")


@pytest.mark.parametrize("end", ENDS)
def test_end(end):
    assert "picnic" in split("Una: We're now in camera.", end)
