# Board Meeting Minutes Maker

**Meeting minutes, made privately on your own computer. Nothing goes to the cloud.**

Board discussions are often confidential: personnel matters, finances, legal advice, in-camera sessions. Most AI note-takers upload your recordings and transcripts to someone else's servers. This one doesn't.

- **No cloud.** The AI (Qwen3 4B, through the built-in llama.cpp engine) runs on your laptop. Your transcripts, agendas and minutes never leave it.
- **No account, no sign-up, no subscription, no tracking.** The app collects nothing and sends nothing.
- **Works offline.** The only time it goes online is to download the AI model once (about 2.5 GB, from Qwen's official page); nothing about your meetings is sent then either. After that you can unplug from the internet.
- **Free and open source** (AGPL-3.0), so anyone can check these promises in the code.

It turns a meeting transcript into **formal non-profit board minutes** in Word (.docx).

- **Input:** a transcript (.txt, .docx or .pdf, including the Microsoft Teams Word download, or a Zoom/Teams/Google Meet caption file, .vtt or .srt) and, optionally, the agenda (.txt, .docx or .pdf).
- **Have a recording?** Turn it into a transcript on your own computer (for example with the free [Vibe](https://github.com/thewh1teagle/vibe) app), then load it here. The **Have a recording, not a transcript?** link in the app, and the [recordings page](https://apiscitelli.github.io/board-meeting-minutes-maker/recordings.html) on the website, explain how to do it privately. Vibe is only a suggestion: any transcription app that runs on your computer works. Online transcription services upload your recording, so avoid them.
- **Transcript options (optional, for this meeting only):** type **Who attended** (full names, separated by commas or semicolons). If the transcript calls people "Speaker 1", "Speaker 2", you can say who each one is; the window shows how often each spoke and their first words. These are never saved: they're emptied once the minutes are saved. In a transcript that doesn't say who is speaking, a mover, seconder, owner, chair or recording secretary is named only when the transcript says the name out loud; otherwise the minutes say **[name?]**.
- **Names and Acronyms (optional, under More options...):** type a name the transcript tends to get wrong (people, your organization, partners, places) in **Names** and press **Enter** (or click **Add**); it appears in the blue **Saved** line underneath. Do the same in **Acronyms**, with the meaning if you like (`MLS = Maplewood Literacy Society`). The model uses these spellings. Both lists are kept for all future meetings until you change them; they are stored only on your computer. Click **Edit list...** to see the whole list one per line, remove entries, or clear it.
- **With an agenda:** the agenda items (including sub-items like 4.1, 4.2) become the headings, and everything discussed is filed under the right item. Items that weren't discussed are marked as such, and anything off-agenda goes under *Other Business*.
- **Without an agenda:** the program picks out the topics and gives them formal headings (e.g. *Approval of the Agenda*, *Treasurer's Report*).
- **Output:** a Word document with attendance (present, regrets, guests, chair, recording secretary, quorum), call to order, a short discussion summary per item, each **motion** (mover, seconder, CARRIED/DEFEATED, vote counts), action items, adjournment, a summary table of action items, and signature lines for approval.

Anything the transcript doesn't make clear (e.g. who seconded a motion) is written as **[to be confirmed]** and highlighted in yellow, so you can fill it in before the minutes are approved. **[name?]** means the transcript didn't say who it was.

If the meeting had an in-camera part, the **Minutes ready** message reminds you that the transcript and the recording hold that discussion word for word: keep them private and don't send them out with the open minutes.

An action item where it isn't clear that anyone firmly took the task on (for example "maybe I'll look into it") is kept, not dropped, and marked **[confirm action item]** in yellow. Check it with the chair, then delete the mark or the item. Ideas that nobody took on ("we should…", "it would be good to…") are left out.

The minutes also help with good governance:
- **Conflicts of interest:** declarations are recorded (who, on what, and whether they left or didn't vote). "None were declared" is written only if the chair asked for declarations; if the subject never came up, nothing is written.
- **Agreements without a motion** are marked **[check: agreed without a formal motion]**, so the chair can decide whether a formal motion is needed.
- **Sensitive matters** (staff, legal or personal) discussed in open session are marked **[check: sensitive matter, should this have been in camera?]**. Nothing is moved or deleted.
- **Motions read out word for word** ("I move that the board…") keep the exact words that were said.

## One-time setup

This version runs on **Windows** (10 or 11, 64-bit).

**Get it from the Microsoft Store: [Board Meeting Minutes Maker](https://apps.microsoft.com/detail/9P09JFJ35TF7).** It's free, installs with
one click, updates itself, and needs no administrator rights. You need about **5 GB of free disk space**
and at least **8 GB of memory**.

### Test version (for developers)

The latest build from GitHub is a zip file; nothing else needs installing (no Python).

1. **Download the test version**: on GitHub, open **Actions → Windows build**, click the latest run with a
   green tick, and download **BoardMeetingMinutesMaker-Windows** at the bottom.
2. **Unzip it** (right-click → *Extract All…*), for example into *Documents*. Keep the folder together:
   the program needs the files next to it.
3. You need about **5 GB of free disk space** and at least **8 GB of memory**.

## Running it

Store version: open **Board Meeting Minutes Maker** from the Start menu (setup can also add a desktop
shortcut and pin it to Start). Test version: open the folder **Board Meeting Minutes Maker** and
double-click **Board Meeting Minutes Maker.exe**.

The test version is not yet signed, so the first time Windows may say **"Windows protected your PC"**.
Click **More info**, then **Run anyway**. (The Microsoft Store version won't show this.)

**The first time you open it**, a short setup window walks you through five pages:
1. **Welcome**: what the app does, and the privacy promise: your meetings never leave this computer.
2. **Computer check**: memory, free disk space and Windows version.
3. **AI model**: downloads the model (about 2.5 GB, once; this is the only time the app goes online, and nothing about your meetings is sent). If the download is interrupted, it continues where it stopped. If that computer has no internet, click **Advanced** on that page: you can copy the file `Qwen3-4B-Q4_K_M.gguf` from another computer (from https://huggingface.co/Qwen/Qwen3-4B-GGUF) and load it from there. It must be that exact file. If you already have a model from [Ollama](https://ollama.com), you can use it instead and skip the download: click **Advanced**, choose it and click **Use this model**. The app opens the file directly, without changing it, and Ollama doesn't need to be running. Only the built-in model, Qwen3 4B, is fully tested with this app, so check minutes from other models with extra care.
4. **Test this computer**: about a minute. It checks whether the graphics card or the processor runs the AI faster, remembers the answer, and estimates how long a one-hour meeting will take.
5. **Your organization**: the name and the usual meeting type for the minutes heading.

The AI model and the computer test can't be skipped: the app needs both to make minutes. You can stop with **Finish later**: setup opens again the next time you start the app, or reopen it with the **Setup** button in the main window. To try the app first, the program's **examples** folder has a made-up meeting.

In the window:

1. Drag the transcript file onto the dashed box at the top of the window (it turns blue), or click **Browse…** next to *Transcript*. The window then shows its length and how long it should take on this computer, for example *About 9,000 words. Estimated time on this computer: about 50 minutes.*
2. Optionally add the *Agenda* the same way. If you drag both files at once, the one with "agenda" in its name goes in *Agenda*.
3. **Meeting details (optional)** is folded into one grey line every time the app starts. Click it to open it and fill in the organization name and meeting type (these are remembered for next time). Date and location are optional: if blank, they're taken from the transcript.
   **Save minutes to** (also in Meeting details) shows where the minutes will be saved: next to the transcript, named *Minutes - (transcript name).docx*. Click **Change...** to choose another name or folder.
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

**In camera, closed session, private session, confidential session, executive session, secret session, non-public session, board-only (or directors-only, trustees-only) session and *huis clos* all mean the same thing here**, and so do the nicknames "private private" (or "private private private") and "P", "PP" or "PPP" session ("double P", "triple P"). "Committee of the whole", "in committee" and "members-only" are **not** treated as closed, because they often aren't.

### How the app finds the closed session

The app always looks for one, whatever your settings. It starts where the board goes in camera:

- a motion or words such as "move in camera", "moving on to in-camera business", "go into closed session", "we are now in private session";
- **adjourning to in camera**, or adjourning the regular meeting and then going in camera;
- or, if the agenda has an item with one of those names and the chair just moves on to it with no motion, where that item is reached.

The motion to go in camera, and who moved and seconded it, stay in the regular minutes.

**The rule for where it ends:** everything after the board goes in camera is treated as in camera **until someone clearly returns to open session**, with words such as "move out of camera", "back in open session", "back in public session" or "that ends the private session". If no one does, the rest of the meeting, including the adjournment, is in camera. The app never guesses that the board came back.

When the agenda has an in-camera item, its sub-items (for example 5.1 and 5.2 under "5. In Camera") are in camera too, and so is every item after it if the board never returned to open session. None of them appear in the regular minutes.

If the recording was paused during the session, the times are still recorded. The activity log says when a session was found; if you asked for a separate document and none was found, it says that too.

**The app can miss a session that nobody names**, for example when the chair only asks people to step out. In a hard test with 50 made-up examples, private words got into the open part 33 times. When no session is found, the minutes say so in a note under the attendance: if your board did talk privately, take those details out.

**The sure way is to mark it yourself.** In the transcript, type these on lines of their own, with the square brackets, where the private part starts and ends:

```
[In camera starts]
[In camera ends]
```

Everything between your marks stays private. If what was said shows a longer private part, the app keeps that private too, and adds a note to check.

### How it is written

Choose under **More options...**, *In-camera sessions*:

- **Brief** (the default): the times the board met in camera, the general topic in a few words (for example "a personnel matter"), the motions and the action items. No discussion summary, no names of people discussed.
- **Motions only**: the times and the motions, nothing else.
- **Normal**: written like any other item.

Tick **Put them in a separate, confidential document** to get a second Word file, *In-camera minutes - (name).docx*, marked CONFIDENTIAL – IN CAMERA, with the same heading and attendance. The regular minutes then keep the in-camera agenda item with just the motion to go in camera and one sentence, such as "The board moved in camera at 6:50 and returned to open session at 7:12." The in-camera part of the transcript is read on its own, so none of it reaches the regular minutes.

**Always check both documents before circulating them.** Both settings are remembered.

## Tips for best results

- Transcripts with **speaker names** (e.g. `Maria Lopez: I move that…`) give much better results: the program can tell who moved and seconded motions, and who was present. For a transcript without names (for example from a recording), type **Who attended** under **Transcript options**, and name "Speaker 1", "Speaker 2" there if the transcript uses them.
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

## How it was made

Anthony Piscitelli designed, directed and tested this project. Most of the code was written with
**Claude** (Anthropic's AI coding assistant, through Claude Code), working under his direction; the
commit history credits it on each change. Claude is a development tool only: it is not part of the
app and never sees your meetings. The AI that writes your minutes is Qwen3, running on your computer.

## Licence

Board Meeting Minutes Maker is free software: you can redistribute it and/or modify it under the terms of the
**GNU Affero General Public License, version 3 or (at your option) any later version**. See `LICENSE`.
It comes with no warranty. The open-source software it uses, and their licences, are listed in
`THIRD_PARTY_LICENSES.md`. The app's **About** button shows the licence and a link to this source code.
