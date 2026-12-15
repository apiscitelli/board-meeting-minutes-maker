# Step 0 baseline: Qwen3 4B vs 8B

Date: 14 December 2026. The first run is the starting point; the fixes made afterwards and a re-run of both models are compared below.

## What was tested

- **Meetings**: three made-up meetings of a fictional charity (the Maplewood Literacy Society), each with an answer key. They are in `tests/fixtures/synthetic/`. The AGM and the board meeting were each run twice, once with their agenda and once without.
  - an AGM (849 words)
  - a board meeting (2,038 words, with an amendment, a tabled motion and an in-camera session)
  - a finance committee meeting (722 words, no agenda)
- **Models**: Qwen3 4B and 8B (Q4_K_M, from Qwen's official Hugging Face repositories, with checksums verified). They ran in llama.cpp's `llama-server`, the engine the finished app will bundle.
- **Computer**: a cloud machine with a 4-core CPU, 16 GB of RAM and no graphics card. This is slower than most office PCs and laptops, so read the times as a worst case.
- **Scoring**: points for each motion found, with the right mover, seconder and result; each action item found, with the right owner; attendance; date and times; and no "Speaker 3"-type labels. Full reports are in `docs/baseline-results/qwen3-4b/` and `qwen3-8b/`. `report.md` has no meeting content; `details.md` does.

## Results: before and after the fixes

Scores below use the current scorer, which also checks that each motion sits under the right agenda heading. "Before" is the original run rescored with that check; the models' answers were not changed.

| Meeting | 4B before | 4B after | 8B before | 8B after |
|---|---|---|---|---|
| AGM, with agenda | 88% (8:30) | **98%** (7:16) | 77% (9:46) | **94%** (12:38) |
| AGM, no agenda | 88% (5:22) | **97%** (6:20) | 85% (14:21) | **95%** (12:12) |
| Board, with agenda | 79% (11:02) | **92%** (10:53) | 91% (24:37) | **94%** (27:26) |
| Board, no agenda | 98% (11:06) | 88% (8:17) | 99% (21:44) | 94% (20:11) |
| Finance committee | 83% (2:28) | 78% (2:29) | 83% (6:36) | **91%** (6:07) |
| **Total time** | 38 min | 35 min | 77 min | 79 min |

Reports: `docs/baseline-results/qwen3-4b/` and `qwen3-8b/` (before), `docs/baseline-results/after-fixes/` (after). `report.md` has no meeting content; `details.md` does.

Notes:
- The 8B "after" run started before the last fix (filing under agenda sub-items such as "5.1") was in, so it still lost 4 heading points on the board meeting. The 4B "after" run had it and missed only one heading.
- Results vary from run to run. A first 4B run after the fixes scored 98 / 95 / 87 / 90 / 83%. The board-without-agenda and finance dips are mostly that variation: the model left an owner blank or missed a motion. Owners left blank show as [to be confirmed], which is the safe failure.
- [to be confirmed] now appears where it should, 1–5 times per meeting for 4B, instead of the model guessing.

## What we learned (first run)

**8B is more thorough on long meetings,** finding more action items and procedural motions.

**8B is about twice as slow.** On this CPU-only computer it took 10–17 minutes per 1,000 words, against 3–10 for 4B. The bundled engine's graphics-card support (Vulkan) matters a lot. The spec's plan (8B for 16 GB of RAM or more, 4B for 8–16 GB) still looks right, but real office-PC speeds need checking in Step 0B.

**Both models invented rather than admitting gaps:** "Speaker 3"-type seconders, almost no [to be confirmed], and the transcript's title date used as the meeting date.

Two points in the first version of this document were wrong and are withdrawn. First names only ("Sam", "Jennifer") match the answer key, because the transcript never gives surnames. And headings without an agenda start at 2 because the app adds "Call to Order" as item 1.

## What was fixed

1. **Agenda filing.** The model can now only choose real agenda numbers (or "Other"). A sub-item missing from the agenda falls back to its parent, and content filed under a parent moves to the sub-item whose title it matches.
2. **Hallucination guards.**
   - Instructions: leave a field empty when unsure, since a wrong name or figure is worse than a blank. Empty fields print as [to be confirmed].
   - Code checks against the transcript after the model runs:
     - Movers and seconders need evidence in the transcript (a "move"/"second" line by or naming them). "Speaker N" labels are resolved to names where the transcript makes it clear, otherwise blanked.
     - Owners, chair and recorder must appear in the transcript.
     - Figures not found in the transcript or agenda get "[check figure]" (for example "November 30" when the meeting said "end of November").
     - A meeting date not supported by the transcript is blanked.
3. **Missed action items.** The instructions now ask for every action item, including small follow-ups. 4B found 5 instead of 1 on the board meeting with its agenda.
4. **Meeting date.** The agenda's date now wins.
5. **Attendance.** Only people who spoke, or who are named in an attendance line, are listed as present.
6. **Procedural motions and amendments** are now asked for explicitly.
7. **Scoring** now checks agenda headings.

## Still not right

- Adeyemi, a guest at the AGM, is missed by both models.
- One "Speaker 6" label survived in the 8B AGM minutes. It was a speaker the code couldn't name with confidence.
- Call-to-order time and recording secretary are missed in the finance meeting, where the chair says "I'll write up the notes myself".
- 4B occasionally misses a motion in the long board meeting without an agenda (run-to-run variation).

None of these invent information; they are things left out. That is the safer kind of error, and the [to be confirmed] marks show the reader where to look. Real transcripts in Step 0B will show which of these matter in practice.

## Real-meeting fixes (15 December 2026)

Testing with real video-call transcripts on the owner's own computer showed problems the made-up meetings had missed: messy speaker names, far too many "action items", blank vote results, vague headings, duplicate motions and garbled figures. Nothing from those meetings is in this repository. All fixes are general rules for any organization.

What changed:
1. **Zoom / Teams / Meet transcripts** (.vtt and similar) are read directly.
2. **Speaker names are tidied**: phone and device names ("Sam's iPhone"), login names, status tags like "(FT)", and near-duplicate spellings are merged into one person.
3. **Action items** come from a separate short pass over each part of the transcript. Each must quote the words where someone took the task on, and the quote is checked against the transcript. Procedural "tasks" (second the motion, adjourn, confirm quorum, pause the recording) and restated motions are dropped; passing a decision on to another body is kept.
4. **Vote results**: a show-of-hands majority counts as Carried; elections and acclamations are recorded as Elected or Acclaimed.
5. **Headings without an agenda** name the actual subject, longer meetings get more of them, housekeeping and audio problems get none, and vague headings go last.
6. **Motions** are filed under the agenda item they name, and the same motion recorded twice is merged.
7. **Impossible amounts** (e.g. "340.25 cents") are marked [check figure].
8. **Names and terms list**: an optional field (or `terms.txt` for the baseline tool) with spellings the transcript gets wrong.
9. **Time left**: the app now estimates the time remaining from this computer's past speed, refreshed every 30 seconds.

A fourth made-up meeting, `zoom_board.vtt`, copies common video-call patterns (device names, FT/PT tags, show-of-hands votes, an election).

### Qwen3 4B results after the real-meeting fixes

| Meeting | Before these fixes | After | Action items found | Time |
|---|---|---|---|---|
| AGM, with agenda | 98% | **96%** | 1 of 1 | 7:57 |
| AGM, no agenda | 97% | **95%** | 1 of 1 | 6:15 |
| Board, with agenda | 92% | **96%** | 7 of 7 | 15:25 |
| Board, no agenda | 88% | **94%** | 6 of 7 | 13:42 |
| Finance committee | 78% | **88%** | 4 of 4 | 5:03 |
| Zoom-style board (new) | n/a | **95%** | 3 of 3 | 4:35 |

Report: `docs/baseline-results/real-world-fixes/qwen3-4b/`. Small drops on the AGM are run-to-run variation (one mover, one heading). The extra time on the board meeting is the separate action-item pass, about 2 to 4 minutes per meeting on this computer.

Still missed: the tabled fee-waiver motion, AGM guest Adeyemi, the finance meeting's call-to-order time, recording secretary and one action owner, and two headings in the Zoom meeting that the answer key expects as separate topics. All are omissions, not invented details.

## Remaining-miss fixes (15 December 2026)

Generic fixes for the misses left after the real-meeting fixes:
- **Movers and seconders** must be shown saying "I move" / "I'll second" (or be named doing so) close to where the meeting dealt with that motion. A chair asking "is there a motion?" no longer counts. A blank mover is filled from a clear statement about that motion; a seconder of a different motion is dropped.
- **Tabled motions**: the motion that was tabled is recorded too, with result "Tabled", in the mover's own words.
- **Recording secretary and call-to-order time** are taken from plain statements at the start ("Omar is taking the minutes", "I'll write up the notes myself", "it's five past twelve, let's start").
- **Action owners**: when the quote is someone saying "I'll do it", that person is the owner.
- **Agenda filing** ignores words shared by several agenda titles.
- **Elections and appointments** get their own heading in minutes written without an agenda.
- **Names and Acronyms** are separate boxes in the app, kept for future meetings, each with an Edit... window; Ollama settings moved under Advanced.
- Answer-key and scorer corrections: a staff member who was only thanked is not an AGM attendee; "Acclaimed" and "Elected" count as passed.

| Meeting | Before | After | Time |
|---|---|---|---|
| AGM, with agenda | 96% | 94% | 8:05 |
| AGM, no agenda | 95% | **100%** | 5:58 |
| Board, with agenda | 96% | **97%** | 15:07 |
| Board, no agenda | 94% | **99%** | 15:01 |
| Finance committee | 88% | **96%** | 4:39 |
| Zoom-style board | 95% | **100%** | 5:11 |

Report: `docs/baseline-results/remaining-fixes/qwen3-4b/`. The AGM dip is the model leaving out the directors' acclamation in that run (it recorded it in earlier runs). Still missed: two motion headings in the board meeting with its agenda (the website item added during the meeting, and the in-camera report-out), one action owner in each of the board (no agenda) and finance meetings. The finance owner rule above was added after this run.

## Next steps (waiting for your review)

1. DONE: fixes made and both models re-run (above).
2. DONE: Step 0B with real transcripts, and the fixes above.
3. **Re-run Step 0B** with the new code and the same real transcripts; you run `run_baseline_windows.bat` on your PC with real Otter transcripts and share only `report.md`, which has no meeting content. That gives real speeds and real-world problems.
4. Then on to Step 2 of the spec.
