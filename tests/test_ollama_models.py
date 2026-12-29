# SPDX-License-Identifier: AGPL-3.0-or-later
"""Finding Ollama's models, and trying one before it is accepted (docs/SPEC-ollama-models.md)."""

import threading
from pathlib import Path

import pytest

import ollama_folder
from minutes import applog, engine, messages, model_files, ollama_models, system_check
from minutes.llm_client import EngineError, RequestAborted
from test_engine import fake_engine, needs_posix  # noqa: F401 (a fixture)


def _names(folder):
    return [m.name for m in ollama_models.find(folder)]


def test_models_are_listed_by_the_names_ollama_shows(tmp_path):
    blob = ollama_folder.add(tmp_path, "library/qwen3/8b")
    ollama_folder.add(tmp_path, "someone/notes/latest")
    ollama_folder.add(tmp_path, "someone/a-model-GGUF/Q4_K_M", site="hf.co")
    assert _names(tmp_path) == ["hf.co/someone/a-model-GGUF:Q4_K_M", "qwen3:8b", "someone/notes:latest"]
    model = ollama_models.find(tmp_path)[1]
    assert model.path == blob and model.size == blob.stat().st_size


def test_the_folder_comes_from_ollamas_setting_or_the_users_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODELS", f'"{tmp_path}"')
    assert ollama_models.models_folder() == tmp_path
    monkeypatch.setenv("OLLAMA_MODELS", "")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "me")
    assert ollama_models.models_folder() == tmp_path / "me" / ".ollama" / "models"


@pytest.mark.parametrize("chosen", [".ollama/models", ".ollama", ".", ".ollama/models/blobs"])
def test_choosing_a_nearby_folder_works_too(tmp_path, chosen):
    models = tmp_path / ".ollama" / "models"
    ollama_folder.add(models)
    assert ollama_models.as_models_folder(tmp_path / chosen) == models


def test_a_missing_folder_is_not_an_error(tmp_path):
    assert ollama_models.find(tmp_path / "nothing") == []


def test_damaged_entries_never_hide_the_good_ones(tmp_path):
    ollama_folder.add(tmp_path, "library/good/latest")
    ollama_folder.add(tmp_path, "library/wrong-size/latest", size=3)
    ollama_folder.add(tmp_path, "library/no-size/latest", size=None)
    ollama_folder.add(tmp_path, "library/gone/latest").unlink()
    ollama_folder.add(tmp_path, "library/not-a-model/latest", data=b"something else")
    ollama_folder.add(tmp_path, "library/cloud/latest", mediaType="application/other")
    ollama_folder.add(tmp_path, "library/outside/latest", digest="sha256:../../secret")
    folder = tmp_path / "manifests" / "registry.ollama.ai" / "library" / "damaged"
    folder.mkdir()
    for name, data in {"a": b"{", "b": b"[]", "c": b'{"layers": 5}', "d": b"\xff\xfe", "e": b"[" * 100_000,
                       "f": b'{"layers": [1, null]}'}.items():
        (folder / name).write_bytes(data)
    assert _names(tmp_path) == ["good:latest"]


def test_models_that_only_help_with_search_are_not_listed(tmp_path):
    ollama_folder.add(tmp_path, "library/nomic-embed-text/latest", data=ollama_folder.gguf(None, pooling=True))
    ollama_folder.add(tmp_path, "library/qwen3/14b")
    assert _names(tmp_path) == ["qwen3:14b"]


def test_looking_changes_nothing(tmp_path):
    ollama_folder.add(tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    for model in ollama_models.find(tmp_path):
        ollama_models.problem(model.path)
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()} == before


def test_models_sure_to_fail_are_turned_down_from_their_description(tmp_path):
    def problem(data):
        path = tmp_path / "m"
        path.write_bytes(data)
        return ollama_models.problem(path)

    good = ollama_folder.gguf()
    assert problem(good) == ""
    assert problem(ollama_folder.gguf(finetune="Thinking")) == ollama_models.THINKING_ONLY
    assert problem(ollama_folder.gguf(template=None)) == ollama_models.UNSUITABLE
    for cut in range(0, len(good) - 1, 7):  # a damaged file is turned down, never a crash
        assert problem(good[:cut]) == ollama_models.UNSUITABLE


# ---------------------------------------------------------------- the choice
def test_the_choice_is_saved_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path / "data"))
    blob = ollama_folder.add(tmp_path)
    choice = model_files.ollama_choice(ollama_models.find(tmp_path)[0])
    assert model_files.choice_from_settings(choice.to_settings()) == choice
    assert choice.is_ready() and choice.speed_key("cpu") == "llama3.2:latest from Ollama (cpu)"
    blob.unlink()
    again = model_files.choice_from_settings(choice.to_settings())
    assert again == choice and not again.is_ready()  # gone, but never replaced without asking


@pytest.mark.parametrize("saved", [None, "x", {}, {"name": "a", "path": 5, "size": 1}, {"name": "a", "path": "b"}])
def test_no_or_damaged_choice_means_the_built_in_model(tmp_path, monkeypatch, saved):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    choice = model_files.choice_from_settings(saved)
    assert choice == model_files.built_in() and choice.to_settings() is None
    assert choice.speed_key("vulkan") == "Qwen3 4B (vulkan)"  # speeds saved by version 1.1 still count


def test_the_support_report_names_the_model_but_not_its_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(applog, "_logger", None)
    saved = {"name": "llama3.2:latest", "path": "C:/Users/someone/.ollama/models/blobs/sha256-1", "size": 2_019_377_376}
    report = applog.support_report("1.2.0", {"ollama_model": saved})
    assert "AI model: llama3.2:latest from Ollama, 2.0 GB (not installed)" in report
    assert "someone" not in report and "sha256" not in report


def test_memory_warning(monkeypatch):
    gb = system_check.GB
    monkeypatch.setattr(system_check, "total_memory", lambda: int(7.8 * gb))
    assert not system_check.model_too_big(int(2.4 * gb))  # like the built-in model, on the smallest computer
    assert system_check.model_too_big(int(4.9 * gb))
    monkeypatch.setattr(system_check, "total_memory", lambda: None)
    assert not system_check.model_too_big(100 * gb)


# ------------------------------------------------------------- the real test
@needs_posix
def test_a_working_model_passes(fake_engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_REPLY", "good")
    engine.check_model(fake_engine[0], threading.Event())


@needs_posix
def test_the_processor_is_tried_if_the_graphics_card_fails(fake_engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_REPLY", "good")
    monkeypatch.setenv("FAKE_GPU", "crash")
    engine.check_model(fake_engine[0])


@needs_posix
@pytest.mark.parametrize("reply", ["nonsense", "broken"])
def test_a_model_with_a_useless_reply_fails(fake_engine, monkeypatch, reply):  # noqa: F811
    monkeypatch.setenv("FAKE_REPLY", reply)
    with pytest.raises(EngineError) as caught:
        engine.check_model(fake_engine[0])
    assert messages.ollama_model(caught.value, "a:b").startswith("a:b doesn't work with this app. Choose another")


@needs_posix
def test_a_model_that_cannot_stop_thinking_fails(fake_engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_REPLY", "thinking")
    with pytest.raises(engine.ThinkingModel) as caught:
        engine.check_model(fake_engine[0])
    assert "thinking" in messages.ollama_model(caught.value, "a:b")


@needs_posix
def test_the_test_can_be_cancelled(fake_engine):  # noqa: F811
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(RequestAborted):
        engine.check_model(fake_engine[0], cancel)
