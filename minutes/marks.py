# SPDX-License-Identifier: AGPL-3.0-or-later
"""Marks typed into a transcript by hand: "[In camera starts]" and "[In camera ends]".

People misspell them, forget a bracket or use other words, and a mark that's passed over in silence would let
private words through. So the ones that can be understood are put in one form here, and the others are pointed
out, so that somebody checks. The AnythingLLM skill has the same rules in marks.js."""

from __future__ import annotations

import re
import unicodedata

START, END = "[In camera starts]", "[In camera ends]"
UNREAD = "?"
MARKS = re.compile(r"\[In camera (starts|ends)\][ \t]*[.:]?")

_BRACKETED = re.compile("[\\[(<{\uff3b\u3010]([^\\[\\](){}<>\uff3b\uff3d\u3010\u3011\n]{1,90})(?:[\\])>}\uff3d\u3011]|$)", re.M)
_SMALL_WORDS = set("the a an in of to our this session sessions part portion meeting section discussion here now at is "
                   "was has mark am pm".split())
_STARTS = ["start", "starts", "started", "starting", "begin", "begins", "began", "beginning", "begun", "opens",
           "opened", "on"]
_ENDS = ["end", "ends", "ended", "ending", "finish", "finishes", "finished", "stop", "stops", "stopped", "over",
         "closes", "off"]
_CLOSED = re.compile(r"\b(?:closed|private|exec\w*|confidential)\s+(?:session|part|portion|meeting|discussion)\b", re.I)
_CLOSED_WORD = re.compile(r"closed|private|exec\w*|confidential")
_JOINED_IN = re.compile("\\bin[\\s\\-\u2010-\u2015_]*(?=c[a-z]{3,6}(?![a-z]))")


def _distance(a: str, b: str) -> int:
    """How many letters to add, drop, change or swap to make one word into the other."""
    rows = [list(range(len(b) + 1))]
    for i in range(1, len(a) + 1):
        rows.append([i])
        for j in range(1, len(b) + 1):
            best = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                best = min(best, rows[i - 2][j - 2] + 1)
            rows[i].append(best)
    return rows[-1][-1]


def _far_from(word: str, options: list[str]) -> float:
    """How far a word is from the nearest of these, or infinity when it's too far to be a slip."""
    if word in options:
        return 0
    if len(word) < 3 or word == "and":
        return float("inf")
    near = [(_distance(word, option), 2 if len(option) > 4 else 1) for option in options
            if abs(len(option) - len(word)) < 2 and word[0] == option[0]]
    return min((far for far, most in near if far <= most), default=float("inf"))


def _read_mark(text: str, only_that: bool) -> str:
    """START, END, UNREAD, or "" if it isn't a mark. With `only_that`, no other words may stand beside it."""
    words = re.findall(r"[^\W\d_]+", _JOINED_IN.sub("in ", unicodedata.normalize("NFKD", text.lower())))
    if len(words) > 14:
        return ""
    camera = next((i for i, w in enumerate(words) if w == "cam" or (len(w) > 3 and _distance(w, "camera") <= 2)), -1)
    # "[On camera starts]" and "[Private ends]" too, but only in brackets.
    short = (not only_that and 0 < len(words) <= 3 and any(w in _STARTS + _ENDS for w in words)
             and ((camera > 0 and len(words[camera - 1]) == 2) or words[0] in ("private", "confidential", "closed")))
    named = short or (camera > 0 and words[camera - 1] == "in") or bool(_CLOSED.search(text))
    if camera < 0 and not named:
        return ""
    others = [w for i, w in enumerate(words)
              if i != camera and not (short and i == camera - 1) and w not in _SMALL_WORDS and len(w) > 1 and not _CLOSED_WORD.fullmatch(w)]
    far = [(_far_from(w, _STARTS), _far_from(w, _ENDS)) for w in others]
    starts, ends = sum(a < b for a, b in far), sum(b < a for a, b in far)
    if not named and (not (starts or ends) or {"on", "off"} & set(words)):
        return ""  # "[camera off]"
    if named and bool(starts) != bool(ends) and len(others) - starts - ends <= (0 if only_that else 1):
        return START if starts else END
    return UNREAD


# Before a name, or between a name and its colon, a mark would be taken for part of the name.
_BEFORE_NAME = re.compile(r"^(\s*)(\[In camera (?:starts|ends)\])[ \t.:]*(?=\S)")
_IN_NAME = re.compile(r"^(\s*)([^:\[\]\n]{1,60}?)\s*(\[In camera (?:starts|ends)\])\s*:\s*")


def tidy_marks(text: str) -> str:
    """Every mark that can be understood, in one form, wherever it was typed."""
    def tidy(match: re.Match) -> str:
        mark = _read_mark(match[1], False)
        return mark if mark in (START, END) else match[0]

    lines = []
    for line in text.split("\n"):
        # On a line of its own, a mark can do without its brackets.
        alone = _read_mark(line, True) if len(line) <= 60 and ":" not in line else ""
        tidied = alone if alone in (START, END) else _BRACKETED.sub(tidy, line)
        lines.append(_IN_NAME.sub(r"\3\n\1\2: ", _BEFORE_NAME.sub(r"\1\2\n", tidied)))
    return "\n".join(lines)


def has_unread(line: str) -> bool:
    """Is there something in square brackets about it that isn't clear?"""
    return any(m[0][0] == "[" and _read_mark(m[1], False) == UNREAD for m in _BRACKETED.finditer(line))


def is_mark(line: str) -> bool:
    return line.strip() in (START, END) or bool(re.fullmatch(r"\s*\[[^\]]*\]?\s*", line) and has_unread(line))
