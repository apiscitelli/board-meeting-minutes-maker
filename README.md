# Board Meeting Minutes Maker

**Meeting minutes, made privately on your own computer. Nothing goes to the cloud.**

Board discussions are often confidential: personnel matters, finances, legal advice, in-camera sessions. Most AI note-takers upload your recordings and transcripts to someone else's servers. This one doesn't.

- **No cloud.** The AI (Qwen3 4B, through the built-in llama.cpp engine) runs on your laptop. Your transcripts, agendas and minutes never leave it.
- **No account, no sign-up, no subscription, no tracking.** The app collects nothing and sends nothing.
- **Works offline.** The only time it goes online is to download the AI model once (about 2.5 GB, from Qwen's official page); nothing about your meetings is sent then either. After that you can unplug from the internet.
- **Free and open source** (AGPL-3.0), so anyone can check these promises in the code.

It turns a meeting transcript into **formal non-profit board minutes** in Word (.docx).

- **Input:** a transcript (.txt, .docx or .pdf, or a Zoom/Teams/Google Meet caption file, .vtt or .srt) and, optionally, the agenda (.txt, .docx or .pdf).
- **Names and Acronyms (optional):** two boxes. In **Names**, list names the transcript tends to get wrong (people, your organization, partners, places), separated by commas. In **Acronyms**, list your acronyms, with their meaning if you like (`MLS = Maplewood Literacy Society, ED = Executive Director`). The model uses these spellings. Both lists are kept for all future meetings until you change or clear them; they are stored only on your computer. Click **Edit...** next to a box to see the whole list one per line, change it, or clear it.
- **With an agenda:** the agenda items (including sub-items like 4.1, 4.2) become the headings, and everything discussed is filed under the right item. Items that weren't discussed are marked as such, and anything off-agenda goes under *Other Business*.
- **Without an agenda:** the program picks out the topics and gives them formal headings (e.g. *Approval of the Agenda*, *Treasurer's Report*).
- **Output:** a Word document with attendance (present, regrets, guests, chair, recording secretary, quorum), call to order, a short discussion summary per item, each **motion** (mover, seconder, CARRIED/DEFEATED, vote counts), action items, adjournment, a summary table of action items, and signature lines for approval.

Anything the transcript doesn't make clear (e.g. who seconded a motion) is written as **[to be confirmed]** and highlighted in yellow, so you can fill it in before the minutes are approved.

## One-time setup

This version runs on **Windows** (10 or 11, 64-bit).

*The Microsoft Store version will need no setup at all. Until then, the test version needs Python:*

1. **Python 3.10 or newer** – from python.org.
   On Windows, tick **"Add python.exe to PATH"** during installation.
2. **Download the test version**: on GitHub, open **Actions → Windows build**, click the latest run with a
   green tick, and download **BoardMeetingMinutesMaker-test** at the bottom. Unzip it. It includes the
   AI engine (the `engine` folder).
3. You need about **5 GB of free disk space** and at least **8 GB of memory**.

## Running it

- **Windows:** double-click `run_windows.bat`.

The first start takes a minute to install two small libraries (`python-docx`, `pypdf`). After that it opens straight away.

**The first time you click Generate minutes**, the app asks to download its AI model (about 2.5 GB, once). If the download is interrupted, it continues where it stopped. If that computer has no internet, you can copy the file `Qwen3-4B-Q4_K_M.gguf` from another computer instead (from https://huggingface.co/Qwen/Qwen3-4B-GGUF) and choose it when asked. Then the app tests once whether this computer's graphics card or its processor runs the AI faster, and remembers the answer.

In the window:

1. Click **Browse…** next to *Transcript* and choose the file.
2. Optionally choose the *Agenda*.
3. Fill in the organization name and meeting type (these are remembered for next time). Date and location are optional: if blank, they're taken from the transcript.
   To add, remove or reorder meeting types, click **Edit list…** next to *Meeting type*. You can also just type a meeting type that isn't in the list.
4. Click **Generate minutes**. Progress shows in the window; when finished you'll be asked whether to open the document.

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

## Advanced settings

Click **Show advanced settings** to see these. Most people never need to change them.

| Setting | Default | When to change it |
|---|---|---|
| AI engine runs on | Automatic | **Automatic** tests once and uses whichever is faster on this computer. Choose **Graphics card** or **Processor only** to force one (for example, if the graphics card causes problems). **Test again** repeats the test, e.g. after a driver update. |
| Words per part | `1800` | Long transcripts are read in parts of this many words. Smaller parts = more detail but slower. |

Advanced settings also shows the folder where the app keeps your settings, names and acronyms, the AI model and its logs (on Windows, `%LOCALAPPDATA%\MeetingMinutes`), with an **Open folder** button. Deleting `settings.json` there resets everything to the defaults.

## Tips for best results

- Transcripts with **speaker names** (e.g. `Maria Lopez: I move that…`) give much better results: the program can tell who moved and seconded motions, and who was present.
- If the chair says the time ("we're starting at 7:03"), quorum, regrets and the adjournment time out loud, those will be picked up.
- The minutes are always a **draft**: review them, especially motions and names, before circulating.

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
