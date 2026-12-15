# SPDX-License-Identifier: AGPL-3.0-or-later
"""Step 5: DRAFT on every page, the time wording before a run, and the Windows helpers off Windows."""

from docx import Document

from minutes import eta, winsys
from minutes.pipeline import MeetingInfo, Minutes, Section
from minutes.writer import CONFIDENTIAL_MARK, DRAFT_MARK, write_docx


def _minutes():
    return Minutes(org_name="Sample Org", meeting_type="Board of Directors Meeting", info=MeetingInfo(), used_agenda=False,
                   sections=[Section(number="1", title="Budget", paragraphs=["The budget was reviewed."])])


def test_draft_mark_is_in_the_page_header(tmp_path):
    doc = Document(str(write_docx(_minutes(), tmp_path / "m.docx")))
    header = " ".join(p.text for p in doc.sections[0].header.paragraphs)
    assert DRAFT_MARK in header
    assert CONFIDENTIAL_MARK not in header
    body = " ".join(p.text for p in doc.paragraphs)
    assert "DRAFT" not in body  # once, in the header of every page; not repeated in the text


def test_confidential_document_header(tmp_path):
    doc = Document(str(write_docx(_minutes(), tmp_path / "c.docx", confidential=True)))
    header = " ".join(p.text for p in doc.sections[0].header.paragraphs)
    assert CONFIDENTIAL_MARK in header and DRAFT_MARK in header


def test_describe_total():
    assert eta.describe_total(30) == "about 1 minute"
    assert eta.describe_total(4 * 60) == "about 4 minutes"
    assert eta.describe_total(48 * 60) == "about 50 minutes"
    assert eta.describe_total(60 * 60) == "about 1 hour"
    assert eta.describe_total(77 * 60) == "about 1 hour 15 minutes"
    assert eta.describe_total(150 * 60) == "about 2 hours 30 minutes"


def test_windows_helpers_do_nothing_elsewhere():
    if winsys.IS_WINDOWS:
        return
    with winsys.keep_awake() as awake:
        assert awake is False
    assert winsys.Notifier(None).show("t", "m") is False
    assert winsys.flash(None) is False
