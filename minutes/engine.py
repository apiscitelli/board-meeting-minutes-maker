# SPDX-License-Identifier: AGPL-3.0-or-later
"""The built-in AI engine: llama.cpp's llama-server, run as a hidden helper program.

Two builds ship with the app, in <program folder>/engine/:
  vulkan/  uses the graphics card (NVIDIA, AMD or Intel) through Vulkan; much faster
  cpu/     uses only the processor; works everywhere

The engine listens on 127.0.0.1 only (never the network), on a free port picked
at start, and needs a random key that only this app knows. On Windows it runs in
a Job Object, so it closes when the app closes, even if the app crashes.

The first time, the app tries the graphics card with a short test and keeps it
only if it works and is faster than the processor (choose_backend). The choice
is saved, and the app switches to the processor by itself if the graphics card later fails.

For development, MEETING_MINUTES_ENGINE_DIR can point at a folder holding one
llama-server build; it is then used for both choices (the processor choice adds
"--device none" so nothing goes to the graphics card).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import applog, paths
from .llm_client import EngineError, LlamaServerClient, RequestAborted, parse_json

BACKENDS = ("vulkan", "cpu")
BACKEND_LABELS = {"auto": "Automatic (recommended)", "vulkan": "Graphics card", "cpu": "Processor only"}
CONTEXT_SIZE = 16384  # tokens; enough for one transcript chunk plus the instructions and reply
START_TIMEOUT = 300   # seconds to load the model (slow disks and 8 GB laptops take a while)
EXE = "llama-server.exe" if sys.platform.startswith("win") else "llama-server"


def server_path(backend: str) -> Path:
    override = os.environ.get("MEETING_MINUTES_ENGINE_DIR")
    if override:
        return Path(override) / EXE
    return paths.program_dir() / "engine" / backend / EXE


def available_backends() -> list[str]:
    return [b for b in BACKENDS if server_path(b).exists()]


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


_cards_cache: list[str] | None = None
_DEVICE_LINE = re.compile(r"^\s*Vulkan\d+:\s*(.+?)\s*\(\d+ MiB, \d+ MiB free\)\s*$")


def parse_device_list(output: str) -> list[str] | None:
    """Read "llama-server --list-devices": a list of card names, [] for "(none)", None if unclear.
    It prints:  Available devices:\n  Vulkan0: Intel(R) UHD Graphics (8000 MiB, 7000 MiB free)"""
    if "Available devices:" not in output:
        return None
    cards = [m.group(1) for line in output.splitlines() if (m := _DEVICE_LINE.match(line))]
    if cards or "(none)" in output:
        return cards
    return None


def list_graphics_cards(refresh: bool = False) -> list[str] | None:
    """The graphics cards the graphics-card engine can use: [] if none, None if it couldn't tell.
    Runs the engine for a moment with --list-devices (no model, nothing sent anywhere)."""
    global _cards_cache
    if _cards_cache is not None and not refresh:
        return _cards_cache
    exe = server_path("vulkan")
    if not exe.exists():
        return None
    kwargs = {"capture_output": True, "text": True, "timeout": 60, "cwd": str(exe.parent)}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    try:
        done = subprocess.run([str(exe), "--list-devices"], **kwargs)
    except (OSError, subprocess.SubprocessError):
        return None
    cards = parse_device_list((done.stdout or "") + (done.stderr or ""))
    if cards is not None:
        _cards_cache = cards
    return cards


class LlamaServerEngine:
    """Starts, watches and stops one llama-server process."""

    def __init__(self, model_path: Path, backend: str, *, threads: int | None = None,
                 context: int = CONTEXT_SIZE, log_file: Path | None = None):
        if backend not in BACKENDS:
            raise ValueError(f"Unknown engine type: {backend}")
        self.model_path = Path(model_path)
        self.backend = backend
        self.threads = threads  # None: llama.cpp picks the number of physical cores itself
        self.context = context
        self.log_file = log_file or (paths.logs_dir() / "engine.log")
        self.port: int | None = None
        self.api_key = secrets.token_hex(16)
        self.process: subprocess.Popen | None = None
        self._job = None
        self._log_handle = None
        self._lock = threading.Lock()

    def graphics_name(self) -> str | None:
        """The graphics card this engine uses, e.g. "Intel(R) UHD Graphics" (None on the processor)."""
        if self.backend != "vulkan":
            return None
        cards = list_graphics_cards()
        return ", ".join(cards) if cards else None

    # ----------------------------------------------------------------- control
    @property
    def base_url(self) -> str:
        if self.port is None:
            raise EngineError("The AI engine has not been started.")
        return f"http://127.0.0.1:{self.port}"

    def command(self) -> list[str]:
        cmd = [str(server_path(self.backend)), "-m", str(self.model_path),
               "--host", "127.0.0.1", "--port", str(self.port),
               "-c", str(self.context), "-np", "1",
               "--jinja", "--no-webui", "--offline",
               # The engine's extra prompt cache can use up to 8 GB of memory by default. The app
               # sends one request at a time, so reusing the last prompt (always on) is enough.
               "--cache-ram", "0"]
        if self.threads:
            cmd += ["-t", str(self.threads)]
        if self.backend == "cpu":
            cmd += ["--device", "none", "-ngl", "0"]
        return cmd

    def start(self, cancel: threading.Event | None = None,
              on_wait: Callable[[float], None] | None = None) -> None:
        """Start the engine and wait until the model is loaded. Safe to call again."""
        with self._lock:
            if self.is_running():
                return
            exe = server_path(self.backend)
            if not exe.exists():
                raise EngineError(f"The AI engine is missing ({exe}). Please reinstall the app.")
            if not self.model_path.exists():
                raise EngineError("The AI model has not been downloaded yet.")
            self.port = free_port()
            env = dict(os.environ, LLAMA_API_KEY=self.api_key)  # kept off the command line
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            applog.rotate(self.log_file)  # one old copy kept; the engine log has no meeting text
            self._log_handle = open(self.log_file, "ab")
            self._log_start = self._log_handle.tell()
            self._log_handle.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} starting "
                                   f"({self.backend}) ====\n".encode())
            self._log_handle.flush()
            kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": self._log_handle,
                            "stderr": subprocess.STDOUT, "env": env, "cwd": str(exe.parent)}
            if sys.platform.startswith("win"):
                kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
            else:
                kwargs["start_new_session"] = True
                # The kernel's "parent died" signal follows the starting *thread*, not the app, so it is
                # only safe from the main thread (else the engine would stop when a worker thread ends).
                if threading.current_thread() is threading.main_thread():
                    kwargs["preexec_fn"] = _die_with_parent_linux
            try:
                self.process = subprocess.Popen(self.command(), **kwargs)
            except OSError as exc:
                self._close_log()
                raise EngineError(f"The AI engine could not be started: {exc}") from exc
            self._job = _kill_with_parent(self.process)
        self._wait_until_ready(cancel, on_wait)

    def _wait_until_ready(self, cancel, on_wait) -> None:
        started = time.monotonic()
        while True:
            if cancel is not None and cancel.is_set():
                self.stop()
                raise RequestAborted("Cancelled")
            code = self.process.poll() if self.process else -1
            if code is not None:
                self.stop()
                raise EngineError(f"The AI engine stopped while starting (exit code {code}). "
                                  f"Details are in {self.log_file}.")
            if self._health() == "ok":
                return
            waited = time.monotonic() - started
            if waited > START_TIMEOUT:
                self.stop()
                raise EngineError("The AI engine took too long to start.")
            if on_wait:
                on_wait(waited)
            time.sleep(0.5)

    def _health(self) -> str | None:
        try:
            with urllib.request.urlopen(self.base_url + "/health", timeout=2) as response:
                return json.loads(response.read().decode("utf-8")).get("status")
        except urllib.error.HTTPError as exc:  # 503 while the model is loading
            try:
                return json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "loading")
            except (ValueError, AttributeError):
                return "loading"
        except (urllib.error.URLError, OSError, ValueError):
            return None

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        with self._lock:
            process, self.process = self.process, None
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            _close_job(self._job)
            self._job = None
            self._close_log()

    def _close_log(self) -> None:
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except OSError:
                pass
            self._log_handle = None

    def client(self) -> LlamaServerClient:
        """A new client for one run (a cancelled client stays cancelled)."""
        return LlamaServerClient(self.base_url, api_key=self.api_key)


# --------------------------------------------------------------- choosing
@dataclass
class BackendTest:
    backend: str
    ok: bool
    seconds: float = 0.0  # time for the test request; lower is faster
    error: str = ""

    def describe(self) -> str:
        return f"{self.seconds:.1f} seconds" if self.ok else "did not work"


# Making minutes is mostly reading long passages, so the test reads one (about 700 words)
# and writes a short reply. The text is made up and the same on every computer.
TEST_PASSAGE = " ".join(
    f"Item {i}: the committee reviewed the volunteer schedule, the spring fundraising plan, the "
    f"budget for program supplies and the timeline for the annual report, and agreed to follow up."
    for i in range(1, 25))
TEST_REQUEST = "Summarize the passage above in one sentence."


def test_backend(model_path: Path, backend: str, cancel: threading.Event | None = None,
                 on_wait: Callable[[float], None] | None = None) -> BackendTest:
    """Start the engine with one build, time a short reply, then stop it."""
    engine = LlamaServerEngine(model_path, backend)
    watcher_done = threading.Event()
    try:
        engine.start(cancel, on_wait)
        client = engine.client()
        if cancel is not None:  # Cancel stops a reply in progress, not just between steps
            def watch():
                while not watcher_done.is_set():
                    if cancel.wait(0.5):
                        client.abort()
                        return
            threading.Thread(target=watch, daemon=True).start()
        client.chat("You are a helpful assistant.", "Say hello.", max_tokens=4)  # warm-up
        began = time.monotonic()
        client.chat("You are a helpful assistant.", f"{TEST_PASSAGE}\n\n{TEST_REQUEST}", max_tokens=32)
        return BackendTest(backend, True, time.monotonic() - began)
    except RequestAborted:
        raise
    except EngineError as exc:
        if cancel is not None and cancel.is_set():
            raise RequestAborted("cancelled") from exc
        return BackendTest(backend, False, error=str(exc))
    finally:
        watcher_done.set()
        engine.stop()


def choose_backend(model_path: Path, cancel: threading.Event | None = None,
                   report: Callable[[str], None] | None = None) -> tuple[str, list[BackendTest]]:
    """Try the graphics card, then the processor; return the faster one that works."""
    report = report or (lambda _message: None)
    results = []
    for backend in available_backends():
        if backend == "vulkan":
            cards = list_graphics_cards()
            if cards == []:  # the engine says there is no usable graphics card: don't spend time testing it
                report("No graphics card the AI can use was found, so the processor will be used.")
                results.append(BackendTest(backend, False, 0.0, "no usable graphics card found"))
                continue
            if cards:
                report(f"Graphics card found: {', '.join(cards)}.")
        report(f"Testing the {BACKEND_LABELS[backend].lower()}...")
        results.append(test_backend(model_path, backend, cancel))
    working = [r for r in results if r.ok]
    if not working:
        details = "; ".join(f"{BACKEND_LABELS[r.backend]}: {r.error}" for r in results) or "no engine found"
        raise EngineError(f"The AI engine could not run on this computer ({details}).")
    best = min(working, key=lambda r: r.seconds)
    return best.backend, results


# ------------------------------------------- trying a model the person chose
class ThinkingModel(EngineError):
    """The model always writes out its reasoning first, which is slow and could end up in the minutes."""


CHECK_REQUEST = ("From this meeting note, give the motion, who moved it and whether it passed.\n\n"
                 "Priya moved that the board approve the picnic budget. Omar seconded. All in favour. Carried.")
CHECK_SCHEMA = {
    "type": "object",
    "properties": {"motion": {"type": "string"}, "moved_by": {"type": "string"}, "passed": {"type": "boolean"}},
    "required": ["motion", "moved_by", "passed"], "additionalProperties": False}


def check_model(model_path: Path, cancel: threading.Event | None = None) -> None:
    """A short real test: the model must load and give a sensible reply in the layout the app needs.

    Uses the graphics card, or the processor if that doesn't work. Raises EngineError if the model
    doesn't work, ThinkingModel if it can't stop "thinking", RequestAborted on Cancel."""
    failure = EngineError("The AI engine is missing. Please reinstall the app.")
    for backend in available_backends():
        if backend == "vulkan" and list_graphics_cards() == []:
            continue
        try:
            return _check_model_on(model_path, backend, cancel)
        except (RequestAborted, ThinkingModel):
            raise
        except EngineError as exc:
            if cancel is not None and cancel.is_set():
                raise RequestAborted("Cancelled") from exc
            failure = exc
    raise failure


def _check_model_on(model_path: Path, backend: str, cancel: threading.Event | None) -> None:
    engine = LlamaServerEngine(model_path, backend)
    done = threading.Event()
    try:
        engine.start(cancel)
        client = engine.client()
        if cancel is not None:
            def watch():
                while not done.is_set():
                    if cancel.wait(0.2):
                        client.abort()
                        return
            threading.Thread(target=watch, daemon=True).start()
        system = "You answer briefly."
        client.chat(system, "Say hello.", max_tokens=60)  # free text: "thinking" shows here
        thought = client.last_thought
        reply = client.chat(system, CHECK_REQUEST, CHECK_SCHEMA, max_tokens=300)
        if thought or client.last_thought:
            raise ThinkingModel("The model can't stop thinking")
        try:
            answer = parse_json(reply)
        except ValueError as exc:
            raise EngineError("The model's reply was not in the layout the app needs") from exc
        if "priya" not in str(answer.get("moved_by")).lower() or not str(answer.get("motion") or "").strip():
            raise EngineError("The model's reply did not make sense")
    finally:
        done.set()
        engine.stop()


# ------------------------------------------------- Windows: close with the app
def _kill_with_parent(process: subprocess.Popen):
    """Put the engine in a Windows Job Object that is closed (killing the engine)
    when this app exits for any reason. Elsewhere, return None."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class BASIC_LIMIT(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                        ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t),
                        ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXTENDED_LIMIT(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC_LIMIT),
                        ("IoInfo", IO_COUNTERS),
                        ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = EXTENDED_LIMIT()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))  # 9 = extended limits
        kernel32.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle)))
        return job
    except (OSError, AttributeError, ValueError):
        return None


def _die_with_parent_linux() -> None:
    """Development on Linux: ask the kernel to stop the engine if the app dies."""
    try:
        import ctypes
        import signal
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass


def _close_job(job) -> None:
    if job:
        try:
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(job)
        except OSError:
            pass


# ------------------------------------------------- command line and test tool
def start_engine_for_tools(choice: str = "auto", model_path: Path | None = None,
                           report: Callable[[str], None] = print) -> LlamaServerEngine:
    """Start the engine for the command line or the test tool (no window).

    choice is 'auto' (test both, use the faster), 'vulkan' or 'cpu'."""
    from . import model_files
    model_path = Path(model_path) if model_path else model_files.model_path()
    if not model_path.exists():
        raise EngineError(f"The AI model is not at {model_path}. Open the app once to download it, "
                          "or give the file with --model-file.")
    backend = choice
    if choice == "auto":
        backend, results = choose_backend(model_path, report=report)
        for r in results:
            report(f"  {BACKEND_LABELS[r.backend]}: " + (r.describe() if r.ok else f"did not work ({r.error})"))
    report(f"Starting the AI engine on the {BACKEND_LABELS[backend].lower()}...")
    engine = LlamaServerEngine(model_path, backend)
    engine.start()
    return engine
