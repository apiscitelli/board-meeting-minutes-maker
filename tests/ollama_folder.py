# SPDX-License-Identifier: AGPL-3.0-or-later
"""Made-up Ollama folders for the tests: tiny model files laid out as Ollama does it."""

import hashlib
import json
import struct


def gguf(template="{{ messages }}", finetune=None, filler=b"", pooling=False) -> bytes:
    def text(value):
        value = value.encode()
        return struct.pack("<Q", len(value)) + value

    entries = [text("general.architecture") + struct.pack("<I", 8) + text("llama"),
               text("some.number") + struct.pack("<II", 4, 7),
               text("some.scores") + struct.pack("<IIQ", 9, 6, 3) + struct.pack("<3f", 1, 2, 3),
               text("tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 2) + text("a") + text("b")]
    if pooling:  # an embedding model, for search only
        entries.insert(1, text("nomic-bert.pooling_type") + struct.pack("<II", 4, 1))
    if finetune:
        entries.append(text("general.finetune") + struct.pack("<I", 8) + text(finetune))
    if template is not None:
        entries.append(text("tokenizer.chat_template") + struct.pack("<I", 8) + text(template))
    return b"GGUF" + struct.pack("<IQQ", 3, 0, len(entries)) + b"".join(entries) + filler


def add(folder, name="library/llama3.2/latest", data=None, site="registry.ollama.ai", **layer):
    """Add one model; `layer` overrides what its list file says."""
    data = gguf(filler=name.encode()) if data is None else data
    digest = hashlib.sha256(data).hexdigest()
    (folder / "blobs").mkdir(parents=True, exist_ok=True)
    blob = folder / "blobs" / f"sha256-{digest}"
    blob.write_bytes(data)
    listed = folder / "manifests" / site / name
    listed.parent.mkdir(parents=True, exist_ok=True)
    entry = {"mediaType": "application/vnd.ollama.image.model", "digest": f"sha256:{digest}", "size": len(data)}
    listed.write_text(json.dumps({"schemaVersion": 2, "layers": [
        {"mediaType": "application/vnd.ollama.image.license", "digest": "sha256:" + "0" * 64, "size": 5},
        entry | layer]}))
    return blob
