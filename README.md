# DeskPets

Two pixel pets for the Windows desktop. Clamp is a productive binder clip and Fern is a shy fawn with moth wings. They wander along the taskbar, squeak when picked up, fall when dropped, and can relay questions from Claude Code in a speech bubble.

## Run

Needs Windows and Python 3.12 or later from python.org. Nothing else to install. Put this folder at `DeskPets` in your user folder, then:

```
pythonw %USERPROFILE%\DeskPets\pets.py
```

Right-click a pet for its menu:

- **Settings:** start with Windows, squeak, walk around, minutes to wait for an answer, connect an AI assistant, uninstall.
- **My pets:** up to five pets. Create one from a template or from scratch, and change names, personalities, phrases, colors, speech bubbles and squeaks. **Export** saves a pet you drew as a `.deskpet` file to share, and **Import a pet** adds one from a file.

## Build the .exe

```
pip install pyinstaller
pyinstaller DeskPets.spec
python test_exe.py
```

This makes `dist/DeskPets`, which runs without Python. It is not code-signed, so Windows may warn about it, and Smart App Control blocks it.

## Other AI assistants

Settings, then **Connect an AI assistant**, gives you instructions to paste into any assistant that can run commands. They use this command, which prints the answer, or exits with code 1 when nobody answered:

```
python pets.py --ask "Deploy now?" --option "Yes" --option "Later" --from "My assistant"
```

## Claude Code questions

The same screen has a **Connect** button for Claude Code. To do it by hand, add this to `.claude/settings.json` in your user folder. Clamp asks multiple-choice questions, and Fern asks when a reply ends in a question. With the pets closed, or with no answer in time, Claude Code asks as usual.

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "AskUserQuestion",
        "hooks": [{ "type": "command", "command": "python \"$HOME/DeskPets/pets.py\" --hook", "timeout": 200 }]
      }
    ],
    "Stop": [
      {
        "hooks": [{ "type": "command", "command": "python \"$HOME/DeskPets/pets.py\" --hook", "timeout": 200 }]
      }
    ]
  }
}
```

The command uses Git Bash, which comes with Git for Windows.

## Test

Close the pets, then run `python test_pets.py` and `python test_share.py` and `python test_uninstall.py`. Each opens real windows for a few seconds.
