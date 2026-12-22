# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the anti-hallucination checks (no AI model needed)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from minutes import checks  # noqa: E402
from minutes.pipeline import MeetingInfo, Motion, ActionItem, Section, _match_agenda  # noqa: E402
from minutes.transcripts import normalize_transcript  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "synthetic"

TRANSCRIPT = """\
Helen Park: Good evening. We have Robert, Nadia and Jennifer from staff here tonight.
Helen Park: Can I have a motion to approve the agenda?
Speaker 3: So moved. Marcus Bell.
Speaker 4: Second, Diane Roy.
Helen Park: The lease is twenty-one fifty a month for three years. Grace, the reserve?
Grace Liu: About nine thousand dollars from the capacity fund, and seventy thousand in the GIC.
Grace Liu: I move that we renew the lease.
Speaker 3: Seconded.
Helen Park: Carried. Priya Raman was elected by acclamation. See you on October fourteenth, twenty twenty-six.
"""


def test_speaker_labels_resolved_when_they_say_their_name():
    text, mapping = checks.resolve_speaker_labels(TRANSCRIPT)
    assert mapping == {"Speaker 3": "Marcus Bell", "Speaker 4": "Diane Roy"}
    assert "Marcus Bell: Seconded." in text


def test_speaker_label_left_alone_when_ambiguous():
    text = "Speaker 2: Seconded, Ann Lee.\nSpeaker 2: Thanks, Bob Smith.\nSpeaker 5: I agree."
    resolved, mapping = checks.resolve_speaker_labels(text)
    assert mapping == {}
    assert resolved == text


def test_numbers_said_in_words_are_recognised():
    known = checks.known_numbers(TRANSCRIPT)
    for value in (2150, 9000, 70000, 3, 14, 2026):
        assert value in known, value
    assert checks.unsupported_figures("Up to $9,000 for the website; lease at $2,150 per month.", known) == []
    assert checks.unsupported_figures("A deposit of $4,500 was paid.", known) == ["$4,500"]


def test_verify_blanks_unsupported_names_and_flags_figures():
    transcript, _ = checks.resolve_speaker_labels(TRANSCRIPT)
    section = Section(number="2", title="Lease")
    section.motions = [
        Motion("That the agenda be approved", moved_by="Marcus Bell", seconded_by="Diane Roy", result="Carried"),
        Motion("That the lease be renewed at $2,150", moved_by="Grace Liu", seconded_by="Speaker 3"),
        Motion("That $4,500 be spent", moved_by="Omar Haddad", seconded_by="Helen Park"),
    ]
    section.action_items = [ActionItem("Book the hall", owner="Zoe Quinn"),
                            ActionItem("Sign the lease", owner="the Board")]
    section.paragraphs = ["The reserve holds $70,000.", "Costs were $12,345."]
    info = MeetingInfo(chair="Helen Park", recorder="Omar Haddad", date="June 18, 2026")
    counts = checks.verify([section], info, transcript)

    first, second, third = section.motions
    assert (first.moved_by, first.seconded_by) == ("Marcus Bell", "Diane Roy")  # supported
    assert second.moved_by == "Grace Liu"
    assert second.seconded_by == ""  # a speaker label is never a seconder
    assert third.moved_by == ""  # not in the transcript at all
    assert third.seconded_by == ""  # Helen spoke, but never seconded anything
    assert third.text.endswith(checks.CHECK_FIGURE)
    assert section.action_items[0].owner == ""
    assert section.action_items[1].owner == "the Board"
    assert section.paragraphs[0] == "The reserve holds $70,000."
    assert section.paragraphs[1].endswith(checks.CHECK_FIGURE)
    assert info.recorder == ""  # not named in the transcript
    assert info.date == ""  # the 18th is never mentioned
    assert counts["figures_flagged"] == 2


def test_attendance_keeps_speakers_and_people_said_to_be_present():
    names = ["Helen Park", "Robert Fontaine", "Priya Raman", "Speaker 5"]
    kept, removed = checks.check_attendance(names, ["Helen Park"], TRANSCRIPT)
    assert kept == ["Helen Park", "Robert Fontaine"]  # Priya was only mentioned as elected
    assert removed == 2


def test_sub_item_not_on_agenda_falls_back_to_parent():
    agenda = [Section("1", "Call to Order"), Section("2", "Approval of the Agenda"), Section("9", "Adjournment")]
    assert _match_agenda("2.1", agenda).number == "2"
    assert _match_agenda("9", agenda).number == "9"
    assert _match_agenda("OTHER", agenda) is None


def test_synthetic_agm_resolves_floor_speakers():
    text = normalize_transcript((FIXTURES / "agm_june.txt").read_text(encoding="utf-8"))
    _, mapping = checks.resolve_speaker_labels(text)
    assert mapping.get("Speaker 3") == "Marcus Bell"
    assert mapping.get("Speaker 4") == "Diane Roy"


def test_date_must_be_said_with_its_month_and_year():
    text = "Helen: The minutes of last year's AGM, June eighteenth twenty twenty-five, are posted. It's 2026 now."
    known = checks.known_numbers(text)
    assert checks.date_supported("June 18, 2025", text, known)
    assert not checks.date_supported("June 18, 2026", text, known)  # that date was last year's meeting
    assert not checks.date_supported("2026-06-18", text, known)
    assert checks.date_supported("June 2026", text, known)
    assert not checks.date_supported("July 4, 2026", text, known)


def test_year_ranges_said_in_words():
    known = checks.known_numbers("auditor for the twenty twenty-six, twenty-seven fiscal year")
    assert checks.unsupported_figures("for the 2026-2027 fiscal year", known) == []


def test_parent_item_refined_to_matching_sub_item():
    from minutes.pipeline import _file_under_agenda
    agenda = [Section("5", "Business Arising"), Section("5.1", "Office Lease Renewal"),
              Section("6", "Reports"), Section("6.1", "Treasurer's Report"), Section("6.2", "Executive Director's Report")]
    raw = [("5", {"motions": [{"motion": "That the office lease be renewed for three years"}]}),
           ("6", {"key_points": ["The treasurer presented the quarterly statements"]}),
           ("6", {"key_points": ["General discussion of reporting"]})]
    sections = {s.number: s for s in _file_under_agenda(raw, agenda)}
    assert sections["5.1"].motions and not sections["5"].motions
    assert sections["6.1"].key_points and sections["6"].key_points == ["General discussion of reporting"]


# ---- fixes for the remaining misses (generic rules, made-up meetings) --------------------------
from minutes.checks import _spoken_time, add_tabled_main_motions, fill_recorder_and_start, _Lines  # noqa: E402
from minutes.pipeline import ActionItem, MeetingInfo, Motion, Section, _split_elections  # noqa: E402

MEETING = """Ana Ruiz: It's ten past seven, so let's start. Ben Ode is taking the minutes tonight.
Ana Ruiz: Is there a motion to approve the agenda as circulated?
Speaker 2: I'll move it. Carla Diaz.
Ben Ode: I'll second.
Ana Ruiz: Carried. Next, the garden fence repair quote.
Dev Shah: I'd move that we accept the garden fence repair quote from Oakline.
Ben Ode: I'll second it.
Carla Diaz: I'd like legal advice first. I move to table the fence motion until March.
Dev Shah: Second.
Ana Ruiz: There's a motion to table the fence quote. All in favour? Carried, it's tabled.
Ana Ruiz: I'll send the fence quote to our lawyer this week.
Ana Ruiz: Can I have a motion to adjourn?
Dev Shah: So moved.
"""


def test_chair_asking_for_a_motion_is_not_the_mover():
    s = Section(number="", title="Agenda")
    s.motions = [Motion("That the agenda be approved as circulated.", moved_by="Ana Ruiz", seconded_by="Ben Ode",
                        result="Carried")]
    checks.verify([s], MeetingInfo(), MEETING)
    assert s.motions[0].moved_by == "Carla Diaz"   # named herself after "I'll move it."
    assert s.motions[0].seconded_by == "Ben Ode"


def test_blank_mover_filled_from_nearby_statement():
    s = Section(number="", title="Adjournment")
    s.motions = [Motion("That the meeting be adjourned.", result="Carried")]
    checks.verify([s], MeetingInfo(), MEETING)
    assert s.motions[0].moved_by == "Dev Shah" and s.motions[0].seconded_by == ""


def test_tabled_main_motion_is_added():
    s = Section(number="", title="Garden Fence")
    s.motions = [Motion("That the fence quote motion be tabled until March.", moved_by="Carla Diaz",
                        seconded_by="Dev Shah", result="Carried")]
    added = add_tabled_main_motions([s], _Lines(MEETING))
    assert added == 1
    main = s.motions[0]
    assert "accept the garden fence repair quote" in main.text and main.result == "Tabled"
    assert (main.moved_by, main.seconded_by) == ("Dev Shah", "Ben Ode")


def test_recorder_and_start_time_from_opening():
    info = MeetingInfo()
    fill_recorder_and_start(info, _Lines(MEETING))
    assert info.recorder == "Ben Ode" and info.called_to_order_time == "7:10"
    info = MeetingInfo()
    fill_recorder_and_start(info, _Lines("Lee Fox: Okay, let's begin. I'll write up the notes myself.\n"))
    assert info.recorder == "Lee Fox" and info.called_to_order_time == ""


def test_spoken_times():
    assert _spoken_time("it's five past twelve") == "12:05"
    assert _spoken_time("it's seven-oh-four") == "7:04"
    assert _spoken_time("quarter to eight") == "7:45"
    assert _spoken_time("it's six thirty-four") == "6:34"
    assert _spoken_time("at 7:02 p.m.") == "7:02 p.m."
    assert _spoken_time("we have five items") == ""


def test_action_owner_that_is_not_a_person_comes_from_the_quote():
    s = Section(number="", title="Garden Fence")
    s.action_items = [ActionItem("Send the fence quote to the lawyer", owner="Board",
                                 quote="I'll send the fence quote to our lawyer this week")]
    checks.verify([s], MeetingInfo(), MEETING)
    assert s.action_items[0].owner == "Ana Ruiz"


def test_election_gets_its_own_heading():
    s = Section(number="", title="Membership and Governance")
    s.key_points = ["Volunteer numbers were discussed."]
    s.motions = [Motion("That Ola Berg be acclaimed as treasurer.", result="Acclaimed")]
    out = _split_elections([s])
    assert [x.title for x in out] == ["Membership and Governance", "Election of Treasurer"]
    assert out[1].motions and not out[0].motions


def test_first_person_quote_beats_the_models_owner():
    s = Section(number="", title="Garden Fence")
    s.action_items = [ActionItem("Send the fence quote to the lawyer", owner="Dev Shah",
                                 quote="I'll send the fence quote to our lawyer this week")]
    checks.verify([s], MeetingInfo(), MEETING)
    assert s.action_items[0].owner == "Ana Ruiz"
    s.action_items = [ActionItem("Review the fence quote", owner="Dev Shah",
                                 quote="I'll ask Dev to review the fence quote")]
    checks.verify([s], MeetingInfo(), MEETING + "Ana Ruiz: I'll ask Dev to review the fence quote.\n")
    assert s.action_items[0].owner == "Dev Shah"


def test_a_thank_you_to_two_people_suggests_neither():
    from minutes.checks import resolve_speaker_labels
    text = ("Speaker 1: Could I have a mover?\nSpeaker 4: So moved.\nSpeaker 5: Seconded.\n"
            "Speaker 1: Thanks Robert, thanks Nadia. Any discussion?\n"
            "Speaker 2: Yes, I can hear you.\nSpeaker 1: Thanks, Sam. Next item.\n")
    _, names = resolve_speaker_labels(text, suggest=True)
    assert "Speaker 5" not in names and names.get("Speaker 2") == "Sam"
