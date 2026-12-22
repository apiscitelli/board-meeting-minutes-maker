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

## Transcripts without names

Results to follow (with and without the Who attended lists).
