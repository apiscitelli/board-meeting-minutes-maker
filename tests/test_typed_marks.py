# SPDX-License-Identifier: AGPL-3.0-or-later
"""Marks as people really type them, and transcripts in layouts that a tester found the app read wrongly."""

import docx
import pytest
from docx.oxml import parse_xml

from minutes.incamera import by_sentence, find_sessions, split
from minutes.readers import ReadError, read_document
from minutes.transcripts import normalize_transcript

GOES, BACK = "Ann Lee: We are now in camera.", "Ann Lee: We're back in open session."
PAIR = "[In camera starts]\nCy Orr: private two.\n[In camera ends]"


def report(kind, count):
    return "\n".join(f"{['Ann Lee', 'Bob Roy', 'Dee Fox'][i % 3]}: Report {kind} number {i} is on track." for i in range(count))


def parted(text):
    whole = by_sentence(normalize_transcript(text))
    found = find_sessions(whole)
    return found, *split(whole, found.sessions)


@pytest.mark.parametrize("start, end", [
    ("[In camra starts]", "[In camera ens]"), ("In camera starts", "In camera ends"), ("(in-camera start)", "(in-camera end)"),
    ("[In camera starts", "[In camera ends"), ("[in – camera starts]", "[in – camera ends]"), ("[In camera stars]", "[In camera ends]"),
    ("[In camera - starts 7:20 pm]", "[In camera - ends 7:40 pm]"), ("[Private session starts]", "[Private session ends]"),
    ("[Private starts]", "[Private ends]"), ("[On camera starts]", "[On camera ends]"), ("[In camera: opens]", "[In camera: closes]"),
])
def test_a_mark_is_understood_however_it_is_typed(start, end):
    found, still_open, closed = parted(f"{report('a', 6)}\n{start}\nBob Roy: SECRET.\n{end}\nAnn Lee: The gala is Friday.")
    assert len(found.sessions) == 1 and "SECRET" in closed[0]
    assert "SECRET" not in still_open and "The gala" in still_open


def test_a_mark_that_is_not_clear_gives_a_warning_and_other_brackets_do_not():
    assert parted(f"{report('a', 6)}\n[camera part ends?]\nBob Roy: SECRET.\n{report('b', 20)}")[0].unclear
    for ordinary in ("[camera off]", "[laughter]", "[Report starts]"):
        assert not parted(f"{report('a', 6)}\n{ordinary}\n{report('b', 6)}")[0].unclear


@pytest.mark.parametrize("text, count, unclear", [
    (f"{GOES}\nBob Roy: SECRET one.\nCy Orr: SECRET more.\n{BACK}\n{report('b', 10)}\n{PAIR}\n{report('c', 6)}", 2, False),
    (f"{PAIR}\n{report('b', 3)}\n{GOES}\nBob Roy: SECRET one.\n{BACK}\n{report('c', 6)}", 2, False),
    (f"{GOES}\nBob Roy: SECRET one.\n{report('p', 20)}\n{PAIR}\n{report('c', 6)}", 1, True),
    (f"{GOES}\nBob Roy: SECRET one.\n{report('p', 30)}\n{PAIR}\n{BACK}\n{report('c', 6)}", 1, True),
    (f"{GOES}\n{PAIR}\nBob Roy: SECRET one.\n{report('p', 30)}\n{BACK}\n{report('c', 6)}", 1, True),
    (f"[In camera starts]\n[In camera ends]\n{GOES}\nBob Roy: SECRET one.\n{BACK}\n{report('c', 6)}", 1, True),
])
def test_marks_can_make_more_private_never_less(text, count, unclear):
    found, still_open, _ = parted(f"{report('a', 6)}\n{text}")
    assert "SECRET" not in still_open and "private two" not in still_open
    assert "Report c number 5" in still_open
    assert (len(found.sessions), found.unclear) == (count, unclear)


def test_good_marks_do_not_hide_the_doubt_about_another_part():
    assert parted(f"{report('a', 6)}\n{PAIR}\n{report('b', 20)}\nAnn Lee: Staff, thanks for coming tonight.\nBob Roy: SECRET."
                  f"\n{report('p', 12)}\nAnn Lee: We're now back in open session.\n{report('c', 6)}")[0].unclear


def test_a_mark_beside_a_name_or_between_captions():
    for start, end in (("[In camera starts] Bob Roy: SECRET.", "[In camera ends] Ann Lee: The gala is Friday."),
                       ("Bob Roy [In camera starts]: SECRET.", "Ann Lee [In camera ends]: The gala is Friday.")):
        _, still_open, _ = parted(f"{report('a', 6)}\n{start}\n{end}")
        assert "SECRET" not in still_open and "Ann Lee: The gala is Friday." in still_open

    def cue(n, words):
        return f"{n}\n00:00:0{n}.000 --> 00:00:0{n}.900\n{words}"
    wanted = "Ann: The roof.\n[In camera starts]\nBob: SECRET.\n[In camera ends]\nAnn: The gala."
    for name in ("{}: ", "<v {}>"):
        ann, bob = name.format("Ann"), name.format("Bob")
        for gap in ("\n", "\n\n"):
            text = gap.join([cue(1, ann + "The roof."), "[In camera starts]", cue(2, bob + "SECRET."), "[In camera ends]",
                             cue(3, ann + "The gala.")])
            assert normalize_transcript("WEBVTT\n\n" + text) == wanted
    assert normalize_transcript("WEBVTT\n\n" + cue(1, "<v Ann>Okay.</v>\n<v Bob>We are now in camera.</v>")
                                + "\n\n" + cue(2, "<v Cy>One.</v> <v Dee>Two.</v>")) \
        == "Ann: Okay.\nBob: We are now in camera.\nCy: One.\nDee: Two."


def test_the_time_beside_a_mark_is_only_used_when_it_is_the_time_of_day():
    for said, time in (("The gala starts at 6:30 on Friday.", ""), ("I sold it at 9:15.", ""), ("It's 7:20.", "7:20")):
        assert parted(f"Ann Lee: Hello.\nAnn Lee: {said}\n{PAIR}\nAnn Lee: The gala is Friday.")[0].sessions[0].start_time == time


@pytest.mark.parametrize("shown, name", [
    ("Émilie Tremblay", None), ("Jean de Vries", None), ("Omar al-Masri", None), ("Maria Lopez (Guest)", "Maria Lopez"),
    ("Ana Ruiz, Treasurer", "Ana Ruiz"), ("Mary Ann St. John Smith", None), ("ana ruiz", None)])
def test_a_name_with_its_time_above_the_words(shown, name):
    text = (f"Helen Park  0:01\nHello.\n\nOmar Haddad  0:03\nHi.\n\n{shown}  0:05\nI move it.\n\nHelen Park  0:09\nCarried. "
            "We meet again at 7:30")
    assert normalize_transcript(text) == (f"Helen Park: Hello.\nOmar Haddad: Hi.\n{name or shown}: I move it.\n"
                                          "Helen Park: Carried. We meet again at 7:30")


def test_times_beside_names_and_tables_with_a_column_for_the_speaker():
    said = [("Helen Park", "Hello."), ("Omar Haddad", "Hi."), ("Helen Park", "The roof is next.")]
    wanted = "\n".join(f"{who}: {what}" for who, what in said)
    assert normalize_transcript("\n\n".join(f"[{who}] 19:04:10\n{what}" for who, what in said)) == wanted
    assert normalize_transcript("\n".join(f"{who} [00:00:10]: {what}" for who, what in said)) == wanted
    assert normalize_transcript("Speaker | Words\n" + "\n".join(map(" | ".join, said))) == wanted


def test_text_boxes_moved_text_tables_and_fixed_hyphens_in_word(tmp_path):
    names = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
             'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')

    def t(text):
        return f"<w:r><w:t>{text}</w:t></w:r>"
    box = f"<w:txbxContent><w:p>{t('Draft copy')}</w:p></w:txbxContent>"
    box = f"<w:r><mc:AlternateContent><mc:Choice Requires='x'>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback></mc:AlternateContent></w:r>"
    document = docx.Document()
    body = document.element.body
    for inside in (f"<w:moveFrom w:id='1'>{t('Ana: Close the pool.')}</w:moveFrom>", t("Omar: I move it.") + box,
                   f"<w:moveTo w:id='2'>{t('Ana: Close the pool.')}</w:moveTo>",
                   "<w:r><w:t>the 2026</w:t><w:noBreakHyphen/><w:t>27 budget</w:t></w:r>"):
        body.insert(len(body) - 1, parse_xml(f"<w:p {names}>{inside}</w:p>"))
    row = document.add_table(1, 2).rows[0].cells
    row[0].text, row[1].text = "Cy", "Good night."
    document.add_paragraph("The end.")
    document.save(tmp_path / "a.docx")
    assert read_document(tmp_path / "a.docx") == ("Omar: I move it.\nDraft copy\nAna: Close the pool.\nthe 2026-27 budget\n"
                                                  "Cy | Good night.\nThe end.")


def test_text_files_from_notepad_and_word_files_with_a_changed_name(tmp_path):
    for encoding in ("utf-16", "utf-16-le", "utf-16-be", "utf-8-sig"):
        (tmp_path / "a.txt").write_bytes("Ana: Hello there.".encode(encoding))
        assert read_document(tmp_path / "a.txt") == "Ana: Hello there."
    for start in (b"PK\x03\x04", b"%PDF-1.7"):
        (tmp_path / "a.txt").write_bytes(start + b"anything")
        with pytest.raises(ReadError, match="isn't a text file"):
            read_document(tmp_path / "a.txt")


OTTER = ("Ann Lee  0:01\nWelcome.\n\nBob Roy  0:03\nHello.\n\n[In camera starts]\nCy Orr  0:30\nSECRET lease.\n\n"
         "Dee Fox  1:10\n{}\n\nAnn Lee  1:20\nNot yet.\n\nCy Orr  1:30\nSECRET more.\n\n[In camera ends]\n"
         "Ann Lee  2:10\nThe gala.")


@pytest.mark.parametrize("words", ["Is the closed session over?", "Finish the in camera part.", "the end of the closed session",
                                   "Stop. This is a private discussion.", "He wrote (closed session over) in his email."])
def test_something_said_about_a_private_part_is_not_a_mark(words):
    found, still_open, _ = parted(OTTER.format(words))
    assert "SECRET" not in still_open and "gala" in still_open and not found.unclear


@pytest.mark.parametrize("start, end", [
    ("[Start private]", "[End private]"), ("IN CAMERA: START", "IN CAMERA: END"), ("[IC starts]", "[IC ends]"),
    ("In camera starts 7:45", "In camera ends 8:05 pm"), ("[In camera again]", "[Return to open session]"),
    ("[In camera resumes]", "[out of camera]"), ("[In camera begins]", "[In camera concluded]")])
def test_other_ways_to_write_a_mark_after_a_good_pair(start, end):
    found, still_open, _ = parted(f"{report('a', 6)}\n{PAIR}\n{report('b', 20)}\n{start}\nBob Roy: SECRET.\n{end}\n{report('c', 8)}")
    assert "SECRET" not in still_open and "Report b number 19" in still_open and "Report c number 0" in still_open
    assert len(found.sessions) == 2 and not found.unclear


@pytest.mark.parametrize("mark", ["[In camera - lease]", "[Private]", "[Off the record]"])
def test_a_mark_nobody_can_read_after_a_good_pair_asks_for_a_check(mark):
    assert parted(f"{report('a', 6)}\n{PAIR}\n{report('b', 2)}\n{mark}\nBob Roy: SECRET.\n{report('c', 8)}")[0].unclear


@pytest.mark.parametrize("text", [
    "[00:01:01] Ann Lee: Hi.\n[00:01:14] [In camera starts] Bob Roy: SECRET.\n[00:01:20] [In camera ends] Ann Lee: Gala.",
    "Ann Lee  0:03\nHi.\n\nBob Roy  0:10 [In camera starts]\nSECRET.\n\nAnn Lee  0:30 [In camera ends]\nGala.",
    "WEBVTT\n\n00:01.000 --> 00:02.000\nAnn Lee: Hi.\n\nNOTE [In camera starts]\n\n00:02.000 --> 00:03.000\nBob Roy: SECRET."
    "\n\n00:03.000 --> 00:04.000 [In camera ends]\nAnn Lee: Gala."])
def test_a_mark_beside_a_recording_time(text):
    _, still_open, private = parted(text)
    assert still_open == "Ann Lee: Hi.\nAnn Lee: Gala." and private == ["Bob Roy: SECRET."]


@pytest.mark.parametrize("second", [f"{PAIR}\n{report('c', 6)}", "Ann Lee: We are now in camera again.\nBob Roy: SECRET lease price."])
def test_two_parts_when_nobody_said_they_were_back_from_the_first(second):
    found, still_open, _ = parted(f"{report('a', 6)}\n{GOES}\n{PAIR}\n{report('b', 20)}\n{second}")
    assert "SECRET" not in still_open and "private two" not in still_open and "Report b number 19" in still_open
    assert len(found.sessions) == 2


def test_speakers_with_unusual_names_and_lines_that_only_look_like_one():
    text = "Ann Lee  0:03\nHi.\n\n{}  0:10\nI move it.\nSoup 7:15\n\nDee Fox  0:20\nSecond.\n\nAnn Lee  0:25\nCarried."
    for name in ("A. Patel", "An Nguyen", "Andrew To", "Sam & Jo Park"):
        assert f"{name}: I move it. Soup 7:15\nDee Fox: Second." in normalize_transcript(text.format(name))
    table = "1 | Ann Lee: | Hi.\n2 | Bob Roy Jr. | I move it.\n3 | Cy Orr | Second."
    assert normalize_transcript(table) == "Ann Lee: Hi.\nBob Roy Jr.: I move it.\nCy Orr: Second."


MOVED = "Ann Lee: I move that we go in camera.\nBob Roy: Second.\nAnn Lee: Carried. Bye, Jen."


@pytest.mark.parametrize("line", [
    "00:12:31 Bob Roy: SECRET has to go. [In camera ends]", "Bob Roy [00:12:31]: SECRET has to go. [In camera ends]",
    "00:12:31 SECRET has to go. [In camera ends]", "We tell SECRET on Friday at 4:30 [In camera ends]"])
def test_an_end_mark_comes_after_the_words_on_its_line(line):
    _, still_open, _ = parted(f"Ann Lee: Hi.\n[In camera starts]\nBob Roy: Hello.\n{line}\nAnn Lee: The gala.")
    assert "SECRET" not in still_open and "gala" in still_open


@pytest.mark.parametrize("mark", [
    "[In camera - guests out]", "[Recording stopped - in camera]", "[In camera, recording off]", "[In camera - over to Omar]",
    "[Enter in camera]", "Enter in camera", "[In camera - Don]", "[Will return to open session at 8:30]", "[In camera until 8:15]"])
def test_a_note_about_something_else_never_ends_a_private_part(mark):
    assert "SECRET" not in parted(f"{MOVED}\nBob Roy: Derek is late.\n{mark}\nBob Roy: SECRET has to go.")[1]


def test_a_second_private_part_right_after_an_end_mark():
    assert "SECRET" not in parted(f"{MOVED}\nBob Roy: Derek is late.\n[In camera ends]\nAnn Lee: Now the picnic.\n{MOVED}\nBob Roy: SECRET.")[1]


@pytest.mark.parametrize("words", ["Let's go back in camera for a minute.", "We're back in camera.",
                                   "I move that we go back in camera.\nBob Roy: Second.\nAnn Lee: Carried."])
def test_going_back_in_camera(words):
    found, still_open, _ = parted(f"{MOVED}\nBob Roy: Derek is late.\n{BACK}\n{report('a', 8)}\nAnn Lee: {words}\nBob Roy: SECRET.")
    assert "SECRET" not in still_open and "Report a number 7" in still_open and len(found.sessions) == 2


@pytest.mark.parametrize("mark", ["PRIVATE", "Private discussion", "In camera: personnel", "[Off record]", "[Board only]", "[Guests leave]"])
def test_marks_about_privacy_ask_for_a_check(mark):
    assert parted(f"{report('a', 6)}\n{mark}\nBob Roy: SECRET.")[0].unclear


def test_a_forgotten_end_mark_keeps_everything_private_with_a_note():
    found, still_open, _ = parted(f"Ann Lee: Hi.\n[In camera starts]\nBob Roy: SECRET.\n{BACK}\nAnn Lee: The picnic.")
    assert "SECRET" not in still_open and found.unclear


def test_words_that_only_look_like_going_in_or_coming_back():
    assert "SECRET" not in parted(f"{MOVED}\nDee Fox: the washrooms were locked and were open again by noon but SECRET had the key")[1]
    assert not parted(f"{report('a', 6)}\nAnn Lee: the policy lets us go in camera for staff matters and we have none\n{report('b', 6)}")[0].sessions


def test_two_people_on_one_screen_and_short_first_lines_in_captions():
    pair = "Ann Lee  0:03\nAny motion?\n\nJim and Barb Olsen  0:12\nI move it.\n\nDee Fox  0:20\nSecond.\n\nAnn Lee  0:25\nCarried."
    assert "Jim and Barb Olsen: I move it.\n" in normalize_transcript(pair)
    words = ["Ann Lee: Any motion?", "Bob Roy: I have one.", "Okay\nI move it.", "Ann Lee: Second?"]
    captions = "\n\n".join(f"{n}\n00:00:0{n},000 --> 00:00:0{n},900\n{said}" for n, said in enumerate(words, 1))
    assert "Bob Roy: I have one. Okay I move it.\n" in normalize_transcript(captions)


OUT = "Ann Lee: Could staff please step out?\nJen Ode: Sure."


def secret(count):
    return "\n".join(f"Bob Roy: SECRET about Derek {i}." for i in range(count))


@pytest.mark.parametrize("back", [BACK, "Ann Lee: Welcome back, everyone."])
@pytest.mark.parametrize("count", [1, 2, 3])
def test_an_end_mark_a_little_early_keeps_what_follows_private(back, count):
    found, still_open, _ = parted(f"{report('a', 6)}\n{OUT}\n[In camera starts]\nBob Roy: He is late.\n[In camera ends]\n"
                                  f"{secret(count)}\n{back}\n{report('c', 6)}")
    assert "SECRET" not in still_open and found.unclear and "Report c number 0" in still_open


def test_an_end_mark_after_the_board_said_it_was_back():
    found, still_open, _ = parted(f"{MOVED}\nBob Roy: He is suing.\n{BACK}\n{secret(1)}\n[In camera ends]\n{report('c', 6)}")
    assert "SECRET" not in still_open and found.unclear


GOOD = f"{OUT}\n[In camera starts]\n{secret(3)}\n[In camera ends]\nAnn Lee: Welcome back."


@pytest.mark.parametrize("start", ["*** PRIVATE ***", "[Not for minutes]", "[HR matter starts]", "[Starts]",
                                   "Ann Lee: Guests, please leave the room now."])
def test_a_second_part_that_nobody_marked_asks_for_a_check(start):
    assert not parted(f"{report('a', 6)}\n{GOOD}\n{report('b', 20)}")[0].unclear
    assert parted(f"{report('a', 6)}\n{GOOD}\n{report('b', 20)}\n{start}\n{secret(3)}")[0].unclear


def test_a_late_start_and_an_unmarked_part_just_before_a_marked_one():
    assert parted(f"{report('a', 6)}\n{OUT}\n{secret(5)}\n[In camera starts]\n{secret(1)}\n[In camera ends]\n{report('b', 6)}")[0].unclear
    assert parted(f"{report('a', 6)}\n{secret(4)}\n{BACK}\n{report('b', 3)}\n{GOOD}")[0].unclear


@pytest.mark.parametrize("start, end", [
    ("[Début du huis clos]", "[Fin du huis clos]"), ("[Camera starts]", "[Camera ends]"), ("PRIVATE STARTS", "PRIVATE ENDS"),
    ("[In camera starts]", "[In camera ends, guests returned]"), ("[In camera starts]", "[Open session resumes]"),
    ("[In camera starts]", "8:05 In camera ends"), ("[In camera starts", "In camera ends]")])
def test_more_ways_to_type_a_mark(start, end):
    still_open = parted(f"{report('a', 6)}\n{start}\n{secret(3)}\n{end}\n{report('c', 6)}")[1]
    assert "SECRET" not in still_open and "Report c number 0" in still_open


@pytest.mark.parametrize("mark", ["[Recording starts]", "[Music starts]", "[Meeting ends]", "[laughter]"])
def test_notes_about_the_recording_are_left_alone(mark):
    assert not parted(f"{report('a', 6)}\n{mark}\n{report('b', 6)}")[0].unclear


def test_a_mark_in_the_name_cell_of_a_table():
    rows = f"{report('a', 6)}\nBob Roy [In camera starts]: SECRET.\nAnn Lee [In camera ends]: The gala.\n{report('c', 6)}"
    still_open = parted(normalize_transcript(rows.replace(": ", " | ")))[1]
    assert "SECRET" not in still_open and "gala" in still_open
