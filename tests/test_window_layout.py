# SPDX-License-Identifier: AGPL-3.0-or-later
"""The main window must settle after Meeting details is opened, at common Windows scalings.

Labels once wrapped to their container's width while the container's width depended on the
label, so at 125-175 % scaling the window flickered between two sizes forever. Skipped when
there is no display (the Windows build machine has one)."""

import json
import os

import pytest

tk = pytest.importorskip("tkinter")


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 1.75])
def test_window_settles_when_details_open(tmp_path, monkeypatch, scale):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    (tmp_path / "settings.json").write_text(json.dumps({"setup_done": True,
                                                        "org_name": "Testing Organization"}))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        root.tk.call("tk", "scaling", scale * 96 / 72)
        import minutes_app
        app = minutes_app.App(root)
        root.update()
        app._toggle_details()
        for _ in range(50):  # let the layout settle
            root.update()
        sizes = set()
        for _ in range(40):
            root.update()
            sizes.add(root.winfo_geometry().split("+")[0])
        assert len(sizes) == 1, f"window keeps changing size: {sorted(sizes)}"
    finally:
        root.destroy()
        os.environ.pop("MEETING_MINUTES_DATA", None)
