# Draft: website page "Turning a recording into a transcript, privately"

Draft text for `site/recordings.html` (T8). The setting names come from Vibe's English labels as described in a review of Vibe's privacy policy and source code (Dec 2026). **They are not yet checked in the app itself.** T0 checks each one in Vibe 3.4.0 on Anthony's PC before this page is published.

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
- You can leave speaker detection off. If you use it, the transcript says "Speaker 1", "Speaker 2", and you can name them in this app under **Transcript options**.

### Step 3: Turn these off in Vibe's Settings
If a setting has moved, search the Settings screen for its name.
1. **Anonymous analytics**: OFF (ignore the "Recommended" note). By default Vibe sends anonymous usage statistics. It says it never sends file names, audio or transcript text, but turning it off is safest.
2. **AI section** ("Summaries", "Clean up dictation"): leave OFF.
   - Don't enter a **Claude API key**.
   - Don't turn on **Summarize new transcripts automatically**.
   - **Never click "Summarize"**: it sends the whole transcript to an online AI.
   - Leave **Ollama URL** and **Base URL** blank.
3. **Phone**: leave **Allow phone recordings** OFF and remove any paired devices (it sends audio from a phone over the internet).
4. **API & Agents**: it should say **API server is off**. Don't use "Install skill for Claude Code" or "Copy Agent Skill instructions".
5. **Meeting detection**: OFF. **Global Dictation**: OFF. **Launch at startup**: OFF. **Keep running in the tray**: OFF.
6. **Beta updates**: OFF.
   - Optional, stricter: also turn off **Download updates automatically** and update by hand from the GitHub "Releases" page every few months. Updates send nothing about meetings but do contact GitHub, and skipping them means missing security fixes. Your choice.
7. **Save projects**: OFF, so Vibe doesn't keep its own copy of the recording and transcript. If it was on, use **Delete all projects** under **Saved projects**.

### Step 4: Don't use these Vibe features
- **From link** / "Paste a video or audio link" (downloads from the web).
- **Check yt-dlp for updates**.
- **Report Issue** (opens GitHub). If you report a problem, never attach real recordings or transcripts.

### Step 5: Save the transcript the right way
- Save as **plain text (.txt)**, with **timestamps off**. (This app ignores timestamps anyway, but plain text gives the best minutes.)
- Save it in a folder that is **not synced to the cloud**. On many PCs, Documents, Desktop and Pictures sync to OneDrive automatically: look for the OneDrive cloud icon and choose a local-only folder, for example `C:\BoardMinutes`.
- Check where Vibe's automatic export saves files (for example "Next to each recording"), so no copies end up somewhere unexpected.
- Then open Board Meeting Minutes Maker and pick that .txt file as the transcript. Type **who attended** under **Transcript options**: it helps the app get names right.

### Step 6: Protect the laptop
- Vibe doesn't encrypt files. Make sure **Device encryption** or **BitLocker** is on (Settings → Privacy & security → Device encryption, or search for "BitLocker"), and that the laptop has a password or PIN.
- When the minutes are approved, delete the recording and the transcript according to your organization's records policy. Take extra care with recordings of **in-camera** sessions: the recording and transcript hold that discussion word for word.

### Step 7 (optional): the strongest option
- Turn off Wi-Fi or unplug the network cable while transcribing, then turn it back on afterwards.
- Advanced users can block Vibe in Windows Defender Firewall after the model is downloaded. Updates and new model downloads then stop working until the rule is removed.

### Step 8: Check it worked
- In Vibe's Settings: analytics off, no API key, phone off, API server off, Save projects off.
- Transcribe a short test recording with the internet off, to prove it works offline.

### Questions about Vibe
Questions about installing or using Vibe belong on Vibe's GitHub page. Questions about making minutes belong here.
