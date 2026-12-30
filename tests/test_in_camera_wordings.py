# SPDX-License-Identifier: AGPL-3.0-or-later
"""Many ways of going in camera and coming back (all made up). The marker is private and must stay out of the open part."""

import pytest

from minutes import incamera
from minutes.pipeline import Settings, generate_minutes
from tests.test_in_camera import TRANSCRIPT, FakeClient

BEFORE = ("Ann: Okay it's seven, let's start.\nCy: The roof is leaking again.\nBob: I move we go with the cheaper quote.\n"
          "Cy: Second.\nAnn: Carried.\n")
AFTER = "\nBob: The gala is on the ninth.\nAnn: We're adjourned."
IN = "Ann: Can I get a motion to go in camera?\nBob: So moved.\nCy: Second.\nAnn: Carried."
BACK = "Ann: We're back in open session."


def _open(text):
    text = incamera.by_sentence(text)
    found = incamera.find_sessions(text)
    return incamera.split(text, found.sessions)[0], found


@pytest.mark.parametrize("start,back", [
    (IN, BACK),
    ("Ann: I'd like to take this next one in camera, please.", BACK),
    ("Ann: okay so were in camera now", "Ann: okay so were back in open session"),
    ("Ann: Let's do the in-camera part. Jen, thanks for coming.", "Ann: That's it for the closed session."),
    (IN, "Ann: Motion to come out of camera?\nCy: So moved.\nBob: Second.\nAnn: All in favour? Good."),
    (IN, "Ann: We're no longer in camera."),
    ("Ann: This part of the meeting is in camera.", "Ann: And we're out of camera at 7:32."),
])
def test_private_words_stay_private_and_the_rest_stays_open(start, back):
    text, found = _open(f"{BEFORE}{start}\nBob: VOLKOV owes us money.\nCy: Poor VOLKOV.\n{back}{AFTER}")
    assert "VOLKOV" not in text
    assert "roof is leaking" in text and "gala is on" in text
    assert len(found.sessions) == 1


@pytest.mark.parametrize("line", [
    "Ann: The bylaws say the board may meet in camera.", "Ann: I had a private meeting with the landlord.",
    "Ann: Last month we went in camera about the lease.", "Ann: Should we go in camera for this?\nCy: No, no need.",
    "Ann: The pool is closed to the public on Monday.", "Ann: The in-camera minutes are in the binder.",
])
def test_ordinary_business_is_not_hidden(line):
    text, _ = _open(f"{BEFORE}{line}\nBob: The heating bill went up.{AFTER}")
    assert all(words in text for words in ("roof is leaking", "heating bill", "gala is on"))


def test_a_question_about_coming_out_does_not_end_the_session():
    text, _ = _open(f"{BEFORE}{IN}\nBob: VOLKOV owes us money.\nAnn: Shall we go back to open session?\n"
                    f"Cy: Wait, one more thing about VOLKOV.\n{BACK}{AFTER}")
    assert "VOLKOV" not in text


def test_the_motion_after_a_first_announcement_stays_open():
    text, found = _open(f"{BEFORE}Ann: So now we need to go in camera.\nAnn: Jen, please stay, VOLKOV is upset.\n"
                        "Cy: I move we go in camera.\nBob: Second.\nAnn: All in favour? Okay, it's eight oh eight, "
                        f"we're in camera.\nBob: VOLKOV owes us money.\n{BACK}{AFTER}")
    assert "I move we go in camera" in text and "VOLKOV" not in text
    assert len(found.sessions) == 1 and found.sessions[0].start_time == "8:08" and not found.unclear


def test_coming_back_with_no_start_is_marked():
    _, found = _open(f"{BEFORE}Bob: VOLKOV owes us money.\n{BACK}{AFTER}")
    assert found.unclear


def test_doubt_is_shown_in_the_minutes_even_when_a_session_was_found():
    # A return, and later another one with no start before it.
    text = TRANSCRIPT + "\n" + "\n".join(f"Ben Cho: Remark {i} about the hall." for i in range(12)) + (
        "\nBen Cho: Jordan was late again.\nAna Reyes: We're back in open session.\nBen Cho: Good night.")
    minutes = generate_minutes(FakeClient(), text, None, Settings(in_camera="brief"))
    assert any(incamera.UNCLEAR_NOTE in p for s in minutes.sections for p in s.paragraphs)


@pytest.mark.parametrize("said,shown", [("eight seventeen", "8:17"), ("seven thirteen", "7:13"), ("eight ten", "8:10"),
                                        ("seven thirty-two", "7:32")])
def test_the_return_time_is_read_after_the_motion_to_come_out(said, shown):
    _, found = _open(f"{BEFORE}{IN}\nBob: VOLKOV owes us money.\nAnn: Can I have a motion to come out of camera?\n"
                     f"Cy: So moved.\nBob: Second.\nAnn: All in favour? Good. It's {said} and we're back in open session."
                     f"{AFTER}")
    assert found.sessions[0].end_time == shown
