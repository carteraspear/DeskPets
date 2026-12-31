"""Self-check for the assistant command, Claude Code connection, and import/export. Close the pets first."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, tkinter
from tkinter import filedialog, messagebox
import pets

tmp = tempfile.mkdtemp()  # leave the real files alone
at = lambda name: os.path.join(tmp, name)
pets.SETTINGS, pets.MY_PETS, pets.CLAUDE = at("settings.json"), at("my_pets.json"), at("claude/settings.json")
pets.RULES = {n: at(f"rules{i}/{os.path.basename(p)}") for i, (n, p) in enumerate(pets.RULES.items())}
open(pets.SETTINGS, "w").write("{}")  # not a first run

def run(cmd, **k): return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)
def ask(*args): return run([sys.executable, pets.__file__, "--ask", *args])
p = ask("Anyone?"); out, err = p.communicate(); assert (p.returncode, out) == (1, b"") and b"Ask in the chat" in err  # pets closed

root, everyone = pets.start(); fern, clamp = everyone
for x in everyone: pets.WIN and x.win.attributes("-disabled", True)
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
bash = "bash" if not pets.WIN else next(str(d / "bin/bash.exe") for d in pathlib.Path(shutil.which("git")).parents if (d / "bin/bash.exe").exists() and (d / "cmd").exists())
shells = [["powershell", "-NoProfile", "-Command", command], [bash, "-c", command]] if pets.WIN else [["sh", "-c", command], [bash, "-c", command]]
for shell in shells: assert answer(run(shell), "Second choice") == (0, "Second choice"), shell
if pets.WIN: assert answer(run("cmd /d /c " + command), "First choice") == (0, "First choice")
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

# the other assistants: only our marked block comes and goes
def connect(i): return [b for b in widgets(w) if isinstance(b, tkinter.Button) and b["text"] in ("Connect", "Disconnect")][i]
names = list(pets.RULES); assert len(names) == 3 and all(connect(i)["state"] == "disabled" for i in (1, 2, 3))  # none of them is on this PC
for i, (n, path_) in enumerate(pets.RULES.items(), 1):
    os.makedirs(os.path.dirname(path_)); mine = [b"", b"# Mine\r\nBe kind. \xc3\xa9", b"# Mine\n"][i - 1]
    if mine: open(path_, "wb").write(mine)
w.destroy(); pets.open_connect(root, everyone); w = pets.open_windows["AI assistants"]
for i, (n, path_) in enumerate(pets.RULES.items(), 1):
    mine = [b"", b"# Mine\r\nBe kind. \xc3\xa9", b"# Mine\n"][i - 1]
    connect(i).invoke(); got = open(path_, "rb").read(); assert got.startswith(mine) and pets.ask_command().encode() in got and connect(i)["text"] == "Disconnect" and n.split(" (")[0].encode() in got
    pets.connect_rules(n, True); assert open(path_, "rb").read() == got  # twice changes nothing
    open(path_, "ab").write(b"after\n")
snap(w, "shot-connect.png")
for i, path_ in enumerate(pets.RULES.values(), 1):
    connect(i).invoke(); left = open(path_, "rb").read(); assert b"DeskPets" not in left and left.endswith(b"after\n") and (i != 2 or left == b"# Mine\r\nBe kind. \xc3\xa9\nafter\n"), left
os.remove(pets.RULES[names[0]]); connect(1).invoke(); connect(1).invoke(); assert not os.path.exists(pets.RULES[names[0]])  # leaves no empty file
over = os.path.join(os.path.dirname(pets.RULES[names[0]]), "AGENTS.override.md"); open(over, "w").write("x\n"); connect(1).invoke(); assert "DeskPets" in open(over).read(); connect(1).invoke(); assert open(over).read() == "x\n"
for hurt in (pets.BLOCK[0], pets.BLOCK[1] + pets.BLOCK[0], pets.BLOCK[0] * 2 + pets.BLOCK[1] * 2):
    open(over, "w").write(hurt)
    try: pets.connect_rules(names[0], False); raise SystemExit("changed a damaged file")
    except ValueError: assert open(over).read() == hurt
box = next(b for b in widgets(w) if b.winfo_class() == "TCombobox")
for n in pets.PASTE:
    box.set(n); box.event_generate("<<ComboboxSelected>>"); root.update(); assert any(b.winfo_class() == "Label" and b["text"] == pets.PASTE[n] for b in widgets(w))
snap(w, "shot-connect2.png")

# export, then import, gives the same pet
errors, path = [], at("Blue.deskpet")
messagebox.showerror = lambda t, m, **k: errors.append(m)
def save_as(**k): save_as.name = k["initialfile"]; return path
filedialog.asksaveasfilename = save_as; filedialog.askopenfilename = lambda **k: path
slot = pets.new_slot('Blue: "1"'); front, side, pal = pets.TEMPLATES["Cat"]; errors.clear()
slot.update(personality="Grumpy", phrases={"Grumpy": ["mrow"]}, bubble={"Background": "#ddeeff", "Flower": "#ffffff"}, front=[[pal.get(c, ".") for c in r] for r in front], side=[[pal.get(c, ".") for c in r] for r in side])
pets.slots.append(slot); pets.add_drawn(root, everyone, slot)
pets.open_pets(root, everyone); mw = pets.open_windows["My pets"]
[b for b in widgets(mw) if isinstance(b, tkinter.Button) and b["text"] == "Export"][2].invoke(); assert save_as.name == "Blue 1" and "shown" not in json.load(open(path))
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

# built-in pets export too, looking the same
for i, pet in enumerate((fern, clamp)):
    [b for b in widgets(mw) if isinstance(b, tkinter.Button) and b["text"] == "Export"][i].invoke()
    got = pets.import_pet(path); pal = pets.palette(pet.key); assert save_as.name == pet.name == got["name"] and got["personality"] == pet.who["personality"] and got["squeak"] == pet.who["squeak"]
    assert got["front"] == [[pal.get(c, ".") for c in r] for r in pet.art["open"]] and pets.drawn(got["side"])

# pictures become pets
import ctypes, struct
def bmp(path, rows):  # rows of (r, g, b)
    w, h = len(rows[0]), len(rows); pad = b"\0" * (-3 * w % 4)
    body = b"".join(b"".join(bytes(c[::-1]) for c in r) + pad for r in rows[::-1])
    open(path, "wb").write(b"BM" + struct.pack("<IHHI", 54 + len(body), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(body), 0, 0, 0, 0) + body)
cat = pets.template("Cat")["front"]; green = (10, 200, 30)
cat[15][15] = "#3a3c46"  # a gap closed in by the tail; only background that reaches the edge is cleared, so white tummies survive
def big(z, back=green): return [[back if c == "." else tuple(pets.rgb(c)) for c in r for _ in range(z)] for r in cat for _ in range(z)]
for z in (1, 3, 22, 31):
    bmp(at("Tabby cat.bmp"), big(z)); got = pets.import_picture(at("Tabby cat.bmp")); assert got["front"] == cat and got["name"] == "Tabby cat" and not pets.drawn(got["side"]), z
# see-through PNG and GIF, written by Tk itself; and off-centre in a wide picture
img = tkinter.PhotoImage(master=root, width=20, height=20)
for y, r in enumerate(cat):
    for x, c in enumerate(r):
        if c != ".": img.put(c, (x, y))
for kind in ("png", "gif"):
    img.zoom(7).write(at("p." + kind), format=kind); assert pets.import_picture(at("p." + kind))["front"] == cat, kind
wide = [[green] * 90 for _ in range(50)]
for y, r in enumerate(big(2)): wide[y + 4][33:73] = r
bmp(at("w.bmp"), wide); got = pets.import_picture(at("w.bmp"))["front"]; assert sum(c != "." for r in got for c in r) > 150 and any(c != "." for c in got[19]) and "#0ac81e" not in str(got)
bmp(at("big.bmp"), [[(x % 256, y % 256, 90) for x in range(900)] for y in range(500)]); got = pets.import_picture(at("big.bmp"))["front"]; assert all(len(r) == 20 for r in got) and pets.drawn(got)
bmp(at("blank.bmp"), [[green] * 30] * 30); open(at("fake.png"), "w").write("hello"); open(at("cut.bmp"), "wb").write(open(at("big.bmp"), "rb").read()[:40])
for n in ("blank.bmp", "fake.png", "cut.bmp", "missing.png"):
    try: pets.import_picture(at(n)); raise SystemExit(n)
    except ValueError: pass
filedialog.askopenfilename = lambda **k: at("Tabby cat.bmp"); messagebox.askyesno = lambda *a, **k: True
odd.remove(); pets.show_pets(mw); button(mw, "Import").invoke(); assert everyone[4].name == "Tabby cat" and not everyone[4].hidden
root.destroy()
print("ok")
