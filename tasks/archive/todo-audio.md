> **Replaced on 21 Dec 2026** by the Vibe plan ([docs/SPEC-vibe-transcripts.md](../../docs/SPEC-vibe-transcripts.md)). Nothing here was built. Kept for reference.

# Tasks: Minutes from an audio recording (v1.1)

Plan: [plan-audio.md](plan-audio.md) · Spec: [../docs/SPEC-audio-input.md](../../docs/archive/SPEC-audio-input.md)
Revised 17 Dec 2026 after a verified four-way review (see the plan's "Decisions added on 17 Dec 2026"), and again on 20 Dec 2026 after a final review that checked the plan against the code.

**Standing checks for every slice:**
- `python3 -m pytest -q` passes, and `python3 -m pyflakes` is clean on the files touched.
- Window tests run with `xvfb-run -a python3.12 -m pytest` (python3 here has no tkinter, so plain `pytest` **skips** them; a skipped test doesn't count as passed).
- The Windows build on main stays green.
- The audio switch is off in the Store package.
- Each slice is committed on its own.
- Only made-up meetings and recordings are used. Real recordings never go in the repo.

## Phase Q (done): Minutes quality

Plan: [plan-minutes-quality.md](../plan-minutes-quality.md).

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
    - `minutes/features.py` has `AUDIO = False`. It is turned on in two ways only:
      - `MEETING_MINUTES_AUDIO=1` when running **from source** (developers, tests, the command line). A frozen (packaged) build ignores it, so nobody can switch on half-built audio in a Store copy.
      - `tools/build_app.py --audio-preview` writes `AUDIO_PREVIEW = True` into the generated, git-ignored `minutes/_build.py`, which `features.py` reads. Used only for the Checkpoint 3 preview (T7e).
    - The switch hides the audio parts of the window and Setup and turns off the `[name?]` rule. The command line, `tools/baseline.py` and the self-test's whisper check accept audio either way; Checkpoint 2 runs are made with the switch on.
    - The packaged self-test report prints `audio: off` or `audio: on`. CI fails if the Store package's self-test doesn't print `audio: off`.
    - `docs/release.md` says builds from main are safe to upload as 1.0.x while the switch is off.
  - Verify:
    - **Before changing any code**, save the 1.0.x screen texts from commit 41643e2 to `tests/fixtures/ui_1_0.json`: the main window, Meeting details, More options, About and each Setup page, plus the file picker and drag-and-drop file types, `CHECKING_NOTE`, the "Minutes ready" message, the model-download dialog and the plain-language error messages. The test compares against this file with the switch off, so no audio wording can reach 1.0.x users by mistake.
    - The CI log shows `audio: off`.
  - Files: `minutes/features.py`, `minutes/selftest.py`, `tools/build_app.py`, `tests/test_features.py`, `tests/fixtures/ui_1_0.json`, `docs/release.md`, `.github/workflows/windows.yml`

## Phase 1: Risky foundations

- [ ] **T1: Made-up test recordings** (S)
  - Acceptance:
    - `tools/make_test_audio.py` uses Piper voices (one per speaker) to read made-up meeting scripts, with pauses and an in-camera part.
    - **Voices: only ones whose licence allows publishing and shipping the clips:** `en_GB-vctk` (CC BY 4.0, fine-tuned from hifi_tts_92; 109 speakers, one speaker ID per person), `en_US-joe` (CC0), `en_US-kristin` (public domain), and for the non-English clip `de_DE-thorsten` medium (CC0, fine-tuned from rdh). **Never** lessac, ryan, hfc_*, alan, **libritts_r** (fine-tuned from lessac) or any other non-commercial or all-rights-reserved voice. Check each model card's "Training: fine-tuned from" line as well as its dataset licence. Pin each voice file (Hugging Face revision plus SHA-256). List voices, licences and attribution in `tests/fixtures/audio/README.txt`, and in `THIRD_PARTY_LICENSES.md` for anything that ships (the `examples/` sample in T11). piper-tts itself is GPL and only a developer tool; it is never packaged.
    - **Committed** in `tests/fixtures/audio/`:
      - ~30 s clips as .wav, .mp3 and .m4a;
      - a ~90 s clip (mp3, about 0.35 MB) in which an unusual made-up name (e.g. "Siobhan Okafor") is **first said after 60 s**, for the spelling-hint check in T3;
      - a two-part .mp3 pair;
      - a near-silent clip;
      - a short non-English clip;
      - a clip where the recorder stops for the in-camera part (one file, and as two files split there).
    - **Built by the script, not committed** (into the git-ignored `tests/fixtures/audio/generated/`):
      - a 10-minute speed clip (`--speed-clip`: 16 kHz WAV from Piper alone, no ffmpeg, so **CI can build it** for the speed kit; joining copies of a committed clip with Python's `wave` module is fine too, since whisper's speed doesn't depend on the words);
      - the 20-minute meeting;
      - a 60-minute meeting for Anthony's timing (also WAV from Piper alone, so CI can build it for the T7e preview download);
      - `--room` copies (echo, noise, lower level) made with ffmpeg on the developer machine.
    - The 20-minute meeting's typed transcript and key (small text) **are** committed, in their **own folder** `tests/fixtures/audio_meeting/` (not `tests/fixtures/synthetic/`, so the typed baseline stays comparable with `docs/baseline-results/q2-q5/report.md`). The script copies both next to the generated audio, so the baseline tool finds the key beside the recording (T5e).
  - Verify: `ffprobe` reads every clip; durations and sample rates go in `tests/fixtures/audio/manifest.json`. The committed total is under 2 MB. The script runs again from scratch.
  - Files: `tools/make_test_audio.py`, `tests/fixtures/audio/*`, `tests/fixtures/audio_meeting/*`, `.gitignore`
  - Depends on: T0

- [ ] **T2: Windows decoder helper (mfdecode)** (M)
  - First slice:
    - A workflow step runs `Install-WindowsFeature Server-Media-Foundation`, prints whether a restart is needed, and checks that `mfplat.dll` loads.
    - If it fails, use plan B (see the plan).
  - Acceptance:
    - `mfdecode --info` prints duration and date per file. "Date" means the recording date from the file's metadata (e.g. Windows "Media created" or the MP4 creation time), falling back to the modified date, because a phone recording copied to a PC gets the copy date as its modified date.
    - `mfdecode a b -o out.wav` writes 16 kHz mono 16-bit WAV, joined in order.
    - An unreadable file, or a missing Media Foundation (Windows "N" editions), gives its own exit code.
    - `minutes/audio.py`:
      - `duration()`, `decode()`, cancellable;
      - the WAV goes in the data folder and is deleted in a `finally`;
      - leftovers are removed at startup;
      - a free-space check runs before decoding.
  - Verify: a CI step builds it with MSVC and decodes every fixture, with durations within 0.5 s of `manifest.json`. Unit tests use a fake helper on Linux.
  - Files: `tools/mfdecode/mfdecode.cpp`, `tools/mfdecode/build.bat`, `minutes/audio.py`, `tests/test_audio.py`, `.github/workflows/windows.yml`
  - Depends on: T1

- [ ] **T3: Speech engine wrapper, processor build** (M)
  - Acceptance:
    - **Fetching:** `tools/fetch_engine.py` fetches the pinned whisper.cpp **b-release** `whisper-bin-x64.zip` (e.g. b5907, SHA-256 of the zip) into `engine/whisper/cpu`. Its `keep()` takes only `whisper-cli.exe`, `whisper.dll` and `ggml*.dll` (not `llama.dll`, `parakeet*`, `SDL2.dll`, `whisper-server.exe` or the test programs); the zip has no licence file, so the licence comes from `LICENSE` at the pinned tag (T3d). Kept, this folder is about 12 MB. b-releases are now made only by hand, so keep the pin; don't wait for new ones. **Not the BLAS build:** it carries a 51 MB `libopenblas.dll` and would break the ~30 MB package limit on its own. The pinned Silero VAD model goes in `engine/whisper/vad/` and ships.
    - **Test models never ship:** anything under `engine/` is packaged (`build_app.py` copies the whole folder), so the tiny test model (`ggml-tiny-q5_1.bin`, multilingual, 32 MB) goes in `build/test-models/` (here) or `$RUNNER_TEMP` (CI), fetched with a new `fetch_engine.py --test-models` option.
    - **Linux:** `tools/build_whisper_linux.sh` builds the same tag into `build/whisper-linux/` (or unpacks the release's `whisper-bin-ubuntu-x64.tar.gz`) and prints the line to set `MEETING_MINUTES_WHISPER_DIR` (new, named like `MEETING_MINUTES_ENGINE_DIR`, which only finds llama-server). `speech.py` looks in `engine/whisper/<backend>/` or that folder. `tests/fake_engine/fake_whisper.py` gives progress, JSON and a hang mode.
    - **Running:** `minutes/speech.py` runs whisper-cli with:
      - `-t <physical cores>`, `-l en`, `--vad -vm`;
      - **language check:** `-l en` means whisper never detects the language, so before step 1 a short `whisper-cli -dl` run on one to three ~30 s excerpts reads the detected language (used in T5b for the other-language warning);
      - `--prompt` plus `--carry-initial-prompt`, capped at ~150 tokens;
      - `-oj -of <data folder>/speech/<run>` and `--print-progress`;
      - stdout sent to DEVNULL. From stderr only the progress number is kept (real format `whisper_print_progress_callback: progress =   5%`, every 5%; parse with `progress =\s*(\d+)%`, and `fake_whisper.py` prints exactly that). Error text is **never** stored: whisper's errors quote the full file path, which can hold the user's name or the meeting's subject, so failures are mapped to fixed codes. Input paths are never logged.
    - **Output:**
      - one segment per line for the minutes step, plus a separate saved-transcript form with `[h:mm:ss]` markers every ~3 minutes;
      - repeated-line loops removed;
      - the JSON deleted after reading.
    - **Process:** the job-object/kill code is moved into a shared helper. Cancel ends the process within 5 s.
    - **Speed:** it reports a speech speed (seconds per audio minute) for the time estimate.
  - Verify:
    - On Linux, the tiny model transcribes the 30 s clip and contains the motion's words.
    - The ~90 s clip: the name first said after 60 s is spelled from the hint **with** `--carry-initial-prompt`; as a control, check it without the flag too. (A 30 s clip is one window, where the hint always applies, so it would prove nothing.)
    - Cancel test.
    - A sentinel test: the sentinel goes in what fake_whisper prints, in the Who attended / Names hint **and** in the recording's file and folder name, and never reaches `app.log`, `engine.log` or the support report. The whisper command line is never logged (it holds the names).
    - On CI Windows, a step **after** "Download the pinned engine builds" runs the same check with the downloaded build (today's Tests step runs before the download), and llama-server still starts after both fetches.
  - Files: `tools/fetch_engine.py`, `tools/build_whisper_linux.sh`, `minutes/speech.py`, `minutes/engine.py`, `tests/test_speech.py`, `tests/fake_engine/fake_whisper.py`
  - Depends on: T1

- [ ] **T3b: Vulkan (graphics-card) build of whisper.cpp on CI** (M)
  - Acceptance:
    - A **separate** CI job (cached on tag plus SDK version, so the main job stays under its 60-minute limit) installs the Vulkan SDK from LunarG the way llama.cpp's workflow does, and builds whisper-cli with Vulkan from the same pinned tag into `engine/whisper/vulkan`.
    - It is configured like whisper.cpp's own Windows release job, plus Vulkan: `cmake -B build -A x64 -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON -DWHISPER_SDL2=OFF`. A default build tunes itself to GitHub's processor (possibly AVX-512) and can crash on laptops without it; the app would hide this by falling back, and the speed kit would wrongly report Vulkan as failing.
    - The folder has `ggml-vulkan.dll` and the `ggml-cpu-*.dll` variants (checked in CI).
    - `speech.py` tries Vulkan first, then the processor. The choice is remembered in a new `speech_backend` entry in `SAVED_FIELDS` (`minutes_app.py`), the same way `engine_backend` is.
  - Verify: the build runs on every push (cached). The runner has no graphics card, so it is tested to fall back to the processor there. The Vulkan run itself is checked by Anthony's speed kit.
  - Files: `.github/workflows/windows.yml`, `tools/fetch_engine.py`, `minutes/speech.py`, `minutes_app.py`, `tests/test_speech.py`
  - Depends on: T3

- [ ] **T3c: Speed kit for Anthony** (S)
  - Acceptance:
    - CI builds the 10-minute clip (`tools/make_test_audio.py --speed-clip`; `pip install piper-tts`, pinned voices, cached) and uploads a small zip as **`BoardMeetingMinutesMaker-Speed-kit`** with whisper-cli (cpu and vulkan), the clip and `time-speech.bat`.
    - The download is kept: `retention-days: 90`, and the "Delete older test downloads" step skips the Speed-kit and Audio-preview names (its "private repo storage" comment is updated: the repo has been public since 16 Dec).
    - The .bat downloads exact model files from the official whisper.cpp repo on Hugging Face (pinned revision, SHA-256 checked): `ggml-large-v3-turbo-q5_0.bin` (574,041,195 bytes), and for comparison `ggml-medium-q5_0.bin` (539 MB) and `ggml-small-q5_1.bin` (190 MB). These are the multilingual files: the language check (`-dl`) needs a multilingual model, so the `.en` files of the same size can't be used.
    - It prints "minutes per hour of audio" for each model and engine, with the thread count and build, and saves the results to a .txt (no meeting content) that Anthony pastes into the chat.
    - It needs only a double-click and runs unattended.
    - **Plain steps for Anthony** (in the chat and in `docs/hardware-results.md`): GitHub, Actions, the latest green "Windows build" run, Artifacts, download Speed-kit (signed in to GitHub), unzip, double-click `time-speech.bat`, then "More info" and "Run anyway" (the files aren't signed, so SmartScreen asks once). If Windows blocks it with no "Run anyway" (Smart App Control), he tells us and we find another way. Afterwards: plain steps to delete the unzipped folder and the downloaded models (about 1.3 GB).
  - Verify: it runs on the CI runner (processor only). The results go in `docs/hardware-results.md`.
  - Files: `tools/speed_kit/time-speech.bat`, `tools/make_test_audio.py`, `.github/workflows/windows.yml`, `docs/hardware-results.md`
  - Depends on: T3, T3b

- [ ] **T3d: Packaging core** (S)
  - Acceptance:
    - whisper-cli and its DLLs, the VAD model and `mfdecode.exe` all sit under `engine/` (`engine/whisper/{cpu,vulkan}/`, `engine/whisper/vad/`, `engine/mfdecode/`). `build_app.py` already copies the whole `engine/` folder and `make_msix.py` the whole program folder, so no new copy code is needed; anything outside `engine/` is not packaged. The switch stays off. (mfdecode is packaged here, not in T10, because the app tasks and the Checkpoint 3 preview need it.)
    - **Runtime DLLs:** the release zip's programs need the Visual C++ runtime (`MSVCP140`, `VCRUNTIME140`, `VCRUNTIME140_1`) and the OpenMP runtime `VCOMP140` (checked on 20 Dec with the b5907 zip), and a Windows PC without the redistributable doesn't have them. The same DLLs are copied from the runner's Visual Studio redist folder into each `engine/whisper/<backend>/` folder (Microsoft allows app-local copies). A CI step (`dumpbin /dependents`) fails if any imported DLL is neither in the folder nor part of Windows; the runner has the redistributable, so the self-test alone can't catch it. mfdecode is a single exe and is built with `/MT`. (llama-server has the same dependency today; T3d checks it too and reports what it finds, without changing 1.0.x.)
    - The packaged self-test transcribes the 30 s clip with the tiny model (from the test-models folder, not the package), before and after the MSIX install.
    - The size log lists each added folder, so any overrun is traced to the right part. Expect about 12 MB for the processor folder alone (20 Dec check), so the two backends together may pass ~30 MB.
    - The whisper.cpp and Silero licences are added to `THIRD_PARTY_LICENSES.md`, with the full texts as `licenses/whisper.cpp-MIT.txt` and `licenses/silero-vad-MIT.txt` (the file promises full texts in `licenses/`).
  - Verify: the CI Windows build passes. If the size grows more than ~30 MB (spec criterion 10), ask Anthony, showing which folder caused it: accept the larger package (and reword the criterion) or slim that part. The Vulkan build stays (his 17 Dec decision) unless he says otherwise.
  - Files: `tools/fetch_engine.py`, `tools/mfdecode/build.bat`, `minutes/selftest.py`, `.github/workflows/windows.yml`, `THIRD_PARTY_LICENSES.md`, `licenses/`
  - Depends on: T2, T3, T3b

### Checkpoint 1: show Anthony
- [ ] Anthony runs the speed kit on his PC and on the Iris Xe laptop. The results go in `docs/hardware-results.md`, with a plain pass/fail line.
- [ ] If the laptop needs more than ~1.5 h per hour of audio with turbo, ask him one question about the fallback model, with the numbers. (Only multilingual files are offered, so the other-language warning keeps working.)
- [ ] Media Foundation on CI: works, or plan B (ask before rewording success criterion 8).
- [ ] The packaged self-test with whisper passes.

## Phase 2: End to end from the command line

- [ ] **T4: Speech model download** (S)
  - Acceptance:
    - A `WHISPER_TURBO` ModelInfo for `ggml-large-v3-turbo-q5_0.bin` (or the file chosen at Checkpoint 1): URL at a pinned Hugging Face revision, size, SHA-256 (checked on download).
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
    - Close misspellings of listed names are corrected throughout, reusing `names.canonical` / `match_known` for two-word names. `match_known` matches a one-word name only when it is exact, so a **new one-word fuzzy match** is added against the typed list: similar spelling, same first letter, and only when exactly one listed person matches.
    - The typed list **skips** the `checks.check_attendance` filter. That filter keeps only people who spoke or are named in an attendance line ("present", "welcome", "joined" and similar) and drops the rest, which would remove listed attendees who never spoke. It stays for model-extracted names when no list was typed.
    - **No list typed, recording:** Present follows the spec (`[to be confirmed]`, plus names clearly said as present, with the list still marked to be confirmed). Today `writer.py` prints whatever `check_attendance` kept with no marker, so a recording's list would look complete.
    - The command line gets `--attendees "A, B; C"`, and `tools/baseline.py` reads `<name>.attendees.txt` if present, so the rules can be tested end to end before the app field exists. `find_meetings` skips `.attendees.` files (like `.agenda.` files) and attaches each to the meeting with the same name.
  - Verify: unit tests for each rule, the empty list and a typed transcript. Marie → Maria, Jon → John, and no change when two listed names are equally close. The no-list recording case, with made-up text. A real-AI baseline run on the typed meetings shows no drop.
  - Files: `minutes/pipeline.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/writer.py`, `minutes/__main__.py`, `tools/baseline.py`, `tests/test_attendees.py`, `tests/test_baseline.py`
  - Depends on: T0

- [ ] **T5a: The `[name?]` rule for unlabelled transcripts** (S)
  - Acceptance:
    - A prompt rule.
    - **Text from a recording is always treated as unlabelled.** Today any short phrase before a colon is read as a speaker: "Okay everyone, it's 7:30, I move..." gives the mover "Okay everyone, it's 7", and "The motion reads:" / "Next item:" become speakers in Present and the names note (checked on 20 Dec). For recordings, `checks.resolve_speaker_labels`, `names.tidy_speakers` and `pipeline.detect_speakers` are skipped, and `checks._Lines` gets a flag so no line is read as "Name: text". Typed transcripts keep today's behaviour.
    - `keep_name` / `keep_motion_name` keep returning blanks, because a blank is what triggers the fallback in `checks.verify` (the `checks._Lines` object `lines`: `find_mover`, then `find_seconder` only if a mover was found, and `speaker_of` for "I'll..." owners) that recovers names actually heard.
    - **A new check after `checks.verify`, for text from a recording only, against the transcript only (never the agenda)**, blanks any mover, seconder, action owner, chair or recorder whose **full** name was not said (a spelling variant of the full name counts). Today `verify` checks the transcript **plus the agenda**, and one matching word is enough. Anything still blank becomes `[name?]`. The Who attended list only corrects the spelling of a name that was said; it never makes an unsaid name stand.
    - It is off unless the audio switch is on, and it applies **only to text from a recording** (including a saved transcript loaded again, T5c). Typed transcripts, labelled or not, keep today's behaviour and `[to be confirmed]`.
  - Verify: unit tests with made-up text: an invented mover; "Okay everyone, it's 7:30, I move that we approve the budget" gives mover `[name?]`; "The motion reads: ..." and "Next item: ..." add nobody to Present or the names note; an owner named only in the agenda gives `[name?]`; "Maria Gonzalez" when only "Maria" was said gives `[name?]`. A baseline run on the typed meetings shows no change for labelled transcripts.
  - Files: `minutes/prompts.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/pipeline.py`, `minutes/writer.py`, `tests/test_name_rule.py`
  - Depends on: T6

- [ ] **T5b: Recording → minutes from the command line** (M)
  - Acceptance:
    - `python -m minutes <recording...>` takes one or more files (`nargs='+'`), with a plain error for a mix of audio and transcript files or for several transcripts. .wav/.mp3 go straight to whisper; .m4a and several files go through mfdecode.
    - Time markers are kept out of the minutes step.
    - The recording's length comes from the WAV header or whisper's segment end times when mfdecode isn't used (Linux, .wav/.mp3).
    - After step 1:
      - fewer than ~20 words per audio minute stops with a plain message and keeps the transcript (in T5d's data-folder file, never in the user's folders);
      - a mostly non-English recording is found with T3's `-dl` check (the language detected on the excerpts);
      - a mostly non-English recording gives a warning the user can continue past.
    - The minutes engine is never running while whisper runs.
  - Verify:
    - The 30 s clip with the tiny model gives minutes on Linux.
    - With markers present and no time spoken, the in-camera times are `[time to be confirmed]` and the call-to-order and adjournment times are `[to be confirmed]` (today's wording), never a marker value.
    - The silence and non-English clips give their messages.
  - Files: `minutes/__main__.py`, `minutes/pipeline.py`, `tests/test_audio_pipeline.py`
  - Depends on: T3, T4, T5a (T2 for .m4a and several files)

- [ ] **T5c: Save the transcript** (S)
  - Acceptance:
    - The transcript is saved as `Transcript - <minutes name>.txt` beside the minutes, named after the minutes so it also works for several recordings.
    - It never overwrites; it adds " (2)". The " (n)" naming in `minutes_app.py` moves into a shared helper in `writer.py`, used by the app and the command line; the command line stops overwriting the minutes too.
    - **Loading it again works:** `transcripts.normalize_transcript` drops `[h:mm:ss]` marker lines and leading markers for every transcript. Today a re-loaded saved transcript keeps them and `incamera` reads them as times (checked on 20 Dec: a marker became the in-camera start time). This also reaches 1.0.x users before the switch is on; it is an accepted fix (plan), and a test checks typed transcripts without markers are unchanged.
    - The saved file starts with a fixed first line ("Transcript made from a recording by Board Meeting Minutes Maker"). When a file with that line is loaded, it is treated as text from a recording (unlabelled, `[name?]` rule), so the invented-name problem doesn't come back. The line is dropped before the minutes step.
  - Verify: unit tests for naming and no overwrite, in the app and on the command line; the app's minutes and in-camera file names are unchanged by the shared helper. A re-loaded saved transcript with "Okay everyone, it's 7:30, I move..." gives mover `[name?]`. A saved transcript with markers and no spoken times, loaded as a typed transcript, gives no marker value as an in-camera, call-to-order or adjournment time (test in `tests/test_in_camera.py`).
  - Files: `minutes/__main__.py`, `minutes/writer.py`, `minutes/transcripts.py`, `minutes_app.py`, `tests/test_audio_pipeline.py`, `tests/test_in_camera.py`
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
    - `tools/baseline.py` accepts audio files (and numbered parts) next to a `<name>.key.json`; it is run on `tests/fixtures/audio/generated/`, where T1's script puts the key and typed transcript beside the recordings.
    - It times speech and minutes separately.
    - It scores against the same key as the typed version and shows the two scores side by side.
  - Verify: `tests/test_baseline.py`. A run on the 20-minute meeting (clean and room). Record a fresh typed baseline before T5a, so later "no drop" runs compare like with like.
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
    - It is not remembered between meetings and is hidden with the switch off. Leaving it out of `SAVED_FIELDS` is not enough, because the app stays open between meetings: the field is added to `_clear_meeting_fields`, which empties the meeting's fields after minutes are saved.
  - Verify: an xvfb test: after minutes are saved the field is empty, and after a restart it is empty.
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
    - Setup shows the speech model as **optional** ("only needed for recordings"). It never disables Next and never downloads by itself, so transcript-only users are never pushed into it. Its "▸ Advanced" (load from a file) is there whether or not the AI model is installed.
    - The wording that says the AI model download is "the only time the app goes online" is changed, behind the switch, wherever the app shows it: `setup_wizard.py` (Welcome and AI model pages), the download dialog in `minutes_app.py` and the About box. Suggested: "The app goes online only to download its AI models (the speech model only if you use a recording)." Anthony approves the wording in T11.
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
      - Save without the in-camera part, reusing `incamera.split`. If any session's boundaries are unclear (the MVP's "[to be confirmed: an in-camera session may have occurred here]" case, or an in-camera agenda item with no matching words), this choice is greyed out with a one-line reason, because the cut can't be trusted. `generate_minutes` returns the sessions it found (today `detection` is a local variable). Their line ranges refer to the marker-free, one-segment-per-line text, so that text is split first and the markers are added afterwards; a test checks the split lines up;
      - Don't save.
    - The done message lists the transcript with an Open button, shows "Turning the recording into text took N min", and its checking note explains `[name?]`. These sentences appear only with the switch on (T0's `ui_1_0.json` test).
  - Verify: an xvfb test of each dialog choice. "Without the in-camera part" contains none of that part's words.
  - Files: `minutes_app.py`, `minutes/pipeline.py`, `tests/test_app_audio.py`, `tests/test_in_camera.py`
  - Depends on: T9a, T5c

- [ ] **T7e: Audio preview download** (S)
  - Acceptance:
    - CI builds a second program folder with `tools/build_app.py --audio-preview` (T0) and uploads it as **`BoardMeetingMinutesMaker-Audio-preview`** (`retention-days: 90`, skipped by the cleanup step), with the 60-minute made-up recording (built on CI as in T1) and a short one.
    - It is the **program-folder zip, not the MSIX**: nothing is installed, so Anthony's Store copy is untouched (the test MSIX has the same identity and would replace it). It keeps its own data folder, so Setup's "load the model from a file" is used for the AI model: give Anthony click-by-click steps (find the model with the Store copy's About → "Open logs and models folder"). The preview logs its own peak memory after each run, so Anthony only reads a line. Afterwards: plain steps to delete the preview folder and its data folder (about 3 GB).
    - The Store package is still built without the flag, and CI checks its self-test prints `audio: off`.
  - Verify: the preview's self-test prints `audio: on`; the Store package's prints `audio: off`.
  - Files: `tools/build_app.py`, `.github/workflows/windows.yml`
  - Depends on: T9b

### Checkpoint 3: show Anthony
- [ ] Screenshots of each new screen.
- [ ] The T7e audio preview on Anthony's PC, with a short made-up recording, and plain download steps as for the speed kit. Tell him first that it runs from a folder and leaves his Store copy alone. If plan B was used, .m4a/.mp3 decoding is checked here too.

## Phase 4: Ship

- [ ] **T10: Final packaging** (S)
  - Acceptance:
    - The final package checks (mfdecode, whisper and the VAD model were added in T3d).
    - The CI uninstall check also confirms the speech model and any WAV are gone.
    - Logs and the support report never contain transcript text, checked on the packaged build too.
    - A 3-hour file is tested once on CI.
  - Verify: the CI Windows build passes. The package size is in the log.
  - Files: `tools/build_app.py`, `tools/make_msix.py`, `minutes/selftest.py`, `.github/workflows/windows.yml`
  - Depends on: T9b, T7e

- [ ] **T11: Privacy wording and Store texts** (S)
  - Acceptance:
    - **Privacy wording:** README, `site/index.html`, `site/privacy.html`, the About box and the done-message checking note say recordings are turned into text on the computer and the audio is never uploaded. The privacy policy names the speech model download. Every "only time the app goes online" claim is corrected: README.md (lines 9 and 60), `docs/store-listing.md` (internet line, privacy line, features, and the runFullTrust text) and the in-app strings from T8.
    - **Held back until 1.1 is certified:** pushes to `site/` publish the website at once (`pages.yml`) and README is public on push, so the website and README changes are drafted in T11 but pushed only after Anthony confirms 1.1 is certified. The 1.1 parts of `docs/store-listing.md` are marked "for 1.1 only", so they aren't pasted into a 1.0.x update.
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
    - Anthony runs the 60-minute made-up recording once on each computer with the preview build and reads the "took N min" line. It is recorded with peak memory (read from the line the preview logs; two runs in one session on the Iris Xe) in `docs/hardware-results.md`.
    - The audio switch is turned on and the version bumped to 1.1. Store versions then become `1.1.<run number>.0` (they come from `minutes.__version__`); `docs/release.md` is updated to say so.
    - The spec is folded into MVP_SPEC.md, and the delta is marked implemented.
  - Verify: the timings are recorded, and the Store package is built from the final commit with `audio: on`.
  - Files: `docs/hardware-results.md`, `minutes/features.py`, `minutes/__init__.py`, `docs/release.md`, `docs/MVP_SPEC.md`, `docs/SPEC-audio-input.md`
  - Depends on: T10, T11

### Checkpoint 4: release
- [ ] Every success criterion in the spec checked off
- [ ] Anthony uploads the new package to Partner Center
