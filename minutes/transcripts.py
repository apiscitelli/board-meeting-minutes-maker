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

from .marks import LOST, MARKS, is_mark, tidy_marks
from .names import clean_name

_TIME = r"\(?\[?(?:\d{1,2}:)?\d{1,2}:\d{2}(?:\s*[AaPp]\.?[Mm]\.?)?\]?\)?:?"
_HEADER_NAME = r"\[?[^\W\d_][\w.,'\u2019()/|&@#\- ]{0,60}?\]?"
# A line with just a speaker name and a timestamp, in either order.
_HEADER = re.compile(
    rf"^\s*(?:(?P<name>{_HEADER_NAME})\s+{_TIME}|{_TIME}\s+(?P<name2>{_HEADER_NAME}))\s*$"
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
    # When captions give names as "Name: words", a short first line isn't a name: "Okay" / "I move we hire Apex".
    each = text.splitlines()
    has_colons = sum(bool(_CUE_TIME.match(a) and _SPEAKER.match(b)) for a, b in zip(each, each[1:])) >= 3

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
        if len(body) >= 2 and not has_colons and _NAME_LINE.match(body[0]) and not _SPEAKER.match(body[0]):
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
        if not speaker and turns:  # a caption without a name continues the previous speaker
            speaker = next((name for name, _ in reversed(turns) if name is not None), "")
        if turns and turns[-1][0] == speaker:
            turns[-1][1] += " " + said
        else:
            turns.append([speaker, said])

    def beside_tags(match: re.Match) -> str:  # a mark typed beside a caption's tags gets a line of its own
        alone = text[:match.start()].rstrip(" \t").endswith("</v>") or text[match.end():].lstrip(" \t").startswith("<v")
        return f"\n{match[0]}\n" if alone else match[0]

    lines = MARKS.sub(beside_tags, text).lstrip("\ufeff").splitlines()
    for i, line in enumerate(lines):
        timing = next((b for b in block if _CUE_TIME.match(b)), None)
        voices = re.findall(r"<v[ .][^>]*>.*?(?=<v[ .]|$)", line)
        if timing and len(voices) > 1:  # two people can speak in one caption
            for voice in voices:
                block.append(voice)
                flush_block()
                block.append(timing)
            continue
        if timing and line.lstrip().startswith(("<v ", "<v.")) and any("<v" in b for b in block):
            flush_block()
            block.append(timing)
        if is_mark(line):
            # It can be typed anywhere: between captions, or between the lines of one. The rest of that one still counts.
            follows = lines[i + 1] if i + 1 < len(lines) else ""
            is_next = _CUE_TIME.match(follows) or (follows.strip().isdigit() and i + 2 < len(lines)
                                                   and _CUE_TIME.match(lines[i + 2]))
            if timing:
                flush_block()
            turns.append([None, line.strip()])
            if timing and follows.strip() and not is_next:
                block.append(timing)
            continue
        if _CUE_TIME.match(line) and any(_CUE_TIME.match(b) for b in block):
            flush_block()  # no blank line between cues (Word documents lose them)
        if line.strip():
            block.append(line)
        else:
            flush_block()
    flush_block()
    return "\n".join(f"{speaker}: {said}" if speaker else said for speaker, said in turns)


# Recording timestamps: "00:01:02", "1:02.500", "[00:00:01.000 --> 00:00:04.000]", "(0:15)".
_STAMP = r"\d{1,2}(?::\d{2}){1,2}(?:[.,]\d{1,3})?"
_STAMP_RANGE = rf"{_STAMP}(?:\s*(?:-->|–|-)\s*{_STAMP})?"
# A bare "7:30" could be a time said aloud ("7:30, so let's start"), so without brackets a
# timestamp must look like a recording position: seconds, a fraction, or a range.
_BARE_STAMP = (rf"\d{{1,2}}:\d{{2}}:\d{{2}}(?:[.,]\d{{1,3}})?(?:\s*(?:-->|–|-)\s*{_STAMP})?"
               rf"|\d{{1,2}}:\d{{2}}[.,]\d{{1,3}}(?:\s*(?:-->|–|-)\s*{_STAMP})?"
               rf"|\d{{1,2}}:\d{{2}}\s*-->\s*{_STAMP}")
_ANY_STAMP = rf"(?:\[\s*{_STAMP_RANGE}\s*\]|\(\s*{_STAMP_RANGE}\s*\)|{_BARE_STAMP})"
_STAMP_ONLY_LINE = re.compile(rf"^\s*{_ANY_STAMP}\s*$")
_LEADING_STAMP = re.compile(rf"^(\s*)(?:{_ANY_STAMP})(?:\s*[-–:|]\s*|\s+)(?=\S)")


def strip_timestamps(text: str) -> str:
    """Remove recording timestamps, so they can never be read as meeting times.

    Only timestamp-only lines and timestamps at the start of a line go; a time inside a
    sentence ("we're going in camera at 8:15") stays. Lines without a timestamp are
    left exactly as they are."""
    out: list[str] = []
    for line in text.split("\n"):
        if _STAMP_ONLY_LINE.match(line):
            continue
        out.append(_LEADING_STAMP.sub(r"\1", line, count=1))
    return "\n".join(out)


# "Helen Park [00:00:10]: Welcome."
_NAME_THEN_STAMP = re.compile(rf"^\s*([^\W\d_][^:\n]{{0,60}}?)\s*(?:\[\s*{_STAMP}\s*\]|\(\s*{_STAMP}\s*\))\s*:[ \t]+(?=\S)", re.M)
_STAMP_CELL = re.compile(rf"^\s*(?:{_ANY_STAMP}|{_TIME})\s*$")


def _table_to_lines(text: str) -> str:
    """A table in Word with a column for the speaker: "Helen Park | I move that..." or "0:03 | Helen Park | ..."."""
    lines = text.split("\n")
    rows = [line.split(" | ") for line in lines]
    for row in rows:
        while len(row) > 2 and (_STAMP_CELL.match(row[0]) or re.fullmatch(r"\d{1,4}\.?", row[0])):
            row.pop(0)
        row[0] = re.sub(r"\s*:$", "", row[0]) if len(row) > 1 else row[0]

    def is_row(row: list[str]) -> bool:
        return (len(row) > 1 and len(row[0]) <= 60 and len(row[0].split()) <= 5 and row[0][:1].isalpha()
                and (row[0][-1] not in ".!?:" or bool(re.search(r"(?:^|\s)(?:Jr|Sr|[A-Z])\.$", row[0]))))
    count = sum(map(is_row, rows))
    if count < 3 or count < sum(bool(line.strip()) for line in lines) * 0.6:
        return text
    out = []
    for line, row in zip(lines, rows):
        if not is_row(row):
            out.append(line)
        elif row[0].lower() not in ("speaker", "name", "who", "participant"):
            out += [mark[0] for mark in MARKS.finditer(row[0])]  # typed beside the name
            row[0] = MARKS.sub("", row[0]).strip()
            said = " ".join(cell for cell in row[1:] if not _STAMP_CELL.match(cell))
            out.append(re.sub(r"\s*\([^)]*\)$", "", row[0]) + ": " + said)
    return "\n".join(out)


def normalize_transcript(text: str) -> str:
    text = tidy_marks(text)
    lines = _without_layout(text)
    # A mark that got lost on the way would let private words through, so it must at least be pointed out.
    return lines + "\n" + LOST if len(MARKS.findall(lines)) < len(MARKS.findall(text)) else lines


def _find_headers(lines: list[str]) -> dict[int, str]:
    """Which lines are headers, and whose. The times in a recording only go up, so a line such as "Dinner 7:15" in the
    middle of someone's words stands out, unless that name is a header elsewhere too."""
    found = []
    for i, line in enumerate(lines):
        name = _header_name(line)
        if name:
            seconds = 0
            for part in re.search(r"\d{1,2}(?::\d{2}){1,2}", line)[0].split(":"):
                seconds = seconds * 60 + int(part)
            found.append((i, name, seconds))
    # The longest run of times that never go down
    ends: list[int] = []
    before: list[int | None] = []
    for n, (_, _, time) in enumerate(found):
        at = next((k for k, each in enumerate(ends) if found[each][2] > time), len(ends))
        before.append(ends[at - 1] if at else None)
        ends[at:at + 1] = [n]
    in_order, n = [], ends[-1] if ends else None
    while n is not None:
        in_order.append(n)
        n = before[n]
    names = {found[n][1] for n in in_order}
    steady = len(in_order) >= len(found) * 0.6
    # Two recordings in one file: the times start again. A full name below an empty line is still a header.
    return {i: name for i, name, _ in found if not steady or name in names or (
        re.fullmatch(r"[A-Z]\S*(?: [A-Z]\S*)+", name) and (i == 0 or not lines[i - 1].strip()))}


def _without_layout(text: str) -> str:
    if is_caption_file(text):
        return captions_to_turns(text)
    lines = text.split("\n")
    headers = [i for i, line in enumerate(lines) if _is_header(line)]
    # Only treat the file as header-style if this pattern clearly repeats.
    if len(headers) < 3 or len(headers) < sum(bool(line.strip()) for line in lines) / 20:
        return strip_timestamps(_table_to_lines(_NAME_THEN_STAMP.sub(r"\1: ", text)))

    out: list[str] = []
    speaker: str | None = None
    buffer: list[str] = []

    def flush():
        if buffer:
            spoken = " ".join(buffer).strip()
            out.append(f"{speaker}: {spoken}" if speaker else spoken)
            buffer.clear()

    named = _find_headers(lines)
    for i, line in enumerate(lines):
        if i in named:
            flush()
            speaker = named[i]
            continue
        if is_mark(line):
            flush()
            out.append(line.strip())
            continue
        stripped = line.strip()
        if not stripped or _ONLY_TIME.match(stripped):
            continue
        if speaker is None and not out and not buffer:
            out.append(stripped)  # title lines before the first speaker
            continue
        buffer.append(stripped)
    flush()
    return strip_timestamps("\n".join(out))


# "An Nguyen" and "A. Patel" are names; "meet at" isn't.
_NOT_IN_NAMES = set("at by until till to from for is it it's its was the around about before after or we i a an on in "
                    "time now back start started end ends ended adjourned".split())
_NOT_A_NAME = re.compile(r"^(?:(?:time|now|until|till|by|from|about|around|started?|starts|ends?|ended|adjourned|resumed|"
                         r"recess|break|lunch|dinner|doors?|call(?:ed)? to order)|(?:jan|feb|mar|apr|may|june?|july?|aug|"
                         r"sept?|oct|nov|dec)[a-z]*\.? \d.*)$", re.I)


def _header_name(line: str) -> str:
    """The speaker's name in a line with only a name and a recording time, or ""."""
    match = _HEADER.match(line)
    if not match:
        return ""
    name = re.sub(r"^\[|\]$", "", match.group("name") or match.group("name2") or "")
    name = re.sub(r"\s*[,|].*$", "", re.sub(r"\s*\([^)]*\)?\s*$", "", name)).strip()
    words = name.split()
    # "Let's meet at 7:30" ends in a time too.
    # "Jim and Barb Olsen"
    is_pair = "and" not in words or (words[0] != "and" and all(w == "and" or w[0].isupper() for w in words))
    is_name = is_pair and 1 <= len(words) <= 7 and not _NOT_A_NAME.match(name) and not any(w.rstrip(",.") in _NOT_IN_NAMES for w in words)
    return name if is_name else ""


def _is_header(line: str) -> bool:
    return bool(_header_name(line))


# ------------------------------------------------------------ transcripts without names
# A line that starts like a speaker label: "Maria Lopez: ...", "BRD - Luis Moreno Treasurer: ...".
# An optional timestamp ("[00:01]", "00:00:01 -") or Markdown/list mark ("**", "- ", "> ") may come first.
_LABEL_START = re.compile(r"^\s*(?:[>*\-•]+\s*)?(?:[\[(]?(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d+)?[\])]?\s*[-–]?\s*)?"
                          r"(?:\*\*)?([^:\n]{1,60}?)\s*(?:\*\*)?\s*:\s*(?:\*\*)?\s+\S")
# "Speaker 2", "Unknown Speaker", "SPEAKER_00", "Speaker A".
_GENERIC_LABEL = re.compile(r"^(?:unknown\s+)?speaker(?:[\s_]*(?:\d+|[A-Z]))?$|^unknown$", re.I)
# Lower-case words that are part of many names ("Jan van der Berg", "Ana de la Cruz").
_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "la", "le", "da", "di", "du", "dos", "das",
              "bin", "bint", "al", "el", "ter", "ten", "y", "e"}


_LAST_FIRST = re.compile(r"^[A-Z][\w'’\-]+(?: [A-Z][\w'’\-]+)?, [A-Z][\w'’\-]+(?: [A-Z][\w'’\-]+)?$")


def _label_shape(label: str) -> str:
    """'name', 'speaker' (a generic 'Speaker 2' label) or '' (not a speaker label at all).

    A speaker label is short and starts with a capital letter. It has no ? ! ; or quote, no comma
    (except "Lopez, Maria"), and at most one word in lower case ("Dkim's iPad"), so "Okay everyone,
    it's 7" (from "it's 7:30") and "We start at 7" are never labels. Digits are allowed: some
    meeting apps add ID tags ("FT Ola Berg L101"). Phrases like "The motion reads" or "Next item"
    pass this test, but they are rarely the start of most lines, which a labelled transcript needs
    (see label_kind)."""
    label = label.strip()
    if _GENERIC_LABEL.match(label):
        return "speaker"
    bare = re.sub(r"\s*[(\[][^)\]]{0,40}[)\]]", "", label).strip()  # "Lopez, Maria (External)"
    words = bare.split()
    if (not bare or not bare[0].isupper() or len(words) > 6 or re.search(r"[?!;\"“”]", bare)
            or ("," in bare and not _LAST_FIRST.match(bare))
            or sum(1 for w in words if w[0].islower() and w.lower() not in _PARTICLES) > 1):
        return ""
    return "name" if clean_name(label) else ""


def label_kind(text: str) -> str:
    """How a transcript (after normalize_transcript) says who is speaking.

    'named'    lines start with speaker labels, and real names are used as labels (Teams, Zoom,
               Otter; even with only one or two speakers);
    'speakers' lines start with labels, but they are only 'Speaker 1', 'Speaker 2'...;
    'none'     no speaker labels (Vibe's default .txt, a phone app's text): an unlabelled transcript.

    'named' needs at least 2 different names each used as a label at least twice (the spec's rule),
    or 1 such name with labels on at least a fifth of the non-empty lines (a one-person Teams file).
    'speakers' also needs labels on at least a fifth of the lines. In the made-up test meetings,
    labelled transcripts have 90-100% labelled lines; the unlabelled variants and real Vibe output
    have none."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return "none"
    names: dict[str, int] = {}
    labelled = 0
    for line in lines:
        match = _LABEL_START.match(line)
        shape = _label_shape(match.group(1)) if match else ""
        if not shape:
            continue
        labelled += 1
        if shape == "name":
            label = match.group(1).strip()
            names[label] = names.get(label, 0) + 1
    repeated = [label for label, n in names.items() if n >= 2]
    if len(repeated) >= 2:
        return "named"  # two or more people, each labelled at least twice: the spec's rule
    # One repeated name, or only "Speaker N" labels: also ask that labels start a fair share of the
    # lines, so a stray "Note: ..." or "Okay: ..." in plain text doesn't make a labelled transcript.
    # (A turn can run over several paragraphs, so this is a fifth, not a half.)
    if labelled < 2 or labelled < len(lines) / 5:
        return "none"
    return "named" if repeated else "speakers"


def is_unlabelled(text: str) -> bool:
    """True for a transcript with no speaker labels at all (see label_kind).

    A transcript labelled only 'Speaker 1', 'Speaker 2'... is not unlabelled: who said what is known,
    only the names are missing."""
    return label_kind(text) == "none"


# Words ending in a full stop that don't end a sentence.
_ABBREVIATION = re.compile(r"\b(?:Mr|Mrs|Ms|Mx|Dr|Prof|Rev|Hon|Fr|Sr|Jr|St|Mt|Ave|Rd|No|vs|etc|e\.g|i\.e|approx|"
                           r"Inc|Ltd|Co|Corp|U\.S|U\.K)\.$", re.I)
_DASH_START = re.compile(r"^[-–—]\s*")


def join_pieces(text: str) -> str:
    """Join an unlabelled transcript's pieces into one sentence per line.

    Vibe's default .txt is short pieces (5-10 words), one per paragraph, often cut mid-sentence;
    other files are long paragraphs of many sentences. The in-camera finder and the mover and
    seconder search work line by line, so both are turned into one sentence per line:
    - blank lines are dropped and pieces are joined into running text;
    - a new line starts after . ? or ! when the next word starts with a capital letter (so a piece
      that starts lowercase always continues the sentence before it);
    - a piece starting with "- " (whisper's sign of a change of speaker; also "-x" or an en dash)
      always starts a new line, even after an unfinished sentence, and the dash is removed.
    Only for unlabelled transcripts: labelled ones are never passed here."""
    sentences: list[str] = []
    current = ""
    for raw in text.splitlines():
        piece = raw.strip()
        if not piece:
            continue
        if _DASH_START.match(piece):
            # A change of speaker starts a new line, even mid-sentence: what follows is someone else.
            if current:
                sentences.append(current)
            current = _DASH_START.sub("", piece)
        else:
            current = f"{current} {piece}".strip()
        # Split off every finished sentence; keep the unfinished tail for the next piece.
        while True:
            match = next((m for m in re.finditer(r"[.?!]['\"’”)]?\s+(?=[A-Z\"'“‘(])", current)
                          if not _ABBREVIATION.search(current[:m.start() + 1])), None)
            if not match:
                break
            sentences.append(current[:match.end()].strip())
            current = current[match.end():]
    if current.strip():
        sentences.append(current.strip())
    return "\n".join(sentences)


def looks_like_label(text: str) -> bool:
    """Could these words before a colon be a speaker label ('Maria Lopez', 'Speaker 2')?"""
    return bool(_label_shape(text))
