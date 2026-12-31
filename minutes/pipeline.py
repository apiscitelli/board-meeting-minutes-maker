# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turn transcript text (and optional agenda text) into structured minutes.

Steps:
1. If an agenda is given, ask the model for its list of items (these become the headings).
2. Split the transcript into overlapping excerpts that fit in the model's context.
3. For each excerpt, ask the model for attendance details, discussion points, motions,
   decisions and action items, filed under an agenda item (or a topic heading).
4. Without an agenda, merge similar topic headings into one final list.
5. For each heading, ask the model to write a short formal discussion summary.
6. Check names, figures and dates against the transcript (see checks.py).
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from typing import Callable

from . import checks, incamera, names, prompts, transcripts

ProgressFn = Callable[[float, str], None]


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- data model
@dataclass
class Motion:
    text: str
    moved_by: str = ""
    seconded_by: str = ""
    result: str = "Unclear"
    vote_details: str = ""


@dataclass
class ActionItem:
    task: str
    owner: str = ""
    due: str = ""
    section: str = ""
    quote: str = ""  # the transcript words where the task was taken on, when the model gave them
    confirm: bool = False  # unclear whether anyone firmly took it on: the minutes ask the secretary to check


NO_MOTION_NOTE = "[check: agreed without a formal motion]"
SENSITIVE_NOTE = "[check: sensitive matter, should this have been in camera?]"


@dataclass
class Section:
    number: str
    title: str
    key_points: list[str] = field(default_factory=list)
    motions: list[Motion] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    # Set when something was agreed without a formal motion: the writer adds a note to check it.
    check_no_motion: bool = False
    # Set when an open-session item seems to touch a staff, legal or personal matter.
    check_sensitive: bool = False

    @property
    def heading(self) -> str:
        if not self.number:
            return self.title
        # "4." for top-level items, "4.1" (no trailing dot) for sub-items
        return f"{self.number} {self.title}" if "." in self.number else f"{self.number}. {self.title}"

    def has_content(self) -> bool:
        return bool(self.key_points or self.motions or self.decisions or self.action_items)


@dataclass
class Conflict:
    name: str
    item: str = ""
    action: str = ""  # "left the meeting", "did not vote" or ""
    quote: str = ""


@dataclass
class MeetingInfo:
    date: str = ""
    location: str = ""
    chair: str = ""
    recorder: str = ""
    called_to_order_time: str = ""
    adjourned_time: str = ""
    quorum: str = ""
    present: list[str] = field(default_factory=list)
    regrets: list[str] = field(default_factory=list)
    guests: list[str] = field(default_factory=list)
    # Present was not typed and the transcript doesn't name its speakers, so the list may be incomplete.
    present_to_confirm: bool = False
    # "Speaker 1", "Speaker 2"... labels left unnamed in the transcript (noted under attendance).
    unnamed_speakers: list[str] = field(default_factory=list)
    # Declared conflicts of interest, and whether the chair asked for declarations at all.
    conflicts: list[Conflict] = field(default_factory=list)
    conflicts_asked: bool = False
    conflicts_unclear: bool = False
    # Said when no in-camera session was found, so that a missed one is never silent.
    in_camera_note: str = ""


@dataclass
class Minutes:
    org_name: str
    meeting_type: str
    info: MeetingInfo
    sections: list[Section]
    used_agenda: bool
    model: str = ""
    # In-camera sections for a separate, confidential document (empty unless that setting is on).
    in_camera_sections: list[Section] = field(default_factory=list)
    # The board never clearly returned to open session, so the meeting ended in camera: the regular
    # minutes get no Adjournment item of their own (it is in the in-camera write-up).
    ended_in_camera: bool = False
    # An in-camera session was found in the transcript (whatever the in-camera setting): the
    # "Minutes ready" message warns that the transcript holds that discussion word for word.
    had_in_camera: bool = False

    def all_action_items(self) -> list[ActionItem]:
        return [a for s in self.sections for a in s.action_items]


@dataclass
class Settings:
    org_name: str = ""
    meeting_type: str = "Board of Directors Meeting"
    meeting_date: str = ""
    location: str = ""
    terms: str = ""  # names the organization uses (people, organizations, places), for correct spelling
    acronyms: str = ""  # acronyms, optionally with their meaning: "MLS = Maplewood Literacy Society"
    chunk_words: int = 1800
    overlap_words: int = 150
    in_camera: str = "brief"  # how in-camera sessions are written: "normal", "brief" or "motions"
    in_camera_separate: bool = False  # put them in a separate, confidential document
    # True for a transcript with no speaker labels (Vibe's default .txt). None: the pipeline decides
    # (transcripts.is_unlabelled); the command line can force it (--unlabelled) for testing.
    unlabelled: bool | None = None
    # Who attended, typed for this meeting only (never saved). It sets Present and fixes spellings.
    attendees: list[str] = field(default_factory=list)
    # Names typed for "Speaker 1", "Speaker 2"... ({"Speaker 1": "Maria Lopez"}), for this meeting only.
    speaker_names: dict[str, str] = field(default_factory=dict)


# ------------------------------------------------------------------ pipeline
def generate_minutes(
    client,
    transcript: str,
    agenda: str | None,
    settings: Settings,
    progress: ProgressFn | None = None,
    cancel: threading.Event | None = None,
) -> Minutes:
    progress = progress or (lambda fraction, message: None)

    def check_cancel():
        if cancel is not None and cancel.is_set():
            raise Cancelled()

    kind_before = transcripts.label_kind(transcript)
    typed_labels = {checks.numbered_speaker(k) for k, v in settings.speaker_names.items() if v.strip()}
    transcript = name_speakers(transcript, settings.speaker_names)
    typed_names = [v.strip() for v in settings.speaker_names.values() if v.strip()]
    kind = transcripts.label_kind(transcript)
    unlabelled = kind == "none" if settings.unlabelled is None else settings.unlabelled
    # Names are used only when said aloud if nobody is named as a speaker: no labels at all, or
    # only "Speaker 1", "Speaker 2"... (forcing --labelled turns this off). Naming some of the
    # speakers keeps the rule for the rest; naming them all makes it a labelled transcript.
    all_typed = bool(typed_labels) and not speaker_label_summary(transcript)
    names_said_only = unlabelled or (kind_before == "speakers" and settings.unlabelled is None and not all_typed)
    # Carried in this run's own copy of the settings, so every later step uses the same decision
    # (the caller's settings are not changed: the next meeting is decided afresh).
    settings = replace(settings, unlabelled=unlabelled)
    if unlabelled:
        # No speaker labels: join the pieces into one sentence per line, and never read a phrase
        # before a colon ("Okay everyone, it's 7:30", "The motion reads: ...") as a person.
        transcript = transcripts.join_pieces(transcript)
        speakers: list[str] = []
    else:
        # "Speaker 3: Seconded, Diane Roy." -> "Diane Roy: Seconded, Diane Roy."
        transcript, _ = checks.resolve_speaker_labels(transcript)
        # "FT Ola Berg Lead Coordinator L101:" -> "Ola Berg:"; one name per person.
        transcript, speakers, _ = names.tidy_speakers(transcript)
        if not speakers:
            speakers = detect_speakers(transcript)
    names_note = prompts.known_names_note(speakers, settings.terms, settings.acronyms)
    attendees = names.dedupe_names([a for a in settings.attendees if a.strip()], [])
    if attendees:
        names_note = prompts.attendees_note(attendees) + names_note
    if names_said_only:
        names_note = prompts.NAMES_SAID_ONLY_NOTE + names_note
    agenda_sections: list[Section] = []
    agenda_date = ""
    if agenda and agenda.strip():
        progress(0.01, "Reading the agenda...")
        agenda_sections, agenda_date = parse_agenda_and_date(client, agenda)
        progress(0.04, f"Found {len(agenda_sections)} agenda items.")
    use_agenda = bool(agenda_sections)

    # In-camera sessions are always looked for. Unless they are to be written like any other item,
    # in the same document, they are taken out and written up on their own, at the chosen level.
    level = settings.in_camera if settings.in_camera in incamera.LEVELS else "brief"
    # One sentence per line, so private words said in the same turn as "we're in camera now" stay private.
    sentences = incamera.by_sentence(transcript)
    detection = incamera.find_sessions(sentences, [s.title for s in agenda_sections],
                                       [s.number for s in agenda_sections])
    for session in detection.sessions:
        when = (f": {session.start_time}" + (f" to {session.end_time}" if session.end_time else "")
                if session.start_time else "")
        progress(0.04, f"In-camera session found{when}." + ("" if session.clear else
                                                             " Its end is unclear; check what is included."))
    if detection.unclear and not detection.sessions:
        progress(0.04, "There may have been an in-camera session, but the transcript doesn't show where.")
    elif detection.unclear:
        progress(0.04, "It isn't clear where an in-camera session starts or ends. Check the regular minutes for "
                       "anything confidential before you share them.")
    if settings.in_camera_separate and not detection.sessions:
        progress(0.04, "No in-camera (closed or private) session was found, so there will be no separate "
                       "confidential document.")
    handle_in_camera = bool(detection.sessions) and (level != "normal" or settings.in_camera_separate)
    open_transcript, in_camera_parts = (incamera.split(sentences, detection.sessions) if handle_in_camera
                                        else (transcript, []))
    chunks = split_into_chunks(open_transcript, settings.chunk_words, settings.overlap_words)
    ended_in_camera = handle_in_camera and any(x.no_return for x in detection.sessions)
    # The open-session transcript is read against the open-session agenda items only: the in-camera
    # item, its sub-items and (if the board never came back to open session) everything after it are
    # left out, so nothing from open session can be filed under them, and nothing is written for them.
    full_agenda = agenda_sections
    if handle_in_camera:
        agenda_sections = _open_agenda(agenda_sections, ended_in_camera)

    # Rough share of the progress bar: extraction 70%, summaries 25%.
    info = MeetingInfo()
    if not detection.sessions and not detection.unclear:
        info.in_camera_note = incamera.NONE_FOUND
    raw_sections: list[tuple[str, dict]] = []  # (agenda_item reference, section dict)
    previous = ""
    agenda_list = "\n".join(f"{s.number}. {s.title}" for s in agenda_sections)
    agenda_numbers = [s.number for s in agenda_sections]
    chunk_schema = prompts.chunk_schema_for_agenda(agenda_numbers) if use_agenda else prompts.CHUNK_SCHEMA
    example_number = next((n for n in agenda_numbers if "." in n), agenda_numbers[1] if len(agenda_numbers) > 1
                          else (agenda_numbers[0] if agenda_numbers else "2"))
    for index, (context, excerpt) in enumerate(chunks, start=1):
        check_cancel()
        progress(0.05 + 0.65 * (index - 1) / len(chunks),
                 f"Reading transcript part {index} of {len(chunks)}...")
        if use_agenda:
            user = prompts.chunk_prompt_with_agenda(agenda_list, previous, context, excerpt, example_number,
                                                    names_note)
        else:
            user = prompts.chunk_prompt_no_agenda(previous, context, excerpt, names_note)
        try:
            result = client.chat_json(prompts.SYSTEM, user, chunk_schema)
        except ValueError as exc:
            progress(0.05 + 0.65 * index / len(chunks),
                     f"  Warning: could not read the model's answer for part {index} ({exc}); skipping it.")
            continue
        if getattr(client, "last_salvaged", False):
            progress(0.05 + 0.65 * index / len(chunks),
                     f"  Warning: the AI started repeating itself on part {index}. Kept what it wrote "
                     "before that; check this part of the minutes against the transcript.")
        merge_info(info, result.get("meeting_info") or {})
        chunk_sections: list[dict] = []
        for sec in result.get("sections") or []:
            if not isinstance(sec, dict):
                continue
            # An action item must quote the words where someone took it on.
            # Ideas and suggestions ("we should...") that nobody took on are not action items.
            sec["action_items"] = [a for a in sec.get("action_items") or []
                                   if isinstance(a, dict) and checks.quote_supported(
                                       str(a.get("quote", "")), context + "\n" + excerpt)
                                   and _keep_action(a)]
            ref = str(sec.get("agenda_item", "")).strip()
            raw_sections.append((ref, sec))
            chunk_sections.append(sec)
            if ref:
                previous = ref if not use_agenda else _describe_item(ref, agenda_sections)
        for sec in chunk_sections:
            sec["action_items"] = [a for a in sec["action_items"] if not _is_meeting_business(a, chunk_sections)]
        _add_separate_actions(client, context, excerpt, names_note, chunk_sections)

    check_cancel()
    if use_agenda:
        sections = _file_under_agenda(raw_sections, agenda_sections)
        if handle_in_camera:  # put the in-camera agenda item back, empty, where it belongs
            _restore_in_camera_items(sections, full_agenda)
    else:
        progress(0.71, "Organizing topics into headings...")
        sections = _consolidate_topics(client, raw_sections, len(transcript.split()))
    _dedupe_across_sections(sections)

    # Attendance: keep people who spoke or who are named in a line about attendance;
    # people named as speakers in the transcript ("Maria Lopez: ...") count as present.
    if not attendees:
        info.present, _ = checks.check_attendance(info.present, speakers, transcript)
    info.present = names.dedupe_names(speakers + info.present, speakers)
    info.regrets = names.dedupe_names(
        [n for n in info.regrets if not checks.is_generic(n) and checks.name_in_text(n, transcript)], speakers)
    info.guests = names.dedupe_names(
        [n for n in info.guests if not checks.is_generic(n) and checks.name_in_text(n, transcript)], speakers)
    # Someone who spoke is a guest only if the transcript says so: models sometimes call the whole board guests.
    info.guests = [g for g in info.guests if g not in speakers or checks.shown_as_guest(g, transcript)]
    info.present = [p for p in info.present
                    if not _name_in(p, info.regrets) and not _name_in(p, info.guests)]
    if attendees:
        _use_attendees(info, attendees, speakers)
    elif names_said_only:
        info.present_to_confirm = True
    info.present = [p for p in info.present if not checks.is_generic(p)]  # "Speaker 2" is never an attendee
    info.unnamed_speakers = [row["label"] for row in speaker_label_summary(transcript)]
    if agenda_date:
        info.date = agenda_date  # the agenda's date beats one guessed from a transcript title

    # Write a formal summary for each heading.
    source = source_stems(open_transcript + "\n" + (agenda or ""))
    to_summarize = [s for s in sections if s.key_points or s.decisions]
    for index, section in enumerate(to_summarize, start=1):
        check_cancel()
        progress(0.73 + 0.25 * (index - 1) / max(1, len(to_summarize)),
                 f"Writing section {index} of {len(to_summarize)}: {section.title}")
        notes = "\n".join(f"- {p}" for p in section.key_points)
        if section.decisions:
            notes += "\nDecisions:\n" + "\n".join(f"- {d}" for d in section.decisions)
        routine = is_routine(section.title)
        try:
            reply = client.chat_json(prompts.SYSTEM,
                                     prompts.summary_prompt(section.title, notes, len(section.key_points), routine),
                                     prompts.SUMMARY_SCHEMA)
            paragraphs = [str(p).strip() for p in reply.get("paragraphs") or [] if str(p).strip()]
        except ValueError:
            reply, paragraphs = None, []
        if any(_is_run_on(p) for p in paragraphs):
            # Now and then a small model writes with no capitals or full stops. Asked again, it writes properly.
            try:
                again = client.chat_json(prompts.SYSTEM, prompts.summary_prompt(section.title, notes, len(
                    section.key_points), routine) + "\n\nWrite proper sentences, each with a capital letter and a full stop.",
                    prompts.SUMMARY_SCHEMA)
                better = [str(p).strip() for p in again.get("paragraphs") or [] if str(p).strip()]
            except ValueError:
                better = []
            if not better or any(_is_run_on(p) for p in better):
                better = [" ".join(_sentence(p[:1].upper() + p[1:]) for p in section.key_points)]
            paragraphs = better
        paragraphs = tidy_summary(paragraphs, section, source)
        if not paragraphs and not (reply is not None and (routine or section.motions)):
            # No usable summary: fall back to the notes (tidied the same way).
            paragraphs = tidy_summary([" ".join(_sentence(p) for p in section.key_points)], section, source)
        section.paragraphs = paragraphs

    in_camera_sections: list[Section] = []
    if handle_in_camera:
        for index, (session, part) in enumerate(zip(detection.sessions, in_camera_parts), start=1):
            check_cancel()
            progress(0.98, f"Writing in-camera session {index} of {len(detection.sessions)}...")
            in_camera_sections.append(_in_camera_section(client, part, session, level, names_note, speakers))
        placed: list[tuple[Section, object]] = []
        if settings.in_camera_separate:
            for session, section in zip(detection.sessions, in_camera_sections):
                marker = Section(number="", title=incamera.TITLE,
                                 paragraphs=[incamera.open_session_sentence(session)])
                _place_in_camera(sections, marker, session.ends_meeting)
                placed.append((marker, session))
        else:
            for session, section in zip(detection.sessions, in_camera_sections):
                _place_in_camera(sections, section, session.ends_meeting)
                placed.append((section, session))
            in_camera_sections = []
        _drop_in_camera_items(sections, placed)
    if detection.unclear and (level != "normal" or settings.in_camera_separate):
        # Private words may be in the open part, or open ones in the in-camera part: say so where the secretary looks.
        written = next((s for s in sections if incamera.is_in_camera_title(s.title)), None) if handle_in_camera else None
        if written is not None:
            written.paragraphs.append(incamera.UNCLEAR_NOTE)
        else:
            _place_in_camera(sections, Section(number="", title=incamera.TITLE, paragraphs=[incamera.UNCLEAR_NOTE]))

    progress(0.99, "Checking names, figures and dates against the transcript...")
    _use_known_names(sections + in_camera_sections, info, speakers)
    # Motions read out word for word ("I move that...") keep the words that were said.
    spoken = checks.spoken_motions(transcript)
    if spoken:
        body = decision_body(settings.meeting_type)
        exact = 0
        for section in sections + in_camera_sections:
            if any(re.search(r"\bamend", m.text, re.I) for m in section.motions):
                continue  # the read-out wording may be from before an amendment
            for motion in section.motions:
                wording = checks.use_spoken_wording(motion.text, spoken, body)
                exact += wording != motion.text
                motion.text = wording
        if exact:
            progress(0.99, f"  Used the exact read-out wording for {exact} motion(s).")
    counts = checks.verify(sections + in_camera_sections, info, transcript, agenda or "", unlabelled=settings.unlabelled)
    if names_said_only:
        unsaid = checks.require_said_names(sections + in_camera_sections, info, transcript, typed_names,
                                           attendees)
        if unsaid:
            progress(0.99, f"  Replaced {unsaid} name(s) that the transcript didn't say with {checks.NAME_UNKNOWN}.")
    if attendees:
        _spell_as_listed(sections + in_camera_sections, info, attendees, speakers)
    # Conflicts come from the open session only (in-camera parts are never sent to the model as open text).
    info.conflicts_asked = checks.conflicts_asked(open_transcript)
    dropped = checks.check_conflicts(info, open_transcript)
    if dropped:
        progress(0.99, f"  Left out {dropped} conflict of interest declaration(s) not found in the transcript.")
    no_motion = 0
    for section in sections + in_camera_sections:
        section.check_no_motion = (not (is_call_to_order(section.title) or is_adjournment(section.title))
                                   and checks.agreed_without_motion(section.decisions,
                                                                    [m.text for m in section.motions]))
        no_motion += section.check_no_motion
    if no_motion:
        progress(0.99, f"  Marked {no_motion} section(s) {NO_MOTION_NOTE}: something was agreed "
                       "without a formal motion.")
    sensitive = 0
    for section in sections:  # open session only: in-camera parts are already private
        if incamera.is_in_camera_title(section.title):
            continue
        text = "\n".join(section.key_points + section.paragraphs + section.decisions
                         + [m.text for m in section.motions] + [a.task for a in section.action_items])
        section.check_sensitive = bool(checks.sensitive_matter(text))
        sensitive += section.check_sensitive
    if sensitive:
        progress(0.99, f"  Marked {sensitive} section(s) {SENSITIVE_NOTE}")
    to_confirm = sum(1 for s in sections for a in s.action_items if a.confirm)
    if to_confirm:
        progress(0.99, f"  Marked {to_confirm} action item(s) [confirm action item]: it was not clear "
                       "that anyone firmly took them on.")
    if counts["names_removed"] or counts["figures_flagged"] or counts["date_removed"]:
        progress(0.99, f"  Left {counts['names_removed'] + counts['date_removed']} unsupported name(s) or date(s) "
                       f"as [to be confirmed]; marked {counts['figures_flagged']} figure(s) to check.")
    if counts.get("times_removed"):
        progress(0.99, f"  Left out {counts['times_removed']} meeting time(s) that nobody said in the transcript.")
    if settings.meeting_date.strip():
        info.date = settings.meeting_date.strip()
    if checks.is_organization(info.location, agenda or "", transcript):
        info.location = ""
    if settings.location.strip():
        info.location = settings.location.strip()

    for section in sections + in_camera_sections:
        for item in section.action_items:
            item.section = section.heading

    progress(1.0, "Minutes are ready.")
    return Minutes(
        org_name=settings.org_name.strip(),
        meeting_type=settings.meeting_type.strip() or "Board of Directors Meeting",
        info=info,
        sections=sections,
        used_agenda=use_agenda,
        model=getattr(client, "model", ""),
        in_camera_sections=in_camera_sections,
        ended_in_camera=ended_in_camera,
        had_in_camera=bool(detection.sessions),
    )


_SPEAKER_LABEL = re.compile(r"^(\s*)(speaker\s*\d+)(\s*:)", re.I | re.M)


def name_speakers(transcript: str, speaker_names: dict[str, str]) -> str:
    """Replace each "Speaker N:" label that has a typed name. A blank name keeps the label."""
    typed = {checks.numbered_speaker(k): v.strip() for k, v in (speaker_names or {}).items()
             if checks.numbered_speaker(k) and v and v.strip()}
    if not typed:
        return transcript
    return _SPEAKER_LABEL.sub(lambda m: m.group(1) + typed.get(checks.numbered_speaker(m.group(2)), m.group(2))
                              + m.group(3), transcript)


def speaker_label_summary(transcript: str) -> list[dict]:
    """For each "Speaker N" label, in the order they first speak: how often they spoke, the first
    words of their first line (to help recognise them), and a name the transcript suggests
    ("Thanks, Sam." right after they spoke), or ''. Transcript options shows this (T7a)."""
    _, suggested = checks.resolve_speaker_labels(transcript, suggest=True)
    suggested = {checks.numbered_speaker(k): v for k, v in suggested.items() if checks.numbered_speaker(k)}
    rows: dict[str, dict] = {}
    for line in transcript.splitlines():
        m = _SPEAKER_LABEL.match(line)
        if not m:
            continue
        label = checks.numbered_speaker(m.group(2))
        row = rows.setdefault(label, {"label": label, "turns": 0, "first_words": "",
                                      "suggested": suggested.get(label, "")})
        row["turns"] += 1
        if not row["first_words"]:
            words = line[m.end():].split()
            row["first_words"] = " ".join(words[:8]) + (" ..." if len(words) > 8 else "")
    return list(rows.values())


def _use_attendees(info: MeetingInfo, attendees: list[str], speakers: list[str]) -> None:
    """The typed Who attended list sets Present. A listed person heard sending regrets moves to
    Regrets; a speaker who isn't on the list stays, marked to be confirmed."""
    regrets = [names.to_listed(r, attendees) for r in info.regrets]
    info.regrets = names.dedupe_names(regrets, attendees)
    present = [a for a in attendees if not _name_in(a, info.regrets)]
    for speaker in speakers:
        if (not checks.is_generic(speaker) and speaker not in attendees
                and names.to_listed(speaker, attendees) not in attendees
                and not _name_in(speaker, info.regrets) and not _name_in(speaker, info.guests)):
            present.append(f"{speaker} [to be confirmed]")
    info.present = present
    info.guests = [g for g in (names.to_listed(g, attendees) for g in info.guests) if g not in present]


def _spell_as_listed(sections: list[Section], info: MeetingInfo, attendees: list[str],
                     speakers: list[str]) -> None:
    """Spell names as in the typed list when they are clearly the same person. Only spellings
    change: a [name?] stays, so a typed name never stands in for one that wasn't said, and a
    name the transcript gives as a speaker label is left as it is."""
    labels = {s.lower() for s in speakers}
    fix = lambda name: (names.to_listed(name, attendees)  # noqa: E731
                        if name and not name.startswith("[") and name.lower() not in labels else name)
    info.chair, info.recorder = fix(info.chair), fix(info.recorder)
    for section in sections:
        for motion in section.motions:
            motion.moved_by, motion.seconded_by = fix(motion.moved_by), fix(motion.seconded_by)
        for item in section.action_items:
            item.owner = fix(item.owner)


def _in_camera_section(client, excerpt: str, session, level: str, names_note: str,
                       speakers: list[str]) -> Section:
    """Write up one in-camera session at the chosen level. The level is enforced here, in code."""
    section = Section(number="", title=incamera.TITLE)
    data = {}
    if excerpt.strip():  # nothing to read if the recording was paused during the session
        try:
            data = client.chat_json(prompts.SYSTEM, prompts.in_camera_prompt(excerpt, names_note),
                                    prompts._in_camera_schema())
        except ValueError:
            data = {}
    data["action_items"] = [a for a in data.get("action_items") or []
                            if isinstance(a, dict) and checks.quote_supported(str(a.get("quote", "")), excerpt)
                            and _keep_action(a) and not _is_meeting_business(a, [data])]
    if level != "motions" and excerpt.strip():
        _add_missed_actions(client, excerpt, names_note, [data])
    _add_content(section, data)
    if level == "normal" and section.key_points:
        notes = "\n".join(f"- {p}" for p in section.key_points)
        try:
            reply = client.chat_json(prompts.SYSTEM, prompts.summary_prompt(section.title, notes,
                                                                            len(section.key_points)),
                                     prompts.SUMMARY_SCHEMA)
            paragraphs = [str(p).strip() for p in reply.get("paragraphs") or [] if str(p).strip()]
        except ValueError:
            paragraphs = []
        source = source_stems(excerpt)
        section.paragraphs = tidy_summary(paragraphs, section, source) or tidy_summary(
            [" ".join(_sentence(p) for p in section.key_points)], section, source)
    _dedupe(section)
    incamera.apply_level(section, level, session, str(data.get("topic", "")), speakers)
    return section


def _open_agenda(agenda: list[Section], ended_in_camera: bool) -> list[Section]:
    """The agenda items dealt with in open session."""
    out: list[Section] = []
    closed_prefix = None
    for item in agenda:
        if incamera.is_in_camera_title(item.title):
            closed_prefix = f"{item.number}." if item.number else ""
            if ended_in_camera:
                break
            continue
        if closed_prefix and item.number.startswith(closed_prefix):
            continue
        out.append(item)
    return out


def _restore_in_camera_items(sections: list[Section], full_agenda: list[Section]) -> None:
    """Add the (first) in-camera agenda item back, empty, in its agenda position."""
    order = [a.number for a in full_agenda]
    for item in full_agenda:
        if not incamera.is_in_camera_title(item.title):
            continue
        slot = Section(number=item.number, title=item.title)
        mine = order.index(item.number) if item.number in order else len(order)
        at = next((i for i, x in enumerate(sections) if x.number in order and order.index(x.number) > mine),
                  len(sections))
        sections.insert(at, slot)
        return


def _drop_in_camera_items(sections: list[Section], placed: list) -> None:
    """Take out of the regular minutes the agenda items that were dealt with in camera: the
    in-camera item's sub-items (5.1, 5.2 under "5. In Camera"), and, when the board never clearly
    returned to open session, every item after it. Their content is in the in-camera write-up."""
    for section, session in placed:
        if section not in sections:
            continue
        at = sections.index(section)
        prefix = f"{section.number}." if section.number else None
        keep = []
        for i, s in enumerate(sections):
            sub_item = prefix is not None and s.number.startswith(prefix)
            after = getattr(session, "no_return", False) and i > at
            if s is section or not (sub_item or after):
                keep.append(s)
        sections[:] = keep


# "move in camera"; small models also write "move into camera" or "into camera mode".
_GOING_IN = re.compile(incamera.MENTION.pattern + r"|\b(?:move|moves|moved|moving|go|goes|going|went)\s+into\s+camera\b", re.I)


def _place_in_camera(sections: list[Section], new: Section, ends_meeting: bool = False) -> None:
    """Put an in-camera section where it happened: on the agenda's in-camera item if there is one,
    otherwise after the item where the board moved in camera, otherwise before the adjournment
    (or after it, when the closed session came at the end of the meeting)."""
    slot = next((s for s in sections if incamera.is_in_camera_title(s.title)
                 and not getattr(s, "_in_camera_done", False)), None)
    new._in_camera_done = True
    if slot is not None:
        new.number, new.title = slot.number, slot.title
        # The motion to go in camera is open-session business: keep it with the in-camera item.
        going_in = _take_going_in_motions(sections, keep=slot)
        new.motions = going_in + slot.motions + [m for m in new.motions if m not in slot.motions]
        sections[sections.index(slot)] = new
        return
    if ends_meeting:
        if not any(is_adjournment(s.title) for s in sections):
            sections.append(Section(number="", title="Adjournment"))
        last = max(i for i, s in enumerate(sections) if is_adjournment(s.title))
        sections.insert(last + 1, new)
        return
    after = next((i for i, s in enumerate(sections) if any(_GOING_IN.search(m.text) for m in s.motions)), None)
    if after is not None:
        holder = sections[after]
        new.motions = _take_going_in_motions(sections) + new.motions
        if holder not in sections:  # it held nothing but the motion to go in camera: the in-camera item replaces it
            sections.insert(after, new)
            return
        sections.insert(sections.index(holder) + 1, new)
        return
    after = next((i for i, s in enumerate(sections) if is_adjournment(s.title)), len(sections)) - 1
    sections.insert(after + 1, new)


def _take_going_in_motions(sections: list[Section], keep: Section | None = None) -> list:
    """Remove the motion(s) to go in camera from the sections and return them. A heading the model made up
    (no agenda number) that held nothing else, e.g. "Other Business: the motion was accepted", is removed."""
    taken = []
    for other in list(sections):
        if other is keep:
            continue
        moved = [m for m in other.motions if _GOING_IN.search(m.text)]
        if not moved:
            continue
        other.motions = [m for m in other.motions if m not in moved]
        taken += moved
        if not other.number and not other.motions and not other.action_items:
            sections.remove(other)
    return taken


# -------------------------------------------------------------------- agenda
_AGENDA_LINE = re.compile(r"^\s*((?:\d+(?:\.\d+)*)|[A-Za-z]|[IVXivx]{1,5})[.)]\s+(\S.*)$")


def parse_agenda(client, agenda_text: str) -> list[Section]:
    return parse_agenda_and_date(client, agenda_text)[0]


_DATE_IN_TEXT = re.compile(
    r"\b(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b")


def parse_agenda_and_date(client, agenda_text: str) -> tuple[list[Section], str]:
    items: list[tuple[str, str]] = []
    date = ""
    header = "\n".join(agenda_text.splitlines()[:8])
    match = _DATE_IN_TEXT.search(header)
    if match:
        date = match.group(0).strip()
    try:
        reply = client.chat_json(prompts.SYSTEM, prompts.agenda_prompt(agenda_text), prompts.AGENDA_SCHEMA)
        model_date = str(reply.get("meeting_date") or "").strip()
        if not date and model_date and re.search(r"\d", model_date) and model_date in agenda_text:
            date = model_date
        for item in reply.get("items") or []:
            if isinstance(item, dict) and str(item.get("title", "")).strip():
                items.append((str(item.get("number", "")).strip().rstrip("."),
                              str(item["title"]).strip()))
    except ValueError:
        items = []
    if not items:  # fall back to reading numbered lines
        for line in agenda_text.splitlines():
            match = _AGENDA_LINE.match(line)
            if match:
                title = re.split(r"\s[-–—]\s|\s{2,}|\t", match.group(2))[0].strip()
                items.append((match.group(1), title))
    if not items:
        items = [("", line.strip("-•* ").strip()) for line in agenda_text.splitlines()
                 if 2 < len(line.strip("-•* ").strip()) < 90]

    numbers = [n for n, _ in items]
    if any(not n for n in numbers) or len(set(numbers)) != len(numbers):
        items = [(str(i), title) for i, (_, title) in enumerate(items, start=1)]
    return [Section(number=n, title=t) for n, t in items], date


def _normalize_ref(ref: str) -> str:
    ref = ref.strip().lower()
    ref = re.sub(r"^(agenda\s+)?item\s*", "", ref)
    return ref.rstrip(".").strip()


def _match_agenda(ref: str, agenda: list[Section]) -> Section | None:
    norm = _normalize_ref(ref)
    if not norm or norm == "other":
        return None
    for section in agenda:
        if section.number.lower() == norm:
            return section
    # A sub-item that isn't on the agenda ("2.1" when the agenda only has "2"): use its parent.
    parent = re.match(r"^(\d+)\.\d+$", norm)
    if parent:
        for section in agenda:
            if section.number.lower() == parent.group(1):
                return section
    # "4.2 Treasurer's report" or just the title
    head = norm.split()[0].rstrip(".:")
    for section in agenda:
        if section.number.lower() == head:
            return section
    for section in agenda:
        title = section.title.lower()
        if norm in title or title in norm:
            return section
    return None


def _describe_item(ref: str, agenda: list[Section]) -> str:
    section = _match_agenda(ref, agenda)
    return section.heading if section else "Other business"


_TITLE_STOPWORDS = {"the", "of", "and", "a", "an", "for", "to", "on", "in", "report", "reports", "item",
                    "approval", "new", "business", "other", "update", "review", "s"}


def _title_words(text: str) -> set[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if w not in _TITLE_STOPWORDS}


def _best_sub_item(parent: Section, sections: list[Section], data: dict) -> Section:
    """The model chose '5' but the agenda has '5.1 Office Lease Renewal': pick the sub-item the content matches."""
    children = [s for s in sections if s.number.startswith(parent.number + ".")] if parent.number else []
    if not children:
        return parent
    parts = [str(p) for p in data.get("key_points") or []] + [str(d) for d in data.get("decisions") or []]
    parts += [str(m.get("motion", "")) for m in data.get("motions") or [] if isinstance(m, dict)]
    parts += [str(a.get("task", "")) for a in data.get("action_items") or [] if isinstance(a, dict)]
    content = _title_words(" ".join(parts))
    scores = [(len(_title_words(c.title) & content), c) for c in children]
    best = max(score for score, _ in scores)
    winners = [c for score, c in scores if score == best]
    return winners[0] if best > 0 and len(winners) == 1 else parent


def _file_under_agenda(raw_sections, agenda: list[Section]) -> list[Section]:
    sections = [Section(number=s.number, title=s.title) for s in agenda]
    other: Section | None = None
    for ref, data in raw_sections:
        target = _match_agenda(ref, sections)
        if target is not None:
            target = _best_sub_item(target, sections, data)
        if target is None:
            target = next((s for s in sections if re.search(r"other business", s.title, re.I)), None)
        if target is None:
            if other is None:
                other = Section(number="", title="Other Business")
            target = other
        _add_content(target, data)
    if other is not None:
        # Put "Other Business" before the adjournment item if there is one.
        position = next((i for i, s in enumerate(sections) if is_adjournment(s.title)), len(sections))
        sections.insert(position, other)
    _refile_motions(sections)
    for section in sections:
        _dedupe(section)
    return sections


_REFILE_STOP = {"that", "be", "by", "we", "this", "is", "with", "as", "at", "from", "it", "motion", "move",
                "moved", "meeting", "approve", "approved", "accept", "accepted", "adopt", "adopted", "all"}


_PROCEDURAL_TASK = re.compile(
    r"^\s*(?:(?:make|move|moving|second|seconding|table|withdraw|amend|put)\b.*\bmotion\b|motions?\s+to\b|"
    r"(?:move|second)\b.*\b(?:that|to)\b|adjourn|call\b.*\bto order|vote\b|"
    r"confirm(?:ing)?\s+(?:that\s+)?(?:the\s+|a\s+)?quorum|"
    r"(?:approve|adopt|accept|amend)\s+(?:the\s+)?(?:agenda|minutes)|"
    r"(?:pause|stop|start|end|resume)\s+(?:the\s+)?recording|(?:leave|exit|head\s+out|step\s+out)\b|"
    r"announce\s+(?:the\s+)?(?:date\s+of\s+the\s+)?next\s+meeting|(?:move|go|went)\s+(?:in|into)\s+camera)",
    re.I)


# A suggestion or idea, as opposed to someone taking a task on.
_TENTATIVE = re.compile(
    r"\b(?:we\s+(?:should|could|might|ought\s+to)|maybe|perhaps|might\s+want|"
    r"it\s+(?:would|might)\s+be\s+(?:good|nice|great|helpful|worth|useful)|it'd\s+be|"
    r"would\s+be\s+(?:good|nice|great|helpful)|wonder\s+if|think\s+about|"
    r"at\s+some\s+point|down\s+the\s+road|some\s?day|in\s+the\s+future|what\s+if|how\s+about)\b", re.I)
# Words that show a task was actually taken on or asked for.
_FIRM = re.compile(
    r"\b(?:i'll|i\s+will|i\s+can|i'm\s+going\s+to|i\s+am\s+going\s+to|we'll|we\s+will|leave\s+it\s+with\s+me|"
    r"happy\s+to|on\s+it|volunteer\w*|agreed?\s+to|(?:can|could|would|will)\s+you|please|"
    r"(?:he|she|they)(?:'ll|\s+will)|take\s+(?:that|this|it)\s+on|i'll\s+take|yes|sure|absolutely|"
    r"(?:is|are)\s+(?:going\s+to|to)\s+(?:send|draft|prepare|contact|book|bring|circulate|report|follow))\b",
    re.I)


# A commitment hedged as it is made ("maybe I'll...", "I might...", "I could try to...").
_HEDGED_COMMITMENT = re.compile(
    r"\b(?:(?:maybe|perhaps|probably|possibly)\s+(?:i|we)(?:'ll|\s+will|\s+can|\s+could)|"
    r"i\s+(?:might|could|may)\s+(?:try|look|be\s+able|check|ask|reach|call|see)|i'll\s+try|"
    r"i\s+can\s+try|if\s+i\s+(?:have|get|find)\s+(?:time|a\s+chance))\b", re.I)


# A clear yes ("yes, I'll do that", "sure, I will") settles it, whatever came before.
_CLEAR_YES = re.compile(r"\b(?:yes|yep|sure|absolutely|definitely|will\s+do)\b[^.?!]*?\b(?:i'll|i\s+will)\b|"
                        r"\bi'll\s+(?:do\s+(?:that|it)|take\s+(?:that|it|care))\b", re.I)


def _is_tentative(action: dict) -> bool:
    """True when the quoted words are an idea or suggestion ("maybe we should...") with nobody
    taking the task on, or a commitment hedged as it was made ("maybe I'll...")."""
    quote = str(action.get("quote", "")).replace("\u2019", "'").replace("\u2018", "'")
    if not quote:
        return False
    if _CLEAR_YES.search(quote):
        return False
    return bool(_HEDGED_COMMITMENT.search(quote) or (_TENTATIVE.search(quote) and not _FIRM.search(quote)))


_REMINDER = re.compile(r"\b(?:just\s+)?a\s+(?:quick\s+|friendly\s+)?reminder\b|\breminding\s+(?:everyone|you|"
                       r"the\s+board|members)\b", re.I)
_ONLY_LET_KNOW = re.compile(r"^(?:[^.!?]*\b(?:might|may|could|not sure|don't know)\b[^.!?]*[.!?]\s*)?\W*I'll let (?:you|you all|everyone) "
                            r"know\W*$", re.I)
_NOBODY = {"", "we", "us", "everyone", "everybody", "all", "all members", "members", "the group", "group",
           "someone", "somebody", "anyone", "tbd", "n/a", "none", "unknown"}


def _keep_action(action: dict) -> bool:
    """Decide what to do with an action item the model found. A suggestion nobody took on is dropped.
    One that sounds tentative, or that the model itself was unsure of, is kept but marked for the
    secretary to confirm, so real tasks are not lost."""
    quote = str(action.get("quote", "")).replace("\u2019", "'")
    if _REMINDER.search(quote) and not _FIRM.search(quote):
        return False  # "Just a reminder that the survey closes Friday" was said, not a task for later
    if re.fullmatch(r"\W*I (?:can|could) live with (?:that|it|this)\W*", quote, re.I):
        return False  # agreeing in a discussion
    if _ONLY_LET_KNOW.search(quote):
        return False  # "I might be away. I'll let you know." is about coming to the next meeting
    tentative = _is_tentative(action)
    owner = str(action.get("owner", "")).strip().lower()
    if tentative and owner in _NOBODY:
        return False
    firm = action.get("firm", True)
    if isinstance(firm, str):
        firm = firm.strip().lower() not in ("false", "no", "0")
    if tentative or not firm:
        action["firm"] = False
    return True


def _is_meeting_business(action: dict, chunk_sections: list[dict]) -> bool:
    """True for "tasks" that are really the meeting's own business: moving, seconding or voting on a
    motion, adjourning, confirming quorum, pausing the recording, or a restatement of a motion."""
    task = str(action.get("task", ""))
    if _PROCEDURAL_TASK.search(task):
        return True
    # "Can you book it?" "Yes, I'll book it tomorrow.": carrying out what was just decided is a real task.
    quote = str(action.get("quote", "")).replace("\u2019", "'")
    if checks.commits_to_task(quote) and str(action.get("owner", "")).strip().lower() not in _NOBODY:
        return False
    words = _content_words(task)
    # Taking a decision to another body ("Recommend to the board that...") is real follow-up work.
    if len(words) < 3 or re.match(r"\s*(?:recommend|present|bring|report|take|send|forward)\b", task, re.I):
        return False
    for sec in chunk_sections:
        for motion in sec.get("motions") or []:
            if isinstance(motion, dict) and len(words & _content_words(str(motion.get("motion", "")))) \
                    >= 0.6 * len(words):
                return True
    return False


def _add_separate_actions(client, context: str, excerpt: str, names_note: str, chunk_sections: list[dict]) -> None:
    """Ask for this excerpt's action items on their own and add any the main pass missed.

    Each must quote the transcript. It goes under the section of this excerpt whose content it matches
    best (the last section if none matches)."""
    if not chunk_sections:
        return
    try:
        reply = client.chat_json(prompts.SYSTEM, prompts.actions_prompt(context, excerpt, names_note),
                                 prompts.ACTIONS_SCHEMA)
        _file_actions(reply.get("action_items") or [], excerpt, chunk_sections)
    except ValueError:
        pass
    _add_missed_actions(client, excerpt, names_note, chunk_sections)


_MOST_MISSED = 8


def _add_missed_actions(client, excerpt: str, names_note: str, chunk_sections: list[dict]) -> None:
    """Ask once more about sentences such as "I'll book it tomorrow" that no action item quotes, showing the model only
    the lines around them. Nothing else in its answer is used."""
    quotes = [str(a.get("quote", "")) for sec in chunk_sections for a in sec.get("action_items") or []
              if isinstance(a, dict)]
    missed = checks.missed_commitments(excerpt, quotes)[:_MOST_MISSED]
    if not missed:
        return
    words = [sentence for sentence, _ in missed]
    around = "\n...\n".join(dict.fromkeys(lines for _, lines in missed))
    try:
        reply = client.chat_json(prompts.SYSTEM, prompts.missed_actions_prompt(words, around, names_note),
                                 prompts.ACTIONS_SCHEMA)
    except ValueError:
        return
    wanted = [a for a in reply.get("action_items") or [] if isinstance(a, dict) and any(
        checks.quote_supported(str(a.get("quote", "")), lines) and (
            checks.quote_supported(sentence, str(a.get("quote", "")))
            or checks.quote_supported(str(a.get("quote", "")), sentence)) for sentence, lines in missed)]
    _file_actions(wanted, excerpt, chunk_sections)


def _file_actions(actions: list, excerpt: str, chunk_sections: list[dict]) -> None:
    """Add these action items to the sections they fit best, without those already there."""
    def section_words(sec: dict) -> set[str]:
        parts = [str(sec.get("agenda_item", ""))] + [str(p) for p in sec.get("key_points") or []]
        parts += [str(d) for d in sec.get("decisions") or []]
        parts += [str(m.get("motion", "")) for m in sec.get("motions") or [] if isinstance(m, dict)]
        return _content_words(" ".join(parts))
    for action in actions:
        if not isinstance(action, dict) or not str(action.get("task", "")).strip():
            continue
        quote = str(action.get("quote", ""))
        if (not checks.quote_supported(quote, excerpt) or _is_meeting_business(action, chunk_sections)
                or not _keep_action(action)):
            continue
        words = _content_words(str(action.get("task", "")) + " " + quote)
        def action_words(a: dict) -> set[str]:
            return _content_words(str(a.get("task", "")) + " " + str(a.get("quote", "")))
        existing = [action_words(a) for sec in chunk_sections for a in sec.get("action_items") or []
                    if isinstance(a, dict)]
        already = any(e and len(words & e) >= 0.5 * min(len(words), len(e)) for e in existing)
        if already:
            continue
        # "I'll bring you the numbers in January" names no item: what was being discussed shows which it is.
        near = _content_words(checks.lines_around(quote, excerpt))
        scores = [3 * len(words & section_words(sec)) + len(near & section_words(sec)) for sec in chunk_sections]
        best = max(scores)
        target = chunk_sections[scores.index(best)] if best > 0 else chunk_sections[-1]
        target.setdefault("action_items", []).append(action)


def _stems(text: str) -> set[str]:
    # "appointed"/"appointment" and "by-laws"/"by-law" count as the same word; very common motion words don't count.
    words = (w[:-1] if w.endswith("s") and len(w) > 3 else w for w in _title_words(text))
    return {w[:5] for w in words if w not in _REFILE_STOP and len(w) > 2}


def _refile_motions(sections: list[Section]) -> None:
    """Move a motion whose wording plainly names a different agenda item than the one it was filed under.

    Small models sometimes label a motion with the item the meeting was on just before it, so every
    motion ends up one item early. A motion is moved only when another item's title clearly matches its
    wording better: the current title shares no words with it, or another shares at least two more."""
    titles = [(s, _stems(s.title)) for s in sections if s.number]
    # A word in several titles ("audited statements" / "auditor") says nothing about which one is meant.
    counts: dict[str, int] = {}
    for _, t in titles:
        for w in t:
            counts[w] = counts.get(w, 0) + 1
    titles = [(s, {w for w in t if counts[w] == 1}) for s, t in titles]
    closing = next((s for s in sections if is_adjournment(s.title)), None)
    for section in sections:
        keep = []
        for motion in section.motions:
            if closing is not None and section is not closing and re.match(
                    r"\s*(?:that\s+)?(?:the\s+)?(?:meeting\s+)?(?:be\s+|is\s+|now\s+)*adjourn", motion.text, re.I):
                closing.motions.append(motion)
                continue
            words = _stems(motion.text)
            current = len(words & next((t for s, t in titles if s is section), set()))
            scores = [(len(words & t), s) for s, t in titles if s is not section]
            best = max((score for score, _ in scores), default=0)
            winners = [s for score, s in scores if score == best]
            if best >= 1 and len(winners) == 1 and (current == 0 or best >= current + 2) \
                    and not is_adjournment(section.title) and not re.search(r"\badjourn", motion.text, re.I):
                winners[0].motions.append(motion)
            else:
                keep.append(motion)
        section.motions = keep


# ------------------------------------------------------------- no-agenda mode
_VAGUE = re.compile(r"^(?:other|new|general|any other|miscellaneous)\s+(?:business|discussion|items?|matters)$|"
                    r"^(?:updates?|discussion|general|miscellaneous)$", re.I)
_HOUSEKEEPING = re.compile(r"\b(?:technical|audio|sound|connection|internet|zoom|teams|screen ?shar\w*|"
                          r"housekeeping|logistics|small talk|introductions?|greetings?|welcome|check-?in)\b", re.I)


def _consolidate_topics(client, raw_sections, word_count: int = 0) -> list[Section]:
    topics: list[str] = []
    for ref, _ in raw_sections:
        name = ref or "General Discussion"
        if not topics or topics[-1].lower() != name.lower():
            topics.append(name)
    unique_topics: list[str] = []
    for name in topics:
        if name.lower() not in (t.lower() for t in unique_topics):
            unique_topics.append(name)

    groups: list[tuple[str, list[int]]] = []
    if len(unique_topics) > 1:
        numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(unique_topics, start=1))
        try:
            suggested = max(3, round(word_count / 2000)) if word_count > 6000 else 0
            reply = client.chat_json(prompts.SYSTEM, prompts.consolidate_prompt(numbered, suggested),
                                     prompts.CONSOLIDATE_SCHEMA)
            seen: set[int] = set()
            for heading in reply.get("headings") or []:
                members = []
                for n in heading.get("topic_numbers") or []:
                    try:
                        n = int(n)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= n <= len(unique_topics) and n not in seen:
                        members.append(n)
                        seen.add(n)
                title = str(heading.get("title", "")).strip()
                if members:
                    groups.append((title or unique_topics[members[0] - 1], members))
            for n in range(1, len(unique_topics) + 1):  # anything the model forgot
                if n not in seen:
                    groups.append((unique_topics[n - 1], [n]))
        except ValueError:
            groups = []
    if not groups:
        groups = [(t, [i]) for i, t in enumerate(unique_topics, start=1)]
    groups.sort(key=lambda g: min(g[1]))

    topic_to_group = {}
    for g_index, (_, members) in enumerate(groups):
        for n in members:
            topic_to_group[unique_topics[n - 1].lower()] = g_index
    sections = [Section(number="", title=title) for title, _ in groups]
    for ref, data in raw_sections:
        g_index = topic_to_group.get((ref or "General Discussion").lower(), 0)
        if sections:
            _add_content(sections[g_index], data)
    for section in sections:
        _dedupe(section)
    sections = [s for s in sections if s.has_content() and not (
        _HOUSEKEEPING.search(s.title) and not (s.motions or s.decisions or s.action_items))]
    sections = _split_elections(sections)
    # Vague headings ("Other Business") go last, as in an agenda; the adjournment after them.
    sections.sort(key=lambda s: 2 if is_adjournment(s.title) else (1 if _VAGUE.match(s.title.strip()) else 0))
    return sections


_ELECTION_TITLE = re.compile(r"\b(?:elect\w*|acclam\w*|acclaim\w*|appoint\w*|nominat\w*|vacanc\w*)\b", re.I)
_ELECTED = re.compile(r"\b(?:acclaimed|elected|appointed)\b", re.I)
_POSITION = re.compile(r"\b(?:acclaimed|elected|appointed)\s+(?:by acclamation\s+)?(?:as|to the (?:position|role|office) of|to be)"
                       r"\s+(?:the\s+|our\s+|new\s+)*([A-Za-z][A-Za-z\- ]{2,30}?)(?=\s+(?:for|until|effective|of|by|on)\b|[.,;]|$)",
                       re.I)


def _split_elections(sections: list[Section]) -> list[Section]:
    """Give an election or appointment its own heading when it was filed under a broader topic.

    "That Marta Silva be acclaimed as secretary" under "Membership and Governance" moves to a new
    heading "Election of Secretary" right after it."""
    out: list[Section] = []
    for section in sections:
        out.append(section)
        if _ELECTION_TITLE.search(section.title):
            continue
        moved: dict[str, Section] = {}
        keep = []
        for motion in section.motions:
            position = _POSITION.search(motion.text)
            if position and (_ELECTED.search(motion.result or "") or _ELECTED.search(motion.text)):
                title = "Election of " + position.group(1).strip().title()
                moved.setdefault(title.lower(), Section(number="", title=title)).motions.append(motion)
            else:
                keep.append(motion)
        if moved and (keep or section.key_points or section.decisions or section.action_items):
            section.motions = keep
            out.extend(moved.values())
    return out


# ----------------------------------------------------------------- utilities
def decision_body(meeting_type: str) -> str:
    """Who makes the decisions at this kind of meeting, for motion wording ("That the board...")."""
    kind = (meeting_type or "").lower()
    if "committee" in kind:
        return "the committee"
    if any(w in kind for w in ("general", "members", "annual", "agm", "membership")):
        return "the members"
    if "board" in kind or "director" in kind:
        return "the board"
    return ""


def is_call_to_order(title: str) -> bool:
    return bool(re.search(r"call(ed)? to order|opening|welcome", title, re.I))


def is_adjournment(title: str) -> bool:
    return bool(re.search(r"adjourn", title, re.I))


def is_routine(title: str) -> bool:
    """Items that are mostly procedure: the motion says it all, so the summary stays very short."""
    return bool(is_call_to_order(title) or is_adjournment(title) or re.search(
        r"\b(?:approv\w*|adopt\w*|accept\w*)\b.*\b(?:agenda|minutes)\b|\bconsent agenda\b|"
        r"\bland acknowledge?ment\b|\b(?:next|date of next) meeting\b", title, re.I))


# Sentences that add nothing to minutes: what did NOT happen, the heading repeated, the
# moving/seconding/voting already shown in the motion block.
_ABSENCE = re.compile(
    r"\b(?:board|members|directors|committee|meeting|session|group|it|they)\s+(?:did not|didn't|had no)\s+"
    r"(?:address|identify|discuss|engage|raise|add|consider|note|take|propose|make|require|need|have|"
    r"bring|ask|express|report|further|elaborate|provide|give|offer|share|mention|go\s+into|specify|disclose)\b|"
    r"\b(?:was|were)\s+not\s+(?:elaborated|specified|discussed|detailed|mentioned|provided|addressed)\b|"
    r"\bno\s+(?:further|additional|other|specific|major|significant|new|more)\s+(?:\w+\s+){0,2}?"
    r"(?:actions?|discussions?|debate|points?|matters?|questions?|concerns?|issues?|items?|comments?|business|"
    r"obstacles?|clarification|dissent|input|changes?|motions?|details?|resolutions?|decisions?)\b|"
    r"\bwithout (?:any )?(?:further|additional|significant)(?: \w+)? (?:debate|discussions?|clarification|comments?|"
    r"motions?|actions?|decisions?)|"
    r"\bnothing (?:further|else|more) was\b|\bproceeded to the next (?:agenda )?item\b", re.I)
_VOTING = re.compile(
    r"\b(?:moved by|seconded|was moved|were moved|carried|was passed|was approved unanimously|"
    r"voted (?:on|in favou?r)|vote was|put to a vote|called (?:for )?the (?:vote|question)|"
    # "A motion was tabled to approve..." (tabled = put forward): the motion itself is listed below.
    r"(?:a|the) motion (?:was|were) (?:tabled|put forward|proposed|introduced|made|presented))\b", re.I)
_HEADING_TALK = re.compile(r"\bagenda item\b|\bunder (?:this|the) (?:item|heading)\b", re.I)
_FILLER_CLAUSE = re.compile(r",\s*(?:indicating|signal+ing)\b[^.;]*", re.I)
_PLACEHOLDER = re.compile(r"\s*\[(?:to be confirmed|tbc|check[^\]]*)\]\s*", re.I)


# Words that say nothing about what was actually discussed: a summary sentence made only of these and
# words not found in the transcript was invented by the model.
_GENERIC_WORDS = set("""about above after again against also among another around because been before being between
both could during each either even every from further have having here into itself just made make many more most
much must never only other over same should since some such than that their them then there these they this those
through under until upon very were what when where which while will with within without would your board members
member meeting meetings discussed discussion noted reviewed review acknowledged agreed considered presented provided
report reports reported update updates item items matter matters regarding including included concern concerns
raised additional need needs needed ensure ensuring organization current currently ongoing potential overall key
focus focused emphasized highlighted important importance continued continue process point points general specific
specifically related particularly proposed proposal suggested suggestion details detail information committee year
next summary""".split())


def _meaning_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z']+", text.lower()) if len(w) >= 4 and w not in _GENERIC_WORDS]


def source_stems(text: str) -> set[str]:
    """Word stems found in the transcript, for checking that summary sentences come from it."""
    return {w[:5] for w in re.findall(r"[a-z][a-z']+", (text or "").lower())}


def _grounded(sentence: str, source: set[str] | None) -> bool:
    """False if most of a sentence's meaningful words appear nowhere in the transcript."""
    if not source:
        return True
    words = _meaning_words(sentence)
    if len(words) < 4:
        return True
    return sum(1 for w in words if w[:5] in source) / len(words) >= 0.25


def _repeats(sentence: str, earlier: list[set[str]]) -> bool:
    words = set(_meaning_words(sentence))
    return len(words) >= 3 and any(len(words & e) / len(words | e) >= 0.6 for e in earlier)


def _paragraph_terms(text: str) -> set[str]:
    return {w[:5] for w in _meaning_words(text)} | set(re.findall(r"\d[\d,:.]*\d|\d", text))


def _drop_restated(paragraphs: list[str]) -> list[str]:
    """Drop a paragraph whose words (stems and numbers) mostly appeared in the paragraphs before it:
    the model sometimes writes the same summary two or three times in other words."""
    kept: list[str] = []
    seen: set[str] = set()
    for paragraph in paragraphs:
        terms = _paragraph_terms(paragraph)
        if kept and terms and len(terms & seen) / len(terms) >= 0.35:
            continue
        kept.append(paragraph)
        seen |= terms
    return kept


def _is_run_on(text: str) -> bool:
    """Text written with no sentences: it starts in lower case, or runs on for 60 words without a full stop."""
    first = re.search(r"[^\W_]", text)
    return bool(first and first.group(0).islower()) or any(
        len(part.split()) > 60 for part in re.split(r"[.!?;](?:\s|$)", text))


def tidy_summary(paragraphs: list[str], section: Section, source: set[str] | None = None) -> list[str]:
    """Remove padding from a section's discussion summary (any organization, any meeting):
    statements of what was not discussed, sentences that only repeat the heading or describe the
    moving and voting already shown in the motion, the call-to-order and adjournment lines the
    minutes already write, and stray [to be confirmed] marks."""
    title = section.title.strip().strip("'\"").lower()
    out = []
    seen: list[set[str]] = []
    for paragraph in paragraphs:
        kept = []
        cleaned = _FILLER_CLAUSE.sub("", _PLACEHOLDER.sub(" ", paragraph)).strip()
        # Split into sentences; "7:03 p.m. as planned" is one sentence (the next word is not capitalized).
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\[\"\u201c])", cleaned):
            text = sentence.strip()
            lower = text.lower()
            if not text or not re.search(r"[a-z]", lower):
                continue
            if _ABSENCE.search(text) or _HEADING_TALK.search(text):
                continue
            if title and len(title) > 3 and (f"'{title}'" in lower or f'"{title}"' in lower
                                             or f"\u2018{title}\u2019" in lower):
                continue
            if (section.motions or is_adjournment(section.title)) and _VOTING.search(text):
                continue
            if re.search(r"\bmotion to adjourn\b", text, re.I):
                continue
            # Going in and out of camera is stated in the in-camera section itself.
            if not incamera.is_in_camera_title(section.title) and (
                    re.search(r"\bout\s+of\s+camera\b", text, re.I) or _GOING_IN.search(text)):
                continue
            if is_call_to_order(section.title) and re.search(r"\bcalled to order\b", text, re.I):
                continue
            if is_adjournment(section.title) and re.search(
                    r"\b(?:adjourn\w*|concluded|came to (?:an|a) (?:end|close)|ended|closed)\b", text, re.I):
                continue
            # Invented (most words appear nowhere in the transcript) or a repeat of an earlier sentence.
            if not _grounded(text, source) or _repeats(text, seen):
                continue
            seen.append(set(_meaning_words(text)))
            kept.append(text)
        if is_routine(section.title):
            kept = kept[:3]
        if kept:
            out.append(" ".join(kept))
    out = _drop_restated(out)
    if is_routine(section.title) and len(out) > 1:
        out = [" ".join(out)[:600]] if len(" ".join(out)) <= 600 else out[:1]
    return out


def split_into_chunks(text: str, chunk_words: int, overlap_words: int) -> list[tuple[str, str]]:
    """Split the transcript into (previous context, excerpt) pairs on line boundaries."""
    lines: list[str] = []
    for line in text.split("\n"):
        words = line.split()
        if len(words) <= chunk_words:
            lines.append(line)
        else:
            for start in range(0, len(words), chunk_words):
                lines.append(" ".join(words[start : start + chunk_words]))

    chunks: list[list[str]] = []
    current: list[str] = []
    count = 0
    for line in lines:
        n = len(line.split())
        if current and count + n > chunk_words:
            chunks.append(current)
            current, count = [], 0
        current.append(line)
        count += n
    if any(l.strip() for l in current):
        chunks.append(current)

    result: list[tuple[str, str]] = []
    for i, chunk in enumerate(chunks):
        context = ""
        if i > 0 and overlap_words > 0:
            tail: list[str] = []
            total = 0
            for line in reversed(chunks[i - 1]):
                total += len(line.split())
                tail.insert(0, line)
                if total >= overlap_words:
                    break
            context = "\n".join(tail).strip()
        result.append((context, "\n".join(chunk).strip()))
    return result


def merge_info(info: MeetingInfo, data: dict) -> None:
    for name in ("date", "location", "chair", "recorder", "called_to_order_time", "quorum"):
        value = _clean(data.get(name))
        if name == "quorum":
            value = tidy_quorum(value)
        if value and not getattr(info, name):
            setattr(info, name, value)
    adjourned = _clean(data.get("adjourned_time"))
    if adjourned:
        info.adjourned_time = adjourned  # the latest mention wins
    for name in ("present", "regrets", "guests"):
        values = [_clean(v) for v in (data.get(name) or []) if _clean(v)]
        setattr(info, name, merge_names(getattr(info, name), values))
    for entry in data.get("conflicts") or []:
        if not isinstance(entry, dict) or not _clean(entry.get("name")):
            continue
        action = _clean(entry.get("action"))
        conflict = Conflict(_clean(entry.get("name")), _clean(entry.get("item")),
                            action if action in ("left the meeting", "did not vote") else "",
                            _clean(entry.get("quote")))
        if not any(c.name.lower() == conflict.name.lower() and c.item.lower() == conflict.item.lower()
                   for c in info.conflicts):
            info.conflicts.append(conflict)


_NOT_NAMES = {
    "motion", "action", "note", "notes", "chair", "speaker", "unknown", "agenda", "item",
    "decision", "resolved", "moved", "seconded", "vote", "result", "time", "date", "location",
    "present", "regrets", "absent", "guests", "minutes", "attendees", "re", "subject", "q", "a",
}


def detect_speakers(transcript: str) -> list[str]:
    """Find names used as speaker labels, e.g. 'Maria Lopez: Thanks everyone'."""
    pattern = re.compile(
        r"^\s*(?:\[?\(?\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp]\.?[Mm]\.?)?\)?\]?\s*[-–]?\s*)?"
        r"([A-Z][A-Za-z'’\-]+(?:\s+[A-Z][A-Za-z'’.\-]*){0,3})\s*(?:\(.*?\))?\s*:"
    )
    counts: dict[str, int] = {}
    for line in transcript.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        name = match.group(1).strip()
        first = name.split()[0].lower()
        if first in _NOT_NAMES or re.match(r"speaker\s*\d", name, re.I):
            continue
        counts[name] = counts.get(name, 0) + 1
    return [name for name, n in counts.items() if n >= 2]


_GENERIC_SPEAKER = re.compile(r"^(unknown\s+)?speaker(\s*\d+)?$|^unknown$", re.I)


def merge_names(existing: list[str], new: list[str]) -> list[str]:
    result = list(existing)
    for name in new:
        name = name.strip()
        if not name or name.lower() in _NOT_NAMES or _GENERIC_SPEAKER.match(name):
            continue
        lower = name.lower()
        replaced = False
        for i, current in enumerate(result):
            cur = current.lower()
            if cur == lower or cur.startswith(lower + " ") or lower in cur.split():
                replaced = True  # already have this (or a fuller) name
                break
            if lower.startswith(cur + " ") or cur in lower.split():
                result[i] = name  # replace "Maria" with "Maria Lopez"
                replaced = True
                break
        if not replaced:
            result.append(name)
    return result


def _name_in(name: str, names: list[str]) -> bool:
    lower = name.lower()
    # Compare names without notes such as "(Executive Director)".
    names = [re.sub(r"\s*\(.*?\)", "", n) for n in names]
    return any(lower == n.lower() or lower in n.lower().split() or n.lower() in lower.split()
               for n in names)


_CALL_TO_ORDER_MOTION = re.compile(r"\b(?:call(?:ed|ing)?\b.{0,30}\bto\s+order|(?:open|start)(?:ed|ing)?\s+the\s+meeting)\b",
                                   re.I)


def _is_unmoved_call_to_order(m: dict) -> bool:
    """Calling a meeting to order is the chair's act, not a motion. Some models invent a "motion" for it;
    drop one that nobody moved or seconded (a board that really moves it keeps it)."""
    return bool(_CALL_TO_ORDER_MOTION.search(_clean(m.get("motion")))) and not _clean(m.get("moved_by")) \
        and not _clean(m.get("seconded_by"))


_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_QUORUM_COUNT = re.compile(
    r"\b(\d+|" + "|".join(_NUMBER_WORDS) + r")\s+(?:out\s+)?of\s+(?:our\s+|the\s+)?(\d+|"
    + "|".join(_NUMBER_WORDS) + r")\b(?:\s+(directors|members|trustees|board members|voting members))?", re.I)
_QUORUM_NO = re.compile(r"\b(?:no|not|don'?t|do not|lack|without|short of)\b[^.]{0,20}\bquorum\b|"
                        r"\bquorum\b[^.]{0,20}\b(?:not|wasn'?t|isn'?t)\b", re.I)
_SPOKEN = re.compile(r"\b(?:we|we'?ve|we'?re|i|i'?m|our|us|so|okay|ok|great|good|yes)\b", re.I)


def tidy_quorum(text: str) -> str:
    """Turn what was said about quorum into minute-style wording.

    "We have seven of our nine directors here, so we do have quorum" becomes
    "Present (7 of 9 directors)." Text that already reads like a minute is left alone; a spoken line
    that isn't clearly yes or no is kept, since rewording it could change its meaning."""
    text = text.strip()
    if not text or not _SPOKEN.search(text):
        return text
    if _QUORUM_NO.search(text):
        return text
    if not re.search(r"\bquorum\b", text, re.I) and not _QUORUM_COUNT.search(text):
        return text
    count = _QUORUM_COUNT.search(text)
    if count:
        a, b = (_NUMBER_WORDS.get(x.lower(), x) for x in count.group(1, 2))
        who = count.group(3) or "members"
        return f"Present ({a} of {b} {who.lower()})."
    return "Present."


def _clean(value) -> str:
    if value is None:
        return ""
    value = str(value).strip()
    if value.lower().strip("[]() .") in {
            "", "none", "n/a", "na", "unknown", "not stated", "not mentioned", "null", "-", "not specified",
            "unspecified", "not provided", "not given", "tbd", "tbc", "to be confirmed", "to be determined",
            "unclear", "not recorded", "none recorded", "not applicable"}:
        return ""
    return value


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _add_content(section: Section, data: dict) -> None:
    section.key_points += [_clean(p) for p in data.get("key_points") or [] if _clean(p)]
    section.decisions += [_clean(d) for d in data.get("decisions") or [] if _clean(d)]
    for m in data.get("motions") or []:
        if isinstance(m, dict) and _clean(m.get("motion")):
            if _is_unmoved_call_to_order(m):
                continue
            section.motions.append(Motion(
                text=_clean(m.get("motion")),
                moved_by=_clean(m.get("moved_by")),
                seconded_by=_clean(m.get("seconded_by")),
                result=_clean(m.get("result")) or "Unclear",
                vote_details=_clean(m.get("vote_details")),
            ))
    for a in data.get("action_items") or []:
        if isinstance(a, dict) and _clean(a.get("task")):
            section.action_items.append(ActionItem(
                task=_clean(a.get("task")), owner=_clean(a.get("owner")), due=_clean(a.get("due")),
                quote=_clean(a.get("quote")), confirm=a.get("firm") is False))


def _similar(a: str, b: str, threshold: float) -> bool:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= threshold


def _dedupe(section: Section) -> None:
    """Excerpts overlap slightly, so the same item can be reported twice."""
    def dedupe_text(items: list[str], threshold=0.85) -> list[str]:
        out: list[str] = []
        for item in items:
            if not any(_similar(item, o, threshold) for o in out):
                out.append(item)
        return out

    section.key_points = dedupe_text(section.key_points)
    section.decisions = dedupe_text(section.decisions)

    motions: list[Motion] = []
    for m in section.motions:
        match = next((o for o in motions if _similar(m.text, o.text, 0.75)), None)
        if match is None:
            motions.append(m)
            continue
        # Keep the most complete version of a duplicated motion.
        for attr in ("moved_by", "seconded_by", "vote_details"):
            if not getattr(match, attr) and getattr(m, attr):
                setattr(match, attr, getattr(m, attr))
        if match.result == "Unclear" and m.result != "Unclear":
            match.result = m.result
    section.motions = motions

    actions: list[ActionItem] = []
    for a in section.action_items:
        match = next((o for o in actions if _similar(a.task, o.task, 0.75) and _owners_fit(a, o)), None)
        if match is None:
            # Several related steps one person took on in the same breath are one action item.
            match = next((o for o in actions if _same_task_group(a, o)), None)
            if match is None:
                actions.append(a)
                continue
            match.task = _join_tasks(match.task, a.task)
        match.owner = match.owner or a.owner
        match.due = match.due or a.due
        match.confirm = match.confirm and a.confirm  # firm if either report was firm
    section.action_items = actions


def _owners_fit(a: ActionItem, b: ActionItem) -> bool:
    return not (a.owner and b.owner and a.owner.lower() != b.owner.lower())


def _same_task_group(a: ActionItem, b: ActionItem) -> bool:
    """True when two action items are parts of one task: taken on in the same words, or by the same
    person with mostly the same subject."""
    # Only one named person's own steps are grouped: a task for someone else in the same breath
    # ("I'll bring it to the board. Robert, could you write a summary?") stays separate.
    if not (a.owner and b.owner and a.owner.lower() == b.owner.lower()):
        return False
    if a.quote and b.quote and (_similar(a.quote, b.quote, 0.8) or a.quote.lower() in b.quote.lower()
                                or b.quote.lower() in a.quote.lower()):
        return True
    wa, wb = _content_words(a.task), _content_words(b.task)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.4


def _join_tasks(first: str, second: str) -> str:
    if second.lower().rstrip(".") in first.lower():
        return first
    if len(second) > 1 and second[1].islower():
        second = second[0].lower() + second[1:]
    return f"{first.rstrip('.').rstrip()}; {second}"


# ------------------------------------------------- across-section clean-up
_MOTION_STOP = {"that", "the", "be", "and", "of", "to", "for", "a", "an", "in", "on", "by", "we", "this", "is",
                "with", "as", "at", "from", "it", "motion", "move", "moved"}


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _MOTION_STOP and len(w) > 2}


def _amounts(text: str) -> list[float]:
    values = []
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        try:
            value = float(token.replace(",", ""))
        except ValueError:
            continue
        if value >= 100 and not (1900 <= value <= 2100 and "." not in token):
            values.append(value)
    return values


def _same_motion(a: Motion, b: Motion) -> bool:
    if _similar(a.text, b.text, 0.75):
        return True
    if a.moved_by and b.moved_by and a.moved_by.lower() != b.moved_by.lower():
        return False
    wa, wb = _content_words(a.text), _content_words(b.text)
    overlap = len(wa & wb) / max(1, len(wa | wb))
    if overlap >= 0.5:
        return True
    # The same payment said two ways: "$18,000 and change" / "$18,240.55".
    close = any(abs(x - y) <= 0.02 * max(x, y) for x in _amounts(a.text) for y in _amounts(b.text))
    return close and overlap >= 0.15


def _precision(text: str) -> int:
    return sum(len(re.sub(r"\D", "", t)) for t in re.findall(r"\d[\d,]*(?:\.\d+)?", text))


def _merge_motion(keep: Motion, other: Motion) -> None:
    for attr in ("moved_by", "seconded_by", "vote_details"):
        if not getattr(keep, attr) and getattr(other, attr):
            setattr(keep, attr, getattr(other, attr))
    if keep.result == "Unclear" and other.result != "Unclear":
        keep.result = other.result
    if _precision(other.text) > _precision(keep.text):
        keep.text = other.text  # keep the most exact figure


def _dedupe_across_sections(sections: list[Section]) -> None:
    """The same motion or action item can be reported under two headings (or twice under one)."""
    kept: list[tuple[Section, Motion]] = []
    for section in sections:
        for motion in list(section.motions):
            match = next(((s, m) for s, m in kept if _same_motion(m, motion)), None)
            if match is None:
                kept.append((section, motion))
                continue
            home, earlier = match
            # Keep it under the heading where the vote happened (the one with a result).
            if earlier.result == "Unclear" and motion.result != "Unclear":
                _merge_motion(motion, earlier)
                home.motions.remove(earlier)
                kept[kept.index(match)] = (section, motion)
            else:
                _merge_motion(earlier, motion)
                section.motions.remove(motion)
    seen: list[ActionItem] = []
    for section in sections:
        for item in list(section.action_items):
            match = next((o for o in seen if (_similar(item.task, o.task, 0.7) and _owners_fit(item, o)) or (
                (not item.owner or not o.owner or item.owner.lower() == o.owner.lower())
                and len(_content_words(item.task) & _content_words(o.task))
                / max(1, len(_content_words(item.task) | _content_words(o.task))) >= 0.5)), None)
            if match is None:
                seen.append(item)
            else:
                match.owner = match.owner or item.owner
                match.due = match.due or item.due
                match.confirm = match.confirm and item.confirm
                section.action_items.remove(item)


def _use_known_names(sections: list[Section], info: MeetingInfo, speakers: list[str]) -> None:
    """Write every name the model gave the way the speaker list spells it ("Julie Dewsett" -> "Julie Doucet")."""
    def fix(value: str) -> str:
        return names.canonical(value, speakers) if value and not checks.is_generic(value) else value
    for section in sections:
        for motion in section.motions:
            motion.moved_by, motion.seconded_by = fix(motion.moved_by), fix(motion.seconded_by)
        for item in section.action_items:
            if names.clean_name(item.owner) and len(item.owner.split()) <= 4:
                item.owner = fix(item.owner)
    info.chair, info.recorder = fix(info.chair), fix(info.recorder)
