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
        piece = (choices[0].get("delta") or {}).get("content") or ""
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

    def chat(self, system: str, user: str, schema: dict | None = None, max_tokens: int | None = None) -> str:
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
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "response", "strict": True, "schema": schema},
            }
        return strip_thinking(self._stream_chat(payload))

    def chat_json(self, system: str, user: str, schema: dict) -> dict:
        """Ask for JSON that follows `schema`; retry once if the reply is not valid JSON."""
        reply = self.chat(system, user, schema, max_tokens=self.json_max_tokens)
        try:
            return parse_json(reply)
        except ValueError:
            reply = self.chat(
                system,
                user + "\n\nIMPORTANT: Reply with valid JSON only, matching the requested structure.",
                schema,
                max_tokens=self.json_max_tokens,
            )
            return parse_json(reply)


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
