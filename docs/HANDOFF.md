# Handoff: where the project stands (2026-12-15)

The app is now called **Board Meeting Minutes Maker** (Windows x64 only). Decisions of 15 Dec 2026 are in the
spec's section 2 table; open items for Anthony are in its section 16.

Read this together with **docs/MVP_SPEC.md** (Anthony's build instructions).
That spec's decisions stand: Python/Tkinter app, AGPL-3.0, Microsoft Store (MSIX), bundled llama.cpp
`llama-server`, **Qwen3 4B only** (decided 15 Dec 2026), **no Ollama in the MVP** (the test tool uses Ollama
until the bundled engine works in step 3, then the Ollama code is removed),
no cloud AI, English only. Stop and check in with Anthony at the end of each build step.

## Repository
- **apiscitelli/board-meeting-minutes-maker** (private for now; Anthony will make it public). Work is on `main`.
  It starts from one clean commit (15 Dec 2026); the old `apiscitelli/meeting-minutes` repo and its history are deleted.
- Builds for Windows will use **GitHub Actions** (decided, not yet set up).
- Transcripts usually come from **Otter**, Zoom or a similar app.

## Done so far
- The working Tkinter app (see README): transcript (+ optional agenda) to formal minutes as .docx;
  Cancel, live status line with time-left estimate (`minutes/eta.py`, refreshed every 30 s, speed per
  model saved in settings) and optional "Show model activity", fields clear after each meeting,
  editable meeting types, optional Names and Acronyms boxes (kept for future meetings), never overwrites files,
  [to be confirmed] / [check figure] highlighting.
- **Transcript formats**: Otter-style (`Name  0:03` lines), Zoom/Teams/Meet VTT, plain `Name: text`
  (`minutes/transcripts.py`). Speaker names are tidied (device/login names, status tags, near-duplicates).
- **`minutes/llama_server_client.py`**: client for llama-server (json_schema, thinking off, streaming,
  Cancel). Same interface as `OllamaClient`; the provider layer (spec 4.1) should wrap these two.
- **Pipeline** (`minutes/pipeline.py`): chunked extraction, a separate quoted action-item pass with
  procedural-task filter, agenda filing with motion refiling (or topic headings), duplicate-motion
  merging, attendance, summaries; `minutes/checks.py` blanks unsupported movers/seconders and flags
  figures not in the transcript or impossible amounts.
- **Step 0 baseline tooling**: `tests/fixtures/synthetic/` (4 made-up meetings with answer keys,
  including `zoom_board.vtt`), `tools/baseline.py` (`--both`, `--rescore`; report.md has no meeting
  content), `run_baseline_windows.bat` + `docs/baseline-on-your-pc.md` (git-ignored input/output and
  `terms.txt`).
- 38 unit tests pass: `python -m pytest tests`.

## Step 0 results
Full write-up with all scores: **docs/baseline.md**. Reports in `docs/baseline-results/`
(`qwen3-4b/`, `qwen3-8b/` = first run; `after-fixes/`; `real-world-fixes/qwen3-4b/` = latest).
Engine: llama.cpp `llama-server` built from tag **b13253**, run with
`-m <model> --jinja -c 16384 -np 1 -t 4 --host 127.0.0.1`. Computer: 4-core cloud CPU, no GPU, 16 GB RAM.

Latest Qwen3 4B scores (15 Dec 2026, `remaining-fixes/`): AGM 94% / 100%, board 97% / 99%, finance 96%,
Zoom board 100%. About 7 to 9 minutes per 1,000 words on this CPU.
8B was last run before the real-meeting fixes (94/95/94/94/91%); re-run it if needed.

Step 0B: Anthony tested real meeting transcripts on his own PC. **Real meetings, their minutes, names,
figures or any other details from them must never be put in this repository** (code, tests, comments,
docs or commit messages). His requirement: **fixes must be generic, for any non-profit.**
Open choices made by default: status tags like "FT"/"PT" in display names are dropped (not grouped);
fixes are tested on made-up meetings only.

## How to resume in a new session
1. Clone `apiscitelli/board-meeting-minutes-maker`.
2. Network: the environment must allow `huggingface.co` and `us.aws.cdn.hf.co` (already added to
   Anthony's Default environment). GitHub release pages of llama.cpp are not reachable from the
   session, so build it from source:
   ```bash
   GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 --branch b13253 https://github.com/ggml-org/llama.cpp
   cd llama.cpp && cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF && cmake --build build --target llama-server -j4
   ```
3. Download models (verify SHA-256 against `docs/baseline-results/model-checksums.txt`):
   `https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf` (and the 4B one).
4. Start the server and run:
   `python tools/baseline.py tests/fixtures/synthetic --both --engine llama-server --url http://127.0.0.1:PORT --model qwen3-8B -o <results>`
5. DONE (14 Dec 2026): both models ran, fixes 1–7 were made (agenda enum + sub-item filing,
   `minutes/checks.py` fact checks, stricter prompts, agenda date, attendance), and both models were
   re-run. Before/after comparison is in `docs/baseline.md`; reports in `docs/baseline-results/`
   (before) and `docs/baseline-results/after-fixes/`. Waiting for Anthony's review.
6. DONE (15 Dec 2026): Step 0B with real transcripts, and generic fixes for what they showed
   (see docs/baseline.md, "Real-meeting fixes").
7. NEXT: Anthony re-runs `run_baseline_windows.bat` with the new code on his transcripts and
   reports back. Then Step 2 of the spec.

## Next build steps after Step 0 (from the spec)
2. DONE (15 Dec 2026): licence (LICENSE, SPDX headers checked by tests/test_licence.py, About box,
   THIRD_PARTY_LICENSES.md); spec updated: Qwen3 4B only, no Ollama in the MVP. Waiting for Anthony's review.
3. Bundled llama-server provider, Vulkan/CPU fallback, app-data file locations.
4. First-run setup. 5. Main-window additions. 6. VTT import + in-camera handling.
7. Errors/logs/support report/Advanced. 8. PyInstaller + MSIX via GitHub Actions. 9. Docs/Store materials.
10. Hardware testing on three laptops.
