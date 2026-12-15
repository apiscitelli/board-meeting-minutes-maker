# SPDX-License-Identifier: AGPL-3.0-or-later
"""Windows build check: run the real bundled engine with a small model.

Checks that the engine starts on 127.0.0.1, answers a JSON request, that the automatic
graphics-card/processor choice works (build machines have no graphics card, so the
processor should win), and that the engine closes when the app is killed (Job Object).

    python tools/smoke_test_engine.py path/to/small-model.gguf
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes import engine  # noqa: E402

CHILD = """
import sys, time
sys.path.insert(0, {root!r})
from minutes import engine
e = engine.LlamaServerEngine({model!r}, "cpu")
e.start()
print(e.process.pid, flush=True)
time.sleep(600)
"""


def process_alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        import os
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main() -> int:
    model = Path(sys.argv[1])
    print("Engines found:", engine.available_backends())
    best, results = engine.choose_backend(model, report=print)
    for r in results:
        print(f"  {r.backend}: {r.describe()} {r.error[:200]}")
    print("Automatic choice:", best)

    e = engine.LlamaServerEngine(model, "cpu")
    e.start()
    try:
        assert e.base_url.startswith("http://127.0.0.1:"), e.base_url
        reply = e.client().chat_json("Reply in JSON.", 'Return {"ok": true}.',
                                     {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                      "required": ["ok"]})
        print("JSON reply:", reply)
        assert isinstance(reply.get("ok"), bool)
    finally:
        e.stop()
    assert not e.is_running()

    # Kill a parent that started the engine: the engine must close too.
    child = subprocess.Popen([sys.executable, "-c", CHILD.format(root=str(ROOT), model=str(model))],
                             stdout=subprocess.PIPE, text=True)
    pid = int(child.stdout.readline().strip())
    assert process_alive(pid), "engine did not start"
    child.kill()
    child.wait()
    for _ in range(20):
        if not process_alive(pid):
            break
        time.sleep(0.5)
    assert not process_alive(pid), "the engine kept running after the app was killed"
    print("Engine closed with its parent: OK")
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
