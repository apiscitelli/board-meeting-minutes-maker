# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reviewer broke in the rules added on 31 Dec 2026. Made-up words only."""
import pytest

from minutes import incamera

IN = "Ann: The roof is done.\nAnn: I move we go in camera.\nBob: Second.\nAnn: Carried.\n"


def _open(text):
    lines = incamera.by_sentence(text)
    sessions = incamera.find_sessions(lines).sessions
    return sessions, incamera.split(lines, sessions)[0] if sessions else text


@pytest.mark.parametrize("said", [
    "The notes are on the table in front of you.", "The notes are on your chairs. Read page two.",
    "The doctor's notes are on file.", "I told him to start writing again to his daughter.",
    "We can start taking notes again once he's paid.", "We'd have to go back to regular business hours without him.",
    "We can get back to regular business after VOLKOV goes.", "Then this has to go to public council.",
    "That was said in open council.", "This goes to open council on Monday.", "We want to open business accounts without him.",
    "The notes are back on Karen's desk.", "He works out of Cameron now."])
def test_private_talk_goes_on(said):
    text = _open(f"{IN}Ann: This is about VOLKOV.\nBob: {said}\nCy: VOLKOV took the cash.\nBob: We should fire VOLKOV.\n"
                 "Ann: We're back in open session.\nCy: The gala is on the ninth.")[1]
    assert "VOLKOV" not in text
    assert "gala" in text


@pytest.mark.parametrize("said", [
    "For the fall workshop, let's meet in Cameron.", "Let's start a private session for beginners on Tuesdays.",
    "We could start a closed session for women swimmers on Sundays.",
    "We're a closed committee, so we can't add members mid-year.", "Let's discuss the closed business on Front Street.",
    "The notes are on the website.", "We need to open business accounts at the credit union.",
    "Let's talk about the closed business next door.", "We could open a private session for the seniors.",
    "We could move into Cameron for the winter.", "Okay, let's move to regular business."])
def test_ordinary_business_stays_open(said):
    assert not _open(f"Ann: The roof is done.\nBob: Good.\nAnn: {said}\nCy: I move we buy chairs.\nBob: Second.\n"
                     "Ann: Carried.\nCy: The gala is on the ninth.")[0]


def test_go_in_cameron_please():
    text = _open("Ann: The roof is done.\nAnn: Can I have a motion to go in Cameron, please?\nBob: So moved.\nCy: Second.\n"
                 "Ann: Carried.\nBob: VOLKOV took the cash.\nAnn: We're back in open session.\nCy: The gala is on.")[1]
    assert "VOLKOV" not in text
    assert "gala" in text


@pytest.mark.parametrize("said", [
    "We'll now begin the closed session on personnel.", "I'm opening the closed session on the lawsuit.",
    "We're moving to closed business on a personnel matter.", "We'll now go into closed council on a legal matter."])
def test_a_start_that_names_its_subject(said):
    text = _open(f"Ann: The roof is done.\nAnn: {said}\nCy: VOLKOV took the cash.\nAnn: We're back in open session.\n"
                 "Cy: The gala is on the ninth.")[1]
    assert "VOLKOV" not in text
    assert "gala" in text


@pytest.mark.parametrize("said", ["It's about VOLKOV.", "It is about VOLKOV's pay.", "At VOLKOV's request."])
def test_first_private_words_are_not_the_time(said):
    assert "VOLKOV" not in _open(f"{IN}Ann: {said}\nCy: We need to decide.\nAnn: We're back in open session.\nCy: The gala is on.")[1]


@pytest.mark.parametrize("said", ["It's 8:05.", "At five past eight.", "It is eight-oh-five p.m."])
def test_the_time_of_going_in_stays_open(said):
    assert said in _open(f"{IN}Ann: {said}\nCy: VOLKOV took the cash.\nAnn: We're back in open session.\nCy: The gala is on.")[1]
