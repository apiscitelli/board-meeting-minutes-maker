# SPDX-License-Identifier: AGPL-3.0-or-later
"""Client for llama.cpp's llama-server, using its OpenAI-compatible chat endpoint.

Only the Python standard library is used. The reply is streamed so the window can
show the model is working, and so Cancel stops it at once.
"""

from __future__ import annotations

import http.client
import json
import re
import _socket
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass


class EngineError(Exception):
    """The AI engine failed or could not be reached."""


class RequestAborted(EngineError):
    """Raised when abort() stops a request (the user pressed Cancel)."""


@dataclass
class Activity:
    request_started: float | None  # time.monotonic() when the current request began
    first_token_at: float | None   # when the model started writing its answer
    last_token_at: float | None    # when the model last wrote something
    tokens: int                    # pieces of text written so far in this request


class LlamaServerClient:
    chat_path = "/v1/chat/completions"
    # The longest normal JSON reply seen in testing is about 1,400 tokens. Now and then the
    # model starts repeating itself and would otherwise write until the context is full,
    # which can take hours. Stopping at this length lets the retry below take over.
    json_max_tokens = 4096

    def __init__(self, base_url: str, api_key: str | None = None, temperature: float = 0.2,
                 timeout: int = 900):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = "qwen3"  # llama-server serves one model; the name is only for reports
        self.temperature = temperature
        self.timeout = timeout
        self._lock = threading.Lock()
        self._connection: http.client.HTTPConnection | None = None
        self._aborted = False
        self._request_started: float | None = None
        self._first_token_at: float | None = None
        self._last_token_at: float | None = None
        self._tokens = 0
        self.last_looped = False
        self.last_salvaged = False
        self.last_thought = False  # the model wrote "thinking" although it was told not to

    def abort(self) -> None:
        """Stop the request in progress (safe to call from another thread).

        Closing the connection also makes llama-server stop generating."""
        with self._lock:
            self._aborted = True
            connection = self._connection
        sock = connection.sock if connection is not None else None
        if sock is not None:
            # shutdown() wakes a read that is waiting in another thread on Linux; on Windows only
            # closing the socket does. The reply reader holds a reference to the socket, which makes
            # socket.close() wait for it, so the underlying socket is closed directly.
            for stop in (lambda: sock.shutdown(socket.SHUT_RDWR), lambda: _socket.socket.close(sock)):
                try:
                    stop()
                except OSError:
                    pass

    def activity(self) -> "Activity":
        """A snapshot of the request in progress, for showing that work is happening."""
        with self._lock:
            return Activity(self._request_started, self._first_token_at,
                            self._last_token_at, self._tokens)

    def _stream_chat(self, payload: dict) -> str:
        """POST the chat request with streaming on, and return the full reply text.

        Streaming lets us count the pieces (tokens) as the model writes them,
        so the window can show the model is working, and Cancel can stop it at once."""
        url = urllib.parse.urlsplit(self.base_url + self.chat_path)
        connection_class = (http.client.HTTPSConnection if url.scheme == "https"
                            else http.client.HTTPConnection)
        connection = connection_class(url.hostname, url.port, timeout=self.timeout)
        with self._lock:
            if self._aborted:
                raise RequestAborted("Cancelled")
            self._connection = connection
            self._request_started = time.monotonic()
            self._first_token_at = self._last_token_at = None
            self._tokens = 0
        parts: list[str] = []
        self.last_looped = False
        self.last_thought = False
        try:
            connection.request("POST", url.path, body=json.dumps(payload).encode("utf-8"),
                               headers=self._headers())
            response = connection.getresponse()
            if response.status != 200:
                body = response.read().decode("utf-8", errors="replace")
                raise EngineError(f"The AI engine returned HTTP {response.status}: {body}")
            while True:
                line = response.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                piece, done = self._parse_stream_line(line)
                if piece:
                    parts.append(piece)
                    now = time.monotonic()
                    with self._lock:
                        self._tokens += 1
                        self._last_token_at = now
                        if self._first_token_at is None:
                            self._first_token_at = now
                        tokens = self._tokens
                    # A small model sometimes gets stuck writing the same few lines over and over.
                    # Stop as soon as that shows, rather than waiting for the length cap.
                    if tokens % LOOP_CHECK_EVERY == 0 and repeats_at_end("".join(parts)):
                        self.last_looped = True
                        break
                if done:
                    break
        except (OSError, http.client.HTTPException) as exc:
            if self._aborted:
                raise RequestAborted("Cancelled") from exc
            if isinstance(exc, TimeoutError):
                raise EngineError("The AI engine stopped responding (timed out).") from exc
            raise EngineError(
                f"Lost contact with the AI engine. ({exc})"
            ) from exc
        finally:
            with self._lock:
                self._connection = None
                self._request_started = None
            connection.close()
        if self._aborted:
            raise RequestAborted("Cancelled")
        return "".join(parts)

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    @property
    def last_tokens(self) -> int:
        """Pieces of text written in the most recent request."""
        with self._lock:
            return self._tokens

    def _parse_stream_line(self, line: bytes) -> tuple[str, bool]:
        """Server-sent events: lines like 'data: {...}' and finally 'data: [DONE]'."""
        text = line.decode("utf-8", errors="replace").strip()
        if not text.startswith("data:"):
            return "", False
        data_text = text[5:].strip()
        if data_text == "[DONE]":
            return "", True
        try:
            data = json.loads(data_text)
        except json.JSONDecodeError:
            return "", False
        if data.get("error"):
            raise EngineError(f"The AI engine reported an error: {data['error']}")
        choices = data.get("choices") or [{}]
        delta = choices[0].get("delta") or {}
        piece = delta.get("content") or ""
        if (delta.get("reasoning_content") or "").strip() or "<think>" in piece or "</think>" in piece:
            self.last_thought = True
        return piece, False

    def check(self) -> str:
        try:
            with urllib.request.urlopen(self.base_url + "/health", timeout=10) as response:
                status = json.loads(response.read().decode("utf-8")).get("status")
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise EngineError("The AI engine is not running.") from exc
        if status != "ok":
            raise EngineError(f"The AI engine is still starting up (status: {status}).")
        return "The AI engine is running."

    def chat(self, system: str, user: str, schema: dict | None = None, max_tokens: int | None = None,
             extra: dict | None = None) -> str:
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": True,
            "temperature": self.temperature,
            # Qwen3's "thinking" is slow and not needed for this task.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if extra:
            payload.update(extra)
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "response", "strict": True, "schema": schema},
            }
        return strip_thinking(self._stream_chat(payload))

    def chat_json(self, system: str, user: str, schema: dict) -> dict:
        """Ask for JSON that follows `schema`.

        If the model got stuck repeating itself and was stopped, keep the complete part of what it
        wrote: in testing the loop always started at the last item, and asking again looped the same
        way, so a retry only costs time. Otherwise, if the reply is not valid JSON, ask once more
        with sampling that discourages repeats, and if that fails too keep the complete part of the
        longer reply. `last_salvaged` is True whenever part of a reply was kept, so the caller can warn.
        """
        self.last_salvaged = False
        reply = self.chat(system, user, schema, max_tokens=self.json_max_tokens)
        try:
            return parse_json(reply)
        except ValueError:
            replies = [reply]
        if self.last_looped:
            kept = salvage_json(reply)
            if kept:
                self.last_salvaged = True
                return kept
        reply = self.chat(
            system,
            user + "\n\nIMPORTANT: Reply with valid JSON only, matching the requested structure.",
            schema,
            max_tokens=self.json_max_tokens,
            extra=AVOID_REPEATS,
        )
        try:
            return parse_json(reply)
        except ValueError as exc:
            replies.append(reply)
            error = exc
        kept = [value for value in (salvage_json(r) for r in replies) if value]
        if not kept:
            raise error
        self.last_salvaged = True
        return max(kept, key=lambda value: len(json.dumps(value)))


# How often (in pieces of text) to check whether the reply has started repeating itself.
LOOP_CHECK_EVERY = 32
# llama.cpp's "DRY" sampler makes long word-for-word repeats unlikely without affecting short ones,
# such as JSON keys (its default sequence breakers include quotes and colons).
AVOID_REPEATS = {"dry_multiplier": 0.8, "dry_base": 1.75, "dry_allowed_length": 2}


def repeats_at_end(text: str, min_block: int = 120, max_block: int = 2000, times: int = 3) -> int:
    """If `text` ends with the same block of at least `min_block` characters `times` times in a row,
    return the block's length; otherwise 0. Legitimate minutes never repeat a long block exactly."""
    n = len(text)
    for size in range(min_block, min(max_block, n // times) + 1):
        block = text[n - size:]
        if all(text[n - (k + 1) * size:n - k * size] == block for k in range(1, times)):
            return size
    return 0


def salvage_json(text: str) -> dict | None:
    """Keep the complete part of a JSON reply that was cut off: close it at the last point where a
    value had ended, then drop exact repeats from every list. None if nothing usable is left."""
    text = strip_thinking(text)
    start = text.find("{")
    if start == -1:
        return None
    text = text[start:]
    closers: list[str] = []
    cuts: list[tuple[int, str]] = []
    in_string = escaped = False
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            closers.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not closers or closers.pop() != ch or not closers:
                break
            cuts.append((i + 1, "".join(reversed(closers))))
    for end, closing in reversed(cuts[-400:]):
        try:
            value = json.loads(text[:end] + closing)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return _drop_repeats(value)
    return None


def _drop_repeats(value):
    if isinstance(value, dict):
        return {key: _drop_repeats(item) for key, item in value.items()}
    if isinstance(value, list):
        kept, seen = [], set()
        for item in value:
            key = json.dumps(item, sort_keys=True)
            if key not in seen:
                seen.add(key)
                kept.append(_drop_repeats(item))
        return kept
    return value


def strip_thinking(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return text.strip()


def parse_json(text: str) -> dict:
    text = strip_thinking(text)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("No JSON object found in model reply")
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError(f"Model reply was not valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("Model reply was not a JSON object")
    return value
