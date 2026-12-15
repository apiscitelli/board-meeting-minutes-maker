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

LEVELS = ("normal", "brief", "motions")
LEVEL_LABELS = {"normal": "Normal", "brief": "Brief", "motions": "Motions only"}
TITLE = "In-Camera Session"
UNCLEAR_NOTE = "[to be confirmed: an in-camera session may have occurred here; check what is included]"
TIME_TBC = "[time to be confirmed]"

# In camera, closed session and private session all mean the same thing here.
_TERM = (r"(?:in[- ]?camera|(?:closed|private|confidential|executive)\s+(?:session|meeting|portion)|"
         r"session\s+in\s+camera)")
_INTO = r"(?:(?:in)?to\s+|in\s+)?(?:(?:an?|the|our)\s+)?"
# "I move that we go in camera", "move in-camera", "we'll move into a closed session",
# "go to private session", "we are now in camera", "the closed session begins", "start the in-camera portion".
_ENTER = re.compile(
    rf"\b(?:mov\w*|go(?:es|ing)?|went|proceed\w*|recess\w*|meet|met|enter\w*|convene\w*|retir\w*|break\w*)\s+"
    rf"{_INTO}{_TERM}\b|"
    rf"\bwe(?:'re|\s+are|'ll\s+be|\s+will\s+be)\s+(?:now\s+)?in\s+{_INTO}{_TERM}\b|"
    rf"\b{_TERM}\s+(?:session\s+|portion\s+)?(?:now\s+)?(?:begins|has\s+begun|is\s+now\s+open|starts|now)\b|"
    rf"\b(?:begin|start|open)\w*\s+(?:the\s+|our\s+)?{_TERM}\b", re.I)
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
# Short lines that belong to moving the motion (they stay in open session).
_MOTION_TALK = re.compile(
    r"\b(?:second\w*|so\s+moved|i\s+move|in\s+favou?r|opposed|against|carried|agreed|all\s+those|objections?|"
    r"motion|abstain\w*|thank\s+you|okay|ok|great|alright|all\s+right)\b", re.I)
_TIME = re.compile(r"\b\d{1,2}[:.]\d{2}\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)?(?=\W|$)", re.I)
_ADJOURN = re.compile(r"\badjourn", re.I)
_AGENDA_TITLE = re.compile(r"\bin[- ]?camera\b|\b(?:closed|private|confidential|executive)\s+(?:session|meeting)\b", re.I)
# A line that just names the session (e.g. "Next is item 7, the closed session"): used only when the
# agenda has an in-camera item and nothing clearer was said.
_MENTION = re.compile(rf"\b{_TERM}\b", re.I)


@dataclass
class Session:
    start: int  # first line of in-camera discussion
    end: int  # line where open session resumes (exclusive end of the in-camera part)
    start_time: str = ""
    end_time: str = ""
    clear: bool = True  # False: the end could not be found, so it may include too much or too little


@dataclass
class Detection:
    sessions: list[Session]
    unclear: bool = False  # signs of an in-camera session that could not be placed (note in the minutes)


def is_in_camera_title(title: str) -> bool:
    return bool(_AGENDA_TITLE.search(title or ""))


def _said(line: str) -> str:
    """The spoken words of a 'Name: text' line."""
    match = re.match(r"^\s*[^:\n]{1,80}?:\s+(.*)$", line)
    return match.group(1) if match else line


def _time_near(lines: list[str], index: int, span: int = 3) -> str:
    for line in lines[max(0, index - 1):index + span]:
        match = _TIME.search(_said(line))
        if match:
            return match.group(0).strip()
    return ""


def find_sessions(transcript: str, agenda_titles: list[str] | None = None) -> Detection:
    """Find in-camera sessions in a transcript of 'Name: text' lines."""
    lines = transcript.split("\n")
    sessions: list[Session] = []
    unclear = False
    i = 0
    while i < len(lines):
        if not _ENTER.search(_said(lines[i])):
            if _EXIT.search(_said(lines[i])):
                unclear = True  # back in open session, but no sign of when it closed
            i += 1
            continue
        enter = i
        start = i + 1
        # The motion to go in camera, its seconder and the vote stay in open session.
        while start < len(lines) and start - enter <= 5 and (
                not lines[start].strip()
                or (len(_said(lines[start]).split()) <= 20
                    and (_MOTION_TALK.search(_said(lines[start])) or _ENTER.search(_said(lines[start]))))):
            start += 1
        end = next((j for j in range(start, len(lines)) if _EXIT.search(_said(lines[j]))), None)
        clear = end is not None
        if end is None:
            # No sign of returning to open session: assume it ran to the adjournment.
            end = next((j for j in range(start, len(lines)) if _ADJOURN.search(_said(lines[j]))), len(lines))
        if end >= start:  # empty if the recording was paused in camera: times only
            sessions.append(Session(start=start, end=end, start_time=_time_near(lines, enter, 6),
                                    end_time=_time_near(lines, end, 4) if clear else "", clear=clear))
        i = max(end, enter + 1)
    if not sessions and any(is_in_camera_title(t) for t in agenda_titles or []):
        # On the agenda, but no clear "move in camera": start where the session is first mentioned.
        first = next((k for k, line in enumerate(lines) if _MENTION.search(_said(line))), None)
        if first is not None:
            end = next((j for j in range(first + 1, len(lines)) if _EXIT.search(_said(lines[j]))), None)
            clear = end is not None
            if end is None:
                end = next((j for j in range(first + 1, len(lines)) if _ADJOURN.search(_said(lines[j]))), len(lines))
            if end > first + 1:
                sessions.append(Session(start=first + 1, end=end, start_time=_time_near(lines, first, 6),
                                        end_time=_time_near(lines, end, 4) if clear else "", clear=False))
        unclear = not sessions or unclear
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
    if session.end_time:
        return f"The board met in camera from {start} to {session.end_time}."
    return f"The board moved in camera at {start}."


def open_session_sentence(session: Session) -> str:
    """What the regular minutes say when the in-camera minutes are a separate document."""
    start = session.start_time or TIME_TBC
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
        sentence = opening[:-1] + f" to discuss {safe_topic(topic, people)}."
        section.paragraphs = [sentence]
        section.key_points, section.decisions = [], []
    else:  # motions only
        section.paragraphs = [opening]
        section.key_points, section.decisions, section.action_items = [], [], []
    if not session.clear:
        section.paragraphs.append(UNCLEAR_NOTE)
