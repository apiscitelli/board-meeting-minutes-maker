# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mistakes found by reading the app's minutes of two made-up meetings (30 Dec 2026)."""

from minutes import checks, pipeline
from minutes.pipeline import Motion, Section


def _movers(transcript, text, moved="", seconded=""):
    section = Section(number="", title="Item", motions=[Motion(text=text, moved_by=moved, seconded_by=seconded)])
    checks.verify([section], pipeline.MeetingInfo(), transcript)
    return section.motions[0].moved_by, section.motions[0].seconded_by


OPENING = ("Tam Oye: Can I get a motion for the agenda?\nFreya Sig: I'll move it.\nMateo Vil: Second.\n"
           "Tam Oye: All in favour? Carried. April minutes, any corrections?\n"
           "Mateo Vil: No, looked good. I'll move to approve those.\nFreya Sig: Can I second if I wrote them? Second.\n"
           "Tam Oye: You can. All in favour? Carried.")


def test_a_bare_move_after_another_remark_counts():
    assert _movers(OPENING, "That the minutes of April 21 be approved") == ("Mateo Vil", "Freya Sig")


def test_the_mover_given_as_the_seconder():
    assert _movers(OPENING, "That the agenda be approved", "", "Freya Sig") == ("Freya Sig", "Mateo Vil")


def test_a_remark_on_something_else_does_not_move_it():
    text = "Tam Oye: The April minutes are in the folder.\nMateo Vil: I'll move we buy the fence.\nTam Oye: Okay."
    assert _movers(text, "That the April minutes be approved")[0] == ""


def test_carrying_out_a_motion_is_a_task():
    sections = [{"motions": [{"motion": "That the community centre be booked for the party"}]}]
    task = {"task": "Book the community centre for the party", "owner": "Wen", "quote": "Yes, I'll book it tomorrow."}
    assert not pipeline._is_meeting_business(task, sections)
    assert pipeline._is_meeting_business({**task, "quote": "I'll move we book the community centre."}, sections)
    assert pipeline._is_meeting_business({**task, "owner": "", "quote": "We book the community centre."}, sections)


def test_sentences_that_take_on_a_task_are_found():
    text = ("Ann Bell: Does it need a permit?\nBo Lee: I don't think so, but I can check with the town.\n"
            "Ann Bell: Thank you, that'd be great.\nAnn Bell: Cy, could you put that in the newsletter?\nCy Orr: Sure.\n"
            "Bo Lee: I'll send the forms to parents.\nCy Orr: I'll second that.\nBo Lee: I'll be in the hall.\n"
            "Ann Bell: Can you hear me?\nCy Orr: Yes.\nCy Orr: I can see the screen.\nAnn Bell: Good.")
    found = [words for words, _ in checks.missed_commitments(text, ["I'll send the forms to parents."])]
    assert found == ["I don't think so, but I can check with the town.", "Cy, could you put that in the newsletter?"]


class _Client:
    def __init__(self):
        self.asked = []

    def chat_json(self, system, user, schema):
        self.asked.append(user)
        if "SENTENCES:" not in user:
            return {"action_items": []}
        return {"action_items": [
            {"task": "Check with the town about a permit", "owner": "Bo Lee", "due": "", "firm": True,
             "quote": "I can check with the town."},
            {"task": "Paint the fence", "owner": "Ann Bell", "due": "", "firm": True, "quote": "The fence is old."}]}


def test_missed_tasks_are_asked_about_and_nothing_else_is_taken():
    text = "Ann Bell: The fence is old.\nBo Lee: I can check with the town.\nAnn Bell: Thank you."
    sections = [{"agenda_item": "Fence", "key_points": ["Permit"], "action_items": []}]
    client = _Client()
    pipeline._add_separate_actions(client, "", text, "", sections)
    assert [a["task"] for a in sections[0]["action_items"]] == ["Check with the town about a permit"]
    assert len(client.asked) == 2


def test_no_second_question_when_nothing_was_missed():
    client = _Client()
    pipeline._add_separate_actions(client, "", "Ann Bell: The fence is old.", "", [{"agenda_item": "Fence"}])
    assert len(client.asked) == 1


def test_run_on_text_is_recognised():
    assert pipeline._is_run_on("the treasurer reported that there was 48000 in the bank fees were coming in okay")
    assert pipeline._is_run_on("The " + "word " * 70)
    assert not pipeline._is_run_on("The balance was $48,000. Fees are coming in.")
    assert not pipeline._is_run_on("$48,000 was in the bank. Fees came in.")


def test_into_camera_is_the_motion_to_go_in_camera():
    sections = [Section(number="", title="Member Concerns", motions=[
        Motion(text="That the meeting move into camera mode for the complaint about a coach.", moved_by="Wen Zhao")])]
    new = Section(number="", title="In-Camera Session")
    pipeline._place_in_camera(sections, new)
    assert [s.title for s in sections] == ["In-Camera Session"]
    assert new.motions[0].moved_by == "Wen Zhao"
    assert not pipeline._GOING_IN.search("That the board buy a new camera and move it into the hall")


def test_letting_people_know_is_not_a_task():
    assert not pipeline._keep_action({"task": "Inform the group", "owner": "Hamid", "quote": "I might be away. I'll let you know."})
    assert pipeline._keep_action({"task": "Ask", "owner": "Hamid", "quote": "I'll ask the town and let you know."})
    assert checks.missed_commitments("Hamid Noor: I might be away. I'll let you know.\nAnn Bell: Okay.", []) == []


def _result(transcript, details):
    section = Section(number="", title="Item", motions=[Motion(text="That the library open Sundays", result="Defeated",
                                                               vote_details=details)])
    checks.verify([section], pipeline.MeetingInfo(), transcript)
    return section.motions[0].result


def test_four_to_one_it_carries_is_not_defeated():
    said = "Bea Quin: Opposed?\nTobias Lind: Opposed.\nBea Quin: Fair enough. Four to one, it carries."
    assert _result(said, "Four to one") == "Carried"
    assert _result(said + "\nBea Quin: The fence motion failed last year.", "Four to one") == "Carried"
    assert _result("Bea Quin: Opposed?\nTobias Lind: Opposed.\nBea Quin: Okay, next.", "One opposed") == "Unclear"


def test_a_motion_that_was_defeated_stays_defeated():
    for words in ("One to four, the motion is defeated.", "One to four, so that fails.", "It doesn't pass, one to four.",
                  "One to four. That didn't carry."):
        assert _result(f"Bea Quin: Opposed?\nBea Quin: {words}", "One to four") == "Defeated", words


def test_a_missed_task_goes_under_what_was_being_discussed():
    text = ("Bea Quin: Sunday hours. Should the library open Sundays?\nYusuf Kar: Yes, from October.\nBea Quin: It carries.\n"
            "Colm Dev: I'll have the desk count heads, and I'll bring you the numbers in January.\nBea Quin: Next meeting is April 8th.")
    sections = [{"agenda_item": "7.1 Sunday Opening Hours", "key_points": ["Library to open Sundays from October"]},
                {"agenda_item": "Adjournment", "key_points": ["The meeting ended"]}]
    pipeline._file_actions([{"task": "Count heads", "owner": "Colm Dev", "firm": True,
                             "quote": "I'll have the desk count heads, and I'll bring you the numbers in January."}], text, sections)
    assert [len(s.get("action_items", [])) for s in sections] == [1, 0]
    assert not pipeline._keep_action({"task": "Agree to the pilot", "owner": "Yusuf", "quote": "I can live with that."})


def test_a_whole_sentence_starting_with_a_short_word_supports_itself():
    said = "I don't think so, but I can check with the town."
    assert checks.quote_supported(said, said)
    assert checks.quote_supported(said, "Ann Bell: " + said)
    assert not checks.quote_supported(said, "I don't think so, but I can paint the big fence.")
    assert not checks.quote_supported(said, "")
