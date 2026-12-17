# SPDX-License-Identifier: AGPL-3.0-or-later
"""Conflict of interest declarations: captured only when the transcript backs them up."""

from docx import Document

from minutes import checks
from minutes.pipeline import Conflict, MeetingInfo, Minutes, Section, merge_info
from minutes.writer import TBC, conflict_sentences, write_docx

ASKED = """Helen Park: Before we start, does anyone have a conflict of interest to declare?
Maria Lopez: Yes. I need to declare a conflict on the lease renewal, my brother owns the building.
Helen Park: Thank you, Maria. You'll step out for that item.
"""
NOT_ASKED = """Helen Park: Let's go to the treasurer's report.
John Chen: Revenue was up this quarter.
"""


def _info(**kw):
    return MeetingInfo(present=["Helen Park", "Maria Lopez"], **kw)


def test_asked_is_detected():
    assert checks.conflicts_asked(ASKED)
    assert not checks.conflicts_asked(NOT_ASKED)
    assert checks.conflicts_asked("Chair: Any declarations of interest? Hearing none, we'll continue.")


def test_backed_declaration_is_kept():
    info = _info(conflicts=[Conflict("Maria Lopez", "lease renewal", "left the meeting",
                                     "I need to declare a conflict on the lease renewal")])
    assert checks.check_conflicts(info, ASKED) == 0
    assert [c.name for c in info.conflicts] == ["Maria Lopez"]
    assert not info.conflicts_unclear


def test_invented_declaration_is_dropped():
    info = _info(conflicts=[Conflict("John Chen", "budget", "", "I have a conflict on the budget")])
    assert checks.check_conflicts(info, NOT_ASKED) == 1
    assert info.conflicts == []
    assert info.conflicts_unclear  # something was claimed, so don't write "None were declared"


def test_declaration_the_model_missed_makes_it_unclear():
    info = _info()
    checks.check_conflicts(info, ASKED)
    assert info.conflicts_unclear


def test_sentences():
    info = _info(conflicts=[Conflict("Maria Lopez", "the lease renewal", "left the meeting")])
    assert conflict_sentences(info) == [
        "Maria Lopez declared a conflict of interest regarding the lease renewal and left the meeting for that item."]
    info = _info(conflicts=[Conflict("Maria Lopez", "", "did not vote")])
    assert conflict_sentences(info) == ["Maria Lopez declared a conflict of interest and did not vote on it."]
    assert conflict_sentences(_info(conflicts_asked=True)) == ["None were declared."]
    assert conflict_sentences(_info()) == []  # never came up: say nothing
    assert TBC in conflict_sentences(_info(conflicts_asked=True, conflicts_unclear=True))[0]


def test_merge_info_reads_and_dedupes():
    info = MeetingInfo()
    entry = {"name": "Maria Lopez", "item": "Lease", "action": "left the meeting", "quote": "I need to declare"}
    merge_info(info, {"conflicts": [entry, dict(entry), {"name": "", "item": "x"}, "junk"]})
    merge_info(info, {"conflicts": [dict(entry, action="weird")]})
    assert len(info.conflicts) == 1 and info.conflicts[0].action == "left the meeting"


def _texts(path):
    return [p.text for p in Document(str(path)).paragraphs]


def _minutes(sections, info):
    return Minutes("Riverside Community Food Network", "Board of Directors Meeting", info, sections, False)


def test_written_under_attendance(tmp_path):
    info = _info(conflicts_asked=True)
    texts = _texts(write_docx(_minutes([Section("1", "Treasurer's Report", paragraphs=["Received."])], info),
                              tmp_path / "m.docx"))
    assert any(t.startswith("Conflicts of interest") and "None were declared." in t for t in texts)


def test_nothing_written_when_never_raised(tmp_path):
    texts = _texts(write_docx(_minutes([Section("1", "Report", paragraphs=["Received."])], _info()),
                              tmp_path / "m.docx"))
    assert not any("onflict" in t for t in texts)


def test_written_in_the_agenda_item(tmp_path):
    info = _info(conflicts=[Conflict("Maria Lopez", "the lease renewal", "left the meeting")])
    sections = [Section("2", "Declarations of Conflict of Interest", key_points=["Maria declared."],
                        paragraphs=["Maria mentioned her brother."]),
                Section("3", "Lease Renewal", paragraphs=["Discussed."])]
    texts = _texts(write_docx(_minutes(sections, info), tmp_path / "m.docx"))
    assert "Maria Lopez declared a conflict of interest regarding the lease renewal and left the meeting " \
           "for that item." in texts
    assert "Maria mentioned her brother." not in texts
    assert not any(t.startswith("Conflicts of interest") for t in texts)


def test_not_in_the_confidential_document(tmp_path):
    info = _info(conflicts_asked=True)
    texts = _texts(write_docx(_minutes([Section("", "In-Camera Session", paragraphs=["x"])], info),
                              tmp_path / "m.docx", confidential=True))
    assert not any("onflict" in t for t in texts)
