# SPDX-License-Identifier: AGPL-3.0-or-later
"""The [name?] rule: in a transcript that doesn't say who is speaking, a name is used only when
it is said aloud (all made-up meetings)."""

import pytest

from minutes import messages, prompts
from minutes.checks import NAME_UNKNOWN, name_said
from minutes.pipeline import Settings, generate_minutes
from minutes.transcripts import normalize_transcript

# Vibe-style: no speaker labels at all.
MEETING = """Okay, it's seven o'clock, let's call the meeting to order.

Maria is chairing tonight and Omar is taking notes.

I move that we approve the budget as presented.

Seconded.

All in favour? Carried.

I move that we buy a new laptop for the office. Moved by Grace Liu, seconded by Omar.

Carried.

Omar, can you send the budget to the members by Friday?

Yes, I'll send it by Friday.
"""


class ScriptedClient:
    """Answers like the model would, with the names given."""

    model = "fake"

    def __init__(self, chair="", recorder="", motions=(), owner="Omar Haddad"):
        self.chair, self.recorder, self.motions, self.owner = chair, recorder, motions, owner
        self.users = []

    def chat_json(self, system, user, schema):
        self.users.append(user)
        if "sections" in schema.get("properties", {}):
            return {
                "meeting_info": {"chair": self.chair, "recorder": self.recorder},
                "sections": [{
                    "agenda_item": "Budget",
                    "key_points": ["The budget was presented."],
                    "motions": [{"motion": text, "moved_by": mover, "seconded_by": seconder,
                                 "result": "Carried", "vote_details": ""}
                                for text, mover, seconder in self.motions],
                    "decisions": [],
                    "action_items": [{"quote": "Omar, can you send the budget to the members by Friday?",
                                      "task": "Send the budget to the members", "owner": self.owner,
                                      "due": "Friday", "firm": True}],
                }],
            }
        return {}


def _minutes(client, text=MEETING, agenda=None, settings=None):
    return generate_minutes(client, normalize_transcript(text), agenda, settings or Settings())


def _motion(minutes, words):
    return next(m for s in minutes.sections for m in s.motions if words in m.text)


def test_invented_mover_and_seconder_become_name_unknown():
    client = ScriptedClient(motions=[("That the budget be approved as presented.", "Priya Shah", "Tom Reed")])
    motion = _motion(_minutes(client), "budget")
    assert (motion.moved_by, motion.seconded_by) == (NAME_UNKNOWN, NAME_UNKNOWN)


def test_names_said_aloud_are_kept():
    client = ScriptedClient(motions=[("That the board buy a new laptop for the office.", "Grace Liu", "Omar")])
    motion = _motion(_minutes(client), "laptop")
    assert (motion.moved_by, motion.seconded_by) == ("Grace Liu", "Omar")


def test_only_part_of_the_name_said_is_not_enough():
    client = ScriptedClient(chair="Maria Gonzalez", recorder="Omar")
    minutes = _minutes(client)
    assert minutes.info.chair == NAME_UNKNOWN  # only "Maria" was said
    assert minutes.info.recorder == "Omar"


def test_owner_named_only_in_the_agenda_becomes_name_unknown():
    agenda = "1. Call to order\n2. Budget (Omar Haddad, Treasurer)\n3. Adjournment"
    minutes = _minutes(ScriptedClient(owner="Omar Haddad"), agenda=agenda)
    owners = [a.owner for s in minutes.sections for a in s.action_items]
    assert owners and set(owners) == {NAME_UNKNOWN}


def test_blank_names_become_name_unknown():
    client = ScriptedClient(motions=[("That the budget be approved as presented.", "", "")], owner="")
    minutes = _minutes(client)
    motion = _motion(minutes, "budget")
    assert (motion.moved_by, motion.seconded_by) == (NAME_UNKNOWN, NAME_UNKNOWN)
    assert minutes.info.chair == NAME_UNKNOWN


def test_speaker_labels_alone_do_not_count_as_names():
    text = ("Speaker 1: Let's call the meeting to order.\nSpeaker 2: I move we approve the budget.\n"
            "Speaker 3: Seconded.\nSpeaker 1: Carried.\nSpeaker 2: Omar, can you send the budget to the "
            "members by Friday?\nSpeaker 3: Omar, can you send the budget to the members by Friday? Yes.\n")
    client = ScriptedClient(motions=[("That the budget be approved.", "Speaker 2", "Priya Shah")])
    motion = _motion(_minutes(client, text), "budget")
    # "Speaker 2" is kept where the transcript shows them moving it (T6); the invented seconder is not.
    assert (motion.moved_by, motion.seconded_by) == ("Speaker 2", NAME_UNKNOWN)
    assert prompts.NAMES_SAID_ONLY_NOTE in client.users[0]


def test_labelled_transcripts_keep_today_s_rules():
    text = ("Maria Lopez: Let's call the meeting to order.\nGrace Liu: I move we approve the budget.\n"
            "Omar Haddad: Seconded.\nMaria Lopez: Carried. Omar, can you send the budget to the members "
            "by Friday?\nOmar Haddad: Yes, I'll send it by Friday.\n")
    client = ScriptedClient(chair="Maria Lopez", motions=[("That the budget be approved.", "", "")])
    minutes = _minutes(client, text)
    assert minutes.info.chair == "Maria Lopez"
    assert NAME_UNKNOWN not in (_motion(minutes, "budget").moved_by, _motion(minutes, "budget").seconded_by)
    assert prompts.NAMES_SAID_ONLY_NOTE not in client.users[0]


def test_the_prompt_rule_is_only_for_transcripts_without_names():
    client = ScriptedClient()
    _minutes(client)
    chunk_prompts = [u for u in client.users if "TRANSCRIPT EXCERPT" in u]
    assert chunk_prompts and all(prompts.NAMES_SAID_ONLY_NOTE in u for u in chunk_prompts)


@pytest.mark.parametrize("name, said", [
    ("Maria Gonzalez", False),
    ("Maria", True),
    ("Grace Liu", True),
    ("grace liu", True),
    ("Grace Lu", True),  # a close spelling counts
    ("Grace", True),
    ("Liu Grace", False),
    ("Speaker 2", False),
    ("", False),
])
def test_name_said(name, said):
    assert name_said(name, normalize_transcript(MEETING) + "\nMoved by Grace Liu.") is said


@pytest.mark.parametrize("line, mover, seconder", [
    ("Moved by Grace Liu, seconded by Omar.", "Grace Liu", "Omar"),
    ("Seconded by Omar Haddad.", "", "Omar Haddad"),
    ("Seconded, Diane Roy.", "", "Diane Roy"),
    ("Second, Diane Roy.", "", "Diane Roy"),
])
def test_moved_by_and_seconded_by_at_the_start_of_a_sentence(line, mover, seconder):
    from minutes.checks import _Lines
    lines = _Lines(line, unlabelled=True)
    assert set(lines.credited(0, "move")) == ({mover} if mover else set())
    assert set(lines.credited(0, "second")) == {seconder}


def test_close_spelling_of_a_said_name_counts():
    assert name_said("Maria Gonzalez", "Thank you, Maria Gonzales, for chairing.")
    assert not name_said("Maria Gonzalez", "Thank you, Maria Garcia, for chairing.")
    assert name_said("the Finance Committee", "The finance committee will review it.")


def test_checking_note_explains_name_unknown():
    assert "[name?] means the transcript didn't say who it was." in messages.CHECKING_NOTE


def test_the_chair_is_kept_only_when_the_transcript_says_who_chairs():
    from minutes.checks import chair_stated
    assert chair_stated("Marta Lindqvist", "Marta will chair tonight, and Lena takes notes.")
    assert chair_stated("Marta", "This meeting is chaired by Marta.")
    assert chair_stated("Helen Park", "Thanks, Helen, our chair, for the update.")
    garden = "Okay, it's seven o'clock. We have myself, Theo, Farida, Gus and Lena. I'll chair."
    assert not chair_stated("Theo", garden)
    assert not chair_stated("Theo Brandt", "Theo said the chair was broken.")


def test_without_speaker_names_an_unstated_chair_becomes_unknown():
    from minutes.checks import require_said_names
    from minutes.pipeline import MeetingInfo

    garden = "Okay, it's seven o'clock. We have myself, Theo, Farida, Gus and Lena. I'll chair."
    info = MeetingInfo(chair="Theo")
    require_said_names([], info, garden)
    assert info.chair == "[name?]"
    info = MeetingInfo(chair="Marta")
    require_said_names([], info, "Marta will chair. Theo, Farida and Gus are here.")
    assert info.chair == "Marta"
    # A chair typed for a speaker label, or a Speaker N label, is kept.
    info = MeetingInfo(chair="Marta Lindqvist")
    require_said_names([], info, "Marta Lindqvist: Let's start.", allowed=["Marta Lindqvist"])
    assert info.chair == "Marta Lindqvist"
    info = MeetingInfo(chair="Speaker 1")
    require_said_names([], info, "Speaker 1: Let's start.")
    assert info.chair == "Speaker 1"
