# SPDX-License-Identifier: AGPL-3.0-or-later
"""Take the Microsoft Store screenshots on Windows, using the made-up example meeting.

Run on Windows from the repository folder:  python tools/store_screenshots.py OUTPUT_FOLDER
It opens the app with a throwaway settings folder, puts it in a few states, captures the
window, and centres each capture on a 1920x1080 background (the Store's preferred size).
No meeting is processed and nothing is sent anywhere.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots").resolve()
OUT.mkdir(parents=True, exist_ok=True)

data = Path(tempfile.mkdtemp()) / "data"
data.mkdir(parents=True)
os.environ["MEETING_MINUTES_DATA"] = str(data)
(data / "settings.json").write_text(json.dumps({
    "setup_done": True, "engine_backend": "cpu",
    "org_name": "Riverside Community Food Network",
    "terms": "Jennifer Adeyemi, Riverside Library",
    "acronyms": "RCFN = Riverside Community Food Network",
    "speeds": {"Qwen3 4B (cpu)": 330.0},
}), encoding="utf-8")

sys.path.insert(0, str(ROOT))
import tkinter as tk  # noqa: E402
from PIL import Image, ImageGrab  # noqa: E402
import minutes_app  # noqa: E402

BACKGROUND = (232, 238, 248)
root = tk.Tk()
app = minutes_app.App(root)
# Put the example files somewhere that reads naturally in the screenshots.
import shutil  # noqa: E402
FILES = Path("C:/Board meetings") if sys.platform.startswith("win") else data.parent / "Board meetings"
FILES.mkdir(parents=True, exist_ok=True)
TRANSCRIPT = FILES / "November board meeting transcript.txt"
AGENDA = FILES / "November board meeting agenda.txt"
shutil.copy(ROOT / "examples" / "sample_transcript.txt", TRANSCRIPT)
shutil.copy(ROOT / "examples" / "sample_agenda.txt", AGENDA)


def grab(window, name: str):
    window.update()
    window.lift()
    window.update()
    # winfo_x/y is the outer corner (title bar and border included); rootx/y is the inside.
    ox, oy = window.winfo_x(), window.winfo_y()
    ix, iy = window.winfo_rootx(), window.winfo_rooty()
    border = max(0, ix - ox)
    shot = ImageGrab.grab(bbox=(ox, oy, ix + window.winfo_width() + border, iy + window.winfo_height() + border),
                          all_screens=sys.platform.startswith("win"))
    canvas = Image.new("RGB", (1920, 1080), BACKGROUND)
    scale = min(1.0, 1800 / shot.width, 1000 / shot.height)
    if scale < 1:
        shot = shot.resize((int(shot.width * scale), int(shot.height * scale)), Image.LANCZOS)
    else:
        grow = min(1.6, 1700 / shot.width, 980 / shot.height)
        shot = shot.resize((int(shot.width * grow), int(shot.height * grow)), Image.LANCZOS)
    canvas.paste(shot, ((1920 - shot.width) // 2, (1080 - shot.height) // 2))
    canvas.save(OUT / f"{name}.png")
    shot.save(OUT / f"{name}-window.png")
    print("saved", name, shot.size)


def step1():
    root.geometry("+80+60")
    app._take_files([str(TRANSCRIPT), str(AGENDA)])
    root.after(1500, lambda: (grab(root, "1-ready"), root.after(300, step2)))


def step2():
    app._toggle_details()
    root.after(800, lambda: (grab(root, "2-details"), root.after(300, step2b)))


def step2b():
    """Transcript options, for a transcript that calls people "Speaker 1", "Speaker 2"."""
    import re
    labels: dict[str, str] = {}

    def number(m):
        return labels.setdefault(m.group(1), f"Speaker {len(labels) + 1}") + ":"
    text = re.sub(r"^([A-Z][a-z]+(?: [A-Z][a-z'-]+)+):", number,
                  (ROOT / "examples" / "sample_transcript.txt").read_text(encoding="utf-8"), flags=re.M)
    speakers = FILES / "November board meeting transcript (speakers).txt"
    speakers.write_text(text, encoding="utf-8")
    app._set_transcript(str(speakers))
    app.vars["attendees"].set(", ".join(labels))
    app._transcript_options()
    first = next(iter(labels))
    app.options_speaker_boxes["Speaker 1"].set(first)
    root.after(1000, lambda: (grab(app.options_win, "5-transcript-options"), app.options_close(),
                              app._set_transcript(str(TRANSCRIPT)), app.vars["attendees"].set(""),
                              app._toggle_details(), root.after(300, step3)))


def step3():
    app._set_busy(True)
    app._show_work(True)
    app.progress["value"] = 45
    app.status.configure(text="Working..   6:40 elapsed   |   About 8 minutes left   |   Writing item 4 of 7",
                         fg="#1f3a5f")
    app._log("Reading the transcript and the agenda...")
    app._log("Writing the minutes item by item. Everything stays on this computer.")
    root.after(800, lambda: (grab(root, "3-working"), app._set_busy(False), app._show_work(False),
                             root.after(300, step4)))


def step4():
    app._setup(first_run=False)
    wiz = app.wizard
    root.after(1200, lambda: (grab(wiz.win, "4-setup-welcome"), root.after(300, finish)))


def finish():
    root.destroy()


root.after(1500, step1)
root.mainloop()
