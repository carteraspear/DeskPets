"""Self-check: drives the real pets and the real hook. Close the pets first, then: python test_pets.py"""
import json, os, subprocess, sys, tempfile, tkinter
import pets

assert pets.find_question("Done.\n\nWant me to **push** it?") == "Want me to push it?"
assert pets.find_question("Why? Because.") is None and pets.find_question("") is None
tmp = tempfile.mkdtemp()  # leave the real settings, drawings and startup shortcut alone
pets.SETTINGS, pets.MY_PETS, pets.STARTUP, pets.SHORTCUT = (os.path.join(tmp, n) for n in ("settings.json", "my_pets.json", "startup.lnk", "DeskPets.lnk"))
open(pets.SHORTCUT, "w").close()
for a in [pets.CLAMP, pets.FERN] + pets.FERN_WALK + pets.CLAMP_WALK:
    assert len(a) == 20 and all(len(r) == 20 for r in a)

def run_hook(ev):
    p = subprocess.Popen([sys.executable, pets.__file__, "--hook"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(json.dumps(ev).encode()); p.stdin.close()
    return p

STOP = {"hook_event_name": "Stop", "last_assistant_message": "Done.\n\nPush it?", "cwd": "C:/x/demo"}
p = run_hook(STOP); assert p.stdout.read() == b"" and p.wait() == 0  # pets closed: stays silent

root, clamp, fern = pets.start()
# ignore the real mouse, so using the computer during the test can't change the result
for pet in clamp.all: pet.win.attributes("-disabled", True)
make = pets.Bubble.__init__
def make_disabled(self, *a, **k): make(self, *a, **k); self.win.attributes("-disabled", True)
pets.Bubble.__init__ = make_disabled
def widgets(w): return [w] + [x for c in w.winfo_children() for x in widgets(c)]
def wait(cond, n=200):
    for _ in range(n):
        root.update(); pets.time.sleep(0.05)
        if cond(): return
    raise AssertionError("timed out")
def click(pet, text):
    next(w for w in widgets(pet.bubble.win) if isinstance(w, tkinter.Button) and w["text"].startswith(text)).invoke()
def shot(pet, name):
    if "--shots" not in sys.argv: return
    from PIL import ImageGrab
    for _ in range(10): root.update(); pets.time.sleep(0.05)
    b = pet.bubble; x, y = b.win.winfo_x(), b.win.winfo_y()
    ImageGrab.grab((x, y, x + b.w, pet.y + pet.size)).save(name)
def result(p):
    wait(lambda: p.poll() is not None); return p.stdout.read()

two = {"questions": [
    {"question": "Which database?", "header": "DB", "multiSelect": False, "options": [
        {"label": "SQLite", "description": "One file, nothing to install"}, {"label": "Postgres", "description": "A server, better for many users"}]},
    {"question": "Which extras? \u00e9", "header": "X", "multiSelect": True, "options": [{"label": "Logs", "description": ""}, {"label": "Tests", "description": ""}]}]}
p = run_hook({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "tool_input": two, "cwd": "C:/x/demo"})
wait(lambda: clamp.shown); shot(clamp, "shot-clamp.png"); click(clamp, "SQLite")
for w in widgets(clamp.bubble.win):
    if isinstance(w, tkinter.Checkbutton): w.invoke()
    if isinstance(w, tkinter.Entry): w.insert(0, "Docs")
click(clamp, "Send")
o = json.loads(result(p))["hookSpecificOutput"]
assert o["permissionDecision"] == "allow" and o["updatedInput"]["questions"] == two["questions"]
assert o["updatedInput"]["answers"] == {"Which database?": "SQLite", "Which extras? \u00e9": "Logs, Tests, Docs"}, o

p = run_hook(STOP); wait(lambda: fern.shown); shot(fern, "shot-fern.png"); click(fern, "Yes")
r = json.loads(result(p)); assert r["decision"] == "block" and r["reason"].endswith("Their answer: Yes")
p = run_hook(STOP); wait(lambda: fern.shown); click(fern, "Answer in the app"); assert result(p) == b""
p = run_hook(STOP); wait(lambda: fern.shown); p.kill(); wait(lambda: not fern.shown)  # hook gone: bubble closes

# closing one pet hands its question to the other, and it can come back
p = run_hook(STOP); wait(lambda: fern.shown); fern.hide(); assert clamp.shown and not fern.queue
click(clamp, "No"); assert json.loads(result(p))["reason"].endswith("Their answer: No")
p = run_hook(STOP); wait(lambda: clamp.shown); p.kill(); wait(lambda: not clamp.shown)
fern.show(); assert fern.win.winfo_viewable() or not root.update()

# drag up, drop, fall to the floor
class E: pass
def ev(x, y): e = E(); e.x_root, e.y_root = x, y; return e
floor = fern.area()[3] - fern.size
played = []; real = pets.winsound.PlaySound; pets.winsound.PlaySound = lambda *a: (played.append(a), "--shots" in sys.argv and real(*a))
fern.press(ev(fern.x + 9, fern.y + 9)); fern.drag(ev(fern.x + 9, fern.y - 400)); high = fern.y
fern.drag(ev(fern.x + 9, fern.y + 9)); assert len(played) == 1  # one squeak per pick-up
for _ in range(10): root.update(); pets.time.sleep(0.03)
assert fern.y == high < floor - 300  # held in the air while dragging
fern.release(ev(0, 0)); wait(lambda: fern.y == floor and fern.vy == 0)

# walk both ways
fern.close()
for way in (-150, 150):
    x = fern.x; fern.pause, fern.target = 0, x + way
    wait(lambda: abs(fern.x - x) > 60)
    assert (fern.x - x) * way > 0, (way, x, fern.x, fern.target, fern.area())
    if "--shots" in sys.argv:
        from PIL import ImageGrab
        ImageGrab.grab((fern.x, fern.y, fern.x + fern.size, fern.y + fern.size)).save(f"shot-walk{way}.png")

# settings: change, save, reload, ignore damage
def button(w, text): return next(b for b in widgets(w) if isinstance(b, (tkinter.Button, tkinter.Checkbutton)) and b["text"] == text)
def snap(w, name):
    if "--shots" not in sys.argv: return
    from PIL import ImageGrab
    for _ in range(10): root.update(); pets.time.sleep(0.05)
    ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(name)
pets.open_settings(root, clamp.all); sw = pets.open_windows["Settings"]; snap(sw, "shot-settings.png")
button(sw, "Squeak when moved").invoke(); button(sw, "Walk around").invoke()
button(sw, "Start with Windows").invoke(); assert os.path.exists(pets.STARTUP)
button(sw, "Start with Windows").invoke(); assert not os.path.exists(pets.STARTUP)
next(b for b in widgets(sw) if isinstance(b, tkinter.Radiobutton) and b["text"] == "2").invoke()
pets.options.update(Squeak=True, Walk=True, WaitMinutes=3); pets.load_settings()
assert pets.options == {"Squeak": False, "Walk": False, "WaitMinutes": 2}
fern.close(); fern.pause, fern.target, x = 0, fern.x - 200, fern.x
for _ in range(20): root.update(); pets.time.sleep(0.03)
assert fern.x == x  # Walk around is off
pets.options["Walk"] = True
pets.colors["Fern"]["Fur"] = "#123456"; pets.save_settings(); fern.paint()
pets.colors["Fern"]["Fur"] = "#000000"; pets.load_settings(); assert pets.colors["Fern"]["Fur"] == "#123456"
for bad in ('{"Fern": {"Fur": "red; x"}}', "[]", "nope"):
    open(pets.SETTINGS, "w").write(bad); pets.load_settings(); assert pets.colors["Fern"]["Fur"] == "#123456"

# appearance: draw a pet
pets.open_appearance(root, clamp.all); aw = pets.open_windows["Appearance"]; ed = aw.editor; pet = clamp.all[2]; c = ed.cell
button(aw, "Reset colors").invoke(); assert pets.colors == pets.DEFAULTS
before = json.dumps([pets.FERN, pets.FERN_WALK, pets.CLAMP, pets.CLAMP_WALK])
assert pet.hidden and button(aw, "Show on desktop")["state"] == "disabled"  # nothing drawn yet
ed.press("front", 1, 1); ed.drag("front", 5 * c + 1, 1); ed.drag("front", 900, 1); ed.commit()  # fast stroke, off the edge
assert ed.slot["front"][0] == ["#262230"] * 20 and not pets.drawn(ed.slot["side"])
ed.undo(); assert not pets.drawn(ed.slot["front"])
button(aw, "Fern outline").invoke(); assert {x for r in ed.slot["front"] for x in r} == {".", "#262230", "#ffffff"}
snap(aw, "shot-outline.png")
button(aw, "Fern in color").invoke(); assert ed.slot["front"][5][5] == pets.DEFAULTS["Fern"]["Fur"]
ed.use("#3366cc"); ed.tool.set("Fill"); ed.press("front", 6 * c + 1, 4 * c + 1); ed.commit()
assert ed.slot["front"][4][5] == "#3366cc" and ed.slot["side"][3][12] == pets.DEFAULTS["Fern"]["Fur"]  # only the clicked view
ed.tool.set("Erase"); ed.press("front", 2 * c + 1, 1); ed.commit(); assert ed.slot["front"][0][2] == "."
ed.name.delete(0, "end"); ed.name.insert(0, "Blue")
button(aw, "Show on desktop").invoke(); assert not pet.hidden and pet.name == "Blue"
snap(aw, "shot-editor.png")
pet.close(); pet.pause, pet.target, x = 0, pet.x - 200, pet.x; wait(lambda: pet.x < x - 60)
shot_box = (pet.x, pet.y - pet.px, pet.x + pet.size, pet.y + pet.size)
if "--shots" in sys.argv: ImageGrab.grab(shot_box).save("shot-mine.png")
assert before == json.dumps([pets.FERN, pets.FERN_WALK, pets.CLAMP, pets.CLAMP_WALK])  # drawing never touches the originals
# names and personalities
for lines in pets.PERSONALITIES.values(): assert len(set(lines)) == len(lines) == 14
assert pets.people == {"Clamp": {"name": "Clamp", "personality": "Productive"}, "Fern": {"name": "Fern", "personality": "Shy"}}
said = []; fern.say, say = said.append, fern.say
for _ in range(300): fern.chat()
assert set(said) == set(pets.PERSONALITIES["Shy"]) and all(a != b for a, b in zip(said, said[1:]))
aw.names[1].set("  Juniper with a very long name  "); assert fern.name == "Juniper with a very "
aw.tabs.select(1); root.update()
boxes = [b for b in widgets(aw) if b.winfo_class() == "TCombobox"]; assert [b.get() for b in boxes] == ["Productive", "Shy"] + ["Cheerful"] * 3
boxes[1].set("Sleepy"); boxes[1].event_generate("<<ComboboxSelected>>"); root.update(); assert said[-1] in pets.PERSONALITIES["Sleepy"]
boxes[2].set("Grumpy"); boxes[2].event_generate("<<ComboboxSelected>>"); root.update(); assert pet.slot["personality"] == "Grumpy"
snap(aw, "shot-names.png")
fern.paint(); assert pets.palette(fern.key)["B"] == pets.DEFAULTS["Fern"]["Fur"]  # a rename leaves the look alone
pets.people["Fern"].update(name="x", personality="Shy"); pets.load_settings()
assert fern.name == "Juniper with a very" and fern.who["personality"] == "Sleepy"
aw.names[1].set(""); assert fern.name == "Fern"
pets.read_person(pets.people["Fern"], {"name": 5, "personality": "Rude"}); assert fern.name == "Fern" and fern.who["personality"] == "Sleepy"
old = {k: v for k, v in pets.slots[1].items() if k != "personality"}  # drawings saved before personalities existed
json.dump([old] * 3, open(pets.MY_PETS + "2", "w")); real_file, pets.MY_PETS = pets.MY_PETS, pets.MY_PETS + "2"
mine = json.dumps(pets.slots); pets.load_slots(); assert os.path.exists(pets.MY_PETS); pets.MY_PETS = real_file; pets.load_slots(); assert json.dumps(pets.slots) == mine
fern.say = say
# drawn pets answer when the other two are closed, and survive a restart
clamp.hide(); fern.hide(); p = run_hook(STOP); wait(lambda: pet.shown); click(pet, "Yes"); assert result(p)
clamp.show(); fern.show()
keep = json.dumps(pets.slots); ed.slot.update(front=pets.blank(), name="x"); pets.load_slots(); assert json.dumps(pets.slots) == keep
ed.replace(pets.blank(), pets.blank()); assert pet.hidden  # erased completely: leaves the desktop
open(pets.MY_PETS, "w").write("broken"); pets.load_slots(); assert open(pets.MY_PETS + ".unreadable").read() == "broken"
root.destroy()
print("ok")
