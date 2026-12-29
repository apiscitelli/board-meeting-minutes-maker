# SPDX-License-Identifier: AGPL-3.0-or-later
"""Board Meeting Minutes Maker: a desktop window for turning a meeting transcript
(and an optional agenda) into formal non-profit minutes with a local AI model.

Run with:  python minutes_app.py
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from minutes import (APP_NAME, COPYRIGHT, ISSUES_URL, RECORDINGS_URL, SOURCE_URL, SUPPORT_EMAIL, VERSION_TEXT,
                     __version__, eta)
from minutes import engine as engines
from minutes import model_files, paths
from minutes.engine import BACKEND_LABELS, LlamaServerEngine, choose_backend
from minutes.file_check import check_files
from minutes.llm_client import EngineError, RequestAborted
from minutes.names import split_names, to_listed
from minutes.pipeline import Cancelled, Settings, generate_minutes, speaker_label_summary
from minutes.readers import ReadError, read_document
from minutes.transcripts import normalize_transcript
from minutes import applog, incamera, messages, winsys
from minutes.writer import in_camera_path, write_docx, write_in_camera_docx

SETTINGS_FILE = paths.settings_file()
FILE_TYPES = [("Documents", "*.txt *.docx *.pdf *.md *.vtt *.srt"), ("Word", "*.docx"), ("PDF", "*.pdf"),
              ("Text", "*.txt"), ("Zoom/Teams captions", "*.vtt *.srt"), ("All files", "*.*")]
MEETING_TYPES = ["Board of Directors Meeting", "Annual General Meeting", "Special General Meeting",
                 "Executive Committee Meeting", "Finance Committee Meeting", "Governance Committee Meeting",
                 "Committee Meeting"]
# Names used before 15 Dec 2026, renamed in saved settings so the list reads the same everywhere.
OLD_MEETING_TYPES = {"Board of Directors": "Board of Directors Meeting",
                     "Executive Committee": "Executive Committee Meeting",
                     "Finance Committee": "Finance Committee Meeting",
                     "Governance Committee": "Governance Committee Meeting",
                     "Committee": "Committee Meeting"}
# How long the AI engine may stay silent before we warn that it might be stuck.
STALL_BEFORE_FIRST_WORD = 300  # seconds (loading a model on a slow computer takes a while)
STALL_WHILE_WRITING = 120  # seconds
SLOW_SPEED = 2.0  # tokens per second
SAVED_FIELDS = ("org_name", "meeting_type", "terms", "acronyms", "engine_backend", "last_folder", "show_activity",
                "in_camera", "in_camera_separate")



def wrap_to_own_width(label: tk.Label, margin: int = 4) -> None:
    """Wrap a label's text to the width the layout gives it.

    The label asks for almost no width of its own (width=1), so its text can never make
    its box, and so the window, wider. Its wrap width then follows its own size. (Wrapping
    to the width of the box around it made the two chase each other on some screen
    scalings, and the window flickered between two sizes.) Small changes are ignored."""
    label.configure(width=1)

    def follow(event):
        wanted = max(event.width - margin, 60)
        if abs(int(label.cget("wraplength") or 0) - wanted) > 3:
            label.configure(wraplength=wanted)

    label.bind("<Configure>", follow, add="+")

class _Run:
    """One run's cancel flag and its engine client (the client is made once the engine is ready)."""

    def __init__(self):
        self.cancel = threading.Event()
        self.client = None
        self._lock = threading.Lock()

    def set_client(self, client):
        with self._lock:
            self.client = client
        if self.cancel.is_set():
            client.abort()

    def abort(self):
        self.cancel.set()
        with self._lock:
            client = self.client
        if client is not None:
            client.abort()  # closing the connection makes the engine stop writing

    def activity(self):
        with self._lock:
            client = self.client
        return client.activity() if client is not None else None



class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Board Meeting Minutes Maker")
        k = ui_scale(root)
        root.minsize(int(640 * k), min(int(360 * k), root.winfo_screenheight() - 100))

        self.vars = {
            "transcript": tk.StringVar(),
            "agenda": tk.StringVar(),
            "output": tk.StringVar(),
            "org_name": tk.StringVar(),
            "meeting_type": tk.StringVar(value="Board of Directors Meeting"),
            "date": tk.StringVar(),
            "location": tk.StringVar(),
            "terms": tk.StringVar(),
            "acronyms": tk.StringVar(),
            "engine_backend": tk.StringVar(value=""),  # what the automatic test picked on this computer
            "last_folder": tk.StringVar(value=str(Path.home())),
            "show_activity": tk.BooleanVar(value=False),
            "in_camera": tk.StringVar(value=incamera.LEVEL_LABELS["brief"]),
            "in_camera_separate": tk.BooleanVar(value=False),
            "show_details": tk.BooleanVar(value=False),  # the Meeting details box is unfolded
            # Transcript options: for this meeting only, never saved, emptied after the minutes are saved.
            "attendees": tk.StringVar(),
        }
        self.speaker_names: dict[str, str] = {}  # "Speaker 2" -> a typed name, for this transcript only
        self.typed: dict[str, tk.StringVar] = {}
        self.added_now: dict[str, list[str]] = {}  # entries added since the More options window opened
        self.shown_lines: dict[str, tk.StringVar] = {}  # what is being typed into the names/acronyms boxes
        self.meeting_types = list(MEETING_TYPES)  # replaced by the saved list, if any
        self.output_chosen = False  # True once the user picks the save location themselves
        self.speeds: dict[str, float] = {}  # seconds per 1,000 words, per model, on this computer
        self.speed_estimates: dict[str, float] = {}  # first guesses from the engine test, until a real run
        self.setup_done = False  # the first-run setup was finished
        self.model = model_files.built_in()  # or the Ollama model the person chose
        self.backends: dict[str, str] = {}  # what the computer test picked, per model
        self.ollama_folder = ""  # set only if the person had to show the app where Ollama's models are
        self.ollama_note_seen = False  # "Only the built-in model has been tested" was shown
        self._load_settings()
        self.messages: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.active_client: _Run | None = None  # the run in progress, if any
        self.engine: LlamaServerEngine | None = None  # kept running between meetings
        self.engine_lock = threading.Lock()
        self.busy_with_model = False  # downloading the model or testing the engine
        self.model_cancel = threading.Event()
        self.run_id = 0  # messages from a cancelled run are ignored
        self.run_started: float | None = None
        self.current_step = ""
        self.ticks = 0
        self.run_words = 0
        self.run_expected: float | None = None
        self.eta_text = ""
        self.eta_updated = 0.0
        self.estimate_after = None  # pending word count for the time estimate
        self.busy = False
        self.dialog_open = False  # a Browse or Save dialog is open
        self.notifier = winsys.Notifier(root, os.path.join(ASSETS_DIR, "icon.ico"))
        self._build()
        self.can_drop = winsys.drop_support(root)
        if self.can_drop:
            self.main.drop_target_register("DND_Files")  # covers the whole window
            self.main.dnd_bind("<<Drop>>", self._on_drop)
            self.main.dnd_bind("<<DropEnter>>", lambda e: self._drop_highlight(True, e))
            self.main.dnd_bind("<<DropLeave>>", lambda e: self._drop_highlight(False, e))
        else:
            self.drop_area.grid_remove()
        self.vars["transcript"].trace_add("write", lambda *_: self._estimate_soon())
        for key in ("terms", "acronyms"):  # keep the blue line right after Edit list... changes
            self.vars[key].trace_add("write", lambda *_a, k=key: k in self.shown_lines and self.shown_lines[k].set(
                _saved_summary(self.vars[k].get(), self.added_now.get(k, []))))
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(50, self._fit_to_screen)
        root.after(100, self._poll)
        root.after(500, self._tick)
        if not self.setup_done:
            root.after(200, lambda: self._setup(first_run=True))

    # ------------------------------------------------------------------ layout
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)
        self.main = main

        privacy = ttk.Label(main, foreground="#1a7f37", text=(
            "\U0001F512 Private: the AI runs on this computer. Your meetings never go to the cloud."))
        privacy.pack(fill="x", pady=(0, 6))

        files = ttk.LabelFrame(main, text="Files", padding=8)
        files.pack(fill="x")
        files.columnconfigure(1, weight=1)
        self.files_frame = files
        # The drop area: shown only if drag and drop works on this computer.
        self.drop_area = tk.Canvas(files, height=40, highlightthickness=0, cursor="hand2")
        self.drop_area.grid(row=0, column=0, columnspan=3, sticky="ew", padx=4, pady=(0, 6))
        self.drop_area.bind("<Configure>", lambda _e: self._draw_drop_area())
        self.drop_area.bind("<Button-1>", lambda _e: None if self.busy else self._pick_transcript())
        self.drop_hot = False
        self._file_row(files, 1, "Transcript:", "transcript", self._pick_transcript)
        self._file_row(files, 2, "Agenda (optional):", "agenda", self._pick_agenda)
        self.recording_link = tk.Label(files, text="Have a recording, not a transcript?", fg="#1D4ED8",
                                       cursor="hand2", font=("TkDefaultFont", 9, "underline"))
        self.recording_link.grid(row=3, column=1, sticky="w", padx=4)
        self.recording_link.bind("<Button-1>", lambda _e: self._recording_help())
        self.estimate = tk.StringVar()
        self.estimate_label = tk.Label(files, textvariable=self.estimate, anchor="w", justify="left", fg="#1D4ED8")
        self.estimate_label.grid(row=4, column=0, columnspan=3, sticky="ew", padx=8)
        wrap_to_own_width(self.estimate_label)

        # Meeting details: always folded when the app starts (they are remembered), with a one-line summary.
        self.details_link = tk.Label(main, cursor="hand2", fg="#1D4ED8", font=("TkDefaultFont", 10, "bold"))
        self.details_link.bind("<Button-1>", lambda _e: self._toggle_details())
        box = ttk.LabelFrame(main, labelwidget=self.details_link, padding=8)
        box.pack(fill="x", pady=(10, 0))
        self.details_summary = tk.Label(box, anchor="w", justify="left", fg="#555555", cursor="hand2",
                                        wraplength=int(600 * ui_scale(self.root)))
        wrap_to_own_width(self.details_summary)
        self.details_summary.pack(fill="x", padx=4)
        self.details_summary.bind("<Button-1>", lambda _e: self._toggle_details())
        details = ttk.Frame(box)
        self.details_frame = details
        details.columnconfigure(1, weight=1)
        ttk.Label(details, text="Organization name:").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(details, textvariable=self.vars["org_name"]).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Label(details, text="Meeting type:").grid(row=1, column=0, sticky="w", **pad)
        type_row = ttk.Frame(details)
        type_row.grid(row=1, column=1, sticky="ew", **pad)
        type_row.columnconfigure(0, weight=1)
        self.type_box = ttk.Combobox(type_row, textvariable=self.vars["meeting_type"], values=self.meeting_types)
        self.type_box.grid(row=0, column=0, sticky="ew")
        ttk.Button(type_row, text="Edit list...", command=self._edit_meeting_types).grid(
            row=0, column=1, padx=(6, 0))
        ttk.Label(details, text="Meeting date:").grid(row=2, column=0, sticky="w", **pad)
        when_row = ttk.Frame(details)
        when_row.grid(row=2, column=1, sticky="ew", **pad)
        when_row.columnconfigure(0, weight=2)
        when_row.columnconfigure(2, weight=3)
        ttk.Entry(when_row, textvariable=self.vars["date"]).grid(row=0, column=0, sticky="ew")
        ttk.Label(when_row, text="Location:").grid(row=0, column=1, padx=(10, 6))
        ttk.Entry(when_row, textvariable=self.vars["location"]).grid(row=0, column=2, sticky="ew")
        ttk.Label(details, text="Both optional: leave them blank to take the date and location from the transcript.",
                  foreground="#666").grid(row=3, column=0, columnspan=2, sticky="w", padx=8)

        # Where the minutes are saved: filled in from the transcript's name and folder; "Change..." to pick another.
        ttk.Label(details, text="Save minutes to:").grid(row=4, column=0, sticky="nw", padx=8, pady=(8, 4))
        save_row = ttk.Frame(details)
        save_row.grid(row=4, column=1, sticky="ew", padx=4, pady=(8, 4))
        save_row.columnconfigure(0, weight=1)
        self.save_text = tk.StringVar()
        self.save_label = tk.Label(save_row, textvariable=self.save_text, anchor="w", justify="left")
        self.save_label.grid(row=0, column=0, sticky="ew")
        wrap_to_own_width(self.save_label)
        self.change_btn = ttk.Button(save_row, text="Change...", command=self._pick_output)
        self.change_btn.grid(row=0, column=1, sticky="ne", padx=(6, 0))
        self.vars["output"].trace_add("write", lambda *_: self._show_save_state())
        self._show_save_state()

        # Names, acronyms and in-camera settings are saved between meetings, so they live in their own
        # small window (this also keeps the main window short enough for small laptop screens).
        more_row = ttk.Frame(details)
        more_row.grid(row=5, column=0, columnspan=2, sticky="ew", padx=4, pady=(6, 0))
        ttk.Button(more_row, text="More options...", command=self._more_options).pack(side="left")
        self.more_summary = tk.StringVar()
        ttk.Label(more_row, textvariable=self.more_summary, foreground="#666").pack(side="left", padx=(8, 0))
        for key in ("terms", "acronyms", "in_camera", "in_camera_separate"):
            self.vars[key].trace_add("write", lambda *_: self._show_more_state())
        self._show_more_state()
        # Who attended and who is "Speaker 1": for this meeting only.
        options_row = ttk.Frame(details)
        options_row.grid(row=6, column=0, columnspan=2, sticky="ew", padx=4, pady=(6, 0))
        self.options_btn = ttk.Button(options_row, text="Transcript options...", command=self._transcript_options)
        self.options_btn.pack(side="left")
        self.options_summary = tk.StringVar()
        ttk.Label(options_row, textvariable=self.options_summary, foreground="#666").pack(side="left", padx=(8, 0))
        self.vars["attendees"].trace_add("write", lambda *_: self._show_options_state())
        self.vars["transcript"].trace_add("write", lambda *_: self._transcript_changed())
        self._show_options_state()

        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=(14, 6))
        self.setup_btn = ttk.Button(buttons, text="Setup", command=self._setup)
        self.setup_btn.pack(side="left")
        ttk.Button(buttons, text="About", command=self._about).pack(side="left", padx=(6, 0))
        # The main action: big, blue, raised like a button, on the right, where the eye ends up.
        self.generate_btn = tk.Button(buttons, text="Generate minutes  \u25B6", command=self._start,
                                      font=("TkDefaultFont", 12, "bold"), fg="white", bg="#1D4ED8",
                                      activeforeground="white", activebackground="#1E40AF",
                                      disabledforeground="#4B5563", relief="raised", bd=3, padx=20, pady=6,
                                      cursor="hand2")
        self.generate_btn.pack(side="right")
        for event, color in (("<Enter>", "#2563EB"), ("<Leave>", "#1D4ED8")):  # lighter under the mouse
            self.generate_btn.bind(event, lambda _e, c=color: self.generate_btn.configure(bg=c) if str(
                self.generate_btn.cget("state")) != "disabled" else None, add="+")
        self.cancel_btn = ttk.Button(buttons, text="Cancel", command=self._cancel, state="disabled")

        # Progress, status and the activity log: hidden until there is something to show.
        self.work = ttk.Frame(main)
        work = self.work
        top = ttk.Frame(work)
        top.pack(fill="x")
        self.progress = ttk.Progressbar(top, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True, pady=4)
        ttk.Checkbutton(top, text="Show model activity", variable=self.vars["show_activity"],
                        command=lambda: self._tick(reschedule=False)).pack(side="right", padx=(12, 0))

        status_frame = ttk.Frame(work)
        status_frame.pack(fill="x", pady=(0, 6))
        status_frame.columnconfigure(0, weight=1)
        self.status = tk.Label(status_frame, text="Ready.", anchor="w", justify="left",
                               font=("TkDefaultFont", 10, "bold"))
        self.status.grid(row=0, column=0, sticky="ew")
        # Details of what the model is doing: shown only when "Show model activity" is ticked,
        # or when there is a warning (the engine may be stuck).
        self.detail = tk.Label(status_frame, text="", anchor="nw", justify="left", fg="#555555",
                               height=2)  # fixed height so the log box below does not jump
        self.detail.grid(row=1, column=0, sticky="ew")
        self.detail.grid_remove()
        wrap_to_own_width(self.status)
        wrap_to_own_width(self.detail)

        log_frame = ttk.Frame(work)
        # Packed last, so on a short screen the activity log gives up its height first.
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, height=5, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._log(f"{APP_NAME} {VERSION_TEXT}. Your meetings stay on this computer: nothing is sent to the cloud.")
        self._log("Choose a transcript, optionally an agenda, then click 'Generate minutes'.")
        self.vars["transcript"].trace_add("write", lambda *_: self._update_generate())
        for key in ("org_name", "meeting_type", "date", "location"):
            self.vars[key].trace_add("write", lambda *_: self._show_details_state())
        self._show_details_state()
        self._update_generate()

    def _more_options(self):
        """Names, acronyms and in-camera settings, in their own window; saved as they change."""
        if getattr(self, "more_win", None) is not None and self.more_win.winfo_exists():
            self.more_win.lift()
            return
        pad = {"padx": 8, "pady": 4}
        win = tk.Toplevel(self.root)
        self.more_win = win
        win.title("More options")
        make_modal(win, self.root)
        win.geometry(f"+{self.root.winfo_rootx() + 40}+{max(self.root.winfo_rooty() - 20, 0)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        self._list_row(frame, 0, "Names:", "terms", "Names",
                       "Names the transcript often gets wrong (people, organizations, places).\n"
                       "Type one and press Enter.")
        self._list_row(frame, 3, "Acronyms:", "acronyms", "Acronyms",
                       "Type an acronym and press Enter, with its meaning if you like,\n"
                       "e.g. MLS = Maplewood Literacy Society.")
        ttk.Label(frame, text="Saved names and acronyms are used for every meeting until you change them.",
                  foreground="#666").grid(row=6, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 8))
        ttk.Separator(frame).grid(row=7, column=0, columnspan=2, sticky="ew", pady=4)
        ttk.Label(frame, text="In-camera sessions:").grid(row=8, column=0, sticky="w", **pad)
        ttk.Combobox(frame, textvariable=self.vars["in_camera"], state="readonly", width=14,
                     values=[incamera.LEVEL_LABELS[k] for k in incamera.LEVELS]).grid(row=8, column=1, sticky="w", **pad)
        ttk.Checkbutton(frame, text="Put them in a separate, confidential document",
                        variable=self.vars["in_camera_separate"]).grid(row=9, column=1, sticky="w", **pad)
        ttk.Label(frame, text="In camera, closed, private, secret, board-only and \"PP\" sessions all mean the same here.\n"
                              "Brief: the times, the general topic, motions and action items, with no discussion.\n"
                              "Motions only: the times and the motions. Normal: written like any other item.\n"
                              "Everything after the board goes in camera stays in camera until someone clearly\n"
                              "returns to open session (e.g. \"move out of camera\", \"back in open session\").",
                  foreground="#666").grid(row=10, column=0, columnspan=2, sticky="w", padx=8)

        def close():
            for key in self.typed:  # a name typed but not yet added still counts
                self._add_to_list(key)
            self._save_settings()
            win.destroy()
        ttk.Button(frame, text="Done", command=close).grid(row=11, column=1, sticky="e", pady=(12, 0))
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda _e: close())

    def _options_text(self) -> str:
        """'5 attendees, 2 speakers named', or '' when nothing is set for this meeting."""
        if not hasattr(self, "speaker_names"):
            return ""
        attendees = len(split_names(self.vars["attendees"].get()))
        named = sum(1 for v in self.speaker_names.values() if v.strip())
        parts = []
        if attendees:
            parts.append(f"{attendees} attendee{'s' if attendees != 1 else ''}")
        if named:
            parts.append(f"{named} speaker{'s' if named != 1 else ''} named")
        return ", ".join(parts)

    def _transcript_changed(self):
        """Speaker names belong to one transcript: "Speaker 2" is someone else in another one."""
        if self.speaker_names and self.vars["transcript"].get() != getattr(self, "names_transcript", None):
            self.speaker_names = {}
            self._show_options_state()

    def _show_options_state(self):
        if not hasattr(self, "options_summary"):
            return
        self.options_summary.set("This meeting: " + (self._options_text() or "None set."))
        self._show_details_state()

    def _speaker_rows(self) -> list[dict]:
        """The transcript's "Speaker N" labels (empty if it has none or can't be read)."""
        path = self.vars["transcript"].get().strip()
        if not path or not Path(path).is_file():
            return []
        try:
            return speaker_label_summary(normalize_transcript(read_document(path)))
        except Exception:  # noqa: BLE001 - a file that can't be read is reported when Generate is clicked
            return []

    def _transcript_options(self):
        """Who attended, and who is "Speaker 1": for this meeting only, never saved."""
        if getattr(self, "options_win", None) is not None and self.options_win.winfo_exists():
            self.options_win.lift()
            return
        pad = {"padx": 8, "pady": 4}
        win = tk.Toplevel(self.root)
        self.options_win = win
        win.title("Transcript options")
        make_modal(win, self.root)
        win.geometry(f"+{self.root.winfo_rootx() + 40}+{max(self.root.winfo_rooty() - 20, 0)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="For this meeting only. These are not remembered, and are emptied after the minutes "
                              "are saved.", foreground="#666").grid(row=0, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(frame, text="Who attended (optional):").grid(row=1, column=0, sticky="nw", **pad)
        attendees = tk.Text(frame, height=3, width=56, wrap="word", font="TkDefaultFont")
        attendees.insert("1.0", self.vars["attendees"].get())
        attendees.grid(row=1, column=1, columnspan=2, sticky="ew", **pad)
        ttk.Label(frame, text="Full names, separated by commas or semicolons: Maria Lopez, Omar Haddad.\n"
                              "Today's attendance. For spellings to use at every meeting, use Names in More options.",
                  foreground="#666").grid(row=2, column=1, columnspan=2, sticky="w", padx=8)
        self.options_attendees = attendees

        rows = self._speaker_rows()
        boxes: dict[str, tk.StringVar] = {}
        self.options_speaker_boxes = boxes
        if rows:
            ttk.Separator(frame).grid(row=3, column=0, columnspan=3, sticky="ew", pady=8)
            ttk.Label(frame, text="Who is who? (optional)", font=("TkDefaultFont", 10, "bold")).grid(
                row=4, column=0, columnspan=3, sticky="w", **pad)
            ttk.Label(frame, text="The transcript calls people \"Speaker 1\", \"Speaker 2\"... Type or pick a name for each.\n"
                                  "The names in each list are guesses based on the transcript: check before choosing "
                                  "one.\nLeave a box blank to keep \"Speaker N\".",
                      foreground="#666").grid(row=5, column=0, columnspan=3, sticky="w", padx=8)
            listed = split_names(self.vars["attendees"].get())
            for i, row in enumerate(rows, start=6):
                label = row["label"]
                ttk.Label(frame, text=f"{label}:").grid(row=i, column=0, sticky="w", **pad)
                suggested = row.get("suggested", "")
                if suggested and listed:
                    suggested = to_listed(suggested, listed)  # "Gus" -> "Gus Okonkwo" when the list says so
                # A guess from the transcript is only offered: the box starts empty, so no name reaches the
                # minutes unless the user picks or types it. The guess is first in the box's list.
                var = tk.StringVar(value=self.speaker_names.get(label, ""))
                boxes[label] = var

                def choices(guess=suggested):
                    names = split_names(attendees.get("1.0", "end"))
                    return ([guess] if guess else []) + [n for n in names if n != guess]
                box = ttk.Combobox(frame, textvariable=var, values=choices(), width=24)
                box.grid(row=i, column=1, sticky="w", **pad)
                box.bind("<Button-1>", lambda _e, b=box, c=choices: b.configure(values=c()))
                turns = row["turns"]
                ttk.Label(frame, text=f"spoke {turns} time{'s' if turns != 1 else ''}: "
                                      f"\u201c{row['first_words']}\u201d",
                          foreground="#555").grid(row=i, column=2, sticky="w", **pad)
            last = 6 + len(rows)
        else:
            note = ("This transcript doesn't call people \"Speaker 1\", \"Speaker 2\", so there are no "
                    "speakers to name." if self.vars["transcript"].get().strip() else
                    "If the transcript calls people \"Speaker 1\", \"Speaker 2\"..., you can name them "
                    "here once it is chosen.")
            ttk.Label(frame, text=note, foreground="#666").grid(
                row=3, column=0, columnspan=3, sticky="w", padx=8, pady=(8, 0))
            last = 4

        def close():
            self.vars["attendees"].set(", ".join(split_names(attendees.get("1.0", "end"))))
            self.speaker_names = {k: v.get().strip() for k, v in boxes.items() if v.get().strip()}
            self.names_transcript = self.vars["transcript"].get()
            self._show_options_state()
            win.destroy()
        self.options_close = close
        ttk.Button(frame, text="Done", command=close).grid(row=last, column=2, sticky="e", pady=(12, 0))
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda _e: close())

    def _recording_help(self):
        """How to turn a recording into a transcript privately (works offline; opens a web page only on click)."""
        if getattr(self, "recording_win", None) is not None and self.recording_win.winfo_exists():
            self.recording_win.lift()
            return
        win = tk.Toplevel(self.root)
        self.recording_win = win
        win.title("Have a recording?")
        make_modal(win, self.root)
        win.geometry(f"+{self.root.winfo_rootx() + 40}+{max(self.root.winfo_rooty() - 20, 0)}")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=messages.RECORDING_HELP_TITLE, font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        # A read-only text box: the words and links can be selected and copied (Ctrl+C).
        text = tk.Text(frame, wrap="word", width=78, height=14, relief="flat", font="TkDefaultFont",
                       background=self.root.cget("background"), padx=0, pady=6, cursor="arrow")
        bold = tkfont.nametofont("TkDefaultFont").copy()
        bold.configure(weight="bold")
        text.tag_configure("bold", font=bold)
        text.bold_font = bold  # keep a reference while the window is open
        for i, paragraph in enumerate(messages.RECORDING_HELP):
            if i:
                bullets = paragraph[0][0].startswith("\u2022") and messages.RECORDING_HELP[i - 1][0][0].startswith("\u2022")
                text.insert("end", "\n" if bullets else "\n\n")
            for piece, style in paragraph:
                if style.startswith("http"):
                    tag = f"link{i}"
                    text.tag_configure(tag, foreground="#1D4ED8", underline=True)
                    text.tag_bind(tag, "<Button-1>", lambda _e, url=style: self._open_web(url))
                    text.tag_bind(tag, "<Enter>", lambda _e: text.configure(cursor="hand2"))
                    text.tag_bind(tag, "<Leave>", lambda _e: text.configure(cursor="arrow"))
                    text.insert("end", piece, tag)
                else:
                    text.insert("end", piece, style or ())
        text.configure(state="disabled")
        text.bind("<Control-c>", lambda _e: text.event_generate("<<Copy>>"))
        text.pack(fill="both", expand=True)
        self.recording_text = text
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Full privacy steps (website)",
                   command=lambda: self._open_web(RECORDINGS_URL)).pack(side="left")
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())

    def _open_web(self, url: str):
        """Open a web page in the user's browser, only when they click a link."""
        import webbrowser
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - no browser: the address can still be copied from the window
            pass

    def _show_more_state(self):
        if not hasattr(self, "more_summary"):
            return
        names = len(_split_entries(self.vars["terms"].get()))
        acronyms = len(_split_entries(self.vars["acronyms"].get()))
        parts = [f"{names} name{'s' if names != 1 else ''}" if names else "no names",
                 f"{acronyms} acronym{'s' if acronyms != 1 else ''}" if acronyms else "no acronyms"]
        camera = self.vars["in_camera"].get()
        if self.vars["in_camera_separate"].get():
            camera += ", separate document"
        self.more_summary.set(f"Saved: {', '.join(parts)}.   In-camera: {camera}.")

    def _fit_to_screen(self):
        """Keep the whole window on screen, including small laptop screens (e.g. 1366 x 768):
        if it would be too tall, make it as tall as the screen allows; the activity log shrinks."""
        root = self.root
        root.update_idletasks()
        room = root.winfo_screenheight() - int(90 * ui_scale(root))  # taskbar and title bar
        wanted = root.winfo_reqheight()
        if wanted > room:
            width = max(root.winfo_width(), root.winfo_reqwidth())
            root.geometry(f"{width}x{room}+{max(root.winfo_x(), 0)}+0")
        elif root.winfo_height() > room or root.winfo_y() + wanted > room + int(40 * ui_scale(root)):
            root.geometry(f"+{max(root.winfo_x(), 0)}+0")

    def _estimate_soon(self):
        """Count the transcript's words shortly after it changes, to show how long it will take."""
        if self.estimate_after is not None:
            self.root.after_cancel(self.estimate_after)
        self.estimate.set("")
        self.estimate_after = self.root.after(400, self._estimate_now)

    def _estimate_now(self):
        self.estimate_after = None
        path = self.vars["transcript"].get().strip()
        if not path or not Path(path).is_file():
            return

        def work():
            try:
                words = len(normalize_transcript(read_document(path)).split())
            except Exception:  # noqa: BLE001 - a file that can't be read is reported when Generate is clicked
                words = None
            self.messages.put((None, "file_words", path, words))
        threading.Thread(target=work, daemon=True).start()

    def estimate_text(self, words: int) -> str:
        """What the window says before starting: the length and how long it should take here."""
        backend = self.vars["engine_backend"].get()
        speed = self.speed_for(self.model.speed_key(backend)) if backend else None
        text = f"About {words:,} words."
        if not speed:
            return text + " Run the computer test (Setup) to see how long it will take on this computer."
        seconds = eta.expected_seconds(words, speed)
        text += f" Estimated time on this computer: {eta.describe_total(seconds)}."
        if seconds > 45 * 60:
            text += " Plug in the laptop and leave the window open; it won't go to sleep while it works."
        return text

    def _file_row(self, parent, row, label, key, command):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        ttk.Entry(parent, textvariable=self.vars[key]).grid(row=row, column=1, sticky="ew", padx=4, pady=4)
        ttk.Button(parent, text="Browse...", command=command).grid(row=row, column=2, padx=4, pady=4)

    # ------------------------------------------------------------ file pickers
    def _pick_transcript(self):
        path = self._ask(filedialog.askopenfilename,
                         title="Choose the meeting transcript (a Teams, Zoom or Otter file, or a .txt from Vibe or "
                               "a similar app)", filetypes=FILE_TYPES,
                                          initialdir=self.vars["last_folder"].get())
        if path:
            self._set_transcript(path)

    def _ask(self, dialog, parent=None, **options):
        """Show a file dialog that blocks the whole app (clicks and dropped files) until it closes."""
        parent = parent or self.root
        tops = list(dict.fromkeys([self.root, parent.winfo_toplevel()]))
        self.dialog_open = True
        disabled = []
        if sys.platform.startswith("win"):
            for top in tops:
                try:
                    top.attributes("-disabled", True)
                    disabled.append(top)
                except tk.TclError:
                    pass
        try:
            return dialog(parent=parent, **options)
        finally:
            for top in disabled:
                try:
                    top.attributes("-disabled", False)
                except tk.TclError:
                    pass
            self.dialog_open = False
            try:
                parent.winfo_toplevel().focus_force()  # back to the window that opened the dialog
            except tk.TclError:
                pass

    def _set_transcript(self, path: str):
        if not self.busy:
            self._show_work(False)  # a new meeting: the last one's progress isn't needed
        path = os.path.normpath(path)  # C:\Users\..., the same way round as the other boxes
        self.vars["transcript"].set(path)
        self.vars["last_folder"].set(str(Path(path).parent))
        if not self.output_chosen or not self.vars["output"].get():
            self.vars["output"].set(_default_output(path))
            self.output_chosen = False

    def _toggle_details(self):
        self.vars["show_details"].set(not self.vars["show_details"].get())
        self._show_details_state()
        self._save_settings()
        self._fit_to_screen()

    def _show_details_state(self):
        if not hasattr(self, "details_summary"):
            return
        open_ = bool(self.vars["show_details"].get())
        self.details_link.configure(text=("\u25BE" if open_ else "\u25B8") + " Meeting details (optional)")
        if open_:
            self.details_summary.pack_forget()
            self.details_frame.pack(fill="x")
            return
        self.details_frame.pack_forget()
        org = self.vars["org_name"].get().strip() or "Organization name not set"
        when = [v for v in (self.vars["date"].get().strip(), self.vars["location"].get().strip()) if v]
        parts = [org, self.vars["meeting_type"].get().strip() or "Meeting",
                 ", ".join(when) if when else "date and location from the transcript"]
        this_meeting = self._options_text()
        if this_meeting:
            parts.append(this_meeting)
        self.details_summary.configure(text="   \u00B7   ".join(parts) + "      (click to change)")
        self.details_summary.pack(fill="x", padx=4)

    def _show_save_state(self):
        if not hasattr(self, "save_text"):
            return
        out = self.vars["output"].get().strip()
        if out:
            self.save_text.set(f"{Path(out).name}\nFolder: {Path(out).parent}")
            self.save_label.configure(fg="black")
        else:
            self.save_text.set("Chosen automatically: next to the transcript, named \"Minutes - (transcript name)\".")
            self.save_label.configure(fg="#666666")

    def _update_generate(self):
        """The Generate button is blue and clickable once there is a transcript and nothing is running."""
        ready = bool(self.vars["transcript"].get().strip()) and not getattr(self, "busy", False)
        self.generate_btn.configure(state="normal" if ready else "disabled",
                                    bg="#1D4ED8" if ready else "#D1D5DB", cursor="hand2" if ready else "")

    def _show_work(self, show: bool = True):
        """Show (or hide) the progress bar, status line and activity log."""
        if show and not self.work.winfo_ismapped():
            self.work.pack(fill="both", expand=True)
            self._fit_to_screen()
        elif not show and self.work.winfo_ismapped():
            self.work.pack_forget()
            self.root.geometry("")  # back to the natural, shorter size

    def _set_busy(self, busy: bool):
        """While minutes are made or the model downloads, only Cancel, About and
        'Show model activity' can be used; everything else is greyed out."""
        self.busy = busy
        roots = [self.files_frame, self.details_frame, self.setup_btn]
        win = getattr(self, "more_win", None)
        if win is not None and win.winfo_exists():
            roots.append(win)
        stack = list(roots)
        while stack:
            w = stack.pop()
            stack.extend(w.winfo_children())
            if isinstance(w, ttk.Widget) and not isinstance(w, (ttk.Frame, ttk.LabelFrame, ttk.Label, ttk.Separator)):
                try:
                    w.state(["disabled"] if busy else ["!disabled"])
                except tk.TclError:
                    pass
        self.drop_area.configure(cursor="" if busy else "hand2")
        self._draw_drop_area()
        self._update_generate()
        if busy:
            self._show_work()
            self.cancel_btn.pack(side="right", padx=(0, 10))
        else:
            self.cancel_btn.pack_forget()

    def _draw_drop_area(self):
        c = self.drop_area
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        busy = getattr(self, "busy", False)
        fill, line, text = (("#DBEAFE", "#1D4ED8", "#1D4ED8") if self.drop_hot else
                            ("", "#9CA3AF", "#9CA3AF" if busy else "#374151"))
        c.create_rectangle(2, 2, w - 3, h - 3, dash=(5, 3), outline=line, width=2, fill=fill)
        c.create_text(w // 2, h // 2, fill=text, font=("TkDefaultFont", 10),
                      text="Drop the files here" if self.drop_hot else
                      "Drag your transcript (and agenda) here, or use Browse")

    def _drop_highlight(self, on: bool, event):
        self.drop_hot = on and not getattr(self, "busy", False)
        self._draw_drop_area()
        return getattr(event, "action", None)

    def _on_drop(self, event):
        """Files dragged onto the window: one named like an agenda goes in Agenda, the other in Transcript."""
        self.drop_hot = False
        self._draw_drop_area()
        self._take_files(list(self.root.tk.splitlist(event.data)))
        return getattr(event, "action", None)

    def _take_files(self, dropped: list[str]):
        if self.dialog_open or self.root.grab_current() is not None:
            return  # a dialog or a small window is open: finish that first
        if self.active_client is not None or self.busy_with_model:
            messagebox.showinfo("Please wait", "Please wait until the current job has finished, or cancel it.")
            return
        known = {ext.lstrip("*") for ext in FILE_TYPES[0][1].split()}
        files = [p for p in dropped if Path(p).is_file()]
        usable = [p for p in files if Path(p).suffix.lower() in known]
        if not usable:
            messagebox.showwarning(
                "Can't use that file",
                "Please drop a transcript or agenda: a Word, PDF, text, VTT or SRT file." if files else
                "Please drop a file, not a folder.")
            return
        agendas = [p for p in usable if "agenda" in Path(p).name.lower()]
        others = [p for p in usable if p not in agendas]
        if others:
            self._set_transcript(others[0])
        if agendas:
            self.vars["agenda"].set(os.path.normpath(agendas[0]))
        elif len(others) > 1:
            self.vars["agenda"].set(os.path.normpath(others[1]))  # two files, neither named "agenda": the check before starting sorts them
        if len(usable) > 2:
            self._log("Only the first two files were used.")

    def _pick_agenda(self):
        path = self._ask(filedialog.askopenfilename, title="Choose the meeting agenda (optional)", filetypes=FILE_TYPES,
                                          initialdir=self.vars["last_folder"].get())
        if path:
            self.vars["agenda"].set(os.path.normpath(path))

    def _pick_output(self):
        path = self._ask(filedialog.asksaveasfilename, title="Save minutes as", defaultextension=".docx",
                                            filetypes=[("Word document", "*.docx")],
                                            initialdir=(str(Path(self.vars["output"].get()).parent)
                                                        if self.vars["output"].get() else self.vars["last_folder"].get()),
                                            initialfile=Path(self.vars["output"].get() or "Minutes.docx").name)
        if path:
            self.vars["output"].set(os.path.normpath(path))
            self.output_chosen = True

    # ----------------------------------------------------------------- actions
    # ------------------------------------------------------------ AI engine
    def _stop_engine(self):
        with self.engine_lock:
            engine, self.engine = self.engine, None
        if engine is not None:
            engine.stop()

    def _get_engine(self, cancel: threading.Event, picked: str, post) -> LlamaServerEngine:
        """Return a running engine, starting it (and on first use testing the graphics card) if needed.
        There is no setting for this: the app tests once and remembers, and falls back to the processor
        by itself if the graphics card stops working. Runs on the worker thread."""
        chosen = self.model
        model = chosen.path
        with self.engine_lock:
            wanted = picked
            current = self.engine
            if (current is not None and current.is_running() and current.model_path == model
                    and (not wanted or current.backend == wanted)):
                return current
            self.engine = None
        if current is not None:
            current.stop()
        if not wanted:
            post(("log", "First run on this computer: testing whether the graphics card or the processor "
                         "runs the AI faster. This takes a minute or two and only happens once."))
            wanted, results = choose_backend(model, cancel, report=lambda m: post(("log", m)))
            for result in results:
                label = BACKEND_LABELS[result.backend]
                post(("log", f"  {label}: {result.describe()}"))
            post(("backend", wanted, chosen.key))
            best = next(r for r in results if r.backend == wanted)
            post(("speed_estimate", wanted, eta.speed_from_test(best.seconds), chosen.key))
        post(("step", "Starting the AI engine (loading the model into memory)..."))
        engine = LlamaServerEngine(model, wanted)
        try:
            engine.start(cancel)
        except EngineError:
            if wanted != "vulkan" or "cpu" not in engines.available_backends():
                raise
            post(("log", "The graphics card did not work this time, so the processor will be used."))
            post(("backend", "cpu", chosen.key))
            engine = LlamaServerEngine(model, "cpu")
            engine.start(cancel)
        with self.engine_lock:
            self.engine = engine
        card = engine.graphics_name()
        post(("log", f"The AI engine is running on the {BACKEND_LABELS[engine.backend].lower()}"
                     + (f" ({card})." if card else ".")))
        return engine

    # ---------------------------------------------------------- AI model file
    def _ensure_model(self) -> bool:
        """True if the model is on this computer; otherwise offer to get it (and return False)."""
        if self.model.is_ready():
            return True
        if self.model.from_ollama:  # never switch by itself: the person decides
            if messagebox.askyesno("The AI model is missing", messages.ollama_gone(self.model.name) +
                                   "\n\nOpen Setup to choose another model or use the built-in one?"):
                self._setup(page=2)
            return False
        model = model_files.MODEL
        size_gb = model.size / 1e9
        if messagebox.askyesno(
                "Download the AI model?",
                f"Before the first meeting, the app needs its AI model ({model.name}, about {size_gb:.1f} GB).\n\n"
                "This is the only time the app goes online, and nothing about your meetings is sent. "
                "If the download is interrupted, it continues where it stopped.\n\nDownload it now?"):
            self._start_model_job(download=True)
        return False

    def _files_look_right(self, transcript_path: str) -> bool:
        """Quick check (no AI) that the files look like a transcript and an agenda.
        Returns False if the user wants to choose another file."""
        agenda_path = self.vars["agenda"].get().strip()
        try:
            transcript = normalize_transcript(read_document(transcript_path))
            agenda = read_document(agenda_path) if agenda_path else None
        except ReadError as exc:
            messagebox.showerror("Can't read the file", messages.making_minutes(exc))
            return False
        for concern in check_files(transcript, agenda, transcript_path, agenda_path or None).concerns:
            if concern.offer_swap:
                answer = messagebox.askyesnocancel(
                    "Files swapped?", concern.message + "\n\nSwap them?\n\n"
                    "Yes: swap the transcript and agenda.\nNo: continue as they are.\nCancel: go back.")
                if answer is None:
                    return False
                if answer:
                    self.vars["transcript"].set(agenda_path)
                    self.vars["agenda"].set(transcript_path)
                    self.vars["output"].set(_default_output(agenda_path))
                continue
            if not messagebox.askyesno(
                    "Check the files", concern.message + "\n\nContinue anyway?", icon="warning"):
                return False
        return True

    def _start_model_job(self, download: bool, source: str | None = None):
        self.busy_with_model = True
        self.model_cancel = threading.Event()
        self._set_busy(True)
        self.cancel_btn.configure(state="normal")
        self.progress["value"] = 0
        started = time.monotonic()
        action = "Downloading" if download else "Checking"

        def progress(done, total):
            elapsed = time.monotonic() - started
            text = f"{action} the AI model: {done / 1e6:,.0f} of {total / 1e6:,.0f} MB"
            if download and done > 0 and elapsed > 3:
                text += "   |   " + eta.describe((total - done) * elapsed / done)
            self.messages.put((None, "model_progress", done / total, text))

        def work():
            with winsys.keep_awake():
                get_model()

        def get_model():
            try:
                if download:
                    model_files.download(cancel=self.model_cancel, progress=progress)
                else:
                    model_files.load_from_file(Path(source), cancel=self.model_cancel, progress=progress)
                self.messages.put((None, "model_done", None))
            except model_files.DownloadCancelled:
                self.messages.put((None, "model_done", "cancelled"))
            except (model_files.ModelError, OSError) as exc:
                applog.error("Getting the AI model", exc)
                self.messages.put((None, "model_done", messages.model_download(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _start(self):
        for key in self.typed:  # a name typed but not yet added still counts
            self._add_to_list(key)
        transcript_path = self.vars["transcript"].get().strip()
        if not transcript_path:
            messagebox.showwarning("Missing transcript", "Please choose a transcript file.")
            return
        if not self._files_look_right(transcript_path):
            return
        transcript_path = self.vars["transcript"].get().strip()  # may have been swapped with the agenda
        output = self.vars["output"].get().strip() or _default_output(transcript_path)
        if not output.lower().endswith(".docx"):
            output += ".docx"
        self.vars["output"].set(output)
        self._save_settings()
        if not self._ensure_model():
            return

        settings = Settings(
            org_name=self.vars["org_name"].get(),
            meeting_type=self.vars["meeting_type"].get(),
            meeting_date=self.vars["date"].get(),
            location=self.vars["location"].get(),
            terms=self.vars["terms"].get(),
            acronyms=self.vars["acronyms"].get(),
            in_camera=_in_camera_level(self.vars["in_camera"].get()),
            in_camera_separate=bool(self.vars["in_camera_separate"].get()),
            attendees=split_names(self.vars["attendees"].get()),
            speaker_names=dict(self.speaker_names),
        )
        # Each run gets its own cancel flag and client, so a cancelled run that is
        # still winding down cannot interfere with a new one.
        self.run_id += 1
        run = _Run()
        self.cancel_event = run.cancel
        self.active_client = run
        self._set_busy(True)
        self.cancel_btn.configure(state="normal")
        self.progress["value"] = 0
        self.run_started = time.monotonic()
        self.current_step = "Starting..."
        self.run_words = 0
        self.run_setup = 0.0  # seconds spent on the one-time engine test, left out of the speed
        self.run_expected = None
        self.eta_text = ""
        self.eta_updated = 0.0
        picked = self.vars["engine_backend"].get()
        # Speeds are remembered per engine type: the graphics card is much faster than the processor.
        self.run_model = self.model.speed_key(picked or "auto")
        self._tick(reschedule=False)
        self.worker = threading.Thread(
            target=self._run, daemon=True,
            args=(self.run_id, self.cancel_event, transcript_path, self.vars["agenda"].get().strip(),
                  output, settings, run, picked))
        self.worker.start()

    def _run(self, *args):
        with winsys.keep_awake():  # no sleep part way through; ends with this thread
            self._run_job(*args)

    def _run_job(self, run_id, cancel_event, transcript_path, agenda_path, output, settings, run, picked):
        def post(message):
            self.messages.put((run_id,) + message)

        try:
            post(("log", f"Reading {Path(transcript_path).name}..."))
            transcript = normalize_transcript(read_document(transcript_path))
            agenda = None
            if agenda_path:
                post(("log", f"Reading agenda {Path(agenda_path).name}..."))
                agenda = read_document(agenda_path)
            else:
                post(("log", "No agenda given: headings will be taken from the discussion."))
            post(("log", f"Transcript has about {len(transcript.split()):,} words."))
            post(("words", len(transcript.split())))
            engine = self._get_engine(cancel_event, picked, post)
            client = engine.client()
            run.set_client(client)
            minutes = generate_minutes(client, transcript, agenda, settings,
                                       progress=lambda f, m: post(("progress", f, m)),
                                       cancel=cancel_event)
            if cancel_event.is_set():
                raise Cancelled()
            path = write_docx(minutes, output)
            confidential = write_in_camera_docx(minutes, in_camera_path(output))
            applog.info(f"Minutes: made from about {len(transcript.split()):,} words"
                        f"{' with an agenda' if agenda else ''}; {len(minutes.sections)} headings"
                        f"{'; separate in-camera document' if confidential else ''}")
            post(("done", str(path), str(confidential or ""), minutes.had_in_camera))
        except (Cancelled, RequestAborted):
            applog.info("Minutes: cancelled")
            post(("error", None))
        except EngineError as exc:
            applog.error("Making minutes (AI engine)", exc)
            message = messages.making_minutes(exc, output)
            with self.engine_lock:
                broken = self.engine is not None and self.engine.backend == "vulkan" and not self.engine.is_running()
            if broken and "cpu" in engines.available_backends():
                # The graphics card stopped working part way: use the processor from now on.
                post(("backend", "cpu", self.model.key))
                message = ("The graphics card stopped working while making the minutes. From now on the app "
                           "will use the processor instead (slower, but reliable). Click 'Generate minutes' "
                           "to try again.")
                applog.info("Graphics card stopped working; switching to the processor")
            post(("error", message))
        except Exception as exc:  # show anything unexpected instead of failing silently
            applog.error("Making minutes", exc)
            post(("error", messages.making_minutes(exc, output)))

    def _poll(self):
        try:
            while True:
                run_id, *message = self.messages.get_nowait()
                if run_id is None or message[0] in ("backend", "speed_estimate"):
                    self._handle_side_message(message)
                    continue
                if run_id != self.run_id or self.active_client is None:
                    continue  # left over from a run that was cancelled
                kind = message[0]
                if kind == "log":
                    self._log(message[1])
                elif kind == "words":
                    self.run_words = message[1]
                    self.run_expected = eta.expected_seconds(self.run_words, self.speed_for(self.run_model))
                    self.eta_text = ""  # show the estimate from earlier runs straight away
                elif kind == "step":
                    self.current_step = message[1]
                    self._log(message[1])
                elif kind == "progress":
                    self.progress["value"] = message[1] * 100
                    self._log(message[2])
                    if not message[2].lstrip().startswith("Warning"):
                        self.current_step = message[2].strip()
                elif kind == "done":
                    took = time.monotonic() - self.run_started - self.run_setup
                    speed = eta.updated_speed(self.speeds.get(self.run_model), self.run_words, took)
                    if speed:
                        self.speeds[self.run_model] = speed
                        self._save_settings()
                    self._finish(f"Finished in {_clock(time.monotonic() - self.run_started)}.", "#1a7f37")
                    self.active_client = None
                    self._log(f"Saved: {message[1]}")
                    if len(message) > 2 and message[2]:
                        self._log(f"Saved the in-camera minutes (confidential) separately: {message[2]}")
                    self._clear_meeting_fields()
                    self._log("Ready for the next meeting: choose another transcript.")
                    self._tell_done("Your minutes are ready", f"Saved: {Path(message[1]).name}")
                    extra = ""
                    if len(message) > 2 and message[2]:
                        extra = (f"\n\nThe in-camera minutes are in a separate, confidential document:\n"
                                 f"{message[2]}")
                    warning = f"\n\n{messages.IN_CAMERA_WARNING}" if len(message) > 3 and message[3] else ""
                    if messagebox.askyesno("Minutes ready",
                                           f"The draft minutes were saved to:\n{message[1]}{extra}{warning}\n\n"
                                           f"{CHECKING_NOTE}\n\nOpen them now?"):
                        _open_file(message[1])
                        if extra:
                            _open_file(message[2])
                elif kind == "error":
                    self._finish("Cancelled." if message[1] is None else "Stopped because of an error.",
                                 "#555555" if message[1] is None else "#c00000")
                    self.active_client = None
                    if message[1] is None:
                        self._log("Cancelled.")
                    else:
                        self._log("Error: " + message[1])
                        self._tell_done("The minutes were not finished", "Open the app to see what happened.")
                        messagebox.showerror("Something went wrong", message[1])
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _tell_done(self, title: str, text: str):
        """A sound, and if the window is in the background, a Windows notification and a flashing
        taskbar button, so people can do other work while the minutes are made."""
        winsys.beep()
        if not winsys.window_has_focus(self.root):
            self.notifier.show(title, text)
            winsys.flash(self.root)

    def _handle_side_message(self, message):
        """Messages about the engine choice, the model download and the engine test."""
        kind = message[0]
        if kind == "log":
            self._log(message[1])
        elif kind == "backend":
            self.backends[message[2]] = message[1]
            if message[2] != self.model.key:
                self._save_settings()
                return  # left over from a cancelled run with another model
            self.vars["engine_backend"].set(message[1])
            if self.run_started is not None and self.run_model.endswith("(auto)"):
                # The first run tested the engine: file the speed under the engine it chose, and
                # leave the one-time test out of it.
                self.run_model = self.model.speed_key(message[1])
                self.run_setup = time.monotonic() - self.run_started
            self._save_settings()
        elif kind == "speed_estimate":
            self.speed_estimates[f"{message[3]} ({message[1]})"] = message[2]
            self._save_settings()
            if message[3] == self.model.key and self.run_started is not None and self.run_expected is None and self.run_words:
                self.run_expected = eta.expected_seconds(self.run_words, message[2]) + self.run_setup
        elif kind == "file_words":
            if message[1] == self.vars["transcript"].get().strip() and self.run_started is None:
                self.estimate.set(self.estimate_text(message[2]) if message[2] else "")
        elif kind == "model_progress":
            self.progress["value"] = message[1] * 100
            self.status.configure(text=message[2], fg="#1f3a5f")
        elif kind == "model_done":
            self.busy_with_model = False
            self.progress["value"] = 0
            self._finish()
            if message[1] is None:
                self._log("The AI model is ready.")
                self.status.configure(text="The AI model is ready. Click 'Generate minutes' to start.",
                                      fg="#1a7f37")
            elif message[1] == "cancelled":
                self._log("Download stopped. Next time it continues where it stopped.")
            else:
                self._log("Error: " + message[1])
                messagebox.showerror("AI model", message[1])
    def _finish(self, status: str = "Ready.", color: str = "#000000"):
        self._set_busy(False)
        self.cancel_btn.configure(state="disabled")
        self.run_started = None
        self.status.configure(text=status, fg=color)
        self.detail.configure(text="", fg="#555555")
        self.detail.grid_remove()

    def _tick(self, reschedule: bool = True):
        """Every half second, show that the program is alive and what the model is doing."""
        if reschedule:
            self.root.after(500, self._tick)
        if self.run_started is None:
            return
        self.ticks += 1
        now = time.monotonic()
        dots = "." * (self.ticks % 4)
        elapsed = now - self.run_started
        # Refresh the estimate every 30 seconds so it doesn't flicker.
        if not self.eta_text or now - self.eta_updated >= 30:
            self.eta_text = eta.describe(eta.seconds_left(elapsed, self.progress["value"] / 100, self.run_expected))
            self.eta_updated = now
        self.status.configure(
            text=f"Working{dots:<3}   {_clock(elapsed)} elapsed   |   {self.eta_text}   |   {self.current_step}",
            fg="#1f3a5f")

        client = self.active_client
        activity = client.activity() if client is not None else None
        detail, color = "", "#555555"
        if activity is None or activity.request_started is None:
            detail = "Preparing the next step..."
        elif activity.first_token_at is None:
            waited = now - activity.request_started
            detail = (f"Waiting for the model to start answering ({_clock(waited)}). "
                      "It is reading the text; the first step also loads the model into memory, "
                      "which can take a minute or two.")
            if waited > STALL_BEFORE_FIRST_WORD:
                detail = (f"No answer from the AI engine for {_clock(waited)}. It may be stuck, or this computer "
                          "may be very slow. You can click Cancel and try again.")
                color = "#b35900"
        else:
            writing_for = max(activity.last_token_at - activity.first_token_at, 0.001)
            speed = activity.tokens / writing_for if activity.tokens > 5 else 0
            silent = now - activity.last_token_at
            detail = f"The model is writing its answer: {activity.tokens:,} pieces of text so far"
            detail += f" ({speed:.1f} per second)." if speed else "."
            if speed and speed < SLOW_SPEED:
                detail += " That is slow, so this computer will take a while; that's normal without a graphics card."
            if silent > STALL_WHILE_WRITING:
                detail = (f"The AI engine has not written anything for {_clock(silent)}. It may be stuck. "
                          "You can click Cancel and try again.")
                color = "#b35900"
        self.detail.configure(text=detail, fg=color)
        warning = color != "#555555"
        if self.vars["show_activity"].get() or warning:
            self.detail.grid()
        else:
            self.detail.grid_remove()

    def _clear_meeting_fields(self):
        """After minutes are saved, empty everything specific to that meeting so the next
        one starts fresh. Organization name, meeting type and settings are kept."""
        for key in ("transcript", "agenda", "output", "date", "location", "attendees"):
            self.vars[key].set("")
        self.speaker_names = {}
        self.output_chosen = False
        self._show_options_state()

    def _list_row(self, parent, row: int, label: str, key: str, title: str, hint: str):
        """One saved list (names or acronyms): type an entry, press Enter or Add, and it is
        added to the list shown underneath. The list itself is kept in self.vars[key]."""
        pad = {"padx": 8, "pady": 4}
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", **pad)
        line = ttk.Frame(parent)
        line.grid(row=row, column=1, sticky="ew", **pad)
        line.columnconfigure(0, weight=1)
        typed = tk.StringVar()
        self.typed[key] = typed
        entry = ttk.Entry(line, textvariable=typed)
        entry.grid(row=0, column=0, sticky="ew")
        entry.bind("<Return>", lambda _e: self._add_to_list(key))
        entry.bind("<KP_Enter>", lambda _e: self._add_to_list(key))
        ttk.Button(line, text="Add", width=6, command=lambda: self._add_to_list(key)).grid(
            row=0, column=1, padx=(6, 0))
        ttk.Button(line, text="Edit list...", command=lambda: self._edit_list(key, title)).grid(
            row=0, column=2, padx=(6, 0))
        ttk.Label(parent, text=hint, foreground="#666").grid(row=row + 1, column=0, columnspan=2,
                                                            sticky="w", padx=8)
        shown = tk.StringVar()
        ttk.Label(parent, textvariable=shown, foreground="#1D4ED8").grid(
            row=row + 2, column=0, columnspan=2, sticky="w", padx=8)
        self.added_now[key] = []  # only what was added since this window opened is listed
        self.shown_lines[key] = shown
        shown.set(_saved_summary(self.vars[key].get(), []))

    def _add_to_list(self, key: str):
        """Move what was typed into the saved list (commas allowed for several at once)."""
        typed = self.typed[key]
        new = _split_entries(typed.get())
        if not new:
            return "break"
        current = _split_entries(self.vars[key].get())
        known = {e.lower() for e in current}
        added = [e for e in new if e.lower() not in known]
        current += added
        self.vars[key].set(", ".join(current))
        self.added_now.setdefault(key, []).extend(added)
        if key in self.shown_lines:
            self.shown_lines[key].set(_saved_summary(self.vars[key].get(), self.added_now[key]))
        typed.set("")
        self._save_settings()
        return "break"

    def speed_for(self, key: str) -> float | None:
        """Seconds per 1,000 words on this computer: measured, or the engine test's first guess."""
        return self.speeds.get(key) or self.speed_estimates.get(key)

    def set_model(self, choice: model_files.ModelChoice):
        """Use this model from now on, with its own computer test and speeds."""
        self.backends[self.model.key] = self.vars["engine_backend"].get()
        self.model = choice
        self.vars["engine_backend"].set(self.backends.get(choice.key, ""))
        self._save_settings()
        self._estimate_soon()

    def _setup(self, first_run: bool = False, page: int = 0):
        """The guided setup: shown on first start, and again from the Setup button."""
        if self.active_client is not None or self.busy_with_model:
            messagebox.showinfo("Setup", "Please wait until the current job has finished, or cancel it.")
            return
        from setup_wizard import SetupWizard
        self.wizard = SetupWizard(self, first_run, page)

    def _about(self):
        """Name, version, licence and where to get the source code (required by the AGPL)."""
        win = tk.Toplevel(self.root)
        win.title(f"About {APP_NAME}")
        make_modal(win, self.root)
        win.resizable(False, False)
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{APP_NAME} {__version__}", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, text=f"Build {VERSION_TEXT.split('(build ')[1].rstrip(')')}", foreground="#666").pack(anchor="w")
        ttk.Label(frame, justify="left", text=(
            "Meeting minutes, made privately on your own computer.\n\n"
            "The AI runs on this computer, not in the cloud. Your transcripts, agendas\n"
            "and minutes never leave it. No account, no tracking: the app collects and\n"
            "sends nothing. It goes online only once, to download the AI model.\n\n"
            "Have a recording? Turn it into a transcript on your own computer (for example\n"
            "with the free Vibe app), then load it here.\n\n"
            f"{COPYRIGHT}\n"
            "Built with the help of Claude (Anthropic's AI coding assistant), which wrote\n"
            "much of the code. Claude is not part of this app and never sees your meetings.\n\n"
            "This program is free software: you can redistribute it and/or modify it\n"
            "under the terms of the GNU Affero General Public License, version 3 or\n"
            "(at your option) any later version. It comes with NO WARRANTY.\n\n"
            "Source code:")).pack(anchor="w", pady=(6, 0))
        link = tk.Label(frame, text=SOURCE_URL, fg="#0645ad", cursor="hand2", font=("TkDefaultFont", 10, "underline"))
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda _e: _open_file(SOURCE_URL))
        ttk.Label(frame, justify="left", text=(
            "\nYour settings, saved names and acronyms, the AI model and the logs are kept\n"
            f"only on this computer, in:\n{paths.data_dir()}\n"
            "Deleting settings.json there resets the app.")).pack(anchor="w")
        folder_row = ttk.Frame(frame)
        folder_row.pack(anchor="w", pady=(4, 0))
        ttk.Button(folder_row, text="Open logs and models folder",
                   command=lambda: _open_file(str(paths.data_dir()))).pack(side="left")
        help_row = ttk.Frame(frame)
        help_row.pack(anchor="w", pady=(10, 0))
        ttk.Button(help_row, text="Email support...", command=lambda: self._email_support(win)).pack(side="left")
        ttk.Button(help_row, text="Save support report...",
                   command=lambda: self._support_report(win)).pack(side="left", padx=6)
        ttk.Label(frame, justify="left", foreground="#666", text=(
            f"Email support opens a new message to {SUPPORT_EMAIL} in your own email program, with a short\n"
            "report about this computer and the app (no meeting content). Nothing is sent until you click Send.\n"
            f"You can also report a problem at {ISSUES_URL}")).pack(anchor="w", pady=(6, 0))
        here = paths.program_dir()
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="View licence",
                   command=lambda: self._show_text("Licence", here / "LICENSE", win)).pack(side="left")
        ttk.Button(buttons, text="Third-party licences",
                   command=lambda: self._show_text("Third-party licences", here / "THIRD_PARTY_LICENSES.md",
                                                   win)).pack(
            side="left", padx=6)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")

    def _report_text(self) -> str:
        settings = {k: self.vars[k].get() for k in SAVED_FIELDS}
        settings.update(speeds=self.speeds, speed_estimates=self.speed_estimates, setup_done=self.setup_done,
                        ollama_model=self.model.to_settings())
        return applog.support_report(VERSION_TEXT, settings)

    def _email_support(self, parent):
        """Open a new email to support in the user's own email program, with the report in it.
        The app itself sends nothing: the user reads the message and clicks Send."""
        text = self._report_text()
        intro = "Please describe what happened (no meeting content, please):\n\n\n\n--- Support report ---\n"
        body = intro + text
        mail = _mailto(SUPPORT_EMAIL, f"{APP_NAME} {__version__}: help", body)
        copied = False
        if len(mail) > 1800:  # too long for some email programs: put the report on the clipboard instead
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            copied = True
            mail = _mailto(SUPPORT_EMAIL, f"{APP_NAME} {__version__}: help",
                           intro + "(The report is on the clipboard: click here and press Ctrl+V to paste it.)\n")
        try:
            if sys.platform.startswith("win"):
                os.startfile(mail)  # type: ignore[attr-defined]  # the default email program
            else:
                import webbrowser
                if not webbrowser.open(mail):
                    raise OSError("no email program")
        except OSError:  # no email program set up: copy the report so it can be pasted into webmail
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            copied = True
        applog.info("Support email opened")
        if copied:
            messagebox.showinfo("Email support", (
                f"If no new email opened, write to {SUPPORT_EMAIL} from your usual email.\n\n"
                "The support report has been copied: paste it into the email with Ctrl+V. It has no meeting "
                "content: no transcripts, minutes, names or organization."), parent=parent)

    def _support_report(self, parent):
        """Save a support report (computer, set-up, recent errors; no meeting content) where the user chooses."""
        text = self._report_text()
        desktop = Path.home() / "Desktop"
        path = self._ask(
            filedialog.asksaveasfilename, parent=parent, title="Save support report", defaultextension=".txt",
            initialdir=str(desktop if desktop.is_dir() else Path.home()),
            initialfile="Board Meeting Minutes Maker support report.txt", filetypes=[("Text file", "*.txt")])
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Support report", messages.making_minutes(exc, path), parent=parent)
            return
        applog.info("Support report created")
        messagebox.showinfo("Support report", (
            f"Saved:\n{path}\n\nIt has no meeting content: no transcripts, minutes, names or organization. "
            f"The app sends nothing. Attach it to a GitHub issue ({ISSUES_URL}) or an email to "
            f"{SUPPORT_EMAIL}. You can open it first to see exactly what it contains."), parent=parent)

    def _show_text(self, title: str, path: Path, parent=None):
        """Show a text file (the licence) in a read-only, scrollable window."""
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            content = f"The file {path.name} is missing. It is also available at {SOURCE_URL}"
        parent = parent or self.root
        win = tk.Toplevel(parent)
        win.title(title)
        make_modal(win, parent)
        frame = ttk.Frame(win, padding=8)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, width=82, height=30, wrap="word")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        text.insert("1.0", content)
        text.configure(state="disabled")

    def _edit_list(self, key: str, title: str):
        """A larger window for a saved list (names or acronyms), one entry per line."""
        more = getattr(self, "more_win", None)
        parent = more if more is not None and more.winfo_exists() else self.root
        win = tk.Toplevel(parent)
        win.title(title)
        make_modal(win, parent)
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)
        example = ("MLS = Maplewood Literacy Society" if key == "acronyms" else "Jennifer Adeyemi")
        ttk.Label(frame, text=f"One per line, for example:  {example}\n"
                              "Kept for all future meetings until you change or clear it.",
                  justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        text = tk.Text(frame, width=50, height=14, wrap="none", undo=True)
        text.grid(row=1, column=0, columnspan=3, sticky="nsew")
        entries = _split_entries(self.vars[key].get())
        text.insert("1.0", "\n".join(entries))

        def save():
            self.vars[key].set(", ".join(_split_entries(text.get("1.0", "end").replace("\n", ","))))
            self._save_settings()
            win.destroy()

        def clear():
            if messagebox.askyesno(title, f"Clear the whole {title.lower()} list?", parent=win):
                text.delete("1.0", "end")

        ttk.Button(frame, text="Clear all", command=clear).grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Button(frame, text="Cancel", command=win.destroy).grid(row=2, column=1, sticky="e", pady=(8, 0))
        ttk.Button(frame, text="Save", command=save).grid(row=2, column=2, sticky="e", padx=(6, 0), pady=(8, 0))
        text.focus_set()

    def _edit_meeting_types(self, parent=None, on_change=None):
        """A small window for adding, removing and reordering meeting types."""
        parent = parent or self.root
        win = tk.Toplevel(parent)
        win.title("Meeting types")
        make_modal(win, parent)
        win.resizable(False, False)
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)

        listbox = tk.Listbox(frame, height=10, width=36, exportselection=False)
        listbox.grid(row=0, column=0, rowspan=5, sticky="nsew")
        for name in self.meeting_types:
            listbox.insert("end", name)

        new_name = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=new_name, width=36)
        entry.grid(row=5, column=0, sticky="ew", pady=(8, 0))

        def save():
            self.meeting_types = list(listbox.get(0, "end"))
            self.type_box.configure(values=self.meeting_types)
            self._save_settings()
            if on_change:
                on_change()

        def add(_event=None):
            name = new_name.get().strip()
            if not name:
                return
            if name.lower() in (n.lower() for n in listbox.get(0, "end")):
                messagebox.showinfo("Meeting types", f"'{name}' is already in the list.", parent=win)
                return
            listbox.insert("end", name)
            listbox.selection_clear(0, "end")
            listbox.selection_set("end")
            listbox.see("end")
            new_name.set("")
            save()

        def remove():
            selected = listbox.curselection()
            if selected:
                listbox.delete(selected[0])
                save()

        def move(step):
            selected = listbox.curselection()
            if not selected:
                return
            i = selected[0]
            j = i + step
            if 0 <= j < listbox.size():
                name = listbox.get(i)
                listbox.delete(i)
                listbox.insert(j, name)
                listbox.selection_set(j)
                save()

        def restore():
            if messagebox.askyesno("Meeting types", "Replace the list with the original meeting types?",
                                   parent=win):
                listbox.delete(0, "end")
                for name in MEETING_TYPES:
                    listbox.insert("end", name)
                save()

        entry.bind("<Return>", add)
        ttk.Button(frame, text="Add", command=add).grid(row=5, column=1, sticky="ew", padx=(8, 0), pady=(8, 0))
        ttk.Button(frame, text="Remove", command=remove).grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Button(frame, text="Move up", command=lambda: move(-1)).grid(row=1, column=1, sticky="ew", padx=(8, 0))
        ttk.Button(frame, text="Move down", command=lambda: move(1)).grid(row=2, column=1, sticky="ew", padx=(8, 0))
        ttk.Button(frame, text="Restore defaults", command=restore).grid(row=3, column=1, sticky="new",
                                                                        padx=(8, 0))
        ttk.Label(frame, text="Type a new meeting type above and click Add.", foreground="#666").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Button(frame, text="Done", command=win.destroy).grid(row=7, column=1, sticky="e", pady=(10, 0))
        entry.focus_set()

    def _cancel(self):
        if self.busy_with_model:
            self.model_cancel.set()
            return
        self.cancel_event.set()
        if self.active_client is not None:
            self.active_client.abort()  # stops the request the engine is working on
        self.active_client = None
        self._finish("Cancelled.", "#555555")
        self.progress["value"] = 0
        self._log("Cancelled. You can start again.")

    def _log(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    # ---------------------------------------------------------------- settings
    def _load_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        speeds = data.get("speeds")
        if isinstance(speeds, dict):
            self.speeds = {str(k): float(v) for k, v in speeds.items() if isinstance(v, (int, float)) and v > 0}
        self.setup_done = bool(data.get("setup_done", False))
        guesses = data.get("speed_estimates")
        if isinstance(guesses, dict):
            self.speed_estimates = {str(k): float(v) for k, v in guesses.items()
                                    if isinstance(v, (int, float)) and v > 0}
        types = data.get("meeting_types")
        if isinstance(types, list) and all(isinstance(t, str) for t in types):
            self.meeting_types = [OLD_MEETING_TYPES.get(t, t) for t in types if t.strip()]
        for key in SAVED_FIELDS:
            if key in data:
                value = data[key]
                if key == "meeting_type":
                    value = OLD_MEETING_TYPES.get(str(value), value)
                elif key in ("terms", "acronyms"):  # tidy lists saved with semicolons
                    value = ", ".join(_split_entries(str(value)))
                self.vars[key].set(value if isinstance(value, bool) else str(value))
        self.model = model_files.choice_from_settings(data.get("ollama_model"))
        self.ollama_folder = str(data.get("ollama_folder") or "")
        self.ollama_note_seen = bool(data.get("ollama_note_seen", False))
        backends = data.get("backends")
        if isinstance(backends, dict):  # settings from 1.1 have only engine_backend, for the built-in model
            self.backends = {str(k): v for k, v in backends.items() if v in engines.BACKENDS}
            self.vars["engine_backend"].set(self.backends.get(self.model.key, ""))

    def _save_settings(self):
        try:
            data = {k: self.vars[k].get() for k in SAVED_FIELDS}
            data["meeting_types"] = self.meeting_types
            data["speeds"] = self.speeds
            data["setup_done"] = self.setup_done
            data["speed_estimates"] = self.speed_estimates
            self.backends[self.model.key] = self.vars["engine_backend"].get()
            data["backends"] = {k: v for k, v in self.backends.items() if v}
            data["ollama_model"] = self.model.to_settings()
            data["ollama_folder"] = self.ollama_folder
            data["ollama_note_seen"] = self.ollama_note_seen
            SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _on_close(self):
        self.notifier.hide()
        self._save_settings()
        self.cancel_event.set()
        if self.active_client is not None:
            self.active_client.abort()
        if self.busy_with_model:
            self.model_cancel.set()
        self._stop_engine()
        self.root.destroy()


def make_modal(win, parent):
    """Keep a small window in front of the one that opened it, and block clicks on everything
    else until it is closed. When it closes, a parent popup (e.g. More options) gets the block back."""
    win.transient(parent)

    def grab(tries=20):
        try:
            win.grab_set()  # needs the window on screen, so retry briefly
        except tk.TclError:
            if tries and win.winfo_exists():
                win.after(50, lambda: grab(tries - 1))
    win.after_idle(grab)

    def closed(event):
        if event.widget is not win:
            return
        top = parent.winfo_toplevel()
        if isinstance(top, tk.Toplevel) and top.winfo_exists():
            try:
                top.grab_set()
                top.focus_set()
            except tk.TclError:
                pass
    win.bind("<Destroy>", closed, add="+")


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def _mailto(to: str, subject: str, body: str) -> str:
    from urllib.parse import quote
    return f"mailto:{to}?subject={quote(subject)}&body={quote(body.replace(chr(13), ''))}"


def _default_output(transcript_path: str) -> str:
    """'Minutes - <transcript name>.docx' next to the transcript, without overwriting an existing file."""
    transcript = Path(transcript_path)
    candidate = transcript.with_name(f"Minutes - {transcript.stem}.docx")
    number = 2
    while candidate.exists():
        candidate = transcript.with_name(f"Minutes - {transcript.stem} ({number}).docx")
        number += 1
    return os.path.normpath(str(candidate))


def _open_file(path: str):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        else:
            subprocess.run(["xdg-open", path], check=False)
    except OSError:
        pass


ASSETS_DIR = str(paths.program_dir() / "assets")
CHECKING_NOTE = messages.CHECKING_NOTE  # shown when minutes are ready


def _split_entries(text: str) -> list[str]:
    """Names or acronyms typed with commas or semicolons between them."""
    return [e.strip() for e in re.split(r"[,;]", text) if e.strip()]


def _saved_summary(saved: str, added: list[str], limit: int = 70) -> str:
    """The blue line under the names/acronyms box: what was just added, and how many are saved in total."""
    total = len(_split_entries(saved))
    if not total:
        return "Nothing saved yet."
    count = f"{total} saved in total"
    if not added:
        return f"{count}. Click Edit list... to see or change them."
    text, shown = "", 0
    for e in added:
        if text and len(text) + len(e) > limit:
            break
        text = f"{text}, {e}" if text else e
        shown += 1
    more = len(added) - shown
    return f"Added: {text}" + (f" and {more} more" if more else "") + f"   ({count})"


def _in_camera_level(label: str) -> str:
    """'Motions only' -> 'motions'; anything unknown -> the default, 'brief'."""
    return next((k for k, v in incamera.LEVEL_LABELS.items() if v.lower() == str(label).strip().lower()
                 or k == str(label).strip().lower()), "brief")


def _make_dpi_aware():
    """Tell Windows the app draws itself at the screen's real resolution.

    Without this, on laptops set to 125% or 150% display scaling, Windows
    stretches the window like a photo, so the text and the title-bar icon look
    blurry and pixelated."""
    if not sys.platform.startswith("win"):
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Windows 8.1 and later
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def ui_scale(root):
    """How much bigger than a standard 96-dpi screen this one is (1.0, 1.25, 1.5...)."""
    try:
        return max(1.0, root.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        return 1.0


def _set_exact_size_icons(root, ico: str):
    """Hand Windows the icon drawn for this screen's exact sizes (title bar and taskbar),
    so it isn't shrinking a bigger picture, which looks soft. Windows only; best effort."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        root.update_idletasks()
        hwnd = int(root.wm_frame(), 16)
        IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
        for which, metric in ((0, 49), (1, 11)):  # ICON_SMALL / SM_CXSMICON, ICON_BIG / SM_CXICON
            size = user32.GetSystemMetrics(metric)
            handle = user32.LoadImageW(None, ico, IMAGE_ICON, size, size, LR_LOADFROMFILE)
            if handle:
                user32.SendMessageW(hwnd, WM_SETICON, which, handle)
                root._icon_handles = getattr(root, "_icon_handles", []) + [handle]
    except Exception:  # noqa: BLE001 - a nicer icon is never worth a crash
        pass


def _set_window_icon(root):
    """Show the app icon in the title bar and taskbar. A missing icon is not an error."""
    try:
        if sys.platform.startswith("win"):
            ico = os.path.join(ASSETS_DIR, "icon.ico")
            root.iconbitmap(default=ico)
            _set_exact_size_icons(root, ico)
        else:
            icons = [tk.PhotoImage(file=os.path.join(ASSETS_DIR, f"icon-{n}.png")) for n in (256, 48, 32, 16)]
            root.iconphoto(True, *icons)
            root._icons = icons  # keep a reference so Tk doesn't drop the images
    except (tk.TclError, OSError):
        pass


def main():
    _make_dpi_aware()
    root = tk.Tk()
    _set_window_icon(root)
    try:
        ttk.Style().theme_use("vista" if sys.platform.startswith("win") else "clam")
    except tk.TclError:
        pass
    applog.info(f"App started: version {VERSION_TEXT}")
    App(root)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] in ("--self-test", "--hold-engine"):
        from minutes import selftest
        sys.exit(selftest.main(sys.argv[1:]))
    main()
