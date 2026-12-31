# DeskPets

Pixel pets for Windows, Mac and Linux. You start with Braid, a grey tabby cat, and can recolor Braid or draw your own. Pets wander along the taskbar, panel or Dock, squeak when picked up, fall when dropped, enjoy a treat, and can relay questions from Claude Code and other AI assistants in a speech bubble.

## Install

Download the file for your computer from the [latest release](../../releases/latest). You don't need Python.

### Windows

Open `DeskPets-Setup.exe` and follow the steps. It installs just for you, so it doesn't need an administrator. If Windows warns you, [see below](#if-windows-warns-you-or-blocks-it).

### Linux Mint, Ubuntu and Debian

Double-click `deskpets.deb` and choose **Install Package**, or run this in the folder with the download:

```
sudo apt install ./deskpets.deb
```

DeskPets is then in your menu. It needs Linux Mint 21, Ubuntu 22.04, Debian 12 or later. The pets are made for X11 desktops, which Linux Mint uses by default. On Wayland desktops they may not stay on top or find the panel.

### Mac

1. Choose **Apple** for a Mac with an M-series chip, or **Intel** for an older one. The Apple menu, **About This Mac**, tells you which you have.
2. Open the `.dmg` and drag DeskPets into **Applications**.
3. Open DeskPets. The first time, your Mac will say it can't check the app, because it isn't signed with a paid Apple certificate. Check your download first (see below), then open **System Settings**, **Privacy & Security**, scroll down and choose **Open Anyway**.

Right-click a pet, or hold Control and click, for its menu.

### Check your download

Each file has a matching `.sha256` file on the release page. The long codes should be the same:

- **Linux:** `sha256sum deskpets.deb`
- **Mac:** `shasum -a 256 DeskPets-Mac-Apple.dmg`
- **Windows:** see the next section.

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

On Windows:

1. Install Python 3.12 or later from [python.org](https://www.python.org/downloads/). Tick **Add python.exe to PATH** in the installer.
2. On this page, choose **Code**, then **Download ZIP**, and extract it.
3. In PowerShell, in that folder, run:

```powershell
pythonw pets.py
```

There is nothing else to install.

On Linux, install `python3-tk` and `python3-pil`, then run `python3 pets.py`. On a Mac, install Python from [python.org](https://www.python.org/downloads/), run `pip3 install pillow`, then `python3 pets.py`.

## Use

Right-click a pet for its menu:

- **Settings:** start with your computer, squeak, walk around, minutes to wait for an answer, connect an AI assistant, check for updates, uninstall.
- **My pets:** up to five pets. Create one from a template or from scratch, and change names, personalities, phrases, colors, speech bubbles and squeaks. Drawing saves as you go. **Export** saves a pet as a `.deskpet` file to share. **Import a pet** adds one from a `.deskpet` file, or turns a picture (PNG, BMP, GIF, JPG, TIFF or ICO) into a pet. Small pixel art on a plain or see-through background works best.

## Update

Right-click a pet, choose **Settings**, then **Check for updates**. If there's a newer version, DeskPets asks first, then downloads it, checks it against its published code, installs it and brings your pets back. Your pets and settings are kept. On Linux you'll be asked for your password.

Version 1.6 and older don't have this button. Close the pets and install the newer file over the old one; your pets and settings are kept. If you run it from a Git copy, the button updates that copy with Git.

## Uninstall

Right-click a pet, choose **Settings**, then **Uninstall DeskPets**. It asks first, then removes your settings, the pets you drew, the shortcuts, the connections to AI assistants and the program. On Linux you'll be asked for your password. On Windows, removing DeskPets from Windows Settings, under **Apps**, does the same. Removing it with your Linux software manager, or dragging the Mac app to the Trash, leaves your settings and pets behind. Pets you exported are kept. If you run it from a Git copy of this project, the project folder stays.

## Connect an AI assistant

Go to **Settings**, then **Connect an AI assistant**.

- **Claude Code, ChatGPT (Codex), Gemini (Gemini CLI and Antigravity) and GitHub Copilot CLI:** click **Connect**. For Claude Code this adds two hooks to its settings. For the others it adds a marked block to the instructions file they read, and **Disconnect** removes only that block.
- **Cursor, Copilot in VS Code, Windsurf, Cline, opencode and others:** pick yours from the list, copy the instructions and paste them where it says.

The assistant has to be able to run commands on your computer, so the ChatGPT and Gemini websites and phone apps can't reach your pets. With the pets closed, or with no answer in time, the assistant asks in its own app as usual. Clicking the flower on a question does the same.

The command prints your answer, or exits with code 1 when nobody answered. With the Python version it looks like this:

```
python pets.py --ask "Deploy now?" --option "Yes" --option "Later" --from "My assistant"
```

## Security and privacy

- DeskPets collects nothing. It goes online only when you press **Check for updates**, to get the version number and the update from this GitHub page. Settings and drawings stay on your computer, in `%APPDATA%\DeskPets` on Windows, `~/.local/share/DeskPets` on Linux and `~/Library/Application Support/DeskPets` on a Mac, or in the project folder when you run it with Python.
- Questions travel over a local pipe that never touches the network. Both sides prove they know a random key stored in `pipe.key`, so another user on the computer can't ask or answer in your name. A program already running as you can read that key, as it can any of your files.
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
python test_update.py
pyinstaller DeskPets.spec
python test_exe.py
```

`python3 build_linux.py` makes `deskpets.deb` on Linux. On Windows, PyInstaller makes `dist/DeskPets`, and on a Mac `dist/DeskPets.app` (run `python build_linux.py icon` first). [Inno Setup](https://jrsoftware.org/isinfo.php) turns the Windows folder into the installer with `ISCC installer.iss`. The `test_install` checks install and uninstall for real, so only run them on a throwaway machine. To release, set `VERSION` in `pets.py` and push a matching tag. A tag such as `v1.7` makes GitHub do all of the above and publish the release.

## License

[MIT](LICENSE). You can use, change and share it, as long as you keep the copyright notice.
