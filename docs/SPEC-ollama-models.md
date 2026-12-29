# Spec Delta: Use a model already downloaded with Ollama (version 1.2)

Status: approved by Anthony on 29 Dec 2026, with the three changes below. Plan steps 1 to 4 are built on a
branch. Step 5, first try on Anthony's Windows PC (29 Dec 2026, build 114): `qwen3:8b` and `qwen3:14b`, downloaded
by Ollama itself, were accepted; `nomic-embed-text` was turned down. Embedding models like that one are no
longer listed, and a failed try now names the model and says which one is still in use.

## Tried with real Ollama models (29 Dec 2026, Linux, engine b13304, processor only)

| Model | Result of the app's short test |
|---|---|
| `llama3.2:latest`, `qwen3:4b-q4_K_M`, `qwen3.5:4b`, `gemma4:latest`, `mistral:latest` | accepted |
| `qwen3:4b` | turned down: thinking only |
| `gemma3:4b` | turned down: with Ollama's file, the engine can't hold replies to a fixed layout |

With `llama3.2:latest`, the whole app was run from setup to a finished Word document for the sample meeting: no
download, connections only to this computer (127.0.0.1), and Ollama's files unchanged. "Accepted" says
nothing about the quality of the minutes.

**Scored:** `qwen3:8b` got 95.8% on the seven test meetings, against 94.4% recorded for the built-in model
(`docs/baseline-results/ollama-qwen3-8b/report.md`). Anthony agreed to score it instead of `qwen3:4b-q4_K_M`,
because it is a model he uses.

**Wording:** approved by Anthony on 29 Dec 2026 and put in the README, privacy policy and Store texts. Left to
do: the Store submission, which he makes.

## Changes made at approval (29 Dec 2026)

Ollama's `qwen3:4b` is now Qwen3 4B **Thinking** 2507 (seen in its registry and in the model file's own
description), not the model this app uses. It can't switch its "thinking" off. So:

1. **Thinking-only models are turned down** with a plain message, including a plain `qwen3:4b` download.
2. **The quality test uses all seven meetings.** The original edition, `qwen3:4b-q4_K_M`, is a different file
   from the built-in model (2.62 GB, not 2.50 GB). Later changed to `qwen3:8b`; see "Scored" below.
3. **The short test is stricter:** it also turns down models that show their reasoning, that have no chat
   instructions in the file (Ollama's `gpt-oss:20b`), or whose answer to a simple question makes no sense.

Changes [MVP_SPEC.md](MVP_SPEC.md) sections 2 and 5, which say "Qwen3 4B only", "Ollama: not in the MVP" and "other copies (e.g. Ollama's) won't work".

## Objective

Let people who already have a model from Ollama use it, so they can skip the 2.5 GB download. It's an advanced choice; everyone else sees the same setup as today.

Anthony's request (29 Dec 2026): people can skip the download at the start and point to a model they already have from Ollama.

## Current behaviour

- Setup's "The AI model" page has one main button, **Download the AI model**. Under **Advanced**, "Load the model from a file" accepts only an exact copy of the app's own Qwen3 4B file.
- The app runs its own bundled engine (llama.cpp) on that file.

## Design

**The app's own engine opens Ollama's model file directly. Ollama is not used and doesn't need to be running.**

Ollama keeps each model as an ordinary model file (GGUF) in its `blobs` folder, with a small list file that says which one belongs to which name. The app reads the list, then opens the file in place, read-only. Nothing is copied or changed.

Why not connect to Ollama itself: with our own engine, the text length, "thinking" switch, repeat protection, cancel and privacy handling all stay as they are. Ollama's cloud models have no model file on the computer, so they can't be chosen.

**Checked so far (29 Dec 2026, in the cloud, on Linux):** the app's engine (b13304) opened our Qwen3 4B file under an Ollama-style name with no .gguf ending, and answered. **Not checked:** a file Ollama itself downloaded, any other model, or Windows.

## New behaviour

**Setup, "The AI model" page, under Advanced**
- New choice: **Use a model you already have from Ollama**. It lists the models found, with name and size.
- Choosing one marks the page as done; no download. **Next** goes to the usual computer test.
- If none are found, it says so and offers **Choose Ollama's models folder...**, for people who moved it.
- "Load the model from a file" (the exact built-in model, for computers without internet) stays as it is.

**Later**
- The same choice is available from Setup at any time, with a way back to the built-in model (downloading it only if it isn't there).
- The main window's "Download the AI model?" question doesn't appear when a chosen Ollama model is in place.

**Finding models**
- Look in the folder named by the `OLLAMA_MODELS` setting, else `.ollama\models` in the person's user folder.
- Read the list files under `manifests`, take the entry of type `application/vnd.ollama.image.model`, and match it to its file in `blobs`. Check that the file exists, has the listed size and starts with `GGUF`.
- Skip anything that doesn't pass. A damaged list file never stops the others from showing.

**Before a model is accepted**
- Warn if it is probably too big for the computer's memory.
- Run a short real test: the model must load and return a reply in the layout the app needs. If it fails, say "This model doesn't work with the app. Choose another, or download the built-in model", and keep the previous choice.
- Show once: "Only the built-in model, Qwen3 4B, has been tested with this app. Other models may miss or invent more. Check the minutes with extra care."

**While in use**
- The graphics-or-processor test and the speed estimates are kept separately for each model.
- If the file has gone (for example, removed in Ollama), the app says so and offers to choose another or download the built-in one. It never switches by itself.
- The problem report gives the model's name and size, never the folder path, because that contains the person's user name.

## Success criteria

1. On a PC with a working Ollama model, a person finishes setup with no download and makes minutes from the sample meeting.
2. It works with Ollama closed.
3. While using an Ollama model, the app makes no connection to anything outside the computer.
4. Ollama's files are unchanged afterwards.
5. A missing folder, damaged list, missing file, unsupported model and too-large model each give a plain sentence saying what to do.
6. Without opening Advanced, setup looks and works exactly as in 1.1.
7. All existing tests pass, and the Windows build passes.
8. With Ollama's `qwen3:8b`, all seven test meetings score within 3 points of the built-in model.

## Boundaries

- **Always:** open Ollama's files read-only; keep the built-in model as the default; keep every name, time and in-camera check on for every model.
- **Ask first:** any commit or push, unless Anthony has said yes for that session; public wording; adding other model sources.
- **Never:** download through Ollama; connect to Ollama or a cloud model; claim an untested model is as good as the built-in one.

## Public wording (needs Anthony's approval before it goes live)

- "The only internet use is downloading the AI model once" stays true, so existing privacy statements don't need to change.
- Add: one README line, a "What's new" for 1.2, a line in the certification notes, and new text on the setup page in place of "such as Ollama's, won't work".

## Out of scope (deferred)

- Downloading models through Ollama or from a list in the app.
- Connecting to a running Ollama, LM Studio or other server.
- Model files from other programs, such as LM Studio or AnythingLLM.
- Recommending particular larger models: needs scoring first.

## Plan

Each step ends with its tests passing.

1. **Find Ollama models** (new `minutes/ollama_models.py`): folder, list files, checks, with made-up folders as test data.
2. **Model choice** (`model_files.py`, settings, problem report): one place that answers "which model is in use, and is it ready?". Replace the direct uses of `model_files.MODEL`, `model_path()` and `is_installed()` in `minutes_app.py`, `setup_wizard.py` and `applog.py`.
3. **Checks before accepting** (`system_check.py`, `engine.py`): memory warning, short real test, speeds kept per model.
4. **Setup page and main window** (`setup_wizard.py`, `minutes_app.py`), with screenshots.
5. **Checkpoint: Anthony tries a build on his PC with a real Ollama model.** This is the first test of a file Ollama downloaded and of Windows, so do it before any polish.
6. **Scores** for `qwen3:8b` from Ollama (done). Warn Anthony first: about 1.5 hours for the seven meetings, longer if the cloud machine is slow.
7. **Wording, version 1.2 and the Store texts**, after his approval. This release also carries the summary fix already on main (959d67d).

**Main risk:** some Ollama models are packed in a way only Ollama can open. The short test catches them, but the list may show models that then fail. If `qwen3:4b-q4_K_M` itself fails, the design comes back to Anthony.

## Answers from Anthony (29 Dec 2026)

1. He has Ollama, with a model in it, on the PC he'll test on. Which model isn't known yet; ask at step 5.
2. Ollama only. Model files from other programs were considered and left out.
