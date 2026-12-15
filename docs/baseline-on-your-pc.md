# Step 0: baseline test on your own PC

This checks how well the AI does on **real** meetings, before any new features are built.
Everything runs on your computer; nothing is uploaded.

## You need
- The test version of the app (see the README), opened once so it has downloaded its AI model.
- 2 or 3 real meeting transcripts, ideally with their agendas, and the minutes the board approved.

## Steps
1. Download the latest version of this project and unzip it.
2. Copy each transcript into the `baseline_input` folder. If you have the agenda, put it there too,
   named like the transcript with `.agenda` added: `march-board.txt` and `march-board.agenda.docx`.
3. Optional: names and acronyms. Open `terms.txt` in the `baseline_input` folder (in Notepad).
   Under `NAMES:`, type the names your transcripts get wrong (people, your organization, partners,
   places), one per line. Under `ACRONYMS:`, type your acronyms, one per line, with the meaning after `=`
   if you like (`MLS = Maplewood Literacy Society`). The test tool creates this file the first time it
   runs; if it isn't there yet, run the test once. Every later run uses it, so you only fill it in once.
   It is never uploaded.
4. Double-click **run_baseline_windows.bat**. It makes minutes for each meeting twice
   (with and without the agenda), which can take a while. Leave the window open and the laptop plugged in.
5. When it finishes, the `baseline_results` folder opens.

## What you get (in a dated folder inside baseline_results)
- **Minutes - ... .docx**: the generated minutes for each run.
- **report.md**: times, your computer's details and counts. **No meeting content**, so it is safe to
  paste into a chat with Claude.
- **details.md**: what the AI extracted. **Contains meeting content**: keep it private.

## What to send back
1. The contents of `report.md`.
2. Your own notes from comparing each generated minutes file with the approved minutes, using the
   checklist at the end of report.md. Describe problems in general terms
   (e.g. "missed 1 of 4 motions; got the seconder wrong twice; invented a motion to approve the budget";
   "the Treasurer's report was filed under Other Business"), without pasting names or confidential details.
