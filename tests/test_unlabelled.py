# SPDX-License-Identifier: AGPL-3.0-or-later
"""Transcripts without speaker names (T2): detection, joining Vibe's pieces, and the colon bug.

All meetings here are made up."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes import checks, prompts  # noqa: E402
from minutes.checks import _Lines  # noqa: E402
from minutes.pipeline import Settings, generate_minutes  # noqa: E402
from minutes.readers import read_document  # noqa: E402
from minutes.transcripts import is_unlabelled, join_pieces, label_kind, normalize_transcript  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def _transcripts(folder: str, pattern: str = "*") -> list[Path]:
    skip = (".key.", ".agenda.", "attendees", "agenda", "terms", "README")
    return [p for p in sorted((FIXTURES / folder).glob(pattern))
            if not any(s in p.name for s in skip) and p.suffix not in (".json", ".mp3")]


def _kind(path: Path) -> str:
    return label_kind(normalize_transcript(read_document(path)))


# ------------------------------------------------------------------ detection
@pytest.mark.parametrize("path", _transcripts("synthetic") + _transcripts("in_camera")
                         + [ROOT / "examples" / "sample_transcript.txt"], ids=lambda p: p.name)
def test_every_labelled_fixture_is_labelled(path):
    assert _kind(path) == "named"


@pytest.mark.parametrize("path", _transcripts("variants", "*.unlabelled.txt")
                         + _transcripts("variants", "*.timestamped.txt") + _transcripts("vibe"),
                         ids=lambda p: p.name)
def test_unlabelled_variants_and_real_vibe_files_are_unlabelled(path):
    assert _kind(path) == "none"


@pytest.mark.parametrize("path", _transcripts("variants", "*.speakers.txt"), ids=lambda p: p.name)
def test_speaker_n_only_is_its_own_case(path):
    text = path.read_text()
    assert label_kind(text) == "speakers"
    assert not is_unlabelled(text)  # who said what is known; only the names are missing


@pytest.mark.parametrize("text", [
    "Maria Lopez: Okay, let's start.\nMaria Lopez: First, the agenda.\nMaria Lopez: Thanks, everyone.\n",
    "Maria Lopez: Okay, let's start.\nTom Reed: Hi.\nMaria Lopez: First, the agenda.\nTom Reed: So moved.\n",
    "Lopez, Maria: Okay, let's start.\nReed, Tom: Hi.\nLopez, Maria: First, the agenda.\n",
    "Weekly call\nFT Ola Berg L101: Hello.\nFT Ola Berg L101: Let's begin.\nDkim's iPad: Hi.\n",
    "Maria Lopez: Okay, let's start.\n\nFirst the agenda is in your package.\n\nAny changes?\n"
    "Tom Reed: None from me.\n\nI think it's fine.\n\nLet's go.\nMaria Lopez: Good.\nTom Reed: Yes.\n",
    "[00:01] Maria Lopez: Okay.\n[00:05] Tom Reed: Hi.\n[00:09] Maria Lopez: First.\n[00:12] Tom Reed: Sure.\n",
    "00:00:01 Maria Lopez: Okay.\n00:00:05 Tom Reed: Hi.\n00:00:09 Maria Lopez: First.\n00:00:12 Tom Reed: Ok.\n",
    "Jan van der Berg: Okay.\nAna de la Cruz: Hi.\nJan van der Berg: First.\nAna de la Cruz: Sure.\n",
    "Lopez, Maria (External): Okay.\nReed, Tom (she/her): Hi.\nLopez, Maria (External): First.\n"
    "Reed, Tom (she/her): Sure.\n",
    "**Maria Lopez:** Okay.\n**Tom Reed:** Hi.\n**Maria Lopez:** First.\n**Tom Reed:** Sure.\n",
    "- Maria Lopez: Okay.\n- Tom Reed: Hi.\n- Maria Lopez: First.\n- Tom Reed: Sure.\n",
], ids=["one speaker", "two speakers", "last, first", "id tags and devices", "turns over several paragraphs",
        "bracket timestamps", "plain timestamps", "name particles", "last, first with a tag", "markdown bold",
        "list marks"])
def test_teams_files_with_one_or_two_speakers_stay_labelled(text):
    assert label_kind(text) == "named"


@pytest.mark.parametrize("label", ["SPEAKER_00", "Speaker A", "Speaker 3", "Unknown Speaker"])
def test_diarization_labels_are_speaker_n(label):
    text = f"{label}: Okay.\nSpeaker 1: Hi.\n{label}: First.\nSpeaker 1: Sure.\n"
    assert label_kind(text) == "speakers"


def test_phrases_before_a_colon_are_not_labels():
    text = ("Okay everyone, it's 7:30, so let's start.\nThe motion reads: that we approve the budget.\n"
            "Next item: the audit.\nWe start at 7: sharp.\nThanks everyone for coming tonight.\n")
    assert label_kind(text) == "none"


# ------------------------------------------------------------------ joining pieces
def test_a_motion_split_over_three_pieces_is_one_line_and_found_with_its_mover():
    text = "Okay, next.\n\nI move that we\n\napprove the budget\n\nas presented.\n\n- Second.\n"
    lines = join_pieces(text).splitlines()
    assert "I move that we approve the budget as presented." in lines
    assert lines[-1] == "Second."  # "- " starts a new line and is removed
    assert "That we approve the budget as presented." in checks.spoken_motions(join_pieces(text))
    # Without names, "I move" says nobody's name; a mover named aloud across the pieces is found.
    named = "Okay, next.\n\nMaria Lopez moves that we\n\napprove the budget\n\nas presented.\n\n- Second.\n"
    found = _Lines(join_pieces(named), unlabelled=True)
    assert len(found.texts) == 3
    assert found.find_mover("That we approve the budget as presented")[0] == "Maria Lopez"


@pytest.mark.parametrize("text,mover,seconder", [
    ("That's seconded by Tom Reed.", [], ["Tom Reed"]),
    ("Motion seconded by Tom Reed.", [], ["Tom Reed"]),
    ("Grace Liu moved by-law twelve be adopted.", ["Grace Liu"], []),
    ("Grace Liu has moved by consent.", ["Grace Liu"], []),
    ("It's been moved by Maria Lopez.", ["Maria Lopez"], []),
])
def test_moved_by_and_seconded_by(text, mover, seconder):
    lines = _Lines(text, unlabelled=True)
    assert lines.credited(0, "move") == mover
    assert lines.credited(0, "second") == seconder


def test_titles_and_company_words_dont_end_a_sentence():
    text = "Seconded by Rev. Ola Berg and Prof. Lee of Acme Inc. Thank you.\n"
    assert join_pieces(text).splitlines() == ["Seconded by Rev. Ola Berg and Prof. Lee of Acme Inc. Thank you."]


@pytest.mark.parametrize("dash", ["- ", "-", "– "])
def test_dash_forms_start_a_new_speaker(dash):
    assert join_pieces(f"Is there a seconder?\n\n{dash}Seconded.\n").splitlines() == [
        "Is there a seconder?", "Seconded."]


def test_a_mover_named_across_pieces_is_found():
    text = "That's moved by\n\nMaria Lopez and seconded\n\nby Tom Reed. All in\n\nfavour? Carried.\n"
    lines = _Lines(join_pieces(text), unlabelled=True)
    movers = [n for i in range(len(lines.texts)) for n in lines.credited(i, "move")]
    seconders = [n for i in range(len(lines.texts)) for n in lines.credited(i, "second")]
    assert movers == ["Maria Lopez"] and seconders == ["Tom Reed"]


def test_long_paragraphs_become_one_sentence_per_line():
    text = (FIXTURES / "vibe" / "default.txt").read_text()
    lines = join_pieces(text).splitlines()
    assert len(lines) > 30
    assert "We're now in camera." in lines
    assert all(len(line.split()) < 60 for line in lines)


def test_lowercase_piece_continues_and_abbreviations_dont_split():
    assert join_pieces("We thank Dr. Patel for\n\nher report. it was clear.\n") == (
        "We thank Dr. Patel for her report. it was clear.")


def test_labelled_transcripts_are_not_joined(monkeypatch):
    """The pipeline only joins unlabelled transcripts; a labelled one reaches the model line for line."""
    from minutes import transcripts
    calls = []
    monkeypatch.setattr(transcripts, "join_pieces", lambda t: calls.append(t) or t)
    text = normalize_transcript((ROOT / "examples" / "sample_transcript.txt").read_text())
    client = _RecordingClient()
    generate_minutes(client, text, None, Settings())
    assert not calls
    for line in text.splitlines()[:5]:
        assert any(line in u for u in client.users)
    generate_minutes(_RecordingClient(), COLON_MEETING, None, Settings())
    assert len(calls) == 1


# ------------------------------------------------------------------ the colon bug
COLON_MEETING = (
    "Okay everyone, it's 7:30, I move that we approve the budget as presented.\n\n"
    "- Seconded.\n\nThe motion reads: that we approve the budget as presented.\n\n"
    "Next item: the audit. All in favour? Carried.\n"
)


def test_no_line_is_read_as_name_text_when_unlabelled():
    lines = _Lines(join_pieces(COLON_MEETING), unlabelled=True)
    assert set(lines.speakers) == {""}
    assert not [n for i in range(len(lines.texts)) for n in lines.credited(i, "move")]
    # The old behaviour, for comparison: the clock time made "Okay everyone, it's 7" a speaker.
    assert "Okay everyone, it's 7" in _Lines(COLON_MEETING).speakers


class _RecordingClient:
    """A fake model that names the colon phrases as people, to check the program removes them."""

    model = "fake"

    def __init__(self):
        self.users: list[str] = []

    def chat_json(self, system, user, schema):
        self.users.append(user)
        if "sections" in schema.get("properties", {}):
            return {"meeting_info": {"chair": "", "recorder": "", "called_to_order_time": "",
                                     "adjourned_time": "", "present": ["Next item", "The motion reads"],
                                     "regrets": [], "guests": []},
                    "sections": [{"agenda_item": "Budget", "key_points": ["Budget approved"], "decisions": [],
                                  "action_items": [],
                                  "motions": [{"motion": "That we approve the budget as presented",
                                               "moved_by": "Okay everyone, it's 7", "seconded_by": "",
                                               "result": "Carried", "vote_details": ""}]}]}
        if schema is prompts.SUMMARY_SCHEMA:
            return {"paragraphs": ["The budget was approved."]}
        if "topics" in str(schema) or "headings" in str(schema):
            return {"topics": [{"title": "Budget", "items": ["Budget"]}]}
        return {}


def test_colon_phrases_never_become_speaker_attendee_or_mover():
    client = _RecordingClient()
    minutes = generate_minutes(client, normalize_transcript(COLON_MEETING), None, Settings())
    people = minutes.info.present + [m.moved_by for s in minutes.sections for m in s.motions]
    for phrase in ("Okay everyone", "it's 7", "Next item", "The motion reads", "Motion reads"):
        assert not any(phrase.lower() in p.lower() for p in people), phrase



def test_colon_phrases_never_reach_the_names_note(monkeypatch):
    seen = []
    real = prompts.known_names_note
    monkeypatch.setattr(prompts, "known_names_note", lambda speakers, *a: seen.append(list(speakers)) or real(speakers, *a))
    generate_minutes(_RecordingClient(), normalize_transcript(COLON_MEETING), None, Settings())
    assert seen == [[]]


def test_in_camera_found_when_words_come_before_a_colon():
    from minutes import incamera
    text = join_pieces("Okay. We're going in camera now: it's 8:15.\n\nWe discussed a staff matter.\n\n"
                       "We're back in open session at 8:40.\n")
    sessions = incamera.find_sessions(text).sessions
    assert len(sessions) == 1 and sessions[0].start_time.startswith("8:15")


def test_settings_can_force_unlabelled_and_the_callers_settings_are_untouched():
    text = "Maria Lopez: I move that we approve the budget as presented.\nTom Reed: Seconded.\n" * 2
    forced = _Lines(text, unlabelled=True)
    assert set(forced.speakers) == {""}
    settings = Settings()
    generate_minutes(_RecordingClient(), COLON_MEETING, None, settings)
    assert settings.unlabelled is None  # decided afresh for each meeting


def test_command_line_labelled_and_unlabelled_cannot_both_be_given():
    from minutes import __main__ as cli
    with pytest.raises(SystemExit):
        cli.main(["x.txt", "--labelled", "--unlabelled"])
