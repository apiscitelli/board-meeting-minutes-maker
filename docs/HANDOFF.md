# Handoff: where the project stands (2026-12-16)

## Latest status (16 Dec 2026)
- **Published in the Microsoft Store on 17 Dec 2026** (https://apps.microsoft.com/detail/9P09JFJ35TF7). Version 1.0.58.0 (package from Actions run 49813392469, commit 669b4f0), certified by Microsoft. It replaced the cancelled 1.0.53.0 submission, which had a bug: opening Meeting details made the window flicker and freeze at 125-175% Windows scaling (fixed with `wrap_to_own_width` in `minutes_app.py`; `tests/test_window_layout.py` guards it).
- The repo is **public**; website and privacy policy are live on GitHub Pages (`site/`, `pages.yml`).
- **Minutes quality (Q2 to Q5) built 17 Dec 2026, on main, not yet in the Store** (plan: `tasks/plan-minutes-quality.md`; Q1 skipped): agreements without a motion and sensitive open-session matters get yellow `[check: ...]` notes; conflict of interest declarations recorded ("None were declared" only if asked); motions read out word for word keep the spoken wording. Goes out in one Store update with the shortcut/Pin/checking-note/acronym changes, after Anthony tests a build.
- **After that: version 1.1, minutes from an audio recording.** Spec approved: `docs/SPEC-audio-input.md`. Plan and tasks: `tasks/plan.md`, `tasks/todo.md`. Nothing built yet; start with Phase 1 (T1 to T3) and stop at Checkpoint 1.
- **Tests use made-up meetings only** (Anthony, 16 Dec 2026): real meetings are no longer used for testing, so no real-names list is needed. The rule still stands: nothing from real meetings ever goes in the repo.
- **Decisions (16 Dec 2026):** No quick-start PDF (the checking note below replaces it). **No borrowed-laptop test** for 1.0: Anthony's PC and the Iris Xe laptop are enough, and user reports come through the support email and GitHub.
- **Next update: built and on main, not yet in the Store** (1.0.58.0 is the submitted version; Windows build 64, run 49865489877, passed with the shortcut made inside the installed package and Pin to Start available there):
  - Setup's last page offers "Add a shortcut to my desktop" and "Pin to the Start menu", ticked by default (`minutes/shortcuts.py`; Pin to Start via PyWinRT, MIT). No taskbar pinning: Windows doesn't allow it. A desktop shortcut stays behind after uninstall (Windows doesn't remove files an app made on the desktop).
  - The "Minutes ready" message and the website have the checking note (check attendance, motions, votes and names; [to be confirmed] = a question for the chair; draft until approved).
  - Acronyms entered twice with different meanings are combined and never expanded; full names said in full are kept.
  - To release: take the Store-package from the latest green Windows build on main and upload it in Partner Center as an update.

**Board Meeting Minutes Maker**: meeting minutes, made privately on your own computer. Nothing goes to
the cloud. Windows x64 only. Privacy is the headline of every document and promotional text (spec section 1).

Read this together with **docs/MVP_SPEC.md** (Anthony's build instructions; decisions in its section 2
table, open items for Anthony in section 16). Its decisions stand: Python/Tkinter app, AGPL-3.0, Microsoft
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
  - 63 tests (`python -m pytest tests`); engine tests use `tests/fake_engine/` (skipped on Windows, where CI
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

## Release status (15 Dec 2026)
- Steps 3 to 9 are done; the latest build tested well on Anthony's PC (notification, flashing taskbar and
  the blocked main window during Browse all confirmed).
- Microsoft Store only, no code-signing certificate. Partner Center account: anthonyp@outlook.com,
  product 9P09JFJ35TF7. How to release: `docs/release.md`. Listing text: `docs/store-listing.md`.
- Remaining: Anthony makes the repo public and turns on Pages; submits; the three-laptop test runs in
  parallel with Microsoft's review.

## Next build steps (from the spec)
4. DONE: first-run setup window (`setup_wizard.py`): Welcome, Computer check, AI model, Test this computer, Your organization. No practice run. Setup button reopens it.
5. Main-window additions. 6. VTT import + in-camera handling. 7. Errors/logs/support report (no Advanced section).
8. PyInstaller + MSIX via GitHub Actions. 9. Docs and Store materials (privacy first). 10. Hardware testing.
