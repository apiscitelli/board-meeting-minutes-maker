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


def package_family_name() -> str:
    """The Microsoft Store package's family name when installed from the Store (MSIX), else ""."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        import ctypes
        length = ctypes.c_uint32(0)
        kernel32 = ctypes.windll.kernel32
        if kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), None) != 122:  # ERROR_INSUFFICIENT_BUFFER
            return ""  # APPMODEL_ERROR_NO_PACKAGE: not installed as a package
        buffer = ctypes.create_unicode_buffer(length.value)
        if kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), buffer) != 0:
            return ""
        return buffer.value
    except (AttributeError, OSError):
        return ""


def data_dir() -> Path:
    override = os.environ.get("MEETING_MINUTES_DATA")
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    family = package_family_name()
    if override:
        base = Path(override)
    elif family:
        # Installed from the Store: use the package's own storage by its real path (where Windows would
        # redirect %LOCALAPPDATA% anyway), so "Open logs and models folder" opens a folder Explorer can
        # see. Windows deletes it when the app is uninstalled.
        base = local / "Packages" / family / "LocalCache" / "Local" / FOLDER_NAME
    elif sys.platform.startswith("win"):
        base = local / FOLDER_NAME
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
