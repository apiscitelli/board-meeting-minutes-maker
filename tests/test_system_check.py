# SPDX-License-Identifier: AGPL-3.0-or-later
"""The first-run computer check."""

from minutes import system_check
from minutes.system_check import GB


def lines_for(monkeypatch, tmp_path, memory, free, installed=False, windows=("Windows 11, 64-bit", True)):
    monkeypatch.setattr(system_check, "total_memory", lambda: memory)
    monkeypatch.setattr(system_check, "free_disk", lambda _p: free)
    monkeypatch.setattr(system_check, "windows_version", lambda: windows)
    return {line.label: line for line in system_check.check(tmp_path, installed)}


def test_a_typical_laptop_passes(monkeypatch, tmp_path):
    lines = lines_for(monkeypatch, tmp_path, 16 * GB, 200 * GB)
    assert all(line.ok for line in lines.values())
    assert lines["Memory"].value == "16 GB"


def test_8_gb_reported_as_slightly_less_still_passes(monkeypatch, tmp_path):
    assert lines_for(monkeypatch, tmp_path, int(7.7 * GB), 200 * GB)["Memory"].ok


def test_too_little_memory_warns_in_plain_words(monkeypatch, tmp_path):
    line = lines_for(monkeypatch, tmp_path, 4 * GB, 200 * GB)["Memory"]
    assert not line.ok and "at least 8 GB" in line.advice


def test_disk_space_needed_depends_on_the_model(monkeypatch, tmp_path):
    assert not lines_for(monkeypatch, tmp_path, 16 * GB, 3 * GB)["Free disk space"].ok
    assert lines_for(monkeypatch, tmp_path, 16 * GB, 3 * GB, installed=True)["Free disk space"].ok


def test_old_windows_warns(monkeypatch, tmp_path):
    line = lines_for(monkeypatch, tmp_path, 16 * GB, 200 * GB, windows=("Windows 7, 64-bit", False))["Windows"]
    assert not line.ok and "Windows 10 or 11" in line.advice


def test_unknown_figures_dont_block(monkeypatch, tmp_path):
    assert all(line.ok for line in lines_for(monkeypatch, tmp_path, None, None).values())


def test_real_figures_can_be_read(tmp_path):
    assert (system_check.total_memory() or 0) > GB
    assert (system_check.free_disk(tmp_path / "not" / "made" / "yet") or 0) > 0


def test_one_hour_estimate():
    assert system_check.one_hour_estimate(120) == 1080  # 2 minutes per 1,000 words -> 18 minutes
