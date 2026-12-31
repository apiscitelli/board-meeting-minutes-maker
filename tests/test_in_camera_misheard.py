# SPDX-License-Identifier: AGPL-3.0-or-later
"""Names for a private part, and how speech-to-text can write them."""

import pytest

from minutes import incamera

PRIVATE = "Ann: so VOLKOV owes us money\nCy: how much does VOLKOV owe\nBob: a lot"


def _open_part(text):
    lines = incamera.by_sentence(text)
    sessions = incamera.find_sessions(lines).sessions
    return incamera.split(lines, sessions)[0] if sessions else lines


@pytest.mark.parametrize("before, after", [
    ("Bob: can i get a motion to go in camra please\nCy: so moved\nDee: second", "Bob: okay we are out of in camra its ten past nine"),
    ("Ann: at this point we will go into execute of session", "Ann: alright we are back from execute of session"),
    ("Cy: okay i move we go in cameron\nBob: second", "Ann: we are out of in cameron now"),
    ("Dee: move we go into closet session\nCy: second\nAnn: carried", "Ann: we are back in open session closet session is over"),
    ("Ann: Trustees, we're moving to closed business now.", "Ann: That's closed business done, so open business resumes."),
    ("Ann: The committee will now go in-committee.", "Ann: Right, we've come out of in-committee. It's 8:35."),
    ("Bob: I move we go into closed council.\nCy: Seconded.\nAnn: Carried.", "Ann: We resume in open council."),
    ("Ann: I'm calling an in camera session.", "Ann: That wraps up in camera."),
])
def test_other_names_and_misheard_words(before, after):
    text = _open_part(f"Ann: The roof is done.\nBob: Good.\n{before}\n{PRIVATE}\n{after}\nCy: The gala is on the ninth.\nBob: I'll bring chairs.")
    assert "VOLKOV" not in text
    assert "ninth" in text


@pytest.mark.parametrize("said", [
    "Ann: The picnic is in Cameron Park this year.", "Ann: We should meet in Cameron next spring.",
    "Ann: The closed business on Main Street has a new owner.", "Ann: Put the coats in the closet.",
])
def test_places_that_sound_alike(said):
    lines = incamera.by_sentence(f"Ann: The roof is done.\n{said}\nBob: Good.\nCy: I move we buy chairs.\nBob: Second.")
    assert not incamera.find_sessions(lines).sessions


def test_a_named_guest_who_is_back_ends_the_private_part():
    lines = incamera.by_sentence(
        "Ann Lee: The roof is done.\nAnn Lee: Dee, Ed, could I ask you both to give us the room for a little while? "
        "Bob, we'll stop the notes there. It's four minutes after eight.\nDee Fox: I'll be by the kettle.\n"
        "Ann Lee: Can someone get the door? This is about VOLKOV.\nBob Roy: VOLKOV took the cash.\n"
        "Ann Lee: Cy, could you call Dee back up?\nDee Fox: Coming!\nAnn Lee: Okay, Dee's back with us, it's nineteen "
        "minutes after eight, and Bob, notes are on again. Now the kiln.\nCy Orr: The kiln groans.")
    sessions = incamera.find_sessions(lines).sessions
    assert len(sessions) == 1
    text = incamera.split(lines, sessions)[0]
    assert "VOLKOV" not in text
    assert "groans" in text
