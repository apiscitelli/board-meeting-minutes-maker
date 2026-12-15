# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the app keeps its own files: settings, logs and the AI model.

On Windows this is %LOCALAPPDATA%\\MeetingMinutes. When the app is installed from
the Microsoft Store, Windows redirects that folder into the app's private storage
and deletes it on uninstall, which is what we want. The install folder itself is
read-only, so nothing is ever written next to the program.

Elsewhere (only used while developing) it is ~/.local/share/MeetingMinutes.
Set MEETING_MINUTES_DATA to use another folder (the tests do this).
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

FOLDER_NAME = "MeetingMinutes"


def data_dir() -> Path:
    override = os.environ.get("MEETING_MINUTES_DATA")
    if override:
        base = Path(override)
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / FOLDER_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / FOLDER_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def settings_file() -> Path:
    path = data_dir() / "settings.json"
    _move_old_settings(path)
    return path


def models_dir() -> Path:
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def program_dir() -> Path:
    """The folder the program runs from (read-only once installed)."""
    if getattr(sys, "frozen", False):  # packaged with PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def default_minutes_folder() -> Path:
    """Documents\\Meeting Minutes, where minutes are saved unless the user picks another folder."""
    return Path.home() / "Documents" / "Meeting Minutes"


def _move_old_settings(new_path: Path) -> None:
    """Earlier test versions kept settings in the home folder; move them once."""
    if os.environ.get("MEETING_MINUTES_DATA"):
        return
    old = Path.home() / ".meeting_minutes_settings.json"
    if old.exists() and not new_path.exists():
        try:
            shutil.move(str(old), str(new_path))
        except OSError:
            pass
