# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make test versions of the made-up meetings, the way transcription apps such as Vibe write them.

For each made-up meeting in tests/fixtures/synthetic/ this writes, to tests/fixtures/variants/:

  <name>.unlabelled.txt    No speaker names. Cut into short pieces of about 5-10 words, one per
                           paragraph with a blank line between, often mid-sentence; a few start
                           with "- " at a change of speaker. (The layout measured from a real
                           Vibe .txt, 21 Dec 2026.)
  <name>.speakers.txt      Each person replaced by a consistent "Speaker N" (numbered in order of
                           first appearance), as "Speaker N: text" lines.
  <name>.timestamped.txt   No speaker names, in long paragraphs (about 45 seconds of speech), each
                           after a line "MM:SS.mmm --> MM:SS.mmm": Vibe 3.4.0's .txt with
                           timestamps on (tests/fixtures/vibe/timestamps.txt).
  <name>.<variant>.attendees.txt  Who was present, full names where the meeting says them, one per
                           line, taken from the answer key (for "Who attended" tests).

terms.txt (names and acronyms for the baseline tool) is copied as it is. Agendas are not copied: the variants are scored without an agenda. The output is the same every
time it is run (the cutting uses a fixed random seed per meeting).

    python tools/make_transcript_variants.py
"""

from __future__ import annotations

import json
import random
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minutes.names import clean_name  # noqa: E402
from minutes.readers import read_document  # noqa: E402
from minutes.transcripts import normalize_transcript  # noqa: E402

SOURCE = ROOT / "tests" / "fixtures" / "synthetic"
OUTPUT = ROOT / "tests" / "fixtures" / "variants"
VARIANTS = ("unlabelled", "speakers", "timestamped")

_LINE = re.compile(r"^([^:]{1,60}):\s+(.*)$")
WORDS_PER_SECOND = 2.5          # ordinary speech, about 150 words a minute
PARAGRAPH_SECONDS = 45          # Vibe's timestamped paragraphs were 25-50 seconds


def spoken_lines(path: Path) -> list[tuple[str, str]]:
    """(label, text) for each spoken line, after the app's own tidying. Title lines are dropped."""
    lines = []
    for line in normalize_transcript(read_document(path)).splitlines():
        m = _LINE.match(line.strip())
        if m and m.group(2).strip():
            lines.append((m.group(1).strip(), m.group(2).strip()))
    return lines


def unlabelled(lines: list[tuple[str, str]], rng: random.Random) -> str:
    """Short pieces, one per paragraph, as Vibe's default .txt (measured layout)."""
    pieces = []
    previous = None
    for label, text in lines:
        words = text.split()
        first = True
        while words:
            size = rng.randint(5, 10)
            if len(words) - size < 3:        # don't leave a one- or two-word scrap
                size = len(words)
            piece = " ".join(words[:size])
            words = words[size:]
            if first and previous is not None and label != previous and rng.random() < 0.3:
                piece = "- " + piece
            pieces.append(piece)
            first = False
        previous = label
    return "\n\n".join(pieces) + "\n"


def speakers(lines: list[tuple[str, str]]) -> str:
    numbers: dict[str, int] = {}
    out = []
    for label, text in lines:
        n = numbers.setdefault(label, len(numbers) + 1)
        out.append(f"Speaker {n}: {text}")
    return "\n".join(out) + "\n"


def _stamp(seconds: float) -> str:
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes):02d}:{rest:06.3f}"


def timestamped(lines: list[tuple[str, str]]) -> str:
    words = " ".join(text for _, text in lines).split()
    per_paragraph = int(PARAGRAPH_SECONDS * WORDS_PER_SECOND)
    out = []
    start = 0.05
    for i in range(0, len(words), per_paragraph):
        chunk = words[i:i + per_paragraph]
        end = start + len(chunk) / WORDS_PER_SECOND
        out.append(f"{_stamp(start)} --> {_stamp(end)}\n{' '.join(chunk)}")
        start = end
    return "\n\n".join(out) + "\n"


def attendees(key: dict, lines: list[tuple[str, str]]) -> list[str]:
    """Full names for the answer key's Present list, where the meeting gives them."""
    labels = [clean_name(label) for label, _ in lines]
    text = " ".join(t for _, t in lines)
    names = []
    for entry in key.get("present", []):
        full = next((n for n in labels if n and entry in n.split() and len(n.split()) >= 2), None)
        if not full:
            m = (re.search(rf"\b([A-Z][a-z]+ {re.escape(entry)})\b", text)
                 or re.search(rf"\b({re.escape(entry)} [A-Z][a-z]+)\b", text))
            full = m.group(1) if m else entry
        names.append(full)
    return names


def make_all(source: Path = SOURCE, output: Path = OUTPUT) -> list[Path]:
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    written = [Path(shutil.copyfile(source / "terms.txt", output / "terms.txt"))]
    for key_path in sorted(source.glob("*.key.json")):
        name = key_path.name[: -len(".key.json")]
        transcript = next(p for p in source.iterdir()
                          if p.stem == name and ".key." not in p.name and ".agenda." not in p.name)
        lines = spoken_lines(transcript)
        key = json.loads(key_path.read_text(encoding="utf-8"))
        texts = {
            "unlabelled": unlabelled(lines, random.Random(name)),
            "speakers": speakers(lines),
            "timestamped": timestamped(lines),
        }
        listed = "\n".join(attendees(key, lines)) + "\n"
        for variant in VARIANTS:
            for path, content in ((output / f"{name}.{variant}.txt", texts[variant]),
                                  (output / f"{name}.{variant}.attendees.txt", listed)):
                path.write_text(content, encoding="utf-8", newline="\n")
                written.append(path)
    return written


def main() -> int:
    written = make_all()
    print(f"Wrote {len(written)} files to {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
