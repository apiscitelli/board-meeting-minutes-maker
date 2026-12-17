# Tasks: Minutes from an audio recording (v1.1)

Plan: [plan.md](plan.md) · Spec: [../docs/SPEC-audio-input.md](../docs/SPEC-audio-input.md)
Revised 17 Dec 2026 after a verified four-way review (see the plan's "Decisions added on 17 Dec 2026").

**Standing checks for every slice:**
- `python3 -m pytest -q` passes, and `python3 -m pyflakes` is clean on the files touched.
- The Windows build on main stays green.
- The audio switch is off in the Store package.
- Each slice is committed on its own.
- Only made-up meetings and recordings are used. Real recordings never go in the repo.

## Phase Q (done): Minutes quality

Plan: [plan-minutes-quality.md](plan-minutes-quality.md).

- [x] ~~Q1: "Received" vs "approved"~~ skipped (Anthony, 17 Dec 2026)
- [x] Q2: Flag agreements made without a formal motion
- [x] Q3: Conflict of interest declarations
- [x] Q4: Keep the motion wording exact
- [x] Q5: Flag sensitive matters discussed in open session
- [x] Real-AI baseline held (`docs/baseline-results/q2-q5/report.md`); green Windows build 75; Anthony tested
- [ ] Store update 1.0.75.0 submitted 17 Dec 2026, waiting for certification. Tick when Microsoft certifies it. **Start Phase 0 only after that.**

## Phase 0: Release safety

- [ ] **T0: Audio feature switch** (S)
  - Acceptance:
    - `minutes/features.py` has `AUDIO = False`; `MEETING_MINUTES_AUDIO=1` turns it on.
    - The packaged self-test report prints `audio: off` or `audio: on`.
    - `docs/release.md` says builds from main are safe to upload as 1.0.x while the switch is off.
  - Verify: a test that with the switch off the main window, file picker types and Setup match 1.0.x. The CI log shows `audio: off`.
  - Files: `minutes/features.py`, `minutes/selftest.py`, `tests/test_features.py`, `docs/release.md`

## Phase 1: Risky foundations

- [ ] **T1: Made-up test recordings** (S)
  - Acceptance:
    - `tools/make_test_audio.py` uses Piper voices (one per speaker) to read made-up meeting scripts, with pauses and an in-camera part.
    - **Committed** in `tests/fixtures/audio/`:
      - ~30 s clips as .wav, .mp3 and .m4a;
      - a two-part .mp3 pair;
      - a near-silent clip;
      - a short non-English clip;
      - a clip where the recorder stops for the in-camera part (one file, and as two files split there).
    - **Built by the script, not committed:**
      - a 10-minute speed clip;
      - the 20-minute meeting, with its typed transcript and `key.json` under the same name;
      - a 60-minute meeting for Anthony's timing;
      - `--room` copies (echo, noise, lower level) made with ffmpeg on the developer machine.
  - Verify: the clips play. The committed total is under 2 MB. The script runs again from scratch.
    - The 20-minute meeting's typed transcript and key (small text) **are** committed as `tests/fixtures/synthetic/audio_meeting.*`, for the like-for-like score. Generated audio goes in a git-ignored folder (`tests/fixtures/audio/generated/`), never in `tests/fixtures/synthetic/`.
  - Files: `tools/make_test_audio.py`, `tests/fixtures/audio/*`, `tests/fixtures/synthetic/audio_meeting.*`, `.gitignore`
  - Depends on: T0

- [ ] **T2: Windows decoder helper (mfdecode)** (M)
  - First slice:
    - A workflow step runs `Install-WindowsFeature Server-Media-Foundation`, prints whether a restart is needed, and checks that `mfplat.dll` loads.
    - If it fails, use plan B (see the plan).
  - Acceptance:
    - `mfdecode --info` prints duration and date per file.
    - `mfdecode a b -o out.wav` writes 16 kHz mono 16-bit WAV, joined in order.
    - An unreadable file, or a missing Media Foundation (Windows "N" editions), gives its own exit code.
    - `minutes/audio.py`:
      - `duration()`, `decode()`, cancellable;
      - the WAV goes in the data folder and is deleted in a `finally`;
      - leftovers are removed at startup;
      - a free-space check runs before decoding.
  - Verify: a CI step builds it with MSVC and decodes every fixture, with durations within 0.5 s. Unit tests use a fake helper on Linux.
  - Files: `tools/mfdecode/mfdecode.cpp`, `tools/mfdecode/build.bat`, `minutes/audio.py`, `tests/test_audio.py`, `.github/workflows/windows.yml`
  - Depends on: T1

- [ ] **T3: Speech engine wrapper, processor build** (M)
  - Acceptance:
    - **Fetching:** `tools/fetch_engine.py` fetches a pinned whisper.cpp **b-release** (`whisper-bin-x64` or `whisper-blas-bin-x64`, whichever times faster) into `engine/whisper/cpu`, with its own SHA-256 and `keep()` rule. It also fetches the pinned Silero VAD model and the tiny test model.
    - **Linux:** `tools/build_whisper_linux.sh` builds the same tag. `tests/fake_engine/fake_whisper.py` gives progress, JSON and a hang mode.
    - **Running:** `minutes/speech.py` runs whisper-cli with:
      - `-t <physical cores>`, `-l en`, `--vad -vm`;
      - `--prompt` plus `--carry-initial-prompt`, capped at ~150 tokens;
      - `-oj -of <data folder>/speech/<run>` and `--print-progress`;
      - stdout sent to DEVNULL, with only progress and error lines kept from stderr.
    - **Output:**
      - one segment per line for the minutes step, plus a separate saved-transcript form with `[h:mm:ss]` markers every ~3 minutes;
      - repeated-line loops removed;
      - the JSON deleted after reading.
    - **Process:** the job-object/kill code is moved into a shared helper. Cancel ends the process within 5 s.
    - **Speed:** it reports a speech speed (seconds per audio minute) for the time estimate.
  - Verify:
    - On Linux, the tiny model transcribes the 30 s clip and contains the motion's words.
    - A name said late in the clip is spelled from the hint.
    - Cancel test.
    - A sentinel test: text whisper prints never reaches any log or the support report.
    - On CI Windows, the same check runs with the downloaded build, and llama-server still starts after both fetches.
  - Files: `tools/fetch_engine.py`, `tools/build_whisper_linux.sh`, `minutes/speech.py`, `minutes/engine.py`, `tests/test_speech.py`, `tests/fake_engine/fake_whisper.py`
  - Depends on: T1

- [ ] **T3b: Vulkan (graphics-card) build of whisper.cpp on CI** (M)
  - Acceptance:
    - A CI job installs the Vulkan SDK and builds whisper-cli with Vulkan from the same pinned tag into `engine/whisper/vulkan`.
    - `speech.py` tries Vulkan first, then the processor. The choice is remembered in a new `speech_backend` entry in `SAVED_FIELDS` (`minutes_app.py`), the same way `engine_backend` is.
  - Verify: the build runs on every push (cached). The runner has no graphics card, so it is tested to fall back to the processor there. The Vulkan run itself is checked by Anthony's speed kit.
  - Files: `.github/workflows/windows.yml`, `tools/fetch_engine.py`, `minutes/speech.py`, `minutes_app.py`, `tests/test_speech.py`
  - Depends on: T3

- [ ] **T3c: Speed kit for Anthony** (S)
  - Acceptance:
    - CI uploads a small zip with whisper-cli (cpu and vulkan), the 10-minute made-up clip and `time-speech.bat`.
    - The .bat downloads turbo (and medium.en / small.en for comparison) from Hugging Face, checks the SHA-256 and prints "minutes per hour of audio" for each model and engine.
    - It needs only a double-click and runs unattended.
    - The thread count and build are printed with every result.
  - Verify: it runs on the CI runner (processor only). The results go in `docs/hardware-results.md`.
  - Files: `tools/speed_kit/time-speech.bat`, `.github/workflows/windows.yml`, `docs/hardware-results.md`
  - Depends on: T3, T3b

- [ ] **T3d: Packaging core** (S)
  - Acceptance:
    - `build_app.py` and `make_msix.py` copy `engine/whisper/`, the VAD model and `mfdecode.exe`, with the switch still off. (mfdecode is packaged here, not in T10, because the app tasks and the Checkpoint 3 preview need it.)
    - The packaged self-test transcribes the 30 s clip with the tiny model, before and after the MSIX install.
    - The package size is shown in the log.
    - The whisper.cpp and Silero licences are added to `THIRD_PARTY_LICENSES.md`.
  - Verify: the CI Windows build passes. If the size grows more than ~30 MB (spec criterion 10), ask Anthony: accept the larger package (and reword the criterion), or slim or drop the Vulkan build.
  - Files: `tools/build_app.py`, `tools/make_msix.py`, `minutes/selftest.py`, `THIRD_PARTY_LICENSES.md`
  - Depends on: T2, T3, T3b

### Checkpoint 1: show Anthony
- [ ] Anthony runs the speed kit on his PC and on the Iris Xe laptop. The results go in `docs/hardware-results.md`, with a plain pass/fail line.
- [ ] If the laptop needs more than ~1.5 h per hour of audio with turbo, ask him one question about the fallback model, with the numbers.
- [ ] Media Foundation on CI: works, or plan B (ask before rewording success criterion 8).
- [ ] The packaged self-test with whisper passes.

## Phase 2: End to end from the command line

- [ ] **T4: Speech model download** (S)
  - Acceptance:
    - A `WHISPER_TURBO` ModelInfo (or the model chosen at Checkpoint 1): URL, size, SHA-256.
    - The existing per-model download, resume and load-from-file are reused.
    - A free-space check (~0.7 GB) runs before downloading.
    - A licence row (MIT, downloaded, not shipped) is added.
  - Verify: unit tests (resume, bad checksum) parametrised over both models. A real download here matches the SHA-256.
  - Files: `minutes/model_files.py`, `tests/test_engine.py` (or a new `tests/test_model_files.py`), `THIRD_PARTY_LICENSES.md`
  - Depends on: Checkpoint 1

- [ ] **T6: "Who attended" in the pipeline** (S)
  - Acceptance:
    - `Settings.attendees` is added; it is not in `SAVED_FIELDS`.
    - The typed list sets Present. Regrets and guests come from the transcript. A listed person heard sending regrets moves to Regrets.
    - For typed transcripts, speakers not on the list stay and are marked `[to be confirmed]`.
    - Close misspellings of listed names are corrected throughout, reusing `names.canonical` / `match_known`.
    - The typed list **skips** the `checks.check_attendance` filter: that filter drops anyone who never spoke, which would remove listed attendees. `check_attendance` stays for model-extracted names when no list was typed.
    - The command line gets `--attendees "A, B; C"`, and `tools/baseline.py` reads `<name>.attendees.txt` if present, so the rules can be tested end to end before the app field exists.
  - Verify: unit tests for each rule, the empty list and a typed transcript. A real-AI baseline run on the typed meetings shows no drop.
  - Files: `minutes/pipeline.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/__main__.py`, `tools/baseline.py`, `tests/test_attendees.py`
  - Depends on: T0

- [ ] **T5a: The `[name?]` rule for unlabelled transcripts** (S)
  - Acceptance:
    - A prompt rule.
    - `keep_name` / `keep_motion_name` keep returning blanks, because a blank is what triggers the `lines.find_mover` / `find_seconder` fallback that recovers names actually heard. **After** all the fill-in steps in `checks.verify`, any mover, seconder or owner still blank becomes `[name?]`.
    - A name must appear in the transcript (spelling variants allowed). The Who attended list only corrects the spelling of a name that was said; it never makes an unsaid name stand.
    - It is off unless the audio switch is on.
  - Verify: unit test with an invented mover. A baseline run on the typed meetings shows no change for labelled transcripts.
  - Files: `minutes/prompts.py`, `minutes/checks.py`, `minutes/writer.py`, `tests/test_name_rule.py`
  - Depends on: T6

- [ ] **T5b: Recording → minutes from the command line** (M)
  - Acceptance:
    - `python -m minutes <recording...>` takes one or more files (`nargs='+'`), with a plain error for a mix of audio and transcript files or for several transcripts. .wav/.mp3 go straight to whisper; .m4a and several files go through mfdecode.
    - Time markers are kept out of the minutes step.
    - The recording's length comes from the WAV header or whisper's segment end times when mfdecode isn't used (Linux, .wav/.mp3).
    - After step 1:
      - fewer than ~20 words per audio minute stops with a plain message and keeps the transcript;
      - a mostly non-English recording gives a warning the user can continue past.
    - The minutes engine is never running while whisper runs.
  - Verify:
    - The 30 s clip with the tiny model gives minutes on Linux.
    - With markers present and no time spoken, the in-camera, call-to-order and adjournment times are `[time to be confirmed]`, never a marker value.
    - The silence and non-English clips give their messages.
  - Files: `minutes/__main__.py`, `minutes/pipeline.py`, `tests/test_audio_pipeline.py`
  - Depends on: T3, T4, T5a (T2 for .m4a and several files)

- [ ] **T5c: Save the transcript** (S)
  - Acceptance:
    - The transcript is saved as `Transcript - <minutes name>.txt` beside the minutes, named after the minutes so it also works for several recordings.
    - It never overwrites; it adds " (2)". The " (n)" naming in `minutes_app.py` moves into a shared helper in `writer.py`, used by the app and the command line; the command line stops overwriting the minutes too.
  - Verify: unit tests for naming and no overwrite, in the app and on the command line.
  - Files: `minutes/__main__.py`, `minutes/writer.py`, `minutes_app.py`, `tests/test_audio_pipeline.py`
  - Depends on: T5b

- [ ] **T5d: Keep and reuse a partial transcript** (S)
  - Acceptance:
    - After Cancel or a failure after step 1, the transcript is kept in the data folder and reused by a re-run.
    - It is deleted after a successful run, when a different recording is picked, or after 7 days.
    - It is never in the support report.
  - Verify: unit tests for each case.
  - Files: `minutes/audio.py` or `minutes/speech.py`, `minutes/applog.py`, `tests/test_audio_pipeline.py`
  - Depends on: T5b

- [ ] **T5e: The baseline tool scores recordings** (S)
  - Acceptance:
    - `tools/baseline.py` accepts audio files (and numbered parts) next to a `<name>.key.json`.
    - It times speech and minutes separately.
    - It scores against the same key as the typed version and shows the two scores side by side.
  - Verify: `tests/test_baseline.py`. A run on the 20-minute meeting (clean and room).
  - Files: `tools/baseline.py`, `tests/test_baseline.py`
  - Depends on: T5b

### Checkpoint 2: show Anthony
- [ ] The minutes .docx and transcript .txt from the 20-minute made-up recording (clean and room), next to the typed version's minutes, with a three-line score table.
- [ ] The clean recording scores within 10 points of the typed version (spec criterion 1).
- [ ] No invented names. All six in-camera combinations are correct from audio, including the recorder stopped during the in-camera part.

## Phase 3: The app (behind the switch)

- [ ] **T7a: Pick one recording** (S)
  - Acceptance:
    - With the switch on, the label reads "Transcript or recording".
    - Browse and drag and drop take one audio file, and its length is shown.
    - For recordings, file_check's transcript rules and the swap offer are skipped; the agenda checks still run.
  - Verify: an xvfb test, and the switch-off test unchanged. Screenshot.
  - Files: `minutes_app.py`, `minutes/file_check.py`, `tests/test_app_audio.py`
  - Depends on: T5b

- [ ] **T7b: Messages and a recording with an agenda** (S)
  - Acceptance:
    - A plain message for unreadable formats ("share or export it as .mp3"), and how to install the Media Feature Pack on "N" editions.
    - A document dropped together with recordings goes to Agenda.
    - The mixing message is only for a transcript plus audio, or two or more documents.
  - Verify: an xvfb test for audio plus agenda.
  - Files: `minutes_app.py`, `tests/test_app_audio.py`
  - Depends on: T7a

- [ ] **T7c: "Who attended" field** (S)
  - Acceptance:
    - The field is in Meeting details with the helper text from the plan.
    - It is not remembered between meetings and is hidden with the switch off.
  - Verify: an xvfb test.
  - Files: `minutes_app.py`, `tests/test_app_audio.py`
  - Depends on: T6, T7a

- [ ] **T7d: Several recordings and Order...** (S)
  - Acceptance:
    - Several files are treated as one meeting, sorted number-aware (2 before 10).
    - They are shown as "3 recordings, 2 h 05 min".
    - The Order... dialog shows each file's date and length.
  - Verify: unit tests for the sort ("New Recording 2/10", "Voice 9/10"), and an xvfb test.
  - Files: `minutes_app.py`, `tests/test_app_audio.py`
  - Depends on: T2, T7a

- [ ] **T8: First-use speech model download, Setup and About** (S)
  - Acceptance:
    - Picking a recording without the model shows the spec's prompt (Download now / Cancel) and downloads with progress, keep-awake and a free-space check.
    - Setup shows the speech model, with "▸ Advanced" to load it from a file.
    - About lists its size and location.
    - Uninstall removes it.
  - Verify: an xvfb test with a fake download server, plus screenshots.
  - Files: `minutes_app.py`, `setup_wizard.py`, `tests/test_app_audio.py`
  - Depends on: T4, T7a

- [ ] **T8b: Speech time estimate** (S)
  - Acceptance:
    - The two-stage estimate is shown as soon as a recording is picked, from the saved speech speed (the speed-kit default until the first run).
    - Stage-2 words are estimated as duration × ~130 per minute until the transcript exists.
    - The speech time is taken out of the minutes speed.
  - Verify: `tests/test_eta.py`. On Anthony's two computers, the estimate is within ±30%.
  - Files: `minutes/eta.py`, `minutes_app.py`, `tests/test_eta.py`
  - Depends on: T3, T7a

- [ ] **T9a: Two-stage run and Cancel** (M)
  - Acceptance:
    - Progress reads "Turning the recording into text (step 1 of 2)", then the minutes steps.
    - The minutes engine is stopped before step 1 and started for step 2.
    - Cancel works in both stages (whisper gone within 5 s).
    - The speech stage runs inside keep-awake.
  - Verify: an xvfb test with the tiny model or the fake whisper.
  - Files: `minutes_app.py`, `tests/test_app_audio.py`
  - Depends on: T8, T8b

- [ ] **T9b: Saved transcript, in-camera dialog, done message** (M)
  - Acceptance:
    - The transcript is saved.
    - If in-camera content was found, the dialog offers:
      - Save full transcript (default), with wording that says it holds the closed discussion word for word and shouldn't go out with the open minutes;
      - Save without the in-camera part, reusing `incamera.split`. `generate_minutes` returns the sessions it found (today `detection` is a local variable). Their line ranges refer to the marker-free, one-segment-per-line text, so that text is split first and the markers are added afterwards; a test checks the split lines up;
      - Don't save.
    - The done message lists the transcript with an Open button, shows "Turning the recording into text took N min", and its checking note explains `[name?]`.
  - Verify: an xvfb test of each dialog choice. "Without the in-camera part" contains none of that part's words.
  - Files: `minutes_app.py`, `minutes/pipeline.py`, `tests/test_app_audio.py`, `tests/test_in_camera.py`
  - Depends on: T9a, T5c

### Checkpoint 3: show Anthony
- [ ] Screenshots of each new screen.
- [ ] An "audio preview" test install (the switch turned on at build time, a separate CI download; the Store package keeps the switch off) for Anthony's PC, with a short made-up recording. If plan B was used, .m4a/.mp3 decoding is checked here too.

## Phase 4: Ship

- [ ] **T10: Final packaging** (S)
  - Acceptance:
    - The final package checks (mfdecode, whisper and the VAD model were added in T3d).
    - The CI uninstall check also confirms the speech model and any WAV are gone.
    - Logs and the support report never contain transcript text, checked on the packaged build too.
    - A 3-hour file is tested once on CI.
  - Verify: the CI Windows build passes. The package size is in the log.
  - Files: `tools/build_app.py`, `tools/make_msix.py`, `minutes/selftest.py`, `.github/workflows/windows.yml`
  - Depends on: T9b

- [ ] **T11: Privacy wording and Store texts** (S)
  - Acceptance:
    - **Privacy wording:** README, `site/index.html`, `site/privacy.html`, the About box and the done-message checking note say recordings are turned into text on the computer and the audio is never uploaded. The privacy policy names the speech model download.
    - **Store texts** in `docs/store-listing.md`:
      - the short description, features and search terms ("audio recording");
      - disk space and internet use;
      - a 1.1 "What's new";
      - the runFullTrust text naming the speech engine and decoder helpers (kept to ~220 characters);
      - certification notes with a made-up sample .mp3 in `examples/`;
      - a "pick a recording" screenshot in `tools/store_screenshots.py`.
    - Anthony approves the final wording.
  - Verify: read-through, and the website workflow passes.
  - Files: `README.md`, `site/index.html`, `site/privacy.html`, `docs/store-listing.md`, `examples/`, `tools/store_screenshots.py`, `minutes_app.py`
  - Depends on: T10

- [ ] **T12: Confirm timing, switch on, release** (S)
  - Acceptance:
    - Anthony runs the 60-minute made-up recording once on each computer with the preview build and reads the "took N min" line. It is recorded with peak memory (two runs in one session on the Iris Xe) in `docs/hardware-results.md`.
    - The audio switch is turned on and the version bumped to 1.1.
    - The spec is folded into MVP_SPEC.md, and the delta is marked implemented.
  - Verify: the timings are recorded, and the Store package is built from the final commit with `audio: on`.
  - Files: `docs/hardware-results.md`, `minutes/features.py`, `minutes/__init__.py`, `docs/MVP_SPEC.md`, `docs/SPEC-audio-input.md`
  - Depends on: T10, T11

### Checkpoint 4: release
- [ ] Every success criterion in the spec checked off
- [ ] Anthony uploads the new package to Partner Center
