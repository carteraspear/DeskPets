"""Self-check: drives the real pets and the real hook. Close the pets first, then: python test_pets.py"""
import json, os, subprocess, sys, tempfile, tkinter
import pets

assert pets.find_question("Done.\n\nWant me to **push** it?") == "Want me to push it?"
assert pets.find_question("Why? Because.") is None and pets.find_question("") is None
tmp = tempfile.mkdtemp()  # leave the real settings, drawings and startup shortcut alone
pets.SETTINGS, pets.MY_PETS, pets.STARTUP, pets.SHORTCUT = (os.path.join(tmp, n) for n in ("settings.json", "my_pets.json", "startup.lnk", "DeskPets.lnk"))
open(pets.SHORTCUT, "w").close(); open(pets.SETTINGS, "w").write("{}")  # not a first run
for a in [pets.DEER, pets.DEER_SIDE, pets.PUPPY, pets.PUPPY_SIDE, pets.CAT, pets.CAT_SIDE, pets.CLAMP, pets.FERN] + pets.FERN_WALK + pets.CLAMP_WALK:
    assert len(a) == 20 and all(len(r) == 20 for r in a)

def run_hook(ev):
    p = subprocess.Popen([sys.executable, pets.__file__, "--hook"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(json.dumps(ev).encode()); p.stdin.close()
    return p

STOP = {"hook_event_name": "Stop", "last_assistant_message": "Done.\n\nPush it?", "cwd": "C:/x/demo"}
p = run_hook(STOP); assert p.stdout.read() == b"" and p.wait() == 0  # pets closed: stays silent

root, everyone = pets.start(); fern, clamp = everyone
# ignore the real mouse, so using the computer during the test can't change the result
for pet in everyone: pets.WIN and pet.win.attributes("-disabled", True)
make = pets.Bubble.__init__
def make_disabled(self, *a, **k): make(self, *a, **k); pets.WIN and self.win.attributes("-disabled", True)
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
wait(lambda: clamp.shown); shot(clamp, "shot-clamp.png")
if pets.WIN:
  def spoken(w): b = pets.ctypes.create_unicode_buffer(200); pets.ctypes.windll.user32.GetWindowTextW(pets.wintypes.HWND(w.winfo_id()), b, 200); return b.value
if pets.WIN:
  names = {spoken(w) for w in widgets(clamp.bubble.win)}  # what a screen reader gets
if pets.WIN: assert {"Which database?", "SQLite. One file, nothing to install", "Type your own answer", "Send"} <= names, names
click(clamp, "SQLite")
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

# the flower closes a bubble, and sends a question back to the app without another word
def flower(pet):
    b = pet.bubble; x0, y0, x1, y1 = b.canvas.bbox("flower"); root.update()
    b.canvas.event_generate("<Motion>", x=(x0 + x1) // 2, y=(y0 + y1) // 2); b.canvas.event_generate("<Button-1>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
fern.say("hello"); flower(fern); assert fern.bubble is None
p = run_hook(STOP); wait(lambda: fern.shown); flower(fern); assert fern.bubble is None and not fern.queue and result(p) == b""

# a treat: a cupcake at the mouth for five seconds, standing still
for who in (fern, clamp):
    fern.close(); clamp.close(); who.treat(); (x, y), z, img = who.mouth(), who.px, who.img["treat open"]; then = pets.time.time()
    want = {(x - 1, y): (255, 143, 192), (x, y): (255, 143, 192), (x + 1, y): (255, 143, 192), (x, y + 1): (122, 74, 40)}
    for j in range(20):
        for i in range(20):
            a = img.get(i * z, j * z) if not img.transparency_get(i * z, j * z) else None; o = who.img["open"]
            b = o.get(i * z, j * z) if not o.transparency_get(i * z, j * z) else None
            assert a == want.get((i, j), b), (i, j, a, b)
    for _ in range(3): root.update(); pets.time.sleep(0.06)
    assert who.worn in (img, who.img["treat shut"]); snap2 = "shot-treat-%s.png" % who.key
    shot(who, snap2)
who.close(); wait(lambda: who.worn not in (img, who.img["treat shut"])); assert 4.5 < pets.time.time() - then < 7

# closing one pet hands its question to the other, and it can come back
p = run_hook(STOP); wait(lambda: fern.shown); fern.hide(); assert clamp.shown and not fern.queue
click(clamp, "No"); assert json.loads(result(p))["reason"].endswith("Their answer: No")
p = run_hook(STOP); wait(lambda: clamp.shown); p.kill(); wait(lambda: not clamp.shown)
fern.show(); assert fern.win.winfo_viewable() or not root.update()

# drag up, drop, fall to the floor
class E: pass
def ev(x, y): e = E(); e.x_root, e.y_root = x, y; return e
floor = fern.area()[3] - fern.size
played = []; real = pets.play; pets.play = lambda *a: (played.append(a), "--shots" in sys.argv and real(*a))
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
        seen = ImageGrab.grab((fern.x, fern.y, fern.x + fern.size, fern.y + fern.size)).convert("RGB"); seen.save(f"shot-walk{way}.png")
        assert len(seen.getcolors(99999)) > 4, "the pet is not on the screen"

# settings: change, save, reload, ignore damage
def button(w, text): return next(b for b in widgets(w) if isinstance(b, (tkinter.Button, tkinter.Checkbutton)) and b["text"] == text)
def snap(w, name):
    if "--shots" not in sys.argv: return
    from PIL import ImageGrab
    for _ in range(10): root.update(); pets.time.sleep(0.05)
    ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(name)
pets.open_settings(root, clamp.all); sw = pets.open_windows["Settings"]; snap(sw, "shot-settings.png")
login = "Start with Windows" if pets.WIN else "Start when I log in"; button(sw, "Squeak when moved").invoke(); button(sw, "Walk around").invoke()
button(sw, login).invoke(); assert os.path.exists(pets.STARTUP)
button(sw, login).invoke(); assert not os.path.exists(pets.STARTUP)
os.remove(pets.SHORTCUT); button(sw, login).invoke(); assert os.path.getsize(pets.STARTUP) > (200 if pets.WIN else 40)  # makes its own
button(sw, login).invoke()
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

# my pets
from tkinter import messagebox
sw.destroy(); answers = []
messagebox.askyesno = lambda *a, **k: answers.pop()
def pick(c):  # type a colour into the picker on the page
    mw.editor.picker.code.set(c); mw.editor.picker.typed(None)
art = lambda: json.dumps([pets.FERN, pets.FERN_WALK, pets.CLAMP, pets.CLAMP_WALK]); before = art()
pets.colors["Fern"].update(pets.DEFAULTS["Fern"])
pets.open_pets(root, everyone); mw = pets.open_windows["My pets"]
assert mw["bg"] == pets.DEFAULTS["Fern"]["Fur"]  # coloured by the first pet
def boxes(): return [b for b in widgets(mw) if b.winfo_class() == "TCombobox"]
assert [b.get() for b in boxes()] == ["Shy", "Productive"]

# a new pet, with the pointer's tip deciding the square
button(mw, "Create a new pet").invoke(); ed = mw.editor; pet = everyone[2]; c = ed.cell; pets.WIN and pet.win.attributes("-disabled", True)
assert pet.hidden and button(mw, "Show on desktop")["state"] == "disabled"
cv = ed.canvas["front"]; root.update()
for x, y in ((0, 0), (c - 1, c - 1), (c, c), (20 * c - 1, 20 * c - 1)):
    cv.event_generate("<Motion>", x=x, y=y); box = cv.coords("hover")
    cv.event_generate("<Button-1>", x=x, y=y); cv.event_generate("<ButtonRelease-1>", x=x, y=y); root.update()
    assert ed.grid("front")[y // c][x // c] == "#262230" and box[0] <= x + 1 <= box[2] + 2, (x, y, box)
assert sum(q != "." for r in ed.grid("front") for q in r) == 3
ed.replace(pets.blank(), pets.blank())
ed.press("front", 1, 1); ed.drag("front", 5 * c + 1, 1); ed.drag("front", 900, 1); ed.commit()  # fast stroke, off the edge
assert pet.slot["front"][0] == ["#262230"] * 20 and not pets.drawn(pet.slot["side"])
ed.undo(); assert not pets.drawn(pet.slot["front"])
assert list(pets.TEMPLATES) == ["Deer", "Puppy", "Cat"] and ed.template.get() == "Cat"
def confirm(text):  # the first click only asks
    b, was = button(mw, text), json.dumps(pet.slot); b.invoke(); assert json.dumps(pet.slot) == was and b["text"] == "Click again to confirm"; b.invoke()
for i, name in enumerate(("Cat", "Puppy", "Deer")):
    ed.template.set(name); confirm("Use outline") if i else button(mw, "Use outline").invoke()
    for v in ("front", "side"): assert {x for r in pet.slot[v] for x in r} == {".", "#262230", "#ffffff"}
    snap(mw, f"shot-t-{name}.png")
confirm("Clear"); assert not ed.anything(); ed.undo(); assert pet.has_art
button(mw, "Clear").invoke(); wait(lambda: any(b.winfo_class() == "Button" and b["text"] == "Clear" for b in widgets(mw))); assert pet.has_art  # it calms down
t = pets.template("Deer"); ed.replace(t["front"], t["side"])  # in colour, for the checks below
ed.use("#3366cc"); ed.tool.set("Fill"); ed.press("front", 6 * c + 1, 4 * c + 1); ed.commit()
assert pet.slot["front"][4][5] == "#3366cc" and pet.slot["side"][3][12] == pets.DEFAULTS["Fern"]["Fur"]  # only the clicked view
button(mw, "Change this color everywhere").invoke(); pick("#44aa55")
assert pet.slot["front"][4][5] == "#44aa55" and "#3366cc" not in str(pet.slot)
# dragging over a colour that is already in the drawing must not merge the two
class M: pass
def at(x, y): m = M(); m.x, m.y = x, y; return m
other = sum(q == pets.DEFAULTS["Fern"]["Fur"] for r in pet.slot["side"] for q in r); mine = sum(q == "#44aa55" for r in pet.slot["front"] for q in r); steps = len(ed.steps)
button(mw, "Change this color everywhere").invoke(); P = ed.picker
P.pick(pets.DEFAULTS["Fern"]["Fur"], False); P.pick("#102030", False); P.pick("#44aa55", True)
assert sum(q == "#44aa55" for v in ("front", "side") for r in pet.slot[v] for q in r) == mine and sum(q == pets.DEFAULTS["Fern"]["Fur"] for r in pet.slot["side"] for q in r) == other and len(ed.steps) == steps + 1
ed.aim(); P.set_sv(at(P.W * P.z, 0), True); assert P.now["bg"] == P.hex(P.hsv[0], 1, 1) == ed.color; P.set_sv(at(-50, 9999), True); assert ed.color == "#000000"
ed.tool.set("Erase"); ed.press("front", 2 * c + 1, 1); ed.commit(); assert pet.slot["front"][0][2] == "."
button(mw, "Show on desktop").invoke(); assert not pet.hidden
pet.close(); pet.pause, pet.target, x = 0, pet.x - 200, pet.x; wait(lambda: pet.x < x - 60)

# built-in pets: the same tools, over the original art
def frames(p): return {k: i.tk.call(i, "data") for k, i in p.img.items()}
fern.paint(); first = frames(fern); pets.Editor(mw, fern); ed = mw.editor; assert frames(fern) == first and fern.who["edits"] == {}
ed.use("#ff0000"); ed.press("front", 9 * c + 1, 5 * c + 1); ed.commit()  # one square on the forehead
now = frames(fern); assert all((now[k] != first[k]) == (k in ("open", "shut", "treat open", "treat shut")) for k in now) and now["open"] != now["shut"]  # still blinks
assert sum(q != "" for r in fern.who["edits"]["front"] for q in r) == 1 and "side" not in fern.who["edits"]
ed.press("side", 1, 1); ed.commit(); now = frames(fern); assert now["right0"] != now["right1"] != first["right1"]  # still steps
kept = json.dumps(fern.who["edits"]); fern.who["edits"] = {}; pets.load_settings(); assert json.dumps(fern.who["edits"]) == kept
for bad in (5, {"front": 1}, {"front": [["red"] * 20] * 20}, {"front": [[1] * 20] * 20}, {"side": [[""] * 20] * 3}): assert pets.read_edits(bad) == {}
fern.paint(); ed.refresh(); snap(mw, "shot-fern-drawn.png"); confirm("Original Fern"); assert fern.who["edits"] == {} and frames(fern) == first
ed.template.set("Puppy"); confirm("Use outline"); assert fern.hop and fern.img["open"] is not None and frames(fern)["shut"] == frames(fern)["open"]
ed.undo(); assert fern.who["edits"] == {} and not fern.hop and frames(fern) == first
confirm("Clear"); assert fern.hidden; ed.undo(); assert not fern.hidden and frames(fern) == first
confirm("Clear"); pets.show_pets(mw); assert not fern.hidden and frames(fern) == first  # leaving a cleared pet gives it back
pets.Editor(mw, clamp); mw.editor.press("front", 9 * c + 1, 9 * c + 1); mw.editor.commit(); assert clamp.who["edits"]; mw.editor.undo(); assert clamp.who["edits"] == {}
pets.Editor(mw, fern)
snap(mw, "shot-fern-edit.png")
def swatch(c): return next(b for b in widgets(mw) if getattr(b, "keep", 0) and b.winfo_class() == "Button" and b["bg"] == c and b.master is not mw.editor.used)
swatch(pets.DEFAULTS["Fern"]["Fur"]).invoke(); pick("#2040a0"); assert mw["bg"] == "#2040a0" and mw.editor.grid("front")[5][5] == "#2040a0"
button(mw, "Reset").invoke(); assert fern.who["edits"] == {} and pets.colors["Fern"] == pets.DEFAULTS["Fern"] and mw["bg"] == "#a86038"

# each pet has its own bubble colours
yellow = pets.DEFAULTS["Bubble"]["Background"]
swatch(yellow).invoke(); pick("#c0e0ff"); assert fern.bubble.bg == "#c0e0ff"
clamp.say("hi"); pet.say("hi"); assert clamp.bubble.bg == pet.bubble.bg == yellow
pets.Editor(mw, pet); swatch(yellow).invoke(); pick("#ffd0d0"); assert pet.bubble.bg == "#ffd0d0" and fern.who["bubble"]["Background"] == "#c0e0ff"
assert json.load(open(pets.MY_PETS))[0]["bubble"]["Background"] == "#ffd0d0"
pets.people["Fern"]["bubble"] = {}; pets.load_settings(); assert pets.bubble_colors(fern.who)["Background"] == "#c0e0ff"
pets.Editor(mw, fern); snap(mw, "shot-bubble.png"); [b for b in widgets(mw) if isinstance(b, tkinter.Button) and b["text"] == "Reset"][1].invoke()
assert pets.bubble_colors(fern.who) == pets.DEFAULTS["Bubble"]
pets.read_person(fern.who, {"bubble": {"Background": 5, "Flower": "red", "x": "#ffffff"}}); assert fern.who["bubble"] == {}

# squeak pitch: Fern high and Clamp low, as always, and changeable
def sound(p): return open(p.squeak, "rb").read()
high, low = sound(fern), sound(clamp); assert high != low
assert high == open(pets.make_squeak("check", 1100), "rb").read() and low == open(pets.make_squeak("check", 700), "rb").read()
os.remove(pets.make_squeak("check", 700))
pets.Editor(mw, pet); snap(mw, "shot-squeak.png")
for name, want in (("Low", low), ("High", high)):
    next(b for b in widgets(mw) if isinstance(b, tkinter.Radiobutton) and b["text"] == name).invoke()
    assert sound(pet) == want and json.load(open(pets.MY_PETS))[0]["squeak"] == name and sound(fern) == high

# names, personalities and phrases
pets.show_pets(mw); snap(mw, "shot-mypets.png")
for lines in pets.PERSONALITIES.values(): assert len(set(lines)) == len(lines) == 14
said = []; fern.say, say = said.append, fern.say
for _ in range(300): fern.chat()
assert set(said) == set(pets.PERSONALITIES["Shy"]) and all(a != b for a, b in zip(said, said[1:]))
mw.names[pet.key].set("Blue"); assert pet.name == "Blue"
mw.names["Fern"].set("  Juniper with a very long name  "); assert fern.name == "Juniper with a very "
b = boxes()[0]; b.set("Sleepy"); b.event_generate("<<ComboboxSelected>>"); root.update(); assert said[-1] in pets.PERSONALITIES["Sleepy"]
b = boxes()[2]; b.set("Grumpy"); b.event_generate("<<ComboboxSelected>>"); root.update(); assert pet.slot["personality"] == "Grumpy"
def phrases(text, press="Save"):
    pets.open_phrases(mw, fern); pw = pets.open_windows["Phrases"]
    pw.text.delete("1.0", "end"); pw.text.insert("1.0", text); snap(pw, "shot-phrases.png"); button(pw, press).invoke()
phrases("one\n\n  two  \none"); assert fern.phrases() == ["one", "two"] and clamp.phrases() == pets.PERSONALITIES["Productive"]
phrases("only"); fern.chat(); fern.chat(); assert said[-2:] == ["only", "only"]
phrases("nope", "Cancel"); assert fern.phrases() == ["only"]
pets.people["Fern"].update(name="x", personality="Shy", phrases={}); pets.load_settings()
assert fern.name == "Juniper with a very" and fern.phrases() == ["only"]
phrases("  "); assert fern.phrases() == pets.PERSONALITIES["Sleepy"]
mw.names["Fern"].set(""); assert fern.name == "Fern"
pets.read_person(pets.people["Fern"], {"name": 5, "personality": "Rude", "phrases": {"Shy": [1], "Bad": ["x"]}})
assert fern.name == "Fern" and fern.who["personality"] == "Sleepy" and fern.who["phrases"] == {}
fern.say = say

# drawings survive a reload, including the older file with three slots and no phrases
keep = json.dumps(pets.slots); pets.load_slots(); assert json.dumps(pets.slots) == keep
old = [{k: v for k, v in pets.slots[0].items() if k not in ("personality", "phrases")}] + [
    {"name": f"My pet {i}", "shown": False, "front": pets.blank(), "side": pets.blank()} for i in (2, 3)]
real_file, pets.MY_PETS = pets.MY_PETS, pets.MY_PETS + "2"; json.dump(old, open(pets.MY_PETS, "w")); pets.load_slots()
assert len(pets.slots) == 1 and pets.slots[0]["front"] == pet.slot["front"]
open(pets.MY_PETS, "w").write("broken"); pets.load_slots(); assert open(pets.MY_PETS + ".unreadable").read() == "broken"
pets.MY_PETS = real_file; pets.slots[:] = [pet.slot]

# five at most, and deleting asks first
for _ in range(2): pets.show_pets(mw); button(mw, "Create a new pet").invoke()
pets.show_pets(mw); assert len(everyone) == 5 and button(mw, "Create a new pet")["state"] == "disabled"
def crosses(): return [b for b in widgets(mw) if isinstance(b, tkinter.Button) and b["text"] == "\u2715"]
answers.append(False); crosses()[4].invoke(); assert len(everyone) == 5
for _ in range(2): answers.append(True); crosses()[3].invoke()
assert len(everyone) == 3 and len(json.load(open(pets.MY_PETS))) == 1
# deleting Fern hands over her question, recolours the windows, and she can come back unchanged
p = run_hook(STOP); wait(lambda: fern.shown); answers.append(True); crosses()[0].invoke()
assert everyone[0] is clamp and clamp.shown and mw["bg"] == pets.DEFAULTS["Clamp"]["Body"]; click(clamp, "Yes"); assert result(p)
pets.people["Fern"]["removed"] = False; pets.load_settings(); assert pets.people["Fern"]["removed"]
clamp.hide(); p = run_hook(STOP); wait(lambda: pet.shown); click(pet, "Yes"); assert result(p)  # drawn pets answer too
assert not any("Bring back" in b["text"] for b in widgets(mw) if b.winfo_class() == "Button")  # removed means removed
pets.add_built_in(root, everyone, "Fern"); pets.save_settings(); pets.show_pets(mw); fern = everyone[0]; assert fern.key == "Fern" and mw["bg"] == pets.DEFAULTS["Fern"]["Fur"]
# erasing the only visible drawing brings somebody back
for k in (fern, clamp): k.hide()
pets.Editor(mw, pet); confirm("Clear"); assert pet.hidden and not fern.hidden
assert before == art()
root.destroy()
print("ok")
