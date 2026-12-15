# SPDX-License-Identifier: AGPL-3.0-or-later
"""A stand-in for llama-server, for tests. It accepts the same options the app passes.

FAKE_GPU controls what happens when it is NOT given "--device none" (the graphics-card build):
  ok (default), crash (exits at once), slow (writes slowly).
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

args = sys.argv[1:]
port = int(args[args.index("--port") + 1])
host = args[args.index("--host") + 1]
key = os.environ.get("LLAMA_API_KEY", "")
gpu = "--device" not in args
mode = os.environ.get("FAKE_GPU", "ok") if gpu else "ok"
if mode == "crash":
    print("fake: no graphics card", flush=True)
    sys.exit(3)
delay = 0.05 if mode == "slow" else 0.002
if os.environ.get("FAKE_ARGS_FILE"):
    with open(os.environ["FAKE_ARGS_FILE"], "a") as handle:
        handle.write(json.dumps(args) + "\n")
started = time.monotonic()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            loading = time.monotonic() - started < 0.6
            self.send_response(503 if loading else 200)
            self.end_headers()
            body = {"error": {"message": "Loading model"}} if loading else {"status": "ok"}
            self.wfile.write(json.dumps(body).encode())

    def do_POST(self):
        if self.headers.get("Authorization") != f"Bearer {key}":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":{"message":"Invalid API Key"}}')
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for _ in range(request.get("max_tokens") or 10):
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"x"}}]}\n\n')
            self.wfile.flush()
            time.sleep(delay)
        self.wfile.write(b"data: [DONE]\n\n")


ThreadingHTTPServer((host, port), Handler).serve_forever()
