"""Self-check for the assistant command, Claude Code connection, and import/export. Close the pets first."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, tkinter
from tkinter import filedialog, messagebox
import pets

tmp = tempfile.mkdtemp()  # leave the real files alone
at = lambda name: os.path.join(tmp, name)
pets.SETTINGS, pets.MY_PETS, pets.CLAUDE = at("settings.json"), at("my_pets.json"), at("claude/settings.json")

def run(cmd, **k): return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)
def ask(*args): return run([sys.executable, pets.__file__, "--ask", *args])
p = ask("Anyone?"); out, err = p.communicate(); assert (p.returncode, out) == (1, b"") and b"Ask in the chat" in err  # pets closed

root, everyone = pets.start(); fern, clamp = everyone
for x in everyone: x.win.attributes("-disabled", True)
def widgets(w): return [w] + [x for c in w.winfo_children() for x in widgets(c)]
def button(w, text): return next(b for b in widgets(w) if isinstance(b, tkinter.Button) and b["text"].startswith(text))
def wait(cond, n=600):  # up to 30 seconds, for slow machines
    for _ in range(n):
        root.update(); pets.time.sleep(0.05)
        if cond(): return
    raise AssertionError("timed out")
def snap(w, name):
    if "--shots" not in sys.argv: return
    from PIL import ImageGrab
    for _ in range(10): root.update(); pets.time.sleep(0.05)
    ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(name)
def answer(p, text):
    wait(lambda: clamp.shown); button(clamp.bubble.win, text).invoke(); wait(lambda: p.poll() is not None)
    return p.returncode, p.stdout.read().decode().strip()

# the command, exactly as handed out, in all three shells
command = pets.ask_command()
# Git Bash by its full path: plain "bash" can be Windows' own Linux launcher
bash = next(str(d / "bin/bash.exe") for d in pathlib.Path(shutil.which("git")).parents if (d / "bin/bash.exe").exists() and (d / "cmd").exists())
shells = [["powershell", "-NoProfile", "-Command", command], [bash, "-c", command]]
for shell in shells: assert answer(run(shell), "Second choice") == (0, "Second choice"), shell
assert answer(run("cmd /d /c " + command), "First choice") == (0, "First choice")
p = ask("Caf\u00e9?", "--option", "Oui \u00e9", "--from", "Helper"); wait(lambda: clamp.shown); assert clamp.shown["from"] == "Helper"
assert answer(p, "Oui") == (0, "Oui \u00e9")
assert answer(ask("Open?"), "Answer in the app") == (1, "")
p = ask(" "); p.communicate(); assert p.returncode == 1

# Claude Code: adds and removes only our hooks
os.makedirs(at("claude")); other = {"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
json.dump(other, open(pets.CLAUDE, "w"))
pets.open_settings(root, everyone); button(pets.open_windows["Settings"], "Connect an AI").invoke(); w = pets.open_windows["AI assistants"]
button(w, "Connect").invoke(); got = json.load(open(pets.CLAUDE))
assert pets.claude_connected() and got["theme"] == "dark" and got["hooks"]["Stop"][0] == other["hooks"]["Stop"][0] and len(got["hooks"]["Stop"]) == 2
h = got["hooks"]["PreToolUse"][0]; assert h["matcher"] == "AskUserQuestion" and os.path.exists(h["hooks"][0]["command"]) and os.path.exists(h["hooks"][0]["args"][0])
pets.connect_claude(True); assert json.load(open(pets.CLAUDE)) == got  # twice changes nothing
snap(w, "shot-connect.png")
button(w, "Disconnect").invoke(); assert json.load(open(pets.CLAUDE)) == other
open(pets.CLAUDE, "w").write("{broken"); w.destroy(); pets.open_connect(root, everyone); w = pets.open_windows["AI assistants"]
assert button(w, "Connect")["state"] == "disabled" and open(pets.CLAUDE).read() == "{broken"
os.remove(pets.CLAUDE); pets.connect_claude(True); assert pets.claude_connected()  # no file yet
button(w, "Try it").invoke(); wait(lambda: clamp.shown); button(clamp.bubble.win, "Yes").invoke()

# export, then import, gives the same pet
errors, path = [], at("Blue.deskpet")
messagebox.showerror = lambda t, m, **k: errors.append(m)
def save_as(**k): save_as.name = k["initialfile"]; return path
filedialog.asksaveasfilename = save_as; filedialog.askopenfilename = lambda **k: path
slot = pets.new_slot('Blue: "1"'); front, side, pal = pets.TEMPLATES["Cat"]
slot.update(personality="Grumpy", phrases={"Grumpy": ["mrow"]}, bubble={"Background": "#ddeeff", "Flower": "#ffffff"}, front=[[pal.get(c, ".") for c in r] for r in front], side=[[pal.get(c, ".") for c in r] for r in side])
pets.slots.append(slot); pets.add_drawn(root, everyone, slot)
pets.open_pets(root, everyone); mw = pets.open_windows["My pets"]
button(mw, "Export").invoke(); assert save_as.name == "Blue 1" and "shown" not in json.load(open(path))
button(mw, "Import").invoke(); new = everyone[3]
assert not new.hidden and {**new.slot, "shown": False} == slot and new.slot is not slot and new.phrases() == ["mrow"]
assert len(json.load(open(pets.MY_PETS))) == 2
snap(mw, "shot-mypets2.png")
good = json.load(open(path))
bad = ["", "[]", "{}", "null", "[" * 100000, json.dumps({**good, "deskpet": 2}), json.dumps({**good, "front": pets.blank()}), json.dumps({**good, "front": good["front"][:5]}),
       json.dumps({**good, "side": [["red"] * 20] * 20}), json.dumps({**good, "front": [[1] * 20] * 20}), " " * 1000001]
for text in bad:
    open(path, "w").write(text); button(mw, "Import").invoke()
open(path, "wb").write(b"\xff\xfe\x00"); button(mw, "Import").invoke()
assert len(errors) == len(bad) + 1 and len(everyone) == 4, (len(errors), len(everyone))
json.dump({**good, "name": "A\u202e\nB" + "x" * 50, "personality": "Evil", "phrases": {"Cheerful": ["  hi ", 3]}}, open(path, "w"))
button(mw, "Import").invoke(); odd = everyone[4]
assert odd.name.startswith("AB") and len(odd.name) <= 20 and odd.who["personality"] == "Cheerful" and odd.phrases() == ["hi"]
assert button(mw, "Import")["state"] == "disabled"  # five pets
root.destroy()
print("ok")
