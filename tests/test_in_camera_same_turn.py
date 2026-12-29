# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private words said in the same turn as going in camera, or coming back, stay out of the open part."""

import pytest

from minutes import incamera
from minutes.pipeline import Settings, generate_minutes
from minutes.writer import write_docx
from tests.test_in_camera import FakeClient, _text

MARKER = "Xyzzymarker"
START = "Ana Reyes: Good evening, it's 7:00. The budget is fine.\n"
END = "Ben Cho: The party is in June.\nAna Reyes: We're adjourned at 8:10."

MEETINGS = {
    "both in one turn": f"Ana Reyes: We're in camera now. The complaint against {MARKER} is serious.\n"
                        f"Ben Cho: I agree.\nAna Reyes: {MARKER} gets a warning. We're back in open session. Next, "
                        "the party.\n",
    "after the vote": "Ana Reyes: Can I have a motion to go in camera?\nBen Cho: So moved.\nDana Fox: Second.\n"
                      f"Ana Reyes: Carried. It's 7:40. {MARKER} has asked for a raise.\nBen Cho: Fine.\n"
                      f"Ana Reyes: Okay, {MARKER} gets it. It's 8:05 and we're back in open session.\n",
    "short remark with a voting word": "Ana Reyes: Let's go in camera.\n"
                                       f"Ben Cho: The complaint against {MARKER} is the second one.\n"
                                       "Ana Reyes: We're back in open session.\n",
    "no full stops": "Ana Reyes: okay so everyone has seen the numbers and now we will go in camera and talk about "
                     f"{MARKER} who was late again and again and nobody is happy so that is that and we are back in "
                     "open session so next is the party\n",
}


@pytest.mark.parametrize("name", MEETINGS)
def test_private_words_in_the_same_turn_stay_private(name):
    text = incamera.by_sentence(START + MEETINGS[name] + END)
    found = incamera.find_sessions(text)
    assert len(found.sessions) == 1 and not found.unclear
    open_text, parts = incamera.split(text, found.sessions)
    assert MARKER not in open_text and MARKER in parts[0]
    assert "budget is fine" in open_text and "party is in June" in open_text


def test_an_agenda_item_named_in_the_same_turn():
    text = incamera.by_sentence(START + f"Ana Reyes: Next is the closed session. {MARKER} was late.\nBen Cho: Again.\n"
                                f"Ana Reyes: {MARKER} is done. We're back in open session.\n" + END)
    found = incamera.find_sessions(text, ["Budget", "Closed Session", "Party"], ["1", "2", "3"])
    assert MARKER not in incamera.split(text, found.sessions)[0]


@pytest.mark.parametrize("name", MEETINGS)
def test_never_sent_with_the_open_part_or_written_in_the_regular_minutes(tmp_path, name):
    client = FakeClient()
    minutes = generate_minutes(client, START + MEETINGS[name] + END, None,
                               Settings(org_name="Test", in_camera="brief", in_camera_separate=True))
    assert minutes.in_camera_sections
    assert client.open_prompts and all(MARKER not in prompt for prompt in client.open_prompts)
    path = tmp_path / "minutes.docx"
    assert MARKER not in _text(write_docx(minutes, path))


def test_the_times_are_still_found():
    text = incamera.by_sentence(START + MEETINGS["after the vote"] + END)
    session = incamera.find_sessions(text).sessions[0]
    assert (session.start_time, session.end_time) == ("7:40", "8:05")


def test_a_name_stays_open_only_as_the_answer_to_who_seconds():
    def open_part(middle):
        text = incamera.by_sentence(START + middle + "Ana Reyes: We're back in open session.\n" + END)
        return incamera.split(text, incamera.find_sessions(text).sessions)[0]
    assert "Mr. Brown" in open_part("Ana Reyes: Motion to go in camera, and a seconder? Mr. Brown. Carried. Private.\n")
    assert MARKER not in open_part(f"Ana Reyes: Let's go in camera. {MARKER}. Late again.\n")
