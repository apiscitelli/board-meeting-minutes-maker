# Before any 1.1 pipeline change (T1, 21-22 Dec 2026)

Real AI (Qwen3 4B Q4_K_M, llama-server b13304, `-np 1 -c 16384`, 4-core Linux, CPU only), code at
commit 749a3c9. All meetings are made up. `labelled/` = today's test meetings (3 of them with their
agenda); `variants/` = the test versions from `tools/make_transcript_variants.py`, no agenda, no
Who attended list. Scored with `tools/baseline.py` against the original answer keys.

| Version | Average score | Range |
|---|---|---|
| Labelled (today's transcripts) | 95% | 89-100% |
| Unlabelled (no names, short pieces) | 59% | 46-71% |
| Speaker N labels | 60% | 49-82% |
| Timestamped (no names, long paragraphs) | 59% | 46-74% |

The labelled runs had an agenda for 3 meetings and the variants had none, so part of the gap is the agenda.

What goes wrong today without names (see `variants/report.md` and `details.md`):
- **Movers and seconders are almost all blank** (`[to be confirmed]`): of 81 motions, 5 kept a mover and 11 a seconder,
  all names said aloud in the meeting.
- **Wrong chair:** the chair is often someone else mentioned early (garden: Theo, not Marta; seniors:
  Kwame, not Ruth; soccer: Daniel, not Priya; October board: Jennifer).
- **Present** is short or empty (for example garden_board.unlabelled lists 3 of 5), so most attendance
  points are lost. Who attended (T5) targets this.
- **Recording timestamps did not become meeting times** in these runs: call-to-order and adjournment
  times came from what was said. Some call-to-order times were missed.
- No case of the colon bug ("it's 7:30" as a person) showed up here, because the variants have no
  "Name:" lines; T2's unit tests cover it.
