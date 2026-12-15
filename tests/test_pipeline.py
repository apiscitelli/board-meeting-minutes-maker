# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests that run the whole program with a fake model, so no real AI engine is needed.

Run with:  python -m pytest tests
"""

import sys
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes import prompts  # noqa: E402
from minutes.pipeline import (Settings, detect_speakers, generate_minutes, merge_names,  # noqa: E402
                              split_into_chunks)
from minutes.readers import read_document  # noqa: E402
from minutes.writer import write_docx  # noqa: E402

EXAMPLES = ROOT / "examples"


class FakeClient:
    """Returns canned answers shaped like the model's, chosen by the schema requested."""

    model = "fake"

    def __init__(self, with_agenda: bool):
        self.with_agenda = with_agenda
        self.calls = []
        self.chunk_calls = 0

    def chat_json(self, system, user, schema):
        self.calls.append(schema)
        if schema is prompts.AGENDA_SCHEMA:
            return {"items": [
                {"number": "1", "title": "Call to Order and Land Acknowledgement"},
                {"number": "2", "title": "Approval of the Agenda"},
                {"number": "3", "title": "Approval of the Minutes of October 21, 2026"},
                {"number": "4", "title": "Reports"},
                {"number": "4.1", "title": "Treasurer's Report"},
                {"number": "4.2", "title": "Executive Director's Report"},
                {"number": "5", "title": "New Business"},
                {"number": "5.1", "title": "Holiday Hamper Program"},
                {"number": "5.2", "title": "Volunteer Recognition Event"},
                {"number": "6", "title": "Other Business"},
                {"number": "7", "title": "Adjournment"},
            ]}
        if schema is prompts.CHUNK_SCHEMA or "sections" in schema.get("properties", {}):
            if self.with_agenda:
                enum = schema["properties"]["sections"]["items"]["properties"]["agenda_item"]["enum"]
                assert "4.1" in enum and enum[-1] == "OTHER"
            self.chunk_calls += 1
            ref = (lambda n, t: n) if self.with_agenda else (lambda n, t: t)
            if self.chunk_calls == 1:
                return {
                    "meeting_info": {"date": "", "location": "", "chair": "Maria Lopez",
                                     "recorder": "Grace Chen", "called_to_order_time": "7:03 p.m.",
                                     "adjourned_time": "", "quorum": "Seven of nine directors present; quorum confirmed.",
                                     "present": ["Maria", "Priya Singh"], "regrets": ["Tom", "Aisha"],
                                     "guests": ["Daniel Okafor (Executive Director)"]},
                    "sections": [
                        {"agenda_item": ref("2", "Approval of the Agenda"), "key_points": [], "decisions": [],
                         "action_items": [],
                         "motions": [{"motion": "That the agenda be approved as presented",
                                      "moved_by": "Priya Singh", "seconded_by": "James Wilson",
                                      "result": "Carried", "vote_details": ""}]},
                        {"agenda_item": ref("4.1", "Treasurer's Report"),
                         "key_points": ["Operating account balance about $84,000 as of October 31",
                                        "Van fuel and repairs 30% over budget"],
                         "decisions": [], "motions": [],
                         "action_items": [{"task": "Bring delivery van replacement options",
                                           "owner": "Finance Committee", "due": "January meeting",
                                           "quote": "can the finance committee bring options to the January meeting"},
                                          {"task": "Invented task nobody agreed to", "owner": "Kevin Brown",
                                           "due": "", "quote": "I will repaint the office next Tuesday"}]},
                    ],
                }
            return {
                "meeting_info": {"date": "", "location": "", "chair": "", "recorder": "",
                                 "called_to_order_time": "", "adjourned_time": "8:14 p.m.", "quorum": "",
                                 "present": ["Kevin Brown"], "regrets": [], "guests": []},
                "sections": [
                    {"agenda_item": ref("4.1", "Treasurer report"),  # repeated from the overlap
                     "key_points": ["Van fuel and repairs were 30% over budget"], "decisions": [], "motions": [],
                     "action_items": [{"task": "Bring delivery van replacement options", "owner": "",
                                       "quote": "Priya, can the finance committee bring options to the January meeting?",
                                       "due": ""}]},
                    {"agenda_item": ref("5.1", "Holiday Hamper Program"),
                     "key_points": ["Staff proposed 450 hampers at about $27,000"],
                     "decisions": [],
                     "motions": [{"motion": "That the board approve the holiday hamper program for up to 450 "
                                            "hampers with a maximum $8,000 reserve draw",
                                  "moved_by": "Laura Tremblay", "seconded_by": "Kevin Brown",
                                  "result": "Carried", "vote_details": "6 in favour, 1 opposed"}],
                     "action_items": []},
                    {"agenda_item": "OTHER", "key_points": ["Board self-evaluation survey closes December 1"],
                     "decisions": [], "motions": [], "action_items": []},
                ],
            }
        if schema is prompts.ACTIONS_SCHEMA:
            # The separate action pass repeats one the main pass found, and finds one it missed.
            return {"action_items": [
                {"task": "Bring delivery van replacement options", "owner": "Finance Committee", "due": "",
                 "quote": "can the finance committee bring options to the January meeting"},
                {"task": "Order hamper boxes", "owner": "", "due": "", "quote": "nobody said this at all, ever"},
                {"task": "Send the survey link", "owner": "Grace Chen", "due": "end of November",
                 "quote": "Yes, I'll send that by the end of November."}]}
        if schema is prompts.CONSOLIDATE_SCHEMA:
            return {"headings": [{"title": "Treasurer's Report", "topic_numbers": [2]},
                                 {"title": "Approval of the Agenda", "topic_numbers": [1]}]}
        if schema is prompts.SUMMARY_SCHEMA:
            return {"paragraphs": ["The item was discussed."]}
        raise AssertionError("unexpected schema")


def _doc_text(path):
    d = docx.Document(str(path))
    text = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            text.append(" | ".join(c.text for c in row.cells))
    return "\n".join(text)


def test_with_agenda(tmp_path):
    transcript = read_document(EXAMPLES / "sample_transcript.txt")
    agenda = read_document(EXAMPLES / "sample_agenda.txt")
    client = FakeClient(with_agenda=True)
    settings = Settings(org_name="Riverside Community Food Network", meeting_date="November 18, 2026",
                        chunk_words=500, overlap_words=60)
    minutes = generate_minutes(client, transcript, agenda, settings)

    assert minutes.used_agenda
    titles = [s.heading for s in minutes.sections]
    assert titles[0] == "1. Call to Order and Land Acknowledgement"
    assert "4.1 Treasurer's Report" in titles
    # "OTHER" content is filed under the agenda's own "Other Business" item.
    other = next(s for s in minutes.sections if s.title == "Other Business")
    assert other.key_points
    # Duplicate action item from the overlapping excerpt is merged.
    treasurer = next(s for s in minutes.sections if s.number == "4.1")
    assert len(treasurer.action_items) == 1
    # The separate action pass adds one the main pass missed, and drops one with no matching quote.
    tasks = [a.task for s in minutes.sections for a in s.action_items]
    assert "Send the survey link" in tasks and "Order hamper boxes" not in tasks
    assert minutes.info.adjourned_time == "8:14 p.m."
    assert "Maria Lopez" in minutes.info.present and "Maria" not in minutes.info.present
    assert "Kevin Brown" in minutes.info.present

    out = write_docx(minutes, tmp_path / "minutes.docx")
    text = _doc_text(out)
    assert "Minutes of the Board of Directors Meeting" in text
    assert "called to order at 7:03 p.m. by Maria Lopez" in text
    assert "MOTION: That the agenda be approved as presented." in text
    assert "CARRIED (6 in favour, 1 opposed)" in text
    assert "adjourned at 8:14 p.m." in text
    assert "Summary of Action Items" in text
    assert text.count("Call to Order") == 1  # not added twice


def test_without_agenda(tmp_path):
    transcript = read_document(EXAMPLES / "sample_transcript.txt")
    client = FakeClient(with_agenda=False)
    minutes = generate_minutes(client, transcript, None, Settings(chunk_words=500, overlap_words=60))
    assert not minutes.used_agenda
    titles = [s.title for s in minutes.sections]
    # Ordered by first appearance; topics the model left out of its grouping are kept.
    assert titles[:2] == ["Approval of the Agenda", "Treasurer's Report"]
    assert "Holiday Hamper Program" in titles
    out = write_docx(minutes, tmp_path / "minutes.docx")
    text = _doc_text(out)
    assert "1. Call to Order" in text
    assert "Adjournment" in text


def test_chunking_keeps_all_text():
    text = "\n".join(f"Speaker {i}: " + "word " * 50 for i in range(40))
    chunks = split_into_chunks(text, 300, 40)
    assert len(chunks) > 1
    assert chunks[0][0] == ""
    assert chunks[1][0]  # later chunks carry some previous context
    joined = "\n".join(excerpt for _, excerpt in chunks)
    assert joined.split() == text.split()


def test_speaker_detection_and_names():
    transcript = "Maria Lopez: hi\nMaria Lopez: again\n[00:01:02] Kevin Brown: x\nKevin Brown: y\nMotion: z\nMotion: q"
    assert detect_speakers(transcript) == ["Maria Lopez", "Kevin Brown"]
    assert merge_names(["Maria"], ["Maria Lopez", "Priya"]) == ["Maria Lopez", "Priya"]


def test_reads_docx(tmp_path):
    d = docx.Document()
    d.add_paragraph("1. Call to Order")
    d.add_paragraph("2. Approval of Agenda")
    path = tmp_path / "agenda.docx"
    d.save(str(path))
    assert "Approval of Agenda" in read_document(path)


def test_abort_stops_a_slow_request():
    """Pressing Cancel must stop a long engine request right away, not when it finishes."""
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    import pytest

    from minutes.llm_client import LlamaServerClient, RequestAborted

    class SlowHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            time.sleep(30)  # a model that takes a long time to answer

    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = LlamaServerClient(f"http://127.0.0.1:{server.server_address[1]}")
    try:
        threading.Timer(0.5, client.abort).start()
        start = time.monotonic()
        with pytest.raises(RequestAborted):
            client.chat("system", "user")
        assert time.monotonic() - start < 5
        with pytest.raises(RequestAborted):  # later requests from this run stop too
            client.chat("system", "user")
    finally:
        server.shutdown()


def test_streaming_reply_and_activity():
    """Replies arrive in pieces; the client joins them and counts them for the status line."""
    import json
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from minutes.llm_client import LlamaServerClient

    seen = {}

    class StreamHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen["stream"] = request["stream"]
            seen["thinking"] = request["chat_template_kwargs"]["enable_thinking"]
            seen["auth"] = self.headers.get("Authorization")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ['{"para', 'graphs": ', '["Done."]}']:
                line = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(("data: " + json.dumps(line) + "\n\n").encode())
                self.wfile.flush()
                time.sleep(0.2)
            self.wfile.write(b"data: [DONE]\n\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = LlamaServerClient(f"http://127.0.0.1:{server.server_address[1]}", api_key="secret")
    snapshots = []
    poller = threading.Timer(0.3, lambda: snapshots.append(client.activity()))
    poller.start()
    try:
        assert client.chat_json("system", "user", {"type": "object"}) == {"paragraphs": ["Done."]}
        assert seen["stream"] is True and seen["thinking"] is False
        assert seen["auth"] == "Bearer secret"
        assert client.last_tokens == 3
        assert snapshots and snapshots[0].request_started is not None and snapshots[0].tokens >= 1
        assert client.activity().request_started is None  # nothing in progress afterwards
    finally:
        server.shutdown()


def test_otter_style_transcript_is_normalized():
    from minutes.transcripts import normalize_transcript
    otter = """Board meeting - Nov 18

Maria Lopez  0:03
Okay, I think we can get started.
We have quorum.

Speaker 2  1:15
Thanks, Maria. I move the agenda.

James Wilson  1:22
Second.

Maria Lopez  1:01:05
All in favour? Carried.
"""
    result = normalize_transcript(otter)
    assert result.splitlines() == [
        "Board meeting - Nov 18",
        "Maria Lopez: Okay, I think we can get started. We have quorum.",
        "Speaker 2: Thanks, Maria. I move the agenda.",
        "James Wilson: Second.",
        "Maria Lopez: All in favour? Carried.",
    ]
    assert detect_speakers(result) == ["Maria Lopez"]  # 'Speaker 2' is not a person
    # Ordinary 'Name: text' transcripts are left alone.
    plain = "Maria Lopez: Hello\nJames Wilson: Hi\nMaria Lopez: Ok\nJames Wilson: Bye"
    assert normalize_transcript(plain) == plain
    assert merge_names([], ["Speaker 2", "Unknown Speaker", "Priya"]) == ["Priya"]


def test_llama_server_stream_parsing():
    from minutes.llm_client import LlamaServerClient
    client = LlamaServerClient("http://127.0.0.1:1")
    assert client._parse_stream_line(b'data: {"choices":[{"delta":{"content":"Hi"}}]}') == ("Hi", False)
    assert client._parse_stream_line(b"data: [DONE]") == ("", True)
    assert client._parse_stream_line(b": keep-alive") == ("", False)


def test_meeting_title_adds_meeting_only_when_missing():
    from minutes.writer import meeting_title
    assert meeting_title("Board of Directors Meeting") == "Board of Directors Meeting"
    assert meeting_title("Annual General Meeting") == "Annual General Meeting"
    assert meeting_title("Finance Committee") == "Finance Committee Meeting"
    assert meeting_title("") == "Board of Directors Meeting"


def test_suggestions_are_not_action_items():
    from minutes.pipeline import _is_tentative
    # Ideas and suggestions nobody took on.
    assert _is_tentative({"quote": "Maybe we should look at a second van at some point."})
    assert _is_tentative({"quote": "It would be good to update the website."})
    assert _is_tentative({"quote": "We could ask the city for a grant."})
    # Someone taking the task on, or being asked to.
    assert not _is_tentative({"quote": "I'll send the form by Friday."})
    assert not _is_tentative({"quote": "Maybe I can call them tomorrow, yes, I'll do that."})
    assert not _is_tentative({"quote": "Jennifer, could you draft the RFP?"})
    assert not _is_tentative({"quote": "I’ll book the room."})
    assert not _is_tentative({"quote": ""})


def test_related_steps_become_one_action_item():
    from minutes.pipeline import ActionItem, Section, _dedupe
    quote = "I'll get quotes from three printers and book the hall for the launch."
    section = Section(number="1", title="Fundraising", action_items=[
        ActionItem(task="Get quotes from three printers", owner="Sam Lee", quote=quote),
        ActionItem(task="Book the hall for the launch", owner="Sam Lee", quote=quote),
        ActionItem(task="Send the thank-you letters", owner="Priya Shah", quote="I'll send the letters."),
    ])
    _dedupe(section)
    tasks = [a.task for a in section.action_items]
    assert tasks == ["Get quotes from three printers; book the hall for the launch", "Send the thank-you letters"]


def test_different_people_keep_separate_action_items():
    from minutes.pipeline import ActionItem, Section, _dedupe
    section = Section(number="2", title="Events", action_items=[
        ActionItem(task="Confirm the venue booking", owner="Sam Lee", quote="Sam, can you confirm the venue?"),
        ActionItem(task="Confirm the caterer booking", owner="Priya Shah", quote="Priya will confirm the caterer."),
    ])
    _dedupe(section)
    assert len(section.action_items) == 2


def test_unclear_action_items_are_kept_and_marked():
    from minutes.pipeline import _keep_action
    # An idea nobody took on is dropped.
    assert not _keep_action({"quote": "Maybe we should do a newsletter at some point.", "owner": ""})
    assert not _keep_action({"quote": "We could ask the city for a grant.", "owner": "everyone"})
    # A tentative task with someone named is kept, marked to confirm.
    item = {"quote": "Maybe I'll look into the rain barrels.", "owner": "Farida", "firm": True}
    assert _keep_action(item) and item["firm"] is False
    # The model itself unsure: kept, marked.
    item = {"quote": "Gus, you'll look at grants?", "owner": "Gus", "firm": "false"}
    assert _keep_action(item) and item["firm"] is False
    # A firm task stays firm.
    item = {"quote": "I'll send the form by Friday.", "owner": "Lena", "firm": True}
    assert _keep_action(item) and item["firm"] is True


def test_confirm_mark_in_minutes(tmp_path):
    import docx
    from minutes.pipeline import ActionItem, MeetingInfo, Minutes, Section
    from minutes.writer import write_docx
    section = Section(number="1", title="Water bill", action_items=[
        ActionItem(task="Look into rain barrels", owner="Farida Haddad", confirm=True),
        ActionItem(task="Call the city", owner="Farida Haddad")])
    out = tmp_path / "m.docx"
    write_docx(Minutes(org_name="Garden", meeting_type="Board of Directors Meeting", info=MeetingInfo(), sections=[section], used_agenda=False), out)
    text = "\n".join(p.text for p in docx.Document(out).paragraphs)
    table = "\n".join(c.text for t in docx.Document(out).tables for r in t.rows for c in r.cells)
    assert "Look into rain barrels – Farida Haddad [confirm action item]" in text
    assert "Call the city – Farida Haddad" in text and "Call the city – Farida Haddad [" not in text
    assert "Look into rain barrels [confirm action item]" in table


def test_summary_padding_is_removed():
    """Padding seen in a real run on the bundled sample meeting."""
    from minutes.pipeline import Motion, Section, tidy_summary

    def tidy(title, paragraphs, motion=False):
        return tidy_summary(paragraphs, Section(number="1", title=title, motions=[Motion(text="x")] if motion else []))

    assert tidy("Call to Order", ["The meeting was called to order at 7:03 p.m. as per the scheduled start time. "
                                  "A land acknowledgement was delivered."]) == ["A land acknowledgement was delivered."]
    agenda = tidy("Approval of the Agenda", [
        "The board considered the motion to approve the agenda as presented. The motion was introduced by Priya "
        "Singh and seconded by James Wilson. The board then voted on the motion.",
        "No objections were raised during the discussion, indicating broad agreement on the proposed agenda items.",
        "The approval of the agenda was a straightforward matter, with no significant debate or dissent. The board "
        "proceeded to the next agenda item without further discussion."], motion=True)
    assert agenda == ["The board considered the motion to approve the agenda as presented. "
                      "No objections were raised during the discussion."]
    other = tidy("Other Business", [
        "The board discussed the 'Other Business' agenda item, focusing on the survey. The secretary reminded "
        "members that the survey is due by December 1st.",
        "[to be confirmed] The board did not address any additional matters beyond the survey reminder."])
    assert other == ["The secretary reminded members that the survey is due by December 1st."]
    assert tidy("Adjournment", [
        "The motion to adjourn was tabled. It was moved by Laura Tremblay and seconded by Maria Lopez, signaling "
        "the end of the session.", "The meeting concluded at 8:14 p.m.", "[to be confirmed]"], motion=True) == []
    # Substance is kept.
    assert tidy("Treasurer's Report", ["Revenue reached 92% of budget. Fuel costs were 30% over budget."]) == \
        ["Revenue reached 92% of budget. Fuel costs were 30% over budget."]


def test_reminder_said_in_the_meeting_is_not_an_action_item():
    from minutes.pipeline import _keep_action
    assert not _keep_action({"quote": "Just a reminder that the board self-evaluation survey closes on December 1st.",
                             "owner": "Kevin Brown"})
    assert _keep_action({"quote": "I'll send a reminder to everyone on Friday.", "owner": "Kevin Brown"})


def test_invented_and_repeated_summary_sentences_are_removed():
    from minutes.pipeline import Section, source_stems, tidy_summary
    transcript = ("Rita Santos: We have 412 players registered for spring. The U10 division is full and we have a "
                  "waiting list of 22 kids. I'll put a call out for volunteer coaches in the newsletter.")
    paragraphs = ["412 players registered for spring, and the U10 division is full with a waiting list of 22 kids. "
                  "It was noted that the process had been streamlined to reduce administrative burden, with a focus "
                  "on improving onboarding efficiency. Rita Santos will put out a newsletter call for volunteer coaches.",
                  "The U10 division is full and has a waiting list of 22 kids."]
    out = tidy_summary(paragraphs, Section(number="3", title="Registration Update"), source_stems(transcript))
    text = " ".join(out)
    assert "412 players" in text and "newsletter" in text
    assert "streamlined" not in text and text.count("waiting list") == 1


def test_spoken_quorum_becomes_minute_wording():
    from minutes.pipeline import tidy_quorum
    assert tidy_quorum("We have seven of our nine directors here, so we do have quorum.") == \
        "Present (7 of 9 directors)."
    assert tidy_quorum("Yes, we have quorum.") == "Present."
    # A "no" or anything unclear is left exactly as said.
    assert tidy_quorum("We do not have quorum yet.") == "We do not have quorum yet."
    assert tidy_quorum("Quorum present (6 of 8).") == "Quorum present (6 of 8)."


def test_invented_call_to_order_motion_is_dropped():
    from minutes.pipeline import Section, _add_content
    section = Section(number="1", title="Call to Order")
    _add_content(section, {"motions": [
        {"motion": "That the meeting is called to order.", "result": "Carried"},
        {"motion": "That the meeting be called to order.", "moved_by": "Ann Lee", "result": "Carried"}]})
    assert [m.moved_by for m in section.motions] == ["Ann Lee"]
