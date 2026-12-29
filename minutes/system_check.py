# SPDX-License-Identifier: AGPL-3.0-or-later
"""Computer check for the first-run setup: memory, free disk space and Windows version.

Reads only this computer's own figures; nothing is sent anywhere.
"""

from __future__ import annotations

import os
import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

GB = 1024 ** 3
MIN_MEMORY_GB = 8  # Qwen3 4B needs about 3.5 GB while running, plus Windows and other programs
MODEL_SPACE_GB = 5  # the 2.5 GB model plus room for the download and the minutes


@dataclass
class CheckLine:
    label: str  # "Memory"
    value: str  # "16 GB"
    ok: bool  # False: shown as a warning, but setup can still go on
    advice: str = ""  # plain words for the user when not ok


def total_memory() -> int | None:
    """Installed memory in bytes, or None if it can't be read."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
            return None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError):
        return None


def free_disk(path: Path) -> int | None:
    """Free bytes on the drive that holds this folder (or its nearest existing parent)."""
    path = Path(path)
    while not path.exists() and path.parent != path:
        path = path.parent
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def windows_version() -> tuple[str, bool]:
    """('Windows 11, 64-bit', supported?) on Windows; elsewhere the system's name (supported for testing)."""
    bits = "64-bit" if platform.machine().endswith("64") else "32-bit"
    if not sys.platform.startswith("win"):
        return f"{platform.system()} {platform.release()} ({bits}, for testing only)", True
    version = sys.getwindowsversion()
    name = "Windows 11" if version.major == 10 and version.build >= 22000 else f"Windows {platform.release()}"
    return f"{name}, {bits}", version.major >= 10 and bits == "64-bit"


def check(data_folder: Path, model_installed: bool) -> list[CheckLine]:
    lines = []
    memory = total_memory()
    if memory is None:
        lines.append(CheckLine("Memory", "unknown", True))
    else:
        gb = round(memory / GB)
        # Windows reports a little less than the installed amount (e.g. 7.8 GB for 8 GB).
        ok = memory / GB >= MIN_MEMORY_GB - 0.5
        lines.append(CheckLine("Memory", f"{gb} GB", ok, "" if ok else (
            f"This computer has {gb} GB of memory; the app needs at least {MIN_MEMORY_GB} GB. It will "
            "probably be very slow or fail. You can try anyway: close other programs first.")))

    free = free_disk(data_folder)
    need = 1 if model_installed else MODEL_SPACE_GB
    if free is None:
        lines.append(CheckLine("Free disk space", "unknown", True))
    else:
        ok = free / GB >= need
        lines.append(CheckLine("Free disk space", f"{free / GB:,.0f} GB", ok, "" if ok else (
            f"The app needs about {need} GB free for its AI model. Free up some space "
            "(for example, empty the Recycle Bin), then check again.")))

    name, supported = windows_version()
    lines.append(CheckLine("Windows", name, supported, "" if supported else (
        "The app needs 64-bit Windows 10 or 11.")))
    return lines


def model_too_big(size: int) -> bool:
    """True if a model file of this size probably won't fit in this computer's memory.

    Allows 1 GB for the text being worked on and 3 GB for Windows and other programs."""
    memory = total_memory()
    return memory is not None and size + 4 * GB > memory + GB / 2  # Windows reports a little less than installed


def one_hour_estimate(seconds_per_1000_words: float, words: int = 9000) -> float:
    """Seconds for a typical one-hour meeting (about 9,000 words) at this computer's speed."""
    return seconds_per_1000_words * words / 1000
