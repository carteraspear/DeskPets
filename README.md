# DeskPets

Pixel pets for the Windows desktop. You start with Braid, a grey tabby cat, and can recolor Braid or draw your own. Pets wander along the taskbar, squeak when picked up, fall when dropped, enjoy a treat, and can relay questions from Claude Code and other AI assistants in a speech bubble.

## Install

1. Download `DeskPets-Setup.exe` from the [latest release](../../releases/latest).
2. Open it and follow the steps. It installs just for you, so it doesn't need an administrator.

The pets start when it finishes, and DeskPets is in your Start menu. You don't need Python. To update, close the pets and run the newer `DeskPets-Setup.exe`; your pets and settings are kept.

## If Windows warns you or blocks it

DeskPets is free and isn't code-signed. Signing certificates cost money every year, so Windows can't tell who made it and may stop you the first time. That warning means "unknown publisher". It doesn't mean Windows found something wrong, but it doesn't mean the app is safe either, so check the download first.

### 1. Check your download

Open PowerShell in the folder with the download and run:

```powershell
Get-FileHash .\DeskPets-Setup.exe
```

The long code should match the one in `DeskPets-Setup.exe.sha256` on the [release page](../../releases/latest). If it doesn't match, delete the file and don't run it. Every release is built and tested from this code by GitHub, and you can read the [build steps](.github/workflows/build.yml).

### 2. Allow it

Which message do you see?

- **"Windows protected your PC" (SmartScreen).** Click **More info**, then **Run anyway**. You only need to do this once.
- **Your browser says the file isn't commonly downloaded.** Open the browser's downloads list, find `DeskPets-Setup.exe`, and choose **Keep**.
- **To skip the SmartScreen message,** right-click `DeskPets-Setup.exe` *before* opening it, choose **Properties**, tick **Unblock**, and click **OK**.
- **Your antivirus removed it.** Unsigned apps packaged from Python are sometimes flagged by mistake. If you'd rather not add an exception, run it with Python.
- **A work or school PC blocks it.** Ask whoever manages the PC.

### Run it with Python instead

1. Install Python 3.12 or later from [python.org](https://www.python.org/downloads/). Tick **Add python.exe to PATH** in the installer.
2. On this page, choose **Code**, then **Download ZIP**, and extract it.
3. In PowerShell, in that folder, run:

```powershell
pythonw pets.py
```

There is nothing else to install.

## Use

Right-click a pet for its menu:

- **Settings:** start with Windows, squeak, walk around, minutes to wait for an answer, connect an AI assistant, uninstall.
- **My pets:** up to five pets. Create one from a template or from scratch, and change names, personalities, phrases, colors, speech bubbles and squeaks. Drawing saves as you go. **Export** saves a pet as a `.deskpet` file to share. **Import a pet** adds one from a `.deskpet` file, or turns a picture (PNG, BMP, GIF, JPG, TIFF or ICO) into a pet. Small pixel art on a plain or see-through background works best.

## Uninstall

Right-click a pet, choose **Settings**, then **Uninstall DeskPets**. It asks first, then removes your settings, the pets you drew, the shortcuts, the connections to AI assistants and the program. Removing DeskPets from Windows Settings, under **Apps**, does the same. Pets you exported are kept. If you run it from a Git copy of this project, the project folder stays.

## Connect an AI assistant

Go to **Settings**, then **Connect an AI assistant**.

- **Claude Code, ChatGPT (Codex), Gemini (Gemini CLI and Antigravity) and GitHub Copilot CLI:** click **Connect**. For Claude Code this adds two hooks to its settings. For the others it adds a marked block to the instructions file they read, and **Disconnect** removes only that block.
- **Cursor, Copilot in VS Code, Windsurf, Cline, opencode and others:** pick yours from the list, copy the instructions and paste them where it says.

The assistant has to be able to run commands on your PC, so the ChatGPT and Gemini websites and phone apps can't reach your pets. With the pets closed, or with no answer in time, the assistant asks in its own app as usual. Clicking the flower on a question does the same.

The command prints your answer, or exits with code 1 when nobody answered. With the Python version it looks like this:

```
python pets.py --ask "Deploy now?" --option "Yes" --option "Later" --from "My assistant"
```

## Security and privacy

- DeskPets makes no internet connections and collects nothing. Settings and drawings stay on your PC, in `%APPDATA%\DeskPets`, or in the project folder when you run it with Python.
- Questions travel over a local Windows pipe. Both sides prove they know a random key stored in `pipe.key`, so another user on the PC can't ask or answer in your name. A program already running as you can read that key, as it can any of your files.
- Your assistant acts on the answers you give a pet, so read the question before you click.
- Pet files are plain data. Importing one never runs code.

Found a security problem? Please open an issue saying so, and leave out the details of how to exploit it.

## Build and test

Close the pets first. The tests open real windows for a few seconds.

```
pip install pyinstaller
python test_pets.py
python test_share.py
python test_uninstall.py
python test_security.py
python test_first_run.py
pyinstaller DeskPets.spec
python test_exe.py
```

This makes `dist/DeskPets`. [Inno Setup](https://jrsoftware.org/isinfo.php) turns that into the installer with `ISCC installer.iss`. `test_install.py` installs and uninstalls for real, so it only runs on GitHub. Pushing a tag such as `v1.0` makes GitHub do all of the above and publish the release.

## License

[MIT](LICENSE). You can use, change and share it, as long as you keep the copyright notice.
