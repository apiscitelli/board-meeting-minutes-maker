# SPDX-License-Identifier: AGPL-3.0-or-later
"""The AI model file: where it lives, how it is downloaded, and how it is checked.

The built-in model is Qwen3 4B (Q4_K_M) from Qwen's official Hugging Face repository,
pinned to one revision and checked against a SHA-256 written into this file, so a
changed or damaged download is never used. The download resumes where it stopped.
This is the only time the app goes online.

People can instead choose a model they already have from Ollama (ollama_models.py). ModelChoice
is the one place that says which model is in use and whether it is ready.
"""

from __future__ import annotations

import hashlib
import shutil
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import ollama_models, paths


@dataclass(frozen=True)
class ModelInfo:
    name: str          # shown to the user
    filename: str
    url: str
    size: int          # bytes
    sha256: str
    licence: str


QWEN3_4B = ModelInfo(
    name="Qwen3 4B",
    filename="Qwen3-4B-Q4_K_M.gguf",
    url=("https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/"
         "bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf"),
    size=2_497_280_256,
    sha256="7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
    licence="Apache-2.0",
)
MODEL = QWEN3_4B


@dataclass(frozen=True)
class ModelChoice:
    """The model the app uses: the built-in one, or one the person already has from Ollama."""
    name: str
    path: Path
    size: int  # bytes
    from_ollama: bool = False

    @property
    def key(self) -> str:
        """What this model's computer test and speeds are filed under."""
        return f"{self.name} from Ollama" if self.from_ollama else self.name

    def speed_key(self, backend: str) -> str:
        return f"{self.key} ({backend})"

    def is_ready(self) -> bool:
        if self.from_ollama:
            return ollama_models.is_model_file(self.path, self.size)
        return is_installed()

    def to_settings(self) -> dict | None:
        """What to save; None for the built-in model."""
        return {"name": self.name, "path": str(self.path), "size": self.size} if self.from_ollama else None


def built_in() -> ModelChoice:
    return ModelChoice(MODEL.name, model_path(), MODEL.size)


def ollama_choice(model: ollama_models.OllamaModel) -> ModelChoice:
    return ModelChoice(model.name, model.path, model.size, from_ollama=True)


def choice_from_settings(saved) -> ModelChoice:
    """The saved choice, even if its file has gone (is_ready() tells); the built-in model if none is saved."""
    if isinstance(saved, dict):
        name, path, size = saved.get("name"), saved.get("path"), saved.get("size")
        if isinstance(name, str) and name and isinstance(path, str) and path and isinstance(size, int):
            return ModelChoice(name, Path(path), size, from_ollama=True)
    return built_in()


class ModelError(Exception):
    pass


class DownloadCancelled(ModelError):
    pass


def model_path(model: ModelInfo = MODEL) -> Path:
    return paths.models_dir() / model.filename


def is_installed(model: ModelInfo = MODEL) -> bool:
    """True if the model file is present and the right size. (The checksum was
    checked when it was downloaded or loaded; re-checking 2.5 GB at every start is slow.)"""
    path = model_path(model)
    return path.exists() and path.stat().st_size == model.size


def sha256_of(path: Path, cancel: threading.Event | None = None,
              progress: Callable[[int, int], None] | None = None) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with open(path, "rb") as handle:
        while True:
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled("Cancelled")
            block = handle.read(4 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
            done += len(block)
            if progress:
                progress(done, total)
    return digest.hexdigest()


def download(model: ModelInfo = MODEL, *, cancel: threading.Event | None = None,
             progress: Callable[[int, int], None] | None = None, url: str | None = None,
             retries: int = 5) -> Path:
    """Download the model, resuming a partial download, then check its SHA-256.

    progress(bytes_done, bytes_total) is called as data arrives."""
    final = model_path(model)
    partial = final.with_name(final.name + ".part")
    url = url or model.url
    attempt = 0
    while True:
        try:
            _download_range(url, partial, model.size, cancel, progress)
            break
        except DownloadCancelled:
            raise
        except (urllib.error.URLError, OSError, ModelError) as exc:
            attempt += 1
            if attempt > retries:
                raise ModelError(
                    "The AI model could not be downloaded. Check the internet connection and try again "
                    f"(the download will continue where it stopped). Details: {exc}") from exc
            time.sleep(min(2 ** attempt, 30))
    if sha256_of(partial, cancel) != model.sha256:
        partial.unlink(missing_ok=True)
        raise ModelError("The downloaded model file is damaged (its checksum does not match). "
                         "It has been deleted; please try the download again.")
    partial.replace(final)
    return final


def _download_range(url: str, partial: Path, total: int, cancel, progress) -> None:
    have = partial.stat().st_size if partial.exists() else 0
    if have > total:
        partial.unlink()
        have = 0
    if have == total:
        return
    request = urllib.request.Request(url, headers={"Range": f"bytes={have}-",
                                                   "User-Agent": "BoardMeetingMinutesMaker"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if have and response.status != 206:  # the server ignored the Range header: start again
            have = 0
        with open(partial, "ab" if have else "wb") as handle:
            while True:
                if cancel is not None and cancel.is_set():
                    raise DownloadCancelled("Cancelled")
                block = response.read(1024 * 1024)
                if not block:
                    break
                handle.write(block)
                have += len(block)
                if progress:
                    progress(have, total)
    if have != total:
        raise ModelError(f"The download stopped early ({have:,} of {total:,} bytes).")


def load_from_file(source: Path, model: ModelInfo = MODEL, *, cancel: threading.Event | None = None,
                   progress: Callable[[int, int], None] | None = None) -> Path:
    """Copy a model file the user downloaded elsewhere, after checking it is the right one."""
    source = Path(source)
    if source.stat().st_size != model.size:
        raise ModelError(f"That file is not {model.filename} (its size is different).")
    if sha256_of(source, cancel, progress) != model.sha256:
        raise ModelError(f"That file is not a correct copy of {model.filename} (its checksum does not match).")
    final = model_path(model)
    if source.resolve() != final.resolve():
        temp = final.with_name(final.name + ".copy")
        shutil.copyfile(source, temp)
        temp.replace(final)
    return final
