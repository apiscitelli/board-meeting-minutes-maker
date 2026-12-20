# Handoff: where the project stands (20 Dec 2026)

Every statement here was true on 20 Dec 2026. Check GitHub Actions, Partner Center (ask Anthony) and the repo before acting on it.

## Latest status (20 Dec 2026)
- **Live in the Microsoft Store:** 1.0.58.0, published 17 Dec 2026 (https://apps.microsoft.com/detail/9P09JFJ35TF7).
- **Update 1.0.75.0 submitted 17 Dec 2026, waiting for certification** (ask Anthony whether it has been certified). It is the Store package from Windows build 75 (run 49984973194, commit e9458a9). It contains:
  - the desktop shortcut and Pin to Start options in Setup;
  - the checking note in the "Minutes ready" message;
  - the acronym changes;
  - the minutes-quality items Q2 to Q5 (plan: `tasks/plan-minutes-quality.md`): no-motion note, conflicts of interest, exact motion wording, sensitive-matter note;
  - in-camera times said in words.

  The real-AI scores are in `docs/baseline-results/q2-q5/report.md`. What's new text and the runFullTrust text that fits Partner Center's box are in `docs/store-listing.md`.
- **Store version numbers** are `<major>.<minor of minutes.__version__>.<run number>.0` (`tools/make_msix.py`): 1.0.x today, 1.1.x after T12 bumps the version.
- **Next: version 1.1, minutes from an audio recording.** Spec: `docs/SPEC-audio-input.md`. Plan: `tasks/plan.md`. Tasks: `tasks/todo.md`. All three were revised on 17 Dec 2026 after a verified review, and on 20 Dec 2026 after a final review that checked the plan against the code (for example: recordings are read as unlabelled text, names must be said in full, the saved transcript's time markers are dropped when it is loaded again, CI keeps the speed kit for 90 days). A second round the same day checked the outside facts on the web and Anthony's decisions, privacy and release safety (for example: whisper's runtime DLLs are shipped next to it, the language check uses `-dl`, the libritts_r voice is dropped, whisper's error text is never logged, the "only time the app goes online" wording is corrected behind the switch, and website and README changes wait until 1.1 is certified). Nothing is built yet.
  - Start with Phase 0 (T0, the audio feature switch), then Phase 1, and stop at Checkpoint 1.
  - Start only after 1.0.75.0 is certified. If certification fails, fix that first.
- **Anthony's decisions from the 17 Dec review:**
  - Measure speech-to-text speed early: a speed kit he runs on his PC and the Iris Xe laptop at Checkpoint 1.
  - Build the graphics-card (Vulkan) version of whisper.cpp on GitHub now, because whisper.cpp publishes none for Windows.
- **Earlier decisions:**
  - Tests use made-up meetings only, so there is no real-names list.
  - No quick-start PDF.
  - No borrowed-laptop test.
  - Qwen3 4B only.
  - Nothing from real meetings ever goes in the repo.
- **Working with Anthony:**
  - He isn't a programmer: use plain language.
  - Ask questions one at a time.
  - Check in at every checkpoint, with something he can see or try.
  - Push straight to main.
  - Build in thin, tested slices.
  - Keep every audio change behind the switch (off) until the release commit, because Store updates are built from main.
- **Running the minutes AI on Linux for tests:** start `llama-server` with `-np 1` (and `-c 16384`), as the app does. Without `-np 1` the server shares its memory between several slots, and longer meetings fail with "Context size has been exceeded".
- **Fresh Linux container** (check what is already there first):
  1. Qwen3 4B: `python3 -c "from minutes import model_files; model_files.download()"` saves it to `~/.local/share/MeetingMinutes/models/` (pinned URL and SHA-256 in `minutes/model_files.py`).
  2. llama-server: unpack `llama-b13304-bin-ubuntu-x64.tar.gz` from the llama.cpp release, or build it (see "How to resume" below), and set `MEETING_MINUTES_ENGINE_DIR`.
  3. whisper-cli (from T3): the pinned release's `whisper-bin-ubuntu-x64.tar.gz` or `tools/build_whisper_linux.sh`, then `MEETING_MINUTES_WHISPER_DIR`. Tiny model and VAD: `python3 tools/fetch_engine.py --test-models`.
  4. Test audio (from T1): `pip install piper-tts` plus the pinned voices; `apt-get install -y ffmpeg` if it is missing (only for the .m4a/.mp3 and room copies).
  5. Window tests need `python3.12` with tkinter and `xvfb-run`.
  6. Hosts: github.com release downloads, huggingface.co, us.aws.cdn.hf.co and PyPI.

## Starter prompt for a new chat

Copy this into a new Claude Code chat with the repo attached:

```text
You are continuing Board Meeting Minutes Maker (apiscitelli/board-meeting-minutes-maker, branch main).
Before doing anything, read docs/HANDOFF.md (the "Latest status" section is current; "History" is
partly out of date), docs/SPEC-audio-input.md, tasks/plan.md and tasks/todo.md, then skim
docs/MVP_SPEC.md. The job is version 1.1, minutes from an audio recording: do T0, then Phase 1
(T1 to T3d), then stop at Checkpoint 1.

Do not start until Anthony confirms update 1.0.75.0 has been certified; if it failed, fix that first.
Nothing from real meetings ever goes in the repo: use made-up meetings and recordings only. Keep every
audio change behind the switch (off) until the release commit, because Store updates are built from main.

Work in thin slices: python3 -m pytest -q, pyflakes on the files you touched, window tests with
xvfb-run -a python3.12 -m pytest (plain pytest skips them). Push straight to main and check the Windows
build is green.

Anthony is not a programmer: use plain language, ask one question at a time, and check in at each
checkpoint with something he can see or try. Start by telling him in two or three plain sentences where
things stand and what you will do first, and ask whether 1.0.75.0 has been certified.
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
