# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turn a meeting transcript (and optional agenda) into formal non-profit
meeting minutes, using a local AI model on your own computer."""

APP_NAME = "Board Meeting Minutes Maker"
SOURCE_URL = "https://github.com/apiscitelli/board-meeting-minutes-maker"
ISSUES_URL = SOURCE_URL + "/issues"
SUPPORT_EMAIL = "anthonyp@outlook.com"
SITE_URL = "https://apiscitelli.github.io/board-meeting-minutes-maker/"
RECORDINGS_URL = SITE_URL + "recordings.html"  # full privacy steps for turning a recording into a transcript
COPYRIGHT = "Copyright (C) 2026 Anthony Piscitelli"

__version__ = "1.0.0"

# Which build this is (commit and date), written by tools/build_app.py; "development" when run from source.
try:
    from ._build import BUILD
except ImportError:
    BUILD = "development"
VERSION_TEXT = f"{__version__} (build {BUILD})"
