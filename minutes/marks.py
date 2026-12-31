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
MAYBE = "~"  # "[Guests leave]": it can be about a private part, so it gets a note
MARKS = re.compile(r"\[In camera (starts|ends)\][ \t]*[.:]?")

_BRACKETED = re.compile("[\\[(<{\uff3b\u3010]([^\\[\\](){}<>\uff3b\uff3d\u3010\u3011\n]{1,200})(?:[\\])>}\uff3d\u3011]|$)", re.M)
_PART = "session|part|portion|meeting|section|discussion"
_PRIVATE = "closed(?:[- ]door)?|private|confidential|executive|exec"
_CLOSED_PART = re.compile(rf"\b(?:{_PRIVATE})\s+(?:{_PART})\b", re.I)
_ANY_PRIVATE = re.compile(rf"\b(?:{_PRIVATE})\b", re.I)
_CLOSED_WORD = re.compile(r"closed|private|exec\w*|confidential|back")
_SMALL_WORDS = set(("the a an in of to into our this sessions here now at is was has mark item door am pm "
                    + _PART.replace("|", " ")).split())
_STARTS = ("start starts started starting begin begins began beginning begun opens opened on again resume resumes "
           "resumed continue continues continued enter enters entered entering went commence commences commenced go goes going gone "
           "move moves moved moving").split()
_ENDS = ("end ends ended ending finish finishes finished stop stops stopped over closes off out concluded concludes "
         "done complete completed adjourned").split()
_PLAIN = re.compile(r"start|beg|end|finish|stop")
_JOINED_IN = re.compile("\\bin[\\s\\-\u2010-\u2015_]*(?=[ck][^\\W\\d_]{3,6}(?![^\\W\\d_]))")
_BACK_IN_OPEN = re.compile(r"\b(?:return\w*|back|resum\w*)\b.*\bopen\s+(?:session|meeting)\b", re.I)
# "[Recording stopped - in camera]" and "[In camera - guests out]" are about something else that stops.
_LATER = re.compile(r"\b(?:will|shall|should|expect\w*|until|till|before|hopes?|plans?)\b", re.I)
_ROOM = re.compile(r"\brecording (?:is )?paused\b|\b(?:board|directors?|trustees?|members?) only\b"
                   r"|\bdoors? (?:is |are )?(?:closed|shut)\b|\bclosed? (?:the )?meeting\b"
                   r"|\b(?:guests?|staff|visitors?|public|observers?|everyone else|non-?members)\b.{0,12}"
                   r"\b(?:leaves?|leaving|left|out|exits?|exited|excused|removed)\b", re.I)
_MAY_BE_PRIVATE = re.compile(r"\bprivate\b|\bconfidential\b|\b(?:off|on) (?:the )?record\b|\bopen session\b"
                             r"|\b(?:do not|don't|not to be) (?:minute|record)", re.I)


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
    if len(word) < 3 or word in ("and", "one", "own"):
        return float("inf")
    near = [(_distance(word, option), 2 if min(len(option), len(word)) > 4 else 1) for option in options
            if _PLAIN.match(option) and abs(len(option) - len(word)) < 2 and word[0] == option[0]]
    return min((far for far, most in near if far <= most), default=float("inf"))


def _is_camera(word: str) -> bool:
    return word == "cam" or (len(word) > 3 and _distance(word, "camera") <= 2)


def _words_of(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", _JOINED_IN.sub("in ", unicodedata.normalize("NFKD", text.lower())))


def _read_mark(text: str) -> str:
    """What's typed in square brackets: START, END, UNREAD, or "" if it isn't about a private part."""
    words = _words_of(text)
    camera = next((i for i, w in enumerate(words) if _is_camera(w) or (w == "ic" and i < 2)), -1)
    before = words[camera - 1] if camera > 0 else ""
    # "[On camera starts]", "[IC starts]", "[End private]"
    short = (len(words) <= 4 and any(w in _STARTS + _ENDS for w in words)
             and ((camera >= 0 and words[camera] == "ic") or len(before) == 2 or bool(_ANY_PRIVATE.search(text))))
    named = (short or before in ("in", "into") or bool(re.search(r"\bout\s+of\s+camera\b", text, re.I))
             or bool(_CLOSED_PART.search(text)))
    if not named:
        if _BACK_IN_OPEN.search(text):
            return UNREAD if _LATER.search(text) else END
        if _MAY_BE_PRIVATE.search(text):
            return UNREAD
        if _ROOM.search(text):
            return MAYBE
        is_near = any(min(_far_from(w, _STARTS), _far_from(w, _ENDS)) < float("inf") for w in words)
        return UNREAD if camera >= 0 and not {"on", "off"} & set(words) and len(words) <= 14 and is_near else ""
    others = [w for i, w in enumerate(words) if i != camera and not (short and i == camera - 1)
              and w not in _SMALL_WORDS and len(w) > 1 and not _CLOSED_WORD.fullmatch(w)]
    far = [(_far_from(w, _STARTS), _far_from(w, _ENDS)) for w in others]
    starts, ends = sum(a < b for a, b in far), sum(b < a for a, b in far)
    extra = len(others) - starts - ends
    if starts and not ends and extra <= 1:
        return START
    # An end lets everything after it into the open part, so nothing else may be in the way.
    if ends and not starts and not extra and not _LATER.search(text):
        return END
    if not others and before == "into":
        return START
    return START if not others and words[0] == "back" else UNREAD  # "[Back in camera]"


_LETTER = r"[^\W\d_]"
_CLOCK = r"(?:\s*(?:at\s+)?\d{1,2}[:.]\d{2}(?:\s*[ap]\.?m\.?)?)?"
_NAMED = (rf"(?:in[\s\-\u2010-\u2015_]*[ck]{_LETTER}{{2,6}}|(?:{_PRIVATE})\s+(?:{_PART}))(?:\s+(?:{_PART}))?")
_NAME_FIRST = re.compile(rf"^\W*{_NAMED}\s*[:\-\u2010-\u2015]?\s*({_LETTER}+){_CLOCK}\W*$", re.I)
_NAME_LAST = re.compile(rf"^[\W\d_]*({_LETTER}+)\s+(?:of\s+)?{_NAMED}{_CLOCK}(?:(?![.?!])[\W\d_])*$", re.I)


def _read_plain(text: str) -> str:
    """Without square brackets it could be something somebody said, so only the plain form counts."""
    if len(text) > 70 or "?" in text:
        return ""
    match = _NAME_FIRST.match(text) or _NAME_LAST.match(text)
    if not match or re.match(r"enter|go|mov|went", match[1], re.I):  # "Enter in camera" isn't a slip for "ended"
        return ""
    words = _words_of(text)
    if not (_CLOSED_PART.search(text) or any(_is_camera(w) and i and words[i - 1] == "in" for i, w in enumerate(words))):
        return ""
    start, end = (_far_from(match[1].lower(), [o for o in options if _PLAIN.match(o)]) for options in (_STARTS, _ENDS))
    return "" if start == end else START if start < end else END


# Beside a name or a recording time, a mark would be taken for part of it.
_MARK = r"\[In camera (?:starts|ends)\]"
_TIME = r"[\[(]?\d{1,2}(?::\d{2}){1,2}(?:[.,]\d{1,3})?(?:\s*[ap]\.?m\.?)?[\])]?"
_BEFORE_NAME = re.compile(rf"^((?:{_TIME}|[\s*#>|\-\u2022\d.)])*)({_MARK})[ \t.:]*(?=\S)", re.I)
_IN_NAME = re.compile(rf"^(\s*)([^:\[\]\n]{{1,60}}?(?:\s*{_TIME})?)\s*({_MARK})\s*:\s*", re.I)
# Only a name and a time, or the timing line of a caption: anything else on the line was said before the mark.
_CAPITAL = r"[^\W\d_a-zß-öø-ÿ][\w.'\u2019-]*"
_PERSON = rf"{_CAPITAL}(?:\s+(?:{_CAPITAL}|van|von|de|der|den|la|le|da|di|\([^)\n]{{1,30}}\))){{0,5}}"
_CLOCK_TIME = _TIME.replace("[ap]", "[AaPp]").replace("m\\.?", "[Mm]\\.?")
_AFTER_TIME = re.compile(rf"^(\s*(?:{_PERSON}\s+{_CLOCK_TIME}|{_CLOCK_TIME}\s+{_PERSON}"
                         rf"|{_CLOCK_TIME}(?:\s*-->\s*{_CLOCK_TIME}[^\n\[]{{0,40}}?)?))\s*({_MARK})\s*$")
# Typed on a line by itself without brackets: "PRIVATE", "Start private", "Private discussion", "In camera: personnel"
_BARE = re.compile(rf"^\s*\(?(?:(?:start|begin|end|finish)\w*\s+(?:of\s+)?)?(?:private|confidential|in[- ]camera)"
                   rf"(?:\s+(?:{_PART}|item))?(?:\s*[:\-\u2013]\s*[^?.!:]{{1,40}})?\)?\s*$", re.I)
_IN_NOTE = re.compile(rf"^\s*NOTE\b[^\n]*?({_MARK})[^\n]*$")


def tidy_marks(text: str) -> str:
    """Every mark that can be understood, in one form, wherever it was typed."""
    lines = []
    captions, before = "-->" in text, ""
    for line in text.split("\n"):
        # In a caption file, a line below another one is part of what was said.
        is_said, before = captions and bool(before.strip()), line
        if not is_said and _BARE.match(line):
            line = "[" + re.sub(r"[()]", "", line).strip() + "]"
        alone = "" if is_said else _read_plain(line)
        if alone:
            lines.append(alone)
            continue

        def tidy(match: re.Match) -> str:
            # Other brackets can be ordinary punctuation, unless there's nothing else on the line.
            is_square = match[0][0] in "[\uff3b\u3010" or line.strip() == match[0].strip()
            mark = _read_mark(match[1]) if is_square else _read_plain(match[1])
            return mark if mark in (START, END) else match[0]

        line = _AFTER_TIME.sub(r"\2\n\1", _IN_NOTE.sub(r"\1", _BRACKETED.sub(tidy, line)), count=1)
        line = _BEFORE_NAME.sub(lambda m: m[2] + "\n" + re.sub(r"[*#>\u2022]\s*", "", m[1]), line, count=1)
        lines.append(_IN_NAME.sub(r"\3\n\1\2: ", line, count=1))
    return "\n".join(lines)


def has_unread(line: str, kinds: tuple[str, ...] = (UNREAD, MAYBE)) -> bool:
    """Is there something in square brackets about it that isn't clear?"""
    return any(m[0][0] in "[\uff3b\u3010" and _read_mark(m[1]) in kinds for m in _BRACKETED.finditer(line))


def is_plan(line: str) -> bool:
    """"[Will return to open session at 8:30]" is a plan, not the return."""
    return bool(re.fullmatch(r"\s*\[[^\]]*\]?\s*", line) and _LATER.search(line)) and has_unread(line)


def is_mark(line: str) -> bool:
    return line.strip() in (START, END) or bool(re.fullmatch(r"\s*\[[^\]]*\]?\s*", line) and has_unread(line))
