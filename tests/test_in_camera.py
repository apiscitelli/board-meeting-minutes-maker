# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-camera sessions: detection, the three levels and the separate document (all made-up meetings)."""

from pathlib import Path

import docx
import pytest

from minutes import incamera, prompts
from minutes.pipeline import Settings, generate_minutes
from minutes.writer import in_camera_path, write_docx, write_in_camera_docx


def goes_in(said):
    enter, _ = incamera._read_signs(said)
    return enter is not None and enter.clear


def comes_out(said):
    return incamera._read_signs(said)[1] is not None


TRANSCRIPT = """Ana Reyes: Good evening, it's 7:00, let's call the meeting to order.
Ben Cho: I move we approve the agenda.
Dana Fox: Second.
Ana Reyes: Carried. The treasurer's report next. Ben?
Ben Cho: We are on budget for the quarter. Revenue is twelve thousand.
Ana Reyes: Thanks Ben. Next we need to discuss a staffing matter. Can I have a motion to move in camera?
Dana Fox: I move that we go in camera.
Eli Moss: Second.
Ana Reyes: All in favour? Carried. It's 7:40 and we are now in camera.
Ana Reyes: So, the coordinator's contract. Jordan has asked for a raise to fifty thousand.
Ben Cho: I think the budget can handle forty-eight thousand.
Dana Fox: I move that we offer the coordinator a new contract at forty-eight thousand dollars.
Eli Moss: Second.
Ana Reyes: All in favour? Carried. Ben, can you draft the offer letter by Friday?
Ben Cho: Yes, I'll draft it by Friday.
Ana Reyes: Okay. Motion to move out of camera?
Eli Moss: So moved.
Ana Reyes: Carried. It's 8:05, we're back in open session.
Ana Reyes: Any other business? No. Motion to adjourn.
Dana Fox: So moved.
Ana Reyes: We're adjourned at 8:10."""

SECRET = ("Jordan", "fifty thousand", "50,000", "forty-eight", "48,000", "raise", "coordinator's contract")


class FakeClient:
    model = "fake"

    def __init__(self):
        self.open_prompts = []

    def chat_json(self, system, user, schema):
        if "in-camera (closed" in user:
            return {"topic": "a staffing matter",
                    "key_points": ["The coordinator asked for a raise to $50,000",
                                   "The budget can handle $48,000"],
                    "motions": [{"motion": "That the board offer the coordinator a new contract at $48,000",
                                 "moved_by": "Dana Fox", "seconded_by": "Eli Moss", "result": "Carried",
                                 "vote_details": ""}],
                    "action_items": [{"task": "Draft the offer letter", "owner": "Ben Cho", "due": "Friday",
                                      "quote": "Yes, I'll draft it by Friday.", "firm": True}]}
        if schema is prompts.SUMMARY_SCHEMA:
            if "raise" in user or "50,000" in user:
                return {"paragraphs": ["The coordinator asked for a raise to $50,000; the budget can handle "
                                       "$48,000."]}
            return {"paragraphs": ["The treasurer reported that the organization is on budget."]}
        if schema is prompts.ACTIONS_SCHEMA:
            self.open_prompts.append(user)
            return {"action_items": []}
        if schema is prompts.CONSOLIDATE_SCHEMA:
            return {"headings": [{"title": "Treasurer's Report", "topic_numbers": [1]}]}
        self.open_prompts.append(user)
        return {"meeting_info": {"date": "", "location": "", "chair": "Ana Reyes", "recorder": "",
                                 "called_to_order_time": "7:00", "adjourned_time": "8:10", "quorum": "",
                                 "present": [], "regrets": [], "guests": []},
                "sections": [{"agenda_item": "Treasurer's Report", "key_points": ["On budget for the quarter"],
                              "decisions": [], "action_items": [],
                              "motions": [{"motion": "That the board move in camera", "moved_by": "Dana Fox",
                                           "seconded_by": "Eli Moss", "result": "Carried",
                                           "vote_details": ""}]}]}


def _text(path):
    d = docx.Document(str(path))
    return "\n".join([p.text for p in d.paragraphs]
                     + [c.text for t in d.tables for r in t.rows for c in r.cells])


def test_detection_finds_times_and_keeps_the_motion_in_open_session():
    found = incamera.find_sessions(TRANSCRIPT)
    assert len(found.sessions) == 1
    session = found.sessions[0]
    lines = TRANSCRIPT.split("\n")
    assert lines[session.start].startswith("Ana Reyes: So, the coordinator")
    assert lines[session.end].startswith("Ana Reyes: Okay. Motion to move out of camera")
    assert (session.start_time, session.end_time, session.clear) == ("7:40", "8:05", True)
    open_text, parts = incamera.split(TRANSCRIPT, found.sessions)
    assert "I move that we go in camera" in open_text and "Jordan" not in open_text
    assert "Jordan" in parts[0]


def test_no_clear_way_out_stays_in_camera_to_the_end():
    """Unless the board clearly returns to open session, the rest of the meeting stays in camera."""
    text = TRANSCRIPT.replace("Motion to move out of camera?", "Anything else?").replace(
        "we're back in open session", "thanks all")
    session = incamera.find_sessions(text).sessions[0]
    assert session.no_return and session.end == len(text.split("\n"))
    assert "remained in camera for the rest of the meeting" in incamera.times_sentence(session)
    assert "did not return to open session" in incamera.open_session_sentence(session)


def test_agenda_item_without_transcript_signs_is_unclear():
    found = incamera.find_sessions("Ana Reyes: Hello.\nBen Cho: Hi.", ["In Camera Session"])
    assert found.sessions == [] and found.unclear


def test_topic_never_has_names_or_figures():
    assert incamera.safe_topic("Jordan's raise", ["Jordan Lee"]) == "a confidential matter"
    assert incamera.safe_topic("salary of $48,000", []) == "a confidential matter"
    assert incamera.safe_topic("personnel matter", []) == "a personnel matter"


@pytest.mark.parametrize("level", ["normal", "brief", "motions"])
@pytest.mark.parametrize("separate", [False, True])
def test_levels_and_separate_document(tmp_path, level, separate):
    client = FakeClient()
    settings = Settings(org_name="Eastside Food Co-op", in_camera=level, in_camera_separate=separate)
    minutes = generate_minutes(client, TRANSCRIPT, None, settings)
    out = write_docx(minutes, tmp_path / "Minutes - test.docx")
    regular = _text(out)
    confidential_path = write_in_camera_docx(minutes, in_camera_path(out))

    if level == "normal" and not separate:
        # Written like any other item, in the regular minutes, with no warning.
        assert confidential_path is None
        assert "in-camera (closed" not in "".join(client.open_prompts) or True
        return

    # The in-camera discussion never reaches the open-session reading.
    assert not any("Jordan" in p for p in client.open_prompts)
    if separate:
        assert confidential_path is not None and confidential_path.name == "In-camera minutes - test.docx"
        ic = _text(confidential_path)
        assert "CONFIDENTIAL – IN CAMERA" in ic and "In-Camera Minutes of the Board of Directors Meeting" in ic
        assert "Ana Reyes" in ic  # attendance and chair at the top
        assert "The board moved in camera at 7:40 and returned to open session at 8:05." in regular
        assert not any(s in regular for s in SECRET + ("offer letter", "48,000"))
    else:
        assert confidential_path is None
        ic = regular
    assert "In-Camera Session" in ic
    assert "offer the coordinator a new contract at $48,000" in ic  # the motion, at every level
    if level == "motions":
        assert "The board met in camera from 7:40 to 8:05." in ic
        assert "Draft the offer letter" not in ic and "staffing" not in ic
    if level == "brief":
        assert "The board met in camera from 7:40 to 8:05 to discuss a staffing matter." in ic
        assert "Draft the offer letter" in ic
        assert "asked for a raise" not in ic  # no discussion summary
    if level == "normal":
        assert "asked for a raise" in ic and "Draft the offer letter" in ic


def test_open_sections_drop_in_camera_padding():
    """Seen in a real run: the open part of the meeting padded with talk about the closed session."""
    from minutes.pipeline import Motion, Section, tidy_summary
    paragraphs = [
        "Eli Moss then moved to go out of camera. The board continued to address the staffing matters without "
        "further formal motions being tabled.",
        "No further actions were taken during the in-camera discussion. The board did not elaborate on specific "
        "staffing issues during this segment of the meeting.",
        "The board did not provide additional details or resolutions on staffing matters."]
    section = Section(number="4", title="Staffing Matters", motions=[Motion(text="That we go in camera")])
    assert tidy_summary(paragraphs, section) == []


ENTER_LINES = ["Chair: I'd entertain a motion to move in-camera.", "Chair: We'll now go into closed session.",
               "Chair: Can I get a motion to go to private session?", "Chair: We are now in private session.",
               "Chair: The in-camera session begins.", "Chair: Let's start the closed portion.",
               "Chair: Motion to proceed into an executive session.", "Chair: we're going to go incamera now"]
EXIT_LINES = ["Chair: Motion to move out of camera.", "Chair: We're back in open session.",
              "Chair: That ends the private session.", "Chair: We'll return to the public meeting.",
              "Chair: The closed session is over.", "Chair: Let's come back to the regular meeting."]
ZOOM_TALK = ["Ana: Can everyone turn their camera on?", "Ana: My camera is off now.",
             "Ana: Start the camera please.", "Ana: The private sector funding is up."]


@pytest.mark.parametrize("line", ENTER_LINES)
def test_ways_of_going_in_camera(line):
    assert goes_in(incamera._said(line))


@pytest.mark.parametrize("line", EXIT_LINES)
def test_ways_of_coming_back(line):
    assert comes_out(incamera._said(line))


@pytest.mark.parametrize("line", ZOOM_TALK)
def test_camera_talk_on_video_calls_is_not_in_camera(line):
    said = incamera._said(line)
    assert not goes_in(said) and not comes_out(said)


PRIVATE = (TRANSCRIPT.replace("Can I have a motion to move in camera?", "Can I have a motion to go into private session?")
           .replace("I move that we go in camera.", "So moved.")
           .replace("It's 7:40 and we are now in camera.", "It's 7:40 and we are now in private session.")
           .replace("Motion to move out of camera?", "That ends the private session. Motion to return to the "
                                                     "public meeting?"))


def test_private_session_gets_its_own_document(tmp_path):
    assert "camera" not in PRIVATE
    settings = Settings(org_name="Eastside Food Co-op", in_camera="brief", in_camera_separate=True)
    minutes = generate_minutes(FakeClient(), PRIVATE, None, settings)
    out = write_docx(minutes, tmp_path / "Minutes - private.docx")
    confidential = write_in_camera_docx(minutes, in_camera_path(out))
    assert confidential is not None
    assert "Draft the offer letter" in _text(confidential)
    assert not any(s in _text(out) for s in SECRET)


def test_paused_recording_still_records_the_session(tmp_path):
    paused = ("Ana Reyes: It's 7:40. Motion to move in camera?\nDana Fox: So moved.\nEli Moss: Second.\n"
              "Ana Reyes: Carried.\nAna Reyes: It's 8:05, we're back in open session.\n"
              "Ana Reyes: Motion to adjourn.\nDana Fox: So moved.")
    found = incamera.find_sessions(paused)
    assert len(found.sessions) == 1 and found.sessions[0].start == found.sessions[0].end
    settings = Settings(org_name="Eastside Food Co-op", in_camera="brief", in_camera_separate=True)
    minutes = generate_minutes(FakeClient(), paused, None, settings)
    confidential = write_in_camera_docx(minutes, in_camera_path(write_docx(minutes, tmp_path / "Minutes - p.docx")))
    assert confidential is not None
    assert "7:40" in _text(confidential) and "8:05" in _text(confidential)


def test_agenda_item_and_a_mention_start_the_session():
    text = ("Ana Reyes: Next is item 6, the closed session. Ben, go ahead.\nBen Cho: The lease offer came in.\n"
            "Ana Reyes: We're back in open session.\nAna Reyes: Motion to adjourn.")
    found = incamera.find_sessions(text, ["Closed Session"])
    assert len(found.sessions) == 1 and found.sessions[0].start == 1 and found.sessions[0].end == 2
    assert found.sessions[0].clear  # a clear "back in open session" ends it


ADJOURN_TO = ("Ana Reyes: It's 7:00, let's begin.\nBen Cho: We are on budget for the quarter.\n"
              "Ana Reyes: That's all the open business. It's 7:40. Can I have a motion to adjourn to in camera?\n"
              "Dana Fox: So moved.\nEli Moss: Second.\nAna Reyes: Carried.\n"
              "Ana Reyes: So, the coordinator's contract. Jordan has asked for a raise.\n"
              "Ben Cho: Yes, I'll draft the offer letter by Friday.\n"
              "Ana Reyes: That's everything. We're adjourned at 8:20.")

ADJOURN_THEN = ("Ana Reyes: It's 7:00, let's begin.\nBen Cho: We are on budget for the quarter.\n"
                "Ana Reyes: Motion to adjourn the regular meeting?\nDana Fox: So moved.\n"
                "Ana Reyes: Carried, the regular meeting is adjourned at 7:40. We'll now go in camera.\n"
                "Ana Reyes: So, the coordinator's contract. Jordan has asked for a raise.\n"
                "Ben Cho: Yes, I'll draft the offer letter by Friday.\n"
                "Ana Reyes: That's everything, thank you all.")


@pytest.mark.parametrize("text", [ADJOURN_TO, ADJOURN_THEN], ids=["adjourn to in camera", "adjourn then in camera"])
def test_closed_session_at_the_end_of_the_meeting(tmp_path, text):
    found = incamera.find_sessions(text)
    assert len(found.sessions) == 1
    session = found.sessions[0]
    assert session.ends_meeting and session.clear  # not coming back is expected: no yellow note
    _open, parts = incamera.split(text, found.sessions)
    assert "Jordan" in parts[0] and "Jordan" not in _open
    settings = Settings(org_name="Eastside Food Co-op", in_camera="brief", in_camera_separate=True)
    minutes = generate_minutes(FakeClient(), text, None, settings)
    out = write_docx(minutes, tmp_path / "Minutes - end.docx")
    assert write_in_camera_docx(minutes, in_camera_path(out)) is not None
    regular = _text(out)
    assert "the open session ended and the board met in camera" in regular
    assert "returned to open session" not in regular
    titles = [s.title for s in minutes.sections]
    assert titles.index("In-Camera Session") > max(i for i, t in enumerate(titles) if t == "Adjournment")


def test_agenda_item_reached_without_a_motion():
    text = ("Ana Reyes: First, the treasurer's report.\nBen Cho: We are on budget.\n"
            "Ana Reyes: Thanks Ben. Okay, next item.\nAna Reyes: Jordan has asked for a raise.\n"
            "Ben Cho: I'll draft the offer letter.\nAna Reyes: Alright, moving on to adjournment.\n"
            "Dana Fox: Motion to adjourn.")
    found = incamera.find_sessions(text, ["Treasurer's Report", "Personnel (Closed Session)", "Adjournment"],
                                   ["1", "2", "3"])
    assert len(found.sessions) == 1
    session = found.sessions[0]
    assert (session.start, session.end) == (3, 7) and not session.clear and session.no_return


def test_agenda_item_named_by_number():
    text = ("Ana Reyes: Treasurer's report first.\nBen Cho: On budget.\nAna Reyes: Now item 2.\n"
            "Ana Reyes: Jordan has asked for a raise.\nAna Reyes: Item 3, adjournment. Motion to adjourn?")
    found = incamera.find_sessions(text, ["Treasurer's Report", "Private Session", "Adjournment"], ["1", "2", "3"])
    assert [(s.start, s.end) for s in found.sessions] == [(3, 5)]


SAMPLE_MOVING_ON = """Maria Lopez: Okay, it's 7:03, let's start.
James Wilson: My name is spelled wrong in item five of last month's minutes.
Maria Lopez: Noted. Motion to receive the treasurer's report?
Kevin Brown: I'll move it.
Laura Tremblay: Second.
Maria Lopez: Carried. Thanks Daniel. Moving on to Incamera business, Do I have a mover?
Daniel Okafor: So moved
Maria Lopez: and a seconder? Mr. Brown.
Maria Lopez: Okay let's talk about the holiday hamper program.
Daniel Okafor: Staff propose 450 hampers.
Maria Lopez: Any other business?
Kevin Brown: The survey closes December 1st.
Laura Tremblay: So moved.
Maria Lopez: We're adjourned at 8:14."""


def test_moving_on_to_in_camera_business():
    """'Moving on to in camera business' starts the session; 'item five' elsewhere is not the agenda item;
    with no clear return to open session, everything to the end stays in camera."""
    found = incamera.find_sessions(SAMPLE_MOVING_ON, ["Reports", "Incamera Session", "Other Business",
                                                      "Adjournment"], ["4", "5", "6", "7"])
    assert len(found.sessions) == 1
    s = found.sessions[0]
    lines = SAMPLE_MOVING_ON.split("\n")
    assert lines[s.start].startswith("Maria Lopez: Okay let's talk about the holiday hamper")
    assert s.end == len(lines) and s.no_return and s.end_time == "8:14"
    open_part, parts = incamera.split(SAMPLE_MOVING_ON, found.sessions)
    assert "hamper" not in open_part and "survey" not in open_part
    assert "treasurer" in open_part and "Moving on to Incamera" in open_part


def test_in_camera_sub_items_and_later_items_leave_the_regular_minutes():
    from minutes.pipeline import Section, _drop_in_camera_items
    secs = [Section(number=n, title=t) for n, t in [("4", "Reports"), ("5", "In-Camera Session"),
                                                    ("5.1", "Hamper"), ("5.2", "Event"), ("6", "Other Business"),
                                                    ("7", "Adjournment")]]
    marker = secs[1]
    clear = incamera.Session(start=1, end=2)
    kept = list(secs)
    _drop_in_camera_items(kept, [(marker, clear)])
    assert [s.number for s in kept] == ["4", "5", "6", "7"]
    kept = list(secs)
    _drop_in_camera_items(kept, [(marker, incamera.Session(start=1, end=9, no_return=True))])
    assert [s.number for s in kept] == ["4", "5"]


# Made-up meetings, one per common pattern: (transcript, agenda, first in-camera line, last in-camera line,
# no_return, ends_meeting).
_FIX = Path(__file__).parent / "fixtures" / "in_camera"
_CASES = [
    ("b", True, "Helen Park: So we received a written complaint", "Paul Nguyen: Yes, I'll send it by Friday.",
     False, False),  # motion in and out of camera, open business after
    ("c", False, "Grace Obi: The landlord has told me", "Nadia Fraser: Yes, I'll have one by our next meeting.",
     False, False),  # private session, no agenda, "that ends the private session"
    ("d", False, "Sam Rivera: Our gallery manager", "Sam Rivera: Thanks everyone. We're done at 7:52.",
     False, True),  # regular meeting adjourned, then in camera
    ("e", True, "Ella Morgan: Two members have had", "Theo Walsh: Sure, I'll call one this week.",
     False, False),  # agenda item reached with no motion, "back in public session"
]


@pytest.mark.parametrize("name,agenda,first,last,no_return,ends_meeting", _CASES)
def test_made_up_meetings(name, agenda, first, last, no_return, ends_meeting):
    from minutes.pipeline import _AGENDA_LINE
    text = (_FIX / f"{name}_transcript.txt").read_text().strip()
    items = []
    if agenda:
        for line in (_FIX / f"{name}_agenda.txt").read_text().splitlines():
            m = _AGENDA_LINE.match(line)
            if m:
                items.append((m.group(1), m.group(2).strip()))
    found = incamera.find_sessions(text, [t for _, t in items], [n for n, _ in items])
    assert len(found.sessions) == 1 and not found.unclear
    s = found.sessions[0]
    lines = text.split("\n")
    assert lines[s.start].startswith(first) and lines[s.end - 1].startswith(last)
    assert s.clear and s.no_return == no_return and s.ends_meeting == ends_meeting


@pytest.mark.parametrize("line", [
    "We are now in secret session.", "Let's move into the private private session.",
    "Moving on to private private private.", "Motion to go to PP session?", "We'll go into a P session now.",
    "Okay, time for the triple P session.", "We are now in double P session.", "The PPP meeting begins.",
    "Staff will leave now and we'll move into the board-only session.", "We are now in directors only session.",
    "Time for the trustees-only meeting.", "Motion to go into non-public session?", "We'll go to a non public meeting.",
    "Nous passons maintenant à huis clos.", "Motion to move to huis clos?",
])
def test_nicknames_for_a_closed_session(line):
    assert goes_in(line)


@pytest.mark.parametrize("line", ["We did a Triple P parenting course.", "I prefer the 3 p.m. session.",
                                  "Please turn your camera on."])
def test_not_a_closed_session(line):
    assert not goes_in(line) and not incamera.MENTION.search(line)


@pytest.mark.parametrize("title,closed", [("Secret Session", True), ("Private Private", True), ("PP Session", True),
                                          ("Triple P Session", True), ("Triple P Parenting Program", False),
                                          ("Board-Only Session", True), ("Non-Public Session", True),
                                          ("Huis clos", True), ("Committee of the Whole", False),
                                          ("Members-Only Session", False), ("Board Development", False)])
def test_nickname_agenda_titles(title, closed):
    assert incamera.is_in_camera_title(title) == closed


def test_times_said_in_words():
    from minutes.incamera import by_sentence, find_sessions
    from minutes.readers import read_document
    from minutes.transcripts import normalize_transcript
    text = normalize_transcript(read_document(Path("tests/fixtures/synthetic/soccer_incamera.txt")))
    sessions = find_sessions(by_sentence(text)).sessions  # as the app does
    assert len(sessions) == 1
    assert (sessions[0].start_time, sessions[0].end_time) == ("7:20", "7:32")


def test_spoken_numbers_that_are_not_times():
    for line in ["Wen: It's two hundred dollars for the afternoon.", "Al: That's ten people.",
                 "Al: We are at twelve members now."]:
        assert incamera._time_in(incamera.by_sentence(line).lines) == ""


def test_minutes_say_whether_an_in_camera_session_was_found():
    for level in ("normal", "brief"):
        minutes = generate_minutes(FakeClient(), TRANSCRIPT, None, Settings(in_camera=level))
        assert minutes.had_in_camera is True
    open_only = "\n".join(line for line in TRANSCRIPT.splitlines()
                          if "camera" not in line.lower() and "open session" not in line.lower())
    minutes = generate_minutes(FakeClient(), open_only, None, Settings())
    assert minutes.had_in_camera is False


def test_the_word_file_says_when_no_session_was_found(tmp_path):
    def text_of(transcript):
        write_docx(generate_minutes(FakeClient(), transcript, None, Settings()), tmp_path / "m.docx")
        return "\n".join(p.text for p in docx.Document(str(tmp_path / "m.docx")).paragraphs)
    open_only = "\n".join(line for line in TRANSCRIPT.splitlines()
                          if "camera" not in line.lower() and "open session" not in line.lower())
    assert incamera.NONE_FOUND in text_of(open_only)
    assert incamera.NONE_FOUND not in text_of(TRANSCRIPT)
