"""Self-check for the very first start: only Braid, a welcome, and no way to lose the only pet. Close the pets first."""
import json, os, sys, tempfile, tkinter
from tkinter import messagebox
import pets

tmp = tempfile.mkdtemp()
pets.SETTINGS, pets.MY_PETS, pets.SECRET = (os.path.join(tmp, n) for n in ("settings.json", "my_pets.json", "pipe.key"))
root, everyone = pets.start()
def widgets(w): return [w] + [x for c in w.winfo_children() for x in widgets(c)]
def buttons(text): return [b for b in widgets(mw) if isinstance(b, tkinter.Button) and b["text"] == text]
def saved(): return json.load(open(pets.MY_PETS))
def snap(w, name):
    if "--shots" not in sys.argv: return
    from PIL import ImageGrab
    for _ in range(10): root.update(); pets.time.sleep(0.05)
    ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(name)

braid, = everyone; pets.WIN and braid.win.attributes("-disabled", True); art = pets.template("Cat")
assert braid.name == "Braid" and not braid.hidden and saved()[0]["front"] == art["front"] and saved()[0]["shown"]
mw = pets.open_windows["My pets"]; ed = mw.editor; root.update()
assert ed.pet is braid and any(w.winfo_class() == "Label" and w["text"].startswith("Welcome!") for w in widgets(mw)); snap(mw, "shot-welcome.png")
assert len(buttons("Save")) == 2 and not buttons("Done")
assert "Gerald" not in open(pets.__file__, encoding="utf-8").read()

# clearing the only pet: it stays on the desktop, no stranger turns up, and leaving gives it back
clear, = buttons("Clear"); clear.invoke(); clear.invoke(); assert not ed.anything() and everyone == [braid] and not braid.hidden and saved()[0]["front"] == art["front"]
buttons("Save")[0].invoke(); assert braid.slot["front"] == saved()[0]["front"] == art["front"]
assert not any("Bring back" in b["text"] for b in widgets(mw) if isinstance(b, tkinter.Button)); snap(mw, "shot-first-list.png")
pets.Editor(mw, braid); clear, = buttons("Clear"); clear.invoke(); clear.invoke(); mw.destroy(); assert saved()[0]["front"] == art["front"]  # closed with the X

# a new drawing saves as it goes, and Save puts it on the desktop
pets.open_pets(root, everyone); mw = pets.open_windows["My pets"]; buttons("Create a new pet")[0].invoke(); ed, pet = mw.editor, everyone[1]; pets.WIN and pet.win.attributes("-disabled", True)
ed.press("front", 5, 5); ed.commit(); assert saved()[1]["front"][0][0] == "#262230" and pet.hidden
save, real = buttons("Save")[1], pets.save_slots; shown = []; messagebox.showerror = lambda t, m, **k: shown.append(m)
def full(): raise OSError("disk full")
pets.save_slots = full; save.invoke(); assert shown and mw.editor is ed  # says so, and stays
pets.save_slots = real; save.invoke(); assert mw.editor is None and not pet.hidden and saved()[1]["shown"]
x, y = braid.mouth(); assert art["front"][y][x] == "#262230" or art["front"][y - 1][x] == "#262230", (x, y); braid.treat(); snap(mw, "x.png")
if "--shots" in sys.argv:
    from PIL import ImageGrab
    ImageGrab.grab((braid.x, braid.y, braid.x + braid.size, braid.y + braid.size)).save("shot-treat-Braid.png")
root.destroy()

# the next start is an ordinary one
pets.PIPE += "2"; root, everyone = pets.start(); assert [p.name for p in everyone] == ["Braid", "My pet 1"] and not (pets.open_windows["My pets"].winfo_exists() if pets.open_windows["My pets"].tk is root.tk else 0)
root.destroy()
print("ok")
