# SPDX-License-Identifier: AGPL-3.0-or-later
"""Download the pinned llama.cpp Windows builds into engine/vulkan and engine/cpu.

Used by the Windows build (GitHub Actions) and by developers on Windows. Each zip
is checked against the SHA-256 written below before anything is unpacked; only
llama-server.exe, the DLLs it needs and the licence files are kept.

    python tools/fetch_engine.py
"""

from __future__ import annotations

import hashlib
import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "b13304"  # https://github.com/ggml-org/llama.cpp/releases/tag/b13304 (MIT licence)
BUILDS = {
    "vulkan": ("llama-b13304-bin-win-vulkan-x64.zip",
               "d1921e88a33f0d43b6a81cfd2703cecb46fa418c3a126834a6bcf7314f21f1ef"),
    "cpu": ("llama-b13304-bin-win-cpu-x64.zip",
            "8faafd3b3c02daf102bfcfba21714a6299b1d71511fea34f28cf6c262e90dead"),
}
BASE_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{RELEASE}/"


def keep(name: str) -> bool:
    """llama-server.exe, the libraries it loads, and licence files. Other tools' libraries
    (llama-bench-impl.dll and so on) are left out."""
    lower = name.lower()
    if lower.endswith("-impl.dll"):
        return lower == "llama-server-impl.dll"
    return lower.endswith(".dll") or lower == "llama-server.exe" or lower.startswith("license")


def fetch(backend: str, target_root: Path) -> Path:
    filename, sha256 = BUILDS[backend]
    print(f"Downloading {filename}...")
    request = urllib.request.Request(BASE_URL + filename, headers={"User-Agent": "BoardMeetingMinutesMaker-build"})
    with urllib.request.urlopen(request, timeout=300) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise SystemExit(f"Checksum mismatch for {filename}: expected {sha256}, got {digest}")
    target = target_root / backend
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            name = Path(member.filename).name
            if member.is_dir() or not keep(name):
                continue
            (target / name).write_bytes(archive.read(member))
    (target / "VERSION.txt").write_text(f"llama.cpp {RELEASE} ({filename}, sha256 {sha256})\n", encoding="utf-8")
    if not (target / "llama-server.exe").exists():
        raise SystemExit(f"llama-server.exe was not in {filename}")
    print(f"  -> {target} ({sum(f.stat().st_size for f in target.iterdir()) / 1e6:.0f} MB)")
    return target


def main() -> int:
    target_root = ROOT / "engine"
    for backend in BUILDS:
        fetch(backend, target_root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
