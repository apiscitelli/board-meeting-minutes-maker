# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who attended: the typed list for this meeting (all made-up meetings)."""

import sys
from pathlib import Path

import docx
import pytest

from minutes import names, prompts
from minutes.__main__ import split_names
from minutes.checks import NAME_UNKNOWN
from minutes.pipeline import Settings, generate_minutes
from minutes.transcripts import normalize_transcript
from minutes.writer import write_docx

LISTED = ["Maria Lopez", "John Park", "Omar Haddad", "Priya Shah"]

UNLABELLED = """Okay, let's call the meeting to order. Welcome everyone, Marie is chairing.

Priya sent her regrets tonight.

I move that we approve the budget as presented. Moved by Jon Park, seconded by Omar.

Carried.

Omar, can you send the budget to the members by Friday?

Yes, I'll send it by Friday.
"""

LABELLED = """Maria Lopez: Okay, let's call the meeting to order. Priya sent her regrets.
John Park: I move that we approve the budget as presented.
Omar Haddad: Seconded.
Tom Reed: Can I ask what the reserve is?
Maria Lopez: Carried. Omar, can you send the budget to the members by Friday?
Omar Haddad: Yes, I'll send it by Friday.
John Park: Thanks. Motion to adjourn.
Tom Reed: Seconded.
"""


class Client:
    model = "fake"

    def __init__(self, present=(), regrets=(), chair="Marie", mover="Jon Park", seconder="Omar", owner="Omar"):
        self.present, self.regrets = list(present), list(regrets)
        self.chair, self.mover, self.seconder, self.owner = chair, mover, seconder, owner
        self.users = []

    def chat_json(self, system, user, schema):
        self.users.append(user)
        if "sections" in schema.get("properties", {}):
            return {
                "meeting_info": {"chair": self.chair, "present": self.present, "regrets": self.regrets},
                "sections": [{
                    "agenda_item": "Budget", "key_points": ["The budget was presented."],
                    "motions": [{"motion": "That the budget be approved as presented.", "moved_by": self.mover,
                                 "seconded_by": self.seconder, "result": "Carried", "vote_details": ""}],
                    "decisions": [],
                    "action_items": [{"quote": "Omar, can you send the budget to the members by Friday?",
                                      "task": "Send the budget to the members", "owner": self.owner,
                                      "due": "Friday", "firm": True}],
                }],
            }
        return {}


def _minutes(client, text, attendees=()):
    return generate_minutes(client, normalize_transcript(text), None, Settings(attendees=list(attendees)))


# ------------------------------------------------------------------ spelling
@pytest.mark.parametrize("name, expected", [
    ("Marie", "Maria Lopez"),
    ("Jon", "John Park"),
    ("Jon Park", "John Park"),
    ("Marie Lopes", "Maria Lopez"),
    ("Omar", "Omar Haddad"),
    ("Haddad", "Omar Haddad"),
    ("Tom Reed", "Tom Reed"),     # not on the list: unchanged
    ("Zed", "Zed"),
])
def test_names_are_spelled_as_listed(name, expected):
    assert names.to_listed(name, LISTED) == expected


def test_no_change_when_two_listed_names_are_equally_close():
    assert names.match_one_word("Jon", ["John Park", "Joan Reed"]) is None
    assert names.to_listed("Jon", ["John Park", "Joan Reed"]) == "Jon"


def test_one_word_match_needs_the_same_first_letter():
    assert names.match_one_word("Aria", ["Maria Lopez"]) is None


# ------------------------------------------------------------------ the pipeline
def test_the_list_sets_present_and_regrets_move():
    minutes = _minutes(Client(present=["Marie"], regrets=["Priya"]), UNLABELLED, LISTED)
    assert minutes.info.present == ["Maria Lopez", "John Park", "Omar Haddad"]
    assert minutes.info.regrets == ["Priya Shah"]
    assert not minutes.info.present_to_confirm


def test_spellings_of_said_names_follow_the_list():
    minutes = _minutes(Client(), UNLABELLED, LISTED)
    motion = minutes.sections[0].motions[0]
    assert (minutes.info.chair, motion.moved_by, motion.seconded_by) == ("Maria Lopez", "John Park", "Omar Haddad")
    assert minutes.sections[0].action_items[0].owner == "Omar Haddad"


def test_the_list_never_makes_an_unsaid_name_stand():
    minutes = _minutes(Client(mover="Maria Lopez", seconder=""), UNLABELLED.replace("Moved by Jon Park, ", ""),
                       LISTED)
    motion = minutes.sections[0].motions[0]
    assert motion.seconded_by == NAME_UNKNOWN
    assert motion.moved_by == NAME_UNKNOWN  # only "Marie" was said, never "Maria Lopez"


def test_listed_people_who_never_spoke_stay_present():
    minutes = _minutes(Client(present=[]), LABELLED, LISTED + ["Grace Liu"])
    assert "Grace Liu" in minutes.info.present


def test_speakers_not_on_the_list_stay_marked_to_be_confirmed():
    minutes = _minutes(Client(chair="Maria Lopez", mover="John Park", seconder="Omar Haddad", owner="Omar Haddad",
                              regrets=["Priya"]), LABELLED, LISTED)
    assert minutes.info.present == ["Maria Lopez", "John Park", "Omar Haddad", "Tom Reed [to be confirmed]"]
    assert minutes.info.regrets == ["Priya Shah"]


def test_the_list_is_given_to_the_model_for_spelling():
    client = Client()
    _minutes(client, UNLABELLED, LISTED)
    assert prompts.attendees_note(LISTED) in client.users[0]


def test_no_list_unlabelled_present_is_to_be_confirmed(tmp_path):
    text = "Welcome everyone. Present tonight are Maria Lopez and Omar Haddad.\n\n" + UNLABELLED
    minutes = _minutes(Client(present=["Maria Lopez", "Omar Haddad", "Guessed Person"]), text)
    assert minutes.info.present == ["Maria Lopez", "Omar Haddad"]
    assert minutes.info.present_to_confirm
    write_docx(minutes, tmp_path / "m.docx")
    lines = [p.text for p in docx.Document(tmp_path / "m.docx").paragraphs]
    assert "Present: Maria Lopez, Omar Haddad [to be confirmed]" in lines


def test_no_list_unlabelled_nobody_said_present(tmp_path):
    minutes = _minutes(Client(present=["Guessed Person"]), UNLABELLED)
    assert minutes.info.present == [] and minutes.info.present_to_confirm
    write_docx(minutes, tmp_path / "m.docx")
    assert "Present: [to be confirmed]" in [p.text for p in docx.Document(tmp_path / "m.docx").paragraphs]


def test_no_list_labelled_keeps_today_s_behaviour():
    minutes = _minutes(Client(chair="Maria Lopez", mover="John Park", seconder="Omar Haddad", owner="Omar Haddad"),
                       LABELLED)
    assert minutes.info.present == ["Maria Lopez", "John Park", "Omar Haddad", "Tom Reed"]
    assert not minutes.info.present_to_confirm


def test_an_empty_list_is_no_list():
    minutes = _minutes(Client(chair="Maria Lopez", mover="John Park", seconder="Omar Haddad", owner="Omar Haddad"),
                       LABELLED, ["", "  "])
    assert minutes.info.present == ["Maria Lopez", "John Park", "Omar Haddad", "Tom Reed"]


def test_attendees_are_never_saved_between_meetings():
    sys.path.insert(0, str(Path(__file__).parent.parent))
    pytest.importorskip("tkinter")
    import minutes_app
    assert "attendees" not in minutes_app.SAVED_FIELDS


# ------------------------------------------------------------------ command line and baseline tool
def test_command_line_splits_names():
    assert split_names("Maria Lopez, John Park; Omar Haddad,,") == ["Maria Lopez", "John Park", "Omar Haddad"]
    assert split_names("") == []


def test_baseline_reads_each_meeting_s_attendees():
    sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
    from baseline import find_meetings
    meetings = {m["name"]: m for m in find_meetings(Path(__file__).parent / "fixtures" / "variants")}
    assert meetings["garden_board.unlabelled"]["attendees"] == [
        "Marta Lindqvist", "Theo Brandt", "Farida Haddad", "Gus Okonkwo", "Lena Petrova"]
    assert not any(name.endswith(".attendees") for name in meetings)


# ------------------------------------------------------------------ found in review
@pytest.mark.parametrize("name, listed", [
    ("Mark Chen", ["Mary Chen", "Omar Haddad"]),      # same surname and initial: a different person
    ("Dan", ["Diane Smith"]),
    ("Marta", ["Maria Lopez"]),
    ("Jon Park", ["John Parker"]),
    ("Finance Committee", ["Finance Wong"]),
])
def test_never_changed_into_a_different_person(name, listed):
    assert names.to_listed(name, listed) == name


def test_a_speaker_sharing_a_surname_stays_themselves():
    text = LABELLED.replace("John Park", "Mark Chen")
    minutes = _minutes(Client(chair="Maria Lopez", mover="Mark Chen", seconder="Omar Haddad", owner="Omar Haddad"),
                       text, ["Maria Lopez", "Mary Chen", "Omar Haddad"])
    assert minutes.sections[0].motions[0].moved_by == "Mark Chen"
    assert "Mark Chen [to be confirmed]" in minutes.info.present and "Mary Chen" in minutes.info.present


def test_a_common_word_is_not_a_name_said():
    text = "Okay, let's call the meeting to order.\n\nThere is a grace period on the lease.\n\nCarried.\n"
    minutes = _minutes(Client(chair="Grace", mover="", seconder="", owner=""), text, ["Grace Liu"])
    assert minutes.info.chair == NAME_UNKNOWN


def test_regrets_spelled_as_listed():
    minutes = _minutes(Client(regrets=["Pria"]), UNLABELLED.replace("Priya sent", "Pria sent"), LISTED)
    assert minutes.info.regrets == ["Priya Shah"] and "Priya Shah" not in minutes.info.present


def test_a_full_name_from_the_list_counts_when_part_of_it_is_said():
    from minutes.checks import require_said_names
    from minutes.pipeline import ActionItem, MeetingInfo, Motion, Section

    transcript = ("Okay, I'll chair, and Lena has kindly agreed to take notes.\n"
                  "Thanks Theo. I'll call the city about the water bill.\nThere's a grace period.")
    listed = ["Theo Brandt", "Lena Petrova", "Grace Liu", "Gus Okonkwo"]
    info = MeetingInfo(chair="Gus Okonkwo", recorder="Lena Petrova")
    section = Section(number="2", title="Water", motions=[Motion(text="That...", moved_by="Theo Brandt",
                                                      seconded_by="Grace Liu")],
                      action_items=[ActionItem(task="Call the city", owner="Lena Petrova")])
    require_said_names([section], info, transcript, [], listed)
    assert info.recorder == "Lena Petrova"
    assert section.motions[0].moved_by == "Theo Brandt"
    assert section.action_items[0].owner == "Lena Petrova"
    # Gus is on the list but never said; "grace" is only a word here, not a name.
    assert info.chair == "[name?]"
    assert section.motions[0].seconded_by == "[name?]"
    # A name close to a listed one, but not on the list, still needs to be said.
    section.motions[0].moved_by = "Theo Brant"
    require_said_names([section], info, transcript, [], listed)
    assert section.motions[0].moved_by == "[name?]"
