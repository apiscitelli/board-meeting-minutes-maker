# Handoff: where the project stands (21 Dec 2026)

Every statement here was true on 21 Dec 2026. Check GitHub Actions, Partner Center (ask Anthony) and the repo before acting on it.

## Version 1.2 (29 Dec 2026; newer than everything below)
- **1.1.110.0 was accepted by Microsoft** (Anthony, 29 Dec 2026).
- **1.2 lets people use a model they already have from Ollama** (`docs/SPEC-ollama-models.md`: design, what was
  tried, scores). Anthony tried it on his PC with `qwen3:8b` and `qwen3:14b`. He approved the wording.
- **Next:** he uploads the 1.2 package to Partner Center. He may have edited the Store text there
  since 1.1 (not confirmed), so `docs/store-listing.md` may be behind: ask before changing the description.

## Latest status (21 Dec 2026)
- **Live in the Microsoft Store:** 1.0.75.0 (certified; Anthony, 21 Dec 2026), https://apps.microsoft.com/detail/9P09JFJ35TF7. It added Setup's desktop shortcut and Pin to Start, the checking note in "Minutes ready", the acronym changes, minutes-quality items Q2–Q5 and in-camera times said in words. Scores: `docs/baseline-results/q2-q5/report.md`.
- **Store version numbers** are `<major>.<minor of minutes.__version__>.<run number>.0` (`tools/make_msix.py`): 1.0.x today, 1.1.x after T10.
- **Plan changed on 21 Dec 2026.** The built-in speech-to-text plan (whisper.cpp, Vulkan build, mfdecode, speech model, feature switch) is **dropped**. It is archived in `docs/archive/SPEC-audio-input.md`, `tasks/archive/plan-audio.md` and `tasks/archive/todo-audio.md` (moved 21 Dec 2026). Nothing from it was built.
- **Next: version 1.1, "Recordings through Vibe, and better minutes from transcripts without names".** Spec: `docs/SPEC-vibe-transcripts.md`. Plan: `tasks/plan.md`. Tasks: `tasks/todo.md`. Draft website text: `docs/vibe-guide.md`. In short:
  - The app suggests the free, offline Vibe app (https://github.com/thewh1teagle/vibe) for turning recordings into transcripts. A short note in the app; full privacy steps on a website page. Vibe is "only a suggestion".
  - Transcripts with no names are read as unlabelled, so "it's 7:30" never becomes a person.
  - Names that were never said become `[name?]`.
  - A new **Transcript options** button holds "Who attended" and optional "Who is Speaker 1?" naming. Unnamed speakers stay "Speaker 1", "Speaker 2".
  - Recording timestamps are ignored.
  - The done message warns when the transcript holds an in-camera part.
  - **T0 done (21 Dec 2026):** Store description fixed; `examples/sample-recording.mp3` made (`tools/make_sample_recording.py`); Anthony's Vibe 3.4.0 files (Large v3 Turbo) are in `tests/fixtures/vibe/` with a README. Findings: the default .txt this time was **three long paragraphs**, not short pieces, so both layouts must be handled; timestamps are a line "MM:SS.mmm --> MM:SS.mmm" before each paragraph; the .docx starts with the file name; **speaker detection gave no labels** (Speaker N tests use the made-up variants). Setting names checked in Vibe 3.4.0; `docs/vibe-guide.md` corrected (several settings in the old draft don't exist in 3.4.0, including the Summarize button, so the in-app note now says to leave "Claude API key" blank and never use a summary feature). **T1 done (22 Dec 2026):** variants in `tests/fixtures/variants/`; before-scores in `docs/baseline-results/vibe-before/summary.md` (labelled 95%, without names about 59%). A full baseline run takes about 12 hours on a 4-core cloud machine: run it detached (`setsid nohup`). **T2 done (22 Dec 2026):** `transcripts.label_kind()` / `is_unlabelled()` / `join_pieces()`; `Settings.unlabelled`; `--unlabelled` / `--labelled` on the command line; colon phrases never become names; "That's moved by X" credits X. Labelled scores after T2 in `docs/baseline-results/t2-labelled/` (94.8% vs 94.5% before). Also: JSON replies are capped at 4,096 tokens (`LlamaServerClient.json_max_tokens`) after a run hung for hours on a runaway reply. The cloud machine's Python 3.12 lost tkinter, so window tests ran only on the Windows build. **T3 done (22 Dec 2026):** `transcripts.strip_timestamps()` runs inside `normalize_transcript` for every non-caption transcript; a bare "7:30" at the start of a line is kept (it may be said aloud), only bracketed times, times with seconds or fractions, and ranges go. Tests in `tests/test_transcripts.py`. Labelled fixtures are unchanged, so no AI run was needed. **T4 done (22 Dec 2026):** `checks.require_said_names()` / `name_said()` and `checks.NAME_UNKNOWN`; the prompt note `prompts.NAMES_SAID_ONLY_NOTE` (asks the model to leave unsaid names empty; the code writes `[name?]`). The rule also applies to transcripts whose only labels are "Speaker N" (T6 will keep "Speaker 2" where clear). `CHECKING_NOTE` moved to `minutes/messages.py`, has the `[name?]` sentence, and the command line prints it. The website's checking advice needs the same sentence (T8). Also fixed: "Moved by X" / "Seconded by X" / "Second, X" at the start of a sentence were not credited. **T5 done (22 Dec 2026):** `Settings.attendees` (never saved); `names.match_one_word()` / `to_listed()`; the typed list sets Present (skips `check_attendance`), moves listed people heard sending regrets, keeps unlisted speakers as "Name [to be confirmed]", and fixes spellings after the `[name?]` check, so it never makes an unsaid name stand. No list and no named speakers: `MeetingInfo.present_to_confirm` adds `[to be confirmed]` after Present. `--attendees` on the command line; the baseline tool reads `<name>.attendees.txt` (`--no-attendees` to ignore). The real-AI run on the variants, with and without lists, is done once after T6. **T6 done (22 Dec 2026):** `Settings.speaker_names` (`pipeline.name_speakers()`, applied before label detection, so a fully named transcript is treated as labelled); `pipeline.speaker_label_summary()` for T7a; `checks.numbered_speaker()`; an unnamed "Speaker N" is kept as mover/seconder where `lines.supports_near` shows it, and as owner only for their own words; "Speaker 2" and "Speaker 3" are different people in `_same_person`; never in Present; `MeetingInfo.unnamed_speakers` gives the line "Some speakers were not named in the transcript (Speaker 1–4)." `--speaker "Speaker 1=Name"` on the command line. agm_june and finance_committee have "Speaker N" lines, so T6 also changes labelled output. **Next: Checkpoint A** (real-AI run on T6: labelled, variants with lists, variants without). **Checkpoint A done (22 Dec 2026):** results in `docs/baseline-results/checkpoint-a/`; Anthony chose: chair `[name?]` unless the transcript says who chairs (`checks.chair_stated`), and the engine cache capped (`--cache-ram 0`). Also: AI loop guard and salvage (`llm_client`), unsaid times removed (`checks.drop_unsaid_times`), Who attended names count when any word is said. The final no-names reruns (with and without lists, about 10 hours each, on 81402ee) were running on the cloud machine; add their scores to the checkpoint-a README. **T7 done (22 Dec 2026):** T7a Transcript options window (`_transcript_options`), T7b "Have a recording, not a transcript?" window (`_recording_help`, wording in `messages.RECORDING_HELP`), T7c in-camera warning in Minutes ready (`Minutes.had_in_camera`, `messages.IN_CAMERA_WARNING`), T7d file-check tests for Vibe files. Window tests run on the cloud machine too: `xvfb-run -a` with a Python 3.12 venv that has tkinter. `tools/store_screenshots.py` adds `5-transcript-options.png`. **Checkpoint B done (22 Dec 2026):** Anthony tried three made-up transcripts. Fixes from it: item summaries said the same thing two or three times in other words (also in 1.0; now one paragraph for most items, and `pipeline._drop_restated` drops restated paragraphs); "Who is who?" boxes start empty, guesses are only the first name in each list (a thank-you naming two people gives no guess); a clearer note when a transcript has no Speaker labels. **T8-T10 done (22 Dec 2026):** wording approved; website (`site/recordings.html`) published; version 1.1; Store texts in `docs/store-listing.md` match Partner Center. **1.1.110.0 submitted to the Store 22 Dec 2026.** The final full rerun was skipped (Anthony, 23 Dec 2026); a quick check after the summary fixes is in `docs/baseline-results/checkpoint-a/README.md`. Cloud sessions stop background jobs when idle, so a long AI run only progresses while the session is kept busy. Next Store update will include "A motion was tabled to..." being dropped from summaries (959d67d).
  - Then Phase 1 (T1–T6), and stop at Checkpoint A.
- **Anthony's decisions, 21 Dec 2026:** recommend Vibe instead of building audio in; short in-app note plus full steps on the website, with the download link, a "may have moved" note, the GitHub link and "only a suggestion"; keep the old plan archived; optional speaker naming in Transcript options, with unnamed speakers left as "Speaker N"; ignore timestamps in the app and also advise plain text; in-camera warning in the done message; keep Who attended (in Transcript options); no feature switch, one 1.1 Store update after he has tried it.
- **What a real Vibe .txt looks like** (Anthony's own short interview, default settings, measured 21 Dec 2026; only its layout is recorded, never its words): plain text, **no timestamps and no speaker labels**. It is short pieces of about 5–10 words (about 50 characters), **one piece per paragraph with a blank line between**. About half the pieces stop mid-sentence and about a quarter start with a lowercase word, so a sentence is often split across two or three pieces. A few pieces start with "- " (whisper uses this for a change of speaker, so it is a possible hint, not a name). Today's `normalize_transcript` leaves it unchanged, and the file check raises no concern.
- **Facts about Vibe found on 21 Dec 2026** (GitHub page only): MIT licence; latest release v3.4.0 (1 Dec), "Signed and notarized on macOS and Windows"; exports SRT, VTT, TXT, HTML, PDF, JSON, DOCX; speaker diarization; summaries use the Claude API (online), with an Ollama option. Its privacy policy is on `thewh1teagle.github.io`, which the cloud session couldn't reach.
- **Store description (standing rule):** Partner Center is the master copy. Whenever Anthony changes the description there, his wording becomes the version in `docs/store-listing.md`, and later work keeps it. Before changing Store texts, ask him whether he has edited them. On 21 Dec 2026 he removed "and committees" ("built for non-profit boards whose meetings include confidential matters: personnel, finances, members, clients"); T0 updates the repo to match.
- **Earlier decisions still standing:** tests use made-up meetings only; no quick-start PDF; no borrowed-laptop test; Qwen3 4B only; nothing from real meetings ever goes in the repo; no Advanced section (More options and Transcript options are buttons, not an Advanced section).
- **Working with Anthony:**
  - He isn't a programmer: use plain language.
  - **Ask questions in a click-through window (AskUserQuestion), one topic per question.**
  - Check in at every checkpoint, with something he can see or try.
  - **Ask before any GitHub step** (commit, push, branch, PR, repo change), and offer "yes for this session".
  - Push straight to main once he agrees.
  - Build in thin, tested slices.
- **Running the minutes AI on Linux for tests:** start `llama-server` with `-np 1 -c 16384`, as the app does.
- **Fresh Linux container:**
  1. Qwen3 4B: `python3 -c "from minutes import model_files; model_files.download()"` saves it to `~/.local/share/MeetingMinutes/models/`.
  2. llama-server: unpack `llama-b13304-bin-ubuntu-x64.tar.gz` from the llama.cpp release, or build it (see "How to resume" below), and set `MEETING_MINUTES_ENGINE_DIR`.
  3. For T0's made-up recording only: `pip install piper-tts`, the pinned licence-safe voices, and `apt-get install -y ffmpeg`.
  4. Window tests need `python3.12` with tkinter and `xvfb-run`.
  5. Hosts: github.com release downloads, huggingface.co, us.aws.cdn.hf.co and PyPI.

## Starter prompt for a new chat

Copy this into a new Claude Code chat with the repo attached:

```text
You are continuing Board Meeting Minutes Maker (apiscitelli/board-meeting-minutes-maker, branch main).
Before doing anything, read docs/HANDOFF.md ("Latest status" is current; "History" is partly out of
date), docs/SPEC-vibe-transcripts.md, tasks/plan.md, tasks/todo.md and docs/vibe-guide.md, then skim
docs/MVP_SPEC.md. The job is version 1.1: point people with recordings to the free offline Vibe app,
and make better minutes from transcripts without names. The old built-in audio plan is archived; don't
build it. Do T0, then Phase 1 (T1 to T6), then stop at Checkpoint A.

Nothing from real meetings ever goes in the repo: use made-up meetings and recordings only.
Work in thin slices: python3 -m pytest -q, pyflakes on the files you touched, window tests with
xvfb-run -a python3.12 -m pytest (plain pytest skips them). Check the Windows build is green.

Anthony is not a programmer: use plain language. Ask questions in a click-through window, one at a
time. Ask before any GitHub step (commit, push, branch, PR), offering "yes for this session". Check in
at each checkpoint with something he can see or try. Start by telling him in two or three plain
sentences where things stand and what you will do first.
```

## History (15 and 16 Dec 2026; kept for reference, partly out of date)

**Board Meeting Minutes Maker**: meeting minutes, made privately on your own computer. Nothing goes to
the cloud. Windows x64 only. Privacy is the headline of every document and promotional text (spec section 1).

Read this together with **docs/MVP_SPEC.md** (Anthony's build instructions; decisions in its section 2
table, open items for Anthony in section 16, some since dropped: no borrowed laptops, no quick-start guide). Its decisions stand: Python/Tkinter app, AGPL-3.0, Microsoft
Store (MSIX; Partner Center account **anthonyp@outlook.com**, Store ID 9P09JFJ35TF7, identity in MVP_SPEC "Decisions"), bundled llama.cpp `llama-server`, **Qwen3 4B only**, no Ollama, no cloud AI, English only.
**Stop and check in with Anthony at the end of each build step.**

## Repository
- **apiscitelli/board-meeting-minutes-maker** (public since 16 Dec 2026).
  Work is on `main`. It started from one clean commit on 15 Dec 2026, with no earlier history.
  The old `apiscitelli/meeting-minutes` repo is archived (private); Anthony may delete it later. The old
  code folder was removed from the public `apiscitelli/apiscitelli` session branch and its PR closed.
- **GitHub Actions** (`.github/workflows/windows.yml`), on every push to main: tests on Windows, downloads the
  pinned engine, packages the app with PyInstaller (`tools/build_app.py`, `--onedir --windowed`), runs the
  packaged .exe's self-test with a small model, and uploads **BoardMeetingMinutesMaker-Windows**: a zip
  of the program folder that runs **without Python** (unsigned, so SmartScreen asks once).
- **Self-test** (`minutes/selftest.py`): `"Board Meeting Minutes Maker.exe" --self-test MODEL REPORT` checks
  the engine choice, a JSON reply, a full sample-meeting run saved as Word and read back, and that the
  engine closes when the app is killed (`--hold-engine` helper). `tools/smoke_test_engine.py` runs the same
  from source. Packaging gotcha found by it: python-docx opens `docx/parts/../templates`, so the build
  creates an empty `_internal/docx/parts` folder.
- Transcripts usually come from **Otter**, Zoom or a similar app.

## File check (15 Dec 2026)
`minutes/file_check.py`, run when Generate is clicked, before the model: simple rules (no AI) flag a transcript
that looks like an agenda, finished minutes, a written document or is very short; an agenda that reads like
a conversation, like minutes or is very long; the same file twice; and swapped files (offers to swap). It
never blocks ("Continue anyway?"). The strongest signal is the share of everyday spoken words (transcripts
0.08–0.19; minutes, documents and agendas 0.00–0.03). Tuned on the made-up meetings, and checked locally
(never committed) against Anthony's real transcripts (all pass) and real minutes (all flagged).
The log now names the graphics card: `llama-server --list-devices` (the bundled version does not name it in its normal log). If that list says "(none)", the graphics-card speed test is skipped. Measured on an HP laptop with Intel graphics (Anthony, 15 Dec): graphics card 13.6 s vs processor 24.5 s on the engine test, so Vulkan was chosen; generation about 7 tokens/s, reading about 100 tokens/s.

## Privacy rule (Anthony's requirement)
**Real meetings, their minutes, names, figures or any other details from them must never be put in this
repository** (code, tests, comments, docs or commit messages). Fixes must be **generic, for any non-profit**,
and are tested on the made-up meetings in `tests/fixtures/synthetic/` only.

## Done so far
- Steps 0, 0B and 2 of the spec (see `docs/baseline.md` for all scores; latest Qwen3 4B: AGM 94% / 100%,
  board 97% / 99%, finance 96%, Zoom board 100%).
- **Step 3 (15 Dec 2026), waiting for Anthony's review:**
  - `minutes/engine.py`: starts `llama-server` hidden (CREATE_NO_WINDOW), on 127.0.0.1 and a free port,
    with a random API key passed by environment variable (not on the command line), `--jinja -c 16384 -np 1
    --no-webui --offline`; waits for `/health`; Windows Job Object so the engine dies with the app (Linux:
    PDEATHSIG, for development). `choose_backend` times a ~700-word read plus a short reply on each build and
    keeps the faster one that works; the app saves the choice. **No Advanced section** (Anthony, 15 Dec 2026):
    the app falls back to the processor by itself if the graphics card fails at start or part way through,
    and the data folder is shown in the About box.
  - `minutes/llm_client.py`: the engine client (streaming, JSON schema, thinking off, Cancel, activity).
    Cancel shuts down and closes the socket directly (on Windows, shutdown alone does not wake the reader).
  - `minutes/model_files.py`: Qwen3 4B Q4_K_M pinned to Hugging Face revision bc640142… and its SHA-256;
    resumable download with retries; "load from file" with checksum. The app asks before downloading.
  - `minutes/paths.py`: `%LOCALAPPDATA%\MeetingMinutes` (settings.json, models/, logs/engine.log);
    the old `~/.meeting_minutes_settings.json` is moved there once.
  - `tools/fetch_engine.py`: llama.cpp **b13304** Windows builds (Vulkan and CPU), checked by SHA-256,
    unpacked into `engine/vulkan` and `engine/cpu` (git-ignored).
  - Ollama code removed from the app, the command line (`python -m minutes --engine auto|vulkan|cpu`) and the
    test tool (`tools/baseline.py --engine ...` or `--server-url` for a server you started).
  - Privacy line at the top of the window, in the log and in the About box; README leads with it.
  - 63 tests at the time (242 on 17 Dec; `python -m pytest tests`); engine tests use `tests/fake_engine/` (skipped on Windows, where CI
    runs the real engine instead).
  - Checked here with the real Qwen3 4B on Linux: app end to end, Cancel within 0.3–3 s, wrong key refused,
    engine stops with the app.

## How to resume in a new session
1. Clone `apiscitelli/board-meeting-minutes-maker`.
2. Network: the environment must allow `huggingface.co` and `us.aws.cdn.hf.co`.
3. To run the real engine on Linux, build llama-server from source and point the app at it:
   ```bash
   GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --branch b13304 https://github.com/ggml-org/llama.cpp
   cd llama.cpp && cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF && cmake --build build --target llama-server -j4
   export MEETING_MINUTES_ENGINE_DIR=$PWD/build/bin
   ```
   The model goes in `~/.local/share/MeetingMinutes/models/` (or set `MEETING_MINUTES_DATA`); the app downloads it.
4. Test tool: `python tools/baseline.py tests/fixtures/synthetic --both --engine cpu -o <results>`.

## Release status (15 Dec 2026; superseded by Latest status)
- Steps 3 to 9 are done; the latest build tested well on Anthony's PC (notification, flashing taskbar and
  the blocked main window during Browse all confirmed).
- Microsoft Store only, no code-signing certificate. Partner Center account: anthonyp@outlook.com,
  product 9P09JFJ35TF7. How to release: `docs/release.md`. Listing text: `docs/store-listing.md`.
- Done since: the repo is public, Pages are on, 1.0.58.0 is published. The three-laptop test was dropped
  (16 Dec: Anthony's PC and the Iris Xe laptop only).

## Build steps for 1.0 (from the spec; all done or dropped)
4. DONE: first-run setup window (`setup_wizard.py`): Welcome, Computer check, AI model, Test this computer, Your organization. No practice run. Setup button reopens it.
5. Main-window additions. 6. VTT import + in-camera handling. 7. Errors/logs/support report (no Advanced section).
8. PyInstaller + MSIX via GitHub Actions. 9. Docs and Store materials (privacy first). 10. Hardware testing.
