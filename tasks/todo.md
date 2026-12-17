# Tasks: Minutes from an audio recording (v1.1)

Plan: [plan.md](plan.md) · Spec: [../docs/SPEC-audio-input.md](../docs/SPEC-audio-input.md)

Standing checks for every task: `python3 -m pytest -q` passes, `python3 -m pyflakes` is clean on touched files, the real-names scan of the staged diff is clean, and nothing from real meetings is used.

## Phase Q (next, before audio): Minutes quality

Plan: [plan-minutes-quality.md](plan-minutes-quality.md). Decisions made 17 Dec 2026 (see plan). **Start each item only when Anthony says go.**
Ships as a 1.0.x Store update together with the changes already on main.

- [x] ~~Q1: "Received" vs "approved"~~ skipped (Anthony, 17 Dec 2026)
- [x] **Q2: Flag agreements made without a formal motion** (S)
- [x] **Q3: Conflict of interest declarations** (M)
- [x] **Q4: Keep the motion wording exact** (M)
- [x] **Q5: Flag sensitive matters discussed in open session** (M)
- [ ] Checkpoint: baseline holds, green Windows build, Anthony tests, Store update

## Phase 1: Risky foundations

- [ ] **T1: Made-up test recordings** (S)
  - Acceptance:
    - `tools/make_test_audio.py` uses Piper voices (one per speaker) to read a made-up Riverside meeting script, with pauses and an in-camera part.
    - Short clips (~30 s) are committed in `tests/fixtures/audio/` as .wav, .mp3 and .m4a, plus a two-part .mp3 pair.
    - The 20-minute meeting and its answer key are made by the script, not committed.
  - Verify: the clips play. Their total size is under 2 MB. The script runs again from scratch.
  - Files: `tools/make_test_audio.py`, `tests/fixtures/audio/*`, `tests/fixtures/synthetic/audio_meeting.json`
  - Depends on: none

- [ ] **T2: Windows decoder helper (mfdecode)** (M)
  - Acceptance:
    - `mfdecode --info` prints durations. `mfdecode a b -o out.wav` writes 16 kHz mono 16-bit WAV, joined in order.
    - An unreadable file gives a distinct exit code and message.
    - The Python wrapper `minutes/audio.py` (`duration()`, `decode()`, cancellable) is in place.
  - Verify: a new CI step builds it with MSVC and decodes every fixture, with durations within 0.5 s of the source. Unit tests for the wrapper use a fake helper on Linux.
  - Files: `tools/mfdecode/mfdecode.cpp`, `tools/mfdecode/build.bat`, `minutes/audio.py`, `tests/test_audio.py`, `.github/workflows/windows.yml`
  - Depends on: T1

- [ ] **T3: Speech engine wrapper (whisper.cpp)** (M)
  - Acceptance:
    - `tools/fetch_engine.py` fetches pinned whisper.cpp Windows builds: the processor build, plus Vulkan if one is available. They're checked by SHA-256.
    - `minutes/speech.py` runs whisper-cli with VAD, an English prompt hint and progress callbacks. It turns the JSON output into paragraphs with `[h:mm:ss]` markers and removes repeated-line loops.
    - Cancel ends the process within 5 s.
  - Verify: on Linux (a whisper.cpp build here) the tiny model transcribes the 30 s clip and contains the motion's words. There's a cancel test. On CI Windows, the same check runs with the downloaded build.
  - Files: `tools/fetch_engine.py`, `minutes/speech.py`, `minutes/engine.py` (shared process helpers), `tests/test_speech.py`
  - Depends on: T1

### Checkpoint 1: show Anthony
- [ ] Decode and speech-to-text pass on GitHub's Windows machine
- [ ] Turbo model speed on the CI processor recorded (minutes per hour of audio)
- [ ] Any spec-affecting surprise (Media Foundation, Vulkan) raised with Anthony

## Phase 2: End-to-end from the command line

- [ ] **T4: Speech model download** (S)
  - Acceptance:
    - A `WHISPER_TURBO` ModelInfo (URL, size, SHA-256) is added. `download()` and `load_from_file()` work for it unchanged.
    - `is_installed()` is per model. Its file lives next to the Qwen model in the data folder.
  - Verify: unit tests (resume, bad checksum) parametrised over both models. A real download here matches the SHA-256.
  - Files: `minutes/model_files.py`, `minutes/paths.py`, `tests/test_model_files.py`
  - Depends on: none

- [ ] **T5: Recording → minutes from the command line** (M)
  - Acceptance:
    - `python -m minutes <recordings...>` decodes the recordings, makes the transcript and makes the minutes.
    - The transcript is saved beside the minutes as `Transcript - <name>.txt`.
    - A partial transcript is kept in the data folder and reused by a re-run.
    - For unlabelled transcripts, the prompt rule plus the code check turn any name not said in the transcript into `[name?]`, and it is counted in the review list.
  - Verify: a unit test with an invented mover gives `[name?]`. Running it with the 30 s clip and the tiny model works on Linux. Typed-transcript tests are unchanged.
  - Files: `minutes/__main__.py`, `minutes/pipeline.py`, `minutes/prompts.py`, `minutes/checks.py`, `tests/test_audio_pipeline.py`
  - Depends on: T2, T3, T4

- [ ] **T6: "Who attended" in the pipeline** (S)
  - Acceptance:
    - `MeetingInfo.attendees` (comma or semicolon list) is added.
    - Attendance in the minutes comes from that list. Without it, attendance is `[to be confirmed]` plus names clearly said as present.
    - Close misspellings of listed names are corrected throughout. It works for typed transcripts and recordings.
  - Verify: unit tests for misspelling correction, the empty list, and a typed transcript.
  - Files: `minutes/pipeline.py`, `minutes/names.py`, `minutes/writer.py`, `tests/test_attendees.py`
  - Depends on: none

### Checkpoint 2: show Anthony
- [ ] 20-minute made-up recording with turbo: baseline score within 10 points of the typed version
- [ ] No invented names; all six in-camera combinations correct from audio
- [ ] All tests pass

## Phase 3: The app

- [ ] **T7: Main window accepts recordings** (M)
  - Acceptance:
    - The label reads "Transcript or recording". Browse and drag-and-drop take audio, including several files.
    - "3 recordings, 2 h 05 min" is shown, with an "Order..." dialog.
    - Two-stage time estimate. Plain messages for unreadable formats and for mixed or several transcripts.
    - "Who attended (optional)" is added to Meeting details and is not remembered.
  - Verify: an xvfb-driven test picks and drops files and checks the labels. Screenshots.
  - Files: `minutes_app.py`, `minutes/eta.py`, `tests/test_app_audio.py`
  - Depends on: T5, T6

- [ ] **T8: First-use speech model download, Setup and About** (S)
  - Acceptance:
    - Picking a recording without the model shows the spec's prompt (Download now / Cancel) and downloads with progress and keep-awake.
    - Setup shows the speech model's status, with "▸ Advanced" to load it from a file.
    - About lists the speech model's size and location.
  - Verify: an xvfb test with a fake download server, plus screenshots.
  - Files: `minutes_app.py`, `setup_wizard.py`, `tests/test_app_audio.py`
  - Depends on: T4, T7

- [ ] **T9: Two-stage run, cancel, in-camera transcript dialog** (M)
  - Acceptance:
    - The progress reads "step 1 of 2: turning the recording into text", then shows the minutes steps.
    - Cancel works in both stages.
    - If in-camera content is found, the dialog offers Save full transcript (default) / Save without the in-camera part / Don't save, and each choice produces the right file or none.
    - The done message lists the transcript with an Open button.
  - Verify: xvfb test with the tiny model. "Without in-camera" is checked to contain none of that part's words.
  - Files: `minutes_app.py`, `minutes/incamera.py` (strip helper), `tests/test_app_audio.py`, `tests/test_incamera.py`
  - Depends on: T7, T8

### Checkpoint 3: show Anthony
- [ ] Screenshots of each new screen
- [ ] Windows test build for Anthony's PC (with a short made-up recording to try)

## Phase 4: Ship

- [ ] **T10: Packaging and packaged self-test** (M)
  - Acceptance:
    - `build_app.py` and `make_msix.py` include whisper-cli, its DLLs, mfdecode and the VAD model.
    - The packaged self-test turns the 30 s clip into text with the tiny model, before and after the MSIX install.
    - Package growth is no more than 30 MB.
    - The licences (whisper.cpp MIT, Silero MIT) are in `THIRD_PARTY_LICENSES.md`.
    - Logs and the support report never contain transcript text, and tests check this.
  - Verify: the CI Windows build passes. The package size is shown in the log.
  - Files: `tools/build_app.py`, `tools/make_msix.py`, `minutes/selftest.py`, `THIRD_PARTY_LICENSES.md`, `.github/workflows/windows.yml`
  - Depends on: T9

- [ ] **T11: Privacy wording in every document** (S)
  - Acceptance:
    - README, site (index and privacy policy), `docs/store-listing.md`, the About box and the quick-start guide say recordings are turned into text on the computer, and that the audio is never uploaded.
    - The privacy policy names the speech model download.
  - Verify: read-through, plus the website workflow passes.
  - Files: `README.md`, `site/index.html`, `site/privacy.html`, `docs/store-listing.md`, `minutes_app.py`
  - Depends on: T10

- [ ] **T12: Hardware check, model choice, release** (S)
  - Acceptance:
    - Anthony times 1 h of the made-up audio on his PC and on the Iris Xe laptop. The results go in `docs/hardware-results.md`.
    - If the Iris Xe takes more than ~1.5 h, switch to medium.en and re-measure.
    - The version is bumped to 1.1.
    - The spec is folded into MVP_SPEC.md, and the delta is marked implemented.
  - Verify: the timings are recorded, and the Store package is built from the final commit.
  - Files: `docs/hardware-results.md`, `minutes/__init__.py`, `docs/MVP_SPEC.md`, `docs/SPEC-audio-input.md`
  - Depends on: T10, T11

### Checkpoint 4: release
- [ ] Every success criterion in the spec checked off
- [ ] Anthony uploads the new package to Partner Center
