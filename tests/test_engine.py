# SPDX-License-Identifier: AGPL-3.0-or-later
"""The built-in engine layer and the model download, tested with a fake engine and a local web server."""

import hashlib
import json
import os
import stat
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from minutes import engine, model_files
from minutes.llm_client import EngineError, LlamaServerClient

FAKE = Path(__file__).parent / "fake_engine" / "fake_llama_server.py"
needs_posix = pytest.mark.skipif(sys.platform.startswith("win"),
                                 reason="the fake engine uses a shell wrapper; Windows CI runs the real engine")


@pytest.fixture
def fake_engine(tmp_path, monkeypatch):
    folder = tmp_path / "engine"
    folder.mkdir()
    wrapper = folder / "llama-server"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("MEETING_MINUTES_ENGINE_DIR", str(folder))
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("FAKE_ARGS_FILE", str(tmp_path / "args.jsonl"))
    model = tmp_path / "model.gguf"
    model.write_bytes(b"fake")
    return model, tmp_path / "args.jsonl"


@needs_posix
def test_engine_starts_on_localhost_with_a_private_key_and_stops(fake_engine):
    model, args_file = fake_engine
    eng = engine.LlamaServerEngine(model, "cpu")
    eng.start()
    try:
        args = json.loads(args_file.read_text().splitlines()[-1])
        assert args[args.index("--host") + 1] == "127.0.0.1"
        assert "--device" in args and "--jinja" in args and "--no-webui" in args
        assert args[args.index("--cache-ram") + 1] == "0"  # no extra gigabytes of prompt cache
        assert eng.api_key not in " ".join(args)  # the key is not on the command line
        assert eng.client().chat("s", "u", max_tokens=5) == "xxxxx"
        with pytest.raises(EngineError, match="401"):
            LlamaServerClient(eng.base_url, api_key="wrong").chat("s", "u")
        process = eng.process
    finally:
        eng.stop()
    assert process.poll() is not None and not eng.is_running()


@needs_posix
def test_graphics_card_build_does_not_get_device_none(fake_engine):
    model, args_file = fake_engine
    eng = engine.LlamaServerEngine(model, "vulkan")
    eng.start()
    eng.stop()
    assert "--device" not in json.loads(args_file.read_text().splitlines()[-1])


@needs_posix
def test_engine_that_crashes_reports_an_error(fake_engine, monkeypatch):
    model, _ = fake_engine
    monkeypatch.setenv("FAKE_GPU", "crash")
    with pytest.raises(EngineError, match="stopped while starting"):
        engine.LlamaServerEngine(model, "vulkan").start()


@needs_posix
def test_missing_model_is_reported(fake_engine, tmp_path):
    with pytest.raises(EngineError, match="not been downloaded"):
        engine.LlamaServerEngine(tmp_path / "nothing.gguf", "cpu").start()


@needs_posix
@pytest.mark.parametrize("gpu, expected", [("ok", "vulkan"), ("crash", "cpu"), ("slow", "cpu")])
def test_choose_backend_keeps_the_graphics_card_only_if_it_works_and_is_faster(fake_engine, monkeypatch,
                                                                               gpu, expected):
    model, _ = fake_engine
    monkeypatch.setenv("FAKE_GPU", gpu)
    if gpu == "ok":  # make the processor slower than the graphics card
        real = engine.test_backend

        def slower_cpu(model_path, backend, cancel=None, on_wait=None):
            result = real(model_path, backend, cancel, on_wait)
            if backend == "cpu":
                result.seconds *= 10
            return result
        monkeypatch.setattr(engine, "test_backend", slower_cpu)
    best, results = engine.choose_backend(model)
    assert best == expected
    assert [r.backend for r in results] == ["vulkan", "cpu"]


@needs_posix
def test_cancel_while_starting(fake_engine):
    from minutes.llm_client import RequestAborted
    model, _ = fake_engine
    cancel = threading.Event()
    cancel.set()
    eng = engine.LlamaServerEngine(model, "cpu")
    with pytest.raises(RequestAborted):
        eng.start(cancel)
    assert not eng.is_running()


def test_free_port_is_on_localhost():
    assert 1024 < engine.free_port() < 65536


# ------------------------------------------------------------- model download
def _model_server(data: bytes, fail_after: int | None = None):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
            calls.append(start)
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            chunk = data[start:]
            if fail_after is not None and len(calls) == 1:
                chunk = chunk[:fail_after]  # the connection drops part way
                self.wfile.write(chunk)
                self.wfile.flush()
                self.connection.close()
                return
            self.wfile.write(chunk)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, calls


def _fake_model(data: bytes) -> model_files.ModelInfo:
    return model_files.ModelInfo("Test", "test.gguf", "", len(data), hashlib.sha256(data).hexdigest(), "MIT")


def test_download_resumes_after_a_dropped_connection(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    monkeypatch.setattr(model_files.time, "sleep", lambda s: None)
    data = os.urandom(3 * 1024 * 1024 + 123)
    server, calls = _model_server(data, fail_after=1024 * 1024)
    info = _fake_model(data)
    try:
        path = model_files.download(info, url=f"http://127.0.0.1:{server.server_address[1]}/m")
    finally:
        server.shutdown()
    assert path.read_bytes() == data
    assert calls[0] == 0 and calls[1] > 0  # the second request continued where the first stopped
    assert model_files.is_installed(info)


def test_damaged_download_is_deleted(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path))
    data = os.urandom(200_000)
    server, _ = _model_server(data)
    info = model_files.ModelInfo("Test", "test.gguf", "", len(data), "0" * 64, "MIT")
    try:
        with pytest.raises(model_files.ModelError, match="damaged"):
            model_files.download(info, url=f"http://127.0.0.1:{server.server_address[1]}/m")
    finally:
        server.shutdown()
    assert not model_files.model_path(info).exists()
    assert not list((tmp_path / "models").glob("*.part"))


def test_load_model_from_file_checks_it(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_MINUTES_DATA", str(tmp_path / "data"))
    data = os.urandom(50_000)
    info = _fake_model(data)
    wrong = tmp_path / "wrong.gguf"
    wrong.write_bytes(os.urandom(50_000))
    with pytest.raises(model_files.ModelError, match="not a correct copy"):
        model_files.load_from_file(wrong, info)
    right = tmp_path / "right.gguf"
    right.write_bytes(data)
    assert model_files.load_from_file(right, info).read_bytes() == data


def test_pinned_model_is_qwen3_4b_from_qwen():
    model = model_files.MODEL
    assert model.url.startswith("https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/")
    assert len(model.sha256) == 64 and model.size > 2_000_000_000


def test_json_replies_are_capped_so_a_runaway_reply_cannot_run_for_hours(monkeypatch):
    from minutes.llm_client import LlamaServerClient
    client = LlamaServerClient("http://127.0.0.1:1")
    calls = []

    def fake_chat(system, user, schema=None, max_tokens=None, extra=None):
        calls.append(max_tokens)
        # The first reply is cut off mid-way, as a capped runaway reply would be.
        return '{"sections": [' if len(calls) == 1 else '{"ok": true}'

    monkeypatch.setattr(client, "chat", fake_chat)
    assert client.chat_json("s", "u", {"type": "object"}) == {"ok": True}
    assert calls == [LlamaServerClient.json_max_tokens] * 2
    assert 2000 < LlamaServerClient.json_max_tokens <= 8192
