# qwen3:8b from Ollama, scored on the seven made-up meetings (29 Dec 2026)

No meeting content: only scores and short check names, from made-up meetings. Model file
`sha256-a3de86cd1c13...` from Ollama's registry, opened directly by the app's engine (b13304, processor only,
4 cores). One run of each meeting. The built-in scores are the recorded Checkpoint A run of 22 Dec 2026, not a
new run.

| Meeting | qwen3:8b | Built-in Qwen3 4B | Time, qwen3:8b |
|---|---|---|---|
| agm_june | 47/48 (98%) | 46/48 (96%) | 8:04 |
| board_october | 70/73 (96%) | 61/68 (90%) | 19:04 |
| finance_committee | 21/25 (84%) | 21/24 (88%) | 7:51 |
| garden_board | 27/28 (96%) | 25/28 (89%) | 7:40 |
| seniors_sensitive | 39/39 (100%) | 39/39 (100%) | 12:08 |
| soccer_incamera | 32/34 (94%) | 34/35 (97%) | 10:30 |
| zoom_board | 40/41 (98%) | 43/43 (100%) | 8:21 |
| **All** | **276/288 (95.8%)** | **269/285 (94.4%)** | |

The target was within 3 points of the built-in model: met. The difference is small enough to be run-to-run
variation, so this shows "about as good", not "better".

## What went wrong

### agm_june (with agenda): 98%
- Nothing in the minutes that must not be there (Speaker 5)

### board_october (with agenda): 96%
- Motion found: Table the fee waiver motion
- Motion agenda heading: Website redesign up to $9,000
- Action owner: Sign website contract
- 1 action item(s) not in the answer key (extras, split-up or duplicate items; see details.md)

### finance_committee (no agenda): 84%
- Action owner: Draft budget by Jan 15
- Action owner: Draft audit RFP by end of November
- Present or guest: Jennifer
- Nothing in the minutes that must not be there (Speaker 4)

### garden_board (no agenda): 96%
- Action found: Ask neighbour about donated compost (unclear: should be marked to confirm)

### seniors_sensitive (with agenda): 100%
- Nothing: every check passed.
- 1 action item(s) not in the answer key (extras, split-up or duplicate items; see details.md)

### soccer_incamera (no agenda): 94%
- Action found: Place the uniform order
- Action found: Book the community centre
- 2 motion(s) not in the answer key (duplicates or possible inventions; see details.md)

### zoom_board (no agenda): 98%
- No more than 4 action items (no invented ones) (5 found)
- 2 action item(s) not in the answer key (extras, split-up or duplicate items; see details.md)
