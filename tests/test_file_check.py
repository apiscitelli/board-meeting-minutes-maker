# SPDX-License-Identifier: AGPL-3.0-or-later
"""The quick file check before generating: uses made-up files only."""

from pathlib import Path

import pytest

from minutes.engine import LlamaServerEngine
from minutes.file_check import check_files
from minutes.readers import read_document
from minutes.transcripts import normalize_transcript

ROOT = Path(__file__).resolve().parents[1]
SYN = ROOT / "tests" / "fixtures" / "synthetic"
TRANSCRIPTS = [SYN / "agm_june.txt", SYN / "board_october.txt", SYN / "finance_committee.txt",
               SYN / "zoom_board.vtt", ROOT / "examples" / "sample_transcript.txt"]
AGENDAS = [SYN / "agm_june.agenda.txt", SYN / "board_october.agenda.txt", ROOT / "examples" / "sample_agenda.txt"]

MINUTES = """Maplewood Literacy Society
Minutes of the Board of Directors Meeting
Present: Maria Lopez (Chair), Kevin Brown, Grace Liu
Regrets: Sam Patel
Recording Secretary: Jennifer Adeyemi
1. Call to Order
The meeting was called to order at 6:32 p.m. by the Chair.
2. Approval of the Agenda
Motion: That the agenda be approved as presented.
Moved by: Kevin Brown. Seconded by: Grace Liu. CARRIED.
3. Treasurer's Report
The Treasurer presented the third-quarter statements. Revenue was on budget and expenses were slightly
below the forecast for the period. The committee recommended no change to the reserve policy.
Motion: That the third-quarter financial statements be received.
Moved by: Grace Liu. Seconded by: Maria Lopez. CARRIED.
4. Spring Gala
The board reviewed three possible dates for the spring gala and the venue options available.
Action items: Kevin Brown to confirm the venue booking by November 1.
5. Adjournment
The meeting adjourned at 7:41 p.m.
""" * 2

REPORT = """Annual Report on Community Literacy Programs
This report summarizes the outcomes of the society's literacy programs over the past fiscal year.
Program enrolment increased across all three locations, with the largest growth in the evening
English conversation circles. Volunteer tutor hours rose to a record level, supported by a new
online training module that was introduced in the spring. The society secured two new multi-year
grants, which will fund the expansion of family literacy sessions to the east branch library.
Challenges remain in recruiting tutors for daytime sessions and in reaching learners who do not
have reliable internet access at home. The board has approved a plan to address these gaps,
including partnerships with two community centres and a lending program for tablets.
""" * 3


def read(path):
    return normalize_transcript(read_document(path))


@pytest.mark.parametrize("path", TRANSCRIPTS, ids=lambda p: p.name)
def test_real_looking_transcripts_pass(path):
    assert check_files(read(path)).concerns == []


@pytest.mark.parametrize("transcript", TRANSCRIPTS[:2], ids=lambda p: p.name)
@pytest.mark.parametrize("agenda", AGENDAS, ids=lambda p: p.name)
def test_transcript_with_agenda_passes(transcript, agenda):
    assert check_files(read(transcript), read_document(agenda), transcript, agenda).concerns == []


@pytest.mark.parametrize("path", AGENDAS, ids=lambda p: p.name)
def test_agenda_in_transcript_box(path):
    concerns = check_files(read(path)).concerns
    assert len(concerns) == 1 and "agenda or a list" in concerns[0].message


def test_minutes_in_transcript_box():
    concerns = check_files(MINUTES).concerns
    assert len(concerns) == 1 and "finished minutes" in concerns[0].message


def test_report_in_transcript_box():
    concerns = check_files(REPORT).concerns
    assert len(concerns) == 1 and "doesn't read like a conversation" in concerns[0].message


def test_very_short_transcript():
    concerns = check_files("Maria: Okay, let's start. I think we have everyone.").concerns
    assert len(concerns) == 1 and "very short" in concerns[0].message


def test_same_file_twice():
    path = TRANSCRIPTS[0]
    concerns = check_files(read(path), read_document(path), path, path).concerns
    assert len(concerns) == 1 and "same file" in concerns[0].message


def test_swapped_files_offer_a_swap():
    transcript, agenda = TRANSCRIPTS[4], AGENDAS[2]
    concerns = check_files(read(agenda), read_document(transcript), agenda, transcript).concerns
    assert len(concerns) == 1 and concerns[0].offer_swap


def test_minutes_in_agenda_box():
    concerns = check_files(read(TRANSCRIPTS[0]), MINUTES).concerns
    assert len(concerns) == 1 and "previous meeting" in concerns[0].message


def test_long_document_in_agenda_box():
    concerns = check_files(read(TRANSCRIPTS[0]), REPORT * 10).concerns
    assert len(concerns) == 1 and "long" in concerns[0].message


def test_graphics_card_name_from_engine_log(tmp_path):
    log = tmp_path / "engine.log"
    log.write_text("old run\nggml_vulkan: 0 = Old Card (Old) | uma: 0\n", encoding="utf-8")
    e = LlamaServerEngine(tmp_path / "model.gguf", "vulkan", log_file=log)
    e._log_start = log.stat().st_size
    with open(log, "a", encoding="utf-8") as f:
        f.write("ggml_vulkan: Found 1 Vulkan devices:\n"
                "ggml_vulkan: 0 = Intel(R) UHD Graphics (Intel Corporation) | uma: 1 | fp16: 1\n")
    assert e.graphics_name() == "Intel(R) UHD Graphics"
    assert LlamaServerEngine(tmp_path / "model.gguf", "cpu", log_file=log).graphics_name() is None
