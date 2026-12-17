# SPDX-License-Identifier: AGPL-3.0-or-later
"""Staff, legal and personal matters raised in open session get a note; nothing is moved or deleted."""

import pytest
from docx import Document

from minutes import checks
from minutes.pipeline import NO_MOTION_NOTE, SENSITIVE_NOTE, MeetingInfo, Minutes, Section
from minutes.writer import write_docx


@pytest.mark.parametrize("text", [
    "The board discussed the coordinator's performance issues.",
    "There was a grievance from a kitchen volunteer.",
    "The landlord may sue over the damage deposit.",
    "Our lawyer advised against signing.",
    "A volunteer reported harassment at the warehouse.",
    "The salary of the executive director was discussed.",
    "Staff shared a client's medical condition.",
    "That the Executive Director's salary be increased to $68,000 effective April 1.",
    "The committee recommended a salary increase for the program manager.",
    "A volunteer reported inappropriate comments and unwanted touching by another volunteer.",
    "One applicant's police check showed a 2018 fraud conviction.",
    "The applicant has a criminal record.",
])
def test_sensitive_matters_are_found(text):
    assert checks.sensitive_matter(text)


@pytest.mark.parametrize("text", [
    "The board will run the fee waiver policy by a lawyer for a legal review.",
    "Members confirmed the society's legal name.",
    "The staff appreciation lunch is in May.",
    "Hiring an Administrative Assistant: the posting closes June 1.",
    "Jennifer raised concerns about the furnace.",
    "The mental health first aid workshop was well attended.",
    "Tyler sent regrets because he is sick.",
    "The salaries and benefits line is on budget.",
    "All new volunteers must complete a police check before starting.",
    "The board spoke with conviction about the new strategic plan's goals.",
])
def test_ordinary_business_is_not_flagged(text):
    assert not checks.sensitive_matter(text)


def _texts(path):
    return [p.text for p in Document(str(path)).paragraphs]


def test_note_written_and_text_kept(tmp_path):
    section = Section("6", "Staffing", paragraphs=["The board discussed a grievance."], check_sensitive=True)
    minutes = Minutes("Riverside Community Food Network", "Board of Directors Meeting", MeetingInfo(),
                      [section], False)
    texts = _texts(write_docx(minutes, tmp_path / "m.docx"))
    assert "The board discussed a grievance. " + SENSITIVE_NOTE in texts


def test_both_notes_together(tmp_path):
    section = Section("6", "Staffing", paragraphs=["Agreed to seek legal advice."],
                      check_sensitive=True, check_no_motion=True)
    minutes = Minutes("", "Board of Directors Meeting", MeetingInfo(), [section], False)
    texts = _texts(write_docx(minutes, tmp_path / "m.docx"))
    assert f"Agreed to seek legal advice. {NO_MOTION_NOTE} {SENSITIVE_NOTE}" in texts


def test_notes_are_highlighted(tmp_path):
    from docx.enum.text import WD_COLOR_INDEX
    section = Section("6", "Staffing", paragraphs=["A grievance."], check_sensitive=True)
    minutes = Minutes("", "Board of Directors Meeting", MeetingInfo(), [section], False)
    doc = Document(str(write_docx(minutes, tmp_path / "m.docx")))
    runs = [r for p in doc.paragraphs for r in p.runs if r.text == SENSITIVE_NOTE]
    assert runs and runs[0].font.highlight_color == WD_COLOR_INDEX.YELLOW
