# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build check for the real bundled engine, used by the Windows build on GitHub.

Checks that the engine starts on 127.0.0.1 and answers a JSON request, that the automatic
graphics-card/processor choice works, and that the engine closes when the app is killed.
Works both from source and from the packaged app (Board Meeting Minutes Maker.exe --self-test).
It sends nothing anywhere: the engine only listens on this computer.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from . import engine, paths


def _app_command(*args: str) -> list[str]:
    """How to start this app again with extra arguments, packaged or from source."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, str(paths.program_dir() / "minutes_app.py"), *args]


def process_alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def hold_engine(model: str, pid_file: str) -> int:
    """Start an engine, write its process id, and wait to be killed (for the kill test)."""
    e = engine.LlamaServerEngine(Path(model), "cpu")
    e.start()
    Path(pid_file).write_text(str(e.process.pid), encoding="utf-8")
    time.sleep(600)
    return 0


def _sample_minutes(e, say) -> bool:
    """Make minutes from the made-up sample meeting, save them as Word and read them back."""
    from .pipeline import Settings, generate_minutes
    from .readers import read_document
    from .transcripts import normalize_transcript
    from .writer import write_docx

    examples = paths.program_dir() / "examples"
    transcript = normalize_transcript(read_document(examples / "sample_transcript.txt"))
    agenda = read_document(examples / "sample_agenda.txt")
    started = time.monotonic()
    minutes = generate_minutes(e.client(), transcript, agenda,
                               Settings(org_name="Sample Organization", meeting_date="2026-01-01"),
                               progress=lambda f, m: say(f"  {f:4.0%} {m}"))
    out = write_docx(minutes, paths.logs_dir() / "selftest-minutes.docx")
    text = read_document(out)
    say(f"Sample minutes: {len(minutes.sections)} sections, {len(text.split())} words, "
        f"{time.monotonic() - started:.0f} seconds")
    if "Minutes" not in text or not minutes.sections:
        say("FAILED: the sample minutes were empty")
        return False
    return True


def _window_extras(say) -> bool:
    """Drag and drop (packaged correctly), keep-awake and the notification, on a real window."""
    import tkinter as tk
    from . import winsys

    with winsys.keep_awake() as awake:
        say(f"Keep awake: {'OK' if awake else 'not available'}")
    if winsys.IS_WINDOWS and not awake:
        say("FAILED: could not keep the computer awake")
        return False
    root = tk.Tk()
    try:
        dnd = winsys.drop_support(root)
        say(f"Drag and drop: {'OK' if dnd else 'not available'}")
        if not dnd:
            say("FAILED: drag and drop did not load (is tkinterdnd2 in the package?)")
            return False
        icon = paths.program_dir() / "assets" / "icon.ico"
        notifier = winsys.Notifier(root, str(icon))
        root.update()
        # Informational only: a build machine may have no taskbar to show it on.
        say(f"Notification: {'shown' if notifier.show('Self-test', 'Board Meeting Minutes Maker self-test') else 'not shown'}")
        notifier.hide()
    finally:
        root.destroy()
    return _shortcut_checks(say)


def _shortcut_checks(say) -> bool:
    """The desktop shortcut can be made (into a temporary folder, not the real desktop), and the
    Windows Runtime parts for Pin to Start are in the package."""
    import tempfile
    from . import shortcuts

    if not shortcuts.can_make_shortcut():
        say("Desktop shortcut: not offered here")
    else:
        with tempfile.TemporaryDirectory() as folder:
            try:
                made = shortcuts.make_shortcut(Path(folder))
                say(f"Desktop shortcut: OK ({made.stat().st_size} bytes, starts {shortcuts.shortcut_target()[1] or 'the program'})")
            except OSError as exc:
                say(f"FAILED: desktop shortcut: {exc}")
                return False
    if getattr(sys, "frozen", False) and sys.platform.startswith("win"):
        try:
            import importlib
            for module in ("winrt.windows.applicationmodel", "winrt.windows.applicationmodel.core",
                           "winrt.windows.ui.startscreen"):
                importlib.import_module(module)
        except ImportError as exc:
            say(f"FAILED: Pin to Start parts missing from the package: {exc}")
            return False
        # Informational: a build machine (Windows Server) may not support pinning.
        say(f"Pin to Start: {'available' if shortcuts.can_pin_to_start() else 'not available here'}")
    return True


def run(model: str, say=print) -> bool:
    model_path = Path(model)
    say(f"Program folder: {paths.program_dir()}")
    if not _window_extras(say):
        return False
    say(f"Engines found: {engine.available_backends()}")
    if not engine.available_backends():
        say("FAILED: no engine found next to the program")
        return False
    best, results = engine.choose_backend(model_path, report=say)
    for r in results:
        say(f"  {r.backend}: {r.describe()} {r.error[:200]}")
    say(f"Automatic choice: {best}")

    e = engine.LlamaServerEngine(model_path, "cpu")
    e.start()
    try:
        if not e.base_url.startswith("http://127.0.0.1:"):
            say(f"FAILED: engine is not on this computer only: {e.base_url}")
            return False
        reply = e.client().chat_json("Reply in JSON.", 'Return {"ok": true}.',
                                     {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                      "required": ["ok"]})
        say(f"JSON reply: {reply}")
        if not isinstance(reply.get("ok"), bool):
            say("FAILED: the JSON reply was wrong")
            return False
        if not _sample_minutes(e, say):
            return False
    finally:
        e.stop()
    if e.is_running():
        say("FAILED: the engine did not stop")
        return False

    # Kill an app that started the engine: the engine must close too.
    pid_file = paths.logs_dir() / "selftest-engine.pid"
    pid_file.unlink(missing_ok=True)
    child = subprocess.Popen(_app_command("--hold-engine", str(model_path), str(pid_file)))
    for _ in range(600):
        if pid_file.exists() and pid_file.read_text(encoding="utf-8").strip():
            break
        if child.poll() is not None:
            say("FAILED: the helper app closed before starting the engine")
            return False
        time.sleep(0.5)
    else:
        child.kill()
        say("FAILED: the helper app never started the engine")
        return False
    pid = int(pid_file.read_text(encoding="utf-8"))
    child.kill()
    child.wait()
    for _ in range(20):
        if not process_alive(pid):
            break
        time.sleep(0.5)
    if process_alive(pid):
        say("FAILED: the engine kept running after the app was killed")
        return False
    say("Engine closed with its app: OK")
    say("SELF TEST PASSED")
    return True


def main(argv: list[str]) -> int:
    """minutes_app.py --self-test MODEL REPORT_FILE  |  --hold-engine MODEL PID_FILE"""
    if argv[0] == "--hold-engine":
        return hold_engine(argv[1], argv[2])
    report = Path(argv[2]) if len(argv) > 2 else None
    lines: list[str] = []

    def say(text: str) -> None:
        lines.append(text)
        if sys.stdout is not None:
            print(text, flush=True)
        if report is not None:
            report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        ok = run(argv[1], say)
    except Exception as exc:  # report anything unexpected instead of failing silently
        say(f"FAILED: {type(exc).__name__}: {exc}")
        ok = False
    return 0 if ok else 1
