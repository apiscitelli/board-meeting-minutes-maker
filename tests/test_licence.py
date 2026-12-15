# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every source file carries the licence header, and the licence files exist."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_source_file_has_spdx_header():
    files = subprocess.run(["git", "ls-files", "*.py", "*.bat", "*.command"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split()
    assert files
    missing = [f for f in files
               if "SPDX-License-Identifier: AGPL-3.0-or-later" not in (ROOT / f).read_text(encoding="utf-8")[:300]]
    assert missing == []


def test_licence_files_present():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in text and "Version 3, 19 November 2007" in text
    assert (ROOT / "THIRD_PARTY_LICENSES.md").exists()
