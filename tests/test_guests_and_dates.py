# SPDX-License-Identifier: AGPL-3.0-or-later
"""The whole board called guests, a year nobody said on a due date, and the organization given as the
place (all seen in minutes of examples/sample_transcript.txt made with qwen3:8b on 28 Dec 2026)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from minutes import checks  # noqa: E402
from minutes.readers import read_document  # noqa: E402
from minutes.pipeline import Settings, generate_minutes  # noqa: E402
from test_pipeline import FakeClient  # noqa: E402

EXAMPLES = ROOT / "examples"
BOARD = ["Maria Lopez", "Grace Chen", "Priya Singh", "James Wilson", "Kevin Brown", "Laura Tremblay"]


class EveryoneIsAGuest(FakeClient):
    def chat_json(self, system, user, schema):
        reply = super().chat_json(system, user, schema)
        info = reply.get("meeting_info")
        if info:
            info["present"], info["guests"] = [], BOARD + ["Daniel Okafor"]
            info["location"] = "Riverside Community Food Network"
        for section in reply.get("sections") or []:
            for item in section.get("action_items") or []:
                item["due"] = "January 2026"
        return reply


def test_attendance_place_and_due_dates():
    minutes = generate_minutes(EveryoneIsAGuest(with_agenda=True), read_document(EXAMPLES / "sample_transcript.txt"),
                               read_document(EXAMPLES / "sample_agenda.txt"),
                               Settings(org_name="Testing Organization", chunk_words=500, overlap_words=60))
    assert sorted(minutes.info.present) == sorted(BOARD)
    assert minutes.info.guests == ["Daniel Okafor"]
    assert minutes.info.location == ""
    dues = [a.due for s in minutes.sections for a in s.action_items]
    assert "January" in dues and not any("2026" in due for due in dues)


def test_a_year_stays_when_it_was_said():
    assert checks.drop_unsaid_year("January 2026", "bring options to the January meeting") == "January"
    assert checks.drop_unsaid_year("March 31, 2027", "I'll have it by March thirty-first, twenty twenty-seven") == "March 31, 2027"
    assert checks.drop_unsaid_year("", "") == ""


def test_a_real_place_stays():
    assert not checks.is_organization("Community Room, 45 King Street", "Riverside Network\nAgenda", "Maria: Hello.")
    assert not checks.is_organization("", "", "")


def test_guests_need_a_reason():
    text = "Helen Park: Jennifer Ade is our auditor and Omar Haddad is recording.\nOmar Haddad: I manage the staff list."
    assert checks.shown_as_guest("Jennifer Ade", text)
    assert not checks.shown_as_guest("Omar Haddad", text)
