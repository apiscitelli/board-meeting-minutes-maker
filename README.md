# Board Meeting Minutes Maker

**Meeting minutes, made privately on your own computer. Nothing goes to the cloud.**

Board discussions are often confidential: personnel matters, finances, legal advice, in-camera sessions. Most AI note-takers upload your recordings and transcripts to someone else's servers. This one doesn't.

- **No cloud.** The AI (Qwen3 4B, through the built-in llama.cpp engine) runs on your laptop. Your transcripts, agendas and minutes never leave it.
- **No account, no sign-up, no subscription, no tracking.** The app collects nothing and sends nothing.
- **Works offline.** The only time it goes online is to download the AI model once (about 2.5 GB, from Qwen's official page); nothing about your meetings is sent then either. After that you can unplug from the internet.
- **Free and open source** (AGPL-3.0), so anyone can check these promises in the code.

It turns a meeting transcript into **formal non-profit board minutes** in Word (.docx).

- **Input:** a transcript (.txt, .docx or .pdf, including the Microsoft Teams Word download, or a Zoom/Teams/Google Meet caption file, .vtt or .srt) and, optionally, the agenda (.txt, .docx or .pdf).
- **Names and Acronyms (optional, under More options...):** type a name the transcript tends to get wrong (people, your organization, partners, places) in **Names** and press **Enter** (or click **Add**); it appears in the blue **Saved** line underneath. Do the same in **Acronyms**, with the meaning if you like (`MLS = Maplewood Literacy Society`). The model uses these spellings. Both lists are kept for all future meetings until you change them; they are stored only on your computer. Click **Edit list...** to see the whole list one per line, remove entries, or clear it.
- **With an agenda:** the agenda items (including sub-items like 4.1, 4.2) become the headings, and everything discussed is filed under the right item. Items that weren't discussed are marked as such, and anything off-agenda goes under *Other Business*.
- **Without an agenda:** the program picks out the topics and gives them formal headings (e.g. *Approval of the Agenda*, *Treasurer's Report*).
- **Output:** a Word document with attendance (present, regrets, guests, chair, recording secretary, quorum), call to order, a short discussion summary per item, each **motion** (mover, seconder, CARRIED/DEFEATED, vote counts), action items, adjournment, a summary table of action items, and signature lines for approval.

Anything the transcript doesn't make clear (e.g. who seconded a motion) is written as **[to be confirmed]** and highlighted in yellow, so you can fill it in before the minutes are approved.

An action item where it isn't clear that anyone firmly took the task on (for example "maybe I'll look into it") is kept, not dropped, and marked **[confirm action item]** in yellow. Check it with the chair, then delete the mark or the item. Ideas that nobody took on ("we should…", "it would be good to…") are left out.

## One-time setup

This version runs on **Windows** (10 or 11, 64-bit).

*The Microsoft Store version will install with one click. Until then, the test version is a zip file;
nothing else needs installing (no Python).*

1. **Download the test version**: on GitHub, open **Actions → Windows build**, click the latest run with a
   green tick, and download **BoardMeetingMinutesMaker-Windows** at the bottom.
2. **Unzip it** (right-click → *Extract All…*), for example into *Documents*. Keep the folder together:
   the program needs the files next to it.
3. You need about **5 GB of free disk space** and at least **8 GB of memory**.

## Running it

Open the folder **Board Meeting Minutes Maker** and double-click **Board Meeting Minutes Maker.exe**.
To make it easier to find, right-click it → *Show more options* → *Send to* → *Desktop (create shortcut)*.

The test version is not yet signed, so the first time Windows may say **"Windows protected your PC"**.
Click **More info**, then **Run anyway**. (The Microsoft Store version won't show this.)

**The first time you open it**, a short setup window walks you through five pages:
1. **Welcome**: what the app does, and the privacy promise: your meetings never leave this computer.
2. **Computer check**: memory, free disk space and Windows version.
3. **AI model**: downloads the model (about 2.5 GB, once; this is the only time the app goes online, and nothing about your meetings is sent). If the download is interrupted, it continues where it stopped. If that computer has no internet, click **Advanced** on that page: you can copy the file `Qwen3-4B-Q4_K_M.gguf` from another computer (from https://huggingface.co/Qwen/Qwen3-4B-GGUF) and load it from there. It must be that exact file; other copies of Qwen, such as Ollama's, won't work.
4. **Test this computer**: about a minute. It checks whether the graphics card or the processor runs the AI faster, remembers the answer, and estimates how long a one-hour meeting will take.
5. **Your organization**: the name and the usual meeting type for the minutes heading.

The AI model and the computer test can't be skipped: the app needs both to make minutes. You can stop with **Finish later**: setup opens again the next time you start the app, or reopen it with the **Setup** button in the main window. To try the app first, the program's **examples** folder has a made-up meeting.

In the window:

1. Drag the transcript file onto the dashed box at the top of the window (it turns blue), or click **Browse…** next to *Transcript*. The window then shows its length and how long it should take on this computer, for example *About 9,000 words. Estimated time on this computer: about 50 minutes.*
2. Optionally add the *Agenda* the same way. If you drag both files at once, the one with "agenda" in its name goes in *Agenda*.
3. **Meeting details** is folded into one grey line showing the organization and meeting type. Click it to open it and fill in the organization name and meeting type (these are remembered for next time). Date and location are optional: if blank, they're taken from the transcript.
   To add, remove or reorder meeting types, click **Edit list…** next to *Meeting type*. You can also just type a meeting type that isn't in the list.
   **More options...** holds the saved names and acronyms and the in-camera settings; the line next to it shows what is saved. Under each box, the blue line lists only what you added this time, with the total; **Edit list...** shows the whole list.
4. Click the blue **Generate minutes ▶** button on the right. It stays grey until a transcript is chosen. The progress bar, time left and activity log appear only after you click it. While it works, everything except **Cancel**, **About** and **Show model activity** is greyed out. You can use other programs meanwhile: the computer won't go to sleep while it works (the screen may still turn off), and when the minutes are ready you'll hear a sound and, if the window is in the background, get a Windows notification and a flashing taskbar button. You'll then be asked whether to open the document.

When the minutes are saved, the transcript, agenda, save location, date and location are cleared, ready for the next meeting. The minutes are saved next to the transcript as *Minutes - (transcript name).docx*; an existing file is never overwritten (a number is added instead).

How long it takes depends on the computer: with a graphics card, a one-hour meeting takes a few minutes; on a laptop without one, it can take an hour or more. The time-left estimate shows how it is going.

### Is it still working?

While it runs, the line under the progress bar shows the time elapsed, an estimate of the time left, and the current step. The first time, the estimate appears once part of the transcript is done; after that, the app remembers how fast this computer is (only the speed, never meeting content) and estimates from the start. To also see what the model is doing, tick **Show model activity** (next to Cancel):

- **"Starting the AI engine"**: the model is being loaded into memory (a minute or two; only for the first meeting after opening the app).
- **"Waiting for the model to start answering"**: the model is reading the text.
- **"The model is writing its answer: 350 pieces of text so far (12.4 per second)"**: it is working. The number keeps going up.
- Below about 2 per second is normal on a computer without a graphics card; it just takes longer.
- An **orange message** always appears, even with the box unticked, if the AI engine has gone quiet for several minutes and may be stuck. Click **Cancel** and try again.

**Cancel** stops the model straight away, and you can start again immediately.

## Settings

There are no technical settings to manage. The app decides by itself whether to run the AI on the graphics card or the processor: it tests once, remembers the faster one, and switches to the processor on its own if the graphics card ever stops working.

The **About** button shows the folder where the app keeps your settings, saved names and acronyms, the AI model and its logs, only on this computer (on Windows, `%LOCALAPPDATA%\MeetingMinutes`), with an **Open logs and models folder** button. Deleting `settings.json` there resets everything to the defaults.

**Something went wrong?** Error messages say what to try next. If a problem keeps happening, click **About**, then **Email support...**: a new message to anthonyp@outlook.com opens in your own email program, with a support report in it (or on the clipboard, to paste with Ctrl+V, if it's long or you use webmail). Add a few words about what happened and click Send. **Save support report...** saves the same report as a file instead, for example to attach to a [GitHub issue](https://github.com/apiscitelli/board-meeting-minutes-maker/issues). The report lists the app version, Windows version, memory, graphics card, the AI engine and model, the speed test and recent errors. It has no meeting content (no transcripts, minutes, names or organization), and the app sends nothing itself: you see the email and send it yourself. The app's own log (`logs/app.log`, rotated) records events only, never meeting text.

## In-camera (closed) sessions

The app always looks for in-camera sessions. In camera, closed session and private session (and executive session) are all treated the same: an agenda item with one of those names, or words in the transcript such as "move in camera", "go into closed session", "we are now in private session", then "move out of camera", "back in open session" or "that ends the private session". It also counts as in camera when the board **adjourns to in camera**, or adjourns the regular meeting and then goes in camera: the minutes then say the open session ended and the board met in camera, without claiming it came back. If the agenda has an in-camera item and the chair simply moves on to it ("next item", "item 7") with no motion, the app takes that part as in camera, up to "back in open session" or the next item, and marks it in yellow for checking. If the recording was paused during the session, the times are still recorded. The activity log says whether a session was found; if the separate document is ticked and none was found, it says so. Choose how they are written in **In-camera sessions** (under **More options...**):

- **Brief** (the default): the times the board met in camera, the general topic in a few words (for example "a personnel matter"), the motions and the action items. No discussion summary, no names of people discussed.
- **Motions only**: the times and the motions, nothing else.
- **Normal**: written like any other item.

Tick **Put them in a separate, confidential document** to get a second Word file, *In-camera minutes - (name).docx*, marked CONFIDENTIAL – IN CAMERA, with the same heading and attendance. The regular minutes then say only when the board moved in camera and returned to open session. The in-camera part of the transcript is read on its own, so none of it reaches the regular minutes. If the transcript doesn't show clearly where the session ended, the minutes say so in yellow; check what is included. Both settings are remembered.

## Tips for best results

- Transcripts with **speaker names** (e.g. `Maria Lopez: I move that…`) give much better results: the program can tell who moved and seconded motions, and who was present.
- If the chair says the time ("we're starting at 7:03"), quorum, regrets and the adjournment time out loud, those will be picked up.
- The minutes are always a **draft**: every page says *DRAFT – subject to approval* at the top. Review them, especially motions and names, before circulating, and remove the header (Insert → Header → Remove Header in Word) once they are approved.

## How it works

1. If there is an agenda, the model lists its items.
2. The transcript is split into parts (with a little overlap so nothing is lost at the joins).
3. For each part, the model extracts attendance, discussion points, motions, decisions and action items, filed under an agenda item. The engine's structured output (JSON schema) keeps the model's answers in a fixed format.
4. Duplicates from the overlaps are merged; without an agenda, similar topic names are combined.
5. The model writes a short, formal, past-tense summary for each item, and the Word document is built.

qwen3's "thinking" mode is turned off, because it is much slower and doesn't help with this task.

## Command line (optional)

```
python -m minutes transcript.docx --agenda agenda.pdf --org "My Non-Profit" -o "Minutes.docx"
```

It uses the model the app downloaded; add `--engine cpu` or `--engine vulkan` to skip the speed test.

Run `python -m minutes --help` for all options.

## Try it with the example

`examples/` has a sample agenda and transcript of a fictional food-bank board meeting, so you can test the program before using real meetings.

## Tests

```
pip install pytest
python -m pytest tests
```

The tests use stand-ins for the model and the engine, so they run without either. The Windows build on GitHub Actions also runs the real engine with a small model.

## Licence

Board Meeting Minutes Maker is free software: you can redistribute it and/or modify it under the terms of the
**GNU Affero General Public License, version 3 or (at your option) any later version**. See `LICENSE`.
It comes with no warranty. The open-source software it uses, and their licences, are listed in
`THIRD_PARTY_LICENSES.md`. The app's **About** button shows the licence and a link to this source code.
