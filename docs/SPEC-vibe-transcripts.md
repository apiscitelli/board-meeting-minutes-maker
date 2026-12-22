# Spec Delta: Recordings through Vibe, and better minutes from transcripts without names — V1.1

Status: **implemented (22 Dec 2026)** in version 1.1; folded into [MVP_SPEC.md](MVP_SPEC.md) section 17.
Replaces: [archive/SPEC-audio-input.md](archive/SPEC-audio-input.md) (built-in speech-to-text, approved 16 Dec 2026, **dropped 21 Dec 2026**).
Original spec: [MVP_SPEC.md](MVP_SPEC.md). This delta covers only what changes. Everything else is inherited unchanged: privacy, licence, Store-only, no Advanced section, in-camera rules, English only, Qwen3 4B only.

## Objective

Many small boards have no Teams or Zoom transcript. Someone records the meeting on a phone or handheld recorder. Version 1.1 does **not** turn audio into text itself. Instead:

1. The app tells people with a recording how to get a transcript **privately, on their own computer**, and suggests the free, open-source app **Vibe** as one way to do it.
2. The app makes much better minutes from the kind of transcript Vibe produces: plain sentences with **no names**, or labels like "Speaker 1" in place of names.

User story: *As a volunteer secretary with a recording from my phone, I click "Have a recording?", follow the steps to transcribe it privately in Vibe, load the .txt here, type who attended, and get draft minutes that never invent a name.*

Why: building speech-to-text into the app (the old 1.1 plan) meant a speech engine, a graphics-card build, an audio decoder, a 0.6 GB model download and a lot of testing. Vibe already does this offline, for free, and saves .txt, .docx, .srt and .vtt files, which the app already reads.

## Decisions (Anthony, 21 Dec 2026)

| Topic | Decision |
|---|---|
| Built-in audio | **Dropped.** The old spec, plan and task list move to `docs/archive/` and `tasks/archive/`, marked "replaced on 21 Dec 2026", in case the idea comes back. |
| Recommending Vibe | **A short note in the app, with the full steps on the website.** The note has a direct link to Vibe's download page (saying it may have moved), a link to Vibe's GitHub page, and says Vibe is **only a suggestion**: any transcription app that runs on the computer works. The full privacy steps are on a page of the app's website, so they can be corrected when Vibe changes, without a Store update. |
| Transcripts without names | Any transcript with no speaker names is treated as **unlabelled**, so a phrase like "it's 7:30" or "The motion reads:" is never read as a person. |
| `[name?]` | For unlabelled transcripts, a name is used only when it is **said out loud** in the transcript (in full). Otherwise the minutes say `[name?]`, highlighted in yellow and explained in the checking note. |
| "Speaker 1" labels | **Optional naming** in a new **Transcript options** button: "Who is Speaker 1?". Speakers the user doesn't name stay **"Speaker 1", "Speaker 2"** in the minutes. |
| Where the new settings go | A new button, **Transcript options...**, next to **More options...**. It holds "Who attended" and speaker naming. Both are for **this meeting only**: they aren't remembered, and they are emptied after the minutes are saved. |
| Who attended | **Kept** from the old plan, for every kind of transcript. |
| Timestamps | The app **ignores recording timestamps** in every transcript (.txt, .docx, .srt, .vtt), so they never become meeting times. The instructions also say "save as plain text, timestamps off". |
| In-camera | The "Minutes ready" message **warns** when an in-camera part was found: the transcript and the recording hold the closed discussion word for word and shouldn't be shared. No "cleaned transcript" option. |
| Release | **No hidden feature switch.** Almost nobody else has the app yet, so the work is built and tested on main and sent as **one Store update, version 1.1**, after Anthony has tried it. |
| Store status | 1.0.75.0 is certified and live (Anthony, 21 Dec 2026). |

## Current behaviour (checked in the code, 21 Dec 2026)

- The Transcript box accepts .txt, .md, .docx, .pdf, .vtt and .srt (`minutes/readers.py`).
- `transcripts.normalize_transcript` turns Otter-style "Name  0:03" headers and .vtt/.srt captions into `Name: text` lines, and removes caption timing lines.
- `checks.resolve_speaker_labels` replaces "Speaker 3" with a name when the transcript makes it clear ("Thanks, Sam."). `names.tidy_speakers` and `pipeline.detect_speakers` read **any** short phrase before a colon as a speaker label. In a transcript with no names, "Okay everyone, it's 7:30, I move…" can make "Okay everyone, it's 7" a speaker or mover (found in the 20 Dec review).
- `checks.verify` checks names against the transcript **plus the agenda**, and one matching word is enough. Generic labels ("Speaker 2") are blanked and come out as `[to be confirmed]`.
- `incamera._TIME` reads any "h:mm" in the text as a possible in-camera time, so a leftover timestamp such as "[0:45:00]" can become a meeting time.
- There is no attendance box. Attendance comes only from the transcript (`checks.check_attendance`).
- The "Minutes ready" message shows `CHECKING_NOTE` (`minutes_app.py`). It says nothing about the transcript holding in-camera discussion.

## What Vibe's plain text looks like

What a real Vibe .txt looks like (Anthony's own short interview, default settings, measured 21 Dec 2026; only its layout is recorded, never its words): plain text, **no timestamps and no speaker labels**. It is short pieces of about 5–10 words (about 50 characters), **one piece per paragraph with a blank line between**. About half the pieces stop mid-sentence and about a quarter start with a lowercase word, so a sentence is often split across two or three pieces. A few pieces start with "- " (whisper uses this for a change of speaker, so it is a possible hint, not a name). Today's `normalize_transcript` leaves it unchanged, and the file check raises no concern.

## New behaviour

### 1. "Have a recording?" note in the app
- A small **Have a recording?** link-button under the Transcript box opens a short window (works offline):

  > **Have a recording, not a transcript?**
  > This app makes minutes from a transcript. To turn a recording into a transcript privately, on your own computer, you can use a free transcription app. One we suggest is **Vibe** (free, open source, works offline).
  >
  > - Download Vibe: https://thewh1teagle.github.io/vibe/ (this address may change; if it doesn't work, use the GitHub page below)
  > - Vibe on GitHub: https://github.com/thewh1teagle/vibe
  >
  > For privacy, in Vibe: **turn off "Anonymous analytics"**, **leave "Claude API key" blank and never use a summary feature** (it sends the transcript to an online AI), and turn off **"Save projects"**. Save the transcript as **plain text (.txt) with timestamps off**, then load it here.
  >
  > Vibe is only a suggestion. It is made by someone else, and we can't control its updates. Any transcription app that runs on your computer will work.
  >
  > [Full privacy steps (website)]  [Close]

- **Full privacy steps** opens the website page in the user's browser. Nothing is sent by the app itself. The link is the only new web link in the app.
- The window's text is checked by a test, so the links and the "only a suggestion" line can't be lost by mistake.

### 2. The website page: "Turning a recording into a transcript, privately"
- New page `site/recordings.html`, linked from the home page and the README.
- It has the full step-by-step guide (draft in [vibe-guide.md](vibe-guide.md)): install safely, download the speech model once, settings to turn off, features not to use, where to keep files, protect the laptop, the optional offline/firewall steps, and how to check it worked.
- It says plainly that the steps come from Vibe's published policy and source code, not an independent audit, that Vibe is a third-party app whose settings can change, and gives the date the steps were last checked.
- It says other offline transcription apps work too, and that **online** transcription services break the app's privacy promise.

### 3. Transcripts without names (unlabelled)
- **Pieces joined into sentences first.** For unlabelled text, blank lines between pieces are removed and a piece is joined to the one before when that one doesn't end a sentence (. ? !) or this one starts lowercase. A leading "- " is removed from the text but kept as a possible change of speaker. The result is one sentence per line, which the in-camera finder and the mover/seconder search (line by line) need. Labelled transcripts are not touched.
- A transcript is **unlabelled** when no speaker name appears as a repeated "Name:" line start. The rule: after `normalize_transcript`, fewer than 2 distinct labels each used at least 2 times, ignoring `Speaker N` labels. The exact threshold is tuned on the test transcripts (T2) and documented in the code.
- For unlabelled transcripts, `checks.resolve_speaker_labels`, `names.tidy_speakers` and `pipeline.detect_speakers` are skipped, and `checks._Lines` gets a flag so no line is read as "Name: text".
- Transcripts with real speaker names (Teams, Zoom, Otter) keep today's behaviour.

### 4. The `[name?]` rule
- A prompt rule for unlabelled transcripts: use a person's name for a mover, seconder, action-item owner, chair or recorder **only** when the name is said in the transcript; otherwise write `[name?]`.
- The code checks this. After `checks.verify` (which keeps trying to recover a name that was actually said), a new check, for unlabelled transcripts only, compares each mover, seconder, owner, chair and recorder with the **transcript only** (never the agenda). If the **full** name was not said (a close spelling counts), it is replaced with `[name?]`.
- The Who attended list only corrects the spelling of a name that was said. It never makes an unsaid name stand.
- `writer._add_text` already highlights any `[...]` in yellow. `CHECKING_NOTE` adds: "`[name?]` means the transcript didn't say who it was."

### 5. "Speaker 1" labels
- If the transcript has `Speaker N` labels (Vibe's speaker option, Otter's unnamed speakers), Transcript options shows **Who is who? (optional)**: one row per label, with how often each spoke and the first few words of its first line, to help recognise the person, plus a box for a name. The Who attended names are offered as suggestions.
- A typed name replaces that label everywhere before the minutes are made. A blank keeps the label.
- Labels the app can already work out from the transcript (`resolve_speaker_labels`, e.g. "Thanks, Sam.") are filled in as suggestions the user can change or clear.
- An unnamed label is used in the minutes as **"Speaker 2"** when the transcript clearly shows that speaker moved, seconded or took an action (today it is blanked to `[to be confirmed]`). "Speaker N" is never listed as an attendee. If speakers stay unnamed, the minutes add one line under attendance: "Some speakers were not named in the transcript (Speaker 1–4)."
- `Speaker N` labels don't count as names for the unlabelled rule. A transcript whose only labels are `Speaker N` uses the label-aware path for who said what, and the `[name?]` rule for names.

### 6. Who attended
- In **Transcript options**: "Who attended (optional)", a comma- or semicolon-separated box, with a note: "Today's attendance. For spellings to use at every meeting, use Names in More options."
- The summary next to the button shows what is set ("5 attendees, 2 speakers named"), so it isn't forgotten.
- It is not remembered between meetings, and it is emptied after the minutes are saved.
- The typed list sets who was **Present**. Regrets and guests still come from the transcript. A listed person heard sending regrets moves to Regrets. Speakers who aren't on the list stay and are marked `[to be confirmed]`.
- Close misspellings of listed names in the minutes are corrected (two-word names with `names.canonical`/`match_known`; a new one-word fuzzy match: same first letter, similar spelling, and only when exactly one listed person matches).
- The typed list skips the `checks.check_attendance` filter, which would drop listed people who never spoke.
- No list typed, unlabelled transcript: Present is `[to be confirmed]`, plus any names clearly said as present. No list typed, labelled transcript: today's behaviour.

### 7. Timestamps never become meeting times
- `transcripts.normalize_transcript` removes recording timestamps from every transcript before anything else reads it: timestamp-only lines, leading timestamps ("[00:01:02] text", "00:01:02.500 --> 00:01:05.000 text", "(0:15)"), and the exact formats Vibe writes (found in T0). Caption files already lose their timing lines.
- Times **said aloud** ("we're going in camera at 8:15", "it's seven thirty") still count.
- A test runs every timestamped test transcript and checks that no timestamp appears as a call-to-order, in-camera or adjournment time.

### 8. In-camera warning in the done message
- If an in-camera session was found, the "Minutes ready" message adds: "This meeting had an in-camera (confidential) part. Your transcript and recording hold that discussion word for word: keep them private and don't send them out with the open minutes."
- No change to how in-camera minutes are written.

### 9. Wording and privacy
- The app's privacy promise doesn't change: the app itself still goes online only to download its AI model. The "Have a recording?" window and the website page say Vibe is a separate app with its own settings.
- README, website home page, privacy policy, Store listing and About box add one line: "Have a recording? Turn it into a transcript on your own computer (for example with the free Vibe app), then load it here." The privacy policy says the app never sends recordings or transcripts anywhere, and that other apps have their own privacy policies.

## Success criteria

1. **Unlabelled transcripts:** made-up unlabelled versions of the four test meetings (no names, cut into short pieces as Vibe writes them) produce minutes with the expected motions and action items. With the Who attended list typed, the score (existing baseline tool and answer keys) is reported next to the labelled score. Motions and action items (not names) are no more than 10 points below the labelled version.
2. **No invented names:** in every unlabelled test transcript, every mover, seconder, owner, chair and recorder is either a name said in full in the transcript or `[name?]` (unit tests and baseline runs).
3. **The colon bug is gone:** "Okay everyone, it's 7:30, I move…", "The motion reads:" and "Next item:" never create a speaker, attendee or mover.
4. **Timestamps:** no timestamp from a .txt, .srt or .vtt test transcript (including real Vibe output from T0) becomes a meeting time.
5. **Speaker labels:** with names typed for Speaker 1–N, the minutes match the labelled version's names. With none typed, movers shown in the transcript appear as "Speaker N", never as an invented name, and "Speaker N" never appears in Present.
6. **Labelled transcripts unchanged:** the real-AI baseline on today's labelled test meetings doesn't drop.
7. **In-camera:** the done-message warning appears when, and only when, an in-camera session was found.
8. **Help note:** the "Have a recording?" window has the download link, the "may have moved" note, the GitHub link and the "only a suggestion" line (test). The website page passes the Pages workflow.
9. Nothing in logs or the support report contains transcript text or typed names (existing tests extended to the new fields).
10. The packaged app's self-test still passes on CI.

## Boundaries (deltas only)

- **Always:** only made-up meetings and recordings in the repo. Real Vibe output from a real meeting is never committed: T0 uses a made-up recording.
- **Ask first:** recommending a different app; adding anything that opens a web page other than the app's own website and Vibe's two links; bringing back built-in speech-to-text.
- **Never:** send a recording or transcript anywhere; recommend an online transcription service; tell users Vibe is audited or guaranteed private.

## Out of scope

- Built-in speech-to-text (archived plan).
- A "transcript without the in-camera part" file.
- Editing the transcript inside the app.
- Telling apart unnamed speakers in a transcript with no labels at all (the app can't know who is speaking).

## Risks

| Risk | Mitigation |
|---|---|
| Vibe changes its settings, website or download address | Full steps live on the website and say when they were last checked; the in-app note keeps only the essentials and says the address may change, with the GitHub link as a fallback. Re-check at each 1.x release. |
| Vibe stops being maintained | The note says it is only a suggestion; any offline transcription app works. |
| Users ask Anthony for help with Vibe | The website page is the help. It says which questions belong to Vibe's GitHub page. |
| Windows SmartScreen warning when installing Vibe | The website explains it and says to download only from the official links. |
| Unlabelled minutes are weaker (more `[name?]`) | Who attended and speaker naming; the checking note explains `[name?]`. |
| Vibe's .txt format isn't what we expect | Default .txt layout already measured on a real file (above). T0 gets made-up files for the other formats (timestamps on, speaker labels, .srt, .docx) before parsing code is written. |

## Open questions

- None for now. T0 may raise one: if Vibe's settings names differ from the draft guide, the guide is corrected, and Anthony approves the final wording in T9.
