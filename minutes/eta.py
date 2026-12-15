# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estimate how long is left while minutes are being written.

Before a run, the estimate comes from how fast earlier runs went on this computer (seconds per
1,000 words, saved per model; no meeting content). During a run, it moves towards the actual pace.
"""

from __future__ import annotations

import math

# The one-time engine test (reading about 700 words and writing a short reply) predicts real speed
# roughly: on the development computer the Qwen3 4B test took about 20 seconds and real meetings took
# about 7.4 minutes per 1,000 words (docs/baseline.md), so seconds per 1,000 words = 22 x test seconds.
# It is only a first guess; the first real meeting replaces it.
TEST_TO_SPEED = 22


def speed_from_test(test_seconds: float) -> float:
    """A first guess at seconds per 1,000 words, from the engine test."""
    return TEST_TO_SPEED * test_seconds


# Below this much progress the live pace is too noisy to use on its own.
_TRUST_LIVE_FROM = 0.10


def expected_seconds(words: int, seconds_per_1000: float | None) -> float | None:
    """How long a transcript of this length should take, from earlier runs."""
    if not seconds_per_1000 or words <= 0:
        return None
    return words / 1000 * seconds_per_1000


def seconds_left(elapsed: float, fraction: float, expected: float | None) -> float | None:
    """Best guess at the time left, or None while there is nothing to go on yet."""
    fraction = min(max(fraction, 0.0), 1.0)
    live = elapsed / fraction if fraction >= 0.03 else None
    if live is None and expected is None:
        return None
    if expected is None:
        if fraction < _TRUST_LIVE_FROM:
            return None
        total = live
    elif live is None:
        total = expected
    else:
        # Lean on earlier runs at first, then on the actual pace as the run goes on.
        weight = min(1.0, fraction / 0.5)
        total = weight * live + (1 - weight) * expected
    return max(total - elapsed, 0.0)


def describe(seconds: float | None) -> str:
    """'About 12 minutes left', rounded so the figure doesn't jump around."""
    if seconds is None:
        return "Estimating time left..."
    minutes = seconds / 60
    if minutes < 1:
        return "Less than a minute left"
    if minutes < 1.5:
        return "About 1 minute left"
    if minutes <= 10:
        return f"About {math.ceil(minutes)} minutes left"
    if minutes <= 60:
        return f"About {5 * math.ceil(minutes / 5)} minutes left"
    hours = minutes / 60
    return f"About {round(hours * 2) / 2:g} hours left"


def describe_total(seconds: float) -> str:
    """'about 50 minutes', 'about 1 hour 15 minutes': a whole job, before it starts."""
    minutes = max(1, round(seconds / 60))
    if minutes < 10:
        return f"about {minutes} minute{'s' if minutes != 1 else ''}"
    minutes = 5 * round(minutes / 5)
    if minutes < 60:
        return f"about {minutes} minutes"
    hours, rest = divmod(minutes, 60)
    text = f"about {hours} hour{'s' if hours != 1 else ''}"
    return text + (f" {rest} minutes" if rest else "")


def updated_speed(previous: float | None, words: int, seconds: float) -> float | None:
    """Fold a finished run into the saved speed (seconds per 1,000 words)."""
    if words < 200 or seconds <= 0:
        return previous  # too short to say much
    this_run = seconds / (words / 1000)
    return this_run if not previous else 0.5 * previous + 0.5 * this_run
