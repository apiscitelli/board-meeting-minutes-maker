# Checkpoint A: test runs with the real AI (Qwen3 4B)

These reports have no meeting content: only scores and short check names, from made-up meetings.

## Normal transcripts (with names): did T4–T6 change anything?

Code: T4–T6, the review fixes, and the fix for replies that repeat themselves.

| Meeting | Score | Before (T2 run) |
|---|---|---|
| agm_june | 46/48 (96%) | 98% |
| board_october | 61/68 (90%) | 89–91% |
| finance_committee | 21/24 (88%) | 88–92% |
| garden_board | 25/28 (89%) | 89–93% |
| seniors_sensitive | 39/39 (100%) | 100% |
| soccer_incamera | 34/35 (97%) | 94–97% |
| zoom_board | 43/43 (100%) | 98–100% |
| **All** | **269/285 (94.4%)** | 273/288 (94.8%) |

The scores hold. The prompts for transcripts with names are unchanged by T4–T6.

### The October meeting and replies that repeat themselves

In the first run, board_october scored 21/42 (50%, `labelled-part1-report.md`): the AI wrote the
first part of the minutes, then repeated the last agenda item (7.2) until it hit the length cap,
twice, so the app skipped the whole part. Three more captured tries looped at the same place,
including one with llama.cpp's DRY sampler, which discourages repeats.

Fix: the app now stops a reply as soon as a long block repeats three times, keeps the complete part
(exact repeats dropped), and warns the user to check that part. The rerun on the fixed code scored
61/68 (90%, `labelled-october-rerun-report.md`).

## Transcripts without names, with the Who attended list (`variants-with-lists-before-fix-report.md`)

| Version | Before 1.1 (`vibe-before`) | With the list |
|---|---|---|
| No names, short pieces | 59% | 67% |
| Speaker N labels | 60% | 68% |
| No names, timestamps | 59% | 69% |

Every one of the 21 versions scored the same or better. Spec criteria checked on these runs:
1. Motions and action items found: 96% / 88% / 96% against 91% for labelled (one zoom_board.speakers run missed 2 of 7).
2. No mover, seconder, owner, chair or recorder was a name the transcript didn't say (or the list didn't give).
4. Every call-to-order and adjournment time came from what was said; no recording timestamp was used.
5. With speaker names typed (garden_board), the names match the labelled minutes; "Speaker N" never in Present.

Two problems found in these runs, both fixed afterwards (commits 3a2d30b, 17be055):
- The AI wrote "7:22" for "seven twenty". A meeting time nobody said is now left out (replayed on all
  saved runs: 4 wrong times removed, all 89 correct ones kept).
- With the list, the AI copied full names from it ("Lena Petrova" where "Lena" was said) and the
  [name?] rule removed them, losing the recorder and the action owners. A listed name now counts when
  part of it is said. garden_board with the list: 61% -> 79% (no names), 68% -> 86% (Speaker N).

The full rerun of all 21 versions was not finished: the cloud machine stops background jobs when the
session is idle, and Anthony chose (23 Dec 2026) not to keep a session busy for about 20 hours. The
scores above are the last full measurement.

Quick check after the summary fixes (commits 1c3bc13 and 959d67d, 23 Dec 2026), real AI:
- board_october.speakers with the Who attended list: 62%; Present had all six full names.
- seniors_sensitive (labelled, with agenda): 100%.
- Anthony's 2-minute Vibe file with the list: Present correct; no invented names.
- No item summary repeated itself in any of the three (it had in 6 of 20 later paragraphs before).
