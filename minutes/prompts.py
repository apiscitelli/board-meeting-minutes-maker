# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prompts and JSON schemas sent to the model.

The model is small (8B), so each request does one narrow job, and every
reply is forced into a JSON structure by the engine's JSON-schema option.
"""

import re

SYSTEM = (
    "You are an experienced recording secretary for a Canadian non-profit organization. "
    "You prepare accurate, neutral, formal meeting minutes. "
    "Minutes record what was decided and the key points of discussion, not a word-for-word account. "
    "Write in the past tense and the third person. Never invent names, numbers, dates, motions or votes: "
    "use only what the source text supports. If you are not sure of something, leave it empty: "
    "empty fields are marked [to be confirmed] for the secretary to fill in, and a wrong name or "
    "figure in official minutes is far worse than a blank."
)

# --------------------------------------------------------------------- agenda
AGENDA_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "string"},
                    "title": {"type": "string"},
                },
                "required": ["number", "title"],
            },
        },
        "meeting_date": {"type": "string"},
    },
    "required": ["items", "meeting_date"],
}


def agenda_prompt(agenda_text: str) -> str:
    return (
        "Below is a meeting agenda. List every agenda item in order, including sub-items.\n"
        "- number: the item's number exactly as written (for example '1', '4', '4.2', 'a'). "
        "If the agenda has no numbers, use an empty string.\n"
        "- title: the item's short title only, without times, presenter names or descriptions.\n"
        "Do not list the agenda's header (organization name, date, location, Zoom links) as items.\n"
        "- meeting_date: the date of the meeting as written in the agenda's header "
        "(for example 'Tuesday, October 14, 2026'), or an empty string if none is shown.\n\n"
        f"AGENDA:\n{agenda_text}"
    )


# ------------------------------------------------------------ chunk extraction
_STR = {"type": "string"}
_STR_LIST = {"type": "array", "items": {"type": "string"}}

CHUNK_SCHEMA = {
    "type": "object",
    "properties": {
        "meeting_info": {
            "type": "object",
            "properties": {
                "date": _STR,
                "location": _STR,
                "chair": _STR,
                "recorder": _STR,
                "called_to_order_time": _STR,
                "adjourned_time": _STR,
                "quorum": _STR,
                "present": _STR_LIST,
                "regrets": _STR_LIST,
                "guests": _STR_LIST,
                "conflicts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": _STR,
                            "item": _STR,
                            "action": {"type": "string",
                                       "enum": ["left the meeting", "did not vote", "not stated"]},
                            "quote": _STR,
                        },
                        "required": ["name", "item", "action", "quote"],
                    },
                },
            },
            "required": [
                "date", "location", "chair", "recorder", "called_to_order_time",
                "adjourned_time", "quorum", "present", "regrets", "guests", "conflicts",
            ],
        },
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "agenda_item": _STR,
                    "key_points": _STR_LIST,
                    "motions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "motion": _STR,
                                "moved_by": _STR,
                                "seconded_by": _STR,
                                "result": {
                                    "type": "string",
                                    "enum": ["Carried", "Carried unanimously", "Defeated", "Tabled",
                                             "Withdrawn", "Deferred", "Elected", "Acclaimed", "Unclear"],
                                },
                                "vote_details": _STR,
                            },
                            "required": ["motion", "moved_by", "seconded_by", "result", "vote_details"],
                        },
                    },
                    "decisions": _STR_LIST,
                    "action_items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"quote": _STR, "task": _STR, "owner": _STR, "due": _STR,
                                           "firm": {"type": "boolean"}},
                            "required": ["quote", "task", "owner", "due", "firm"],
                        },
                    },
                },
                "required": ["agenda_item", "key_points", "motions", "decisions", "action_items"],
            },
        },
    },
    "required": ["meeting_info", "sections"],
}

_EXTRACTION_RULES = """\
Extract the following from the TRANSCRIPT EXCERPT only.

meeting_info (leave a field empty, or the list empty, if this excerpt does not state it):
- date, location, chair (who chaired), recorder (who took minutes)
- called_to_order_time and adjourned_time, only if said (for example "7:02 p.m.")
- quorum: what was said about quorum, if anything
- present: people who spoke or were stated to be present. regrets: people stated as absent/sending regrets.
  guests: non-members or presenters identified as guests or staff.
  Some transcripts label unidentified people as "Speaker 1", "Speaker 2" or "Unknown Speaker".
  Never list such labels as people. If the conversation makes clear who a labelled speaker is
  (for example "Thanks, Priya" right after they spoke), use that name; otherwise leave them out.
- conflicts: only people who DECLARED a conflict of interest in this excerpt (for example "I need to declare
  a conflict on the lease, my brother owns the building"). name: who declared it. item: the topic or agenda
  item it was about. action: "left the meeting" if they left or stepped out for that item, "did not vote"
  if they abstained or did not take part in the vote, otherwise "not stated". quote: their exact words.
  The chair asking "Are there any conflicts?" is NOT a declaration. Leave the list empty if nobody declared.

sections: one entry per {unit} discussed in this excerpt, in the order discussed.
- key_points: short, factual bullet points of the discussion (reports given, figures quoted,
  concerns raised, options considered). Attribute points to people only when it matters.
  Leave out small talk, greetings, technical or audio problems, screen sharing, links and
  other meeting logistics, and repetition. Do not make a section for those at all.
- motions: every formal motion, including procedural ones (to amend, to table or postpone,
  to move in camera, to adjourn). Record an amendment as its own motion, separate from the main motion.
  Write the motion text in the form "That ..." when possible.
  moved_by and seconded_by: the person's name, ONLY if the transcript makes clear who moved or seconded
  (for example "I move that...", "So moved", "I'll second", "Seconded, Diane Roy", "moved by Grace").
  If you are not sure who it was, leave it empty. Never write "Speaker 3", "Unknown Speaker",
  "a member" or a guess.
  result: "Carried" if the chair declared it carried, passed or adopted, or a vote (by show of hands,
  voice, poll or reactions) had a clear majority in favour. "Carried unanimously" only if said to be
  unanimous or no one voted against. "Defeated" if most voted against. "Elected" or "Acclaimed" for
  elections and acclamations of people to positions. "Tabled", "Deferred" or "Withdrawn" as stated.
  "Unclear" only if the excerpt does not show the outcome.
  vote_details: counts, "majority in favour", or abstentions, only if stated.
- decisions: agreements reached without a formal motion (for example consensus or direction to staff).
- action_items: tasks a specific person or committee will do after the meeting: they said they will
  ("I'll", "I will", "I can do that"), or were asked ("can you", "will you") and agreed. Small follow-ups
  count (sending a form or document, filing a return, contacting someone, booking a room, circulating a
  draft). Do not miss these.
  firm = true if the person clearly took the task on; firm = false if it is unclear (for example "maybe
  I'll look into it", or the group agreed someone should do it but nobody clearly said yes).
  NOT action items: ideas and suggestions ("we should", "maybe we could", "it would be good to") that
  nobody took on, even if others agree they are good ideas; general advice to all members; things
  already done; ongoing duties.
  If one person takes on several related steps or ideas toward the same goal, list ONE action item that
  covers them all, not one per step.
  quote = the sentence where the task was taken on or assigned, copied from the transcript.
  owner = the person or committee responsible (empty if not clear). due = deadline if stated.
- Use only names, numbers and dates that appear in the transcript.
"""


def chunk_schema_for_agenda(numbers: list[str]) -> dict:
    """The extraction schema, with agenda_item limited to the agenda's own numbers (or OTHER)."""
    import copy
    schema = copy.deepcopy(CHUNK_SCHEMA)
    item = schema["properties"]["sections"]["items"]["properties"]
    item["agenda_item"] = {"type": "string", "enum": list(dict.fromkeys(numbers)) + ["OTHER"]}
    return schema


ACTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"quote": _STR, "task": _STR, "owner": _STR, "due": _STR,
                               "firm": {"type": "boolean"}},
                "required": ["quote", "task", "owner", "due", "firm"],
            },
        },
    },
    "required": ["action_items"],
}


def actions_prompt(context: str, excerpt: str, names_note: str = "") -> str:
    """A short, separate pass for action items: small models often miss them in the main extraction."""
    return names_note + (
        "List the action items from the TRANSCRIPT EXCERPT. Only FIRM commitments count: a specific person or "
        "committee clearly said they will do a task after the meeting, or was asked and agreed. Commitments "
        "often start with \"I'll\", \"I will\" or \"I can do that\", or are requests such as \"can you\" or "
        "\"will you\" that the person accepts. Small follow-ups count, such as sending a form or document, "
        "filing a return, booking a room or contacting someone.\n"
        "Leave out: ideas and suggestions (\"we should\", \"maybe we could\", \"it would be good to\") that "
        "nobody took on, even if people agree they are good ideas; general advice to everyone; things "
        "already done; ongoing duties; the meeting's own votes; and accepting a nomination, election or "
        "position.\n"
        "If one person takes on several related steps or ideas toward the same goal, list ONE action item "
        "that covers them all, not one per step.\n"
        "Do not miss real tasks. If it is unclear whether a person firmly took a task on (for example "
        "\"maybe I'll look into it\", or the group agreed someone should do it but nobody clearly said yes), "
        "include it with firm = false. Otherwise firm = true.\n"
        "For each: quote = the sentence where the task was taken on or assigned, copied from the transcript; "
        "task = what will be done, starting with a verb; owner = who will do it (empty if not clear); "
        "due = the deadline if one was said, otherwise empty; firm = true or false as described above.\n"
        "If there are none, return an empty list.\n\n"
        + (f"PREVIOUS CONTEXT (already processed; do not list tasks from it):\n{context}\n\n" if context else "")
        + f"TRANSCRIPT EXCERPT:\n{excerpt}"
    )


def missed_actions_prompt(sentences: list[str], around: str, names_note: str = "") -> str:
    """Sentences that sound like someone taking on a task the first two passes left out."""
    return names_note + (
        "In each numbered SENTENCE below, somebody at a meeting seems to take on a task. The CONVERSATION shows what "
        "was said around it, to tell you what the task is about and who said it.\n"
        "Write one action item for each SENTENCE, and none for anything else in the conversation. An offer that is "
        "accepted (\"I can call them.\" \"Thank you.\") counts. Skip a SENTENCE only if it is not a task for after "
        "the meeting.\n"
        "For each: quote = the SENTENCE, copied exactly; task = what will be done, starting with a verb and naming "
        "what it is about; owner = who will do it; due = the deadline if one was said, otherwise empty; firm = true, "
        "or false if it is unclear whether the person took it on.\n\n"
        "SENTENCES:\n" + "\n".join(f"{i}. {words}" for i, words in enumerate(sentences, start=1))
        + f"\n\nCONVERSATION:\n{around}"
    )


def _in_camera_schema() -> dict:
    import copy
    item = CHUNK_SCHEMA["properties"]["sections"]["items"]["properties"]
    return {
        "type": "object",
        "properties": {"topic": _STR, "key_points": _STR_LIST, "motions": copy.deepcopy(item["motions"]),
                       "action_items": copy.deepcopy(item["action_items"])},
        "required": ["topic", "key_points", "motions", "action_items"],
    }


def in_camera_prompt(excerpt: str, names_note: str = "") -> str:
    """The closed (in-camera) part of a meeting, read on its own."""
    return names_note + (
        "This TRANSCRIPT EXCERPT is the in-camera (closed, confidential) part of a board meeting.\n"
        "Extract:\n"
        "- topic: the general subject in at most six words, with NO names, figures or confidential detail "
        "(for example \"a personnel matter\", \"a property negotiation\", \"a legal matter\").\n"
        "- key_points: the main points discussed, briefly.\n"
        "- motions: every formal motion (motion wording, moved_by, seconded_by, result, vote_details), "
        "as in the rest of the minutes. Leave out the motion to go in camera or to return to open session.\n"
        "- action_items: tasks a specific person or committee will do after the meeting (quote, task, owner, "
        "due, firm), as in the rest of the minutes.\n"
        "Use only names, numbers and dates that appear in the transcript.\n\n"
        f"TRANSCRIPT EXCERPT:\n{excerpt}"
    )


NAMES_SAID_ONLY_NOTE = (
    "This transcript does not say who is speaking. For chair, recorder, moved_by, seconded_by and owner, "
    "write a person's name ONLY if the transcript says that name for that role (for example \"moved by "
    "Grace Liu\", \"thank you, Priya, for seconding\", \"Omar, can you send the letter?\"). Never guess "
    "who was speaking, and never take a name from the agenda or from the list of people. If the name "
    "is not said, leave the field empty.\n\n")


def attendees_note(attendees: list[str]) -> str:
    """The typed Who attended list, for spellings only."""
    return ("People at this meeting (spell their names like this when the transcript says them): "
            + ", ".join(attendees) + ".\n")


def known_names_note(people: list[str], terms: str = "", acronyms: str = "") -> str:
    """Spellings the model should use. Speech recognition often mishears names, terms and acronyms."""
    note = ""
    if people:
        note += ("People who spoke in this meeting (use these spellings for them): "
                 + ", ".join(people) + ".\n")
    if terms and terms.strip():
        note += ("Names used by this organization. The transcript was made by speech recognition, "
                 "so it may misspell them; use these spellings: " + terms.strip() + "\n")
    listed, ambiguous = group_acronyms(acronyms)
    if listed:
        note += ("Acronyms used by this organization (where a meaning is given, it follows the = sign): "
                 + ", ".join(listed) + ". Speech recognition may write an acronym wrongly, as separate letters "
                 "or as a similar-sounding word; correct it to the acronym as listed. If a speaker said a name "
                 "in full, keep it in full: do not shorten it to an acronym.\n")
    if ambiguous:
        note += ("These acronyms have more than one meaning in this organization: " + ", ".join(ambiguous)
                 + ". Never spell them out or guess which meaning was intended: write them exactly as the "
                 "speaker said them.\n")
    return note + ("\n" if note else "")


def group_acronyms(acronyms: str) -> tuple[list[str], list[str]]:
    """The acronym list for the model, with an acronym entered more than once (with different
    meanings) combined into one entry, e.g. "CC = Community Council or Credit Committee".
    Returns (all entries, the acronyms that have more than one meaning)."""
    meanings: dict[str, list[str]] = {}
    shown: dict[str, str] = {}
    for entry in re.split(r"[,;\n]", acronyms or ""):
        short, _, meaning = entry.partition("=")
        short, meaning = short.strip(), meaning.strip()
        if not short:
            continue
        key = short.upper()
        shown.setdefault(key, short)
        found = meanings.setdefault(key, [])
        if meaning and meaning.lower() not in (m.lower() for m in found):
            found.append(meaning)
    listed = [shown[k] + (" = " + " or ".join(m) if m else "") for k, m in meanings.items()]
    ambiguous = [shown[k] for k, m in meanings.items() if len(m) > 1]
    return listed, ambiguous


def chunk_prompt_with_agenda(agenda_list: str, previous_item: str, context: str, excerpt: str,
                             example_number: str = "2", names_note: str = "") -> str:
    rules = _EXTRACTION_RULES.format(unit="agenda item")
    return names_note + (
        f"The meeting followed this agenda:\n{agenda_list}\n\n"
        "For each section, set agenda_item to the number of the matching agenda item, exactly as it appears "
        f"in the list above (for example \"{example_number}\"). Use only numbers from the list. "
        "If the discussion does not fit any listed item (including items added to the agenda during the "
        "meeting), use \"OTHER\".\n"
        f"When the previous excerpt ended, the meeting was on agenda item: {previous_item or 'not started yet'}.\n\n"
        f"{rules}\n"
        + (f"PREVIOUS CONTEXT (already processed; use it only to understand the excerpt, do not extract from it):\n{context}\n\n" if context else "")
        + f"TRANSCRIPT EXCERPT:\n{excerpt}"
    )


def chunk_prompt_no_agenda(previous_topic: str, context: str, excerpt: str, names_note: str = "") -> str:
    rules = _EXTRACTION_RULES.format(unit="topic")
    return names_note + (
        "There is no written agenda. For each section, set agenda_item to a short, formal heading naming the "
        "actual subject (2 to 6 words), for example \"Approval of the Agenda\", \"Approval of Previous Minutes\", "
        "\"Treasurer's Report\", \"Election of Treasurer\", \"Office Lease Renewal\", \"Bylaw Review\", "
        "\"Hiring an Administrative Assistant\", \"Next Meeting\". Each distinct subject gets its own heading: "
        "do not join two different subjects into one heading with \"and\", and give each election or "
        "appointment to a position its own heading, such as \"Election of Treasurer\". "
        "Do not use vague headings such as \"Other Business\", \"New Business\", \"General Discussion\" or "
        "\"Updates\".\n"
        f"When the previous excerpt ended, the meeting was discussing: {previous_topic or 'not started yet'}. "
        "If the excerpt continues that topic, use the same heading.\n\n"
        f"{rules}\n"
        + (f"PREVIOUS CONTEXT (already processed; use it only to understand the excerpt, do not extract from it):\n{context}\n\n" if context else "")
        + f"TRANSCRIPT EXCERPT:\n{excerpt}"
    )


# ---------------------------------------------------- topic consolidation
CONSOLIDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "headings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": _STR,
                    "topic_numbers": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["title", "topic_numbers"],
            },
        }
    },
    "required": ["headings"],
}


def consolidate_prompt(numbered_topics: str, suggested_count: int = 0) -> str:
    size = (f"A meeting of this length usually has about {suggested_count} or more headings. "
            if suggested_count else "")
    return (
        "These topic headings were noted, in order, while reading a long meeting transcript in parts. "
        "Several may be the same topic under slightly different names.\n"
        "Group them into a final list of headings for formal non-profit board minutes, in the order the topics "
        "were first discussed. Give each group a short formal title naming its subject and list the topic numbers "
        "it contains. Every topic number must appear in exactly one group. Only merge topics that are clearly "
        "the same subject; keep different subjects as separate headings. Do not use vague titles such as "
        f"\"Other Business\" or \"General Discussion\" for a group of different subjects. {size}\n\n"
        f"TOPICS:\n{numbered_topics}"
    )


# ------------------------------------------------------------ section summary
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {"paragraphs": _STR_LIST},
    "required": ["paragraphs"],
}


def summary_prompt(heading: str, notes: str, point_count: int = 0, routine: bool = False) -> str:
    if routine:
        length = ("at most 2 short sentences, and only for something beyond the motion itself (for example "
                  "a correction or a question). If there is nothing beyond the motion, return an empty list")
    elif point_count > 12:
        length = "2 to 4 short paragraphs, each about a different topic, covering every main point"
    else:
        length = "one short paragraph, as short as the content allows"
    return (
        f"Write the discussion summary for the agenda item \"{heading}\" in formal non-profit board minutes.\n"
        f"- Use {length}. Past tense, third person, neutral tone.\n"
        "- Summarize the key points; do not write a word-for-word account.\n"
        "- Say each fact once. Never write a second paragraph that says the same thing in other words.\n"
        "- Start with the substance. Do not name the heading or write \"The board discussed the ... agenda "
        "item\"; the heading is already shown.\n"
        "- Do NOT describe moving, seconding or voting on motions, or restate the action items; they are "
        "listed separately.\n"
        "- Do NOT say what was not discussed, or that there was no further discussion, debate or action.\n"
        "- No filler or interpretation (for example \"indicating broad agreement\" or \"signaling the end of "
        "the session\").\n"
        "- Never write [to be confirmed] in the summary.\n"
        "- Use only the facts in the notes. Do not add anything.\n"
        "- Write complete sentences, with capital letters and full stops.\n\n"
        f"NOTES:\n{notes}"
    )
