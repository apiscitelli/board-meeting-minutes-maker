# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-camera (closed) sessions.

The app always looks for them, in the agenda and in the transcript. The user chooses how they
are written up (MVP_SPEC section 8):

- "normal": like any other item (discussion summary, motions, action items).
- "brief": the times, the general topic in a few words, the motions and the action items.
  No discussion summary.
- "motions": the times and the motions. Nothing else.

and whether they go in a separate, confidential document. The level is enforced here, in code,
whatever the model writes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import transcripts

LEVELS = ("normal", "brief", "motions")
LEVEL_LABELS = {"normal": "Normal", "brief": "Brief", "motions": "Motions only"}
TITLE = "In-Camera Session"
UNCLEAR_NOTE = "[to be confirmed: an in-camera session may have occurred here; check what is included]"
TIME_TBC = "[time to be confirmed]"

# In camera, closed, private, confidential, executive and secret sessions all mean the same thing here,
# and so do the nicknames "private private (private)" and "P / PP / PPP session" ("double P", "triple P").
_P_SESSION = (r"(?:private\s+private(?:\s+private)?(?:\s+(?:session|meeting|portion))?|"
              r"(?:(?:single|double|triple)\s+)?p{1,3}(?:[- ]p){0,2}\s+(?:session|meeting|portion))")
# Also "board-only / directors-only / trustees-only session", "non-public session" and the French "huis clos".
_ONLY = r"(?:board|directors?|trustees?)[- ]only\s+(?:session|meeting|portion)"
_TERM = (r"(?:in[- ]?camera|(?:closed|private|confidential|executive|secret|non[- ]?public)\s+"
         r"(?:session|meeting|portion)|session\s+in\s+camera|huis[- ]clos|" + _ONLY + "|" + _P_SESSION + ")")
_INTO = r"(?:(?:in)?to\s+|in\s+)?(?:(?:an?|the|our)\s+)?"
# "I move that we go in camera", "move in-camera", "we'll move into a closed session",
# "go to private session", "we are now in camera", "the closed session begins", "start the in-camera portion".
_ENTER = re.compile(
    rf"\b(?:mov\w*|go(?:es|ing)?|went|proceed\w*|recess\w*|meet|met|enter\w*|convene\w*|retir\w*|break\w*|"
    rf"adjourn\w*)\s+"
    rf"{_INTO}{_TERM}\b|"
    rf"\bwe(?:'re|\s+are|'ll\s+be|\s+will\s+be)\s+(?:now\s+)?(?:in\s+(?:an?\s+|the\s+|our\s+)?)?{_TERM}\b|"
    rf"\b{_TERM}\s+(?:session\s+|portion\s+)?(?:now\s+)?(?:begins|has\s+begun|is\s+now\s+open|starts|now)\b|"
    rf"\b(?:begin|start|open)\w*\s+(?:the\s+|our\s+)?{_TERM}\b|"
    rf"\b(?:on|over)\s+to\s+(?:the\s+|our\s+)?{_TERM}\b|"
    rf"\btime\s+for\s+(?:the\s+|our\s+|an?\s+)?{_TERM}\b|"
    rf"\b(?:à|a|en)\s+huis[- ]clos\b", re.I)
# "move out of camera", "rise from in camera", "return to open session", "we're back in public",
# "end the closed session", "the private session is over".
_EXIT = re.compile(
    rf"\b(?:out\s+of|from|leav\w*|exit\w*)\s+{_INTO}(?:camera|{_TERM})\b|"  # "move out of camera"
    rf"\b(?:end\w*|clos\w*|conclud\w*|finish\w*)\s+(?:of\s+)?(?:the\s+|our\s+)?{_TERM}\b|"
    rf"\b{_TERM}\s+(?:session\s+|portion\s+)?(?:is\s+|has\s+)?(?:now\s+)?(?:over|ended|done|finished|concluded|closed)\b|"
    r"\b(?:return\w*|back|resum\w*|reconven\w*|go(?:ing)?\s+back|come\s+back|coming\s+back)\s+(?:to|in|into)\s+"
    r"(?:the\s+)?(?:open|public|regular)\s*(?:session|meeting|portion)?\b|"
    r"\b(?:rise|rose|rising)\s+(?:and\s+report|from\s+(?:the\s+)?(?:in[- ]?camera|closed|private))\b|"
    r"\b(?:open|public|regular)\s+(?:session|meeting)\s+(?:has\s+|is\s+)?(?:resum\w*|reconven\w*|back)\b|"
    r"\bwe(?:'re|\s+are)\s+(?:now\s+)?back\s+(?:in|to)\s+(?:the\s+)?(?:open|public|regular)\b", re.I)
# Sentences that belong to moving the motion (they stay in open session). Only plain voting words count: "the
# complaint against Ann" must not, because it would stay in the open part.
_WHO = r"(?:\s+by\s+\S+(?:\s+\S+)?)?"
_MOTION_TALK = re.compile(
    r"^\W*(?:(?:okay|ok|great|thanks|thank\s+you|and|all\s+right|alright|yes|sure),?\s+)*(?:"
    rf"second(?:ed|er)?{_WHO}|i(?:'ll|\s+will)?\s+(?:so\s+)?(?:move|second)(?:\s+(?:it|that|the\s+motion))?|"
    rf"so\s+moved?|moved{_WHO}|"
    r"(?:that's\s+|that\s+is\s+|(?:the\s+)?motion\s+(?:is\s+)?)?(?:carried|carries|passed|passes|agreed)(?:\s+unanimously)?|"
    r"(?:any(?:one|body)?\s+|all\s+|those\s+)*(?:in\s+favou?r|opposed|against|abstain\w*|abstentions?|objections?|discussion)|"
    r"(?:is\s+there\s+|do\s+i\s+have\s+|can\s+i\s+have\s+)?a\s+(?:mover|seconder))\W*$", re.I)
_ASKS_WHO = re.compile(r"\b(?:mover|seconder|moved\s+by|seconded\s+by|who(?:'ll|\s+will)?\s+(?:move|second)s?)\W*$", re.I)
_A_NAME = re.compile(r"^\W*(?:(?:Mr|Mrs|Ms|Dr)\.?\s+)?[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?\W*$")
_REGULAR_ENDS = re.compile(r"^\W*(?:(?:the|our)\s+)?(?:(?:regular|open|public)\s+)?(?:meeting|session)\s+(?:is|was|has\s+been)\s+"
                           r"(?:now\s+)?adjourned(?:\s+at\s+[\w:.' -]{1,20})?\W*$", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)\s+")
_ONLY_TIME = re.compile(r"^\W*(?:it'?s|it\s+is|the\s+time\s+is)\s+(?:now\s+)?[\w:.' -]{1,25}$", re.I)
_FILLER = re.compile(r"^\W*(?:(?:thank\s+you|thanks|okay|ok|great|alright|all\s+right|good|perfect)\W*)+$", re.I)
_TIME = re.compile(r"\b\d{1,2}[:.]\d{2}\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)?(?=\W|$)", re.I)
_ADJOURN = re.compile(r"\badjourn", re.I)
_AGENDA_TITLE = re.compile(rf"\bin[- ]?camera\b|\b{_TERM}\b", re.I)
# A line that just names the session (e.g. "Next is item 7, the closed session"): used only when the
# agenda has an in-camera item and nothing clearer was said.
_MENTION = re.compile(rf"\b{_TERM}\b", re.I)
MENTION = _MENTION


@dataclass
class Session:
    start: int  # first line of in-camera discussion
    end: int  # line where open session resumes (exclusive end of the in-camera part)
    start_time: str = ""
    end_time: str = ""
    clear: bool = True  # False: the end could not be found, so it may include too much or too little
    ends_meeting: bool = False  # "adjourn to in camera", or in camera after the regular meeting adjourned
    no_return: bool = False  # nobody clearly returned to open session: the rest of the meeting was in camera


@dataclass
class Detection:
    sessions: list[Session]
    unclear: bool = False  # signs of an in-camera session that could not be placed (note in the minutes)


def by_sentence(transcript: str) -> str:
    """The transcript with one sentence per line, each with its speaker.

    "Ana: We're in camera now. The complaint about..." holds open and private words in one turn, so the
    sessions are looked for in this version. Long stretches without full stops are parted at the words
    that show going in or coming back."""
    out = []
    for line in transcript.split("\n"):
        said = _said(line)
        label = line[:len(line) - len(said)] if said != line and line.endswith(said) else ""
        for sentence in _SENTENCES.split(said):
            cuts = [0]
            if len(sentence.split()) > 25:
                cuts += sorted([m.end() for m in _ENTER.finditer(sentence)]
                               + [m.start() for m in _EXIT.finditer(sentence)])
            for begin, end in zip(cuts, cuts[1:] + [len(sentence)]):
                piece = sentence[begin:end].strip()
                if piece or not said.strip():
                    out.append(label + piece)
    return "\n".join(out)


def is_in_camera_title(title: str) -> bool:
    return bool(_AGENDA_TITLE.search(title or ""))


def _said(line: str) -> str:
    """The spoken words of a 'Name: text' line.

    Only a real speaker label is removed: in "We're going in camera now: it's 8:15." the words
    before the colon are spoken too (transcripts without names, see transcripts.label_kind)."""
    match = re.match(r"^\s*([^:\n]{1,80}?):\s+(.*)$", line)
    return match.group(2) if match and transcripts.looks_like_label(match.group(1)) else line


_CLOCK_START = re.compile(r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|quarter|"
                          r"twenty|half)\b", re.I)
_TIME_CUE = re.compile(r"\b(?:it'?s|it is|the time is|time is|at)\s+(?:now\s+)?(?=[a-z])", re.I)


def _time_near(lines: list[str], index: int, span: int = 3) -> str:
    """A clock time said near this line: "7:20", or in words after a cue ("It's seven twenty")."""
    from .checks import _spoken_time  # avoid an import cycle at module load
    for line in lines[max(0, index - 1):index + span]:
        said = _said(line)
        match = _TIME.search(said)
        if match:
            return match.group(0).strip()
        for cue in _TIME_CUE.finditer(said):
            rest = said[cue.end():cue.end() + 40].split(".")[0]
            if _CLOCK_START.match(rest):  # the time must come right after the cue
                spoken = _spoken_time(rest)
                if spoken:
                    return spoken
    return ""


_NEXT_ITEM = re.compile(r"\b(?:next|following)\s+(?:item|agenda\s+item|topic|thing)\b|\bnext\s+on\s+(?:the|our)\s+"
                        r"agenda\b|\bmov(?:e|ing)\s+on\b|\bon\s+to\s+(?:item|number)\b", re.I)
_WORD_NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
                 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen"}
_SMALL = {"the", "and", "for", "from", "with", "of", "to", "a", "an", "on", "in", "item", "items", "other"}


def _refers_to_item(line: str, number: str, title: str) -> bool:
    """Does this line name the agenda item, by its number ("item 7", "number seven") or its title?"""
    said = _said(line)
    if number:
        main = number.split(".")[0].strip()
        forms = [re.escape(number.strip())]
        if main.isdigit() and int(main) in _WORD_NUMBERS and "." not in number:
            forms.append(_WORD_NUMBERS[int(main)])
        if re.search(rf"\b(?:item|number|no\.?)\s*#?\s*(?:{'|'.join(forms)})\b", said, re.I):
            return True
    words = [w for w in re.findall(r"[a-z']+", title.lower()) if len(w) > 2 and w not in _SMALL]
    if not words:
        return False
    hits = sum(1 for w in words if re.search(rf"\b{re.escape(w.rstrip('s'))}", said, re.I))
    return hits == len(words) if len(words) <= 2 else hits >= 2 * len(words) / 3


def _from_agenda(lines: list[str], titles: list[str], numbers: list[str]) -> Session | None:
    """Place an in-camera agenda item in the transcript when no one said "move in camera".

    Start: where the session is mentioned, or the item is named ("item 7"), or the chair moves on
    ("next item") after the item before it. End: "back in open session", or the next item, or the
    adjournment. Always marked for checking (clear=False)."""
    k = next(i for i, t in enumerate(titles) if is_in_camera_title(t))
    number = numbers[k] if k < len(numbers) else ""
    previous_at = None  # where the item before it was introduced
    if k > 0:
        prev_number = numbers[k - 1] if k - 1 < len(numbers) else ""
        previous_at = next((i for i, line in enumerate(lines) if _refers_to_item(line, prev_number, titles[k - 1])),
                           None)
    start = next((i for i in range(previous_at or 0, len(lines)) if _MENTION.search(_said(lines[i]))), None)
    if start is None and previous_at is not None:
        start = next((i for i in range(previous_at, len(lines)) if _refers_to_item(lines[i], number, "")), None)
    if start is None and previous_at is not None:
        start = next((i for i in range(previous_at + 1, len(lines)) if _NEXT_ITEM.search(_said(lines[i]))), None)
    if start is None:
        return None
    end = next((j for j in range(start + 1, len(lines)) if _EXIT.search(_said(lines[j]))), None)
    no_return = end is None
    if end is None:
        end = len(lines)  # no clear return to open session: the rest of the meeting was in camera
    if end <= start + 1:
        return None
    # Inferred from the agenda, so marked for checking unless a clear "back in open session" ends it.
    return Session(start=start + 1, end=end, start_time=_time_near(lines, start, 10),
                   end_time=_time_near(lines, end - 1 if no_return else end, 8), clear=not no_return,
                   no_return=no_return)


def _is_open_talk(said: str, before: str) -> bool:
    """Is every sentence about going in camera: the motion, who moved it, the vote, the time, or "thank you"?

    before: what was said just before, because a name on its own counts only as the answer to "a seconder?"."""
    for part in _SENTENCES.split(said.replace("\u2019", "'")):
        if part.strip() and not (
                _FILLER.match(part) or _MOTION_TALK.match(part) or _REGULAR_ENDS.match(part)
                or (_ONLY_TIME.match(part) and _TIME_CUE.search(part))
                or (_ENTER.search(part) and len(part.split()) <= 20)
                or (_A_NAME.match(part) and _ASKS_WHO.search(before))):
            return False
        before = part
    return True


def find_sessions(transcript: str, agenda_titles: list[str] | None = None,
                  agenda_numbers: list[str] | None = None) -> Detection:
    """Find in-camera sessions in a transcript of 'Name: text' lines, best after by_sentence.

    The distances below are in lines, and allow for one sentence per line."""
    lines = transcript.split("\n")
    sessions: list[Session] = []
    unclear = False
    i = 0
    last_end = -10
    while i < len(lines):
        if not _ENTER.search(_said(lines[i])):
            if _EXIT.search(_said(lines[i])) and i - last_end > 10:
                unclear = True  # back in open session, but no sign of when it closed
            i += 1
            continue
        enter = i
        start = i + 1
        # The motion to go in camera, its seconder and the vote stay in open session.
        while start < len(lines) and start - enter <= 10 and _is_open_talk(_said(lines[start]),
                                                                                    _said(lines[start - 1])):
            start += 1
        end = next((j for j in range(start, len(lines)) if _EXIT.search(_said(lines[j]))), None)
        # "Motion to adjourn to in camera", or the regular meeting adjourned just before: the closed
        # session is the end of the meeting, so not coming back to open session is expected.
        ends_meeting = end is None and (bool(_ADJOURN.search(_said(lines[enter]))) or any(
            _ADJOURN.search(_said(line)) for line in lines[max(0, enter - 12):enter]))
        no_return = end is None and not ends_meeting
        if end is None:
            # Unless the board clearly came back to open session, everything after this was in camera,
            # including the adjournment.
            end = len(lines)
        if end >= start:  # empty if the recording was paused in camera: times only
            last = end - 1 if end == len(lines) else end
            while end == len(lines) and last > start and not lines[last].strip():
                last -= 1
            sessions.append(Session(start=start, end=end, start_time=_time_near(lines, enter, 10),
                                    end_time=_time_near(lines, last, 8), clear=True,
                                    ends_meeting=ends_meeting, no_return=no_return))
        last_end = end
        i = max(end, enter + 1)
    if not sessions and any(is_in_camera_title(t) for t in agenda_titles or []):
        # On the agenda, but nobody said "move in camera": the chair may just have moved on to the item.
        found = _from_agenda(lines, list(agenda_titles or []), list(agenda_numbers or []))
        if found is not None:
            sessions.append(found)
        unclear = not sessions
    return Detection(sessions=sessions, unclear=unclear)


def split(transcript: str, sessions: list[Session]) -> tuple[str, list[str]]:
    """The open-session transcript (in-camera lines removed) and the text of each session."""
    lines = transcript.split("\n")
    parts = ["\n".join(lines[s.start:s.end]).strip() for s in sessions]
    drop = set()
    for s in sessions:
        drop.update(range(s.start, s.end))
    return "\n".join(line for k, line in enumerate(lines) if k not in drop), parts


def times_sentence(session: Session) -> str:
    start = session.start_time or TIME_TBC
    if session.no_return:
        return (f"The board moved in camera at {start} and remained in camera for the rest of the meeting"
                + (f", which ended at {session.end_time}." if session.end_time else "."))
    if session.end_time:
        return f"The board met in camera from {start} to {session.end_time}."
    if session.clear and not session.ends_meeting:  # it did return to open session, at a time not stated
        return f"The board met in camera from {start} to {TIME_TBC}."
    return f"The board moved in camera at {start}."


def open_session_sentence(session: Session) -> str:
    """What the regular minutes say when the in-camera minutes are a separate document."""
    start = session.start_time or TIME_TBC
    if session.ends_meeting:
        return f"At {start}, the open session ended and the board met in camera."
    if session.no_return:
        return (f"The board moved in camera at {start} and did not return to open session; the rest of the "
                "meeting is recorded in the in-camera minutes.")
    end = session.end_time or TIME_TBC
    return f"The board moved in camera at {start} and returned to open session at {end}."


_NAMEISH = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")


def safe_topic(topic: str, people: list[str]) -> str:
    """The general topic in a few words, with no names or figures; otherwise a neutral phrase."""
    topic = re.sub(r"\s+", " ", (topic or "")).strip().rstrip(".")
    lowered = topic.lower()
    if (not topic or len(topic.split()) > 8 or re.search(r"\d", topic)
            or any(p.strip() and re.search(rf"\b(?:{'|'.join(re.escape(w.lower()) for w in p.split() if len(w) > 2)})\b",
                                            lowered) for p in people if any(len(w) > 2 for w in p.split()))
            or _NAMEISH.search(topic)):
        return "a confidential matter"
    topic = topic[0].lower() + topic[1:] if len(topic) > 1 and topic[1:2].islower() else topic
    if not re.match(r"(?:a|an|the)\b", topic, re.I):
        topic = ("an " if topic[:1].lower() in "aeiou" else "a ") + topic
    return topic


def apply_level(section, level: str, session: Session, topic: str, people: list[str]) -> None:
    """Cut a section built from an in-camera part down to what the chosen level allows."""
    section.title = section.title or TITLE
    opening = times_sentence(session)
    if level == "normal":
        section.paragraphs = [opening] + list(section.paragraphs)
    elif level == "brief":
        about = f" to discuss {safe_topic(topic, people)}"
        if session.no_return:
            sentence = (f"The board moved in camera at {session.start_time or TIME_TBC}{about} and remained in camera "
                        "for the rest of the meeting" + (f", which ended at {session.end_time}." if session.end_time
                                                         else "."))
        else:
            sentence = opening[:-1] + about + "."
        section.paragraphs = [sentence]
        section.key_points, section.decisions = [], []
    else:  # motions only
        section.paragraphs = [opening]
        section.key_points, section.decisions, section.action_items = [], [], []
    if not session.clear:
        section.paragraphs.append(UNCLEAR_NOTE)
