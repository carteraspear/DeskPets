"""Temporary: finds out what draws on a Mac. Removed before release."""
import os, subprocess, sys, tempfile, time
import tkinter as tk, pets
from PIL import ImageGrab
print("tk", tk.Tcl().eval("info patchlevel"), subprocess.run(["sw_vers"], capture_output=True, text=True).stdout)
print("data before", os.listdir(pets.DATA) if os.path.isdir(pets.DATA) else None)
pets.HERE = tempfile.mkdtemp(dir="/tmp")
root, live = pets.start()
def wait(s):
    end = time.time() + s
    while time.time() < end: root.update(); time.sleep(0.02)
back = tk.Toplevel(root, bg="#8080ff"); back.geometry("900x260+40+60"); wait(0.5)
rows = pets.template("Cat")["front"]; img = pets.picture(root, rows, {c: c for r in rows for c in r}, 4)
def win(i, kind, style=True, clear=True, late=False, top=True, shadow=None):
    w = tk.Toplevel(root, bg="systemTransparent" if clear else "white"); w.geometry(f"+{60 + 105 * i}+100")
    if style: w.tk.call("::tk::unsupported::MacWindowStyle", "style", w, "plain", "none")
    if top: w.attributes("-topmost", True)
    if clear: w.attributes("-transparent", True)
    bg = "systemTransparent" if clear else "white"
    if kind == "label": c = tk.Label(w, bg=bg, bd=0, image=None if late else img)
    else: c = tk.Canvas(w, bg=bg, highlightthickness=0, width=80, height=80); c.create_image(0, 0, image=img, anchor="nw")
    c.pack()
    if late: wait(0.3); c.config(image=img)
    return w, c
all_ = [win(0, "label"), win(1, "canvas"), win(2, "label", late=True), win(3, "label", style=False), win(4, "label", clear=False), win(5, "canvas", clear=False), win(6, "label", top=False)]
for n, s in (("a", 0.3), ("b", 2)):
    wait(s); ImageGrab.grab().save(f"shot-lab-{n}.png")
for w, c in all_: print(w.geometry(), w.winfo_ismapped(), c.winfo_geometry(), c.winfo_ismapped())
for p in live: print("pet", p.name, p.win.geometry(), p.win.winfo_ismapped(), p.win.state(), p.hidden, p.area(), p.size, p.pic.winfo_geometry())
for w, c in all_: w.lift()
wait(1); ImageGrab.grab().save("shot-lab-c.png")
for w, c in all_: w.destroy()
back.destroy()
f = tk.Toplevel(root, padx=20, pady=20); f.geometry("+100+100")
for i, k in enumerate((dict(font=(pets.FACE, 10)), dict(font=(pets.FACE, 10), relief="solid", bd=1, anchor="w", justify="left", text="Two\nlines here"), dict(font=(pets.FACE, 8)))):
    tk.Button(f, **{"text": "Say something", "bg": "#ddd", **k}).pack(fill="x", pady=4)
wait(0.3); ImageGrab.grab().save("shot-lab-buttons1.png"); wait(2); ImageGrab.grab().save("shot-lab-buttons2.png")
