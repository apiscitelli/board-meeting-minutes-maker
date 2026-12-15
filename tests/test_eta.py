# SPDX-License-Identifier: AGPL-3.0-or-later
from minutes import eta


def test_no_estimate_until_there_is_something_to_go_on():
    assert eta.seconds_left(5, 0.01, None) is None
    assert eta.describe(None) == "Estimating time left..."


def test_first_run_uses_the_live_pace():
    # 20% done after 2 minutes, no earlier runs: about 8 minutes left.
    assert round(eta.seconds_left(120, 0.2, None)) == 480


def test_earlier_runs_give_an_estimate_from_the_start():
    expected = eta.expected_seconds(2000, 450)  # 7.5 minutes per 1,000 words
    assert expected == 900
    assert eta.seconds_left(0, 0.0, expected) == 900
    # Later on, the actual pace counts for more: half done after 10 minutes means about 10 more.
    assert round(eta.seconds_left(600, 0.5, expected)) == 600


def test_rounded_wording():
    assert eta.describe(20) == "Less than a minute left"
    assert eta.describe(70) == "About 1 minute left"
    assert eta.describe(7.2 * 60) == "About 8 minutes left"
    assert eta.describe(23 * 60) == "About 25 minutes left"
    assert eta.describe(100 * 60) == "About 1.5 hours left"


def test_speed_is_remembered_and_averaged():
    assert eta.updated_speed(None, 2000, 900) == 450
    assert eta.updated_speed(450, 1000, 550) == 500
    assert eta.updated_speed(450, 50, 900) == 450  # too short to count
