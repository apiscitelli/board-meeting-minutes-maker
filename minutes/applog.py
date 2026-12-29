# SPDX-License-Identifier: AGPL-3.0-or-later
"""The app's own log, and the support report.

Both stay on this computer, in the app's data folder. Neither ever contains meeting text:
only events the app itself wrote (started, engine chosen, minutes made in N minutes, error
type and where in the code it happened). Error *messages* from Python can quote data, so
only the error's type and the code lines it passed through are logged.
"""

from __future__ import annotations

import logging
import logging.handlers
import platform
import sys
import time
import traceback
from pathlib import Path

from . import paths

LOG_NAME = "app.log"
_logger: logging.Logger | None = None


def log_file() -> Path:
    return paths.logs_dir() / LOG_NAME


def logger() -> logging.Logger:
    """The app log: rotated at 1 MB, three old files kept."""
    global _logger
    if _logger is None:
        _logger = logging.getLogger("meeting_minutes")
        _logger.setLevel(logging.INFO)
        _logger.propagate = False
        try:
            handler = logging.handlers.RotatingFileHandler(log_file(), maxBytes=1_000_000, backupCount=3,
                                                           encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
            _logger.addHandler(handler)
        except OSError:
            _logger.addHandler(logging.NullHandler())
    return _logger


def info(message: str) -> None:
    """Log an event. Never pass meeting text (names, headings, quotes) here."""
    logger().info(message)


def error(where: str, exc: BaseException) -> None:
    """Log an error by type and code location only (the message can contain meeting text)."""
    frames = traceback.extract_tb(exc.__traceback__)
    trail = " <- ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(frames[-6:]))
    logger().error(f"{where}: {type(exc).__name__}" + (f" at {trail}" if trail else ""))


def rotate(path: Path, max_bytes: int = 2_000_000) -> None:
    """Keep one old copy of a log that grows on its own (the engine's)."""
    try:
        if path.exists() and path.stat().st_size > max_bytes:
            old = path.with_suffix(path.suffix + ".1")
            if old.exists():
                old.unlink()
            path.rename(old)
    except OSError:
        pass


def last_errors(count: int = 5) -> list[str]:
    try:
        lines = log_file().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [line for line in lines if " ERROR " in line][-count:]


def recent_lines(count: int = 40) -> list[str]:
    try:
        return log_file().read_text(encoding="utf-8", errors="replace").splitlines()[-count:]
    except OSError:
        return []


def support_report(version: str, settings: dict) -> str:
    """Text for the support report: the computer, the app's set-up and its recent errors.
    No transcript, agenda or minutes content, no names, no organization."""
    from . import engine, model_files, system_check

    def line(label: str, value) -> str:
        return f"{label}: {value}"

    memory = system_check.total_memory()
    win, _ok = system_check.windows_version()
    model = model_files.choice_from_settings(settings.get("ollama_model"))
    try:
        installed = model.is_ready()
    except Exception:  # noqa: BLE001  (a report must never fail)
        installed = None
    try:
        cards = engine.list_graphics_cards()
    except Exception:  # noqa: BLE001
        cards = None
    try:
        backends = engine.available_backends()
    except Exception:  # noqa: BLE001
        backends = []
    speeds = settings.get("speeds") or {}
    estimates = settings.get("speed_estimates") or {}
    out = [
        "Board Meeting Minutes Maker - support report",
        "This report has no meeting content: no transcripts, agendas, minutes, names or organization.",
        "The app does not send it anywhere. Attach it to a GitHub issue or an email yourself.",
        "",
        line("Created", time.strftime("%Y-%m-%d %H:%M")),
        line("App version", version),
        line("Windows / system", win or platform.platform()),
        line("Python", platform.python_version() + (" (packaged app)" if getattr(sys, "frozen", False) else "")),
        line("Processor", platform.processor() or platform.machine()),
        line("Memory", f"{memory / 2**30:.1f} GB" if memory else "unknown"),
        line("Graphics cards the AI can use", ", ".join(cards) if cards else ("none found" if cards == [] else
                                                                               "unknown")),
        line("AI engines included", ", ".join(backends) or "none found"),
        line("Engine chosen by the computer test", settings.get("engine_backend") or "not tested yet"),
        line("AI model", f"{model.key}, {model.size / 1e9:.1f} GB ({'installed' if installed else 'not installed' if installed is False else 'unknown'})"),
        line("Setup finished", "yes" if settings.get("setup_done") else "no"),
        line("Computer test (seconds per 1,000 words)",
             ", ".join(f"{k}: {v:.0f}" for k, v in estimates.items()) or "none"),
        line("Measured speed on real meetings (seconds per 1,000 words)",
             ", ".join(f"{k}: {v:.0f}" for k, v in speeds.items()) or "none yet"),
        line("In-camera setting", f"{settings.get('in_camera', 'Brief')}, separate document: "
                                  f"{'yes' if settings.get('in_camera_separate') else 'no'}"),
        "",
        "Last errors:",
        *(last_errors() or ["(none)"]),
        "",
        "Recent app log (events only):",
        *(recent_lines() or ["(empty)"]),
    ]
    return "\n".join(out) + "\n"
