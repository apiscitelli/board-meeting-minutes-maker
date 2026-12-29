# Releasing Board Meeting Minutes Maker to the Microsoft Store

The Store product is reserved under the Partner Center account **anthonyp@outlook.com**
(product ID 9P09JFJ35TF7). Sign in to Partner Center with that account for every step below.

## 1. Build the package (automatic)

Every push to `main` runs the **Windows build** workflow on GitHub. Besides the tests and the
test zip, it:

1. builds the app with PyInstaller (`tools/build_app.py`);
2. makes the Store package with `tools/make_msix.py` (Windows SDK `makepri` and `makeappx`),
   using `packaging/AppxManifest.xml` (identity from Partner Center, `runFullTrust`);
   the version is `<major>.<minor>.<build number>.0` from `__version__` in `minutes/__init__.py`
   (1.0 builds were `1.0.<build number>.0`; 1.1 builds are `1.1.<build number>.0`; 1.2 builds are
   `1.2.<build number>.0`), so every build is
   newer than the last;
3. signs a copy with a throwaway test certificate, installs it on GitHub's Windows machine,
   runs the self-test through the installed package, checks the data folder, uninstalls it and
   checks nothing is left behind;
4. publishes two downloads on the run's page:
   - **BoardMeetingMinutesMaker-Store-package**: the unsigned `.msix` to upload to Partner Center;
   - **BoardMeetingMinutesMaker-Test-install**: the test-signed copy, its certificate and
     `Install-Test.bat`, for trying it on a PC first.

## 2. Try it on a PC

Download **BoardMeetingMinutesMaker-Test-install**, unzip it, double-click `Install-Test.bat` and
allow it. Check: the app opens from the Start menu; setup downloads the model; the computer test runs;
minutes are made from the sample transcript; About shows the right build; uninstalling (Start menu,
right-click, Uninstall) removes the app and its data folder.

Optionally run the **Windows App Certification Kit** (Start menu, "Windows App Cert Kit", part of the
Windows SDK) on the `.msix` from the Store-package download; the Store runs the same checks.

## 3. Submit

In Partner Center, open Board Meeting Minutes Maker, start a submission and:

1. **Packages**: upload the `.msix` from **BoardMeetingMinutesMaker-Store-package**.
2. **Properties, age rating, Store listing, pricing (free)**: use the text in `docs/store-listing.md`
   (step 9).
3. **Submission options / restricted capabilities**: the package uses `runFullTrust` because it is a
   desktop app that runs its own AI engine on the computer. Suggested explanation: "Desktop app
   (Python/Tkinter) packaged as MSIX. Full trust is needed to start the bundled local AI engine
   (llama.cpp) as a child process. No data leaves the computer; the only network use is a one-time
   download of the AI model, which the user starts."
4. Submit for certification.

For each later release, push to `main`, wait for a green build, test, and upload the new `.msix`
in a new submission.
