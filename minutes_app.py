# SPDX-License-Identifier: AGPL-3.0-or-later
"""Board Meeting Minutes Maker: a desktop window for turning a meeting transcript
(and an optional agenda) into formal non-profit minutes with a local AI model.

Run with:  python minutes_app.py
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from minutes import APP_NAME, COPYRIGHT, SOURCE_URL, __version__, eta
from minutes import engine as engines
from minutes import model_files, paths
from minutes.engine import BACKEND_LABELS, LlamaServerEngine, choose_backend
from minutes.llm_client import EngineError, RequestAborted
from minutes.pipeline import Cancelled, Settings, generate_minutes
from minutes.readers import ReadError, read_document
from minutes.transcripts import normalize_transcript
from minutes.writer import write_docx

SETTINGS_FILE = paths.settings_file()
FILE_TYPES = [("Documents", "*.txt *.docx *.pdf *.md *.vtt *.srt"), ("Word", "*.docx"), ("PDF", "*.pdf"),
              ("Text", "*.txt"), ("Zoom/Teams captions", "*.vtt *.srt"), ("All files", "*.*")]
MEETING_TYPES = ["Board of Directors", "Annual General Meeting", "Special General Meeting",
                 "Executive Committee", "Finance Committee", "Governance Committee", "Committee"]
# How long the AI engine may stay silent before we warn that it might be stuck.
STALL_BEFORE_FIRST_WORD = 300  # seconds (loading a model on a slow computer takes a while)
STALL_WHILE_WRITING = 120  # seconds
SLOW_SPEED = 2.0  # tokens per second
SAVED_FIELDS = ("org_name", "meeting_type", "terms", "acronyms", "engine_choice", "engine_backend", "chunk_words",
                "last_folder", "show_activity")
CHOICE_BY_LABEL = {label: key for key, label in BACKEND_LABELS.items()}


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
        root.minsize(640, 560)

        self.vars = {
            "transcript": tk.StringVar(),
            "agenda": tk.StringVar(),
            "output": tk.StringVar(),
            "org_name": tk.StringVar(),
            "meeting_type": tk.StringVar(value="Board of Directors"),
            "date": tk.StringVar(),
            "location": tk.StringVar(),
            "terms": tk.StringVar(),
            "acronyms": tk.StringVar(),
            "engine_choice": tk.StringVar(value="auto"),  # auto, vulkan or cpu
            "engine_backend": tk.StringVar(value=""),  # what the automatic test picked on this computer
            "chunk_words": tk.StringVar(value="1800"),
            "last_folder": tk.StringVar(value=str(Path.home())),
            "show_activity": tk.BooleanVar(value=False),
        }
        self.meeting_types = list(MEETING_TYPES)  # replaced by the saved list, if any
        self.output_chosen = False  # True once the user picks the save location themselves
        self.speeds: dict[str, float] = {}  # seconds per 1,000 words, per model, on this computer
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
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._poll)
        root.after(500, self._tick)

    # ------------------------------------------------------------------ layout
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)

        privacy = ttk.Label(main, foreground="#1a7f37", text=(
            "\U0001F512 Private: the AI runs on this computer. Your meetings never go to the cloud."))
        privacy.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        files = ttk.LabelFrame(main, text="Files", padding=8)
        files.grid(row=1, column=0, columnspan=3, sticky="ew")
        files.columnconfigure(1, weight=1)
        self._file_row(files, 0, "Transcript:", "transcript", self._pick_transcript)
        self._file_row(files, 1, "Agenda (optional):", "agenda", self._pick_agenda)
        self._file_row(files, 2, "Save minutes as:", "output", self._pick_output)

        details = ttk.LabelFrame(main, text="Meeting details", padding=8)
        details.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(10, 0))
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
        ttk.Label(details, text="Meeting date (optional):").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(details, textvariable=self.vars["date"]).grid(row=2, column=1, sticky="ew", **pad)
        ttk.Label(details, text="Location (optional):").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(details, textvariable=self.vars["location"]).grid(row=3, column=1, sticky="ew", **pad)
        ttk.Label(details, text="Leave date and location blank to take them from the transcript.",
                  foreground="#666").grid(row=4, column=0, columnspan=2, sticky="w", padx=8)
        self._list_row(details, 5, "Names (optional):", "terms", "Names",
                       "Names the transcript often gets wrong, separated by commas: people, organizations, "
                       "places,\ne.g. Jennifer Adeyemi, Brightline Studio, Riverside Library.")
        self._list_row(details, 7, "Acronyms (optional):", "acronyms", "Acronyms",
                       "Acronyms, separated by commas, with their meaning if you like,\n"
                       "e.g. MLS = Maplewood Literacy Society, ED = Executive Director, AGM.")
        ttk.Label(details, text="Names and acronyms are kept for all future meetings until you change or "
                                "clear them.\nClick Edit... to see the whole list, change it or clear it.",
                  foreground="#666").grid(row=9, column=0, columnspan=2, sticky="w", padx=8)

        # Advanced settings: hidden until asked for.
        self.adv_shown = False
        self.adv_btn = ttk.Button(main, text="Show advanced settings \u25b8", command=self._toggle_advanced)
        self.adv_btn.grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(main, text="About", command=self._about).grid(row=3, column=2, sticky="e", pady=(10, 0))
        adv = ttk.LabelFrame(main, text="Advanced settings", padding=8)
        self.adv_frame = adv
        adv.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        adv.columnconfigure(1, weight=1)
        ttk.Label(adv, text="AI engine runs on:").grid(row=0, column=0, sticky="w", **pad)
        self.choice_label = tk.StringVar(value=BACKEND_LABELS.get(self.vars["engine_choice"].get(),
                                                                  BACKEND_LABELS["auto"]))
        choice_box = ttk.Combobox(adv, textvariable=self.choice_label, state="readonly", width=26,
                                  values=[BACKEND_LABELS[k] for k in ("auto", "vulkan", "cpu")])
        choice_box.grid(row=0, column=1, sticky="w", **pad)
        choice_box.bind("<<ComboboxSelected>>", self._engine_choice_changed)
        ttk.Button(adv, text="Test again", command=self._test_engine).grid(row=0, column=2, sticky="ew", **pad)
        self.engine_note = ttk.Label(adv, text=self._engine_note_text(), foreground="#666")
        self.engine_note.grid(row=1, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(adv, text="Words per part:").grid(row=2, column=0, sticky="w", **pad)
        ttk.Entry(adv, textvariable=self.vars["chunk_words"], width=10).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(adv, text=f"Your settings, names and acronyms, the AI model and the logs are kept on this "
                            f"computer in:\n{paths.data_dir()}",
                  foreground="#666", justify="left").grid(row=3, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(adv, text="Open folder", command=lambda: _open_file(str(paths.data_dir()))).grid(
            row=3, column=2, sticky="ew", **pad)
        adv.grid_remove()

        buttons = ttk.Frame(main)
        buttons.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(12, 4))
        self.generate_btn = ttk.Button(buttons, text="Generate minutes", command=self._start)
        self.generate_btn.pack(side="left")
        self.cancel_btn = ttk.Button(buttons, text="Cancel", command=self._cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=8)
        ttk.Checkbutton(buttons, text="Show model activity", variable=self.vars["show_activity"],
                        command=lambda: self._tick(reschedule=False)).pack(side="right")

        self.progress = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.progress.grid(row=6, column=0, columnspan=3, sticky="ew", pady=4)

        status_frame = ttk.Frame(main)
        status_frame.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(0, 6))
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
        status_frame.bind("<Configure>", lambda e: (self.status.configure(wraplength=e.width),
                                                     self.detail.configure(wraplength=e.width)))

        log_frame = ttk.Frame(main)
        log_frame.grid(row=8, column=0, columnspan=3, sticky="nsew")
        main.rowconfigure(7, weight=1)
        self.log = tk.Text(log_frame, height=9, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._log("Your meetings stay on this computer: nothing is sent to the cloud.")
        self._log("Choose a transcript, optionally an agenda, then click 'Generate minutes'.")

    def _file_row(self, parent, row, label, key, command):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        ttk.Entry(parent, textvariable=self.vars[key]).grid(row=row, column=1, sticky="ew", padx=4, pady=4)
        ttk.Button(parent, text="Browse...", command=command).grid(row=row, column=2, padx=4, pady=4)

    # ------------------------------------------------------------ file pickers
    def _pick_transcript(self):
        path = filedialog.askopenfilename(title="Choose the meeting transcript", filetypes=FILE_TYPES,
                                          initialdir=self.vars["last_folder"].get())
        if path:
            self.vars["transcript"].set(path)
            self.vars["last_folder"].set(str(Path(path).parent))
            if not self.output_chosen or not self.vars["output"].get():
                self.vars["output"].set(_default_output(path))
                self.output_chosen = False

    def _pick_agenda(self):
        path = filedialog.askopenfilename(title="Choose the meeting agenda (optional)", filetypes=FILE_TYPES,
                                          initialdir=self.vars["last_folder"].get())
        if path:
            self.vars["agenda"].set(path)

    def _pick_output(self):
        path = filedialog.asksaveasfilename(title="Save minutes as", defaultextension=".docx",
                                            filetypes=[("Word document", "*.docx")],
                                            initialdir=self.vars["last_folder"].get(),
                                            initialfile=Path(self.vars["output"].get() or "Minutes.docx").name)
        if path:
            self.vars["output"].set(path)
            self.output_chosen = True

    # ----------------------------------------------------------------- actions
    # ------------------------------------------------------------ AI engine
    def _engine_note_text(self) -> str:
        choice = self.vars["engine_choice"].get()
        picked = self.vars["engine_backend"].get()
        if choice != "auto":
            return f"Always uses the {BACKEND_LABELS[choice].lower()}."
        if picked:
            return f"Automatic: this computer uses the {BACKEND_LABELS[picked].lower()} (it was faster)."
        return "Automatic: the first run tests which is faster on this computer."

    def _engine_choice_changed(self, _event=None):
        self.vars["engine_choice"].set(CHOICE_BY_LABEL.get(self.choice_label.get(), "auto"))
        self.engine_note.configure(text=self._engine_note_text())
        self._save_settings()
        if self.active_client is None:
            self._stop_engine()  # the next run starts the engine the new way

    def _stop_engine(self):
        with self.engine_lock:
            engine, self.engine = self.engine, None
        if engine is not None:
            engine.stop()

    def _get_engine(self, cancel: threading.Event, choice: str, picked: str, post) -> LlamaServerEngine:
        """Return a running engine, starting it (and on first use testing the graphics card) if needed.
        Runs on the worker thread."""
        model = model_files.model_path()
        with self.engine_lock:
            wanted = choice if choice != "auto" else picked
            current = self.engine
            if current is not None and current.is_running() and (not wanted or current.backend == wanted):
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
            post(("backend", wanted))
        post(("step", "Starting the AI engine (loading the model into memory)..."))
        engine = LlamaServerEngine(model, wanted)
        try:
            engine.start(cancel)
        except EngineError:
            if choice != "auto" or wanted != "vulkan" or "cpu" not in engines.available_backends():
                raise
            post(("log", "The graphics card did not work this time, so the processor will be used."))
            post(("backend", "cpu"))
            engine = LlamaServerEngine(model, "cpu")
            engine.start(cancel)
        with self.engine_lock:
            self.engine = engine
        post(("log", f"The AI engine is running on the {BACKEND_LABELS[engine.backend].lower()}."))
        return engine

    def _test_engine(self):
        """Advanced > Test again: forget the saved choice and test both ways now."""
        if self.active_client is not None or self.busy_with_model:
            messagebox.showinfo("Please wait", "Please wait until the current work has finished.")
            return
        if not model_files.is_installed():
            messagebox.showinfo("AI model needed", "The AI model has to be downloaded first. "
                                "Click 'Generate minutes' to download it.")
            return
        self._stop_engine()
        self.busy_with_model = True
        self.generate_btn.configure(state="disabled")
        self.status.configure(text="Testing the AI engine on this computer...", fg="#1f3a5f")

        def work():
            post = lambda message: self.messages.put((None,) + message)  # noqa: E731
            try:
                best, results = choose_backend(model_files.model_path(), report=lambda m: post(("log", m)))
                lines = [f"{BACKEND_LABELS[r.backend]}: {r.describe()}" for r in results]
                post(("tested", best, "\n".join(lines)))
            except EngineError as exc:
                post(("tested", None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------- AI model file
    def _ensure_model(self) -> bool:
        """True if the model is on this computer; otherwise offer to get it (and return False)."""
        if model_files.is_installed():
            return True
        model = model_files.MODEL
        size_gb = model.size / 1e9
        if messagebox.askyesno(
                "Download the AI model?",
                f"Before the first meeting, the app needs its AI model ({model.name}, about {size_gb:.1f} GB).\n\n"
                "This is the only time the app goes online, and nothing about your meetings is sent. "
                "If the download is interrupted, it continues where it stopped.\n\nDownload it now?"):
            self._start_model_job(download=True)
        elif messagebox.askyesno(
                "Load the model from a file?",
                f"If you already have the file {model.filename} (for example, copied from another computer), "
                "you can choose it instead.\n\nChoose the file now?"):
            source = filedialog.askopenfilename(title=f"Choose {model.filename}",
                                                filetypes=[("AI model", "*.gguf"), ("All files", "*.*")])
            if source:
                self._start_model_job(download=False, source=source)
        return False

    def _start_model_job(self, download: bool, source: str | None = None):
        self.busy_with_model = True
        self.model_cancel = threading.Event()
        self.generate_btn.configure(state="disabled")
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
            try:
                if download:
                    model_files.download(cancel=self.model_cancel, progress=progress)
                else:
                    model_files.load_from_file(Path(source), cancel=self.model_cancel, progress=progress)
                self.messages.put((None, "model_done", None))
            except model_files.DownloadCancelled:
                self.messages.put((None, "model_done", "cancelled"))
            except (model_files.ModelError, OSError) as exc:
                self.messages.put((None, "model_done", str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def _start(self):
        transcript_path = self.vars["transcript"].get().strip()
        if not transcript_path:
            messagebox.showwarning("Missing transcript", "Please choose a transcript file.")
            return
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
            chunk_words=max(300, _int(self.vars["chunk_words"].get(), 1800)),
        )
        # Each run gets its own cancel flag and client, so a cancelled run that is
        # still winding down cannot interfere with a new one.
        self.run_id += 1
        run = _Run()
        self.cancel_event = run.cancel
        self.active_client = run
        self.generate_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress["value"] = 0
        self.run_started = time.monotonic()
        self.current_step = "Starting..."
        self.run_words = 0
        self.run_setup = 0.0  # seconds spent on the one-time engine test, left out of the speed
        self.run_expected = None
        self.eta_text = ""
        self.eta_updated = 0.0
        choice = self.vars["engine_choice"].get()
        picked = self.vars["engine_backend"].get()
        # Speeds are remembered per engine type: the graphics card is much faster than the processor.
        self.run_model = f"{model_files.MODEL.name} ({choice if choice != 'auto' else picked or 'auto'})"
        self._tick(reschedule=False)
        self.worker = threading.Thread(
            target=self._run, daemon=True,
            args=(self.run_id, self.cancel_event, transcript_path, self.vars["agenda"].get().strip(),
                  output, settings, run, choice, picked))
        self.worker.start()

    def _run(self, run_id, cancel_event, transcript_path, agenda_path, output, settings, run, choice, picked):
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
            engine = self._get_engine(cancel_event, choice, picked, post)
            client = engine.client()
            run.set_client(client)
            minutes = generate_minutes(client, transcript, agenda, settings,
                                       progress=lambda f, m: post(("progress", f, m)),
                                       cancel=cancel_event)
            if cancel_event.is_set():
                raise Cancelled()
            path = write_docx(minutes, output)
            post(("done", str(path)))
        except (Cancelled, RequestAborted):
            post(("error", None))
        except (ReadError, EngineError) as exc:
            post(("error", str(exc)))
        except PermissionError:
            post(("error", f"Could not save {output}. Is it open in Word? Close it and try again."))
        except Exception as exc:  # show anything unexpected instead of failing silently
            post(("error", f"Unexpected error: {exc!r}"))

    def _poll(self):
        try:
            while True:
                run_id, *message = self.messages.get_nowait()
                if run_id is None or message[0] == "backend":
                    self._handle_side_message(message)
                    continue
                if run_id != self.run_id or self.active_client is None:
                    continue  # left over from a run that was cancelled
                kind = message[0]
                if kind == "log":
                    self._log(message[1])
                elif kind == "words":
                    self.run_words = message[1]
                    self.run_expected = eta.expected_seconds(self.run_words, self.speeds.get(self.run_model))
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
                    self._clear_meeting_fields()
                    self._log("Ready for the next meeting: choose another transcript.")
                    if messagebox.askyesno("Minutes ready",
                                           f"The draft minutes were saved to:\n{message[1]}\n\nOpen them now?"):
                        _open_file(message[1])
                elif kind == "error":
                    self._finish("Cancelled." if message[1] is None else "Stopped because of an error.",
                                 "#555555" if message[1] is None else "#c00000")
                    self.active_client = None
                    if message[1] is None:
                        self._log("Cancelled.")
                    else:
                        self._log("Error: " + message[1])
                        messagebox.showerror("Something went wrong", message[1])
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _handle_side_message(self, message):
        """Messages about the engine choice, the model download and the engine test."""
        kind = message[0]
        if kind == "log":
            self._log(message[1])
        elif kind == "backend":
            self.vars["engine_backend"].set(message[1])
            if self.run_started is not None and self.run_model.endswith("(auto)"):
                # The first run tested the engine: file the speed under the engine it chose, and
                # leave the one-time test out of it.
                self.run_model = f"{model_files.MODEL.name} ({message[1]})"
                self.run_setup = time.monotonic() - self.run_started
            self.engine_note.configure(text=self._engine_note_text())
            self._save_settings()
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
        elif kind == "tested":
            self.busy_with_model = False
            self._finish()
            if message[1]:
                self.vars["engine_backend"].set(message[1])
                self.engine_note.configure(text=self._engine_note_text())
                self._save_settings()
                self._log("Engine test:\n" + message[2])
                messagebox.showinfo("AI engine", f"{message[2]}\n\nAutomatic will use the "
                                    f"{BACKEND_LABELS[message[1]].lower()}.")
            else:
                self._log("Error: " + message[2])
                messagebox.showerror("AI engine", message[2])

    def _finish(self, status: str = "Ready.", color: str = "#000000"):
        self.generate_btn.configure(state="normal")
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
                          "may be very slow. You can click Cancel and try a smaller 'Words per part' "
                          "(e.g. 1000) under Advanced settings.")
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
        for key in ("transcript", "agenda", "output", "date", "location"):
            self.vars[key].set("")
        self.output_chosen = False

    def _list_row(self, parent, row: int, label: str, key: str, title: str, hint: str):
        pad = {"padx": 8, "pady": 4}
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", **pad)
        line = ttk.Frame(parent)
        line.grid(row=row, column=1, sticky="ew", **pad)
        line.columnconfigure(0, weight=1)
        ttk.Entry(line, textvariable=self.vars[key]).grid(row=0, column=0, sticky="ew")
        ttk.Button(line, text="Edit...", command=lambda: self._edit_list(key, title)).grid(
            row=0, column=1, padx=(6, 0))
        ttk.Label(parent, text=hint, foreground="#666").grid(row=row + 1, column=0, columnspan=2,
                                                            sticky="w", padx=8)

    def _about(self):
        """Name, version, licence and where to get the source code (required by the AGPL)."""
        win = tk.Toplevel(self.root)
        win.title(f"About {APP_NAME}")
        win.transient(self.root)
        win.resizable(False, False)
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{APP_NAME} {__version__}", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, justify="left", text=(
            "Meeting minutes, made privately on your own computer.\n\n"
            "The AI runs on this computer, not in the cloud. Your transcripts, agendas\n"
            "and minutes never leave it. No account, no tracking: the app collects and\n"
            "sends nothing. It goes online only once, to download the AI model.\n\n"
            f"{COPYRIGHT}\n\n"
            "This program is free software: you can redistribute it and/or modify it\n"
            "under the terms of the GNU Affero General Public License, version 3 or\n"
            "(at your option) any later version. It comes with NO WARRANTY.\n\n"
            "Source code:")).pack(anchor="w", pady=(6, 0))
        link = tk.Label(frame, text=SOURCE_URL, fg="#0645ad", cursor="hand2", font=("TkDefaultFont", 10, "underline"))
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda _e: _open_file(SOURCE_URL))
        here = Path(__file__).resolve().parent
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="View licence",
                   command=lambda: self._show_text("Licence", here / "LICENSE")).pack(side="left")
        ttk.Button(buttons, text="Third-party licences",
                   command=lambda: self._show_text("Third-party licences", here / "THIRD_PARTY_LICENSES.md")).pack(
            side="left", padx=6)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")

    def _show_text(self, title: str, path: Path):
        """Show a text file (the licence) in a read-only, scrollable window."""
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            content = f"The file {path.name} is missing. It is also available at {SOURCE_URL}"
        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        frame = ttk.Frame(win, padding=8)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, width=82, height=30, wrap="word")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        text.insert("1.0", content)
        text.configure(state="disabled")

    def _toggle_advanced(self):
        self.adv_shown = not self.adv_shown
        if self.adv_shown:
            self.adv_frame.grid()
            self.adv_btn.configure(text="Hide advanced settings \u25be")
        else:
            self.adv_frame.grid_remove()
            self.adv_btn.configure(text="Show advanced settings \u25b8")

    def _edit_list(self, key: str, title: str):
        """A larger window for a saved list (names or acronyms), one entry per line."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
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
        entries = [e.strip() for e in self.vars[key].get().split(",") if e.strip()]
        text.insert("1.0", "\n".join(entries))

        def save():
            lines = [ln.strip().strip(",") for ln in text.get("1.0", "end").splitlines()]
            self.vars[key].set(", ".join(ln for ln in lines if ln))
            self._save_settings()
            win.destroy()

        def clear():
            if messagebox.askyesno(title, f"Clear the whole {title.lower()} list?", parent=win):
                text.delete("1.0", "end")

        ttk.Button(frame, text="Clear all", command=clear).grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Button(frame, text="Cancel", command=win.destroy).grid(row=2, column=1, sticky="e", pady=(8, 0))
        ttk.Button(frame, text="Save", command=save).grid(row=2, column=2, sticky="e", padx=(6, 0), pady=(8, 0))
        text.focus_set()

    def _edit_meeting_types(self):
        """A small window for adding, removing and reordering meeting types."""
        win = tk.Toplevel(self.root)
        win.title("Meeting types")
        win.transient(self.root)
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
        win.grab_set()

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
        types = data.get("meeting_types")
        if isinstance(types, list) and all(isinstance(t, str) for t in types):
            self.meeting_types = [t for t in types if t.strip()]
        for key in SAVED_FIELDS:
            if key in data:
                value = data[key]
                self.vars[key].set(value if isinstance(value, bool) else str(value))

    def _save_settings(self):
        try:
            data = {k: self.vars[k].get() for k in SAVED_FIELDS}
            data["meeting_types"] = self.meeting_types
            data["speeds"] = self.speeds
            SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _on_close(self):
        self._save_settings()
        self.cancel_event.set()
        if self.active_client is not None:
            self.active_client.abort()
        if self.busy_with_model:
            self.model_cancel.set()
        self._stop_engine()
        self.root.destroy()


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def _default_output(transcript_path: str) -> str:
    """'Minutes - <transcript name>.docx' next to the transcript, without overwriting an existing file."""
    transcript = Path(transcript_path)
    candidate = transcript.with_name(f"Minutes - {transcript.stem}.docx")
    number = 2
    while candidate.exists():
        candidate = transcript.with_name(f"Minutes - {transcript.stem} ({number}).docx")
        number += 1
    return str(candidate)


def _int(value: str, default: int) -> int:
    try:
        return int(str(value).strip())
    except ValueError:
        return default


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


ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _set_window_icon(root):
    """Show the app icon in the title bar and taskbar. A missing icon is not an error."""
    try:
        if sys.platform.startswith("win"):
            root.iconbitmap(default=os.path.join(ASSETS_DIR, "icon.ico"))
        else:
            icons = [tk.PhotoImage(file=os.path.join(ASSETS_DIR, f"icon-{n}.png")) for n in (256, 32, 16)]
            root.iconphoto(True, *icons)
            root._icons = icons  # keep a reference so Tk doesn't drop the images
    except (tk.TclError, OSError):
        pass


def main():
    root = tk.Tk()
    _set_window_icon(root)
    try:
        ttk.Style().theme_use("vista" if sys.platform.startswith("win") else "clam")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
