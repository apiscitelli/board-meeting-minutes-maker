# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agreements made without a formal motion get a note asking the secretary to check them."""

from docx import Document

from minutes import checks
from minutes.pipeline import NO_MOTION_NOTE, MeetingInfo, Minutes, Motion, Section
from minutes.writer import write_docx, write_in_camera_docx


def test_decision_with_no_motion_is_flagged():
    assert checks.agreed_without_motion(["The board agreed to move the volunteer picnic to June 14."], [])


def test_decision_restating_a_motion_is_not_flagged():
    motion = "THAT the board approve the 2027 operating budget as presented."
    assert not checks.agreed_without_motion(["The 2027 operating budget was approved."], [motion])


def test_decision_that_mentions_a_motion_is_not_flagged():
    assert not checks.agreed_without_motion(["The motion to buy a new freezer carried."], [])


def test_no_decisions_no_flag():
    assert not checks.agreed_without_motion([], ["THAT the minutes be approved."])


def test_other_decision_beside_a_motion_is_flagged():
    motion = "THAT the board approve the 2027 operating budget as presented."
    decisions = ["The 2027 operating budget was approved.",
                 "Staff were asked to look for a cheaper pavilion for the volunteer picnic."]
    assert checks.agreed_without_motion(decisions, [motion])


def _texts(path):
    return [p.text for p in Document(str(path)).paragraphs]


def _minutes(section, **kw):
    return Minutes("Riverside Community Food Network", "Board of Directors Meeting", MeetingInfo(),
                   [section], used_agenda=False, **kw)


def test_note_goes_once_at_the_end_of_the_summary(tmp_path):
    section = Section("4", "Summer Picnic", decisions=["Move the picnic to June 14."],
                      paragraphs=["The board discussed the date.", "The board agreed to move it to June 14."],
                      check_no_motion=True)
    texts = _texts(write_docx(_minutes(section), tmp_path / "m.docx"))
    joined = "\n".join(texts)
    assert joined.count(NO_MOTION_NOTE) == 1
    assert "The board agreed to move it to June 14. " + NO_MOTION_NOTE in texts


def test_note_on_last_decision_when_there_is_no_summary(tmp_path):
    section = Section("4", "Summer Picnic", decisions=["Picnic on June 14.", "Use the east pavilion."],
                      check_no_motion=True)
    texts = _texts(write_docx(_minutes(section), tmp_path / "m.docx"))
    assert "Use the east pavilion. " + NO_MOTION_NOTE in texts
    assert "Picnic on June 14." in texts


def test_no_note_when_not_flagged(tmp_path):
    section = Section("5", "Budget", paragraphs=["The Treasurer presented the budget."],
                      motions=[Motion("THAT the budget be approved", "Maria Lopez", "John Chen", "Carried")])
    assert NO_MOTION_NOTE not in "\n".join(_texts(write_docx(_minutes(section), tmp_path / "m.docx")))


def test_in_camera_document_gets_the_note_too(tmp_path):
    closed = Section("", "In-Camera Session", paragraphs=["The board agreed to review the lease."],
                     check_no_motion=True)
    minutes = _minutes(Section("1", "Call to Order", paragraphs=["Called to order."]),
                       in_camera_sections=[closed])
    path = write_in_camera_docx(minutes, tmp_path / "m.docx")
    assert NO_MOTION_NOTE in "\n".join(_texts(path))
