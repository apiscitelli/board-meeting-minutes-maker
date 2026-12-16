# Implementation Plan: Minutes from an audio recording (v1.1)

Source spec: [docs/SPEC-audio-input.md](../docs/SPEC-audio-input.md)
Task list: [tasks/todo.md](todo.md)

## Overview

Add audio recordings as a second kind of input. The new flow is: recording(s) → decode with Windows' own Media Foundation → speech-to-text with bundled whisper.cpp (speech model downloaded on first use) → a plain transcript with timestamps every few minutes → the **existing** minutes pipeline. A typed transcript skips the first two steps. Three new pieces sit around the existing code: a decoder helper, a speech engine wrapper and a second downloadable model. The minutes pipeline only gains the "no speaker labels" name rules and the new "Who attended" field.

## Architecture decisions

- **Decoder: a tiny C++ helper, `mfdecode.exe`, built on CI with MSVC.** It uses Media Foundation's Source Reader. `mfdecode --info <files>` prints each file's duration (instant, used for the estimate). `mfdecode <files> -o out.wav` writes one 16 kHz mono 16-bit WAV, joining the files in order. It's about 200 lines, MIT/AGPL, and adds no dependencies or ffmpeg. Calling MF's COM interfaces from Python with ctypes would avoid the C++ but is fragile; that is the fallback if the helper causes trouble.
- **Speech engine: `whisper-cli.exe` from whisper.cpp, pinned and checked by SHA-256** in `tools/fetch_engine.py`, like llama-server. It runs as a child process using the existing job-object and kill-with-parent code in `engine.py`. Progress comes from `--print-progress`. Cancel kills the process. Output is JSON (`-oj`), which we turn into paragraphs.
- **Graphics card**: use whisper.cpp's Vulkan build if one is published for Windows. Otherwise build it on CI, the same way the llama.cpp builds were chosen. Use the processor if the Vulkan build fails, with the same "test once, remember" rule as the minutes engine.
- **Silence and hallucinations**: whisper invents text during long silences. Turn on whisper.cpp's built-in VAD (voice activity detection) with the Silero model, about 1 MB and MIT licensed. It's shipped inside the package so it needs no extra download.
- **Spelling hints**: saved names/acronyms and the "Who attended" list are passed as whisper's `--prompt`, capped to the prompt's size limit.
- **Transcript format**: paragraphs split at pauses, with a `[0:15:00]` marker every ~3 minutes. It is plain text, so the existing clean-up, agenda matching and in-camera detection work unchanged. It's saved exactly as given to the minutes step.
- **Name rule** (spec §4): a prompt rule for unlabelled transcripts, plus a code check after the model runs. Any mover, seconder or owner whose name doesn't appear in the transcript (fuzzy match) becomes `[name?]`, which counts in the review list. This lives in `pipeline._use_known_names` and its neighbours.
- **Speech model**: a second `ModelInfo` in `model_files.py` (Whisper large-v3-turbo q5_0, about 574 MB, fixed SHA-256). Download, resume and load-from-file are reused as-is.
- **Test audio is made up**: Piper text-to-speech voices reading the made-up Riverside meetings, using several voices for different speakers. ffmpeg is used **only on the developer machine** to make .m4a/.mp3 copies; it is never bundled. Short clips (~30 s per format) are committed for CI. The 20-minute meeting is built by a script, not committed.
- **Development here and on CI**: whisper.cpp builds on Linux too, so speech, pipeline and app tests run in this container as llama-server did. Windows-only parts (mfdecode, packaging) are checked on the GitHub Windows runner.

## Dependency graph

```
test audio (T1) ──┬── mfdecode helper (T2) ──┐
                  └── speech engine (T3) ────┼── audio→minutes from command line (T5) ── app: pick recordings (T7)
speech model download (T4) ──────────────────┘          │                                  │
"Who attended" field (T6) ──────────────────────────────┘                     app: first-use download (T8)
                                                                               app: run, cancel, transcript dialog (T9)
                                                                                           │
                                                                 packaging + self-test (T10) ── docs (T11) ── hardware check (T12)
```

## Task list

See [todo.md](todo.md) for acceptance criteria and checks.

### Phase 1: Risky foundations (find problems first)
- [ ] T1: Made-up test recordings
- [ ] T2: Windows decoder helper (mfdecode)
- [ ] T3: Speech engine wrapper (whisper.cpp)

**Checkpoint 1** (with Anthony): decoding and speech-to-text both work on GitHub's Windows machine. Speed of the turbo model on its processor is measured.

### Phase 2: End-to-end from the command line
- [ ] T4: Speech model download
- [ ] T5: Recording → minutes from the command line, with the name rules and saved transcript
- [ ] T6: "Who attended" field in the pipeline (recordings and transcripts)

**Checkpoint 2** (with Anthony): the 20-minute made-up recording gives minutes scoring within 10 points of the typed version. No invented names.

### Phase 3: The app
- [ ] T7: Main window accepts recordings (several files, order, estimate, messages)
- [ ] T8: First-use speech model download, Setup and About
- [ ] T9: Two-stage run, cancel, in-camera transcript dialog, done message

**Checkpoint 3** (with Anthony): screenshots plus a test build to try on his PC.

### Phase 4: Ship
- [ ] T10: Packaging and the packaged self-test
- [ ] T11: Privacy wording in every document
- [ ] T12: Hardware check, model choice, version 1.1 to the Store

**Checkpoint 4**: all spec success criteria met; Anthony submits the update.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Windows "N" editions (Europe/Korea) have no Media Foundation unless the free Media Feature Pack is installed | Med | mfdecode reports this clearly, and the app says how to install the pack. Typed transcripts still work. |
| GitHub's Windows Server runner may lack Media Foundation | Med | T2 checks first. If it's missing, install the Server Media Foundation feature in the workflow. |
| No prebuilt whisper.cpp Vulkan build for Windows | Med | Build it on CI (Vulkan SDK), or ship the processor build only for 1.1 and add the graphics card in an update. |
| Turbo model too slow on the Iris Xe laptop | Med | Measured in T12. If it takes more than ~1.5 h per hour of audio, switch to medium.en q5_0 (a release change, not a setting). |
| Whisper invents text during silence or repeats itself | High | Built-in VAD, plus a code check that removes runs of repeated lines. The test recording has long pauses on purpose. |
| Names misheard ("Marie" vs "Maria") | Med | Spelling hints via the prompt. The attendance list corrects close misspellings. Anything else becomes `[name?]`. |
| Long meetings (3 h) and memory use | Low | The 16 kHz mono WAV of 3 h is about 350 MB on disk, and whisper streams it. Test a 3 h file once on CI. |
| Store package size | Low | whisper-cli + DLLs + VAD model are about 20–30 MB. Checked in T10 against the spec's 30 MB limit. |
| MSIX restrictions on running child programs | Low | It already works for llama-server, and the same pattern is used. |

## Open questions

None for Anthony right now. Technical choices still to be settled in T2/T3 are recorded in the risks above. If any of them needs a change to the spec (for example, no graphics-card speech engine in 1.1), I'll ask first.
