# Board Meeting Minutes Maker — MVP build instructions (Microsoft Store release)

Owner: Anthony Piscitelli (hobby project, free forever for users)
Audience for this document: Claude Code, building on Anthony's Windows PC.

## 1. Goal

A free Windows app, published in the Microsoft Store, that turns a meeting transcript (plus an optional agenda) into formal non-profit board minutes as a Word file. Everything runs on the user's computer. After a one-time model download, it works fully offline. Nothing about the meeting ever leaves the computer.

**Privacy is the headline** (decided 15 Dec 2026): the main selling point is that minutes are made **without putting anything in the cloud**. Every document and promotional text leads with it: the Store listing (first line of the description and the short description), screenshots captions, the README, the quick-start guide, the privacy policy, the About box and the app window itself. Suggested lines: "Meeting minutes, made privately on your own computer." / "Your meetings never leave your computer: no cloud, no account, no uploads." / "Board discussions stay confidential: the AI runs on your laptop, not on someone else's server." Keep every claim true: the one exception (the one-time model download from Hugging Face, which sends nothing about meetings) is always stated plainly where it matters.

The target user is a volunteer board secretary or small-organization executive director with an ordinary laptop, no admin rights, and no technical background. Every design choice should favour "it just works" over flexibility.

## 2. Decisions already made (do not revisit without asking Anthony)

| Topic | Decision |
|---|---|
| Starting point | Reuse the existing Python/Tkinter app (repo `apiscitelli/apiscitelli`, branch `claude/compassionate-fermat-j7yipe`, folder `meeting-minutes/`). Do not rewrite in another language or framework. |
| Repository | **`apiscitelli/board-meeting-minutes-maker`** (decided 15 Dec 2026), private until Anthony makes it public. It started from one clean commit with no earlier history; the old `meeting-minutes` repo is deleted. |
| Licence | **AGPL-3.0-or-later.** Add `LICENSE` (full AGPL-3.0 text), a licence note in the README, an SPDX header (`# SPDX-License-Identifier: AGPL-3.0-or-later`) in each source file, an "About" box in the app showing the licence and a link to the source repo, and `THIRD_PARTY_LICENSES.md`. |
| Distribution | **Microsoft Store only** for the MVP (MSIX package, Microsoft signs and hosts it). No direct-download installer yet. |
| Publisher | Individual developer account in Anthony's name. |
| AI engine | **llama.cpp `llama-server.exe` bundled inside the app.** No Ollama install required. |
| Model | **Qwen3 4B only** (GGUF, Q4_K_M, about 2.5 GB) from Qwen's official Hugging Face repo, on every computer (decided 15 Dec 2026: after the Step 0 fixes 4B scored 94–100% on the test meetings and is about twice as fast as 8B). Downloaded on first run, not shipped in the package. 8B may come back later as an Advanced option. |
| Ollama | **Since 1.2 (29 Dec 2026), people can use a model file Ollama already downloaded; the app opens it with its own engine and never connects to Ollama. See [SPEC-ollama-models.md](SPEC-ollama-models.md).** Before that: not in the MVP (decided 15 Dec 2026). The app uses only the bundled engine. The developer test tool (`run_baseline_windows.bat`) keeps using Ollama until the bundled engine works (step 3); then the Ollama code is removed. It can be added back later if needed. |
| Cloud AI | None. No Claude/OpenAI/Copilot option. No telemetry. No automatic update checks (the Store handles updates). |
| Name | **Board Meeting Minutes Maker** (decided 15 Dec 2026; reserved in Partner Center as an MSIX app). |
| Platform | Windows 10/11, **x64 only** (no separate ARM build in the MVP; "x64 recommended" in the listing), per-user install, no admin rights. No Mac or Linux version. |
| Support | **GitHub Issues** on the repo plus the public support email **anthonyp@outlook.com**. |
| Privacy policy | Hosted on **GitHub Pages** from the repo once it is public; Claude Code writes the text. |
| Public repo | Anthony makes it public when he is ready. No GitHub Support purge is needed: the new repo has no old history. |
| Settings | **No Advanced settings section** (decided 15 Dec 2026). The engine choice is automatic: tested once, remembered, and switched to the processor by itself if the graphics card fails (at start or part way). Words per part and context size are fixed. Where the app keeps its files (with an Open folder button) is shown in the About box. |
| Slow computers | Accepted for the MVP: show the time estimate up front, keep the computer awake, and say in the listing that a graphics card makes it much faster. |
| Out of scope (confirmed) | Transcripts from recordings, French, a web version, and the 8B model stay out of the MVP. |
| Language | English only. |

## 3. Step 0 — real-model baseline (do this first, before any new features)

The app has only been tested against a fake Ollama server. Before building anything:

1. Run the current app with real Ollama + `qwen3:8b` on 2–3 real board-meeting transcripts Anthony provides, with and without agendas.
2. Save each transcript, agenda, generated minutes, and (if available) the minutes the board actually approved into `tests/fixtures/real/` (git-ignored if they contain real names; keep a redacted copy that can be committed).
3. Write a short `docs/baseline.md`: what came out right, what was wrong (attendance, motions, movers/seconders, vote counts, action items, hallucinations), run time, and the computer used.
4. Stop and show Anthony the results before continuing. If quality is poor, fix the prompts first; the rest of this plan assumes the model is good enough.

Repeat the same check with `qwen3:4b` so we know whether 8 GB machines are realistic.

## 4. Architecture changes

### 4.1 Provider layer
Create one small interface that all minutes-generation code calls, e.g.:

```python
class ModelProvider(Protocol):
    def start(self) -> None: ...
    def generate_json(self, messages: list[dict], schema: dict, *, cancel: threading.Event) -> dict: ...
    def stop(self) -> None: ...
```

- `LlamaServerProvider`: the only provider in the MVP (Ollama was dropped on 15 Dec 2026; see section 2).
  Keep the interface small so another engine could be added later if ever needed.

### 4.2 Bundled llama-server
- Ship two llama.cpp Windows builds in the package: **Vulkan** (uses NVIDIA/AMD/Intel graphics) and **CPU**. Pin a specific llama.cpp release and record it in `THIRD_PARTY_LICENSES.md`.
- Start `llama-server.exe` as a hidden child process when the app needs it (no console window: `CREATE_NO_WINDOW`), and kill it when the app exits — including on crash (use a Windows Job Object so the child dies with the parent).
- Bind to **127.0.0.1 only**, on a free port chosen at runtime. Never 0.0.0.0.
- Pass `--jinja` and an explicit context size (`-c`) large enough for the transcript chunk size. Wait for `GET /health` before sending requests.
- Use the OpenAI-compatible `/v1/chat/completions` endpoint with a JSON-schema `response_format`, so the existing structured-output schemas still apply.
- Turn Qwen3 "thinking" off (chat-template kwarg `enable_thinking: false`), matching current behaviour.
- Cancel must stop generation immediately (abort the HTTP request; if needed, restart the server).
- Keep the server running while the app is open, so the second meeting starts quickly.

### 4.3 GPU/CPU selection
At first run, try the Vulkan build with a short test prompt. If it fails to start, crashes, or is slower than CPU, fall back to the CPU build. Save the choice. There is no setting to change it (no Advanced section, see section 2); if the graphics card later fails at start or part way through a meeting, switch to the CPU build automatically and save that.

### 4.4 Where files live
- The MSIX install folder is read-only. Settings, logs, and models go in the user's app-data folder (`%LOCALAPPDATA%\MeetingMinutes\...`; under MSIX this is redirected into the package's private storage and is removed on uninstall — that is the intended behaviour).
- Generated minutes go wherever the user chooses (default: Documents\Meeting Minutes). Never overwrite existing files (keep current behaviour).

## 5. First-run setup screen

A short guided flow, shown once (with a **Setup** button in the main window to run it again). Built in Step 4 (`setup_wizard.py`, `minutes/system_check.py`):

1. **Welcome**: one paragraph on what the app does and the privacy promise ("Your meetings never leave this computer. The only time the app goes online is to download the AI model once.").
2. **Computer check**: RAM (`psutil`), free disk (need ~5 GB free), Windows version. Every computer uses Qwen3 4B.
   - 8 GB or more → fine.
   - <8 GB → plain explanation that this computer is probably too small; allow continuing at the user's own risk.
3. **Model download**: progress bar with MB and time remaining; **resumable** (HTTP Range); verify the SHA-256 against a value pinned in the code; retry on failure. **"Load the model from a file…"** for organizations without internet on that computer is hidden under a collapsed **▸ Advanced** link on this page (decided 15 Dec 2026, so it doesn't confuse anyone); it explains which Hugging Face file to copy over and that other copies (e.g. Ollama's) won't work. The main window only offers the download.
4. **Engine test and speed test**: pick Vulkan or CPU (4.3); the winning test time gives a first time estimate (`eta.speed_from_test`), replaced by real timings after each meeting.
5. ~~Practice run~~: dropped from the MVP (decided 15 Dec 2026: it took 3–10 minutes and its only benefit, a speed figure, now comes from the engine test). The made-up sample meeting stays in the `examples` folder.
6. **Organization basics**: organization name (used in the minutes heading) and the meeting-types list (existing feature).

If the speed test shows the computer is very slow (estimate of more than ~45 minutes for a 1-hour meeting), say so plainly: a long meeting may take an hour or more, so plug in and leave the window open.

## 6. Everyday use (main window)

Keep the existing window and behaviour (Cancel, status line, optional "Show model activity", fields clearing after each meeting, editable meeting types, never overwrite), plus:

- **Drag-and-drop** for the transcript and agenda (e.g. `tkinterdnd2`; confirm it packages cleanly with PyInstaller, otherwise keep the file pickers only).
- **Accepted transcript formats**: .txt, .docx, .pdf (existing) **+ .vtt** (new, see 7).
- **Time estimate before starting**, from transcript length and the saved speed: "This meeting will take about 25 minutes on this computer. Plug in your laptop and leave this window open."
- **Progress**: "Part 3 of 8" plus time remaining, updated as it goes.
- **Keep the computer awake** during a run (`SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`), released when finished or cancelled.
- **When finished**: a Windows notification and sound ("Your minutes are ready"), and a button to open the file.
- **DRAFT marking**: every generated document has the header "DRAFT – subject to approval" on every page (not "board approval", since committees use the app too).
- **[to be confirmed]** highlighting stays as it is.

## 7. New feature: Teams/Zoom transcript import (.vtt)

- Parse WebVTT files from Microsoft Teams and Zoom:
  - Teams: speaker in voice tags, e.g. `<v Jane Smith>text</v>`.
  - Zoom: speaker as a prefix, e.g. `Jane Smith: text`.
- Drop timestamps and cue numbers; merge consecutive cues from the same speaker into one paragraph; output plain `Name: text` lines that feed the existing pipeline.
- Keep the first and last timestamps so the minutes can state the meeting's start and end time (as [to be confirmed] if unclear).
- Also accept the Teams **.docx** transcript download (speaker name + timestamp lines), if its format is easy to detect; otherwise treat it as plain .docx.
- Unit tests with small sample files for each format (write synthetic samples; do not commit real meetings).

## 8. New feature: in-camera handling

Boards often go "in camera" (closed session). The app always looks for in-camera sessions, and the user chooses how they are written up. *(Decided with Anthony, 15 Dec 2026; both settings are part of the MVP.)*

- **Detection** (always on):
  - Agenda items whose title contains "in camera", "in-camera", "closed session", or "confidential session".
  - In the transcript, phrases such as "move in camera", "go in camera", "move out of camera", "rise from in camera", "return to open session".
  - Detected sessions are listed in the log ("In-camera session found: 8:05–8:40 p.m."). If the boundaries are unclear, a yellow note is inserted: "[to be confirmed: an in-camera session may have occurred here; check what is included]".
- **Setting 1: "In-camera sessions" drop-down** in the main window, remembered between meetings. **Default: Brief.**
  - **Normal**: written like any other agenda item (discussion summary, motions, action items), with no warning.
  - **Brief**: the times the board moved in camera and returned (mover/seconder if stated), the **general topic** in a few words without confidential detail (e.g. "a personnel matter", "a property negotiation"), every **motion** (wording, mover, seconder, result) and every **action item** (task, person, due date). No discussion summary, no opinions or who said what, no names of people discussed or figures beyond what the motions and action items state.
  - **Motions only**: the times and the motions. Nothing else, not even action items.
- **Setting 2: "Put in-camera minutes in a separate document"** checkbox, remembered. **Default: off.**
  - Off: the in-camera section is in the regular minutes, written per Setting 1.
  - On: a second Word file, *In-camera minutes - (transcript name).docx*, marked **CONFIDENTIAL – IN CAMERA**. It has the same top part as the regular minutes (organization, meeting title, date, location, attendance, chair, recording secretary) and the in-camera section(s) written per Setting 1, plus the signature lines. The regular minutes then say only that the board moved in camera and returned to open session, with the times, plus any motion the chair reports out in open session.
- **Enforcement**: the in-camera part of the transcript is sent to the model (on this computer) with instructions matching the chosen level, and the result is checked in code so that Brief never has a discussion summary and Motions only has nothing but motions. When a separate document is made, no in-camera content goes in the regular minutes.
- Tests use made-up meetings with in-camera sessions (agenda item, transcript phrases, unclear boundaries) for each of the 3 × 2 combinations.

## 9. Errors, logs, support

- All error messages in plain language with a suggested next step (e.g. "The graphics card stopped working while making the minutes. From now on the app will use the processor instead. Click Generate minutes to try again.").
- Local log file in the app-data folder, rotated, **never containing meeting text**.
- "Create support report" button (in the About box, as there is no Advanced section): saves a .txt with app version, Windows version, RAM, CPU/GPU choice, model, speed test result, and the last error — no transcript or minutes content. The user emails it themselves; the app sends nothing.

## 10. Settings → Advanced

**Dropped** (15 Dec 2026, see section 2): there is no Advanced section. The engine choice is automatic, context size and words per part are fixed, "Show model activity" stays a checkbox in the main window, "load model from file" sits under ▸ Advanced on the setup window's AI model page, and the data folder is shown in the About box.

## 11. Packaging and Microsoft Store

1. **PyInstaller `--onedir`** build (not `--onefile`). Include both llama-server builds, the sample transcript/agenda, icons. Exclude models.
2. **MSIX package** (Windows SDK `makeappx`, or the MSIX Packaging Tool):
   - Desktop app with `runFullTrust`.
   - Identity, publisher and display name taken from Partner Center after the app name is reserved.
   - App icons and tile assets at the required sizes.
3. **Local testing**: sign with a self-signed test certificate, install on Anthony's PC, and confirm: launch, first-run download, engine start/stop, minutes generated, uninstall removes everything. Run the **Windows App Certification Kit**.
4. **Store submission prep** (Anthony does the account steps; Claude Code prepares the files):
   - Store description, short description, feature list (all leading with privacy: no cloud, no account, no uploads; see section 1), system requirements (Windows 10/11 64-bit, 8 GB RAM minimum, 16 GB recommended, ~5 GB free disk).
   - 4–6 screenshots from the real app.
   - **Privacy policy** page text (Anthony will host it): no data collection; the only network use is the model download from Hugging Face.
   - Age-rating questionnaire answers.
   - Note in the listing that the app is free and open source (AGPL-3.0) with a link to the repo.
5. Write `docs/release.md` with the exact build → package → submit steps so future releases are repeatable.

## 12. Documentation shipped with the MVP

- `README.md` (for developers and curious users): leads with the privacy promise, then what it is and how to build.
- ~~One-page printable quick-start guide (PDF)~~: dropped (Anthony, 16 Dec 2026). The website and README cover it.
- **"What the AI can get wrong"** note: always check attendance, motions, votes and names; treat every [to be confirmed] as a question for the chair; minutes are a draft until approved.
- Offline model instructions (which file to download and how to load it).

## 13. Testing

- Unit tests: VTT parsing, in-camera detection/removal, provider layer against the fake server, download resume and checksum, time estimate.
- Regression: the `tests/fixtures/` transcripts must still produce valid minutes after every prompt change.
- *(Dropped 16 Dec 2026: Anthony's PC and the Iris Xe laptop only; no quick-start guide. 1.1's hardware check was success criterion 9 of the audio plan, now archived as `docs/archive/SPEC-audio-input.md` (replaced 21 Dec 2026 by `docs/SPEC-vibe-transcripts.md`), on those two computers.)* ~~**Hardware check** before Store submission: at least three Windows laptops — one with no graphics card and 8 GB RAM, one ordinary 16 GB laptop, one with a graphics card. Record time per hour of meeting for each in `docs/hardware-results.md` and use the numbers in the quick-start guide.~~

## 14. Out of scope for the MVP

Recordings and speech-to-text *(1.1: handled through an outside app; see section 17)*, speaker separation, organization profile/board roster, source quotes on motions, separate in-camera minutes, cloud AI, Mac, French, custom templates/logos, direct-download installer, code signing outside the Store, in-app purchases.

## 15. Build order and checkpoints

Stop and check in with Anthony at the end of each step.

1. Step 0 baseline with real model (section 3).
2. New repo, licence, About box (2). No Ollama provider: Ollama is not in the MVP (see section 2).
3. Bundled llama-server provider, GPU/CPU fallback, file locations (4.2–4.4).
4. First-run setup screen (5).
5. Main-window additions: estimate, progress, keep-awake, notification, DRAFT header (6). *(DONE 15 Dec 2026: drag and drop with tkinterdnd2 0.7.0 (MIT; TkDND BSD-style), checked in the packaged app's self-test; length and time estimate shown as soon as a transcript is chosen, with the plug-in advice above 45 minutes; keep-awake for minutes and the model download; sound, plus a Windows notification and flashing taskbar button when the window is in the background; "DRAFT – subject to approval" in the page header of every page (worded for committees too). Names, acronyms and in-camera settings moved to a "More options..." window and Setup/About onto the Generate row, so the main window is about 610 px tall and fits 1366 x 768 screens; on shorter screens the activity log shrinks first.)*
6. VTT import (7) and in-camera handling (8). *(DONE 15 Dec 2026: Teams Word downloads (both formats) and VTT/SRT; in-camera detection, the three levels enforced in code, the separate confidential document, settings in the app, command line and test tool; tests for all six combinations. Caption files give times relative to the recording, not clock times, so start/end times still come from what is said.)*
7. Errors, logs, support report (9). No Advanced settings (10). *(DONE 15 Dec 2026: plain-language messages with a next step for every error the user can see (making minutes, model download, computer test); `logs/app.log` rotated at 1 MB x 3, events only, errors logged by type and code location without their message; engine log rotated at 2 MB; "Create support report..." in the About box, plus GitHub Issues and the support email; tests check that neither the log nor the report contains meeting content.)*
8. PyInstaller + MSIX packaging, local install test, WACK (11.1–11.3). *(DONE 15 Dec 2026: `tools/make_msix.py` and `packaging/AppxManifest.xml`; every push builds the Store package, installs a test-signed copy on GitHub's Windows machine, runs the self-test through it, checks its data folder and uninstall. Downloads: Store-package (for Partner Center) and Test-install. **Decision (Anthony, 15 Dec 2026): Microsoft Store only, no paid code-signing certificate**; the Store signs the package. See `docs/release.md`.)*
9. Docs and Store listing materials (11.4–12). *(DONE 15 Dec 2026: `docs/store-listing.md`; website and privacy policy in `site/`, published by the Website workflow once Pages is on; screenshots made on Windows by `tools/store_screenshots.py` in every build.)*
10. Hardware testing on three laptops (13), then Anthony submits to the Store. *(Decision 16 Dec 2026: no borrowed laptops; Anthony's PC and the Iris Xe laptop are enough for 1.0.)* *(Decision 15 Dec 2026: submit first; test the three laptops while Microsoft reviews it, and fix anything found in an update.)*

## 16. Things Claude Code needs from Anthony

- DONE: real meeting transcripts for Step 0 (tested on Anthony's PC only; nothing from them is kept in the repo).
- DONE: Partner Center account; "Board Meeting Minutes Maker" reserved. Anthony has several Microsoft accounts: the app is reserved under the Partner Center account **anthonyp@outlook.com**. Use that account for everything Store-related (submission, packaging identity, certification, listing). Product identity (for step 8):
  - Package/Identity/Name: `AnthonyPiscitelli.BoardMeetingMinutesMaker`
  - Package/Identity/Publisher: `CN=F6B7E1F5-75CA-4B73-B53D-B65180DD48DA`
  - Package/Properties/PublisherDisplayName: `Anthony Piscitelli`
  - Package Family Name: `AnthonyPiscitelli.BoardMeetingMinutesMaker_2ennej33sr94a`; Store ID: `9P09JFJ35TF7`
  - Package SID: `S-1-15-2-1795727929-4171173832-3285174727-2932801629-4011266731-805376875-605887012`
  - Checked against Partner Center (Product identity page) on 15 Dec 2026: all match. Store deep link and web URL become available once the app is live.
- DONE: recordings, French, a web version and the 8B model confirmed out of the MVP.
- DONE: app icon chosen (changed 15 Dec 2026 because D2 looked like a save icon: a tilted page of minutes with a gold padlock on a round blue background, #1D4ED8 and #FBBF24). Source `assets/icon.svg`; `assets/icon.ico` and PNGs for the window; Store tile sizes are made from the SVG in step 8.
- DONE: Anthony's PC has Intel graphics only (no separate card). It is the test machine for the Vulkan path on integrated graphics, the most common non-profit case; ~~a laptop with an NVIDIA/AMD card is still needed in step 10~~ (dropped 16 Dec 2026).
- DONE (15 Dec 2026): new repo `apiscitelli/board-meeting-minutes-maker` with one clean starting commit. TO DO: Anthony deletes the old
  `apiscitelli/meeting-minutes` repo (and withdraws the GitHub Support purge request, now not needed), makes the new repo public
  when ready, then switches on GitHub Pages for the privacy policy (step 9): Settings, Pages, Source "GitHub Actions".
  Anthony chose (15 Dec 2026) to make it public now; the whole history was scanned for real-meeting names first and was clean.
- Three borrowed test laptops: 8 GB with no graphics card, an ordinary 16 GB laptop, one with a graphics card (step 10).

## 17. Version 1.1: recordings through an outside app, and transcripts without names

Full delta: [SPEC-vibe-transcripts.md](SPEC-vibe-transcripts.md) (implemented December 2026). In short:

- The app still never reads audio. **Have a recording, not a transcript?** (under the Agenda box) explains
  how to transcribe it privately on your own computer, suggesting the free, open-source Vibe app as one
  option, with its download and GitHub links. The website's `recordings.html` has the full privacy steps.
- Transcripts without speaker names (plain sentences, or "Speaker 1", "Speaker 2") are recognised and
  joined into sentences; Vibe's timestamps are removed and never become meeting times.
- **Transcript options** (in Meeting details): Who attended, and naming each "Speaker N". For this meeting
  only: never saved, never logged.
- In a transcript without names, a mover, seconder, owner, chair or recorder is named only if the name is
  said (or typed); otherwise `[name?]`. The chair is `[name?]` unless the transcript says who chairs.
- Times nobody said are removed. A loop guard stops the AI repeating itself and keeps what it wrote before.
- "Minutes ready" warns to keep the transcript and recording private when the meeting had an in-camera part.
- The AI engine's extra memory cache is off (`--cache-ram 0`), for 8 GB laptops.
