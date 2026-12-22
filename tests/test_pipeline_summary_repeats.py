# SPDX-License-Identifier: AGPL-3.0-or-later
"""The model sometimes writes one item's summary two or three times in other words."""
from minutes.pipeline import Section, tidy_summary
from minutes.prompts import summary_prompt

TREASURER = [
    "Hamid Rahimi presented the treasurer's report, noting that revenue is slightly above budget due to "
    "increased attendance at bingo nights. The current bank balance is reported as approximately $31,000.",
    "Hamid Rahimi outlined the financial status, emphasizing that revenue projections are slightly higher than "
    "anticipated from bingo events. Expense management has been consistent with the budget. The reported cash "
    "balance is $31,000.",
    "Hamid Rahimi provided an update on the organization's financial position, highlighting that revenue is "
    "slightly ahead of budget due to bingo nights. Expenses are aligned with the budget. The bank balance is "
    "stated as $31,000.",
]

DIFFERENT = [
    "The lease at the Hub expires December 31. The landlord offered a renewal at $2,150 per month for three years.",
    "Fall enrolment is 412 learners, up 12% from last fall, with a waitlist of about 60 for evening classes.",
    "The provincial foundation grant is due December 1; a draft will go to the board by November 15.",
]


def test_the_same_summary_in_other_words_is_kept_once():
    assert tidy_summary(TREASURER, Section(number="3", title="Treasurer's report")) == [TREASURER[0]]


def test_paragraphs_about_different_things_are_all_kept():
    assert tidy_summary(DIFFERENT, Section(number="4", title="Executive Director's report")) == DIFFERENT


def test_short_items_ask_for_one_paragraph_and_no_restating():
    prompt = summary_prompt("Treasurer's report", "notes", 4)
    assert "one short paragraph" in prompt and "Say each fact once" in prompt
    assert "different topic" in summary_prompt("Programs", "notes", 15)


def test_a_motion_put_forward_is_not_retold_in_the_summary():
    section = Section(number="5", title="Executive Director's report")
    section.motions = ["placeholder"]
    out = tidy_summary(["Jennifer gave an update on fall enrolment and tutor training. A motion was tabled to "
                        "review the draft grant application."], section)
    assert out == ["Jennifer gave an update on fall enrolment and tutor training."]
