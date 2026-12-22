# SPDX-License-Identifier: AGPL-3.0-or-later
"""Naming "Speaker 1", "Speaker 2"... and keeping unnamed speakers as "Speaker N" (made-up meetings)."""

import docx
import pytest

from minutes.__main__ import main
from minutes.checks import NAME_UNKNOWN, _Lines, _same_person, numbered_speaker
from minutes.pipeline import Settings, generate_minutes, name_speakers, speaker_label_summary
from minutes.transcripts import normalize_transcript
from minutes.writer import speaker_range, write_docx

MEETING = """Speaker 1: Okay, let's call the meeting to order. First, the budget.
Speaker 2: I move that we approve the budget as presented.
Speaker 3: I'll second that.
Speaker 1: All in favour? Carried. Thanks, Sam.
Speaker 2: I'll send the budget to the members by Friday.
Speaker 4: Can I ask about the reserve fund before we move on?
Speaker 1: Sure. The reserve is unchanged.
Speaker 3: Motion to adjourn.
"""


class Client:
    model = "fake"

    def __init__(self, mover="", seconder="", owner=""):
        self.mover, self.seconder, self.owner = mover, seconder, owner

    def chat_json(self, system, user, schema):
        if "sections" in schema.get("properties", {}):
            return {
                "meeting_info": {"present": ["Speaker 1", "Speaker 2"]},
                "sections": [{
                    "agenda_item": "Budget", "key_points": ["The budget was presented."],
                    "motions": [{"motion": "That the budget be approved as presented.", "moved_by": self.mover,
                                 "seconded_by": self.seconder, "result": "Carried", "vote_details": ""}],
                    "decisions": [],
                    "action_items": [{"quote": "I'll send the budget to the members by Friday.",
                                      "task": "Send the budget to the members", "owner": self.owner,
                                      "due": "Friday", "firm": True}],
                }],
            }
        return {}


def _minutes(client=None, speaker_names=None, text=MEETING):
    return generate_minutes(client or Client(), normalize_transcript(text), None,
                            Settings(speaker_names=speaker_names or {}))


def test_typed_names_replace_labels():
    text = name_speakers(MEETING, {"Speaker 2": "Maria Lopez", "speaker 3": "Omar Haddad", "Speaker 4": " "})
    assert "Maria Lopez: I move that we approve" in text
    assert "Omar Haddad: I'll second that." in text
    assert "Speaker 4: Can I ask" in text  # a blank keeps the label
    assert name_speakers(MEETING, {}) == MEETING


def test_speaker_summary_for_transcript_options():
    rows = speaker_label_summary(MEETING)
    assert [r["label"] for r in rows] == ["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 4"]
    assert [r["turns"] for r in rows] == [3, 2, 2, 1]
    assert rows[0]["first_words"] == "Okay, let's call the meeting to order. First, ..."
    assert rows[3]["first_words"] == "Can I ask about the reserve fund before ..."
    assert rows[2]["suggested"] == ""
    assert speaker_label_summary("Maria Lopez: Hello.\nOmar Haddad: Hi.") == []


def test_suggested_name_from_thanks():
    text = "Speaker 1: I move we approve it.\nMaria Lopez: Thanks, Sam. Carried.\nSpeaker 1: Good."
    assert speaker_label_summary(text)[0]["suggested"] == "Sam"


def test_unnamed_speakers_kept_where_the_transcript_shows_it():
    minutes = _minutes()
    motion = minutes.sections[0].motions[0]
    assert (motion.moved_by, motion.seconded_by) == ("Speaker 2", "Speaker 3")
    assert minutes.sections[0].action_items[0].owner == "Speaker 2"


def test_a_label_the_transcript_does_not_support_is_not_kept():
    minutes = _minutes(Client(mover="Speaker 4", seconder="Speaker 1", owner="Speaker 4"))
    motion = minutes.sections[0].motions[0]
    assert motion.moved_by in ("Speaker 2", NAME_UNKNOWN) and motion.moved_by != "Speaker 4"
    assert motion.seconded_by != "Speaker 1"
    assert minutes.sections[0].action_items[0].owner == "Speaker 2"


def test_never_an_invented_name():
    minutes = _minutes(Client(mover="Priya Shah", seconder="Tom Reed", owner="Grace Liu"))
    motion = minutes.sections[0].motions[0]
    for value in (motion.moved_by, motion.seconded_by, minutes.sections[0].action_items[0].owner):
        assert value == NAME_UNKNOWN or numbered_speaker(value)


def test_speaker_n_is_never_present_and_is_noted(tmp_path):
    minutes = _minutes()
    assert not any("speaker" in p.lower() for p in minutes.info.present)
    assert minutes.info.unnamed_speakers == ["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 4"]
    write_docx(minutes, tmp_path / "m.docx")
    text = [p.text for p in docx.Document(tmp_path / "m.docx").paragraphs]
    assert "Some speakers were not named in the transcript (Speaker 1–4)." in text


def test_typed_names_are_used_like_a_labelled_transcript():
    names = {"Speaker 1": "Ana Reyes", "Speaker 2": "Maria Lopez", "Speaker 3": "Omar Haddad",
             "Speaker 4": "Tom Reed"}
    minutes = _minutes(speaker_names=names)
    motion = minutes.sections[0].motions[0]
    assert (motion.moved_by, motion.seconded_by) == ("Maria Lopez", "Omar Haddad")
    assert minutes.sections[0].action_items[0].owner == "Maria Lopez"
    assert minutes.info.unnamed_speakers == []
    assert "Maria Lopez" in minutes.info.present and not minutes.info.present_to_confirm


def test_some_typed_some_left():
    minutes = _minutes(speaker_names={"Speaker 2": "Maria Lopez"})
    assert minutes.sections[0].motions[0].moved_by == "Maria Lopez"
    assert minutes.info.unnamed_speakers == ["Speaker 1", "Speaker 3", "Speaker 4"]


def test_different_speakers_are_different_people():
    assert not _same_person("Speaker 2", "Speaker 3")
    assert _same_person("Speaker 2", "speaker 2")
    assert _same_person("Maria Lopez", "Maria")


def test_lines_credit_an_unnamed_speaker():
    lines = _Lines(MEETING)
    assert lines.credited(1, "move") == ["Speaker 2"]
    assert lines.credited(2, "second") == ["Speaker 3"]


@pytest.mark.parametrize("labels, text", [
    (["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 4"], "Speaker 1–4"),
    (["Speaker 3", "Speaker 1"], "Speaker 1 and 3"),
    (["Speaker 1", "Speaker 2", "Speaker 5"], "Speaker 1, 2 and 5"),
    (["Speaker 2"], "Speaker 2"),
])
def test_speaker_range(labels, text):
    assert speaker_range(labels) == text


def test_command_line_speaker_option(monkeypatch, tmp_path):
    seen = {}

    def fake_generate(client, transcript, agenda, settings, progress=None):
        seen["names"] = settings.speaker_names
        raise SystemExit(0)

    class FakeEngine:
        def client(self):
            return None

        def stop(self):
            pass

    path = tmp_path / "t.txt"
    path.write_text(MEETING, encoding="utf-8")
    monkeypatch.setattr("minutes.__main__.generate_minutes", fake_generate)
    monkeypatch.setattr("minutes.__main__.start_engine_for_tools", lambda *a: FakeEngine())
    with pytest.raises(SystemExit):
        main([str(path), "--speaker", "Speaker 1=Ana Reyes", "--speaker", "Speaker 2=Maria Lopez"])
    assert seen["names"] == {"Speaker 1": "Ana Reyes", "Speaker 2": "Maria Lopez"}


# ------------------------------------------------------------------ found in review
def test_naming_one_speaker_keeps_the_rule_for_the_others():
    agenda = "1. Budget (Priya Shah)\n2. Adjournment"

    class AgendaNames(Client):
        def chat_json(self, system, user, schema):
            reply = super().chat_json(system, user, schema)
            if reply:
                reply["meeting_info"]["chair"] = "Priya Shah"
            return reply

    minutes = generate_minutes(AgendaNames(owner="Priya Shah"), normalize_transcript(MEETING), agenda,
                               Settings(speaker_names={"Speaker 1": "Maria Lopez"}))
    assert minutes.info.chair == NAME_UNKNOWN
    assert minutes.sections[0].action_items[0].owner in ("Speaker 2", NAME_UNKNOWN)


def test_announcing_someone_else_s_motion_is_not_making_it():
    lines = _Lines("Speaker 1: Seconded by Omar Haddad.\nMaria Lopez: Moved by Grace Liu.")
    assert lines.credited(0, "second") == ["Omar Haddad"]
    assert lines.credited(1, "move") == ["Grace Liu"]


@pytest.mark.parametrize("line", ["Seconded, Thank you all.", "Second, Thanks.", "Seconded, Great."])
def test_thanks_is_not_a_seconder(line):
    assert _Lines(f"Maria Lopez: {line}").credited(0, "second") == ["Maria Lopez"]


def test_unknown_speaker_is_never_kept():
    text = MEETING.replace("Speaker 2: I move", "Unknown Speaker: I move")
    motion = _minutes(Client(mover="Unknown Speaker"), text=text).sections[0].motions[0]
    assert motion.moved_by in (NAME_UNKNOWN, "")
