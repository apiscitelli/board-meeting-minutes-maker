# SPDX-License-Identifier: AGPL-3.0-or-later
"""Transcript options: Who attended and "Speaker 1" names, for one meeting only.

Skipped when there is no display (the Windows build machine has one)."""

import json
import os

import pytest

tk = pytest.importorskip("tkinter")

SENTINEL = "Zebulon Quartermaine"  # a typed name that must never reach the log or a report


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    (tmp_path / "settings.json").write_text(json.dumps({"setup_done": True}))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    import minutes_app
    application = minutes_app.App(root)
    root.update()
    yield application
    try:
        root.destroy()
    except tk.TclError:
        pass
    os.environ.pop("MEETING_MINUTES_DATA", None)


def _transcript(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


SPEAKERS = ("Speaker 1: Okay, it's seven, let's start. I'll chair.\n"
            "Speaker 2: I move we approve the agenda.\n"
            "Speaker 1: Thanks, Sam. Any seconder?\n"
            "Speaker 3: Second.\n"
            "Speaker 1: Carried.\n")
NAMED = ("Maria Lopez: Okay, let's start.\nOmar Haddad: I move we approve the agenda.\n"
         "Maria Lopez: Thank you. Seconder?\nGrace Liu: Second.\n")


def _open(app):
    app._transcript_options()
    app.root.update()
    return app.options_win


def test_rows_appear_only_for_speaker_n_transcripts(app, tmp_path):
    app._set_transcript(_transcript(tmp_path, "named.txt", NAMED))
    win = _open(app)
    assert app.options_speaker_boxes == {}
    shown = [w.cget("text") for w in win.winfo_children()[0].winfo_children() if w.winfo_class() == "TLabel"]
    assert any("no speakers to name" in t for t in shown)
    win.destroy()

    app._set_transcript(_transcript(tmp_path, "speakers.txt", SPEAKERS))
    _open(app)
    boxes = app.options_speaker_boxes
    assert list(boxes) == ["Speaker 1", "Speaker 2", "Speaker 3"]
    # "Thanks, Sam." right after Speaker 2 spoke is only offered as a guess: the box starts empty.
    assert all(v.get() == "" for v in boxes.values())
    frame = app.options_win.winfo_children()[0]
    texts = [w.cget("text") for w in frame.winfo_children() if w.winfo_class() == "TLabel"]
    assert any("(guess)" in t and "can be wrong" in t for t in texts)
    combos = [w for w in frame.winfo_children() if w.winfo_class() == "TCombobox"]
    assert list(combos[1].cget("values")) == ["Sam (guess)"]  # the guess is first in Speaker 2's list
    # Choosing it puts the name alone in the box.
    combos[1].set("Sam (guess)")
    combos[1].event_generate("<<ComboboxSelected>>")
    app.root.update()
    assert boxes["Speaker 2"].get() == "Sam"
    boxes["Speaker 2"].set("")
    app.options_close()
    app.root.update()
    # Closing without choosing names nobody.
    assert app.speaker_names == {}
    # With Who attended typed, the guess uses the full name from it and comes first, still without
    # filling the box.
    app.vars["attendees"].set("Maria Lopez, Sam Okafor")
    _open(app)
    assert app.options_speaker_boxes["Speaker 2"].get() == ""
    frame = app.options_win.winfo_children()[0]
    combos = [w for w in frame.winfo_children() if w.winfo_class() == "TCombobox"]
    assert list(combos[1].cget("values")) == ["Sam Okafor (guess)", "Maria Lopez"]


def test_typed_names_go_to_the_settings_and_the_summary(app, tmp_path, monkeypatch):
    import minutes_app
    app._set_transcript(_transcript(tmp_path, "speakers.txt", SPEAKERS))
    _open(app)
    app.options_attendees.insert("1.0", f"Maria Lopez; {SENTINEL}, Grace Liu")
    app.options_speaker_boxes["Speaker 1"].set("Maria Lopez")
    app.options_speaker_boxes["Speaker 2"].set("")
    app.options_close()
    app.root.update()
    assert app.vars["attendees"].get() == f"Maria Lopez, {SENTINEL}, Grace Liu"
    assert app.speaker_names == {"Speaker 1": "Maria Lopez"}
    assert app.options_summary.get() == "This meeting: 3 attendees, 1 speaker named"

    captured = {}

    class FakeThread:
        def __init__(self, target=None, daemon=None, args=()):
            captured["args"] = args

        def start(self):
            pass
    monkeypatch.setattr(minutes_app.threading, "Thread", FakeThread)
    monkeypatch.setattr(app, "_files_look_right", lambda path: True)
    monkeypatch.setattr(app, "_ensure_model", lambda: True)
    app._start()
    settings = captured["args"][5]
    assert settings.attendees == ["Maria Lopez", SENTINEL, "Grace Liu"]
    assert settings.speaker_names == {"Speaker 1": "Maria Lopez"}

    # Typed names never reach the app's log, the saved settings or the support report.
    log_dir = tmp_path / "logs"
    logged = "".join(p.read_text(encoding="utf-8", errors="replace") for p in log_dir.glob("*")) \
        if log_dir.exists() else ""
    assert SENTINEL not in logged
    assert SENTINEL not in (tmp_path / "settings.json").read_text()
    assert SENTINEL not in app._report_text()


def test_options_are_emptied_after_the_minutes_are_saved_and_not_remembered(app, tmp_path):
    import minutes_app
    app._set_transcript(_transcript(tmp_path, "speakers.txt", SPEAKERS))
    _open(app)
    app.options_attendees.insert("1.0", SENTINEL)
    app.options_speaker_boxes["Speaker 3"].set(SENTINEL)
    app.options_close()
    app.root.update()
    app._save_settings()
    assert SENTINEL not in (tmp_path / "settings.json").read_text()

    app._clear_meeting_fields()
    assert app.vars["attendees"].get() == ""
    assert app.speaker_names == {}
    assert app.options_summary.get() == "This meeting: None set."

    saved = json.loads((tmp_path / "settings.json").read_text())
    assert "attendees" not in saved and "speaker_names" not in saved
    # A restart starts empty too.
    root2 = tk.Tk()
    try:
        again = minutes_app.App(root2)
        assert again.vars["attendees"].get() == "" and again.speaker_names == {}
    finally:
        root2.destroy()


def test_a_different_transcript_forgets_the_speaker_names_but_not_who_attended(app, tmp_path):
    app._set_transcript(_transcript(tmp_path, "speakers.txt", SPEAKERS))
    _open(app)
    app.options_attendees.insert("1.0", "Maria Lopez")
    app.options_speaker_boxes["Speaker 1"].set("Maria Lopez")
    app.options_close()
    app.root.update()
    assert app.speaker_names
    app._set_transcript(_transcript(tmp_path, "other.txt", SPEAKERS))
    assert app.speaker_names == {}
    assert app.vars["attendees"].get() == "Maria Lopez"
    assert app.options_summary.get() == "This meeting: 1 attendee"


def test_the_folded_details_summary_mentions_this_meeting(app, tmp_path):
    app.vars["show_details"].set(False)
    app.vars["attendees"].set("Maria Lopez, Omar Haddad")
    app._show_details_state()
    assert "2 attendees" in app.details_summary.cget("text")


def test_have_a_recording_window_has_the_links_and_opens_the_web_only_on_click(app, monkeypatch):
    import webbrowser
    from tkinter import ttk

    from minutes import RECORDINGS_URL, messages
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opened.append(url) or True)

    text = messages.recording_help_text()
    assert "https://thewh1teagle.github.io/vibe/" in text and "this address may change" in text
    assert "https://github.com/thewh1teagle/vibe" in text
    assert "Vibe is only a suggestion" in text and "Any transcription app that runs on your computer" in text
    assert "Anonymous analytics" in text and "Claude API key" in text and "Save projects" in text

    app.recording_link.event_generate("<Button-1>")
    app.root.update()
    win = app.recording_win
    shown = app.recording_text.get("1.0", "end")
    assert "https://thewh1teagle.github.io/vibe/" in shown and "only a suggestion" in shown
    assert opened == []  # nothing opens by itself

    # Clicking a link opens it.
    box = app.recording_text
    start = box.search("https://github.com/thewh1teagle/vibe", "1.0")
    box.see(start)
    app.root.update()
    x, y, _w, h = box.bbox(f"{start} + 3c")
    box.event_generate("<Motion>", x=x + 1, y=y + h // 2, warp=True)  # Tk finds the link under the pointer
    app.root.update()
    box.event_generate("<ButtonPress-1>", x=x + 1, y=y + h // 2)
    box.event_generate("<ButtonRelease-1>", x=x + 1, y=y + h // 2)
    app.root.update()
    assert opened == ["https://github.com/thewh1teagle/vibe"]

    # So does Full privacy steps, and only that page.
    def find(widget, label):
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button) and child.cget("text") == label:
                return child
            found = find(child, label)
            if found:
                return found
    find(win, "Full privacy steps (website)").invoke()
    assert opened[-1] == RECORDINGS_URL
    assert RECORDINGS_URL.startswith("https://apiscitelli.github.io/board-meeting-minutes-maker/")


@pytest.mark.parametrize("had_in_camera", [True, False])
def test_minutes_ready_warns_about_the_transcript_only_after_an_in_camera_part(app, monkeypatch, tmp_path,
                                                                                   had_in_camera):
    import time

    import minutes_app
    from minutes import messages
    shown = []
    monkeypatch.setattr(minutes_app.messagebox, "askyesno", lambda title, text, **k: shown.append(text) or False)
    monkeypatch.setattr(app, "_tell_done", lambda *a: None)
    app.run_id = 7
    app.active_client = object()
    app.run_started = time.monotonic()
    app.run_setup = 0.0
    app.run_words = 0
    app.run_model = "test model"
    app.messages.put((7, "done", str(tmp_path / "Minutes - x.docx"), "", had_in_camera))
    app._poll()
    assert len(shown) == 1
    assert (messages.IN_CAMERA_WARNING in shown[0]) is had_in_camera
    assert messages.CHECKING_NOTE in shown[0]
