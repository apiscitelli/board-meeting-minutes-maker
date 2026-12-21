> **Replaced on 21 Dec 2026** by the Vibe plan ([docs/SPEC-vibe-transcripts.md](../SPEC-vibe-transcripts.md)). Nothing here was built. Kept for reference.

# Spec Delta: Minutes from an audio recording — V1.1

Status: approved (Anthony, 16 Dec 2026). Revised 17 Dec 2026 after a verified review, and on 20 Dec 2026 to match how the code really reads names and times; Anthony's decisions are unchanged except where marked 17 Dec.

Original spec: [MVP_SPEC.md](../MVP_SPEC.md). This delta covers only what changes; everything else (privacy, licence, Store-only, no Advanced section, in-camera rules, English only) is inherited unchanged.

## Objective

Many small boards don't have a Teams/Zoom transcript; someone puts a phone or a handheld recorder on the table. Version 1.1 lets the user pick **an audio recording** (or several files from one meeting) instead of a transcript. The app turns the speech into text **on the computer** and then makes the minutes exactly as it does today.

This promotes the MVP's deferred item "Recordings and speech-to-text" (MVP_SPEC §14). Speaker separation stays deferred.

**Privacy stays the headline.** The recording is never uploaded. Speech-to-text runs offline with a bundled engine. The only new network use is a one-time download of the speech model, which the user starts and which sends nothing about the meeting.

User story: *As a volunteer secretary with a recording from my phone, I drag the file onto the app, click Generate minutes, walk away, and come back to draft minutes plus a text transcript I can check, without anything leaving my laptop.*

## Decisions (Anthony, 16 Dec 2026)

| Topic | Decision |
|---|---|
| Delivery | **Same app, optional add-on.** The speech model is downloaded the first time someone picks an audio file, never for transcript-only users. One Store listing. |
| Names | **No voice detection (speaker separation).** One recorder can't tell who is speaking. The AI uses a name only when it is said out loud ("moved by Maria", "thank you, John") and checks it against the attendance list. Otherwise it writes `[name?]`, which is highlighted in yellow like `[to be confirmed]` and explained in the checking note. |
| Speed vs accuracy | **Accuracy first.** Use the larger, more accurate speech model. Walk-away runs are fine; show the time estimate up front, as today. |
| Attendance | **New optional "Who attended" field for both recordings and typed transcripts.** |
| Transcript | **Saved as a .txt next to the minutes** (`Transcript - <minutes name>.txt`), on the computer only. It can be loaded again later as a normal transcript without redoing the audio. |
| Formats | **Phone voice memos** and **handheld recorders**: whatever Windows' built-in decoder (Media Foundation) can read, at least .m4a, .mp3 and .wav. **No bundled ffmpeg.** A file Windows can't decode (some Android .amr/.3gp) gets a plain message suggesting the recorder's or phone's "share as .mp3" option. **Several files from one meeting** are joined in order. Video files are not in 1.1. |
| In-camera | **Same detection and settings as transcripts** (separate document, Normal/Brief/Motions only), **plus** a warning when the saved transcript would contain an in-camera part. The warning lets the user save the full transcript (**default**), save it without the in-camera part, or not save it. |

## Current behaviour

- The Files box accepts a transcript (.txt, .docx, .vtt, .srt, Teams Word) and an optional agenda.
- Setup downloads one model (Qwen3 4B, about 2.5 GB) and tests the graphics card and processor with llama-server.
- The minutes step expects `Name: text` lines. Unlabelled text works, but movers and seconders often come out as `[to be confirmed]`.

## New behaviour

### 1. Picking a recording
- The Transcript box (and drag and drop) also accept audio files Windows can decode: .m4a, .mp3, .wav, and also .wma, .aac, .3gp and .amr where Windows reads them. The box label becomes **"Transcript or recording"**.
- A file Windows can't decode gets: *"Windows can't read this recording format. Most recorders and phones can share or export it as .mp3: try that."*
- **Several files**: picking or dropping several audio files at once treats them as one meeting. They are sorted by file name, number-aware (2 before 10), which is how recorders and phones number them (e.g. ZOOM0001, ZOOM0002, "New Recording 2"), and shown as "3 recordings, 2 h 05 min". A small **"Order..."** button shows each file's date and length, so a file from another day stands out, and lets the user change the order.
- The length estimate uses the recording's real duration (read from the file), so it is shown as soon as the file is picked.
- A document dropped together with recordings is taken as the agenda. Mixing a transcript with recordings, or two or more documents with no clear agenda, gives a plain message explaining what is allowed.

### 2. First audio use: speech model download
- The first time a recording is picked and the speech model isn't installed, the app says: *"To turn recordings into text on this computer, the app needs a one-time download of the speech model (about 0.6 GB). Your recording is never uploaded."* It offers **Download now** and **Cancel**.
- The download works like the AI model download: it resumes, is checked against a fixed SHA-256 and shows progress. It is listed in Setup and in the About box (with its size and location) and is removed on uninstall.
- Model: **Whisper large-v3-turbo, q5_0** (about 574 MB) from the official whisper.cpp model repo on Hugging Face (MIT licence), English forced. Speed is measured early on Anthony's PC and the Iris Xe laptop (17 Dec). If it's too slow, the fallback is chosen from those measurements (medium is about the same size and not reliably faster; small is 190 MB but less accurate; only multilingual files, so the other-language warning keeps working), and Anthony is asked first. Either change is made in a release, not as a user setting.
- On the Setup page, the speech model is optional ("only needed for recordings") and never blocks Setup. Under ▸ Advanced there, the user can load it from a file, the same way as the AI model.
- Every place that says the AI model download is the only time the app goes online is reworded (in the app behind the switch; on the website and README after 1.1 is certified).

### 3. Turning speech into text
- Bundled **whisper.cpp** (`whisper-cli.exe`, MIT) is pinned to a b-numbered release and checked by SHA-256 in `tools/fetch_engine.py`, like llama-server. It uses the same graphics-card-then-processor choice: Vulkan first, then the processor. whisper.cpp publishes no Windows Vulkan build, so the Vulkan build is made on GitHub from the same pinned source (Anthony, 17 Dec). The minutes AI and whisper never run at the same time, to save memory.
- The audio is decoded to 16 kHz mono on the computer with **Windows' built-in Media Foundation** (no bundled ffmpeg).
- Progress shows two stages: **"Turning the recording into text (step 1 of 2)"**, then the existing minutes steps. Each stage has a time estimate, one overall estimate is shown, and Cancel works in both stages.
- Output is one sentence per line. The saved transcript also has timestamps every few minutes (`[0:15:00]`) to help the secretary check it. They are kept out of the minutes step and are never used as meeting times, also when a saved transcript is loaded again later: meeting times come only from times said aloud.
- After the speech step, if almost no speech was found (fewer than about 20 words per minute of audio), the app stops with a plain message ("Very little speech was found in this recording. Is it the right file?") and keeps the transcript. If the recording seems to be mostly in another language, a warning says version 1.1 is made for English recordings; the user can continue.
- The decoded audio and the speech engine's working files are kept in the app's data folder and deleted as soon as the speech step ends, whether it succeeded, was cancelled or failed. Free disk space is checked first.
- The existing transcript clean-up and agenda matching then run on this text, which is always treated as unlabelled: no line is read as "Name: text", so a phrase such as "The motion reads:" never becomes a speaker.

### 4. Names without speaker labels
- **New optional field** in Meeting details: **"Who attended (optional)"**, a comma- or semicolon-separated box, with a short note: "Who attended: today's attendance. Names (More options): spellings to use every time." It is not remembered between meetings, because attendance changes. **It is used for typed transcripts too**: it fills in the attendance list and helps correct misspelled names.
- The prompt rule for unlabelled transcripts is: use a person's name for a mover, seconder, action-item owner or attendee **only** when the name is said in the recording; otherwise write `[name?]`.
- The code checks this. Any mover, seconder, owner, chair or recorder whose full name doesn't appear in the transcript text (allowing for spelling variants; the agenda doesn't count) is replaced with `[name?]`.
- Attendance in the minutes: the typed list sets who was present. Regrets and guests still come from the recording or transcript, and a listed person heard sending regrets moves to Regrets. For typed transcripts, speakers not on the list are kept and marked `[to be confirmed]`. For a recording with no list typed, attendance is `[to be confirmed]`, plus any names clearly said as present. Typed transcripts with no list keep today's behaviour. The `[name?]` rule likewise applies only to text from a recording, including a saved transcript loaded again.
- Names and acronyms already saved in More options are passed to the speech engine as a hint, so they are spelled correctly.

### 5. Saving the transcript
- After the minutes are saved, the transcript is saved beside them as `Transcript - <minutes name>.txt` (it never overwrites an existing file; it adds " (2)") and listed in the "done" message, with an Open button. The done message also says how long turning the recording into text took, and its checking note explains `[name?]`.
- If an in-camera session was found, a dialog appears first: **"The transcript includes an in-camera (confidential) part."** It says that the full transcript holds the closed discussion word for word and shouldn't be sent out with the open minutes, and offers **Save full transcript** (selected by default), **Save without the in-camera part**, and **Don't save the transcript**.
- If the user cancels or something fails after the speech step, the transcript made so far is kept in a temporary file in the app's data folder. **Generate minutes** can then reuse it without redoing the audio. That file is deleted after a successful run, when a different recording is picked, or after 7 days, and it is never included in the support report.

### 6. Privacy wording
- README, website, privacy policy, Store listing and About box add: *"Recordings are turned into text on your computer too. Your audio is never uploaded."* The privacy policy adds the speech model download (Hugging Face, sends nothing about meetings).

## Success criteria

1. A made-up 20-minute test recording (.m4a, .mp3 and .wav versions, all decoded by Windows) produces minutes with the expected motions and action items. It's scored with the existing baseline tool against an answer key, with no worse than 10 points below the same meeting given as a typed transcript. A "room" copy of the same recording (echo, background noise) is scored too and reported, but it is not a pass/fail gate.
2. Two .mp3 files from one meeting give the same result as the joined file.
3. A mover or seconder whose name is never said comes out as `[name?]`, never as an invented name (checked in code by a unit test and in the test recording).
4. In-camera: the test recording with a closed session works in all six setting combinations, the same as transcripts today, including a recording where the recorder was stopped for the in-camera part. The saved-transcript dialog's three choices each produce the right file, or no file. "Without the in-camera part" contains no words from that part.
5. With no speech model installed, transcript-only use works as before, with no new prompts and no new download. The packaged app's self-test still passes.
6. Cancel during speech-to-text stops whisper within 5 seconds and leaves no stray process running.
7. Nothing in logs or the support report contains audio or transcript text. Tests extend the existing ones.
8. CI builds the package with whisper included, installs it, and runs a self-test that turns a short made-up recording into text with the tiny test model.
9. **Hardware check**: time to turn 1 hour of audio into text on (a) Anthony's PC, (b) the Iris Xe laptop. Measured first with a speed kit at Checkpoint 1 (17 Dec), confirmed with the final build, and recorded in `docs/hardware-results.md`. If the Iris Xe takes more than about 1.5 hours per hour of audio, Anthony chooses the fallback model from the measurements.
10. Store package size grows by no more than about 30 MB (the model is downloaded, not packaged).

## Boundaries (deltas only)

- **Always:** test-recording audio is made up (text-to-speech of the made-up Riverside meetings). Never commit or upload real recordings. The audio file is only read; the app never changes or moves it.
- **Ask first:** bundling ffmpeg or another decoder (decided 16 Dec 2026: Windows only); changing the speech model; adding video files; anything that sends audio anywhere.
- **Never:** cloud speech-to-text; keeping a copy of the audio; putting audio-derived text in logs.

## Out of scope (deferred to a later version)

- **Speaker separation** (Speaker 1/2 with naming): unreliable with one room recorder, and adds a large download.
- **Video files** (.mp4): not requested for 1.1; easy to add later if the decoder handles them.
- **Recording inside the app**: users already have recorders. It adds microphone permission and support load.
- **Live transcription during the meeting**: different product.
- **French/other languages**: the MVP is English only.
- **Editing the transcript inside the app**: the user can edit the saved .txt and load it as a transcript.

## Open questions

Answered by Anthony on 16 Dec 2026: the in-camera dialog defaults to **Save full transcript**; **Who attended** is for recordings and typed transcripts; decoding is **Windows only**, with no ffmpeg. Answered on 17 Dec 2026: measure speed early; build the Vulkan version of whisper.cpp now.

Still open, to be asked when the facts are in:
- **Fallback model** (Checkpoint 1): only if the Iris Xe laptop needs more than about 1.5 hours per hour of audio with turbo.
- **Success criterion 8** (T2): reworded only if Media Foundation can't be used on GitHub's Windows machine.
- **Success criterion 10** (T3d): if the Vulkan build takes the package over about 30 MB, accept the larger package or slim or drop the Vulkan build.
