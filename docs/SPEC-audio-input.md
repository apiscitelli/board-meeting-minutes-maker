# Spec Delta: Minutes from an audio recording — V1.1

Status: proposed (waiting for Anthony's approval)

Original spec: [MVP_SPEC.md](MVP_SPEC.md). This delta covers only what changes; everything else (privacy, licence, Store-only, no Advanced section, in-camera rules, English only) is inherited unchanged.

## Objective

Many small boards don't have a Teams/Zoom transcript; someone puts a phone or a handheld recorder on the table. Version 1.1 lets the user pick **an audio recording** (or several files from one meeting) instead of a transcript. The app turns the speech into text **on the computer** and then makes the minutes exactly as it does today.

This promotes the MVP's deferred item "Recordings and speech-to-text" (MVP_SPEC §14). Speaker separation stays deferred.

**Privacy stays the headline.** The recording is never uploaded. Speech-to-text runs offline with a bundled engine. The only new network use is a one-time download of the speech model, which the user starts and which sends nothing about the meeting.

User story: *As a volunteer secretary with a recording from my phone, I drag the file onto the app, click Generate minutes, walk away, and come back to draft minutes plus a text transcript I can check, without anything leaving my laptop.*

## Decisions (Anthony, 16 Dec 2026)

| Topic | Decision |
|---|---|
| Delivery | **Same app, optional add-on.** The speech model is downloaded the first time someone picks an audio file, never for transcript-only users. One Store listing. |
| Names | **No voice detection (speaker separation).** One recorder can't tell who is speaking. The AI uses a name only when it is said out loud ("moved by Maria", "thank you, John") and checks it against the attendance list. Otherwise it writes `[name?]`, which is added to the review list like `[to be confirmed]`. |
| Speed vs accuracy | **Accuracy first.** Use the larger, more accurate speech model. Walk-away runs are fine; show the time estimate up front, as today. |
| Attendance | **New optional "Who attended" field for both recordings and typed transcripts.** |
| Transcript | **Saved as a .txt next to the minutes** (`Transcript - <recording name>.txt`), on the computer only. It can be loaded again later as a normal transcript without redoing the audio. |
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
- **Several files**: picking or dropping several audio files at once treats them as one meeting. They are sorted by file name, which is how recorders number them (e.g. ZOOM0001, ZOOM0002), and shown as "3 recordings, 2 h 05 min". A small **"Order..."** button lets the user check the order and change it.
- The length estimate uses the recording's real duration (read from the file), so it is shown as soon as the file is picked.
- Mixing audio and transcript files, or several transcript files, gives a plain message explaining what is allowed.

### 2. First audio use: speech model download
- The first time a recording is picked and the speech model isn't installed, the app says: *"To turn recordings into text on this computer, the app needs a one-time download of the speech model (about 0.6 GB). Your recording is never uploaded."* It offers **Download now** and **Cancel**.
- The download works like the AI model download: it resumes, is checked against a fixed SHA-256 and shows progress. It is listed in Setup and in the About box (with its size and location) and is removed on uninstall.
- Model: **Whisper large-v3-turbo, q5_0** (about 574 MB) from the official whisper.cpp model repo on Hugging Face (MIT licence), English forced. If the hardware test (below) shows it's too slow on an ordinary laptop, **medium.en q5_0** is the fallback. Either change is made in a release, not as a user setting.
- Under ▸ Advanced on that page, the user can load the speech model from a file, the same way as the AI model.

### 3. Turning speech into text
- Bundled **whisper.cpp** (`whisper-cli.exe` or `whisper-server.exe`, MIT) is pinned and checked by SHA-256 in `tools/fetch_engine.py`, like llama-server. It uses the same graphics-card-then-processor choice: Vulkan first, then the processor.
- The audio is decoded to 16 kHz mono on the computer with **Windows' built-in Media Foundation** (no bundled ffmpeg).
- Progress shows two stages: **"Turning the recording into text (step 1 of 2)"**, then the existing minutes steps. Each stage has a time estimate, one overall estimate is shown, and Cancel works in both stages.
- Output is plain paragraphs with timestamps every few minutes (`[0:15:00]`). The timestamps help the secretary check the transcript, and they help in-camera detection.
- The existing transcript clean-up and agenda matching then run on this text unchanged.

### 4. Names without speaker labels
- **New optional field** in Meeting details: **"Who attended (optional)"**, a comma- or semicolon-separated list, the same as names/acronyms. It is not remembered between meetings, because attendance changes. **It is used for typed transcripts too**: it fills in the attendance list and helps correct misspelled names.
- The prompt rule for unlabelled transcripts is: use a person's name for a mover, seconder, action-item owner or attendee **only** when the name is said in the recording; otherwise write `[name?]`.
- The code checks this. Any mover, seconder or owner that doesn't appear in the transcript text (allowing for spelling variants) is replaced with `[name?]`.
- Attendance in the minutes = the typed list. If none was typed, attendance is `[to be confirmed]`, plus any names clearly said as present.
- Names and acronyms already saved in More options are passed to the speech engine as a hint, so they are spelled correctly.

### 5. Saving the transcript
- After the minutes are saved, the transcript is saved beside them as `Transcript - <recording name>.txt` and listed in the "done" message, with an Open button.
- If an in-camera session was found, a dialog appears first: **"The transcript includes an in-camera (confidential) part."** It offers **Save full transcript** (selected by default), **Save without the in-camera part**, and **Don't save the transcript**.
- If the user cancels or something fails after the speech step, the transcript made so far is kept in a temporary file in the app's data folder. **Generate minutes** can then reuse it without redoing the audio. That file is deleted after a successful run or when a different recording is picked.

### 6. Privacy wording
- README, website, privacy policy, Store listing and About box add: *"Recordings are turned into text on your computer too. Your audio is never uploaded."* The privacy policy adds the speech model download (Hugging Face, sends nothing about meetings).

## Success criteria

1. A made-up 20-minute test recording (.m4a, .mp3 and .wav versions, all decoded by Windows) produces minutes with the expected motions and action items. It's scored with the existing baseline tool against an answer key, with no worse than 10 points below the same meeting given as a typed transcript.
2. Two .mp3 files from one meeting give the same result as the joined file.
3. A mover or seconder whose name is never said comes out as `[name?]`, never as an invented name (checked in code by a unit test and in the test recording).
4. In-camera: the test recording with a closed session works in all six setting combinations, the same as transcripts today. The saved-transcript dialog's three choices each produce the right file, or no file. "Without the in-camera part" contains no words from that part.
5. With no speech model installed, transcript-only use works as before, with no new prompts and no new download. The packaged app's self-test still passes.
6. Cancel during speech-to-text stops whisper within 5 seconds and leaves no stray process running.
7. Nothing in logs or the support report contains audio or transcript text. Tests extend the existing ones.
8. CI builds the package with whisper included, installs it, and runs a self-test that turns a short made-up recording into text with the tiny test model.
9. **Hardware check**: time to turn 1 hour of audio into text on (a) Anthony's PC, (b) the Iris Xe laptop, recorded in `docs/hardware-results.md`. If the Iris Xe takes more than about 1.5 hours per hour of audio, switch to medium.en and re-measure.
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

None. Answered by Anthony on 16 Dec 2026: the in-camera dialog defaults to **Save full transcript**; **Who attended** is for recordings and typed transcripts; decoding is **Windows only**, with no ffmpeg.
