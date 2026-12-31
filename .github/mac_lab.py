"""Temporary: compares fixes on a Mac. Removed before release."""
import os, tempfile, time
import pets
from PIL import ImageGrab
pets.HERE = tempfile.mkdtemp(dir="/tmp")
root, live = pets.start()
tk = pets.tk
def wait(s):
    end = time.time() + s
    while time.time() < end: root.update(); time.sleep(0.02)
def shot(n): ImageGrab.grab().save(f"shot-lab-{n}.png")
def style(w, a="plain", b="none"): w.tk.call("::tk::unsupported::MacWindowStyle", "style", w, a, b)
def top(w): w.attributes("-topmost", True)
def clear(w): w.attributes("-transparent", True)
def v0(w): style(w); top(w); clear(w)
def v1(w): style(w); clear(w); top(w)
def v2(w): v0(w); w.after(400, lambda: top(w))
def v3(w): v0(w); w.after(400, lambda: (w.attributes("-topmost", False), top(w)))
def v4(w): w.overrideredirect(True); top(w); clear(w)
def v5(w): style(w, "help", "none"); top(w); clear(w)
def v6(w): style(w, "floating", "none"); top(w); clear(w)
def v7(w): style(w); top(w)
wins = []
for i, v in enumerate((v0, v1, v2, v3, v4, v5, v6, v7)):
    w = tk.Toplevel(root, bg="systemTransparent"); w.geometry(f"+{100 + 80 * i}+200")
    try: v(w)
    except Exception as e: print("v", i, e)
    c = tk.Canvas(w, bg="systemTransparent", highlightthickness=0, width=60, height=60); c.pack()
    c.create_rectangle(5, 5, 55, 55, fill="#ff4040"); c.create_text(30, 30, text=str(i), font=("Helvetica", 24)); wins.append(w)
wait(1)
mine = list(pets.open_windows.values())[0]; mine.lift(); mine.focus_force(); wait(1); shot("top")
print([(i, w.attributes("-topmost")) for i, w in enumerate(wins)], "pet", live[0].win.attributes("-topmost"))
for w in wins: w.lift()
wait(0.5); shot("lifted"); mine.lift(); mine.focus_force(); wait(0.5)
import subprocess; subprocess.run(["open", "-a", "Finder"]); wait(1); shot("finder")
for w in wins: w.destroy()
for w in list(pets.open_windows.values()): w.destroy()
wait(0.3)
def walk(w):
    for x in w.winfo_children(): yield x; yield from walk(x)
pets.open_pets(root, live); wait(1); shot("list-plain")
w = list(pets.open_windows.values())[0]
bs = [x for x in walk(w) if isinstance(x, tk.Button)]
for b in bs: tk.Label.configure(b, state=b["state"])
wait(0.5); shot("list-restate")
for b in bs: h = b["padx"]; tk.Label.configure(b, padx=0); tk.Label.configure(b, padx=h)
wait(0.5); shot("list-repad")
for b in bs: b.event_generate("<Expose>")
wait(0.5); shot("list-expose")
w.destroy(); wait(0.3)
real = tk.Button.__init__
def flat(self, *a, **k): real(self, *a, **k); tk.Label.configure(self, highlightthickness=0)
tk.Button.__init__ = flat; pets.open_pets(root, live); wait(1); shot("list-noring")
