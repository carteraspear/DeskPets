# DeskPets

Two pixel pets for the Windows desktop. Clamp is a productive binder clip and Fern is a shy fawn with moth wings. They wander along the taskbar, squeak when picked up, fall when dropped, and can relay questions from Claude Code in a speech bubble.

## Run

Needs Windows and Python 3.12 or later from python.org. Nothing else to install. Put this folder at `DeskPets` in your user folder, then:

```
pythonw %USERPROFILE%\DeskPets\pets.py
```

Right-click a pet for its menu:

- **Settings:** start with Windows, squeak, walk around, minutes to wait for an answer.
- **Appearance:** draw up to three pets of your own, change names and personalities, change colors.

"Start with Windows" copies a shortcut named `DeskPets.lnk` from this folder, so make one that runs `pythonw pets.py` first.

## Claude Code questions

Add this to `.claude/settings.json` in your user folder. Clamp asks multiple-choice questions, and Fern asks when a reply ends in a question. With the pets closed, or with no answer in time, Claude Code asks as usual.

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

Close the pets, then run `python test_pets.py`. It opens real windows for a few seconds.
