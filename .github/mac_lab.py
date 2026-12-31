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
log = []
def watch(w, n):
    for ev in ("<Button-1>", "<B1-Motion>", "<Motion>", "<ButtonRelease-1>", "<Enter>", "<Leave>"):
        w.bind(ev, lambda e, ev=ev: log.append((ev[1:-1], e.x, e.y, e.state)), add="+")
def style(w, a="plain", b="none"): w.tk.call("::tk::unsupported::MacWindowStyle", "style", w, a, b)
def make(n, prep):
    w = tk.Toplevel(root, bg="white"); w.geometry("80x80+500+200"); prep(w)
    c = tk.Canvas(w, bg="white", highlightthickness=0, width=80, height=80); c.pack(); c.create_rectangle(0, 0, 80, 80, fill="red"); return w, c
def go(n, cx, cy, where):
    log.clear(); mouse(5, cx - 3, cy); mouse(5, cx, cy); mouse(1, cx, cy)
    for k in range(1, 5): mouse(6, cx - 30 * k, cy - 20 * k)
    print("DRAG", n, "pressed", bool(q.CGEventSourceButtonState(0, 0)), where()); mouse(2, cx - 120, cy - 80); wait(0.3); print("   ", where(), log[:14])
q.CGEventSourceButtonState.restype = C.c_bool; q.CGEventSourceButtonState.argtypes = [C.c_int32, C.c_uint32]
where = lambda: (pet.x, pet.y, pet.moved, bool(pet.grab))
watch(pet.pic, "pet")
def jump(n):
    cx, cy = pet.x + pet.size // 2, pet.y + pet.size // 2
    log.clear(); mouse(5, cx, cy); mouse(1, cx, cy); mouse(6, cx - 100, cy - 200); mouse(6, cx - 200, cy - 300)
    print("JUMP", n, where()); mouse(2, cx - 200, cy - 300); wait(0.3); print("   ", n, where(), log[:12]); pet.close(); wait(2)
jump("fresh")
for again in (1, 2):
    b = pets.Bubble(pet, "Test", "Type here?", {"options": [{"label": "Yes"}]}, lambda a: None, lambda: None); pet.bubble, pet.bubble_ticks = b, 10 ** 9
    wait(1); e = next(x for x in walk(b.win) if isinstance(x, tk.Entry)); click(e.winfo_rootx() + 40, e.winfo_rooty() + 8); wait(0.3)
    for ch in "hey": key(ch)
    key(None, 36); wait(0.3); pet.close(); wait(0.3)
    jump(f"straight after typing {again}"); jump(f"next one {again}")
    pet.x = pet.target = 700
