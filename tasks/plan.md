# Implementation Plan: Recordings through Vibe, and better minutes from transcripts without names (v1.1)

Source spec: [docs/SPEC-vibe-transcripts.md](../docs/SPEC-vibe-transcripts.md)
Task list: [tasks/todo.md](todo.md)
Draft: 21 Dec 2026, for Anthony's review. Replaces the built-in audio plan, which is kept in `tasks/archive/plan-audio.md`.

## Overview

The app no longer turns audio into text. People with a recording are pointed to an offline transcription app (Vibe is suggested), and the app gets better at transcripts that have no names. The work is mostly in the existing pipeline (`transcripts.py`, `checks.py`, `names.py`, `pipeline.py`), plus one new button and window in the app, a help window, and a website page.

**Release.** No feature switch (Anthony, 21 Dec 2026). Almost nobody else uses the app yet, so the work is built on main in thin slices and sent as one Store update (1.1) after Anthony has tried the test build. If an urgent 1.0 fix is needed meanwhile, it ships with whatever 1.1 work is finished. Every slice keeps the tests green and the labelled baseline scores up, so main is always fit to ship.

## What carries over from the archived audio plan

These parts of the old plan were about transcripts, not audio, and are still needed (the 20 Dec review checked them against the code):
- Unlabelled text: skip `resolve_speaker_labels`, `tidy_speakers` and `detect_speakers`, and add a flag to `checks._Lines` (old T5a). Now for **every** transcript without names, not only app recordings.
- The full-name check against the transcript only, never the agenda (old T5a).
- Who attended: `Settings.attendees`, the one-word fuzzy match, skipping `check_attendance` for the typed list, the no-list rules, `--attendees` on the command line, `<name>.attendees.txt` in the baseline tool (old T6).
- Timestamps never read as meeting times (old T5c), widened from the app's own markers to any recording timestamp.
- Emptying per-meeting fields in `_clear_meeting_fields` (old T7c).
- Real-AI baseline runs before and after anything that changes what the AI writes.

Dropped with the audio: whisper.cpp, the Vulkan build, mfdecode, the speech model, the speed kit, the preview build, Piper test audio (except one short made-up clip for T0), and the feature switch.

## Architecture decisions

- **Joining pieces into sentences** (`transcripts.join_pieces(text)`): Vibe's default .txt is short pieces, one per paragraph, often split mid-sentence (see the spec). For unlabelled text only, it drops blank lines, joins a piece to the previous one when the previous doesn't end with . ? ! or this one starts lowercase, and strips a leading "- " (recorded as a possible speaker change for `_Lines`). Runs before the in-camera finder, because `incamera.split` and `_Lines.find_mover` work line by line, and a motion split across three lines is easy to miss.
- **Unlabelled detection** (`transcripts.is_unlabelled(text)`): runs after `normalize_transcript`. A label counts as a name if it is used at the start of at least 2 lines, isn't `Speaker N`/`Unknown Speaker`, and passes `names.clean_name`. Fewer than 2 such names means unlabelled. Tuned on the test variants (T1) so every labelled test meeting stays labelled. `Settings.unlabelled` carries the result into the pipeline, so one decision drives every step.
- **Speaker naming** (`Settings.speaker_names: dict[str, str]`): applied as a plain label replacement before `resolve_speaker_labels`, so typed names win over guesses. Suggestions shown in the app come from `resolve_speaker_labels` run on its own. For generic labels left unnamed, `checks.keep_name`/`keep_motion_name` stop blanking `Speaker N` when the line clearly supports it (`lines.supports_near`), and `merge_names`/attendance keep excluding them. The writer adds the "Some speakers were not named" line.
- **`[name?]`**: a new `checks.require_said_names(minutes, transcript)` runs after `checks.verify` when `settings.unlabelled` is true. It compares each person field with the transcript only, and needs every word of the name (spelling variants through `names.match_known`). Blanks become `writer.NAME_UNKNOWN = "[name?]"` for unlabelled transcripts, and stay `[to be confirmed]` otherwise.
- **Who attended** (`Settings.attendees: list[str]`): not in `MeetingInfo` and not in `SAVED_FIELDS`. It sets Present after extraction, skipping `check_attendance`. The regrets move and the spelling fixes go through `names.canonical` plus a new `names.match_one_word(name, listed)`.
- **Timestamps** (`transcripts.strip_timestamps`): called inside `normalize_transcript` for non-caption text. It removes timestamp-only lines and leading timestamps in the common forms (`[00:01:02]`, `00:01:02`, `(0:15)`, `[00:00:01.000 --> 00:00:04.000]`), plus whatever Vibe actually writes (T0). It never touches times inside a sentence, so "at 8:15" still works. Otter-style "Name  0:03" headers are handled before it, as today.
- **App** (`minutes_app.py`):
  - The **Transcript options...** button sits next to More options, with a summary label like `more_summary`.
  - Its window has Who attended, plus Who is who? rows when the loaded transcript has `Speaker N` labels.
  - A **Have a recording?** link-button under the Transcript box opens the help window. Its text is in `minutes/messages.py`, so tests can check it.
  - The website link is opened with `webbrowser.open`, and only when clicked.
- **Done message**: `generate_minutes` returns whether an in-camera session was found (today `detection` is a local variable). The app adds the warning sentence. `CHECKING_NOTE` adds the `[name?]` sentence.
- **Test data, all made up:**
  - `tools/make_transcript_variants.py` makes, from each `tests/fixtures/synthetic/*.txt`: an unlabelled version (labels removed, cut into Vibe-style pieces), a `Speaker N` version, and a timestamped version.
  - The variants go in `tests/fixtures/variants/` (committed, small), with matching `.attendees.txt` files.
  - The answer keys are reused.
  - T0 adds real Vibe output from one short made-up recording.

## How each task is built

Thin slices (incremental-implementation skill): implement, test, check, commit, then the next.
- After every slice: `python3 -m pytest -q` passes, `pyflakes` is clean on the files touched, window tests run with `xvfb-run -a python3.12 -m pytest`, and the Windows build on main stays green.
- Anything that changes what the AI writes ends with a real-AI baseline run (labelled and unlabelled), with `llama-server -np 1 -c 16384` on Linux.
- Push straight to main. Ask Anthony before anything on GitHub, unless he has said yes for the session.
- Checkpoints with Anthony: something he can see or try, a plain pass/fail line, and questions in a click-through window, one at a time.

## Dependency graph

```
T0 archive + real Vibe samples (Anthony)
 └─ T1 test variants + fresh baseline
     ├─ T2 unlabelled detection + colon fix ─┬─ T4 [name?] rule ─────────┐
     ├─ T3 timestamps ignored               │                           │
     └─ T5 Who attended (pipeline, CLI) ────┴─ T6 Speaker N naming ─────┴─ Checkpoint A
                                                                             │
                     T7a Transcript options window ─ T7b Have a recording? ─ T7c done message
                                                                             │
                                                                       Checkpoint B (test build)
                                                                             │
                                                         T8 website + wording ─ T9 Store texts ─ T10 release 1.1
```

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Vibe's .txt or label format differs from what we expect | High | The default .txt layout is measured from Anthony's real file (layout only). T0 gets made-up files for the other formats before parsing code is written. |
| Unlabelled detection misfires on a labelled transcript (e.g. a Teams file with one speaker) | High | Tuned on every labelled fixture; the labelled baseline must not drop; edge-case unit tests (one speaker, two speakers). |
| `[name?]` everywhere makes minutes look worse | Med | Who attended corrects spellings; names said aloud are kept; the checking note explains it. |
| Keeping "Speaker 2" as a mover looks odd to readers | Low | Anthony's choice (21 Dec). The minutes add one line explaining unnamed speakers. |
| Timestamp stripping eats real text | Med | Only line-leading or line-only timestamps; tests with "at 8:15" in a sentence. |
| Vibe website or settings change | Med | Steps on the website with a "last checked" line; in-app note kept short; GitHub link as fallback. |
| Shipping half-done work in an urgent 1.0 fix | Low | Accepted (few users). Main is kept shippable by the standing checks. |

## Open questions

None. T0 may produce a wording question about Vibe's settings, asked then.
