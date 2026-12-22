# SPDX-License-Identifier: AGPL-3.0-or-later
"""The AI sometimes gets stuck writing the same lines over and over. These tests cover stopping it
early, retrying with repeats discouraged, and keeping the good part of a cut-off reply."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from minutes import llm_client
from minutes.llm_client import AVOID_REPEATS, LlamaServerClient, repeats_at_end, salvage_json

SECTION = ('    {\n      "agenda_item": "7.2",\n      "key_points": ["Gala date confirmed as April 17."],\n'
           '      "motions": [],\n      "decisions": [],\n      "action_items": []\n    },\n')
GOOD = ('{\n  "meeting_info": {"chair": "Helen Park", "present": ["Helen Park", "Omar Haddad"]},\n'
        '  "sections": [\n    {\n      "agenda_item": "3",\n      "key_points": ["Agenda approved."],\n'
        '      "motions": [{"motion": "That the agenda be approved.", "mover": "Omar Haddad"}],\n'
        '      "decisions": [],\n      "action_items": []\n    },\n')
LOOPED = GOOD + SECTION * 8 + '    {\n      "agenda_item": "7.2",\n      "key_po'


def test_a_long_block_repeated_three_times_is_a_loop():
    assert repeats_at_end(GOOD + SECTION * 3) == len(SECTION)
    # It does not matter where in the block the text stops.
    assert repeats_at_end(GOOD + SECTION * 3 + SECTION[:50])
    assert not repeats_at_end(GOOD + SECTION * 2)
    # Small models sometimes write nothing but spaces; that is a loop too.
    assert repeats_at_end(GOOD + " " * 1000)


def test_short_repeats_and_normal_minutes_are_not_loops():
    # (A short phrase repeated for hundreds of characters is a loop too; a few times is not.)
    assert not repeats_at_end("Thank you. " * 10)
    assert not repeats_at_end(" " * 200)
    varied = "".join(SECTION.replace("7.2", f"7.{n}") for n in range(1, 9))
    assert not repeats_at_end(GOOD + varied)


def test_salvage_keeps_the_complete_part_and_drops_repeats():
    value = salvage_json(LOOPED)
    assert value["meeting_info"]["chair"] == "Helen Park"
    assert [s["agenda_item"] for s in value["sections"]] == ["3", "7.2"]
    assert value["sections"][0]["motions"][0]["mover"] == "Omar Haddad"


def test_salvage_copes_with_brackets_and_quotes_inside_text():
    text = '{"sections": [{"key_points": ["He said \\"[ok]\\" {fine}"]}, {"key_points": ["cut'
    assert salvage_json(text) == {"sections": [{"key_points": ['He said "[ok]" {fine}']}]}


def test_salvage_gives_up_when_nothing_complete_is_left():
    assert salvage_json('{"meeting_info": {"chair": "He') is None
    assert salvage_json("no json here") is None


def _client_with_replies(monkeypatch, replies, looped=False):
    client = LlamaServerClient("http://127.0.0.1:1")
    calls = []

    def fake_chat(system, user, schema=None, max_tokens=None, extra=None):
        calls.append(extra)
        client.last_looped = looped
        return replies[len(calls) - 1]

    monkeypatch.setattr(client, "chat", fake_chat)
    return client, calls


def test_the_retry_discourages_repeats(monkeypatch):
    client, calls = _client_with_replies(monkeypatch, [LOOPED, '{"ok": true}'])
    assert client.chat_json("s", "u", {"type": "object"}) == {"ok": True}
    assert calls == [None, AVOID_REPEATS]
    assert client.last_salvaged is False


def test_a_reply_stopped_for_repeating_is_kept_without_asking_again(monkeypatch):
    client, calls = _client_with_replies(monkeypatch, [LOOPED, '{"ok": true}'], looped=True)
    value = client.chat_json("s", "u", {"type": "object"})
    assert calls == [None]
    assert client.last_salvaged is True
    assert [s["agenda_item"] for s in value["sections"]] == ["3", "7.2"]


def test_when_both_tries_fail_the_longer_good_part_is_kept(monkeypatch):
    longer = GOOD + SECTION.replace("7.2", "7.1") + SECTION * 3
    client, calls = _client_with_replies(monkeypatch, [LOOPED, longer])
    value = client.chat_json("s", "u", {"type": "object"})
    assert client.last_salvaged is True
    assert [s["agenda_item"] for s in value["sections"]] == ["3", "7.1", "7.2"]


def test_when_nothing_can_be_kept_the_error_stands(monkeypatch):
    client, _ = _client_with_replies(monkeypatch, ['{"a": "', "not json"])
    try:
        client.chat_json("s", "u", {"type": "object"})
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_the_stream_stops_as_soon_as_the_reply_repeats(monkeypatch):
    monkeypatch.setattr(llm_client, "LOOP_CHECK_EVERY", 4)
    pieces = [GOOD] + [SECTION] * 200
    sent = []

    class StreamHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for piece in pieces:
                    data = {"choices": [{"delta": {"content": piece}}]}
                    self.wfile.write(f"data: {json.dumps(data)}\n\n".encode())
                    self.wfile.flush()
                    sent.append(piece)
                self.wfile.write(b"data: [DONE]\n\n")
            except OSError:
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = LlamaServerClient(f"http://127.0.0.1:{server.server_address[1]}")
        reply = client.chat("s", "u")
        assert client.last_looped is True
        assert len(reply) < len(GOOD) + 10 * len(SECTION)
        assert salvage_json(reply)["meeting_info"]["chair"] == "Helen Park"
    finally:
        server.shutdown()
