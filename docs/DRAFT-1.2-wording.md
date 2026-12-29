# Draft public wording for version 1.2

**A draft for Anthony to approve. None of this is live.** Nothing here goes into the README, website, Store or
main branch until he says so. Before changing Store texts, ask whether he has edited them in Partner Center.

## 1. Store: What's new in this version

- Already use Ollama? You can now use a model you already have and skip the 2.5 GB download. In Setup, on the AI model page, click Advanced.
- The app tests a model before using it, and tells you if it won't work.
- The built-in model is still the one we recommend and test. Check minutes from other models with extra care.
- Fixed: item summaries no longer include sentences such as "A motion was tabled to...".
- The Generate minutes button is easier to spot.
- Your meetings still never leave your computer.

## 2. README

Replace the last sentence of setup step 3, "It must be that exact file; other copies of Qwen, such as Ollama's,
won't work.", with:

> It must be that exact file. If you already have a model from [Ollama](https://ollama.com), you can use it
> instead and skip the download: click **Advanced**, choose it and click **Use this model**. The app opens the
> file directly, without changing it, and Ollama doesn't need to be running. Only the built-in model, Qwen3 4B,
> is fully tested with this app, so check minutes from other models with extra care.

## 3. Privacy policy (website)

The spec expected no change here, but one sentence would no longer be true for everyone: uninstalling doesn't
remove a model that belongs to Ollama. Replace the "The AI model" line with:

> **The AI model.** About 2.5 GB, stored in the app's folder. If you choose to use a model you already have from
> Ollama, the app only reads that file where it is; it never changes or copies it.

And add after "Uninstalling the app removes its folder: settings, logs and the AI model.":

> A model that belongs to Ollama stays where it is.

## 4. Store: notes for certification (add at the end)

> Optional: people who already have a model from Ollama can use it instead of the download (Setup > AI model >
> Advanced). The app reads that file on the same computer; it doesn't start or connect to Ollama. Not needed for
> testing.

## 5. Words on the new setup page (already in the test version)

- Heading: "Use a model you already have from Ollama"
- "Skips the download. Ollama doesn't need to be running, and its files are not changed."
- When a model is in use: "The app is using qwen3:8b, a model you already have from Ollama. Nothing needs to be downloaded."
- Shown once: "Only the built-in model, Qwen3 4B, has been tested with this app. Other models may miss or invent more. Check the minutes with extra care."
- None found: "No models from Ollama were found on this computer. If you moved Ollama's models to another folder, choose that folder below."
- Too big: "This model is 9.3 GB and is probably too big for this computer's memory. It may be very slow, or not work at all. Try it anyway?"
- Doesn't work: "(name) doesn't work with this app. Nothing was changed: the app is still using (name)." or "... Choose another, or download the built-in model."
- Thinking-only: "(name) always writes out its thinking first, which is slow and could end up in your minutes, so the app can't use it."
- Removed in Ollama: "The model you chose from Ollama (name) is no longer where it was. It may have been removed or updated in Ollama."
