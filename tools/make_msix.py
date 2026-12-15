# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make the Microsoft Store package (.msix) from the PyInstaller build.

Run on Windows after tools/build_app.py:   python tools/make_msix.py
Needs the Windows 10/11 SDK (makeappx.exe, makepri.exe), which GitHub's Windows machines have.

The package is not signed: the Store signs it when it is published. For trying it on a PC before
then, the GitHub workflow also makes a copy signed with a test certificate (see docs/release.md).
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes import __version__  # noqa: E402

APP_NAME = "Board Meeting Minutes Maker"


def store_version(build_number: str | None) -> str:
    """Four parts, the last 0 (a Store rule); the third part goes up with every build so each upload is newer."""
    major, minor = (__version__.split(".") + ["0", "0"])[:2]
    return f"{int(major)}.{int(minor)}.{int(build_number or 0)}.0"


_SAFE_NAME = re.compile(r"^[A-Za-z0-9 ._+\-()~@#$&=,;'!\[\]{}]+$")


def diagnose(layout: Path, out: Path) -> None:
    """After a failed pack: print odd file names, then pack folder by folder to find the culprit."""
    print("=== DIAGNOSIS ===")
    for f in layout.rglob("*"):
        rel = f.relative_to(layout)
        if any(not _SAFE_NAME.match(part) or part.endswith((".", " ")) for part in rel.parts) or len(str(rel)) > 200:
            print("odd name:", rel, f"({f.stat().st_size} bytes)" if f.is_file() else "(folder)")
        elif f.is_file() and f.stat().st_size == 0:
            print("empty file:", rel)
    makeappx = sdk_tool("makeappx.exe")
    base = [p for p in layout.iterdir() if p.name != "_internal"]
    groups = [[p] for p in (layout / "_internal").iterdir()] if (layout / "_internal").exists() else []
    trial = layout.parent / "msix-trial"
    for extra in [[]] + groups:
        shutil.rmtree(trial, ignore_errors=True)
        trial.mkdir()
        for p in base + extra:
            dest = trial / p.relative_to(layout)
            dest.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if p.is_dir() else shutil.copy2)(p, dest)
        ok = subprocess.run([makeappx, "pack", "/d", str(trial), "/p", str(out / "trial.msix"), "/o"],
                            capture_output=True).returncode == 0
        label = ", ".join(str(p.relative_to(layout)) for p in extra) or "(top level only, without _internal)"
        if not ok or not extra:
            print("pack", "OK  " if ok else "FAIL", label)
    print("=== END DIAGNOSIS ===")


def sdk_tool(name: str) -> str:
    found = sorted(glob.glob(rf"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\{name}"))
    if not found:
        sys.exit(f"{name} not found: install the Windows SDK")
    return found[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-number", default=os.environ.get("GITHUB_RUN_NUMBER", "0"))
    parser.add_argument("--out", default=str(ROOT / "dist-msix"))
    args = parser.parse_args()

    version = store_version(args.build_number)
    app = ROOT / "dist" / APP_NAME
    if not (app / f"{APP_NAME}.exe").exists():
        sys.exit("Build the app first: python tools/build_app.py")
    layout = ROOT / "build" / "msix-layout"
    shutil.rmtree(layout, ignore_errors=True)
    shutil.copytree(app, layout)
    # python-docx ships an unpacked copy of its template (it uses templates/default.docx instead). That
    # copy has a file named "[Content_Types].xml", a name reserved inside a Store package, so makeappx
    # fails with 0x8007007b. Leave it out.
    for spare in layout.rglob("default-docx-template"):
        shutil.rmtree(spare)
    for found in layout.rglob("*"):
        if found.is_file() and found.name.lower() == "[content_types].xml":
            sys.exit(f"Reserved file name in the package: {found}")
    # The app already has an "assets" folder (its icons); Windows names ignore case, so the
    # Store tile images go into the same folder.
    shutil.copytree(ROOT / "assets" / "store", layout / "Assets", dirs_exist_ok=True)
    manifest = (ROOT / "packaging" / "AppxManifest.xml").read_text(encoding="utf-8").replace("{VERSION}", version)
    (layout / "AppxManifest.xml").write_text(manifest, encoding="utf-8")

    # resources.pri lets Windows pick the right tile image for each screen size (scale-100, scale-200...).
    makepri = sdk_tool("makepri.exe")
    config = ROOT / "build" / "priconfig.xml"
    subprocess.run([makepri, "createconfig", "/cf", str(config), "/dq", "en-US", "/pv", "10.0.0", "/o"], check=True)
    # One resources.pri for a single package: drop the config's split into per-scale resource packs
    # (resources.scale-200.pri and so on), which only a bundle can hold; makeappx rejects them.
    text = config.read_text(encoding="utf-8")
    text = re.sub(r"<packaging>.*?</packaging>", "", text, flags=re.S)
    config.write_text(text, encoding="utf-8")
    # Index only the tile images: the app's own files (Python libraries and so on) have names that
    # look like resource qualifiers, which breaks makeappx. The index is built from a folder holding
    # just Assets and the manifest, so its paths still match the package.
    pri_root = ROOT / "build" / "pri-root"
    shutil.rmtree(pri_root, ignore_errors=True)
    shutil.copytree(ROOT / "assets" / "store", pri_root / "Assets")
    shutil.copy(layout / "AppxManifest.xml", pri_root / "AppxManifest.xml")
    subprocess.run([makepri, "new", "/pr", str(pri_root), "/cf", str(config), "/of", str(layout / "resources.pri"),
                    "/mn", str(layout / "AppxManifest.xml"), "/o"], check=True)

    for extra in layout.glob("resources.*.pri"):
        extra.unlink()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    package = out / f"BoardMeetingMinutesMaker_{version}_x64.msix"
    if subprocess.run([sdk_tool("makeappx.exe"), "pack", "/d", str(layout), "/p", str(package), "/o"]).returncode:
        diagnose(layout, out)
        sys.exit("makeappx failed; see the diagnosis above")
    print(f"Made {package} (version {version})")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"package={package}\nversion={version}\n")


if __name__ == "__main__":
    main()
