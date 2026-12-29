# SPDX-License-Identifier: AGPL-3.0-or-later
"""Choosing an Ollama model in the setup window. Skipped when there is no display."""

import json
import time

import pytest

tk = pytest.importorskip("tkinter")

import ollama_folder  # noqa: E402
from minutes import model_files  # noqa: E402
from minutes.engine import ThinkingModel  # noqa: E402
from minutes.llm_client import EngineError  # noqa: E402


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(data))
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path / "ollama"))
    import minutes_app
    import setup_wizard
    monkeypatch.setattr(minutes_app, "SETTINGS_FILE", data / "settings.json")
    shown = []
    for module in (minutes_app, setup_wizard):
        monkeypatch.setattr(module.messagebox, "showinfo", lambda *a, **k: shown.append(a[1]))
    monkeypatch.setattr(setup_wizard, "check_model", lambda path, cancel: None)
    monkeypatch.setattr(setup_wizard.system_check, "total_memory", lambda: 16 * 1024 ** 3)
    roots = []

    def make(**settings):
        if settings:
            (data / "settings.json").write_text(json.dumps({"setup_done": True, **settings}))
        try:
            root = tk.Tk()
        except tk.TclError:
            pytest.skip("no display")
        roots.append(root)
        app = minutes_app.App(root)
        app.shown = shown
        app.saved = lambda: json.loads((data / "settings.json").read_text())
        return app
    yield make
    for root in roots:
        try:
            root.destroy()
        except tk.TclError:
            pass


def _page(app, advanced=True):
    app._setup(page=2)
    if advanced:
        app.wizard._flip_advanced()
    app.root.update()
    return app.wizard


def _use(wizard, row=0):
    wizard.ollama_list.selection_clear(0, "end")
    wizard.ollama_list.selection_set(row)
    wizard._try_ollama()
    end = time.monotonic() + 10
    while wizard.busy and time.monotonic() < end:
        wizard.win.update()
        time.sleep(0.01)
    assert not wizard.busy
    wizard.win.update()


def _state(widget):
    return str(widget.cget("state"))


def _built_in(monkeypatch, there=True):
    monkeypatch.setattr(model_files, "is_installed", lambda *a: there)


def test_choosing_a_model_skips_the_download(make_app, tmp_path):
    ollama_folder.add(tmp_path / "ollama")
    app = make_app(setup_done=True, engine_backend="vulkan")
    wizard = _page(app)
    assert _state(wizard.next_btn) == "disabled"
    _use(wizard)
    assert app.model.name == "llama3.2:latest" and _state(wizard.next_btn) == "normal"
    assert app.vars["engine_backend"].get() == ""  # this model needs its own computer test
    assert app.saved()["backends"] == {"Qwen3 4B": "vulkan"}
    assert len(app.shown) == 1 and "Only the built-in model" in app.shown[0]
    assert app._ensure_model()  # the main window doesn't offer the download
    wizard._go(2)
    wizard._flip_advanced()
    _use(wizard)
    assert len(app.shown) == 1  # the note is shown once
    app.root.destroy()
    app2 = make_app()  # remembered at the next start
    assert app2.model.name == "llama3.2:latest" and app2._ensure_model()


@pytest.mark.parametrize("error, says", [(EngineError("x"), "llama3.2:latest doesn't work with this app"),
                                         (ThinkingModel("x"), "thinking")])
def test_a_model_that_fails_leaves_the_choice_alone(make_app, tmp_path, monkeypatch, error, says):
    import setup_wizard

    def fail(path, cancel):
        raise error
    monkeypatch.setattr(setup_wizard, "check_model", fail)
    ollama_folder.add(tmp_path / "ollama")
    app = make_app(setup_done=True)
    wizard = _page(app)
    _use(wizard)
    assert not app.model.from_ollama and says in wizard.job_status.cget("text")
    assert _state(wizard.next_btn) == "disabled" and not app.shown


def test_a_failed_try_says_which_model_is_still_in_use(make_app, tmp_path, monkeypatch):
    import setup_wizard

    def fail(path, cancel):
        raise EngineError("x")
    monkeypatch.setattr(setup_wizard, "check_model", fail)
    _blob, saved = _chosen(tmp_path)
    ollama_folder.add(tmp_path / "ollama", "library/broken/latest")
    app = make_app(ollama_model=saved)
    wizard = _page(app)
    assert wizard.ollama_list.curselection() == (1,)  # the one in use is selected, not the first
    assert [row.endswith("in use") for row in wizard.ollama_list.get(0, "end")] == [False, True]
    _use(wizard, 0)
    said = wizard.job_status.cget("text")
    assert said == ("broken:latest doesn't work with this app. Nothing was changed: the app is still using "
                    "llama3.2:latest.")
    assert _state(wizard.next_btn) == "normal"


def test_the_list_follows_a_change_of_model(make_app, tmp_path):
    ollama_folder.add(tmp_path / "ollama", "library/qwen3/14b")
    ollama_folder.add(tmp_path / "ollama", "library/qwen3/8b")
    app = make_app(setup_done=True)
    wizard = _page(app)
    for row in (0, 1):  # try the 14b model, then the 8b one
        _use(wizard, row)
        wizard._flip_advanced()
        wizard.win.update()
        assert wizard.ollama_list.curselection() == (row,)
        assert wizard.ollama_list.get(row).endswith("in use")


def test_a_model_that_is_too_big_is_only_tried_if_asked(make_app, tmp_path, monkeypatch):
    import setup_wizard
    ollama_folder.add(tmp_path / "ollama")
    app = make_app(setup_done=True)
    wizard = _page(app)
    monkeypatch.setattr(setup_wizard.system_check, "total_memory", lambda: 1024 ** 3)
    asked = []
    monkeypatch.setattr(setup_wizard.messagebox, "askyesno", lambda *a, **k: asked.append(a[1]) or len(asked) > 1)
    _use(wizard)
    assert not app.model.from_ollama and "too big" in asked[0]
    _use(wizard)
    assert app.model.from_ollama


def test_nothing_found_then_a_folder_is_chosen(make_app, tmp_path, monkeypatch):
    import setup_wizard
    app = make_app(setup_done=True)
    wizard = _page(app)
    assert "No models from Ollama were found" in wizard.ollama_text.cget("text")
    assert not wizard.ollama_box.winfo_ismapped() and _state(wizard.ollama_btn) == "disabled"
    ollama_folder.add(tmp_path / "moved" / "models")
    monkeypatch.setattr(setup_wizard.filedialog, "askdirectory", lambda **k: str(tmp_path / "moved"))
    wizard._choose_ollama_folder()
    wizard.win.update()
    assert wizard.ollama_box.winfo_ismapped()
    _use(wizard)
    assert app.saved()["ollama_folder"] == str(tmp_path / "moved" / "models")


def _chosen(tmp_path):
    blob = ollama_folder.add(tmp_path / "ollama")
    return blob, {"name": "llama3.2:latest", "path": str(blob), "size": blob.stat().st_size}


def test_going_back_to_the_built_in_model_keeps_its_own_test(make_app, tmp_path, monkeypatch):
    _built_in(monkeypatch)
    _blob, saved = _chosen(tmp_path)
    app = make_app(ollama_model=saved, engine_backend="cpu",
                   backends={"Qwen3 4B": "vulkan", "llama3.2:latest from Ollama": "cpu"},
                   speeds={"Qwen3 4B (vulkan)": 100, "llama3.2:latest from Ollama (cpu)": 900})
    assert app.vars["engine_backend"].get() == "cpu"
    wizard = _page(app, advanced=False)
    assert wizard._speed() == 900
    wizard.built_in_btn.invoke()
    assert not app.model.from_ollama and app.vars["engine_backend"].get() == "vulkan" and wizard._speed() == 100
    assert app.saved()["ollama_model"] is None
    assert app.saved()["backends"]["llama3.2:latest from Ollama"] == "cpu"


def test_going_back_without_the_built_in_model_offers_the_download(make_app, tmp_path, monkeypatch):
    _built_in(monkeypatch, False)
    _blob, saved = _chosen(tmp_path)
    app = make_app(ollama_model=saved)
    wizard = _page(app, advanced=False)
    assert wizard.download_btn.cget("text").startswith("Download the built-in model")

    def fail(**_kw):
        raise model_files.DownloadCancelled("Cancelled")
    monkeypatch.setattr(model_files, "download", fail)
    wizard._get_model(True)
    end = time.monotonic() + 5
    while wizard.busy and time.monotonic() < end:
        wizard.win.update()
    assert app.model.from_ollama and _state(wizard.next_btn) == "normal"  # still using the Ollama model


def test_a_model_removed_in_ollama_is_reported_and_never_replaced(make_app, tmp_path, monkeypatch):
    import minutes_app
    _built_in(monkeypatch)
    blob, saved = _chosen(tmp_path)
    blob.unlink()
    app = make_app(ollama_model=saved)
    asked = []
    monkeypatch.setattr(minutes_app.messagebox, "askyesno", lambda *a, **k: asked.append(a[1]) or True)
    assert not app._ensure_model()
    assert "no longer where it was" in asked[0] and app.model.from_ollama
    assert app.wizard.page == 2 and _state(app.wizard.next_btn) == "disabled"


def test_a_late_result_for_another_model_is_filed_under_that_model(make_app, tmp_path):
    _blob, saved = _chosen(tmp_path)
    app = make_app(ollama_model=saved, engine_backend="cpu", backends={"llama3.2:latest from Ollama": "cpu"})
    app._handle_side_message(["backend", "vulkan", "Qwen3 4B"])
    app._handle_side_message(["speed_estimate", "vulkan", 50.0, "Qwen3 4B"])
    assert app.vars["engine_backend"].get() == "cpu"
    assert app.backends["Qwen3 4B"] == "vulkan" and app.speed_estimates == {"Qwen3 4B (vulkan)": 50.0}


def test_settings_from_version_1_1_still_work(make_app, monkeypatch):
    _built_in(monkeypatch)
    app = make_app(engine_backend="vulkan", speeds={"Qwen3 4B (vulkan)": 300.0})
    assert not app.model.from_ollama and app.vars["engine_backend"].get() == "vulkan"
    wizard = _page(app, advanced=False)
    assert wizard._speed() == 300 and not wizard.bar.winfo_ismapped()


def test_without_advanced_the_page_is_as_before(make_app, monkeypatch):
    _built_in(monkeypatch, False)
    app = make_app(setup_done=True)
    wizard = _page(app, advanced=False)
    assert wizard.download_btn.cget("text") == "Download the AI model"
    assert not wizard.ollama_list.winfo_ismapped() and not wizard.file_btn.winfo_ismapped()


@pytest.mark.parametrize("scale, screen", [(1.0, 768), (1.25, 1080), (1.5, 1080)])
def test_next_stays_on_the_screen_with_advanced_open(make_app, tmp_path, monkeypatch, scale, screen):
    _built_in(monkeypatch, False)
    for name in "abcde":
        ollama_folder.add(tmp_path / "ollama", f"library/{name}/latest")
    app = make_app(setup_done=True)
    app.root.tk.call("tk", "scaling", scale * 96 / 72)
    monkeypatch.setattr(tk.Toplevel, "winfo_screenheight", lambda self: screen)
    wizard = _page(app)
    for _ in range(20):
        wizard.win.update()
    bottom = wizard.next_btn.winfo_rooty() + wizard.next_btn.winfo_height()
    assert wizard.next_btn.winfo_ismapped() and bottom <= screen - 40 * scale
