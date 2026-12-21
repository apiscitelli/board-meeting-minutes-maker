Real Vibe output from a MADE-UP recording (examples/sample-recording.mp3). Safe to commit:
no real meeting, organization or person.

Made by Anthony on 21 Dec 2026 with Vibe 3.4.0 (Windows), speech model Whisper Large v3 Turbo.

default.txt     Save as .txt, default settings. Three long paragraphs (about 45 seconds of
                speech each), blank line between, no timestamps, no speaker labels.
                NOTE: Anthony's own earlier file (default settings too) was short pieces of
                5-10 words per paragraph. Both layouts must be handled.
timestamps.txt  Save as .txt with timestamps on. The same paragraphs, each after its own line
                "MM:SS.mmm --> MM:SS.mmm" (e.g. "00:50.000 --> 01:33.620"; no hours).
default.srt     Save as .srt. Normal SubRip, one sentence or part-sentence per cue.
default.docx    Save as .docx. First paragraph is the file name
                ("File-examples_sample-recording"), then the same three paragraphs.

Speaker detection: turned on, but the .txt came out identical to default.txt (no
"Speaker N" labels), so it is not kept. Speaker-label tests use the made-up variants (T1).

Whisper mistakes worth testing against (the recording says the right thing):
  "it's 7:00-4:00-4:00" for "seven forty" (in camera); "adjourned at 7:05" for
  "seven fifty-five"; "$8,000" for "eighty-four thousand dollars"; "$150 ampers" for
  "four hundred and fifty hampers"; "we have a warm" for "we have quorum"; a stray "to:"
  (the colon case); "Any dis-disc-c-c-c-n?" repeated (whisper stutter); "come to camera"
  for "come out of camera".
