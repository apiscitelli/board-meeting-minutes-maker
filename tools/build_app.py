# SPDX-License-Identifier: AGPL-3.0-or-later
"""Package the app as a normal program folder, so testers don't need Python.

    python tools/fetch_engine.py      # first, on Windows: the bundled AI engine
    python tools/build_app.py

Makes dist/Board Meeting Minutes Maker/ with "Board Meeting Minutes Maker.exe" (Windows)
and, next to it, the engine, icon, licences and sample files. Needs: pip install pyinstaller
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes import APP_NAME  # noqa: E402

DIST = ROOT / "dist"
BUILD = ROOT / "build"
# Files that sit next to the program, where paths.program_dir() looks for them.
EXTRAS = ["assets", "engine", "examples", "licenses", "LICENSE", "THIRD_PARTY_LICENSES.md", "README.md"]


def main() -> int:
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.rmtree(BUILD, ignore_errors=True)
    command = [
        sys.executable, "-m", "PyInstaller", str(ROOT / "minutes_app.py"),
        "--name", APP_NAME,
        "--onedir", "--windowed", "--noconfirm", "--clean",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--distpath", str(DIST), "--workpath", str(BUILD), "--specpath", str(BUILD),
        # python-docx reads its Word templates from files at run time.
        "--collect-data", "docx",
        # Pin to Start: the Windows Runtime modules load each other from compiled code.
        "--collect-submodules", "winrt", "--collect-binaries", "winrt",
        # Not used by the app; leaving them out keeps the download smaller.
        "--exclude-module", "unittest", "--exclude-module", "pydoc", "--exclude-module", "pytest",
        # Optional extras of pypdf (images, encrypted PDFs) the app doesn't use.
        "--exclude-module", "PIL", "--exclude-module", "cryptography",
    ]
    _write_build_id()
    version_file = BUILD / "version_info.txt"
    if sys.platform.startswith("win"):
        BUILD.mkdir(parents=True, exist_ok=True)
        version_file.write_text(_version_info(), encoding="utf-8")
        command += ["--version-file", str(version_file)]
    subprocess.run(command, check=True)

    app_dir = DIST / APP_NAME
    # python-docx opens "docx/parts/../templates/...": that folder must exist for the path to work.
    (app_dir / "_internal" / "docx" / "parts").mkdir(parents=True, exist_ok=True)
    for name in EXTRAS:
        source = ROOT / name
        if not source.exists():
            print(f"Note: {name} not found, left out" + (" (run tools/fetch_engine.py first)" if name == "engine" else ""))
            continue
        if source.is_dir():
            shutil.copytree(source, app_dir / name)
        else:
            shutil.copy2(source, app_dir / name)
    _copy_licences(app_dir / "licenses")
    print(f"Built: {app_dir}")
    return 0


# Bundled Python packages whose licence texts go in the package's licenses folder.
PACKAGES = ["python-docx", "lxml", "pypdf", "typing_extensions", "tkinterdnd2", "pyinstaller", "winrt-runtime"]


def _copy_licences(target: Path) -> None:
    """Put the full licence text of everything bundled next to the program."""
    import importlib.metadata as metadata

    target.mkdir(parents=True, exist_ok=True)
    for package in PACKAGES:
        try:
            files = metadata.distribution(package).files or []
        except metadata.PackageNotFoundError:
            print(f"Note: {package} not installed, licence not copied")
            continue
        found = [f for f in files if any(k in f.name.upper() for k in ("LICENSE", "LICENCE", "COPYING"))]
        for f in found:
            shutil.copy2(f.locate(), target / f"{package}-{f.name}")
        if not found:
            print(f"Note: no licence file found for {package}")
    python_licence = Path(sys.base_prefix) / "LICENSE.txt"  # Python's own licence (Windows installs)
    if python_licence.exists():
        shutil.copy2(python_licence, target / "Python-LICENSE.txt")
    try:
        import tkinter
        tcl = Path(tkinter.Tcl().eval("info library"))
        if (tcl / "license.terms").exists():
            shutil.copy2(tcl / "license.terms", target / "Tcl-Tk-license.terms")
    except Exception:  # licence copy is best effort; the list in THIRD_PARTY_LICENSES.md stays
        pass


def _write_build_id() -> None:
    """Record which commit and date this build is, so the About box and support report show it."""
    import datetime
    sha = os.environ.get("GITHUB_SHA", "")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout
        except OSError:
            sha = ""
    stamp = f"{(sha.strip() or 'local')[:7]}, {datetime.date.today():%d %b %Y}"
    (ROOT / "minutes" / "_build.py").write_text(f'BUILD = "{stamp}"\n', encoding="utf-8")


def _version_info() -> str:
    """Windows file details (Properties > Details) for the .exe."""
    from minutes import COPYRIGHT, __version__
    parts = [int(p) for p in (__version__.split(".") + ["0", "0", "0"])[:4] if p.isdigit()]
    parts = (parts + [0, 0, 0, 0])[:4]
    nums = ", ".join(str(p) for p in parts)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums})),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Anthony Piscitelli'),
      StringStruct('FileDescription', '{APP_NAME}: private meeting minutes, made on this computer'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('LegalCopyright', '{COPYRIGHT}'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


if __name__ == "__main__":
    sys.exit(main())
