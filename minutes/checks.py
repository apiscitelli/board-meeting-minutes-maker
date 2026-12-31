# SPDX-License-Identifier: AGPL-3.0-or-later
"""Checks that stop the minutes from stating things the transcript does not support.

Small models tend to fill in a name or a figure rather than admit they do not
know. These checks run in code, after the model has answered:

- "Speaker 3"-type labels are replaced by the person's name when that speaker
  clearly says who they are ("Seconded, Diane Roy."), before the model sees
  the transcript.
- A mover or seconder must be backed by the transcript: a "move"/"second" line
  spoken by, or naming, that person. Otherwise the field is left empty, and the
  minutes show [to be confirmed].
- Names the model gives (movers, seconders, owners, chair, secretary,
  attendance) must appear in the transcript.
- Figures in motions, decisions, action items and summaries must appear in the
  transcript (as digits or in words). Any that don't get a [check figure] mark,
  highlighted for the secretary.
- A meeting date whose day and year are not in the transcript or agenda is left
  empty.
"""

from __future__ import annotations

import re

CHECK_FIGURE = "[check figure]"

_GENERIC = re.compile(r"\b(?:unknown\s+)?speaker(?:\s*\d+)?\b|\bunknown\b|\bunidentified\b", re.I)
_LABEL_LINE = re.compile(r"^\s*((?:Unknown\s+)?Speaker\s*\d+)\s*:\s*(.*)$", re.I)
_SPEAKER_LINE = re.compile(r"^\s*([^:\n]{1,60}?)\s*:\s*(.*)$")
_SELF_NAME = re.compile(r"(?:^|[.,;!?]\s*|\bit'?s\s+|\bthis is\s+|\bI'?m\s+|\bmy name is\s+)"
                        r"([A-Z][a-z'’\-]+\s+[A-Z][a-z'’\-]+)(?:\s+again)?\s*[.!]?\s*$")
_COMMITMENT = re.compile(r"\b(?:I'?ll|I will|I can|I'?m going to|I am going to|leave it with me)\b", re.I)
_ASSIGNS = re.compile(r"\b(?:I'?ll|I will)\s+(?:ask|get|have)\b", re.I)  # "I'll ask Sam to..." is not the speaker's task
# Said about the meeting itself, or not a task at all: "I'll call this to order", "I'll be in the hall".
_DURING_MEETING = re.compile(
    r"\bwhat I'll do\b|\b(?:I'll|I will|I can|I'm going to)\s+(?:also |just |now |be )*(?:chair\w*|"
    r"call (?:this|the|our) .*\bto order|take (?:a|the|those|your) (?:motion|vote|questions?)|start (?:with|by|us)|begin|"
    r"stay|keep (?:it|this)|head out|hear|see|say|read|note that|step (?:out|away)|leave\b(?! (?:it|that|the)\b)|abstain\w*|"
    r"opposed|recus\w*|ask (?:for a|you to|everyone)|turn|hand (?:it|this|over)|pass (?:it|this) (?:to|over)|add that|"
    r"pause|stop|try to be|live with|vote|admit|be (?:in|out|on|at|there|here|honest|quick|brief|late|away|right)|"
    r"let (?:you|everyone|you all) know(?=\W*$)|move|second|withdraw|entertain|support|accept|go (?:first|next|ahead)|tell you|answer|"
    r"give (?:you )?(?:a|an|the) (?:quick |brief )?(?:update|report|summary))\b", re.I)
_ASKS_SOMEONE = re.compile(
    r"\b(?:you'll|you will|(?:can|could|will|would) you)\b(?! (?:just |please |quickly )*(?:explain|walk|tell|give|remind|"
    r"go|speak|start|read|move|second|repeat|say|introduce|show|hear|see|clarify|confirm|describe|summarize|hold|wait|"
    r"stay|mute|unmute)\b).*\?\s*$", re.I)
_AGREES_TO_IT = re.compile(r"^\W*(?:(?:oh|um|uh)\W+)*(?:sure|yes|yep|yeah|okay|will do|of course|absolutely|no problem|"
                           r"happy to|I can|I will)\b", re.I)
_THANKED = re.compile(r"^\W*(?:(?:oh|okay)\W+)*(?:thank|thanks|please|yes,? please|that'd be|that would be|perfect|great|"
                      r"lovely|good|do that)", re.I)
_ATTEND = re.compile(r"\b(?:present|here|attend\w*|join\w*|online|on the (?:line|screen|phone|call)|"
                     r"welcome\w*|we have|with us|roll call|in the room)\b", re.I)
_ROLE_WORDS = {
    "the", "and", "or", "of", "for", "to", "a", "an", "all", "board", "committee", "staff", "chair",
    "president", "treasurer", "secretary", "director", "directors", "executive", "members", "member",
    "team", "office", "manager", "council", "finance", "governance", "nominating", "everyone", "ed",
    "vice", "co", "with", "assistance", "support", "from", "by", "mr", "ms", "mrs", "dr",
}


# ----------------------------------------------------------- speaker labels
_THANKS = re.compile(r"^\s*(?i:thanks|thank you|okay,? thanks|great,? thanks),?\s+([A-Z][a-z'’\-]+)\b(?!,?\s+(?:and|&)\b)")


_NUMBERED = re.compile(r"^\s*speaker\s*(\d+)\s*$", re.I)


def numbered_speaker(value: str) -> str:
    """'speaker 2' or 'SPEAKER2' -> 'Speaker 2'; '' for anything else (including 'Unknown Speaker')."""
    m = _NUMBERED.match(value or "")
    return f"Speaker {int(m.group(1))}" if m else ""


def _label(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).title()


def resolve_speaker_labels(transcript: str, suggest: bool = False) -> tuple[str, dict[str, str]]:
    """Replace 'Speaker 3:' with that speaker's name, when the transcript makes it unambiguous.

    Clues: the speaker gives their own name in a short turn ("Seconded, Diane Roy."), or the next
    person to speak thanks them by name ("Thanks, Sam."). All clues for a label must agree.

    suggest: also count thanks from another numbered speaker ("Speaker 1: Thanks, Sam."). Too loose to
    apply on its own, but fine as a suggestion the user sees and can change (Transcript options).
    """
    rows = [(m.group(1), m.group(2)) if (m := _LABEL_LINE.match(line)) else (None, line)
            for line in transcript.splitlines()]
    names: dict[str, set[str]] = {}
    for i, (raw_label, said) in enumerate(rows):
        if raw_label is None:
            continue
        label = _label(raw_label)
        if label.lower().startswith("unknown"):
            continue  # "Unknown Speaker" is usually several different people
        said = said.strip()
        found = _SELF_NAME.search(said)
        if found and len(said.split()) <= 12:
            names.setdefault(label, set()).add(found.group(1))
        # The next non-empty line, if a different named speaker starts by thanking someone.
        for j in range(i + 1, min(i + 3, len(rows))):
            next_text = rows[j][1].strip()
            if not next_text:
                continue
            speaker = _SPEAKER_LINE.match(next_text) if rows[j][0] is None else None
            if speaker and not _GENERIC.search(speaker.group(1)):
                thanks = _THANKS.match(speaker.group(2))
                if thanks and not _word_in(thanks.group(1), speaker.group(1)):
                    names.setdefault(label, set()).add(thanks.group(1))
            elif suggest and rows[j][0] is not None and _label(rows[j][0]) != label:
                thanks = _THANKS.match(next_text)
                # "Thanks Robert, thanks Nadia." thanks two people: no clue which one just spoke.
                first = re.split(r"[.?!]", next_text, maxsplit=1)[0]
                several = len(re.findall(r"\b(?i:thanks?|thank you|and)\s*,?\s+[A-Z][a-z]+", first)) > 1
                if thanks and not several and thanks.group(1).lower() not in _NOT_NAMES:
                    names.setdefault(label, set()).add(thanks.group(1))
            break

    # Merge a first name with a full name that starts with it ("Diane" + "Diane Roy").
    mapping = {}
    for label, found in names.items():
        full = {n for n in found if not any(o != n and o.startswith(n + " ") for o in found)}
        if len(full) == 1:
            mapping[label] = next(iter(full))
    taken = list(mapping.values())
    mapping = {k: v for k, v in mapping.items() if taken.count(v) == 1}  # two labels, one name: unsure
    if not mapping:
        return transcript, {}

    out = []
    for raw_label, said in rows:
        if raw_label is not None and _label(raw_label) in mapping:
            out.append(f"{mapping[_label(raw_label)]}: {said}")
        elif raw_label is not None:
            out.append(f"{raw_label}: {said}")
        else:
            out.append(said)
    return "\n".join(out), mapping


# ------------------------------------------------------------------ names
def _name_words(value: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z'’\-]+", value)
    return [w for w in words if w.lower() not in _ROLE_WORDS and len(w) >= 2]


def _word_in(word: str, text: str) -> bool:
    return re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text, re.I) is not None


def name_in_text(value: str, text: str) -> bool:
    """True if the value has no personal-name words (e.g. 'the Board') or one of them appears in the text."""
    words = _name_words(value)
    return not words or any(_word_in(w, text) for w in words)


def is_generic(value: str) -> bool:
    return bool(_GENERIC.search(value or ""))


NAME_UNKNOWN = "[name?]"  # shown, highlighted, where a transcript without names didn't say who it was
_NAME_TOKEN = re.compile(r"[^\W\d_][\w'’\-]*")
_CAPITAL_RUN = re.compile(r"[A-Z][\w'’\-]*(?:\s+[A-Z][\w'’\-]*)+")


def name_said(name: str, transcript: str) -> bool:
    """Is every word of this name said, together, in the transcript? A close spelling of the first
    or last word counts ("Maria Gonzales" for "Maria Gonzalez"); only part of the name does not."""
    from difflib import SequenceMatcher
    words = _NAME_TOKEN.findall(re.sub(r"^\s*the\s+", "", name or "", flags=re.I))
    if not words or is_generic(name):
        return False
    first, last = words[0].lower(), words[-1].lower()
    close = lambda a, b: SequenceMatcher(None, a, b).ratio() >= 0.75  # noqa: E731
    if len(words) < 2:
        # One word must be said as a name: capitalised ("a grace period" is not Grace). A close
        # spelling ("Marie" for "Maria") counts only mid-sentence, where a capital means a name.
        if re.search(rf"(?<!\w){re.escape(words[0])}(?!\w)", transcript):
            return True
        mid_sentence = re.findall(r"(?<=[a-z,;]\s)[A-Z][\w'’\-]*", transcript)
        from .names import close_spelling
        return any(close_spelling(w, first) for w in mid_sentence)
    together = r"[\s,]+".join(re.escape(w) for w in words)
    if re.search(rf"(?<!\w){together}(?!\w)", transcript, re.I):
        return True
    for run in _CAPITAL_RUN.finditer(transcript):
        said = run.group(0).split()
        for i in range(len(said) - len(words) + 1):
            window = [w.lower() for w in said[i:i + len(words)]]
            if ([w for w in window[1:-1]] == [w.lower() for w in words[1:-1]]
                    and ((window[0] == first and close(window[-1], last))
                         or (window[-1] == last and close(window[0], first)))):
                return True
    return False


def chair_stated(name: str, transcript: str) -> bool:
    """True if the transcript says this person chairs ("Marta will chair", "chaired by Marta",
    "Marta, our chair"). Being named early is not enough: "I'll chair" doesn't say who "I" is."""
    for word in _name_words(name):
        w = re.escape(word)
        if re.search(rf"\b{w}\b[^.?!]{{0,40}}?\b(?:will|'ll|is going to|is|has agreed to|agreed to)\s+"
                     rf"(?:be\s+)?(?:chair(?:ing)?|the chair)\b"
                     rf"|\bchair(?:ed)?\s+by\s+(?:\w+\s+)?{w}\b"
                     rf"|\b{w}\b,?\s+(?:our|the|as)\s+chair\b"
                     rf"|\b(?:our|the)\s+chair,?\s+{w}\b"
                     rf"|\bchair,\s+{w}\b", transcript):
            return True
    return False


def require_said_names(sections, info, transcript: str, allowed: list[str] | None = None,
                       listed: list[str] | None = None) -> int:
    """For transcripts that don't say who is speaking: keep a mover, seconder, action-item owner,
    chair or recorder only if that name is said in the transcript (never just in the agenda).
    Anything else, or blank, becomes [name?]. Returns how many names were replaced.

    allowed: names typed for speaker labels (always kept for that person).
    listed: the Who attended list. A full name from it counts as said when part of it is said
    ("Theo Brandt" when the transcript says "Theo"), because the list gives the rest."""
    replaced = 0

    def listed_and_said(value: str) -> bool:
        for name in listed or []:
            if value.lower() == name.strip().lower():
                return any(name_said(word, transcript) for word in _name_words(name))
        return False

    def keep(value: str) -> str:
        nonlocal replaced
        value = (value or "").strip()
        if value == NAME_UNKNOWN:
            return value
        if value and (name_said(value, transcript) or any(_same_person(value, a) for a in allowed or [])
                      or listed_and_said(value)):
            return value
        label = numbered_speaker(value)
        if label and re.search(rf"^\s*{label}\s*:", transcript, re.I | re.M):
            return label  # an unnamed speaker's label, from the transcript itself
        replaced += bool(value)
        return NAME_UNKNOWN

    info.chair, info.recorder = keep(info.chair), keep(info.recorder)
    # Without speaker names the model tends to pick whoever is named first as the chair.
    if (info.chair != NAME_UNKNOWN and not numbered_speaker(info.chair)
            and not any(_same_person(info.chair, a) for a in allowed or [])
            and not chair_stated(info.chair, transcript)):
        info.chair = NAME_UNKNOWN
        replaced += 1
    for section in sections:
        for motion in section.motions:
            motion.moved_by, motion.seconded_by = keep(motion.moved_by), keep(motion.seconded_by)
        for item in section.action_items:
            item.owner = keep(item.owner)
    return replaced


class _Lines:
    def __init__(self, transcript: str, unlabelled: bool = False):
        """One entry per non-empty line: who said it ('' if unknown) and what was said.

        unlabelled: the transcript has no speaker labels, so no line is read as "Name: text"
        ("Okay everyone, it's 7:30, I move..." is all spoken words, and nobody's name)."""
        self.speakers: list[str] = []
        self.texts: list[str] = []
        for line in transcript.splitlines():
            if not line.strip():
                continue
            match = None if unlabelled else _SPEAKER_LINE.match(line)
            if match and len(match.group(1).split()) <= 5:
                self.speakers.append(match.group(1))
                self.texts.append(match.group(2))
            else:
                self.speakers.append("")
                self.texts.append(line)

    # ---- who moved or seconded a particular motion -------------------------------------------
    def credited(self, i: int, kind: str) -> list[str]:
        """Names this turn shows moving (kind 'move') or seconding ('second') something.

        "I'd move that..." or "I'll second it." credits the speaker; in a short turn the speaker may
        add their name ("I'll move it. Marcus Bell."), which is credited instead of a 'Speaker 3' label.
        "Moved by Grace Liu" or "seconded, Diane Roy" credits the person named. A chair saying
        "there's a motion to table" or asking "a seconder?" credits nobody."""
        text = self.texts[i]
        first_person = _I_MOVE if kind == "move" else _I_SECOND
        named = _NAMED_MOVE if kind == "move" else _NAMED_SECOND
        names: list[str] = []
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if sentence.rstrip().endswith("?"):
                continue
            named_here = False
            for m in named.finditer(sentence):
                found = next(g for g in m.groups() if g)
                if found.split()[0].lower() not in _NOT_NAMES and _name_words(found):
                    names.append(found)
                    named_here = True
            if named_here:
                continue  # "Seconded by Omar Haddad" credits Omar, not the person announcing it
            if first_person.search(sentence):
                speaker = self.speakers[i]
                own = _SELF_NAME.search(text.strip()) if len(text.split()) <= 12 else None
                if own:
                    names.append(own.group(1))
                elif speaker and not is_generic(speaker):
                    names.append(speaker)
                elif numbered_speaker(speaker):  # an unnamed "Speaker 2" is kept as such
                    names.append(numbered_speaker(speaker))
        return names

    def anchors(self, motion_text: str) -> list[int]:
        """Turns that talk about this motion: those sharing the most distinctive words with it."""
        words = _motion_stems(motion_text)
        if not words:
            return []
        scores = [len(words & _motion_stems(t)) for t in self.texts]
        best = max(scores, default=0)
        if best < min(2, len(words)):
            return []
        floor = max(1, -(-best * 6 // 10))
        return [i for i, score in enumerate(scores) if score >= floor]

    def near(self, motion_text: str, before: int = 4, after: int = 5) -> list[int] | None:
        found = self.anchors(motion_text)
        if not found:
            return None
        turns: set[int] = set()
        for a in found:
            turns.update(range(max(0, a - before), min(len(self.texts), a + after + 1)))
        return sorted(turns)

    def supports_near(self, name: str, kind: str, motion_text: str) -> bool:
        """Is this person shown moving/seconding close to where the meeting dealt with this motion?

        If the motion can't be located in the transcript, any such statement in the meeting counts."""
        words = _name_words(name)
        if not words:
            return False
        turns = self.near(motion_text)
        if turns is None:
            turns = range(len(self.texts))
        label = numbered_speaker(name)
        if label:
            return any(numbered_speaker(c) == label for i in turns for c in self.credited(i, kind))
        return any(any(_word_in(w, c) for w in words) for i in turns for c in self.credited(i, kind))

    def find_mover(self, motion_text: str, not_name: str = "") -> tuple[str, int]:
        """The person who moved this motion, if one statement near it makes that plain."""
        found = self.anchors(motion_text)
        if not found:
            return "", -1
        words = _motion_stems(motion_text)
        best = max(found, key=lambda a: len(words & _motion_stems(self.texts[a])))
        for i in [best, best + 1, best + 2, best + 3, best - 1, best - 2, best - 3, best - 4]:
            if 0 <= i < len(self.texts) and self.about(i, motion_text, found):
                names = [n for n in self.credited(i, "move") if not _same_person(n, not_name)]
                if len(set(names)) == 1:
                    return names[0], i
        return "", -1

    def about(self, i: int, motion_text: str, found: list[int] | None = None) -> bool:
        """Does turn i name this motion's subject, or is it a bare "I'll move it." just after it was raised?"""
        words = _motion_stems(motion_text)
        found = self.anchors(motion_text) if found is None else found
        if words and len(words & _motion_stems(self.texts[i])) >= min(2, len(words)):
            return True
        if (i - 1) not in found:
            return False
        # "No, looked good. I'll move to approve those.": only the sentence that moves it has to be bare.
        moving = [s for s in re.split(r"(?<=[.!?])\s+", self.texts[i]) if _I_MOVE.search(s)] or [self.texts[i]]
        return any(not (_subject_stems(s) - words - {"those", "these"}) for s in moving)

    def seconded_this(self, name: str, motion_text: str) -> bool:
        """With no mover to go by: is this person shown seconding in a turn about this motion, or
        right after one?"""
        words = _name_words(name)
        found = self.anchors(motion_text)
        for i in range(len(self.texts)):
            if any(any(_word_in(w, c) for w in words) for c in self.credited(i, "second")):
                if self.about(i, motion_text, found) or (i > 0 and self.about(i - 1, motion_text, found)):
                    return True
        return False

    def find_seconder(self, after: int, mover: str) -> str:
        """The first person shown seconding in the few turns after the mover spoke."""
        for i in range(after, min(len(self.texts), after + 4)):
            names = [n for n in self.credited(i, "second") if not _same_person(n, mover)]
            if len(set(names)) == 1:
                return names[0]
            if i > after and self.credited(i, "move"):
                break  # the meeting has moved on to another motion
        return ""

    def speaker_of(self, quote: str) -> str:
        """Who said these words, if one named speaker's turn contains them."""
        found = {self.speakers[i] for i, t in enumerate(self.texts)
                 if self.speakers[i] and (not is_generic(self.speakers[i]) or numbered_speaker(self.speakers[i]))
                 and quote_supported(quote, t, 0.8)}
        return found.pop() if len(found) == 1 else ""


_I_MOVE = re.compile(r"\b(?:I|I'?ll|I'?d|I will|I would|I'?m|I am|let me|happy to|we'?d like to)\b[^.?!]{0,25}?"
                     r"\b(?:move|moving|propose|proposing|put forward|make (?:a|an|the) (?:motion|amendment))\b|\bso moved\b|^\W*(?:moved|I move)\b|\bmy motion\b", re.I)
_I_SECOND = re.compile(r"\b(?:I|I'?ll|I'?d|I will|I would|I can|I'?m happy to|happy to)\b[^.?!]{0,20}?\bsecond\b|"
                       r"^\W*(?:second(?:ed)?|I second)\b", re.I)
_NAME = r"([A-Z][a-z'’\-]+(?:\s+[A-Z][a-z'’\-]+)?)"
# "That's moved by Maria Lopez": "moved by" wins over the word before "moved" (and the same for "seconded").
_NAMED_MOVE = re.compile(rf"\b(?i:moved by)\s+{_NAME}|\b{_NAME}\s+(?:has\s+)?(?:moves|moved)\b(?!\s+by\s+[A-Z])")
_NAMED_SECOND = re.compile(rf"\b(?i:seconded(?:\s+by)?),?\s+{_NAME}|\b{_NAME}\s+(?:has\s+)?seconded\b(?!,?\s+(?:by\s+)?[A-Z])|"
                           rf"^\W*(?i:second),\s+{_NAME}")
_NOT_NAMES = {"thank", "thanks", "great", "sorry", "perfect", "good", "excellent", "wonderful", "sure", "so", "it", "its", "that", "this", "we", "he", "she", "they", "okay", "ok", "yes", "yeah", "and",
              "but", "then", "who", "motion", "moved", "seconded", "second", "already", "also", "just", "has",
              "have", "all", "everyone", "someone", "somebody", "nobody", "chair", "member", "director",
              # "That's moved by Maria Lopez": contractions are never the mover.
              "that's", "it's", "there's", "here's", "what's", "who's", "he's", "she's", "that’s", "it’s",
              "there’s", "here’s", "what’s", "who’s", "he’s", "she’s"}
_MOTION_STOP = {"that", "the", "this", "with", "from", "motion", "move", "moved", "meeting", "approve", "approved",
                "accept", "accepted", "adopt", "adopted", "board", "committee", "members", "member", "favour",
                "favor", "carried", "second", "seconded", "okay", "about", "there", "have", "will", "would",
                "could", "should", "what", "which", "been", "being", "they", "them", "their", "your", "into",
                "until", "then", "than", "just", "also", "were", "does", "like", "think", "everyone", "anyone"}


def _motion_stems(text: str) -> set[str]:
    """Distinctive word stems; 'Annual General Meeting' also gives 'agm' so it matches the short form."""
    text = text or ""
    words = re.findall(r"[a-z][a-z'’\-]+", text.lower())
    stems = {w[:5] for w in words if len(w) > 3 and w not in _MOTION_STOP}
    stems |= {w.lower() for w in re.findall(r"\b[A-Z]{2,6}\b", text) if w != "I"}
    for run in re.findall(r"(?:\b[A-Z][a-z]+(?:\s+(?:of|and|for|the)\s+|\s+)){2,}[A-Z][a-z]+|\b[A-Z][a-z]+\s+[A-Z][a-z]+\b", text):
        initials = "".join(w[0] for w in run.split() if w[0].isupper()).lower()
        if 2 <= len(initials) <= 6:
            stems.add(initials)
    return stems


def _subject_stems(text: str) -> set[str]:
    """Stems of the lower-case words only, so names and sentence starts don't count."""
    return _motion_stems(" ".join(w for w in (text or "").split() if not w[:1].isupper()))


def _same_person(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if numbered_speaker(a) or numbered_speaker(b):  # "Speaker 2" and "Speaker 3" are different people
        return numbered_speaker(a) == numbered_speaker(b)
    wa, wb = {w.lower() for w in _name_words(a)}, {w.lower() for w in _name_words(b)}
    return bool(wa & wb)


# ------------------------------------------------ sensitive matters in open session
_STAFF_MATTERS = (r"salar(?:y|ies)\s+(?:of|for)\b|pay\s+(?:raise|increase|cut)|"
                  r"[a-z]+'s (?:salary|pay|wages?|compensation)\b|salary (?:increase|raise|adjustment|cut)s?\b|discipline|disciplinary|"
                  r"terminat(?:e|ed|ion)\b|\bfired\b|\bfiring\b|dismiss(?:al|ed)\b|severance|grievance|"
                  r"performance (?:issues?|concerns?|problems?|improvement plan)|\bon probation\b|"
                  r"complaints? (?:about|against) (?:a |an |our |the )?(?:staff|employee|volunteer|coordinator|"
                  r"director|manager|executive director)")
_LEGAL_MATTERS = (r"law ?suits?|\bsu(?:e|ed|ing)\b|litigation|legal action|legal advice|"
                  r"lawyers? (?:advised|said|told|recommended|thinks|says)|lawyer's (?:advice|opinion)|"
                  r"settlement|claim against|small claims|human rights (?:complaint|tribunal|claim)")
_PERSONAL_MATTERS = (r"medical (?:condition|leave|information|records?)|diagnos(?:is|ed)|"
                     r"health (?:condition|issues?|information)|mental health (?:leave|issues?)|"
                     r"harass(?:ment|ed|ing)?|home address|personal information|"
                     r"inappropriate (?:comments?|touching|behaviou?r|conduct)|"
                     r"unwanted (?:comments?|touching|contact|advances)|"
                     r"sexual (?:harassment|comments?|misconduct|assault)|"
                     r"criminal (?:record|conviction|charges?)|convicted (?:of|for)\b|convictions? for\b|"
                     r"(?:fraud|theft|assault|prior|previous|past|impaired driving|drug) convictions?\b|"
                     r"police (?:report|check (?:came back|showed|revealed|found|flagged))")
_SENSITIVE = re.compile(rf"\b(?:{_STAFF_MATTERS}|{_LEGAL_MATTERS}|{_PERSONAL_MATTERS})", re.I)


def sensitive_matter(text: str) -> str:
    """The first words suggesting a staff, legal or personal matter that may belong in camera, or ''."""
    m = _SENSITIVE.search(text or "")
    return m.group(0) if m else ""


# ---------------------------------------------------- exact wording of motions
_SPOKEN_MOTION = re.compile(
    r"\b(?:I|I'?d|I'?ll|I will|I would|I'?m going to|let me)\s+(?:like to\s+|want to\s+)?"
    r"(?:move|propose)\s+that\s+(?P<a>[^.?!]+)|"
    r"\b(?:the|my)\s+motion\s+is\s+that\s+(?P<b>[^.?!]+)|"
    r"\bbe it (?:therefore\s+)?resolved\s+that\s+(?P<c>[^.?!]+)", re.I)
_FILLERS = re.compile(r",?\s*\b(?:um+|uh+|er|ah|you know|I think|I guess|sort of|kind of|basically|just)\b,?", re.I)
_UNCLEAR_WORDS = re.compile(r"\b(?:it|they|them|this|these|those|that one|same|above|as discussed|what \w+ said)\b",
                            re.I)
_SPELLED_NUMBER = re.compile(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
                             r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|"
                             r"sixty|seventy|eighty|ninety|hundred|thousand|million)\b", re.I)


def spoken_motions(transcript: str) -> list[str]:
    """Motions as read out ("I move that...", "be it resolved that..."), as clean "That ..." sentences.

    Wording that wouldn't stand on its own in the minutes is left out: it refers back to something
    ("that they be approved"), spells out numbers ("two thousand one hundred dollars"), or is very short."""
    found = []
    for m in _SPOKEN_MOTION.finditer(transcript or ""):
        words = next(g for g in (m.group("a"), m.group("b"), m.group("c")) if g)
        words = re.sub(r"\s+", " ", _FILLERS.sub("", words)).strip(" ,;:-")
        if len(words.split()) < 6 or _UNCLEAR_WORDS.search(words) or _SPELLED_NUMBER.search(words):
            continue
        found.append(f"That {words}.")
    return found


def use_spoken_wording(motion_text: str, spoken: list[str], body: str = "") -> str:
    """The read-out wording of this motion if one clearly matches, otherwise the minuted wording unchanged.

    body is who decides ("the board", "the committee"): "That we renew..." becomes "That the board renew...".
    If 'we' can't be replaced, the minuted wording is kept."""
    mine = _motion_stems(motion_text)
    if len(mine) < 3:
        return motion_text
    scored = []
    for candidate in spoken:
        theirs = _motion_stems(candidate)
        shared = len(mine & theirs)
        scored.append((min(shared / len(mine), shared / max(1, len(theirs))), shared, candidate))
    scored.sort(reverse=True)
    if not scored or scored[0][0] < 0.6 or scored[0][1] < 3:
        return motion_text
    if len(scored) > 1 and scored[1][0] >= scored[0][0] - 0.15 and scored[1][2] != scored[0][2]:
        return motion_text  # two read-out motions look alike: not a clear match
    best = scored[0][2]
    if re.match(r"That we\b", best):
        if not body:
            return motion_text
        best = re.sub(r"^That we\b", f"That {body}", best)
    if re.search(r"\b(?:we|our|us|I|my|me)\b", best[5:]):
        return motion_text  # still talks in the first person
    return best


# ------------------------------------------------------- conflicts of interest
_CONFLICT_CALL = re.compile(
    r"\b(?:conflicts?\s+of\s+interest|declar\w*\s+(?:of\s+)?(?:a\s+|any\s+)?(?:conflicts?|interests?)|"
    r"(?:any|any\s+other)\s+conflicts?)\b", re.I)
_CONFLICT_WORDS = re.compile(r"\b(?:conflict|interest|recuse|declar|step(?:ping)?\s+(?:out|away|back)|"
                             r"leave the (?:room|meeting|call)|abstain|sit (?:this|that) one out)", re.I)


def conflicts_asked(transcript: str) -> bool:
    """True if the transcript mentions conflicts of interest at all (the chair asking, or someone declaring)."""
    return bool(_CONFLICT_CALL.search(transcript or ""))


_DECLARED = re.compile(
    r"\bI\s+(?:need|have|want|must|should|would like|'?d like|wish)\s+to\s+declare\b|"
    r"\bI\s+(?:have|'ve got)\s+(?:a|an)\s+(?:potential\s+|possible\s+|real\s+|perceived\s+)?conflict\b|"
    r"\b(?:my|a)\s+conflict\s+(?:of interest\s+)?(?:on|with|regarding|about)\b|"
    r"\bI'?(?:ll| will| should| need to| have to)\s+recuse\b", re.I)


def check_conflicts(info, transcript: str) -> int:
    """Keep only declarations backed by the transcript: the person is named there and their words are found.

    Returns how many were removed."""
    kept = []
    for conflict in info.conflicts:
        if (not is_generic(conflict.name) and name_in_text(conflict.name, transcript)
                and conflict.quote and _CONFLICT_WORDS.search(conflict.quote)
                and quote_supported(conflict.quote, transcript)):
            kept.append(conflict)
    removed = len(info.conflicts) - len(kept)
    info.conflicts = kept
    # Someone seems to have declared one, but none could be confirmed: don't write "None were declared".
    info.conflicts_unclear = not kept and (removed > 0 or bool(_DECLARED.search(transcript or "")))
    return removed


# ------------------------------------------- agreements without a formal motion
_MOTION_WORDS = re.compile(r"\b(?:motion|moved|seconded|resolved|resolution)\b", re.I)


def agreed_without_motion(decisions: list[str], motion_texts: list[str]) -> bool:
    """True if a decision is not just a restatement of one of the section's motions.

    The writer then asks the secretary to check whether it needed a formal motion."""
    motions = [_motion_stems(m) for m in motion_texts if m.strip()]
    for decision in decisions:
        if not decision.strip() or _MOTION_WORDS.search(decision):
            continue
        stems = _motion_stems(decision)
        if not stems:
            continue
        if any(len(stems & m) >= max(2, len(stems) // 2) for m in motions):
            continue
        return True
    return False


# ------------------------------------------------------- tabled main motions
_TABLING = re.compile(r"\b(?:table|tabled|tabling|postpone|postponed|defer|deferred|refer|referred)\b", re.I)
_TABLING_WORDS = _motion_stems("table tabled tabling postpone postponed defer deferred refer referred next "
                               "january february march april june july august september october november "
                               "december month review legal")


def add_tabled_main_motions(sections, lines: "_Lines") -> int:
    """When a motion was tabled, make sure the motion it tabled is recorded too, with result 'Tabled'.

    The main motion is found in the transcript: a "move that..." statement before the tabling that
    shares at least two subject words with it."""
    from .pipeline import Motion  # avoid an import cycle at module load

    added = 0
    all_motions = [(s, m) for s in sections for m in s.motions]
    for section, motion in all_motions:
        if not _TABLING.search(motion.text) or motion.result.lower() not in ("carried", "carried unanimously"):
            continue
        subject = _motion_stems(motion.text) - _TABLING_WORDS
        if len(subject) < 2:
            continue
        others = [m for _, m in all_motions if m is not motion and not _TABLING.search(m.text)
                  and len(subject & _motion_stems(m.text)) >= 2]
        if others:
            for other in others:
                if other.result in ("", "Unclear"):
                    other.result = "Tabled"
            continue
        found = lines.anchors(motion.text)
        if not found:
            continue
        for i in range(max(found), -1, -1):
            text = lines.texts[i]
            match = re.search(r"\bmove\s+(?:that\s+)?(.+?)(?:[.!?](?:\s|$)|$)", text, re.I)
            if not match or _TABLING.search(match.group(1)) or len(subject & _motion_stems(match.group(1))) < 2:
                continue
            movers = lines.credited(i, "move")
            mover = movers[0] if len(set(movers)) == 1 else ""
            wording = match.group(1).strip().rstrip(",;")  # the mover's own words
            text = f"To {wording[3:]}." if wording.lower().startswith("to ") else f"That {wording}."
            new = Motion(text=text,
                         moved_by=mover, seconded_by=lines.find_seconder(i + 1, mover) if mover else "",
                         result="Tabled")
            section.motions.insert(section.motions.index(motion), new)
            added += 1
            break
    return added


# ------------------------------------------------- recorder, call-to-order time
_RECORDER_SELF = re.compile(r"\bI(?:'?ll| will|'?m| am)\s+(?:also\s+)?(?:be\s+)?(?:write|writing|take|taking|"
                            r"record|recording|do|doing|keep|keeping)\s+(?:up\s+)?(?:the\s+)?"
                            r"(?:notes|minutes)\b", re.I)
_RECORDER_OTHER = re.compile(rf"\b{_NAME}(?:,\s*(?:our|the)\s+[a-z ]+,)?\s+(?:is|will be)\s+(?:taking|recording|"
                             r"writing|doing|keeping)\s+(?:the\s+)?(?:notes|minutes)\b")
_START = re.compile(r"\b(?:let'?s (?:start|begin|get started|get going|get underway)|call (?:this|the) meeting to order|"
                    r"call (?:this|the) [\w ]{0,40}? to order|(?:meeting|we) (?:is|are) (?:now )?(?:called )?to order)\b", re.I)
_CLOCK_WORDS = ("twelve one two three four five six seven eight nine ten eleven").split()


def _spoken_time(text: str) -> str:
    """'it's five past twelve' -> '12:05'; 'seven-oh-four' -> '7:04'; '7:02 p.m.' -> '7:02 p.m.'."""
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*([ap]\.?m\.?)?", text, re.I)
    if m:
        return m.group(0).strip()
    hours = {w: (i if i else 12) for i, w in enumerate(_CLOCK_WORDS)}
    small = {"five": 5, "ten": 10, "quarter": 15, "twenty": 20, "twenty-five": 25, "half": 30}
    m = re.search(r"\b(five|ten|quarter|twenty(?:-five)?|half)\s+(past|after|to)\s+(" + "|".join(_CLOCK_WORDS) + r")\b",
                  text, re.I)
    if m:
        h, mins = hours[m.group(3).lower()], small[m.group(1).lower()]
        if m.group(2).lower() == "to":
            h, mins = (h - 1) or 12, 60 - mins
        return f"{h}:{mins:02d}"
    m = re.search(r"\b(" + "|".join(_CLOCK_WORDS) + r")[- ](?:oh|o)[- ](one|two|three|four|five|six|seven|eight|nine)\b",
                  text, re.I)
    if m:
        return f"{hours[m.group(1).lower()]}:{_UNITS[m.group(2).lower()]:02d}"
    m = re.search(r"\b(" + "|".join(_CLOCK_WORDS) + r")[-\s]+(ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|twenty|thirty|forty|fifty)"
                  r"(?:[- ](one|two|three|four|five|six|seven|eight|nine))?\b", text, re.I)
    if m:
        mins = _TENS.get(m.group(2).lower()) or _UNITS.get(m.group(2).lower(), 0)
        mins += _UNITS[m.group(3).lower()] if m.group(3) else 0
        return f"{hours[m.group(1).lower()]}:{mins:02d}"
    m = re.search(r"\b(" + "|".join(_CLOCK_WORDS) + r")\s+o'?clock\b", text, re.I)
    if m:
        return f"{hours[m.group(1).lower()]}:00"
    return ""


def _clock(value: str) -> str:
    """'7:22 p.m.' -> '7:22'; '19:22' -> '7:22'; '' if there is no clock time."""
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", value or "")
    return f"{int(m.group(1)) % 12 or 12}:{m.group(2)}" if m else ""


def times_said(transcript: str) -> set[str]:
    """Every clock time said in the transcript, in digits or words, as '7:20'."""
    said = set()
    for piece in re.split(r"(?<=[.!?,;])\s+|\n", transcript):
        said.update(_clock(m.group(0)) for m in re.finditer(r"\b\d{1,2}:\d{2}\b", piece))
        said.add(_clock(_spoken_time(piece)))
    said.discard("")
    return said


def drop_unsaid_times(info, transcript: str) -> int:
    """Clear a call-to-order or adjournment time that nobody said: the model sometimes writes a
    nearby time (7:22 for "seven twenty"). A cleared time is left out of the minutes."""
    said = times_said(transcript)
    dropped = 0
    for attr in ("called_to_order_time", "adjourned_time"):
        value = getattr(info, attr, "")
        if value and _clock(value) and _clock(value) not in said:
            setattr(info, attr, "")
            dropped += 1
    return dropped


def fill_recorder_and_start(info, lines: "_Lines") -> int:
    """Fill a blank recording secretary or call-to-order time from a plain statement near the start."""
    filled = 0
    opening = range(min(len(lines.texts), 8))
    if not info.recorder:
        for i in opening:
            text = lines.texts[i]
            other = _RECORDER_OTHER.search(text)
            if other and _name_words(other.group(1)):
                info.recorder, filled = other.group(1), filled + 1
                break
            if _RECORDER_SELF.search(text) and lines.speakers[i] and not is_generic(lines.speakers[i]):
                info.recorder, filled = lines.speakers[i], filled + 1
                break
    if not info.called_to_order_time:
        for i in opening:
            if not _START.search(lines.texts[i]):
                continue
            for sentence in re.split(r"(?<=[.!?,])\s+", lines.texts[i]):
                time = _spoken_time(sentence)
                if time:
                    info.called_to_order_time = time
                    return filled + 1
    return filled


# ---------------------------------------------------------------- figures
_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}
_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
    "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
    "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
    "twentieth": 20, "thirtieth": 30,
}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}


def _word_value(word: str) -> int | None:
    if word in _UNITS:
        return _UNITS[word]
    if word in _TENS:
        return _TENS[word]
    if word in _ORDINALS:
        return _ORDINALS[word]
    if "-" in word:
        a, b = word.split("-", 1)
        if a in _TENS and (b in _UNITS or b in _ORDINALS):
            return _TENS[a] + (_UNITS.get(b) or _ORDINALS.get(b) or 0)
    return None


def _numbers_in_words(text: str) -> set[int]:
    """Numbers said in words: 'nine thousand', 'twenty-one fifty' (2,150), 'twenty twenty-six' (2026)."""
    found: set[int] = set()
    tokens = re.findall(r"[a-z]+(?:-[a-z]+)?", text.lower())
    run: list[str] = []
    for token in tokens + [""]:
        if token and (_word_value(token) is not None or token in _SCALES or (token == "and" and run)):
            run.append(token)
            continue
        while run and run[-1] == "and":
            run.pop()
        if run:
            values = [_word_value(t) for t in run if t not in _SCALES and t != "and"]
            found.update(v for v in values if v is not None)
            total, current = 0, 0
            for t in run:
                if t in _SCALES:
                    current = max(current, 1) * _SCALES[t]
                    if _SCALES[t] >= 1000:
                        total, current = total + current, 0
                elif t != "and":
                    current += _word_value(t) or 0
            found.add(total + current)
            for a, b in zip(values, values[1:]):  # "twenty-one fifty", "twenty twenty-six"
                if a is not None and b is not None and 10 <= a <= 99 and 0 <= b <= 99:
                    found.add(a * 100 + b)
        run = []
    return found


def _numbers_in_digits(text: str) -> set[int]:
    found = set()
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        token = token.replace(",", "")
        try:
            value = float(token)
        except ValueError:
            continue
        found.add(int(value) if value.is_integer() else value)
    return found


def known_numbers(*texts: str) -> set:
    known: set = set()
    for text in texts:
        known |= _numbers_in_digits(text) | _numbers_in_words(text)
    # "$2.1 million" style rounding is not checked; neither are small counting numbers.
    return known


def unsupported_figures(text: str, known: set) -> list[str]:
    """Figures in the text that the transcript does not contain."""
    cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", text)  # times are checked elsewhere
    cleaned = re.sub(r"\b\d+(?:\.\d+)+(?=\s|$|[,;)])", " ", cleaned)  # agenda numbers like 4.1
    missing = []
    for token in re.findall(r"\$?\d[\d,]*(?:\.\d+)?%?", cleaned):
        bare = token.strip("$%").rstrip(".,").replace(",", "")
        try:
            value = float(bare)
        except ValueError:
            continue
        value = int(value) if value.is_integer() else value
        if value in known or (isinstance(value, int) and value <= 12):
            continue
        # The second year of "2026-2027" is often said as "twenty twenty-six, twenty-seven".
        if isinstance(value, int) and 1900 <= value <= 2100 and value % 100 in known and any(
                isinstance(k, int) and k // 100 == value // 100 and 1900 <= k <= 2100 for k in known):
            continue
        missing.append(token.rstrip(".,"))
    return missing


# Amounts that cannot be right as written, usually a speech-recognition slip:
# "340.25 cents", "$12,000 and 340 cents", "$1,200.5".
_ODD_AMOUNT = re.compile(
    r"\b\d[\d,]*\.\d+\s*cents?\b"
    r"|\band\s+(?:\d{3,}|\d+\.\d+)\s*cents?\b"
    r"|\$\d[\d,]*\.\d(?!\d)"
    r"|\$\d{1,3}(?:,\d{1,2}|,\d{4,})(?!\d)",
    re.I)


def odd_amounts(text: str) -> list[str]:
    return [m.group(0) for m in _ODD_AMOUNT.finditer(text or "")]


def flag_figures(text: str, known: set) -> tuple[str, bool]:
    if not text or CHECK_FIGURE in text or not (unsupported_figures(text, known) or odd_amounts(text)):
        return text, False
    return f"{text} {CHECK_FIGURE}", True


# ------------------------------------------------------------ evidence quotes
_STOP = {"the", "and", "that", "this", "for", "with", "you", "but", "are", "was", "have", "will", "can",
         "its", "it's", "our", "out", "all", "any", "not", "from", "they", "them", "then", "there", "what",
         "just", "yeah", "okay", "um", "uh", "like", "get", "got", "into", "also", "would", "could"}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", (text or "").lower().replace("’", "'"))


def quote_supported(quote: str, text: str, share: float = 0.6) -> bool:
    """True if the quote (more or less word for word) appears in the text."""
    q = _words(quote)
    if not q:
        return False
    content = [w for w in q if len(w) >= 3 and w not in _STOP] or q
    words = _words(text)
    if len(content) <= 2:
        return " ".join(q) in " ".join(words)
    needed = max(2, int(len(content) * share + 0.999))
    window = len(q) + 10
    content_set = set(content)
    lead = next(i for i, w in enumerate(q) if w in content_set)  # "I don't think so, but...": where its first real word is
    for start in range(0, max(1, len(words) - len(q) + 1) + lead):
        if start >= len(words):
            break
        chunk = set(words[start:start + window])
        if words[start] in content_set and len(content_set & chunk) >= needed:
            return True
    return False


def lines_around(quote: str, transcript: str) -> str:
    """The turn with these words and the few before it: they show which item it belongs to."""
    lines = [line for line in transcript.splitlines() if line.strip()]
    at = next((i for i, line in enumerate(lines) if quote_supported(quote, line, 0.8)), None)
    return "" if at is None else "\n".join(lines[max(0, at - 12):at + 1])


def commits_to_task(quote: str) -> bool:
    """Do these words take on a task ("I'll book it tomorrow"), rather than move, second or run the meeting?"""
    return bool(_COMMITMENT.search(quote)) and not _DURING_MEETING.search(quote) and not _I_MOVE.search(quote) \
        and not _I_SECOND.search(quote)


def missed_commitments(transcript: str, quotes: list[str]) -> list[tuple[str, str]]:
    """Sentences in which somebody seems to take on a task that none of these quotes covers, each with the lines around
    it: "I'll book it tomorrow", "Colm, you'll get it signed?" "Sure.", "I can check with the town." "Thank you." """
    lines = [line for line in transcript.replace("\u2019", "'").splitlines() if line.strip()]
    said = _Lines("\n".join(lines)).texts
    if len(said) != len(lines):
        return []
    quotes = [q.replace("\u2019", "'") for q in quotes if q.strip()]

    def covered(text: str) -> bool:
        return any(quote_supported(q, text) or quote_supported(text, q) for q in quotes)
    found = []
    for i, text in enumerate(said):
        reply = said[i + 1] if i + 1 < len(said) else ""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        for at, sentence in enumerate(sentences):
            last = at == len(sentences) - 1
            asked = last and _ASKS_SOMEONE.search(sentence) and _AGREES_TO_IT.search(reply) and not covered(reply)
            offered = _COMMITMENT.search(sentence) and (
                not re.search(r"\bI can\b", sentence, re.I) or (last and _THANKED.search(reply)))
            if (not asked and not offered) or _DURING_MEETING.search(sentence) or covered(sentence):
                continue
            # "Can you book it?" "Yes, I'll book it.": the request was quoted, not the answer.
            if offered and at < 2 and i and covered(said[i - 1]) and _ASKS_SOMEONE.search(said[i - 1]):
                continue
            found.append((sentence, "\n".join(lines[max(0, i - 4):i + 3])))
    return found


# --------------------------------------------------------------- vote result
_CARRIED_HINT = re.compile(r"\b(?:carried|carries|passed|passes|adopted|approved|majority (?:in favou?r|for|yes)|"
                           r"all in favou?r|none (?:opposed|against)|no one (?:opposed|against)|"
                           r"no (?:opposition|objections?|votes against))\b", re.I)
_UNANIMOUS_HINT = re.compile(r"\bunanimous(?:ly)?\b", re.I)
_DEFEATED_HINT = re.compile(r"\b(?:defeated|fails|failed|did not (?:pass|carry)|majority (?:against|opposed))\b", re.I)


# Any way of saying a motion did not pass.
_LOST = re.compile(r"\b(?:defeat\w*|fail\w*|(?:motion|vote|amendment|it|that)(?:'s| is| was| has)? (?:lost|loses|falls|dies|died|tied)|reject\w*|(?:not|never|n't|doesn't|didn't|does not|did not|isn't|is not|"
                   r"hasn't|has not) (?:been )?(?:pass\w*|carr\w*|approved|adopted|go(?:ing)? (?:ahead|through))|voted? (?:it )?down|"
                   r"turned down|opposed ha(?:s|ve) it|nays? ha(?:s|ve) it|majority (?:is |was )?(?:against|opposed)|"
                   r"tie vote|a tie|down it goes)\b", re.I)


def check_defeated(details: str, transcript: str) -> str:
    """The result to show for a motion the model called Defeated.

    "Four to one, it carries" is a pass. If nobody in the whole meeting said that anything was defeated, the word
    has nothing behind it: Carried if the vote was read out with a "carried", otherwise Unclear."""
    if _LOST.search(transcript.replace("\u2019", "'")):
        said = " ".join(_words(details))
        carried = [s for s in re.split(r"(?<=[.!?])\s+|\n", transcript) if said and len(said.split()) >= 3
                   and said in " ".join(_words(s))]
        if carried and all(_CARRIED_HINT.search(s) and not _LOST.search(s) for s in carried):
            return "Carried"
        return "Defeated"
    said = " ".join(_words(details))
    if said and any(said in " ".join(_words(s)) and _CARRIED_HINT.search(s)
                    for s in re.split(r"(?<=[.!?])\s+|\n", transcript)):
        return "Carried"
    return "Unclear"


def result_from_details(details: str) -> str:
    """A result the model wrote in vote_details but not in the result field."""
    if not details:
        return ""
    if _DEFEATED_HINT.search(details):
        return "Defeated"
    if _UNANIMOUS_HINT.search(details):
        return "Carried unanimously"
    if _CARRIED_HINT.search(details):
        return "Carried"
    return ""


# ----------------------------------------------------------------- dates
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december"]


def _month_and_day(date: str) -> tuple[int, int] | None:
    text = date.lower()
    iso = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if iso:
        return int(iso.group(2)), int(iso.group(3))
    for index, name in enumerate(_MONTHS, start=1):
        if re.search(rf"\b{name[:3]}[a-z]*\.?\b", text):
            day = re.search(rf"\b{name[:3]}[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", text) or \
                re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{name[:3]}", text)
            return (index, int(day.group(1))) if day else None
    return None


def date_supported(date: str, source: str, known: set) -> bool:
    """The year must be in the source, and the day must be said next to the month."""
    years = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", date)]
    if any(y not in known for y in years):
        return False
    month_day = _month_and_day(date)
    if month_day is None:
        return True  # e.g. "October 2026"
    month, day = month_day
    name = _MONTHS[month - 1]
    tokens = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?|\d+", source.lower())
    for i, token in enumerate(tokens):
        if token.startswith(name[:3]) and name.startswith(token[:3]) and len(token) >= 3:
            window = known_numbers(" ".join(tokens[max(0, i - 4): i + 7]))
            spoken_years = {n for n in window if isinstance(n, int) and 1900 <= n <= 2100}
            if day in window and (not years or not spoken_years or set(years) & spoken_years):
                return True
    return False


def drop_unsaid_year(due: str, quote: str) -> str:
    """"January 2026" -> "January", unless the year was said with the task: models add a year to a
    due date, and near the end of a year it is often the wrong one."""
    said = known_numbers(quote or "")
    return re.sub(r",?\s*\b(20\d\d)\b", lambda m: m.group(0) if int(m.group(1)) in said else "", due or "").strip()


_VISITOR = re.compile(r"\b(?:guests?|staff|executive director|coordinator|manager|auditor|accountant|consultant|"
                      r"presenter|visit\w*|joining us|observer)\b", re.I)


def shown_as_guest(name: str, transcript: str) -> bool:
    """True if a sentence that names this person says they are staff, a presenter or a visitor
    ("Daniel is here as our executive director"). Two people in one sentence are read apart."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n|;|\band\b(?=\s+[A-Z]\S+(?: [A-Z]\S+)? (?:is|was|will|has)\b)", transcript):
        said = re.sub(r"^\s*[^:\n]{1,60}?\s*:\s+", "", sentence)
        if _VISITOR.search(said) and any(_word_in(w, said) for w in _name_words(name)):
            return True
    return False


def is_organization(place: str, agenda_text: str, transcript: str) -> bool:
    """True if a "location" is really the organization's name: the agenda's first line, or
    "the November board meeting of the Riverside Community Food Network"."""
    place = re.sub(r"^the\s+", "", (place or "").strip(" ."), flags=re.I)
    if not place:
        return False
    title = next((line.strip(" .") for line in (agenda_text or "").splitlines() if line.strip()), "")
    return title.lower() == place.lower() or bool(
        re.search(rf"\b(?:meeting|board) of (?:the )?{re.escape(place)}\b", transcript, re.I))


# ------------------------------------------------------------- main check
def verify(minutes_sections, info, transcript: str, agenda_text: str = "",
           unlabelled: bool = False) -> dict[str, int]:
    """Apply all checks in place. Returns counts of what was changed, for logging.

    unlabelled: the transcript has no speaker labels (see transcripts.is_unlabelled)."""
    counts = {"names_removed": 0, "figures_flagged": 0, "date_removed": 0, "present_removed": 0,
              "times_removed": 0}
    lines = _Lines(transcript, unlabelled)
    source = transcript + "\n" + (agenda_text or "")
    known = known_numbers(source)

    def keep_name(value: str) -> str:
        if not value:
            return value
        if is_generic(value) or not name_in_text(value, source):
            counts["names_removed"] += 1
            return ""
        return value

    def keep_motion_name(value: str, kind: str, motion_text: str) -> str:
        if not value:
            return value
        label = numbered_speaker(value)
        if label:  # an unnamed "Speaker 2" stays only where the transcript shows them moving/seconding it
            if lines.supports_near(label, kind, motion_text):
                return label
            counts["names_removed"] += 1
            return ""
        if is_generic(value) or not name_in_text(value, source) or not lines.supports_near(value, kind, motion_text):
            counts["names_removed"] += 1
            return ""
        return value

    counts["motions_added"] = add_tabled_main_motions(minutes_sections, lines)
    counts["filled"] = 0
    for section in minutes_sections:
        for motion in section.motions:
            if motion.result in ("", "Unclear"):
                motion.result = result_from_details(motion.vote_details) or "Unclear"
            if motion.result.strip().lower() == "defeated":
                motion.result = check_defeated(motion.vote_details, transcript)
            motion.moved_by = keep_motion_name(motion.moved_by, "move", motion.text)
            motion.seconded_by = keep_motion_name(motion.seconded_by, "second", motion.text)
            if motion.seconded_by and motion.moved_by and _same_person(motion.seconded_by, motion.moved_by):
                motion.seconded_by = ""
                counts["names_removed"] += 1
            if not motion.moved_by:
                mover, at = lines.find_mover(motion.text, not_name=motion.seconded_by)
                if not mover and motion.seconded_by and not lines.seconded_this(motion.seconded_by, motion.text):
                    # The model may have given the mover as the seconder: "I'll move it" is what was said.
                    mover, at = lines.find_mover(motion.text)
                    if mover:
                        motion.seconded_by = ""
                if mover:
                    motion.moved_by = mover
                    counts["filled"] += 1
                    if not motion.seconded_by:
                        motion.seconded_by = lines.find_seconder(at + 1, mover)
                        counts["filled"] += bool(motion.seconded_by)
                elif motion.seconded_by and not lines.seconded_this(motion.seconded_by, motion.text):
                    motion.seconded_by = ""  # a seconder with no mover, who seconded something else
                    counts["names_removed"] += 1
            for attr in ("text", "vote_details"):
                value, flagged = flag_figures(getattr(motion, attr), known)
                setattr(motion, attr, value)
                counts["figures_flagged"] += flagged
        for item in section.action_items:
            if numbered_speaker(item.owner):  # "Speaker 2" only if those are their own words
                label = numbered_speaker(item.owner)
                item.owner = label if lines.speaker_of(item.quote) == label else ""
                counts["names_removed"] += not item.owner
            item.owner = keep_name(item.owner) if not numbered_speaker(item.owner) else item.owner
            if item.quote and _COMMITMENT.search(item.quote) and not _ASSIGNS.search(item.quote):
                # "I'll bring that to the board" says who will do it, whatever name the model gave.
                speaker = lines.speaker_of(item.quote)
                if speaker and not _same_person(speaker, item.owner):
                    item.owner = speaker
                    counts["filled"] += 1
            item.due = drop_unsaid_year(item.due, item.quote)
            for attr in ("task", "due"):
                value, flagged = flag_figures(getattr(item, attr), known)
                setattr(item, attr, value)
                counts["figures_flagged"] += flagged
        for name in ("decisions", "paragraphs"):
            items = []
            for text in getattr(section, name):
                text, flagged = flag_figures(text, known)
                counts["figures_flagged"] += flagged
                items.append(text)
            setattr(section, name, items)

    info.chair = keep_name(info.chair)
    info.recorder = keep_name(info.recorder)
    counts["times_removed"] += drop_unsaid_times(info, transcript)
    counts["filled"] += fill_recorder_and_start(info, lines)
    if info.date and not date_supported(info.date, source, known):
        info.date = ""
        counts["date_removed"] += 1
    return counts


def check_attendance(names: list[str], speakers: list[str], transcript: str) -> tuple[list[str], int]:
    """Keep people who spoke, or who are named in a line about attendance. Drop the rest."""
    lines = [l for l in transcript.splitlines() if _ATTEND.search(l)]
    kept, removed = [], 0
    for name in names:
        words = _name_words(name)
        spoke = any(any(_word_in(w, s) for w in words) for s in speakers)
        listed = any(any(_word_in(w, l) for w in words) for l in lines)
        if words and not is_generic(name) and (spoke or listed):
            kept.append(name)
        else:
            removed += 1
    return kept, removed
