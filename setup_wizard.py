# SPDX-License-Identifier: AGPL-3.0-or-later
"""First-run setup: a short guided window shown the first time the app starts.

Welcome -> computer check -> AI model -> test this computer -> your organization.
It can be run again from the main window's Setup button. Everything happens on this computer;
the only time it goes online is the one-time model download, which people who already have a
model from Ollama can skip (under Advanced).
"""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from minutes import APP_NAME, applog, eta, messages, model_files, ollama_models, paths, shortcuts, system_check
from minutes.engine import BACKEND_LABELS, ThinkingModel, check_model
from minutes.llm_client import EngineError, RequestAborted
from minutes.pipeline import Cancelled


def ui_scale(root):
    """How much bigger than a standard 96-dpi screen this one is (same as in minutes_app)."""
    try:
        return max(1.0, root.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        return 1.0

PAGES = ["Welcome", "Computer check", "AI model", "Test this computer", "Your organization"]
SLOW_HOUR = 45 * 60  # a one-hour meeting taking longer than this is "slow"
GREEN, ORANGE, RED, GREY = "#1a7f37", "#b35900", "#c00000", "#555555"
CHECK, WARN, LOCK = "✔", "⚠", "\U0001F512"


class SetupWizard:
    def __init__(self, app, first_run: bool, page: int = 0):
        self.app = app
        self.first_run = first_run
        self.win = tk.Toplevel(app.root)
        self.win.title(f"Set up {APP_NAME}")
        self.win.after_idle(self._grab)  # nothing else in the app can be clicked while setup is open
        self._k = ui_scale(app.root)
        self.win.minsize(int(640 * self._k), int(460 * self._k))
        self.win.protocol("WM_DELETE_WINDOW", self._close)
        self.messages: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False  # a download or the test is running
        self.page = 0
        self.test_lines: list[str] = []  # e.g. "Graphics card: 13.6 seconds"
        self.tested_where = ""  # e.g. "graphics card (Intel(R) UHD Graphics)"
        app.root.withdraw()  # only the setup window is shown while it is open

        outer = ttk.Frame(self.win, padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        self.steps = ttk.Label(outer, foreground=GREY)
        self.steps.grid(row=0, column=0, sticky="w")
        self.body = ttk.Frame(outer)
        self.body.grid(row=1, column=0, sticky="nsew", pady=(8, 8))
        self.body.columnconfigure(0, weight=1)
        nav = ttk.Frame(outer)
        nav.grid(row=2, column=0, sticky="ew")
        self.back_btn = ttk.Button(nav, text="< Back", command=lambda: self._go(self.page - 1))
        self.back_btn.pack(side="left")
        self.next_btn = ttk.Button(nav, text="Next >", command=self._next)
        self.next_btn.pack(side="right")
        self.later_btn = ttk.Button(nav, text="Finish later", command=self._close)
        self.later_btn.pack(side="right", padx=8)
        self._go(page)
        self.win.after(100, self._poll)
        self.win.lift()
        self.win.focus_force()

    # ---------------------------------------------------------------- pages
    def _go(self, page: int):
        if self.busy:
            return
        self.page = max(0, min(page, len(PAGES) - 1))
        for child in self.body.winfo_children():
            child.destroy()
        self.steps.configure(text="   >   ".join(
            f"[{name}]" if i == self.page else name for i, name in enumerate(PAGES)))
        self.back_btn.configure(state="normal" if self.page else "disabled")
        self.next_btn.configure(text="Finish" if self.page == len(PAGES) - 1 else "Next >", state="normal")
        getattr(self, f"_page_{self.page}")()

    def _next(self):
        if self.page == len(PAGES) - 1:
            self._finish()
        else:
            self._go(self.page + 1)

    def _title(self, text: str):
        ttk.Label(self.body, text=text, font=("TkDefaultFont", 14, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 10))

    def _text(self, row: int, text: str, **kw):
        label = ttk.Label(self.body, text=text, justify="left", wraplength=int(580 * self._k), **kw)
        label.grid(row=row, column=0, sticky="w", pady=(0, 8))
        return label

    def _page_0(self):
        self._title(f"Welcome to {APP_NAME}")
        self._text(1, "This app turns a meeting transcript (and the agenda, if you have one) into draft "
                      "minutes in Word, ready for your board to review and approve.")
        self._text(2, f"{LOCK} Your meetings never leave this computer. The AI runs here, not in the cloud. "
                      "There is no account and no tracking. The only time the app goes online is to download "
                      "its AI model, once.", foreground=GREEN, font=("TkDefaultFont", 10, "bold"))
        self._text(3, "Setup takes a few minutes: a quick check of this computer, the AI model download "
                      "(about 2.5 GB, once) and a short test of this computer's speed. "
                      "You can stop at any point and finish later.")

    def _page_1(self):
        self._title("Computer check")
        lines = system_check.check(paths.data_dir(), self.app.model.is_ready())
        grid = ttk.Frame(self.body)
        grid.grid(row=1, column=0, sticky="w")
        row = 0
        for line in lines:
            mark, color = (CHECK, GREEN) if line.ok else (WARN, ORANGE)
            tk.Label(grid, text=mark, fg=color, font=("TkDefaultFont", 12, "bold")).grid(row=row, column=0, padx=(0, 6))
            ttk.Label(grid, text=line.label + ":").grid(row=row, column=1, sticky="w")
            ttk.Label(grid, text=line.value, font=("TkDefaultFont", 10, "bold")).grid(
                row=row, column=2, sticky="w", padx=(10, 0))
            row += 1
            if line.advice:
                ttk.Label(grid, text=line.advice, foreground=ORANGE, wraplength=int(520 * self._k), justify="left").grid(
                    row=row, column=1, columnspan=2, sticky="w", pady=(0, 6))
                row += 1
        if all(line.ok for line in lines):
            self._text(2, "This computer meets the requirements.", foreground=GREEN)
        else:
            self._text(2, "You can continue anyway, but the app may be slow or may not work on this computer.")
        ttk.Button(self.body, text="Check again", command=lambda: self._go(1)).grid(row=3, column=0, sticky="w")

    def _page_2(self):
        self._title("The AI model")
        model, chosen = model_files.MODEL, self.app.model
        ready, have_built_in = chosen.is_ready(), model_files.is_installed()
        buttons = ttk.Frame(self.body)
        if ready and not chosen.from_ollama:
            self._text(1, f"{CHECK} The AI model ({model.name}) is on this computer.", foreground=GREEN)
        else:
            if ready:
                self._text(1, f"{CHECK} The app is using {chosen.name}, a model you already have from Ollama. "
                              "Nothing needs to be downloaded.", foreground=GREEN)
            elif chosen.from_ollama:
                self._text(1, messages.ollama_gone(chosen.name) + " Choose another under Advanced, or use the "
                              "built-in model.", foreground=ORANGE)
            else:
                self._text(1, f"The app needs its AI model, {model.name} (about {model.size / 1e9:.1f} GB). "
                              "This is the only time the app goes online, and nothing about your meetings is sent. "
                              "If the download is interrupted, it continues where it stopped.")
            buttons.grid(row=2, column=0, sticky="w", pady=(4, 8))
        if chosen.from_ollama and have_built_in:
            self.built_in_btn = ttk.Button(buttons, text="Use the built-in model instead",
                                           command=self._use_built_in)
            self.built_in_btn.pack(side="left", padx=(0, 8))
        elif not have_built_in:
            label = (f"Download the built-in model ({model.size / 1e9:.1f} GB)" if chosen.from_ollama
                     else "Download the AI model")
            self.download_btn = ttk.Button(buttons, text=label, command=lambda: self._get_model(True))
            self.download_btn.pack(side="left", padx=(0, 8))
        self.job_cancel_btn = ttk.Button(buttons, text="Cancel", command=lambda: self.cancel.set(), state="disabled")
        self.job_cancel_btn.pack(side="left")
        self.bar = ttk.Progressbar(self.body, mode="determinate", maximum=100)
        self.bar.grid(row=3, column=0, sticky="ew")
        if ready:
            self.bar.grid_remove()  # shown only while something is running
        self.job_status = self._text(4, "")
        # Advanced: other ways to get a model are hidden until asked for, so nobody is confused by them.
        toggle = ttk.Label(self.body, text="\u25B8 Advanced", foreground="#1D4ED8", cursor="hand2")
        toggle.grid(row=5, column=0, sticky="w", pady=(16, 0))
        advanced = ttk.Frame(self.body)
        self._ollama_choices(advanced)
        if not have_built_in:
            ttk.Label(advanced, text="Load the built-in model from a file", font=("TkDefaultFont", 10, "bold")).pack(
                anchor="w", pady=(12, 0))
            ttk.Label(advanced, text=f"Only for a computer without internet: download {model.filename} on another "
                                     "computer from huggingface.co/Qwen/Qwen3-4B-GGUF, copy it here (for example on "
                                     "a USB stick), then choose it below. It must be that exact file.",
                      foreground=GREY, justify="left", wraplength=int(580 * self._k)).pack(anchor="w", pady=(2, 6))
            self.file_btn = ttk.Button(advanced, text="Load the model from a file...",
                                       command=lambda: self._get_model(False))
            self.file_btn.pack(anchor="w")

        def flip(_event=None):
            if advanced.winfo_ismapped():
                advanced.grid_remove()
                toggle.configure(text="\u25B8 Advanced")
            else:
                self._list_ollama()
                advanced.grid(row=6, column=0, sticky="ew")
                toggle.configure(text="\u25BE Advanced")
            self._keep_on_screen()
        toggle.bind("<Button-1>", flip)
        self._flip_advanced = flip  # for tests and screenshots
        self._next_if_ready()

    def _keep_on_screen(self):
        """Move the window up if it grew past the bottom of the screen, so Next stays in reach."""
        self.win.update_idletasks()
        bar = int(80 * self._k)  # the title bar and the Windows taskbar
        room = self.win.winfo_screenheight() - bar
        self.win.maxsize(self.win.winfo_screenwidth(), max(room, int(460 * self._k)))
        if self.win.winfo_y() + self.win.winfo_reqheight() > room:
            self.win.geometry(f"+{self.win.winfo_x()}+{max(0, room - self.win.winfo_reqheight())}")

    def _next_if_ready(self):
        self.next_btn.configure(state="normal" if self.app.model.is_ready() else "disabled")

    # ------------------------------------------------- a model from Ollama
    def _ollama_choices(self, parent):
        """The list of models Ollama has already downloaded (filled in when Advanced is opened)."""
        ttk.Label(parent, text="Use a model you already have from Ollama", font=("TkDefaultFont", 10, "bold")).pack(
            anchor="w", pady=(6, 0))
        self.ollama_text = ttk.Label(parent, foreground=GREY, justify="left", wraplength=int(580 * self._k))
        self.ollama_text.pack(anchor="w", pady=(2, 6))
        self.ollama_box = ttk.Frame(parent)  # packed only when there is something to list
        self.ollama_list = tk.Listbox(self.ollama_box, height=3, width=56, exportselection=False,
                                      activestyle="none")
        scroll = ttk.Scrollbar(self.ollama_box, command=self.ollama_list.yview)
        self.ollama_list.configure(yscrollcommand=scroll.set)
        self.ollama_list.pack(side="left")
        scroll.pack(side="left", fill="y")
        self.ollama_list.bind("<<ListboxSelect>>", lambda _e: self._ollama_button_state())
        self.ollama_row = ttk.Frame(parent)
        self.ollama_row.pack(anchor="w", pady=(6, 0))
        self.ollama_btn = ttk.Button(self.ollama_row, text="Use this model", command=self._try_ollama)
        self.ollama_btn.pack(side="left", padx=(0, 8))
        self.ollama_cancel_btn = ttk.Button(self.ollama_row, text="Cancel", command=lambda: self.cancel.set(),
                                            state="disabled")
        self.ollama_cancel_btn.pack(side="left", padx=(0, 8))
        self.folder_btn = ttk.Button(self.ollama_row, text="Choose Ollama's models folder...",
                                     command=self._choose_ollama_folder)
        self.folder_btn.pack(side="left")
        self.ollama_found: list[ollama_models.OllamaModel] = []

    def _list_ollama(self):
        folder = Path(self.app.ollama_folder) if self.app.ollama_folder else None
        self.ollama_found = ollama_models.find(folder)
        self.ollama_list.delete(0, "end")
        chosen = self.app.model
        in_use = [chosen.from_ollama and m.path == chosen.path for m in self.ollama_found]
        for model, using in zip(self.ollama_found, in_use):
            self.ollama_list.insert("end", f" {model.name}   ({model.size / 1e9:.1f} GB)" +
                                    ("   in use" if using else ""))
        if self.ollama_found:
            self.ollama_text.configure(text="Skips the download. Ollama doesn't need to be running, and its files "
                                            "are not changed.")
            self.ollama_box.pack(anchor="w", before=self.ollama_row)
            first = in_use.index(True) if True in in_use else 0
            self.ollama_list.selection_set(first)
            self.ollama_list.see(first)
        else:
            self.ollama_text.configure(text=messages.OLLAMA_NONE_FOUND)
            self.ollama_box.pack_forget()
        self._ollama_button_state()

    def _ollama_button_state(self):
        ok = bool(self.ollama_found and self.ollama_list.curselection()) and not self.busy
        self.ollama_btn.configure(state="normal" if ok else "disabled")

    def _choose_ollama_folder(self):
        chosen = filedialog.askdirectory(parent=self.win, title="Choose the folder where Ollama keeps its models",
                                         mustexist=True)
        if chosen:
            self.app.ollama_folder = str(ollama_models.as_models_folder(Path(chosen)))
            self._list_ollama()

    def _try_ollama(self):
        """Test the selected model for real; only one that works replaces the current choice."""
        selected = self.ollama_list.curselection()
        if not selected:
            return
        model = self.ollama_found[selected[0]]
        if system_check.model_too_big(model.size) and not messagebox.askyesno(
                "This model may be too big", messages.ollama_too_big(model.size), icon="warning", parent=self.win):
            return
        still_using = self.app.model.name if self.app.model.is_ready() else ""
        self.cancel = cancel = threading.Event()
        self._busy(True)
        self.test_step = f"Trying {model.name}..."
        self.test_started = time.monotonic()
        self.bar.configure(mode="indeterminate")
        self.bar.grid()
        self.bar.start(15)
        self._test_tick()

        def work():
            try:
                why = ollama_models.problem(model.path)
                if why == ollama_models.THINKING_ONLY:
                    raise ThinkingModel(why)
                if why:
                    raise EngineError(why)
                self.app._stop_engine()  # two models at once may not fit in memory
                check_model(model.path, cancel)
                self.messages.put(("ollama_done", model, None))
            except RequestAborted:
                self.messages.put(("ollama_done", model, "cancelled"))
            except (EngineError, OSError) as exc:
                applog.error("Setup: trying a model from Ollama", exc)
                self.messages.put(("ollama_done", model, messages.ollama_model(exc, model.name, still_using)))

        threading.Thread(target=work, daemon=True).start()

    def _on_ollama_done(self, model, error):
        self.test_started = None
        self._set("bar", mode="determinate", value=0)
        try:
            self.bar.stop()
            self.bar.grid_remove()
        except tk.TclError:
            pass
        self._busy(False)
        if error is None and self.cancel.is_set():
            error = "cancelled"  # Cancel was clicked just as the test finished
        if error is not None:
            stopped = error == "cancelled"
            self._set("job_status", text="Stopped. Nothing was changed." if stopped else error,
                      foreground=GREY if stopped else RED)
            self._next_if_ready()
            return
        self._switch(model_files.ollama_choice(model))
        self.app._log(f"The app will use {model.name}, a model from Ollama.")
        if not self.app.ollama_note_seen:
            messagebox.showinfo("Check the minutes with extra care", messages.OLLAMA_UNTESTED, parent=self.win)
            self.app.ollama_note_seen = True
            self.app._save_settings()

    def _use_built_in(self):
        self._switch(model_files.built_in())
        self.app._log("The app will use its built-in AI model.")

    def _switch(self, choice):
        if choice != self.app.model:
            self.test_lines, self.tested_where = [], ""  # those were for the other model
            self.app.set_model(choice)
        self._go(2)

    def _page_3(self):
        self._title("Test this computer")
        if not self.app.model.is_ready():
            self._text(1, "The AI model isn't on this computer yet. Go back to \"AI model\" first.",
                       foreground=ORANGE)
            self.next_btn.configure(state="disabled")
            return
        backend = self.app.vars["engine_backend"].get()
        if backend:
            where = self.tested_where or BACKEND_LABELS[backend].lower()
            self._text(1, f"{CHECK} Tested: the AI runs on the {where}.", foreground=GREEN)
            if self.test_lines:
                self._text(2, "Test results:  " + "   |   ".join(self.test_lines), foreground=GREY)
            speed = self._speed()
            if speed:
                self._text(3, self._hour_text(speed))
            self._test_controls(4, "Test again", retest=True)
            self._text(5, "You can test again later from Setup, for example after updating the graphics driver.",
                       foreground=GREY)
        else:
            self._text(1, "The app checks whether this computer's graphics card or its processor runs the AI "
                          "faster, and remembers the answer. This takes a minute or two.")
            self._test_controls(2, "Start the test", retest=False)
            self.next_btn.configure(state="disabled")
        # While the test runs: a moving bar and the time so far, so it's clear the app is working.
        self.bar = ttk.Progressbar(self.body, mode="indeterminate")
        self.bar.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        self.bar.grid_remove()
        self.job_status = self._text(7, "")

    def _test_controls(self, row: int, label: str, retest: bool):
        line = ttk.Frame(self.body)
        line.grid(row=row, column=0, sticky="w")
        self.test_btn = ttk.Button(line, text=label, command=lambda: self._test(retest=retest))
        self.test_btn.pack(side="left", padx=(0, 8))
        self.job_cancel_btn = ttk.Button(line, text="Cancel", command=self.cancel.set, state="disabled")
        self.job_cancel_btn.pack(side="left")

    def _page_4(self):
        self._title("Your organization")
        self._text(1, "These are used in the heading of every set of minutes. You can change them any time "
                      "in the main window.")
        form = ttk.Frame(self.body)
        form.grid(row=2, column=0, sticky="ew")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="Organization name:").grid(row=0, column=0, sticky="w", pady=4)
        entry = ttk.Entry(form, textvariable=self.app.vars["org_name"], width=48)
        entry.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(form, text="Usual meeting type:").grid(row=1, column=0, sticky="w", pady=4)
        box = ttk.Combobox(form, textvariable=self.app.vars["meeting_type"], values=self.app.meeting_types)
        box.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(form, text="Edit list...", command=lambda: self.app._edit_meeting_types(
            parent=self.win, on_change=lambda: box.configure(values=self.app.meeting_types))).grid(
            row=1, column=2, pady=4)
        self._text(3, "Add your own meeting types (for example \"Program Committee\") with Edit list.",
                   foreground=GREY)
        self._text(4, "To try the app first, the program's examples folder has a made-up meeting "
                      "(sample_transcript.txt and sample_agenda.txt).", foreground=GREY)
        self._shortcut_choices(5)
        entry.focus_set()

    def _shortcut_choices(self, row: int):
        """Desktop shortcut and Pin to Start: ticked by default, done when Finish is clicked."""
        self.want_shortcut = tk.BooleanVar(value=True)
        self.want_pin = tk.BooleanVar(value=True)
        self.offer_shortcut = shortcuts.can_make_shortcut() and not shortcuts.has_shortcut()
        self.offer_pin = shortcuts.can_pin_to_start() and not shortcuts.is_pinned()
        if not (self.offer_shortcut or self.offer_pin):
            return
        box = ttk.Frame(self.body)
        box.grid(row=row, column=0, sticky="w", pady=(14, 0))
        ttk.Label(box, text="Make it easy to find:").grid(row=0, column=0, sticky="w")
        if self.offer_shortcut:
            ttk.Checkbutton(box, text="Add a shortcut to my desktop", variable=self.want_shortcut).grid(
                row=1, column=0, sticky="w", padx=(12, 0), pady=2)
        if self.offer_pin:
            ttk.Checkbutton(box, text="Pin to the Start menu (Windows will ask you to confirm)",
                            variable=self.want_pin).grid(row=2, column=0, sticky="w", padx=(12, 0), pady=2)

    def _apply_shortcuts(self):
        """Do what was ticked. A failure is explained, never fatal."""
        if getattr(self, "offer_shortcut", False) and self.want_shortcut.get():
            try:
                shortcuts.make_shortcut()
                self.app._log("Added a shortcut to the desktop.")
            except OSError:
                self.app._log("Could not add the desktop shortcut. You can drag the app from the Start menu "
                              "to the desktop instead.")
        if getattr(self, "offer_pin", False) and self.want_pin.get():
            try:
                if shortcuts.pin_to_start():
                    self.app._log("Pinned to the Start menu.")
            except OSError:
                self.app._log("Could not pin the app to Start. To do it yourself: open the Start menu, "
                              "right-click Board Meeting Minutes Maker and choose 'Pin to Start'.")

    # ------------------------------------------------------------- helpers
    def _speed(self) -> float | None:
        backend = self.app.vars["engine_backend"].get()
        return self.app.speed_for(self.app.model.speed_key(backend)) if backend else None

    @staticmethod
    def _hour_text(speed: float) -> str:
        hour = system_check.one_hour_estimate(speed)
        text = (f"A one-hour meeting should take about {_minutes(hour)} on this computer. "
                "This is a first guess; the estimate gets more accurate after each meeting.")
        if hour > SLOW_HOUR:
            text += (" That is slow, but it works: start it, plug in the laptop and leave the window open "
                     "(for example over lunch). Computers with a separate graphics card (for example NVIDIA or AMD) are much faster.")
        return text

    def _busy(self, on: bool):
        self.busy = on
        state = "disabled" if on else "normal"
        for button in (self.back_btn, self.next_btn, self.later_btn):
            button.configure(state=state)
        for name in ("download_btn", "file_btn", "test_btn", "built_in_btn", "ollama_btn", "folder_btn", "ollama_list"):
            self._set(name, state=state)
        for name in ("job_cancel_btn", "ollama_cancel_btn"):
            self._set(name, state="normal" if on else "disabled")

    def _set(self, widget_name: str, **kw):
        widget = getattr(self, widget_name, None)
        try:
            if widget is not None and widget.winfo_exists():
                widget.configure(**kw)
        except tk.TclError:
            pass

    # ----------------------------------------------------------- the jobs
    def _get_model(self, download: bool):
        source = None
        if not download:
            source = filedialog.askopenfilename(parent=self.win, title=f"Choose {model_files.MODEL.filename}",
                                                filetypes=[("AI model", "*.gguf"), ("All files", "*.*")])
            if not source:
                return
        self.cancel = threading.Event()
        self._busy(True)
        self.bar.grid()
        started = time.monotonic()
        action = "Downloading" if download else "Checking"

        def progress(done, total):
            elapsed = time.monotonic() - started
            text = f"{action}: {done / 1e6:,.0f} of {total / 1e6:,.0f} MB"
            if download and done > 0 and elapsed > 3:
                text += "   |   " + eta.describe((total - done) * elapsed / done)
            self.messages.put(("progress", done / total, text))

        def work():
            try:
                if download:
                    model_files.download(cancel=self.cancel, progress=progress)
                else:
                    model_files.load_from_file(Path(source), cancel=self.cancel, progress=progress)
                self.messages.put(("model_done", None))
            except model_files.DownloadCancelled:
                self.messages.put(("model_done", "cancelled"))
            except (model_files.ModelError, OSError) as exc:
                applog.error("Setup: getting the AI model", exc)
                self.messages.put(("model_done", messages.model_download(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _test(self, retest: bool):
        if retest:
            self.app.vars["engine_backend"].set("")
        self.cancel = threading.Event()
        self._set("job_cancel_btn", command=self.cancel.set)
        self.test_lines = []
        self.tested_where = ""
        self._busy(True)
        self.test_step = "Getting ready..."
        self.test_started = time.monotonic()
        self._set("job_status", text="Testing... this takes a few minutes. You can leave it running.",
                  foreground=GREY)
        try:
            self.bar.grid()
            self.bar.start(15)
        except tk.TclError:
            pass
        self.win.after(1000, self._test_tick)

        def work():
            try:
                if retest:
                    self.app._stop_engine()  # here, not in the window, so the window keeps responding
                engine = self.app._get_engine(self.cancel, "", self._post)
                card = engine.graphics_name()
                where = BACKEND_LABELS[engine.backend].lower() + (f" ({card})" if card else "")
                self.messages.put(("test_done", None, where))
            except (Cancelled, RequestAborted):
                self.messages.put(("test_done", "Cancelled", ""))
            except EngineError as exc:
                applog.error("Setup: computer test", exc)
                self.messages.put(("test_done", messages.engine_test(exc), ""))

        threading.Thread(target=work, daemon=True).start()

    def _post(self, message):
        """Messages from the app's engine start-up (log lines, the engine it chose, the speed guess)."""
        self.messages.put(("app",) + tuple(message))

    def _poll(self):
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            while True:
                kind, *rest = self.messages.get_nowait()
                getattr(self, f"_on_{kind}")(*rest)
        except queue.Empty:
            pass
        self.win.after(100, self._poll)

    def _on_app(self, kind, *rest):
        if kind in ("backend", "speed_estimate"):
            self.app._handle_side_message([kind, *rest])
        elif kind in ("log", "step"):
            self.app._log(rest[0])
            if getattr(self, "test_started", None) is not None:
                if not rest[0].startswith("First run"):
                    self.test_step = rest[0].strip()
            else:
                self._set("job_status", text=rest[0], foreground=GREY)
            if rest[0].startswith("  "):  # one line of the test results
                self.test_lines.append(rest[0].strip())

    def _on_progress(self, fraction, text):
        self._set("bar", value=fraction * 100)
        self._set("job_status", text=text, foreground=GREY)

    def _on_model_done(self, error):
        self._busy(False)
        if error is None:
            self.app._log("The AI model is ready.")
            self._switch(model_files.built_in())
        elif error == "cancelled":
            self._set("job_status", text="Download stopped. Next time it continues where it stopped.",
                      foreground=GREY)
            self._next_if_ready()
        else:
            self._set("job_status", text=error, foreground=RED)
            self._next_if_ready()

    def _test_tick(self):
        """Every second while testing: the current step and the time so far."""
        if not self.busy or getattr(self, "test_started", None) is None:
            return
        elapsed = int(time.monotonic() - self.test_started)
        self._set("job_status", text=f"{self.test_step}   ({elapsed // 60}:{elapsed % 60:02d} so far; usually 1 to 5 "
                                     "minutes. You can leave it running.)", foreground=GREY)
        try:
            self.win.after(1000, self._test_tick)
        except tk.TclError:
            pass

    def _on_test_done(self, error, where):
        self.test_started = None
        try:
            self.bar.stop()
        except tk.TclError:
            pass
        self._busy(False)
        if error is None:
            self.tested_where = where
            self.app._log(f"The AI engine is running on the {where}.")
            self._go(3)
        else:
            self._go(3)
            self._set("job_status", text=error, foreground=GREY if error == "Cancelled" else RED)

    # ---------------------------------------------------------- finishing
    def _finish(self):
        self._apply_shortcuts()
        self.app.setup_done = True
        self.app._save_settings()
        self._done()
        self.app._log("Setup is finished. Choose a transcript and click 'Generate minutes'.")

    def _grab(self, tries=20):
        try:
            self.win.grab_set()
        except tk.TclError:
            if tries and self.win.winfo_exists():
                self.win.after(50, lambda: self._grab(tries - 1))

    def _close(self):
        if self.busy:
            if not messagebox.askyesno("Stop setup?", "Something is still running. Stop it and close setup?",
                                       parent=self.win):
                return
            self.cancel.set()
        if self.first_run and not self.app.setup_done:
            messagebox.showinfo("Finish setup later",
                                "The app needs the AI model and the computer test before it can make minutes. "
                                "Setup will open again next time you start the app, or click Setup in the "
                                "main window to carry on.", parent=self.win)
        self.app._save_settings()
        self._done()

    def _done(self):
        self.win.destroy()
        self.app.root.deiconify()
        self.app.root.lift()


def _minutes(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    if minutes < 90:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    return f"{minutes / 60:.1f} hours"
