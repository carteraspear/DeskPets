"""Temporary: looks at the real thing on a Mac. Removed before release."""
import os, tempfile, time
import pets
from PIL import ImageGrab
pets.HERE = tempfile.mkdtemp(dir="/tmp")
root, live = pets.start()
def wait(s):
    end = time.time() + s
    while time.time() < end: root.update(); time.sleep(0.02)
def shot(n): ImageGrab.grab().save(f"shot-lab-{n}.png")
back = pets.tk.Toplevel(root, bg="#8080ff"); back.geometry("1000x640+10+40"); wait(1); shot("pet")
live[0].x = live[0].target = 700; live[0].y = 300; wait(0.3); shot("moved")
for w in list(pets.open_windows.values()): w.destroy()
wait(0.2); pets.open_pets(root, live)
wait(0.1); shot("list1"); wait(2); shot("list2")
