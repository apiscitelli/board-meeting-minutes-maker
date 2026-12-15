# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tidy transcripts from transcription apps into plain 'Name: text' lines.

Otter.ai (and several similar apps) export transcripts like this:

    Maria Lopez  0:03
    Okay, I think we can get started.

    Speaker 2  1:15
    Thanks, Maria.

The rest of the program expects one speaker turn per line, as 'Name: text',
so these are converted. Caption files from Zoom, Teams and Google Meet (WebVTT,
.vtt, or SubRip, .srt) are converted too: their timing lines are removed and
consecutive captions by the same person are joined into one turn.
Transcripts already in 'Name: text' form are unchanged.
"""

from __future__ import annotations

import re

_TIME = r"\(?\[?(?:\d{1,2}:)?\d{1,2}:\d{2}\]?\)?"
# A line with just a speaker name and a timestamp, in either order.
_HEADER = re.compile(
    rf"^\s*(?:(?P<name>[A-Za-z][\w.'’\- ]{{0,60}}?)\s+{_TIME}|{_TIME}\s+(?P<name2>[A-Za-z][\w.'’\- ]{{0,60}}?))\s*$"
)
_ONLY_TIME = re.compile(rf"^\s*{_TIME}\s*$")


# "00:01:02.500 --> 00:01:05.000", and the short form in Teams Word transcripts, "0:1:2.5 --> 0:1:5.0".
_CUE_TIME = re.compile(r"^\s*(?:\d{1,2}:)?\d{1,2}:\d{1,2}[.,]\d{1,3}\s*-->\s*(?:\d{1,2}:)?\d{1,2}:\d{1,2}[.,]\d{1,3}")
# A speaker name alone on a line (Teams Word transcripts put it under the timing line).
_NAME_LINE = re.compile(r"^\s*[A-Z][\w.'\u2019\-]*(?:\s+[A-Z][\w.'\u2019\-]*){0,4}\s*(?:\([^)]{1,40}\))?\s*$")
_VOICE = re.compile(r"<v(?:\.[^ >]*)?\s+([^>]+)>(.*?)(?:</v>|$)", re.S)
_TAG = re.compile(r"</?[^>]+>")
_SPEAKER = re.compile(r"^\s*([^:\n]{1,80}?)\s*:\s+(.*)$")


def is_caption_file(text: str) -> bool:
    head = text.lstrip("\ufeff").lstrip()
    if head.startswith("WEBVTT"):
        return True
    return sum(1 for line in text.splitlines()[:200] if _CUE_TIME.match(line)) >= 3


def captions_to_turns(text: str) -> str:
    """Turn a WebVTT/SRT caption file into 'Name: text' lines, one per speaker turn."""
    turns: list[list[str]] = []  # [speaker, text]
    block: list[str] = []

    def flush_block():
        if not block:
            return
        timing = next((i for i, line in enumerate(block) if _CUE_TIME.match(line)), None)
        if timing is None:  # header, NOTE or STYLE block
            block.clear()
            return
        body = [line.strip() for line in block[timing + 1:] if line.strip()]
        block.clear()
        named = ""
        if len(body) >= 2 and _NAME_LINE.match(body[0]) and not _SPEAKER.match(body[0]):
            named, body = body[0], body[1:]  # Teams Word transcript: the name on its own line
        caption = " ".join(body)
        if not caption:
            return
        voice = _VOICE.search(caption)
        if voice:
            speaker, said = voice.group(1).strip(), voice.group(2)
        else:
            caption = _TAG.sub("", caption)
            match = _SPEAKER.match(caption)
            speaker, said = (match.group(1).strip(), match.group(2)) if match else ("", caption)
            if named:
                speaker, said = named, caption
        said = re.sub(r"\s+", " ", _TAG.sub("", said)).strip()
        if not said:
            return
        if not speaker and turns:
            speaker = turns[-1][0]  # a caption without a name continues the previous speaker
        if turns and turns[-1][0] == speaker:
            turns[-1][1] += " " + said
        else:
            turns.append([speaker, said])

    for line in text.lstrip("\ufeff").splitlines():
        if _CUE_TIME.match(line) and any(_CUE_TIME.match(b) for b in block):
            flush_block()  # no blank line between cues (Word documents lose them)
        if line.strip():
            block.append(line)
        else:
            flush_block()
    flush_block()
    return "\n".join(f"{speaker}: {said}" if speaker else said for speaker, said in turns)


def normalize_transcript(text: str) -> str:
    if is_caption_file(text):
        return captions_to_turns(text)
    lines = text.split("\n")
    headers = [i for i, line in enumerate(lines) if _is_header(line)]
    # Only treat the file as header-style if this pattern clearly repeats.
    if len(headers) < 3:
        return text

    out: list[str] = []
    speaker: str | None = None
    buffer: list[str] = []

    def flush():
        if buffer:
            spoken = " ".join(buffer).strip()
            out.append(f"{speaker}: {spoken}" if speaker else spoken)
            buffer.clear()

    header_set = set(headers)
    for i, line in enumerate(lines):
        if i in header_set:
            flush()
            match = _HEADER.match(line)
            speaker = (match.group("name") or match.group("name2")).strip()
            continue
        stripped = line.strip()
        if not stripped or _ONLY_TIME.match(stripped):
            continue
        if speaker is None and not out and not buffer:
            out.append(stripped)  # title lines before the first speaker
            continue
        buffer.append(stripped)
    flush()
    return "\n".join(out)


def _is_header(line: str) -> bool:
    match = _HEADER.match(line)
    if not match:
        return False
    name = (match.group("name") or match.group("name2") or "").strip()
    words = name.split()
    # Speaker names are short and capitalised ("Maria Lopez", "Speaker 2", "Unknown Speaker").
    return 1 <= len(words) <= 4 and all(w[0].isupper() or w[0].isdigit() for w in words)
