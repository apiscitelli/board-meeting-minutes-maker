# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for problems typical of video-call transcripts (all examples are made up)."""

from minutes import checks, names
from minutes.pipeline import Motion, Section, ActionItem, _dedupe_across_sections, _consolidate_topics
from minutes.transcripts import normalize_transcript


def test_clean_display_names():
    assert names.clean_name("FT Jordan Ellis President") == "Jordan Ellis"
    assert names.clean_name("PT - Mina Haddad") == "Mina Haddad"
    assert names.clean_name("PT-Mina Haddad") == "Mina Haddad"
    assert names.clean_name("RN Ola Berg Lead Coordinator L101") == "Ola Berg"
    assert names.clean_name("Priya Shah (she/her)") == "Priya Shah"
    assert names.clean_name("Dr. Jane Smith, Executive Director") == "Jane Smith"
    assert names.clean_name("Anne-Marie Roy") == "Anne-Marie Roy"
    assert names.clean_name("JOHN SMITH") == "John Smith"
    assert names.clean_name("Tkowalski’s iPhone") == "Tkowalski"
    assert names.clean_name("Galaxy S21") == ""


def test_tidy_speakers_merges_variants():
    transcript = "\n".join([
        "BRD Jordan Ellis Chair: Welcome.", "BRD Jordan Ellis Chair: Item one.",
        "Tom Kowalski: Thanks.", "Tom Kowalski: Sure.",
        "Tkowalski’s iPhone: Can you hear me?", "Tkowalski’s iPhone: Okay.",
        "Speaker 3: Hello.", "Speaker 3: Yes.",
    ])
    text, spoke, mapping = names.tidy_speakers(transcript)
    assert spoke == ["Jordan Ellis", "Tom Kowalski"]
    assert mapping["Tkowalski’s iPhone"] == "Tom Kowalski"
    assert "Speaker 3: Hello." in text  # generic labels are left for the label resolver
    assert text.splitlines()[0] == "Jordan Ellis: Welcome."


def test_names_from_model_map_onto_speakers():
    known = ["Tom Kowalski", "Jordan Ellis", "Mina Haddad"]
    assert names.canonical("Tom Cowalsky", known) == "Tom Kowalski"     # misheard surname
    assert names.canonical("Jordan", known) == "Jordan Ellis"            # first name only
    assert names.canonical("Haddad", known) == "Mina Haddad"             # surname only
    assert names.canonical("Meena Haddad", known) == "Mina Haddad"       # misheard first name
    assert names.canonical("Rosa Diaz", known) == "Rosa Diaz"            # someone else
    assert names.dedupe_names(["Tom Kowalski", "FT - Tom", "Jordan Ellis President", "Jordan"], known) == \
        ["Tom Kowalski", "Jordan Ellis"]


def test_vtt_captions_become_turns():
    vtt = ("WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\nJordan Ellis: Let's start.\n\n"
           "2\n00:00:03.000 --> 00:00:05.000\nJordan Ellis: First, the agenda.\n\n"
           "3\n00:00:05.000 --> 00:00:06.000\n<v Mina Haddad>So moved.</v>\n")
    assert normalize_transcript(vtt) == "Jordan Ellis: Let's start. First, the agenda.\nMina Haddad: So moved."


def test_action_items_need_a_quote():
    text = "Jordan Ellis: Mina, can you send the draft budget?\nMina Haddad: Yes, I'll send it by Friday."
    assert checks.quote_supported("Yes, I'll send it by Friday", text)
    assert checks.quote_supported("I'll send it by Friday.", text)
    assert not checks.quote_supported("I will book the hall for the gala", text)
    assert not checks.quote_supported("", text)


def test_vote_result_from_details_and_odd_amounts():
    assert checks.result_from_details("majority in favour by show of hands") == "Carried"
    assert checks.result_from_details("no one opposed") == "Carried"
    assert checks.result_from_details("unanimous") == "Carried unanimously"
    assert checks.result_from_details("3 for, 5 against; motion defeated") == "Defeated"
    assert checks.odd_amounts("a total of $12,000 and 340.25 cents") == ["and 340.25 cents"]
    assert checks.odd_amounts("$18,240.55 and $12.50") == []


def test_same_motion_under_two_headings_is_merged():
    a = Section("", "Expenses", motions=[Motion("That the payment of $18,240.55 to the printer for the spring "
                                                "newsletter be approved", "Sam Lee", "", "Unclear")])
    b = Section("", "Spring Newsletter", motions=[
        Motion("That the payment of $18,000 and change be approved", "Sam Lee", "Ana Cruz", "Carried"),
        Motion("That the meeting adjourn", "Ana Cruz", "", "Carried")])
    _dedupe_across_sections([a, b])
    assert a.motions == []
    assert [m.text for m in b.motions][0].startswith("That the payment of $18,240.55")  # most exact figure
    assert b.motions[0].seconded_by == "Ana Cruz" and b.motions[0].result == "Carried"
    assert len(b.motions) == 2


def test_duplicate_action_items_across_headings():
    a = Section("", "Bylaws", action_items=[ActionItem("Form a committee to revise the bylaws", "Jordan Ellis")])
    b = Section("", "Other", action_items=[ActionItem("Revise the bylaws through a committee", "Jordan Ellis"),
                                            ActionItem("Book the hall", "Mina Haddad")])
    _dedupe_across_sections([a, b])
    assert len(a.action_items) == 1 and [x.task for x in b.action_items] == ["Book the hall"]


class _Client:
    def __init__(self, reply):
        self.reply = reply

    def chat_json(self, system, user, schema):
        return self.reply


def test_vague_headings_last_and_housekeeping_dropped():
    raw = [
        ("Other Business", {"key_points": ["Volunteer appreciation night"]}),
        ("Technical Issues", {"key_points": ["Audio problems"]}),
        ("Treasurer's Report", {"key_points": ["Balance reported"]}),
        ("Adjournment", {"motions": [{"motion": "That the meeting adjourn"}]}),
    ]
    reply = {"headings": [{"title": "Other Business", "topic_numbers": [1]},
                          {"title": "Technical Issues", "topic_numbers": [2]},
                          {"title": "Treasurer's Report", "topic_numbers": [3]},
                          {"title": "Adjournment", "topic_numbers": [4]}]}
    titles = [s.title for s in _consolidate_topics(_Client(reply), raw)]
    assert titles == ["Treasurer's Report", "Other Business", "Adjournment"]


def test_login_label_matches_name_said_in_meeting():
    transcript = ("Ana Cruz: Can I have a mover?\nDkim's iPad: I so move. Daniel Kim.\n"
                  "Ana Cruz: Thanks.\nDkim's iPad: You're welcome.\n")
    _, spoke, _ = names.tidy_speakers(transcript)
    assert spoke == ["Ana Cruz", "Daniel Kim"]


def test_motions_filed_one_item_early_are_moved():
    from minutes.pipeline import Section, Motion, _refile_motions
    agenda = [Section("1", "Call to Order"), Section("2", "Approval of the Agenda"),
              Section("3", "Approval of the Minutes of the Spring General Meeting"),
              Section("4", "Appointment of the Auditor"), Section("5", "Adjournment")]
    agenda[0].motions.append(Motion("That the agenda be approved as circulated."))
    agenda[1].motions.append(Motion("That the minutes of the spring general meeting be approved."))
    agenda[2].motions.append(Motion("That Smith LLP be appointed as auditor."))
    agenda[3].motions.append(Motion("That the meeting be adjourned."))
    agenda[3].motions.append(Motion("That the auditor's fee be capped at $5,000."))
    _refile_motions(agenda)
    assert [m.text[:14] for m in agenda[1].motions] == ["That the agend"]
    assert [m.text[:14] for m in agenda[2].motions] == ["That the minut"]
    assert {m.text[:14] for m in agenda[3].motions} == {"That Smith LLP", "That the audit"}
    assert [m.text[:14] for m in agenda[4].motions] == ["That the meeti"]
    assert agenda[0].motions == []


def test_meeting_business_is_not_an_action_item():
    from minutes.pipeline import _is_meeting_business
    secs = [{"motions": [{"motion": "That Clarke and Doyle LLP be appointed as auditor for the 2026-27 fiscal year"}]}]
    for task in ["Move the motion to approve the agenda", "Second the motion to pay Riverside Printing",
                 "Adjourn the meeting", "Confirm quorum", "Approve minutes of last year's AGM",
                 "Pause the recording", "Motion to adjourn the meeting", "Move the motion to hold an in camera session",
                 "Appoint auditor for the 2026-2027 fiscal year"]:
        assert _is_meeting_business({"task": task}, secs), task
    for task in ["Send the volunteer sign-up form to all members", "File the annual charity return",
                 "Contact the school about a food drive", "Confirm the venue booking and pay the deposit",
                 "Notify the landlord of the lease renewal decision", "Circulate the draft auditor RFP",
                 "Recommend to the board that Clarke and Doyle LLP be appointed as auditor for 2026-27"]:
        assert not _is_meeting_business({"task": task}, secs), task


def test_teams_word_transcript_with_cue_lines():
    """Older Teams .docx download: timing line, the name on its own line, then the words (no blank lines)."""
    text = ("0:0:0.0 --> 0:0:4.120\nJordan Ellis\nGood evening, let's get started.\n"
            "0:0:4.120 --> 0:0:6.300\nJordan Ellis\nFirst item is the agenda.\n"
            "0:0:6.300 --> 0:0:8.0\nMina Haddad (Guest)\nSo moved.\n"
            "0:0:8.0 --> 0:0:9.500\nSam O'Neil\nSecond.\n")
    assert normalize_transcript(text) == ("Jordan Ellis: Good evening, let's get started. First item is the agenda.\n"
                                          "Mina Haddad (Guest): So moved.\nSam O'Neil: Second.")


def test_teams_word_transcript_with_name_and_time_lines():
    """Newer Teams .docx download: 'Name   0:03' then the words."""
    text = ("Board meeting transcript\nJordan Ellis   0:03\nGood evening, let's get started.\n"
            "Mina Haddad   0:15\nSo moved.\nSam O'Neil   0:17\nSecond.\nJordan Ellis   0:20\nCarried.\n")
    assert normalize_transcript(text) == ("Board meeting transcript\nJordan Ellis: Good evening, let's get started.\n"
                                          "Mina Haddad: So moved.\nSam O'Neil: Second.\nJordan Ellis: Carried.")


def test_zoom_vtt_with_name_prefix():
    vtt = ("WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\nJordan Ellis: Let's start.\n\n"
           "2\n00:00:03.000 --> 00:00:05.000\nMina Haddad: So moved.\n")
    assert normalize_transcript(vtt) == "Jordan Ellis: Let's start.\nMina Haddad: So moved."
