# SPDX-License-Identifier: AGPL-3.0-or-later
"""The app log and support report never contain meeting content; error messages say what to do."""

import errno

from minutes import applog, messages
from minutes.llm_client import EngineError
from minutes.readers import ReadError


def test_errors_are_logged_without_their_message(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    monkeypatch.setattr(applog, "_logger", None)
    try:
        raise ValueError("Jordan asked for a raise to $50,000")
    except ValueError as exc:
        applog.error("Making minutes", exc)
    text = applog.log_file().read_text(encoding="utf-8")
    assert "ValueError" in text and "Jordan" not in text and "50,000" not in text
    assert "Making minutes: ValueError" in applog.last_errors()[-1]


def test_support_report_has_no_meeting_content(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    monkeypatch.setattr(applog, "_logger", None)
    settings = {"org_name": "Eastside Food Co-op", "terms": "Jordan Lee", "acronyms": "EFC = Eastside Food Co-op",
                "meeting_type": "Board of Directors Meeting", "last_folder": "C:/Users/someone/Board",
                "engine_backend": "vulkan", "setup_done": True, "speeds": {"Qwen3 4B (vulkan)": 300.0}}
    report = applog.support_report("1.0.0", settings)
    for secret in ("Eastside", "Jordan", "EFC", "someone"):
        assert secret not in report
    assert "App version: 1.0.0" in report and "vulkan" in report and "no meeting content" in report


def test_engine_log_is_rotated(tmp_path):
    log = tmp_path / "engine.log"
    log.write_bytes(b"x" * 3_000_000)
    applog.rotate(log)
    assert not log.exists() and (tmp_path / "engine.log.1").stat().st_size == 3_000_000


def test_error_messages_give_a_next_step():
    assert "Generate minutes" in messages.making_minutes(EngineError("The AI engine stopped responding."))
    assert "support report" in messages.making_minutes(RuntimeError("boom"))
    assert "boom" not in messages.making_minutes(RuntimeError("boom"))
    assert "open in Word" in messages.making_minutes(PermissionError(), "C:/x/Minutes.docx")
    assert "disk space" in messages.making_minutes(OSError(errno.ENOSPC, "No space left on device"))
    assert ".docx" in messages.making_minutes(ReadError("Could not decode notes.txt"))
    assert "continues where it stopped" in messages.model_download(OSError("connection reset"))
