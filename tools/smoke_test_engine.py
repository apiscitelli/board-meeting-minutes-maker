# SPDX-License-Identifier: AGPL-3.0-or-later
"""Windows build check: run the real bundled engine with a small model (from source).

    python tools/smoke_test_engine.py path/to/small-model.gguf

The packaged app runs the same check with: "Board Meeting Minutes Maker.exe" --self-test MODEL REPORT
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from minutes import selftest  # noqa: E402

if __name__ == "__main__":
    sys.exit(selftest.main(["--self-test", sys.argv[1]]))
