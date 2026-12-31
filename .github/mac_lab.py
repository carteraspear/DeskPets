"""Temporary: a real mouse and keyboard on a Mac, with another app in front. Removed before release."""
import ctypes as C, os, subprocess, sys, tempfile, time
import pets
from PIL import ImageGrab
pets.HERE = tempfile.mkdtemp(dir="/tmp")
root, live = pets.start(); pet = live[0]; tk = pets.tk
def wait(s):
    end = time.time() + s
    while time.time() < end: root.update(); time.sleep(0.01)
def shot(n): ImageGrab.grab().save(f"shot-lab-{n}.png")
class P(C.Structure): _fields_ = [("x", C.c_double), ("y", C.c_double)]
q = C.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
q.CGEventCreateMouseEvent.restype = q.CGEventCreateKeyboardEvent.restype = C.c_void_p
q.CGEventCreateMouseEvent.argtypes = [C.c_void_p, C.c_uint32, P, C.c_uint32]; q.CGEventCreateKeyboardEvent.argtypes = [C.c_void_p, C.c_uint16, C.c_bool]
q.CGEventPost.argtypes = [C.c_uint32, C.c_void_p]; q.CGEventKeyboardSetUnicodeString.argtypes = [C.c_void_p, C.c_ulong, C.c_void_p]
def mouse(kind, x, y, b=0): q.CGEventPost(0, q.CGEventCreateMouseEvent(None, kind, P(x, y), b)); wait(0.15)
def click(x, y): mouse(5, x, y); mouse(1, x, y); mouse(2, x, y)
def key(ch, code=0):
    for down in (True, False):
        e = q.CGEventCreateKeyboardEvent(None, code, down)
        if ch: q.CGEventKeyboardSetUnicodeString(e, 1, C.byref(C.c_uint16(ord(ch))))
        q.CGEventPost(0, e); wait(0.05)
def walk(w):
    for x in w.winfo_children(): yield x; yield from walk(x)
for w in list(pets.open_windows.values()): w.destroy()
wait(0.5)
got = []
bubble = pets.Bubble(pet, "Test", "Type here?", {"options": [{"label": "Yes"}, {"label": "No"}]}, got.append, lambda: got.append("skip")) if len(sys.argv) < 2 else None
pet.bubble = bubble
subprocess.run(["open", "-a", "Finder"]); wait(2)
print("trusted", q.AXIsProcessTrusted(), "focus before", root.focus_displayof())
e = next(x for x in walk(bubble.win) if isinstance(x, tk.Entry))
click(e.winfo_rootx() + 40, e.winfo_rooty() + e.winfo_height() // 2); wait(0.5)
for ch in "hello mac": key(ch)
wait(0.3); print("typed", repr(e.get())); shot("typed")
key(None, 36); wait(0.5); print("answer", got)
bubble.win.destroy(); pet.bubble = None; wait(0.3)
x0, y0 = pet.x, pet.y; cx, cy = x0 + pet.size // 2, y0 + pet.size // 2
mouse(5, cx, cy); mouse(1, cx, cy); mouse(6, cx - 100, cy - 200); mouse(6, cx - 200, cy - 300); print("held", (x0, y0), (pet.x, pet.y)); shot("held")
mouse(2, cx - 200, cy - 300); wait(2); print("landed", (pet.x, pet.y))
pets.open_pets(root, live); wait(1); shot("list")
