# SPDX-License-Identifier: AGPL-3.0-or-later
"""Desktop shortcut and Pin to Start: offered at the end of Setup, only where they can work,
and only done when ticked. The Windows parts themselves are checked by the packaged self-test."""

import json

import pytest

from minutes import shortcuts


def test_not_offered_off_windows():
    assert shortcuts.can_make_shortcut() is False or shortcuts.sys.platform.startswith("win")
    if not shortcuts.sys.platform.startswith("win"):
        assert shortcuts.can_pin_to_start() is False
        assert shortcuts.shortcut_path() is None


def test_store_shortcut_starts_the_app_through_windows_app_list(monkeypatch):
    monkeypatch.setattr(shortcuts.paths, "package_family_name", lambda: "Pub.App_abc123")
    program, args = shortcuts.shortcut_target()
    assert program.lower().endswith("explorer.exe")
    assert args == "shell:AppsFolder\\Pub.App_abc123!App"


def test_unpackaged_shortcut_starts_the_program(monkeypatch):
    monkeypatch.setattr(shortcuts.paths, "package_family_name", lambda: "")
    program, args = shortcuts.shortcut_target()
    assert program == shortcuts.sys.executable and args == ""


tk = pytest.importorskip("tkinter")


def _wizard(tmp_path, monkeypatch, offer_shortcut, offer_pin, calls):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    (tmp_path / "settings.json").write_text(json.dumps({"setup_done": True}))
    monkeypatch.setattr(shortcuts, "can_make_shortcut", lambda: offer_shortcut)
    monkeypatch.setattr(shortcuts, "has_shortcut", lambda: False)
    monkeypatch.setattr(shortcuts, "can_pin_to_start", lambda: offer_pin)
    monkeypatch.setattr(shortcuts, "is_pinned", lambda: False)
    monkeypatch.setattr(shortcuts, "make_shortcut", lambda folder=None: calls.append("shortcut"))
    monkeypatch.setattr(shortcuts, "pin_to_start", lambda: calls.append("pin") or True)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    import minutes_app
    import setup_wizard
    app = minutes_app.App(root)
    wizard = setup_wizard.SetupWizard(app, first_run=False)
    wizard._go(len(setup_wizard.PAGES) - 1)
    root.update()
    return root, wizard


def _texts(widget):
    out = []
    for child in widget.winfo_children():
        try:
            out.append(str(child.cget("text")))
        except tk.TclError:
            pass
        out += _texts(child)
    return out


def test_both_offered_ticked_and_done_on_finish(tmp_path, monkeypatch):
    calls = []
    root, wizard = _wizard(tmp_path, monkeypatch, True, True, calls)
    try:
        texts = _texts(wizard.body)
        assert "Add a shortcut to my desktop" in texts
        assert any(t.startswith("Pin to the Start menu") for t in texts)
        assert wizard.want_shortcut.get() and wizard.want_pin.get()
        wizard._apply_shortcuts()
        assert calls == ["shortcut", "pin"]
    finally:
        root.destroy()


def test_unticked_means_nothing_is_done(tmp_path, monkeypatch):
    calls = []
    root, wizard = _wizard(tmp_path, monkeypatch, True, True, calls)
    try:
        wizard.want_shortcut.set(False)
        wizard.want_pin.set(False)
        wizard._apply_shortcuts()
        assert calls == []
    finally:
        root.destroy()


def test_nothing_shown_where_not_possible(tmp_path, monkeypatch):
    calls = []
    root, wizard = _wizard(tmp_path, monkeypatch, False, False, calls)
    try:
        texts = _texts(wizard.body)
        assert not any("desktop" in t or "Start menu" in t for t in texts)
        wizard._apply_shortcuts()
        assert calls == []
    finally:
        root.destroy()
