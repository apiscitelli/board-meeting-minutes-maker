# SPDX-License-Identifier: AGPL-3.0-or-later
"""Find the models Ollama has already downloaded, so the app's own engine can open them.

Ollama keeps each model as an ordinary model file (GGUF) in its "blobs" folder. A small list file
under "manifests" says which one belongs to which name. This module only reads those files: it never
changes them, never talks to Ollama, and Ollama doesn't need to be running.
See docs/SPEC-ollama-models.md.
"""

from __future__ import annotations

import json
import os
import re
import struct
from dataclasses import dataclass
from pathlib import Path

MODEL_LAYER = "application/vnd.ollama.image.model"
MAGIC = b"GGUF"
_DIGEST = re.compile(r"sha256:([0-9a-f]{64})")  # nothing else may become part of a file path
_MAX_LIST_FILE = 1_000_000  # bytes; real list files are about 1 KB


@dataclass(frozen=True)
class OllamaModel:
    name: str  # as Ollama shows it, e.g. "llama3.2:latest"
    path: Path
    size: int  # bytes


def models_folder() -> Path:
    """Where Ollama keeps its models: the OLLAMA_MODELS setting, else .ollama/models in the user's folder."""
    custom = os.environ.get("OLLAMA_MODELS", "").strip().strip("\"'")
    return Path(custom) if custom else Path.home() / ".ollama" / "models"


def as_models_folder(chosen: Path) -> Path:
    """The folder that holds "manifests", when the person chose it, its parent or a folder inside it."""
    chosen = Path(chosen)
    for folder in (chosen, chosen / "models", chosen / ".ollama" / "models", chosen.parent):
        if (folder / "manifests").is_dir():
            return folder
    return chosen


def find(folder: Path | None = None) -> list[OllamaModel]:
    """Every usable model in Ollama's folder, by name. Anything damaged or incomplete is left out."""
    folder = Path(folder) if folder else models_folder()
    manifests = folder / "manifests"
    found = []
    for parent, _folders, files in os.walk(manifests):  # os.walk skips folders it can't read
        for file in files:
            path = Path(parent) / file
            try:
                model = _read_list_file(path, path.relative_to(manifests).parts, folder / "blobs")
            except (OSError, ValueError, RecursionError):
                continue  # one bad list file never hides the others
            if model and not _only_for_search(model.path):
                found.append(model)
    return sorted(found, key=lambda m: m.name.lower())


def _read_list_file(path: Path, parts: tuple[str, ...], blobs: Path) -> OllamaModel | None:
    if len(parts) < 3 or path.stat().st_size > _MAX_LIST_FILE:  # <site>/.../<model>/<tag>
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    layers = data.get("layers") if isinstance(data, dict) else None
    layers = [x for x in layers if isinstance(x, dict) and x.get("mediaType") == MODEL_LAYER] \
        if isinstance(layers, list) else []
    if len(layers) != 1:
        return None
    digest, size = _DIGEST.fullmatch(str(layers[0].get("digest"))), layers[0].get("size")
    if not digest or not isinstance(size, int):
        return None
    blob = blobs / f"sha256-{digest.group(1)}"
    return OllamaModel(_shown_name(parts), blob, size) if is_model_file(blob, size) else None


def _shown_name(parts: tuple[str, ...]) -> str:
    """("registry.ollama.ai", "library", "qwen3", "4b") -> "qwen3:4b", as Ollama itself shows it."""
    *place, model, tag = parts
    if place[0] == "registry.ollama.ai":
        place = place[1:]
        if place == ["library"]:
            place = []
    return "/".join([*place, model]) + f":{tag}"


def is_model_file(path: Path, size: int) -> bool:
    """True if the file is there, has the listed size and starts like a model file."""
    try:
        if Path(path).stat().st_size != size:
            return False
        with open(path, "rb") as handle:
            return handle.read(4) == MAGIC
    except OSError:
        return False


# -------------------------------------------------- the model file's own description
_NUMBERS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
_TEXT, _LIST = 8, 9
_LONGEST_TEXT = 16 * 1024 * 1024


def _only_for_search(path: Path) -> bool:
    """True for "embedding" models (e.g. nomic-embed-text): search helpers that can't write text.

    They say so near the start of the file, before the long word list, so this is quick."""
    try:
        return any(key.endswith(".pooling_type") for key in describe(path, stop_before="tokenizer."))
    except (OSError, ValueError):
        return False  # listed anyway; trying it gives a clear message


def describe(path: Path, stop_before: str | None = None) -> dict[str, str]:
    """The text entries at the start of a model file (its name, its chat instructions...).

    Other entries are given as "". Raises ValueError if they can't be read. Reads only the
    description, not the whole file, and only up to the first name starting with `stop_before`."""
    result = {}
    with open(path, "rb") as handle:
        def number(kind: str):
            data = handle.read(struct.calcsize("<" + kind))
            try:
                return struct.unpack("<" + kind, data)[0]
            except struct.error as exc:
                raise ValueError("The model file ends too early") from exc

        def text() -> bytes:
            length = number("Q")
            data = handle.read(length) if length <= _LONGEST_TEXT else b""
            if len(data) != length:
                raise ValueError("The model file's description is damaged")
            return data

        def skip(kind: int) -> None:
            if kind == _TEXT:
                text()
            elif kind == _LIST:
                item, count = number("I"), number("Q")
                if item in _NUMBERS:
                    step = struct.calcsize("<" + _NUMBERS[item]) * count
                    if handle.tell() + step > total:
                        raise ValueError("The model file's description is damaged")
                    handle.seek(step, os.SEEK_CUR)
                elif item == _TEXT:
                    for _ in range(count):
                        text()
                else:
                    raise ValueError("The model file's description is damaged")
            elif kind in _NUMBERS:
                number(_NUMBERS[kind])
            else:
                raise ValueError("The model file's description is damaged")

        total = os.fstat(handle.fileno()).st_size
        if handle.read(4) != MAGIC:
            raise ValueError("Not a model file")
        if number("I") < 2:
            raise ValueError("The model file is too old")
        number("Q")  # how many tensors
        for _ in range(number("Q")):
            key, kind = text().decode("utf-8", "replace"), number("I")
            if stop_before and key.startswith(stop_before):
                break
            if kind == _TEXT:
                result[key] = text().decode("utf-8", "replace")
            else:
                skip(kind)
                result[key] = ""
    return result


UNSUITABLE = "unsuitable"
THINKING_ONLY = "thinking"


def problem(path: Path) -> str:
    """Why the model can't work with this app, from its own description: "", UNSUITABLE or THINKING_ONLY.

    This only saves time on models that are sure to fail; engine.check_model does the real test."""
    try:
        about = describe(path)
    except (OSError, ValueError):
        return UNSUITABLE
    if not about.get("tokenizer.chat_template", "").strip():
        return UNSUITABLE  # nothing tells the engine how to put questions to it (e.g. Ollama's gpt-oss)
    if "thinking" in about.get("general.finetune", "").lower():
        return THINKING_ONLY  # e.g. Ollama's qwen3:4b, which is Qwen3 4B Thinking 2507
    return ""
