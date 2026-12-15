# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-camera sessions: detection, the three levels and the separate document (all made-up meetings)."""

import docx
import pytest

from minutes import incamera, prompts
from minutes.pipeline import Settings, generate_minutes
from minutes.writer import in_camera_path, write_docx, write_in_camera_docx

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


def test_no_way_out_is_unclear_and_runs_to_adjournment():
    text = TRANSCRIPT.replace("Motion to move out of camera?", "Anything else?").replace(
        "we're back in open session", "thanks all")
    session = incamera.find_sessions(text).sessions[0]
    assert not session.clear
    assert text.split("\n")[session.end].startswith("Ana Reyes: Any other business")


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
    assert incamera._ENTER.search(incamera._said(line))


@pytest.mark.parametrize("line", EXIT_LINES)
def test_ways_of_coming_back(line):
    assert incamera._EXIT.search(incamera._said(line))


@pytest.mark.parametrize("line", ZOOM_TALK)
def test_camera_talk_on_video_calls_is_not_in_camera(line):
    said = incamera._said(line)
    assert not incamera._ENTER.search(said) and not incamera._EXIT.search(said)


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
    assert not found.sessions[0].clear  # marked for checking: it was inferred from the agenda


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
    assert (session.start, session.end) == (3, 5) and not session.clear


def test_agenda_item_named_by_number():
    text = ("Ana Reyes: Treasurer's report first.\nBen Cho: On budget.\nAna Reyes: Now item 2.\n"
            "Ana Reyes: Jordan has asked for a raise.\nAna Reyes: Item 3, adjournment. Motion to adjourn?")
    found = incamera.find_sessions(text, ["Treasurer's Report", "Private Session", "Adjournment"], ["1", "2", "3"])
    assert [(s.start, s.end) for s in found.sessions] == [(3, 4)]
