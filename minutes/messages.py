# SPDX-License-Identifier: AGPL-3.0-or-later
"""Error messages in plain language, each with a next step."""

from __future__ import annotations

import errno

SUPPORT = ("If it keeps happening, click About, then 'Create support report', and send the report with a "
           "GitHub issue or by email. It contains no meeting content.")

# Shown when minutes are ready, in the app and on the command line (the same advice is on the website).
CHECKING_NOTE = ("Please check attendance, motions, votes and names before circulating. "
                 "Every [to be confirmed] is a question for the chair. "
                 "[name?] means the transcript didn't say who it was. "
                 "The minutes are a draft until the board approves them.")

_NO_SPACE = (errno.ENOSPC, getattr(errno, "EDQUOT", -1))


def _disk_full(exc: BaseException) -> bool:
    return isinstance(exc, OSError) and (exc.errno in _NO_SPACE or getattr(exc, "winerror", None) in (39, 112))


def making_minutes(exc: BaseException, output: str = "") -> str:
    """What to tell the user when making the minutes failed."""
    from .llm_client import EngineError
    from .readers import ReadError

    if isinstance(exc, ReadError):
        return (f"{exc}\n\nCheck that the file opens on this computer. If it does, save it as a Word (.docx) "
                "or text (.txt) file and choose it again.")
    if isinstance(exc, PermissionError):
        return (f"The minutes could not be saved to:\n{output}\n\nIf that file is open in Word, close it and "
                "click 'Generate minutes' again. Otherwise choose another folder under 'Save minutes as'.")
    if _disk_full(exc):
        return ("There isn't enough free disk space to save the minutes. Free up some space (for example, empty "
                "the Recycle Bin) and click 'Generate minutes' again.")
    if isinstance(exc, EngineError):
        return (f"{exc}\n\nWhat to try: click 'Generate minutes' again. If it happens again, restart the computer "
                f"and click Setup to test it again.\n\n{SUPPORT}")
    if isinstance(exc, MemoryError):
        return ("The computer ran out of memory. Close other programs (especially web browsers) and click "
                f"'Generate minutes' again.\n\n{SUPPORT}")
    if isinstance(exc, OSError):
        return f"A file could not be read or saved ({exc.strerror or type(exc).__name__}).\n\n{SUPPORT}"
    return ("Something unexpected went wrong while making the minutes. Click 'Generate minutes' to try "
            f"again.\n\n{SUPPORT}")


def model_download(exc: BaseException) -> str:
    """What to tell the user when getting the AI model failed."""
    if _disk_full(exc):
        return ("There isn't enough free disk space for the AI model (it needs about 3 GB). Free up some space "
                "and try again.")
    text = str(exc)
    if "checksum" in text or "size is different" in text:
        return f"{text}\n\nClick the download button again to get a fresh copy."
    if isinstance(exc, OSError) or "stopped early" in text:
        return (f"The download could not finish ({text}).\n\nCheck the internet connection and click the "
                "download button again. It continues where it stopped.")
    return f"{text}\n\n{SUPPORT}"


def engine_test(exc: BaseException) -> str:
    """What to tell the user when the computer test failed."""
    return (f"{exc}\n\nWhat to try: restart the computer and run the test again. Make sure Windows is up to "
            f"date.\n\n{SUPPORT}")
