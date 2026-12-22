# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command-line use (optional):

    python -m minutes transcript.docx --agenda agenda.pdf --org "My Non-Profit" -o minutes.docx
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import messages
from .engine import start_engine_for_tools
from .llm_client import EngineError
from .pipeline import Settings, generate_minutes
from .readers import ReadError, read_document
from .transcripts import normalize_transcript
from .writer import in_camera_path, write_docx, write_in_camera_docx


def split_names(text: str) -> list[str]:
    """Names typed with commas or semicolons between them."""
    return [n.strip() for n in re.split(r"[,;]", text or "") if n.strip()]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Turn a meeting transcript into formal minutes (.docx).")
    parser.add_argument("transcript", help="Transcript file (.txt, .docx or .pdf)")
    parser.add_argument("--agenda", help="Optional agenda file (.txt, .docx or .pdf)")
    parser.add_argument("-o", "--output", help="Output .docx file")
    parser.add_argument("--org", default="", help="Organization name")
    parser.add_argument("--meeting-type", default="Board of Directors Meeting")
    parser.add_argument("--date", default="", help="Meeting date (overrides the transcript)")
    parser.add_argument("--location", default="")
    parser.add_argument("--engine", choices=("auto", "vulkan", "cpu"), default="auto",
                        help="Run the AI on the graphics card (vulkan), the processor (cpu), or test both (auto)")
    parser.add_argument("--model-file", help="The model file (default: the one the app downloaded)")
    parser.add_argument("--chunk-words", type=int, default=1800)
    parser.add_argument("--in-camera", choices=("normal", "brief", "motions"), default="brief",
                        help="How in-camera sessions are written (default: brief)")
    parser.add_argument("--in-camera-separate", action="store_true",
                        help="Put in-camera sessions in a separate, confidential document")
    parser.add_argument("--terms", default="",
                        help="Names the transcript may misspell, separated by commas")
    parser.add_argument("--acronyms", default="",
                        help="Acronyms, separated by commas, optionally with meanings: \"MLS = Maplewood Literacy Society\"")
    parser.add_argument("--attendees", default="",
                        help="Who attended this meeting, separated by commas or semicolons: \"Maria Lopez, Omar Haddad\"")
    parser.add_argument("--speaker", action="append", default=[], metavar="\"Speaker 1=Name\"",
                        help="A name for an unnamed speaker label (can be given more than once)")
    names = parser.add_mutually_exclusive_group()
    names.add_argument("--unlabelled", action="store_true",
                       help="Treat the transcript as having no speaker labels (normally detected by itself)")
    names.add_argument("--labelled", action="store_true",
                       help="Treat the transcript as having speaker labels (normally detected by itself)")
    args = parser.parse_args(argv)

    try:
        transcript = normalize_transcript(read_document(args.transcript))
        agenda = read_document(args.agenda) if args.agenda else None
    except ReadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = Settings(org_name=args.org, meeting_type=args.meeting_type, meeting_date=args.date,
                        location=args.location, chunk_words=args.chunk_words, terms=args.terms,
                        acronyms=args.acronyms, in_camera=args.in_camera,
                        in_camera_separate=args.in_camera_separate,
                        unlabelled=True if args.unlabelled else (False if args.labelled else None),
                        attendees=split_names(args.attendees),
                        speaker_names=dict(pair.split("=", 1) for pair in args.speaker if "=" in pair))
    output = Path(args.output) if args.output else Path(args.transcript).with_name(
        f"Minutes - {Path(args.transcript).stem}.docx")
    engine = None
    try:
        engine = start_engine_for_tools(args.engine, args.model_file)
        minutes = generate_minutes(engine.client(), transcript, agenda, settings,
                                   progress=lambda f, m: print(f"[{f:4.0%}] {m}"))
    except EngineError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.stop()
    write_docx(minutes, output)
    print(f"Saved: {output}")
    confidential = write_in_camera_docx(minutes, in_camera_path(output))
    if confidential:
        print(f"Saved the in-camera minutes (confidential): {confidential}")
    print(messages.CHECKING_NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
