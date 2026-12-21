# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make examples/sample-recording.mp3: a made-up 2-minute board meeting, read by Piper voices.

Developer tool only (the app never uses Piper or ffmpeg). The meeting is a shortened,
made-up version of examples/sample_transcript.txt, used to get real Vibe output for tests.

Voices (licence-safe only; never lessac or libritts_r):
    en_US-kristin-medium  public domain (LibriVox)
    en_US-joe-medium      CC0
    en_GB-vctk-medium     CC BY 4.0 (VCTK corpus, University of Edinburgh)

    pip install piper-tts        # plus ffmpeg on the PATH
    python tools/make_sample_recording.py VOICES_DIR [OUTPUT.mp3]

VOICES_DIR holds the three .onnx files and their .onnx.json files, from
https://huggingface.co/rhasspy/piper-voices (en/en_US/kristin/medium, en/en_US/joe/medium,
en/en_GB/vctk/medium).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

# Who reads each person: (voice file, speaker id or None).
VOICES = {
    "Maria": ("en_US-kristin-medium", None),
    "James": ("en_US-joe-medium", None),
    "Priya": ("en_GB-vctk-medium", 1),   # p236
    "Laura": ("en_GB-vctk-medium", 3),   # p250
    "Grace": ("en_GB-vctk-medium", 2),   # p264
}

# Times and amounts are written as words, so every voice reads them the same way.
# Checks the recording is meant for: a call to order at a time said aloud; a motion whose
# mover and seconder are named aloud (agenda); a motion whose mover is never named (hampers);
# an action item; a short in-camera part with its times said aloud.
SCRIPT = [
    ("Maria", "Okay everyone, it's seven oh five, so I'll call the meeting to order. Welcome to the "
              "November board meeting of the Riverside Community Food Network. We have quorum. "
              "Tom sent his regrets."),
    ("Maria", "First, the agenda. Can I have a motion to approve it as presented?"),
    ("Priya", "I move that we approve the agenda as presented."),
    ("Maria", "Thank you, Priya. Is there a seconder?"),
    ("James", "Second."),
    ("Maria", "Thanks, James. All in favour? Any opposed? That's carried. Priya, over to you for "
              "the treasurer's report."),
    ("Priya", "Thanks. As of October thirty-first we have about eighty-four thousand dollars in the "
              "operating account. Revenue is on budget, but repairs to the delivery van are "
              "thirty percent over budget for the year."),
    ("Maria", "Let's make that an action. Priya, can the finance committee bring van replacement "
              "options to the January meeting?"),
    ("Priya", "Yes, we can do that."),
    ("Maria", "Next, the holiday hamper program. Would someone like to put it in a motion?"),
    ("Laura", "I move that the board approve the holiday hamper program for up to four hundred and "
              "fifty hampers, with a maximum draw of eight thousand dollars from the reserve fund."),
    ("Grace", "I'll second that."),
    ("Maria", "Any discussion? All in favour? Opposed? The motion carries."),
    ("Maria", "We have a personnel matter to discuss. Can I have a motion to go in camera?"),
    ("James", "So moved."),
    ("Maria", "Thank you. It's seven forty, and we're now in camera."),
    ("Laura", "The warehouse coordinator has asked for a change in hours, for personal reasons. "
              "I suggest we keep the details confidential."),
    ("Maria", "Agreed. We'll ask our executive director to follow up privately. Can I have a "
              "motion to come out of camera?"),
    ("Priya", "So moved."),
    ("Maria", "We're out of camera at seven fifty. Grace, can you send a save-the-date for the "
              "volunteer event by the end of November?"),
    ("Grace", "Yes, I'll send that out."),
    ("Maria", "Our next meeting is January twentieth. Can I have a motion to adjourn?"),
    ("Laura", "So moved."),
    ("Maria", "Thank you everyone. The meeting is adjourned at seven fifty-five."),
]

PAUSE_SECONDS = 0.7


def speak(voices_dir: Path, person: str, text: str, out: Path) -> None:
    voice, speaker = VOICES[person]
    cmd = [sys.executable, "-m", "piper", "-m", str(voices_dir / f"{voice}.onnx"), "-f", str(out)]
    if speaker is not None:
        cmd += ["-s", str(speaker)]
    subprocess.run(cmd, input=text.encode(), check=True, capture_output=True)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    voices_dir = Path(sys.argv[1])
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "examples/sample-recording.mp3")
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, (person, text) in enumerate(SCRIPT):
            part = Path(tmp) / f"{i:02d}.wav"
            speak(voices_dir, person, text, part)
            parts.append(part)
        # Join the lines with short pauses (all three voices are 22,050 Hz mono 16-bit).
        joined = Path(tmp) / "meeting.wav"
        with wave.open(str(joined), "wb") as dst:
            dst.setnchannels(1)
            dst.setsampwidth(2)
            dst.setframerate(22050)
            silence = b"\0\0" * int(22050 * PAUSE_SECONDS)
            for part in parts:
                with wave.open(str(part), "rb") as src:
                    assert src.getframerate() == 22050 and src.getnchannels() == 1
                    dst.writeframes(src.readframes(src.getnframes()))
                dst.writeframes(silence)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined),
                        "-ac", "1", "-b:a", "64k", "-map_metadata", "-1", str(out)], check=True)
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
