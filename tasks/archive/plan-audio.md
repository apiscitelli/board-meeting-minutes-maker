> **Replaced on 21 Dec 2026** by the Vibe plan ([docs/SPEC-vibe-transcripts.md](../../docs/SPEC-vibe-transcripts.md)). Nothing here was built. Kept for reference.

# Implementation Plan: Minutes from an audio recording (v1.1)

Source spec: [docs/SPEC-audio-input.md](../../docs/archive/SPEC-audio-input.md)
Task list: [tasks/archive/todo-audio.md](todo-audio.md)
Last reviewed: 17 Dec 2026. Four independent reviews (consistency, technical facts, slicing, user) checked the plan, and a second reviewer verified each finding. This version includes the verified fixes and Anthony's two answers from that review.

## Overview

This version adds audio recordings as a second kind of input. The flow is:

1. One or more recordings are decoded (Windows Media Foundation, or whisper.cpp itself for .wav/.mp3).
2. Bundled whisper.cpp turns the speech into text. Its speech model is downloaded the first time someone uses a recording.
3. The result is a plain transcript, written one sentence per line.
4. The **existing** minutes pipeline runs on that transcript.

A typed transcript skips steps 1 and 2.

**Release safety.** The app is live in the Store, and every push to main builds an uploadable package. So all audio work stays behind a switch that is **off** until the release commit (T0). With the switch off, the app looks and behaves exactly as 1.0.x, and a test checks this.

## Decisions added on 17 Dec 2026

| Topic | Decision | By |
|---|---|---|
| Speed risk | **Measure early.** At Checkpoint 1, Anthony runs a small timing kit on his PC and on the Iris Xe laptop, before the rest is built. | Anthony |
| Graphics card | **Build the Vulkan (graphics-card) version of whisper.cpp ourselves on GitHub now.** whisper.cpp publishes no Windows Vulkan build: its b-numbered releases have only processor (`whisper-bin-x64`, `whisper-blas-bin-x64`) and CUDA zips. The processor build stays as the fallback, with the same "test once, remember" rule as the minutes engine. | Anthony |
| Fallback model | medium is **not** a lighter fallback: 539 MB (`ggml-medium-q5_0.bin`) vs 574 MB for turbo (`ggml-large-v3-turbo-q5_0.bin`), and it is probably no faster. If the laptop is too slow, the fallback is chosen from the speed-kit measurements (turbo, medium, small at 190 MB as `ggml-small-q5_1.bin`). Only multilingual files are used: the `.en` files of the same size can't detect another language, so the other-language warning would stop working. Anthony is asked then, with the numbers, because small.en trades against his "accuracy first" decision. | asked at Checkpoint 1 |
| Room-noise audio | Test recordings also get a "room" copy (echo, background noise, lower level). Its score is **reported** next to the clean score; only the clean score is the pass/fail gate from the spec. | developer |
| Who attended | The typed list sets who is Present. Regrets and guests still come from the transcript. A listed person heard sending regrets moves to Regrets. For typed transcripts, speakers who aren't on the list stay and are marked `[to be confirmed]`. Not remembered between meetings (Anthony, 16 Dec). | developer, within the spec |
| Transcript default | Unchanged: "Save full transcript" stays the default (Anthony, 16 Dec). The dialog wording makes clear the full transcript holds the closed discussion word for word and shouldn't be sent out with the open minutes. | Anthony (unchanged) |

## Architecture decisions

- **Feature switch (T0).** `minutes/features.py` holds `AUDIO = False`. Developers turn it on with `MEETING_MINUTES_AUDIO=1` when running from source; a packaged build ignores that variable. The Checkpoint 3 preview is built with `tools/build_app.py --audio-preview`, which writes the switch into the generated `minutes/_build.py` (T7e). The command line and `tools/baseline.py` accept audio either way. With it off:
  - every audio element is hidden: the "Transcript or recording" label, audio file types, drag and drop of audio, Order..., "Who attended", the speech model in Setup and About;
  - the new `[name?]` rule is off;
  - the packaged self-test prints `audio: off`.

  T12 turns it on in the release commit. Any 1.0.x hotfix before then is built from main with the switch off; this is safe and is tested.
- **Speech engine: `whisper-cli.exe`** from a pinned whisper.cpp **b-numbered release** (e.g. b5907; the vX.Y.Z tags have no binaries), checked by SHA-256 in `tools/fetch_engine.py`.
  - **Processor build:** the release's `whisper-bin-x64.zip` (not the BLAS zip, which adds a 51 MB `libopenblas.dll`). b-releases are now made only by hand, so the pin stays.
  - **Vulkan build:** made on CI in its own cached job with the Vulkan SDK, MSVC and CMake, from the same pinned tag, configured like whisper.cpp's own Windows release (`GGML_NATIVE=OFF`, `GGML_BACKEND_DL=ON`, `GGML_CPU_ALL_VARIANTS=ON`) plus `GGML_VULKAN=ON`, so it doesn't depend on GitHub's processor.
  - **Runtime:** whisper.cpp's programs need the Visual C++ and OpenMP runtime DLLs (`MSVCP140`, `VCRUNTIME140`, `VCRUNTIME140_1`, `VCOMP140`). They are copied next to them in each whisper folder (app-local, allowed by Microsoft), and CI checks every imported DLL is present or part of Windows. mfdecode is built with `/MT`.
  - **Folders:** `engine/whisper/cpu`, `engine/whisper/vulkan` and `engine/whisper/vad`, kept apart from llama.cpp, because both ship `ggml*.dll` files with the same names. Each folder gets its own `keep()` rule. Everything under `engine/` is packaged, so test models are kept elsewhere (`build/test-models/`).
  - **Command:** `-t <physical cores>` (whisper defaults to 4 threads), `-l en`, `-oj -of <data folder>/speech/<run>`, `--print-progress`.
  - **Language check:** with `-l en` whisper never detects the language, so a short `-dl` run on a few ~30 s excerpts checks it first. This needs a multilingual model.
  - **Process:** it runs as a child process with the existing job-object/kill-with-parent code, moved into a small shared helper.
- **Log privacy.** whisper-cli prints the transcript on stdout, so stdout is sent to DEVNULL. From stderr only the progress number is kept; error text is never stored (it quotes the file path, which can hold the user's name or the meeting's subject), and failures map to fixed codes. The text is read only from the JSON file, which is then deleted. The whisper command line is never logged, because the hint holds names. A test puts a sentinel phrase in what a fake whisper prints, in the names hint and in the recording's file name, and checks it never reaches any log or the support report.
- **Decoding.** `mfdecode.exe`, a small C++ helper (AGPL-3.0-or-later like the app, SPDX header), built on CI with MSVC on Media Foundation's Source Reader.
  - `mfdecode --info <files>` prints each file's duration and date.
  - `mfdecode <files> -o out.wav` writes 16 kHz mono 16-bit WAV, joined in order.
  - whisper-cli reads .wav and .mp3 itself, so the first end-to-end slice doesn't need mfdecode. mfdecode is still needed for .m4a, durations and joining several files.
  - **CI:** GitHub's Windows Server runner has no Media Foundation. The first T2 slice installs it (`Install-WindowsFeature Server-Media-Foundation`) and checks whether it needs a restart. If it can't be used (plan B), CI tests only what loads, the packaged self-test uses a .wav, and .m4a/.mp3 decoding is checked on Anthony's PC at Checkpoint 3. Anthony is asked before success criterion 8 is reworded.
- **Silence and invented text.** whisper.cpp's built-in VAD with `ggml-silero-v6.2.0.bin` (885 kB, MIT) from `huggingface.co/ggml-org/whisper-vad` at a pinned commit, SHA-256 checked and shipped in the package (`--vad -vm <path>`). Use v5.1.2 if v6.2.0 doesn't work with the pinned build. A code check also removes runs of repeated lines.
- **Spelling hints.** Saved names and acronyms plus "Who attended" go in `--prompt` with `--carry-initial-prompt`; without that flag the hint only reaches the first 30 seconds. The hint is capped at about 150 tokens (the limit is 224), attendee names first. T3 checks the flag exists in the pinned build.
- **Transcript format.**
  - **To the minutes step:** one whisper segment (about a sentence) per line, so in-camera boundaries fall between lines and `incamera.split` can cut cleanly.
  - **Time markers:** `[0:15:00]` markers go **only in the saved .txt**, for the secretary. They are kept out of the minutes step, because `incamera._TIME` would otherwise read `[0:45:00]` as "in camera from 0:45". When a saved .txt is loaded again as a typed transcript, `transcripts.normalize_transcript` drops the markers too (T5c). Tests guard both.
  - **Unlabelled:** text from a recording is always treated as unlabelled. Today's speaker reading would take any short phrase before a colon ("it's 7:30", "The motion reads:") as a speaker or mover, so it is skipped for recordings (T5a).
  - Meeting times come only from times spoken aloud (now also in words, since 17 Dec).
- **Name rule** (spec §4).
  - A prompt rule for unlabelled transcripts.
  - `checks.verify` already blanks names it can't find (`keep_motion_name` / `keep_name`), and its `lines` object (`checks._Lines`) then tries to recover a name actually heard. But it checks the transcript **plus the agenda**, and one matching word is enough. So a new check after it, against the transcript only, blanks any mover, seconder, owner, chair or recorder whose full name was not said. With the rule on, anything still blank becomes `[name?]` (today `writer.py` turns it into `[to be confirmed]`). The Who attended list only corrects spellings of names that were said.
  - `writer._add_text` already highlights any `[..]` in yellow. The checking note (`CHECKING_NOTE`, `minutes_app.py`) explains `[name?]`.
  - There is no separate "review list" in the app.
- **Who attended.**
  - `Settings.attendees`, typed by the user. It is **not** in `MeetingInfo`, which holds what the model extracts, and **not** in `SAVED_FIELDS`.
  - It reuses `names.canonical` / `match_known` for two-word names, plus a new one-word fuzzy match (`match_known` matches one-word names only exactly). The typed list skips the `checks.check_attendance` filter (which keeps only people who spoke or are named in an attendance line, and drops the rest); that filter stays for model-extracted names when no list was typed. With no list, a recording's Present list stays marked `[to be confirmed]`.
  - The field is emptied after each meeting's minutes are saved (`_clear_meeting_fields`), since the app stays open between meetings.
  - The command line gets `--attendees`, and the baseline tool reads `<name>.attendees.txt` (and doesn't run it as a meeting).
  - In the app it is a plain comma/semicolon box in Meeting details, with helper text: "Who attended: today's attendance. Names (More options): spellings to use every time."
- **Memory.** Never run whisper and llama-server at the same time. The app keeps llama-server running between runs (`_get_engine`), so it is stopped before step 1 and started again for step 2. whisper loads the whole recording into memory (about 230 MB per hour), so this matters on 8 GB and shared-graphics laptops.
- **Temporary files.**
  - The decoded WAV and whisper's JSON go in the app's data folder, never `%TEMP%` or the user's folder.
  - They are deleted in a `finally` (success, Cancel or error), and leftovers are removed at startup.
  - Free space is checked before decoding (duration × 32 KB/s plus a margin) and before the 0.6 GB model download.
  - The partial transcript (spec §5) expires after 7 days and is never in the support report.
- **Speech model.** A second `ModelInfo` (`WHISPER_TURBO`: large-v3-turbo q5_0, 574,041,195 bytes, fixed SHA-256) in `minutes/model_files.py`. The existing download, resume and load-from-file functions are reused as-is. Licence row: MIT, downloaded, not shipped.
- **Time estimate.**
  - **Saved speed:** a speech speed (seconds per audio minute) is kept for each speech model and engine. It starts from the speed-kit results and is refined after each run.
  - **Words before the transcript exists:** stage 2 is estimated from the duration × about 130 words per minute, calibrated on the made-up meeting. Once the transcript exists, the real word count is used.
  - **Progress bar:** stage 1 is mapped to 0..s and stage 2 to s..1.
  - **Minutes speed:** stage-1 time is taken out before `updated_speed()`, so the minutes speed isn't spoiled. The estimate includes reloading the minutes model.
  - Pure functions in `eta.py`, with tests.
- **Test audio is made up.**
  - **Voices:** Piper text-to-speech, one voice per speaker, reading made-up meetings. Only voices whose licence allows publishing and shipping (CC BY 4.0 vctk, CC0 joe, public-domain kristin; CC0 de_DE-thorsten for the non-English clip), pinned by SHA-256. Not libritts_r, which was fine-tuned from the forbidden lessac voice.
  - **Copies:** ffmpeg makes .m4a/.mp3 copies and the "room" copy, **only on the developer machine**; it is never bundled.
  - **Committed:** short clips (~30 s each), and a ~90 s clip with a name first said after 60 s (spelling-hint check). The 20-minute meeting's typed transcript and answer key go in their own folder, `tests/fixtures/audio_meeting/`.
  - **Built by script, not committed:** the 10-minute speed clip, the 20-minute meeting and a 60-minute meeting for Anthony's timing. The speed clip and the 60-minute meeting are WAV from Piper alone, so **CI builds them** for the speed kit and the preview download.
- **Development here and on CI.**
  - `tools/build_whisper_linux.sh` builds the same pinned tag on Linux (or unpacks the release's `whisper-bin-ubuntu-x64.tar.gz`); `MEETING_MINUTES_WHISPER_DIR` points the app at it.
  - `tools/fetch_engine.py --test-models` gets the tiny test model (`ggml-tiny-q5_1.bin`, multilingual, fixed SHA-256) into a folder that is never packaged.
  - **CI downloads** (speed kit, audio preview) are kept 90 days and skipped by the clean-up step, which today deletes everything but the newest two builds' downloads.
  - `tests/fake_engine/fake_whisper.py` gives progress, JSON and a "hang" mode for cancel tests.
  - Windows-only parts (mfdecode, Vulkan build, packaging) are checked on the GitHub Windows runner.
- **When running the minutes AI on Linux for tests,** start llama-server with `-np 1`, as the app does. Otherwise long meetings fail with "Context size has been exceeded".

## How each task is built

The rules follow the incremental-implementation skill.
- **Thin slices.** Every task is built as thin slices: implement, test, check, commit, then the next.
- **After every slice:**
  - `python3 -m pytest -q` passes, `pyflakes` is clean on the files touched, and the Windows build on main stays green.
  - The audio switch is still off in the Store package.
- **One logical change per commit.**
- **Real AI runs.** Anything that changes what the AI writes ends with a real-AI baseline run, and the scores must not drop.
- **Checkpoints with Anthony:** something he can see or try, a plain pass/fail line, and questions one at a time.

## Dependency graph

Drawn from the "Depends on" lines in todo.md.

```
T0 switch
 ├─ T1 test audio ─┬─ T2 mfdecode + Media Foundation on CI ─────────────┐
 │                 └─ T3 speech engine (cpu) ─ T3b Vulkan build ─┬─ T3c speed kit ─┐
 │                                                               └─ T3d packaging core (needs T2) ─┤
 │                                                                                    Checkpoint 1 ┘
 │                                                                                         │
 │                                                                                    T4 speech model
 ├─ T6 Who attended ─ T5a [name?] rule ─┐                                                  │
 │                                       └──────────────── T5b recording→minutes (CLI) ◄──┘ (T2 for .m4a / several files)
 │                                                          ├─ T5c save transcript
 │                                                          ├─ T5d partial transcript
 │                                                          └─ T5e baseline scores audio ─ Checkpoint 2
 │
 └─ (from T5b) T7a pick one recording ─┬─ T7b messages
                                       ├─ T7c Who attended field (needs T6)
                                       ├─ T7d several files (needs T2)
                                       ├─ T8 first-use download, Setup, About (needs T4) ─┐
                                       └─ T8b speech estimate (needs T3) ─────────────────┴─ T9a two-stage run
                                                                                              └─ T9b dialog, done message (needs T5c)
                                                                                                    └─ Checkpoint 3 ─ T10 ─ T11 ─ T12
```

## Task list

See [todo-audio.md](todo-audio.md) for acceptance criteria and checks.

- **Phase 0:** T0 audio switch.
- **Phase 1, risky foundations:** T1 test recordings, T2 mfdecode, T3 speech engine (processor), T3b Vulkan build, T3c speed kit for Anthony, T3d packaging core.
  - **Checkpoint 1:** speed-kit results from Anthony's two computers, model choice settled, Media Foundation on CI known.
- **Phase 2, end to end from the command line:** T4 speech model download, T6 Who attended, T5a–T5e.
  - **Checkpoint 2:** minutes and transcript from the 20-minute made-up recording (clean and room), next to the typed version, with a short score table.
- **Phase 3, the app (behind the switch):** T7a–T7d, T8, T8b, T9a, T9b, T7e (the preview download).
  - **Checkpoint 3:** the audio preview (a program-folder zip built with the switch on, so his Store copy is untouched) plus screenshots, for Anthony's PC.
- **Phase 4, ship:** T10 final packaging, T11 privacy wording and Store texts, T12 confirm the timing, switch on, version 1.1.
  - **Checkpoint 4:** all spec success criteria met; Anthony submits.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Turbo too slow on the Iris Xe laptop | High | Measured first (T3c, Checkpoint 1), with the Vulkan build. Fallback model chosen from the measurements and put to Anthony. |
| Building whisper.cpp with Vulkan on CI fails or is slow to set up | Med | Processor build works first (T3), so Phase 2 isn't blocked. The Vulkan build is its own slice (T3b). |
| GitHub's Windows Server runner has no Media Foundation; installing it may need a restart | Med | First slice of T2 checks it. Plan B as in the architecture section. |
| Windows "N" editions (Europe/Korea) have no Media Foundation unless the free Media Feature Pack is installed | Med | mfdecode reports it clearly, and the app says how to install the pack. .wav/.mp3 still work through whisper, and typed transcripts are unaffected. |
| whisper invents text during silence or repeats itself | High | VAD, a repeated-line check, and a low-speech check after step 1 (fewer than ~20 words per audio minute stops with a plain message). Test clips with long pauses and with silence. |
| Clean computer voices make accuracy look better than real room recordings | Med | A "room" copy of the test meeting is scored and reported. |
| Elapsed-time markers read as meeting times | High | Markers never go to the minutes step (test). |
| Meeting text leaking into logs through whisper's stdout | High | stdout to DEVNULL, filtered stderr, sentinel test. |
| Memory on 8 GB / shared-graphics laptops | Med | whisper and llama-server never run at once. T12 records peak memory for a 1-hour recording, twice in one session, on the Iris Xe. |
| Names misheard ("Marie" vs "Maria") | Med | Spelling hints with `--carry-initial-prompt`. The attendance list corrects close misspellings (a new one-word match in T6). A misheard name that is not close to a listed name stays as heard; a name never said becomes `[name?]`. |
| A recording mostly in another language | Low | whisper's language detection (`-dl`) on a few ~30 s excerpts; a warning the user can continue past ("Version 1.1 is made for English recordings"). |
| Recordings in the wrong order, or one from another meeting | Low | Number-aware sort (2 before 10). Each file's date and length shown in the Order dialog. |
| Long meetings (3 h) | Low | About 690 MB of RAM for whisper, about 350 MB WAV on disk, free-space check. Tested once with a 3 h file on CI. |
| Store package size | Low | whisper (cpu + vulkan) + VAD model + mfdecode, all packaged in T3d and checked against the spec's ~30 MB limit. No BLAS build and no test model in the package. The size log lists each folder; if one part pushes it over, Anthony chooses: accept it (criterion 10 reworded) or slim that part. |
| A 1.0.x hotfix needed while audio is half built | Med | The audio switch is off in every build until T12. One accepted exception: T5c drops `[h:mm:ss]` markers from every transcript (a fix; typed transcripts without markers are tested unchanged). |
| Public text ahead of the app | Med | The website and README publish on push, so T11's changes are pushed only after 1.1 is certified. The app's "only time online" wording changes behind the switch. |
| Unsigned speed kit and preview blocked by Smart App Control | Low | Anthony tells us; we find another way. Plain clean-up steps after each test. |

## Open questions

- **Fallback model:** asked at Checkpoint 1, with the speed-kit numbers, only if the Iris Xe is too slow with turbo.
- **Success criterion 8:** reworded only if Media Foundation can't be used on CI (plan B); Anthony is asked first.
- **Package size:** if the Vulkan build takes the package over ~30 MB at T3d, Anthony chooses: accept it (criterion 10 reworded), or slim or drop the Vulkan build.
