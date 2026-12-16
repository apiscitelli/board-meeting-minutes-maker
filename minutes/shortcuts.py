# SPDX-License-Identifier: AGPL-3.0-or-later
"""A desktop shortcut and "Pin to Start", offered at the end of first-time setup.

Desktop shortcut: a .lnk file on the user's desktop. When the app is installed from the Store it
starts the app through Windows' app list (shell:AppsFolder), so it keeps working after Store
updates; when run from the unzipped program folder it points at the program itself.

Pin to Start: Windows' StartScreenManager, which shows its own "Pin to Start?" question. It only
works for the Store-installed app on Windows versions that support it; otherwise the option is
hidden. Apps cannot pin themselves to the taskbar (Windows does not allow it).

Nothing here is ever done without the user ticking the box.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import paths

APP_NAME = "Board Meeting Minutes Maker"
APP_ID = "App"  # <Application Id> in packaging/AppxManifest.xml


def _on_windows() -> bool:
    return sys.platform.startswith("win")


def desktop_folder() -> Path | None:
    """The user's real desktop folder (it may be inside OneDrive), or None."""
    if not _on_windows():
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                        ("d", ctypes.c_ubyte * 8)]

        # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
        desktop = GUID(0xB4BFCC3A, 0xDB2C, 0x424C, (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(desktop), 0, None, ctypes.byref(found)) != 0:
            return None
        try:
            return Path(found.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(found)
    except (AttributeError, OSError):
        return None


def shortcut_path() -> Path | None:
    folder = desktop_folder()
    return folder / f"{APP_NAME}.lnk" if folder else None


def can_make_shortcut() -> bool:
    """Only for the installed or unzipped Windows program (not when run from source)."""
    return _on_windows() and (bool(paths.package_family_name()) or getattr(sys, "frozen", False)) \
        and shortcut_path() is not None


def has_shortcut() -> bool:
    path = shortcut_path()
    return bool(path and path.exists())


def shortcut_target() -> tuple[str, str]:
    """(program, arguments) the shortcut starts."""
    family = paths.package_family_name()
    if family:
        windows = os.environ.get("SystemRoot", r"C:\Windows")
        return str(Path(windows) / "explorer.exe"), f"shell:AppsFolder\\{family}!{APP_ID}"
    return sys.executable, ""


def _icon_file() -> str:
    """A copy of the icon in the app's data folder: the installed program's own folder changes name
    with every Store update, which would break the shortcut's picture."""
    source = paths.program_dir() / "assets" / "icon.ico"
    target = paths.data_dir() / "icon.ico"
    try:
        if source.exists():
            shutil.copy2(source, target)
    except OSError:
        pass
    return str(target if target.exists() else source)


def make_shortcut(folder: Path | None = None) -> Path:
    """Create (or replace) the desktop shortcut. Raises OSError if Windows refused."""
    target = (folder / f"{APP_NAME}.lnk") if folder else shortcut_path()
    if target is None:
        raise OSError("The desktop folder could not be found.")
    program, arguments = shortcut_target()
    # Windows' own shortcut maker (WScript.Shell), driven by PowerShell; the values travel as
    # environment variables so no quoting can go wrong.
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:BMM_LNK); "
              "$s.TargetPath = $env:BMM_TARGET; $s.Arguments = $env:BMM_ARGS; "
              "$s.IconLocation = $env:BMM_ICON; $s.Description = $env:BMM_DESC; $s.Save()")
    env = dict(os.environ, BMM_LNK=str(target), BMM_TARGET=program, BMM_ARGS=arguments,
               BMM_ICON=_icon_file() + ",0", BMM_DESC="Meeting minutes, made privately on your own computer")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            env=env, capture_output=True, timeout=60,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not target.exists():
        raise OSError("Windows did not create the shortcut.")
    return target


# ----------------------------------------------------------------------------- Pin to Start
def _app_list_entry():
    from winrt.windows.applicationmodel import Package
    entries = Package.current.get_app_list_entries()
    return entries[0] if entries and len(entries) else None


def _start_screen():
    from winrt.windows.ui.startscreen import StartScreenManager
    return StartScreenManager.get_default()


def can_pin_to_start() -> bool:
    """True when the Store-installed app runs on a Windows version that lets apps ask to be pinned."""
    if not (_on_windows() and paths.package_family_name()):
        return False
    try:
        entry = _app_list_entry()
        return bool(entry) and _start_screen().supports_app_list_entry(entry)
    except Exception:  # no Windows Runtime support, or not allowed: just don't offer it
        return False


def is_pinned() -> bool:
    try:
        import asyncio
        entry = _app_list_entry()

        async def check():
            return await _start_screen().contains_app_list_entry_async(entry)
        return bool(entry) and bool(asyncio.run(check()))
    except Exception:
        return False


def pin_to_start() -> bool:
    """Ask Windows to pin the app to Start. Windows shows its own question; returns True if pinned.
    Raises OSError if Windows could not be asked."""
    try:
        import asyncio
        entry = _app_list_entry()

        async def ask():
            return await _start_screen().request_add_app_list_entry_async(entry)
        return bool(asyncio.run(ask()))
    except Exception as exc:
        raise OSError("Windows could not pin the app to Start.") from exc
