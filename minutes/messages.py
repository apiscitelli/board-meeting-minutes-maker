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

# Added to the "Minutes ready" message when an in-camera session was found (spec section 8).
IN_CAMERA_WARNING = ("This meeting had an in-camera (confidential) part. Your transcript and recording hold that "
                     "discussion word for word: keep them private and don't send them out with the open minutes.")

# The "Have a recording?" window (spec section 1). A test checks the links and the
# "only a suggestion" line are here. Each paragraph is a list of (text, style) pieces:
# style is "" for plain text, "bold", or a web address to show as a link.
VIBE_DOWNLOAD_URL = "https://thewh1teagle.github.io/vibe/"
VIBE_GITHUB_URL = "https://github.com/thewh1teagle/vibe"
RECORDING_HELP_TITLE = "Have a recording, not a transcript?"
RECORDING_HELP = [
    [("This app makes minutes from a transcript. To turn a recording into a transcript privately, on your own "
      "computer, you can use a free transcription app. One we suggest is ", ""), ("Vibe", "bold"),
     (" (free, open source, works offline).", "")],
    [("\u2022 Download Vibe: ", ""), (VIBE_DOWNLOAD_URL, VIBE_DOWNLOAD_URL),
     (" (this address may change; if it doesn't work, use the GitHub page below)", "")],
    [("\u2022 Vibe on GitHub: ", ""), (VIBE_GITHUB_URL, VIBE_GITHUB_URL)],
    [("For privacy, in Vibe: ", ""), ("turn off \"Anonymous analytics\"", "bold"), (", ", ""),
     ("leave \"Claude API key\" blank and never use a summary feature", "bold"),
     (" (it sends the transcript to an online AI), and turn off ", ""), ("\"Save projects\"", "bold"),
     (". Save the transcript as ", ""), ("plain text (.txt) with timestamps off", "bold"),
     (", then load it here.", "")],
    [("Vibe is only a suggestion. It is made by someone else, and we can't control its updates. Any "
      "transcription app that runs on your computer will work.", "")],
]


def recording_help_text() -> str:
    """The window's text as plain text (for tests and for copying)."""
    return "\n\n".join("".join(text for text, _ in paragraph) for paragraph in RECORDING_HELP)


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


OLLAMA_UNTESTED = ("Only the built-in model, Qwen3 4B, has been tested with this app. Other models may miss or "
                   "invent more. Check the minutes with extra care.")
OLLAMA_NONE_FOUND = ("No models from Ollama were found on this computer. If you moved Ollama's models to another "
                     "folder, choose that folder below.")


def ollama_model(exc: BaseException, name: str, still_using: str = "") -> str:
    """What to tell the user when a model from Ollama can't be used. still_using: the model that stays in use."""
    from .engine import ThinkingModel

    if isinstance(exc, ThinkingModel):
        text = (f"{name} always writes out its thinking first, which is slow and could end up in your minutes, "
                "so the app can't use it.")
    else:
        text = f"{name} doesn't work with this app."
    if still_using:
        return f"{text} Nothing was changed: the app is still using {still_using}."
    return f"{text} Choose another, or download the built-in model."


def ollama_too_big(size: int) -> str:
    return (f"This model is {size / 1e9:.1f} GB and is probably too big for this computer's memory. It may be very "
            "slow, or not work at all.\n\nTry it anyway?")


def ollama_gone(name: str) -> str:
    return (f"The model you chose from Ollama ({name}) is no longer where it was. It may have been removed or "
            "updated in Ollama.")


def engine_test(exc: BaseException) -> str:
    """What to tell the user when the computer test failed."""
    return (f"{exc}\n\nWhat to try: restart the computer and run the test again. Make sure Windows is up to "
            f"date.\n\n{SUPPORT}")
