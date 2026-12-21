# Plan: Minutes quality improvements (next phase, before audio)

Status: **Q2 to Q5 built and committed on 17 Dec 2026** (Anthony: build all four, then one test build and one Store update together with the changes already on main). Q1 skipped. Final real-model baseline run done 17 Dec 2026 (Qwen3 4B, results in `docs/baseline-results/q2-q5/report.md`): AGM 98%, October board 88% (its transcript and answer key grew since the last saved run, so not directly comparable; the misses are the same kind as before: action owners and a tabled motion), finance committee 92% (was 78%), garden 89%, Zoom board 100%, new in-camera meeting with no agenda 97% (nothing confidential leaked into the open minutes; separate in-camera document correct), new sensitive-matters meeting 100% (all six flagged, no false flags). Fix from the run: in-camera times said in words are now recorded.
This phase comes **before** version 1.1 (originally the audio plan, now archived in `tasks/archive/`; 1.1 is now the Vibe plan in `tasks/plan.md`, `tasks/todo.md`), and ships as a 1.0.x
Store update together with the changes already on main (desktop shortcut, Pin to Start, checking note,
acronyms).

Source of the ideas: the board-minutes skill (Apache-2.0). Only ideas are borrowed; all wording is our own,
so nothing is added to THIRD_PARTY_LICENSES.md.

## Already in the app (not part of this phase)

- Signature lines: Chair and Recording Secretary, each with a date line (`minutes/writer.py`).
- Action items table with task, owner and due date, plus `[to be confirmed]` for missing values.
- `[to be confirmed]` for anything the transcript doesn't support; DRAFT on every page; neutral past tense;
  motions with mover, seconder and result; agreements without a motion recorded as decisions; quorum;
  in-camera handling.

## Not adopted (too much reasoning for a small local model, or extra documents to manage)

Mapping "Speaker 1" to real people, calendar lookups, quorum at every vote, arrivals and departures,
a separate review memo.

## How every item is built (incremental slices)

Each item is built in thin slices. After every slice: `python3 -m pytest -q` passes, `python3 -m pyflakes`
is clean on touched files, and the slice is committed on its own. Only made-up meetings are used
(`tests/fixtures/synthetic`, the Riverside example); nothing from real meetings.

The final slice of every item is a **baseline run** with the real model:
`python tools/baseline.py tests/fixtures/synthetic`. The overall score must not drop, and the item's own
check must pass. Safe default: when the code is unsure, it adds a review note instead of changing the
minutes.

Order: Q2, Q3, Q4, Q5 (Q1 skipped).

---

## Q1: "Received" vs "approved" (S) - SKIPPED (Anthony, 17 Dec 2026)

Reports are "received for information"; budgets, plans and policies are "approved" only when a motion
approved them.

- **Slice 1:** a prompt rule in `minutes/prompts.py`, plus a test that the rule is in the prompt.
- **Slice 2:** a code check. If a summary says something was "approved" but its section has no carried
  motion, the minutes change it to "received" or add a review note. *(Ask Anthony which.)*
- **Slice 3:** a made-up report-only item in a test meeting, then a baseline run.

**Done when:** no "approved" without a carried motion in any test meeting, and the score holds.

## Q2: Flag agreements made without a formal motion (S)

- **Slice 1:** the writer adds a short review note after each decision that had no motion, e.g.
  "[check: agreed without a formal motion]". It counts in the "Minutes ready" review total like
  `[to be confirmed]`. **Decided:** the note goes in the minutes, worded as above, and counts in the review total.
- **Slice 2:** tests (a decision gets the note; a motion doesn't); in-camera documents follow the same
  rule.
- **Slice 3:** a baseline run.

**Done when:** every motion-less decision in the test meetings is flagged, with no false flags on motions.

## Q3: Conflict of interest declarations (M)

- **Slice 1:** add a `conflicts` list to the model's answer format (who, which item, whether they left
  or didn't vote, a short quote) and to the `Minutes` data. Write prompt instructions. Tests use a fake
  model answer.
- **Slice 2:** the code check. The declarant must be named in the transcript and the quote must match
  (`quote_supported`). Unsupported entries are dropped or flagged, so nothing is made up.
- **Slice 3:** the writer adds a "Declarations of Conflict of Interest" section after the call to order.
  **Decided:** "None were declared." only if the chair asked for declarations; otherwise the section is left out. The in-camera document includes conflicts for in-camera items.
- **Slice 4:** add a conflict (with the director leaving the room) to one made-up test meeting and its
  answer key, add scoring to `tools/baseline.py`, then a baseline run.

**Done when:** the declaration is captured in the test meeting, no conflicts are invented in the others,
and the score holds.

## Q4: Keep the motion wording exact (M)

When a motion is read out ("I move that…", "THAT the board…"), the minutes should use the words that were
said, not a paraphrase.

- **Slice 1:** find the motion sentences in the transcript ("move that", "moved that", "motion that",
  "be it resolved"), with unit tests including garbled transcripts.
- **Slice 2:** match each minuted motion to the closest spoken one (the existing word-overlap helpers).
  On a clear match, use the spoken wording, tidied: filler words removed, capital letter, ending period.
  On an unclear match, keep the AI's wording. **Decided:** unclear matches keep the AI's wording with no note.
- **Slice 3 (as built):** amendments. In a section where an amendment was moved, the read-out wording isn't used at all
  (it may be from before the amendment). Adding "(as amended)" automatically was left out as too risky.
- **Slice 4:** a baseline run. The motion score must not drop. Compare readability on two test meetings
  and show Anthony before and after.

**Done when:** read-out motions match the transcript in the test meetings, and nothing gets worse.

## Q5: Flag sensitive matters discussed in open session (M)

- **Slice 1:** a word-list detector, like in-camera detection, for personnel, a named staff member's pay
  or discipline, lawsuits, legal advice, lawyers, harassment, health and personal information. Includes
  tests for false alarms ("legal name", "staff appreciation").
- **Slice 2:** for an open-session section that hits, add a review note "[check: sensitive matter,
  should this have been in camera?]", counted in the review total. Never move or delete text.
  **Decided:** watch for staff matters (a named person's pay, discipline, performance, hiring, firing), legal (lawsuits, legal advice, lawyers, settlements) and personal information (health, address, harassment complaints).
- **Slice 3:** a sensitive item in a made-up test meeting, then a baseline run that confirms no false
  flags in the other meetings.

**Done when:** the sensitive item is flagged, the other test meetings have no flags, and no minutes text
is changed.

---

## Checkpoint: release as a 1.0.x update

- [ ] Every item Anthony approved is done, and the baseline score holds or improves.
- [ ] The Windows build is green; a test build goes to Anthony's PC.
- [ ] README, website and `docs/store-listing.md` "What's new" are updated, privacy first.
- [ ] Anthony uploads the Store package in Partner Center.
- [x] Then version 1.1: replaced on 21 Dec 2026 by the Vibe plan, `tasks/todo.md`.
