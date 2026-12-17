# SPDX-License-Identifier: AGPL-3.0-or-later
"""Motions read out word for word keep the words that were said; anything unclear keeps the AI's wording."""

from minutes import checks
from minutes.pipeline import decision_body

TRANSCRIPT = """Helen Park  3:00
Okay. Maria?

Maria Lopez  3:05
Um, I'd move that the board adopt the volunteer screening policy as circulated, with the updated reference form.

John Chen  3:12
Seconded.

Maria Lopez  4:00
I move that they be approved.

Grace Liu  5:00
I'd move that we spend two thousand dollars on the freezer.

Robert Fontaine  6:00
I move that we hire a part-time volunteer coordinator for the spring term.
"""


def test_spoken_motions_are_found_and_tidied():
    spoken = checks.spoken_motions(TRANSCRIPT)
    assert "That the board adopt the volunteer screening policy as circulated, with the updated reference " \
           "form." in spoken
    assert not any("they be approved" in s for s in spoken)          # refers back to something
    assert not any("two thousand" in s for s in spoken)              # spelled-out numbers
    assert "That we hire a part-time volunteer coordinator for the spring term." in spoken


def test_clear_match_uses_spoken_wording():
    spoken = checks.spoken_motions(TRANSCRIPT)
    ai = "That the volunteer screening policy be adopted, including the new reference form."
    assert checks.use_spoken_wording(ai, spoken, "the board").startswith("That the board adopt the volunteer")


def test_we_becomes_the_body():
    spoken = checks.spoken_motions(TRANSCRIPT)
    ai = "That a part-time volunteer coordinator be hired for the spring term."
    assert checks.use_spoken_wording(ai, spoken, "the board") == \
        "That the board hire a part-time volunteer coordinator for the spring term."
    assert checks.use_spoken_wording(ai, spoken, "") == ai  # don't know who 'we' is: keep the AI's wording


def test_no_clear_match_keeps_ai_wording():
    spoken = checks.spoken_motions(TRANSCRIPT)
    ai = "That the treasurer's report be received for information."
    assert checks.use_spoken_wording(ai, spoken, "the board") == ai


def test_two_similar_motions_are_not_guessed():
    spoken = ["That the board approve the spring gala budget as presented.",
              "That the board approve the spring gala date as presented."]
    ai = "That the spring gala be approved as presented."
    assert checks.use_spoken_wording(ai, spoken, "the board") == ai


def test_decision_body():
    assert decision_body("Board of Directors Meeting") == "the board"
    assert decision_body("Finance Committee Meeting") == "the committee"
    assert decision_body("Annual General Meeting") == "the members"
    assert decision_body("Volunteer Huddle") == ""
