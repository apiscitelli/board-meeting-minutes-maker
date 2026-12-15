# SPDX-License-Identifier: AGPL-3.0-or-later
"""Quick check, before any AI runs, that the files look like a transcript and an agenda.

Uses simple rules only (no model), so it takes a moment. It never blocks: the app shows each
concern and lets the user continue anyway, because some real transcripts look unusual
(no speaker names, for example).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Words people say far more often than they write in reports or agendas.
_SPOKEN = {
    "i", "i'm", "i'll", "i've", "i'd", "we'll", "we're", "we've", "you're", "you", "yeah", "yes", "okay",
    "ok", "alright", "um", "uh", "so", "just", "think", "know", "like", "right", "thanks", "thank",
    "guess", "gonna", "oh", "well", "sure", "let's", "it's", "that's", "don't", "can't", "mean",
}
# Lines that start with a speaker's name: "Maria Lopez: ...", "MARIA: ...", "Grace Liu  0:00".
_SPEAKER_LINE = re.compile(r"^\s*[A-Z][\w.'\-]*(?: [A-Z][\w.'\-]*){0,3}\s*(?::|\s{2,}\(?\d{1,2}:\d{2})")
_TIMESTAMP = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
# Agenda lines: "1.", "4.1", "a)", "-", "•", "Item 3".
_LIST_LINE = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.)]?\s|[a-zA-Z][.)]\s|[-•*–]\s|item\s+\d+)", re.I)
# Phrases typical of finished minutes rather than a transcript.
_MINUTES_PHRASES = [
    r"\bminutes of the\b", r"\bmoved by\b", r"\bseconded by\b", r"\bcarried\b", r"\bdefeated\b",
    r"\bcalled to order at\b", r"\badjourned at\b", r"^\s*present\s*:", r"^\s*regrets\s*:",
    r"\baction items?\b", r"\brecording secretary\b", r"\bmotion\s*:", r"\bbe it resolved\b",
]


@dataclass
class TextProfile:
    words: int = 0
    lines: int = 0
    speaker_lines: float = 0.0  # share of lines that start with a speaker's name
    timestamps: int = 0
    spoken: float = 0.0  # share of words that are everyday speech
    list_lines: float = 0.0  # share of lines that look like numbered or bulleted items
    short_lines: float = 0.0  # share of lines under 12 words
    minutes_phrases: int = 0

    @property
    def conversation(self) -> bool:
        """Reads like people talking."""
        # Everyday speech is the strongest sign; "Name:" lines alone are not enough, because minutes
        # have "Present:" and "Moved by:" lines too.
        if self.words < 150:
            return False
        named = self.speaker_lines >= 0.2 or self.timestamps >= 10
        return self.spoken >= 0.06 or (named and self.spoken >= 0.03)

    @property
    def list_like(self) -> bool:
        """Reads like a list of topics (an agenda)."""
        return self.list_lines >= 0.3 and self.short_lines >= 0.6 and self.spoken < 0.06

    @property
    def minutes_like(self) -> bool:
        """Reads like finished minutes."""
        return self.minutes_phrases >= 6 and self.spoken < 0.03


def profile(text: str) -> TextProfile:
    lines = [line for line in text.split("\n") if line.strip()]
    tokens = re.findall(r"[a-z][a-z']*", text.lower())
    p = TextProfile(words=len(tokens), lines=len(lines))
    if not lines or not tokens:
        return p
    p.speaker_lines = sum(1 for line in lines if _SPEAKER_LINE.match(line)) / len(lines)
    p.timestamps = len(_TIMESTAMP.findall(text))
    p.spoken = sum(1 for t in tokens if t in _SPOKEN) / len(tokens)
    p.list_lines = sum(1 for line in lines if _LIST_LINE.match(line)) / len(lines)
    p.short_lines = sum(1 for line in lines if len(line.split()) < 12) / len(lines)
    lower = text.lower()
    p.minutes_phrases = sum(1 for pattern in _MINUTES_PHRASES if re.search(pattern, lower, re.M))
    return p


@dataclass
class Concern:
    message: str  # shown to the user, in plain words
    offer_swap: bool = False  # the transcript and agenda look swapped


@dataclass
class CheckResult:
    concerns: list[Concern] = field(default_factory=list)


def check_files(transcript: str, agenda: str | None = None,
                transcript_path: str | Path | None = None, agenda_path: str | Path | None = None) -> CheckResult:
    """Look for signs that the wrong file was chosen. Text is the file's contents as read."""
    result = CheckResult()
    t = profile(transcript)
    a = profile(agenda) if agenda else None

    if agenda is not None:
        same_path = (transcript_path and agenda_path
                     and Path(transcript_path).resolve() == Path(agenda_path).resolve())
        if same_path or transcript.strip() == agenda.strip():
            result.concerns.append(Concern(
                "The same file was chosen for the transcript and the agenda. "
                "Choose the agenda file, or leave the agenda empty."))
            return result
        if a is not None and a.conversation and not t.conversation and (t.list_like or t.words < a.words):
            result.concerns.append(Concern(
                "The transcript and the agenda look swapped: the agenda file reads like a conversation, "
                "and the transcript file reads like a list of topics.", offer_swap=True))
            return result

    if t.list_like:
        result.concerns.append(Concern(
            "The transcript looks like an agenda or a list, not a record of what people said."))
    elif t.words < 150:
        result.concerns.append(Concern(
            f"The transcript is very short ({t.words} words). A one-hour meeting is usually 6,000 to 10,000 words. "
            "Check that this is the whole transcript."))
    elif t.minutes_like:
        result.concerns.append(Concern(
            "The transcript looks like finished minutes (it has phrases such as \"moved by\" and \"carried\", "
            "and no speaker names). The app needs the transcript of what was said at the meeting."))
    elif not t.conversation:
        result.concerns.append(Concern(
            "The transcript doesn't read like a conversation: it has no speaker names or timestamps, "
            "and reads like a written document. If it is a transcript without speaker names, you can continue."))

    if a is not None:
        if a.conversation and a.words > 400:
            result.concerns.append(Concern(
                "The agenda reads like a conversation, not a list of topics. "
                "Check that you chose the agenda, or leave it empty."))
        elif a.minutes_like:
            result.concerns.append(Concern(
                "The agenda looks like finished minutes, perhaps of a previous meeting. "
                "The app uses the agenda's items as headings."))
        elif a.words > 2500:
            result.concerns.append(Concern(
                f"The agenda is long ({a.words:,} words). Agendas are usually one or two pages. If it includes "
                "reports or a board package, the headings may come out oddly; an agenda page alone works best."))
    return result
