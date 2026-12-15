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
    subprocess.run([sdk_tool("makeappx.exe"), "pack", "/d", str(layout), "/p", str(package), "/o"], check=True)
    print(f"Made {package} (version {version})")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"package={package}\nversion={version}\n")


if __name__ == "__main__":
    main()
