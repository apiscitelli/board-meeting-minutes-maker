# Draft: website page "Turning a recording into a transcript, privately"

Draft text for `site/recordings.html` (T8). Setting names were checked by Anthony in **Vibe 3.4.0 on Windows, 21 Dec 2026**. Found as named: Anonymous analytics, Save projects, Claude API key, Allow phone recordings, Launch at startup, Keep running in the tray, Download updates automatically, Report Issue, and a timestamps option for .txt. Also seen: **Reset Vibe** (clears all app data, including model files). **Not found in 3.4.0:** Saved projects / Delete all projects, Summarize new transcripts automatically, a Summarize button, Ollama URL, Base URL, API & Agents, Meeting detection, Global Dictation, Beta updates, From link, Check yt-dlp. Those are now worded as "if you see it". Speaker detection was turned on but added no speaker labels.

---

## Turning a recording into a transcript, privately

Board Meeting Minutes Maker makes minutes from a **transcript** (the meeting's words as text). If you have a **recording** instead, from a phone or a handheld recorder, you first need to turn it into text.

To keep your meeting private, do this **on your own computer** with an app that works offline. Online transcription services upload your recording, which breaks the promise this app makes.

**One free option is Vibe.** It is free and open source, and it turns recordings into text on your computer.
- Download page: https://thewh1teagle.github.io/vibe/ (this address may change; if it doesn't work, go to the GitHub page)
- GitHub page (also has the downloads, under "Releases"): https://github.com/thewh1teagle/vibe

Vibe is **only a suggestion**. It is made by someone else, not by us, and we can't control its updates or support it. Any transcription app that runs on your computer will work.

*These steps come from Vibe's published privacy policy and source code, not from an independent audit. Vibe's settings can change in later versions: check them again after Vibe updates. Last checked: [date, Vibe version].*

### Step 1: Install Vibe safely
- Download it only from the two links above. Never from download sites or lookalike pages.
- Windows may show a blue "Windows protected your PC" warning. This is common for free software from a single developer. Click **More info**, then **Run anyway**.

### Step 2: Download the speech model once
- The first time Vibe opens, choose **Whisper Large v3 Turbo** (recommended, about 1.6 GB). This needs the internet and sends nothing about your meetings.
- After that, Vibe works with the internet off.
- Leave speaker detection off. (In our test it didn't add speaker names. If a transcript does say "Speaker 1", "Speaker 2", you can name them in this app under **Transcript options**.)

### Step 3: Turn these off in Vibe's Settings
If a setting has moved, search the Settings screen for its name. Vibe changes between versions, so you may see more or fewer settings than these.
1. **Anonymous analytics**: OFF (ignore the "Recommended" note). By default Vibe sends anonymous usage statistics. It says it never sends file names, audio or transcript text, but turning it off is safest.
2. **Claude API key**: leave it **blank**. Never use any summary or AI feature in Vibe (for example a **Summarize** button): it sends the whole transcript to an online AI. If you see boxes for an **Ollama URL** or **Base URL**, leave them blank too.
3. **Allow phone recordings**: OFF, and remove any paired phones (it sends audio from a phone over the internet).
4. **Launch at startup**: OFF. **Keep running in the tray**: OFF. If you see **Meeting detection**, **Global Dictation**, **Beta updates** or an API server setting, turn them off as well.
5. **Download updates automatically**: your choice. Updates send nothing about meetings but do contact GitHub, and skipping them means missing security fixes. Stricter option: turn it off and update by hand from the GitHub "Releases" page every few months.
6. **Save projects**: OFF, so Vibe doesn't keep its own copy of the recording and transcript.

### Step 4: Don't use these Vibe features
- Any option to transcribe **from a web link** (it downloads from the internet).
- **Report Issue** (opens GitHub). If you report a problem, never attach real recordings or transcripts.

### Step 5: Save the transcript the right way
- Save as **plain text (.txt)**, with **timestamps off**. (This app ignores timestamps anyway, but plain text gives the best minutes.)
- Save it in a folder that is **not synced to the cloud**. On many PCs, Documents, Desktop and Pictures sync to OneDrive automatically: look for the OneDrive cloud icon and choose a local-only folder, for example `C:\BoardMinutes`.
- Check where Vibe saves files, so no copies end up somewhere unexpected.
- Then open Board Meeting Minutes Maker and pick that .txt file as the transcript. Type **who attended** under **Transcript options**: it helps the app get names right.
- Vibe can mishear numbers, times and names (in our test, "seven forty" became "7:00-4:00-4:00"). Check them in the draft minutes.

### Step 6: Protect the laptop
- To remove everything Vibe has stored (including its speech model), Vibe's Settings has **Reset Vibe**.
- Vibe doesn't encrypt files. Make sure **Device encryption** or **BitLocker** is on (Settings → Privacy & security → Device encryption, or search for "BitLocker"), and that the laptop has a password or PIN.
- When the minutes are approved, delete the recording and the transcript according to your organization's records policy. Take extra care with recordings of **in-camera** sessions: the recording and transcript hold that discussion word for word.

### Step 7 (optional): the strongest option
- Turn off Wi-Fi or unplug the network cable while transcribing, then turn it back on afterwards.
- Advanced users can block Vibe in Windows Defender Firewall after the model is downloaded. Updates and new model downloads then stop working until the rule is removed.

### Step 8: Check it worked
- In Vibe's Settings: Anonymous analytics off, no Claude API key, Allow phone recordings off, Save projects off.
- Transcribe a short test recording with the internet off, to prove it works offline.

### Questions about Vibe
Questions about installing or using Vibe belong on Vibe's GitHub page. Questions about making minutes belong here.
