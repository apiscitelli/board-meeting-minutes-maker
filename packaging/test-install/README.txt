Board Meeting Minutes Maker - test install (before the Microsoft Store)
======================================================================

This is the same package that goes to the Microsoft Store, signed with a temporary
test certificate so it can be installed before the Store publishes it.

To install:
  1. Unzip this folder.
  2. Double-click Install-Test.bat and click Yes when Windows asks for permission.
     (It trusts this build's test certificate, then installs or updates the app.)
  3. Open "Board Meeting Minutes Maker" from the Start menu.

To uninstall: Start menu > right-click the app > Uninstall. Its settings, logs and
AI model are removed with it.

The installed app keeps its files separately from the test zip version, so it will
ask to download the AI model again (or use Setup > AI model > Advanced > Load the
model from a file, and pick %LOCALAPPDATA%\MeetingMinutes\models\Qwen3-4B-Q4_K_M.gguf
if the zip version already downloaded it).

Nothing is sent to the cloud. The only internet use is the one-time model download.
