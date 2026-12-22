# Tasks: Recordings through Vibe, and better minutes from transcripts without names (v1.1)

Plan: [plan.md](plan.md) · Spec: [../docs/SPEC-vibe-transcripts.md](../docs/SPEC-vibe-transcripts.md)
Draft: 21 Dec 2026, for Anthony's review. The built-in audio task list is archived in `tasks/archive/todo-audio.md`.

**Standing checks for every slice:**
- `python3 -m pytest -q` passes, and `python3 -m pyflakes` is clean on the files touched.
- Window tests run with `xvfb-run -a python3.12 -m pytest` (plain `pytest` skips them, and a skipped test doesn't count as passed).
- The Windows build on main stays green.
- Each slice is committed on its own. Ask Anthony before committing or pushing, unless he has said yes for the session.
- Only made-up meetings and recordings go in the repo. Never real Vibe output from a real meeting.

## Phase Q (done): Minutes quality
- [x] Q2–Q5 done; Store update 1.0.75.0 certified and live (Anthony, 21 Dec 2026).

## Phase 0: Set-up

- [x] **T0: Archive the audio plan, and get real Vibe files from a made-up recording** (S)
  - Acceptance:
    - **Done 21 Dec 2026:** the old spec, plan and task list are archived, and the new documents are in place (the two items below).
    - [x] `docs/SPEC-audio-input.md` → `docs/archive/SPEC-audio-input.md`; `tasks/plan.md` → `tasks/archive/plan-audio.md`; `tasks/todo.md` → `tasks/archive/todo-audio.md`. Each gets a first line: "Replaced on 21 Dec 2026 by the Vibe plan (docs/SPEC-vibe-transcripts.md). Kept for reference." Links inside them are fixed.
    - [x] The new spec, plan, task list and handoff go in their places, and `docs/vibe-guide.md` is added (draft website text).
    - [x] **Store description matches Partner Center:** in `docs/store-listing.md`, "built for non-profit boards and committees whose meetings…" becomes "built for non-profit boards whose meetings…" (Anthony removed "and committees" in Partner Center, 21 Dec 2026). Exact text:
      > Board Meeting Minutes Maker turns a meeting transcript into formal draft minutes, using an AI model that runs entirely on your own Windows computer. It was built for non-profit boards whose meetings include confidential matters: personnel, finances, members, clients. Nothing is uploaded, nothing is shared, and there is no account to create. After a one-time download of the AI model, it works with the internet turned off.
    - **A made-up recording, about 2 minutes:**
      - Made from the existing made-up `examples/sample_transcript.txt` (shortened), with a call to order at a time said aloud, one motion with mover and seconder said by name, one with the mover not named, an action item, and a short in-camera part.
      - Made with Piper and licence-safe voices: `en_GB-vctk` (CC BY 4.0), `en_US-joe` (CC0), `en_US-kristin` (public domain). Never lessac or libritts_r.
      - Committed as `examples/sample-recording.mp3`, under 2 MB, with its voices and licences in `examples/README.txt`. It is reused later for the Store certification notes.
      - ffmpeg is used only on the developer machine.
    - **Anthony runs it through Vibe 3.4.0** on his PC, following the draft guide, and saves:
      - .txt with default settings (to confirm the layout already measured from Anthony's own file);
      - .txt with timestamps on, if Vibe has that option;
      - .txt with speaker detection on;
      - .srt;
      - .docx.
      He sends the files, which are made up and safe to commit, to `tests/fixtures/vibe/`.
      - [x] Done 21 Dec 2026 (Vibe 3.4.0, Large v3 Turbo): recording, .txt, .txt with timestamps, .srt, .docx. Speaker detection gave no labels. See `tests/fixtures/vibe/README.txt`.
    - [x] (Done 21 Dec 2026; results at the top of `docs/vibe-guide.md`.) **While he is in Vibe, Anthony checks each setting name in the draft guide** (click-through questions, one at a time): which ones he found, and which were named differently or missing. The guide is corrected.
    - Plain steps for Anthony: where to download the clip (GitHub, the repo's `examples` folder), how to save each format in Vibe, how to send the files back (attach them in the chat).
  - Verify: the files open; `tests/fixtures/vibe/README.txt` says what each is, the Vibe version, and the settings used.
  - Files: `docs/archive/*`, `tasks/archive/*`, `docs/SPEC-vibe-transcripts.md`, `docs/vibe-guide.md`, `tasks/plan.md`, `tasks/todo.md`, `docs/HANDOFF.md`, `tools/make_sample_recording.py`, `examples/sample-recording.mp3`, `examples/README.txt`, `tests/fixtures/vibe/*`

## Phase 1: Better minutes from transcripts without names (pipeline and command line)

- [x] **T1: Test variants and a fresh baseline** (S)
  - Acceptance:
    - `tools/make_transcript_variants.py` writes, for each made-up meeting in `tests/fixtures/synthetic/`:
      - `<name>.unlabelled.txt`: labels removed and cut into Vibe-style pieces: about 5–10 words each, one per paragraph with blank lines between, often mid-sentence, a few starting with "- " at a change of speaker (the layout measured from Anthony's real Vibe file on 21 Dec; matched again to T0's files);
      - `<name>.speakers.txt`: each person replaced by a consistent `Speaker N`;
      - `<name>.timestamped.txt`: Vibe's timestamp format from T0.
    - Each variant gets a matching `<name>.<variant>.attendees.txt` taken from the answer key.
    - Output goes to `tests/fixtures/variants/`, committed. The script reruns from scratch with the same result.
    - The baseline tool treats `.unlabelled.`, `.speakers.` and `.timestamped.` files as meetings scored against the original key.
    - **Fresh real-AI baseline before any pipeline change:** labelled and all variants, saved in `docs/baseline-results/vibe-before/`.
  - Verify: `tests/test_baseline.py` extended; the before-report shows today's problems (e.g. invented movers in the unlabelled versions).
  - Files: `tools/make_transcript_variants.py`, `tests/fixtures/variants/*`, `tools/baseline.py`, `tests/test_baseline.py`, `docs/baseline-results/vibe-before/`
  - Depends on: T0

- [x] **T2: Detect transcripts without names, and fix the colon bug** (S)
  - Acceptance:
    - `transcripts.is_unlabelled()` as in the plan. Every labelled fixture is labelled; every unlabelled variant and T0's default Vibe .txt are unlabelled. `Speaker N`-only transcripts are their own case: labelled for who-said-what, but no names.
    - **Pieces joined into sentences** (`transcripts.join_pieces`, as in the plan) for unlabelled text, before anything else reads it.
    - `Settings.unlabelled` is set by the pipeline (and can be forced from the command line with `--unlabelled` for testing).
    - For unlabelled transcripts, `resolve_speaker_labels`, `tidy_speakers` and `detect_speakers` are skipped, and `checks._Lines(transcript, unlabelled=True)` never reads "Name: text".
  - Verify: unit tests: a motion split over three pieces ("I move that we" / "approve the budget" / "as presented.") is one line after joining and is found with its mover; a labelled transcript is unchanged by joining; "Okay everyone, it's 7:30, I move that we approve the budget" gives no speaker or mover "Okay everyone, it's 7"; "The motion reads: ..." and "Next item: ..." add nobody to Present or the names note; a Teams file with one or two speakers stays labelled. Labelled baseline unchanged.
  - Files: `minutes/transcripts.py`, `minutes/pipeline.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/__main__.py`, `tests/test_unlabelled.py`
  - Depends on: T1

- [x] **T3: Recording timestamps are never meeting times** (S)
  - Acceptance:
    - `transcripts.strip_timestamps()` as in the plan, called from `normalize_transcript` for every non-caption transcript, including .docx and .pdf text.
    - Times said in a sentence are kept.
  - Verify:
    - Unit tests for each format, and T0's real Vibe files.
    - "We're going in camera at 8:15" still gives 8:15.
    - A timestamped transcript with no spoken times gives `[time to be confirmed]` for in-camera times and `[to be confirmed]` for call to order and adjournment (in `tests/test_in_camera.py`).
    - Labelled fixtures without timestamps are byte-for-byte unchanged by `normalize_transcript`.
  - Files: `minutes/transcripts.py`, `tests/test_transcripts.py`, `tests/test_in_camera.py`
  - Depends on: T1

- [x] **T4: The `[name?]` rule** (S)
  - Acceptance:
    - A prompt rule for unlabelled transcripts (`prompts.py`): a name only when it is said; otherwise `[name?]`.
    - `checks.require_said_names()` runs after `checks.verify` for unlabelled transcripts, against the transcript only, and needs the full name (spelling variants allowed). Anything still blank becomes `[name?]` for unlabelled transcripts and stays `[to be confirmed]` for labelled ones.
    - `CHECKING_NOTE` gets the `[name?]` sentence. This text is shared, so the command line's output note matches.
  - Verify: unit tests: an invented mover gives `[name?]`; an owner named only in the agenda gives `[name?]`; "Maria Gonzalez" when only "Maria" was said gives `[name?]`; "moved by Maria Gonzalez" said aloud keeps it. Real-AI baseline: no invented names in any unlabelled variant; labelled scores don't drop.
  - Files: `minutes/prompts.py`, `minutes/checks.py`, `minutes/writer.py`, `minutes/pipeline.py`, `minutes_app.py`, `tests/test_name_rule.py`
  - Depends on: T2

- [x] **T5: "Who attended" in the pipeline** (S)
  - Acceptance:
    - `Settings.attendees` (not in `SAVED_FIELDS`). The typed list sets Present. Regrets and guests come from the transcript. A listed person heard sending regrets moves to Regrets. Speakers not on the list stay, marked `[to be confirmed]`.
    - Spelling fixes: `names.canonical`/`match_known` for two-word names; a new one-word fuzzy match (same first letter, similar spelling, exactly one match).
    - The typed list skips `check_attendance`.
    - No list, unlabelled: Present is `[to be confirmed]` plus names clearly said as present.
    - No list, labelled: today's behaviour.
    - `--attendees "A, B; C"` on the command line. The baseline tool reads `<name>.attendees.txt`, and `find_meetings` skips those files as meetings.
  - Verify: unit tests for each rule: Marie → Maria, Jon → John, no change when two listed names are equally close, the empty list. Real-AI baseline with and without lists.
  - Files: `minutes/pipeline.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/writer.py`, `minutes/__main__.py`, `tools/baseline.py`, `tests/test_attendees.py`, `tests/test_baseline.py`
  - Depends on: T1

- [x] **T6: "Speaker 1" naming, and unnamed speakers kept as "Speaker N"** (S)
  - Acceptance:
    - `Settings.speaker_names` is applied as a label replacement before `resolve_speaker_labels`.
    - `pipeline.speaker_label_summary(transcript)` returns, for each `Speaker N`: how often it spoke, the first words of its first line, and the suggested name from `resolve_speaker_labels`. The app (T7a) uses it.
    - Unnamed `Speaker N` is kept as mover, seconder or owner when the line clearly supports it (`lines.supports_near`), and never appears in Present. The writer adds "Some speakers were not named in the transcript (Speaker 1–4)." under attendance when any are left.
    - `--speaker "Speaker 1=Maria Lopez"` on the command line (repeatable).
  - Verify: unit tests. `.speakers.` variants: with all names typed, names match the labelled run; with none, movers are "Speaker N" or `[name?]`, never an invented name.
  - Files: `minutes/pipeline.py`, `minutes/checks.py`, `minutes/names.py`, `minutes/writer.py`, `minutes/__main__.py`, `tests/test_speaker_names.py`
  - Depends on: T4, T5

### Checkpoint A: show Anthony (shown 22 Dec 2026; Anthony: start Phase 2, chair as [name?] unless stated, cap the engine's memory cache)
- [x] For one made-up meeting: the minutes from the labelled transcript, the unlabelled one (with and without Who attended), and the Speaker N one (with and without names), side by side, plus a short score table against `vibe-before`.
- [x] Minutes from T0's real Vibe .txt.
- [x] Plain pass/fail lines for spec criteria 1–6.

## Phase 2: The app

- [x] **T7a: Transcript options button and window** (S)
  - Acceptance:
    - A **Transcript options...** button next to More options, with a summary ("5 attendees, 2 speakers named" or "None set").
    - The window has Who attended (comma/semicolon box with the helper note). When the picked transcript has `Speaker N` labels, it shows Who is who? rows (label, times spoken, first words, name box prefilled with suggestions; Who attended names offered in a dropdown).
    - Both fields are emptied in `_clear_meeting_fields` and when a different transcript is picked (speaker names only). Neither is in `SAVED_FIELDS`.
    - Typed names never reach the log or the support report.
  - Verify: xvfb tests: fields empty after saving and after restart; rows appear only for `Speaker N` transcripts; sentinel names never in `app.log`. Screenshot.
  - Files: `minutes_app.py`, `tests/test_app_transcript_options.py`
  - Depends on: T5, T6

- [x] **T7b: "Have a recording?" help window** (S)
  - Acceptance:
    - The link-button under the Transcript box and the window text from the spec. The text lives in `minutes/messages.py`.
    - **Full privacy steps** opens the website page with `webbrowser.open`, only when clicked. The links are clickable and copyable.
    - The file picker's tooltip/hint mentions .txt from Vibe or similar apps.
  - Verify: xvfb test that the window has the Vibe download link, the "may change" note, the GitHub link and the "only a suggestion" line; `webbrowser.open` is mocked and called only on click. Screenshot.
  - Files: `minutes_app.py`, `minutes/messages.py`, `tests/test_app_transcript_options.py`
  - Depends on: T7a

- [x] **T7c: Done message: in-camera warning** (S)
  - Acceptance:
    - `generate_minutes` reports whether an in-camera session was found.
    - The "Minutes ready" message adds the spec's warning only then.
  - Verify: xvfb tests with and without an in-camera session.
  - Files: `minutes/pipeline.py`, `minutes_app.py`, `tests/test_app_transcript_options.py`, `tests/test_in_camera.py`
  - Depends on: T7a

- [x] **T7d: File check accepts Vibe transcripts** (S)
  - Acceptance:
    - `file_check` doesn't flag T0's Vibe files or the unlabelled variants as "not a transcript". It still flags agendas and minutes as today.
  - Verify: `tests/test_file_check.py` with the new fixtures.
  - Files: `minutes/file_check.py`, `tests/test_file_check.py`
  - Depends on: T1

### Checkpoint B: Anthony tries it
- [x] Screenshots of Transcript options and Have a recording?.
- [ ] Anthony downloads the normal test build from GitHub (the latest green "Windows build", Artifacts) and makes minutes from his own Vibe transcript of `examples/sample-recording.mp3`. If he wants, he also tries a real meeting on his own computer. Nothing from it comes back to the repo; he only tells us what looked wrong, in general terms.
- [ ] Click-through questions about anything that needs his choice.

## Phase 3: Ship

- [x] **T8: Website page and public wording** (S)
  - Acceptance:
    - `site/recordings.html` from `docs/vibe-guide.md`, as corrected in T0, with a "last checked" date and Vibe version. Linked from `site/index.html` and the README.
    - README, `site/index.html`, `site/privacy.html` and the About box get the spec's one-line "Have a recording?" sentence. The privacy policy says the app never sends recordings or transcripts anywhere, and that other apps have their own policies.
    - The "only time the app goes online" wording stays true and unchanged.
    - Website and README changes publish on push, so push them only once Anthony approves the wording.
  - Verify: read-through; the Pages workflow passes; links work.
  - Files: `site/recordings.html`, `site/index.html`, `site/privacy.html`, `README.md`, `minutes_app.py`
  - Depends on: Checkpoint B

- [x] **T9: Store texts** (S)
  - Acceptance:
    - Start from the description as it is in Partner Center (ask Anthony whether he has changed it since 21 Dec). Keep his wording; add 1.1 text only where needed, and he approves any change to the description itself.
    - `docs/store-listing.md`: the "how it works" steps mention transcribing a recording with an offline app such as Vibe; a 1.1 "What's new" (better minutes from transcripts without names, Who attended, speaker naming, Have a recording? help); search terms ("recording", "transcript without names").
    - Certification notes point to `examples/sample-recording.mp3` and its Vibe transcript.
    - A "Transcript options" screenshot in `tools/store_screenshots.py`.
    - Anthony approves the final wording.
  - Files: `docs/store-listing.md`, `tools/store_screenshots.py`, `examples/`
  - Depends on: T8

- [x] **T10: Version 1.1 and release** (S)
  - Acceptance:
    - Version bumped to 1.1 in `minutes/__init__.py`. Store versions become `1.1.<run number>.0`; `docs/release.md` says so.
    - The spec is folded into `MVP_SPEC.md` (the "Recordings and speech-to-text" deferred item is updated: handled through an outside app), and the delta is marked implemented.
    - `docs/HANDOFF.md` updated.
  - Verify: the Store package is built from the final commit; the self-test passes.
  - Files: `minutes/__init__.py`, `docs/release.md`, `docs/MVP_SPEC.md`, `docs/SPEC-vibe-transcripts.md`, `docs/HANDOFF.md`
  - Depends on: T9

### Checkpoint C: release
- [ ] Every success criterion in the spec checked off.
- [x] Anthony uploads the package to Partner Center. (1.1.110.0, submitted 22 Dec 2026.)
