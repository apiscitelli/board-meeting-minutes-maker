# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tidy the names people show on video calls, so each person appears once.

Display names on Zoom, Teams and Google Meet often carry more than a name:

    "FT Arlo Vance President"     tags and a job title
    "PT - Rina Patel"               a tag and a dash
    "Tess Morrow (she/her)"       pronouns
    "Jdoucet's iPhone"              a device name built from a login name

The same person can also appear under two of these, or be written differently
by the model ("Julie Dewsett" for "Julie Doucet"). This module works out a
plain name for each speaker, rewrites the transcript's speaker labels with it,
and maps other spellings of a name onto the speaker it most likely means.

Nothing here knows about any particular organization: a "tag" is any short
all-capitals word or word with digits (FT, PT, CEO, BC, L101), and job titles
come from a general list.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

# Job titles and other words that are not part of a person's name.
ROLE_WORDS = {
    "president", "vice", "vp", "past", "chair", "chairperson", "co-chair", "cochair", "treasurer", "secretary",
    "director", "executive", "manager", "coordinator", "coordinatrice", "officer", "lead", "steward", "chief",
    "rep", "representative", "liaison", "admin", "administrator", "assistant", "trustee", "member", "staff",
    "board", "committee", "volunteer", "host", "co-host", "cohost", "guest", "moderator", "facilitator",
    "organizer", "organiser", "interpreter", "minute", "minutes", "taker", "recorder", "presenter", "speaker",
    "councillor", "councilor", "mayor", "deputy", "senior", "junior", "interim", "acting", "honorary",
    "the", "of", "and", "for", "at", "to", "mr", "mrs", "ms", "miss", "dr", "prof", "rev", "hon",
}
_DEVICE = re.compile(
    r"(?:['’]s)?\s*\b(?:iphone|ipad|android|galaxy|pixel|phone|cell|mobile|laptop|computer|desktop|pc|"
    r"macbook(?:\s*(?:pro|air))?|imac|surface|chromebook|tablet)\b(?:\s*\(?\d+\)?)?",
    re.I)
_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_TOKEN_SPLIT = re.compile(r"[\s|/,;]+")


def _is_tag(token: str, all_caps_label: bool) -> bool:
    if re.search(r"\d", token):
        return True
    letters = re.sub(r"[^A-Za-z]", "", token)
    return (not all_caps_label) and letters.isupper() and len(letters) <= 5


def clean_name(label: str) -> str:
    """'FT Ola Berg Lead Coordinator L101' -> 'Ola Berg'. Returns '' if nothing name-like is left."""
    text = _PAREN.sub(" ", label or "")
    text = _DEVICE.sub(" ", text)
    raw = [t for t in _TOKEN_SPLIT.split(text) if t]
    letters = re.sub(r"[^A-Za-z]", "", "".join(raw))
    all_caps = bool(letters) and letters.isupper() and len(letters) > 5
    tokens: list[str | None] = []  # None breaks a run of name words
    for token in raw:
        parts = token.split("-")
        if len(parts) > 1 and any(_is_tag(p, all_caps) for p in parts if p):
            pieces = [p for p in parts if p]  # "PT-Noor" -> tag + "Noor"
        else:
            pieces = [token.strip("-–—.")]
        for piece in pieces:
            piece = piece.strip("-–—.'’")
            if not piece or not re.search(r"[A-Za-z]", piece):
                tokens.append(None)
            elif _is_tag(piece, all_caps) or piece.lower().strip(".") in ROLE_WORDS:
                tokens.append(None)
            else:
                tokens.append(piece.title() if all_caps else piece)
    runs: list[list[str]] = []
    current: list[str] = []
    for token in tokens + [None]:
        if token is None:
            if current:
                runs.append(current)
            current = []
        else:
            current.append(token)
    if not runs:
        return ""
    best = next((r for r in runs if len(r) >= 2), runs[0])
    name = " ".join(best[:3])
    return name[0].upper() + name[1:] if name else ""


def split_names(text: str) -> list[str]:
    """Names typed with commas or semicolons between them (Who attended)."""
    return [n.strip() for n in re.split(r"[,;\n]", text or "") if n.strip()]


def _first(name: str) -> str:
    return name.split()[0].lower()


def _last(name: str) -> str:
    return name.split()[-1].lower()


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def match_known(name: str, known: list[str]) -> str | None:
    """The known full name that this (cleaned) name most likely refers to, or None."""
    if not name:
        return None
    lower = name.lower()
    for k in known:
        if k.lower() == lower:
            return k
    full = [k for k in known if len(k.split()) >= 2]
    words = name.split()
    if len(words) == 1:
        word = lower
        candidates = [k for k in full if _first(k) == word]           # "Ola" -> "Ola Berg"
        if len(candidates) != 1:
            candidates = [k for k in full if _last(k) == word]        # "Vance" -> "Arlo Vance"
        if len(candidates) != 1:                                      # "jdoucet", "julied", "jdoucet2"
            login = re.sub(r"[^a-z]", "", word)
            candidates = [k for k in full if login in (
                _first(k)[0] + _last(k), _first(k) + _last(k), _first(k) + _last(k)[0],
                _first(k) + "." + _last(k), _last(k) + _first(k)[0])]
        return candidates[0] if len(candidates) == 1 else None
    # Same first name, surname spelled differently by speech recognition ("Dewsett" / "Doucet").
    candidates = [k for k in full if _first(k) == _first(name)]
    if len(candidates) == 1 and _similar(_last(candidates[0]), words[-1]) >= 0.5:
        return candidates[0]
    # Same surname, first name shortened ("Jules Doucet" / "Julie Doucet").
    candidates = [k for k in full if _last(k) == words[-1].lower()]
    if len(candidates) == 1 and _first(candidates[0])[0] == words[0][0].lower():
        return candidates[0]
    return None


_FULL_NAME = re.compile(r"\b([A-Z][a-z]+)\s+([A-Z][a-z'’\-]+)\b")


def _login_match(word: str, full_names: list[str]) -> str | None:
    login = re.sub(r"[^a-z]", "", word.lower())
    if len(login) < 3:
        return None
    hits = [k for k in full_names if login in (_first(k)[0] + _last(k), _first(k) + _last(k), _last(k) + _first(k)[0],
                                              _first(k) + _last(k)[0])]
    return hits[0] if len(set(hits)) == 1 else None


_GROUP_WORDS = {"committee", "board", "council", "staff", "team", "office", "members", "everyone", "group"}


def _skeleton(word: str) -> str:
    """The consonants of a name as they sound: 'Marie'/'Maria' -> 'mr', 'Jon'/'John' -> 'jn',
    'Lopes'/'Lopez' -> 'lps'. 'Marta' -> 'mrt' stays different."""
    w = word.lower().replace("ph", "f").replace("z", "s").replace("c", "k").replace("q", "k")
    w = re.sub(r"[aeiouyh'’\-]", "", w)
    return re.sub(r"(.)\1+", r"\1", w)


def close_spelling(a: str, b: str) -> bool:
    """Is one word a likely speech-recognition spelling of the other? The same word, or the same
    consonant sounds and at least 80% alike (Marie/Maria, Jon/John, but not Marta/Maria)."""
    a, b = a.lower(), b.lower()
    return a == b or (bool(_skeleton(a)) and _skeleton(a) == _skeleton(b) and _similar(a, b) >= 0.8)


def _unique(found: list[str]) -> str | None:
    found = list(dict.fromkeys(found))
    return found[0] if len(found) == 1 else None


def match_one_word(word: str, listed: list[str]) -> str | None:
    """The listed person a one-word name most likely is: the only one with that first name or
    surname, or else the only one with a close spelling of it ("Marie" for Maria Lopez, "Jon" for
    John Park: same first letter, at least 80% alike)."""
    word = (word or "").strip()
    if not word or " " in word:
        return None
    lower = word.lower()
    exact = [p for p in listed if p.lower() == lower] or [p for p in listed if lower in (_first(p), _last(p))]
    if exact:
        return _unique(exact)
    return _unique([p for p in listed if any(close_spelling(lower, part) for part in (_first(p), _last(p)))])


def to_listed(name: str, listed: list[str]) -> str:
    """A name in the minutes, spelled as in the typed Who attended list when it is clearly the
    same person. Otherwise (including committees, and anyone the list could confuse with another
    person, such as Mark Chen for Mary Chen) the name is returned unchanged."""
    value = (name or "").strip()
    if not value or not listed or value.startswith("["):
        return name
    if any(w.lower() in _GROUP_WORDS for w in value.split()):
        return name
    words = value.split()
    if len(words) == 1:
        return match_one_word(value, listed) or name
    exact = [p for p in listed if p.lower() == value.lower()]
    if exact:
        return exact[0]
    first, last = words[0].lower(), words[-1].lower()
    close = [p for p in listed if len(p.split()) >= 2
             and close_spelling(_first(p), first) and close_spelling(_last(p), last)]
    return _unique(close) or name


def canonical(name: str, known: list[str]) -> str:
    """Clean a name and, if it matches a known speaker, return that speaker's name."""
    cleaned = clean_name(name) or ""
    if not cleaned:
        return name.strip() if name else ""
    return match_known(cleaned, known) or cleaned


_LABEL = re.compile(r"^(\s*)([^:\n]{1,80}?)(\s*:\s+)(.*)$")
_NOT_SPEAKERS = re.compile(r"^(?:motion|action|note|re|subject|agenda|item|resolved|decision|date|time|"
                           r"location|present|regrets|absent|guests|attendees|q|a)$", re.I)


def speaker_labels(transcript: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in transcript.splitlines():
        match = _LABEL.match(line)
        if match and len(match.group(2).split()) <= 8 and not _NOT_SPEAKERS.match(match.group(2).strip()):
            label = match.group(2).strip()
            counts[label] = counts.get(label, 0) + 1
    return counts


def tidy_speakers(transcript: str) -> tuple[str, list[str], dict[str, str]]:
    """Rewrite speaker labels as plain names, merging labels that are the same person.

    Returns (new transcript, names of everyone who spoke, {old label: new name}).
    Generic labels ("Speaker 2", "Unknown Speaker") are left as they are.
    """
    counts = speaker_labels(transcript)
    cleaned: dict[str, str] = {}
    for label, n in counts.items():
        if n < 2 and len(counts) > 3:
            continue  # a one-off "Name:" is more likely ordinary text ("Note: ...") than a speaker
        if re.match(r"^(?:unknown\s+)?speaker(?:\s*\d+)?$|^unknown$", label, re.I):
            continue
        name = clean_name(label)
        if name:
            cleaned[label] = name

    # A login-style label ("Dkim's iPad" -> "Dkim") can match a full name said in the meeting
    # ("Daniel Kim"), when the login fits that name and no one else's.
    mentioned = list(dict.fromkeys(m.group(0) for m in _FULL_NAME.finditer(transcript)
                                   if m.group(1).lower() not in ROLE_WORDS and m.group(2).lower() not in ROLE_WORDS))
    for label, name in list(cleaned.items()):
        if len(name.split()) == 1 and not match_known(name, [n for n in cleaned.values() if n != name]):
            login = _login_match(name, mentioned)
            if login:
                cleaned[label] = login

    # Full names first, the most frequent first, so that variants map onto them.
    by_name: dict[str, int] = {}
    for label, name in cleaned.items():
        by_name[name] = by_name.get(name, 0) + counts[label]
    order = sorted(by_name, key=lambda n: (-(len(n.split()) >= 2), -by_name[n]))
    known: list[str] = []
    final: dict[str, str] = {}
    for name in order:
        target = match_known(name, known)
        if target is None:
            known.append(name)
            target = name
        final[name] = target
    mapping = {label: final[name] for label, name in cleaned.items()}

    out = []
    for line in transcript.splitlines():
        match = _LABEL.match(line)
        if match and match.group(2).strip() in mapping:
            line = f"{match.group(1)}{mapping[match.group(2).strip()]}{match.group(3)}{match.group(4)}"
        out.append(line)
    spoke = list(dict.fromkeys(mapping.values()))
    return "\n".join(out), spoke, mapping


def dedupe_names(names: list[str], known: list[str]) -> list[str]:
    """Clean each name, map it to a known speaker where possible, and drop repeats."""
    out: list[str] = []
    for name in names:
        value = canonical(name, known + out)
        if value and value.lower() not in (o.lower() for o in out):
            # "Ola" after "Ola Berg" (or the reverse) is the same person.
            same = next((i for i, o in enumerate(out) if match_known(value, [o]) or match_known(o, [value])), None)
            if same is None:
                out.append(value)
            elif len(value.split()) > len(out[same].split()):
                out[same] = value
    return out
