"""DeskPets: two desktop pets that relay Claude Code questions.
  pythonw pets.py         run the pets
  python  pets.py --hook  called by Claude Code: event JSON on stdin, answer JSON on stdout
  python  pets.py --ask "Question?" [--option A --option B] [--from Name]
                          for any other assistant: prints the answer, or exits with code 1
  python  pets.py --newest  prints the version of the latest release
"""
import argparse, colorsys, ctypes, functools, getpass, hashlib, itertools, json, math, os, platform, queue, random, re, shlex, shutil, struct, subprocess, sys, tempfile, threading, time, types, wave
from ctypes import wintypes
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener, answer_challenge, deliver_challenge

VERSION = "1.7"  # releases are tagged with this, and the build refuses a tag that differs
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
LINUX = not WIN and not MAC
if WIN:
    import winsound
else:
    import fcntl
FROZEN = getattr(sys, "frozen", False)  # running as the packaged program
PACKAGED = LINUX and os.path.abspath(__file__).startswith("/usr/")  # installed from the .deb
DATA = (os.path.expandvars(r"%APPDATA%\DeskPets") if WIN else os.path.expanduser("~/Library/Application Support/DeskPets") if MAC
        else os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "DeskPets"))
HERE = DATA if FROZEN or PACKAGED else os.path.dirname(os.path.abspath(__file__))  # settings and drawings
PIPE = r"\\.\pipe\DeskPets-" + getpass.getuser() if WIN else os.path.join(DATA, getpass.getuser() + ".sock")
PIPE_KIND = "AF_PIPE" if WIN else "AF_UNIX"
QUIET = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
PLACE = "this PC" if WIN else "this Mac" if MAC else "this computer"
SECRET = os.path.join(HERE, "pipe.key")  # proves to each side of the pipe that the other belongs to this user
POWERSHELL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
KEY = "systemTransparent" if MAC else "#ff00ff" if WIN else "#262230"  # transparent colour; on Linux the edges are cut instead, so match the outline


# ---- hook side ----
def find_question(msg):
    # ponytail: only a message whose last line ends in "?" counts; mid-message questions are missed.
    msg = msg.replace("\r", "").replace("**", "").replace("`", "").strip()
    if not msg.rstrip('*_)" ').endswith("?"):
        return None
    para = msg.split("\n\n")[-1].strip()
    return para if len(para) <= 600 else "..." + para[-600:]


def read_secret():
    with open(SECRET, "rb") as f:
        key = f.read()
    if len(key) < 32:
        raise ValueError("bad key")
    return key


def make_secret():
    """The pets write the key once; the relay only ever reads it."""
    try:
        return read_secret()
    except (OSError, ValueError):
        with os.fdopen(os.open(SECRET, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:  # only this user may read it
            f.write(os.urandom(32))
        return read_secret()


def relay(data, stop, who):
    """Show questions on the pets and return the answers, or None. Raises when the pets are not running."""
    load_settings()
    with Client(PIPE, PIPE_KIND, authkey=read_secret()) as c:
        c.send_bytes(json.dumps({"input": data, "stop": stop, "from": who}).encode())
        if not c.poll(options["WaitMinutes"] * 60):  # then the assistant asks in its own app
            return None
        return json.loads(c.recv_bytes())


def ask(args):
    """One question from any assistant's command line. Returns the exit code."""
    a = argparse.ArgumentParser(prog="pets.py")
    a.add_argument("--ask", required=True, metavar="QUESTION")
    a.add_argument("--option", action="append", default=[], help="repeat for each choice, up to 6")
    a.add_argument("--from", dest="who", default="", help="name shown in the bubble")
    a = a.parse_args(args)
    q = a.ask.strip()[:600]
    if not q:
        print("The question is empty.", file=sys.stderr)
        return 1
    try:
        answers = relay({"questions": [{"question": q, "options": [{"label": o[:200]} for o in a.option[:6] if o.strip()]}]}, False, a.who[:40])
    except (OSError, EOFError, ValueError, AuthenticationError):
        answers = None
    if not answers:
        print("No answer from the desktop pets. Ask in the chat instead.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write((answers[q] + "\n").encode())
    return 0


def hook(ev):
    """Return the JSON-able hook output, or None to let Claude Code ask normally."""
    stop = ev.get("hook_event_name") == "Stop"
    if stop:
        q = find_question(ev.get("last_assistant_message") or "")
        if not q:
            return None
        opts = [] if " or " in q else [{"label": "Yes"}, {"label": "No"}]
        data = {"questions": [{"question": q, "options": opts}]}
    elif ev.get("tool_name") == "AskUserQuestion":
        data = ev["tool_input"]
    else:
        return None
    answers = relay(data, stop, os.path.basename(ev.get("cwd", "").rstrip("\\/")))
    if not answers:
        return None
    if stop:
        return {"decision": "block", "reason": "The user answered your question through their desktop pet.\n"
                f"Question: {q}\nTheir answer: {answers[q]}"}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "updatedInput": {**data, "answers": answers}}}


# ---- pet side ----
def checked(ask):
    """The question reduced to the parts and types the bubble expects. Raises when it makes no sense."""
    questions = []
    for q in ask["input"]["questions"][:10]:
        options = [{k: str(o[k])[:1000] for k in ("label", "description") if o.get(k)} for o in (q.get("options") or [])[:10]]
        if not isinstance(q["question"], str) or not all("label" in o for o in options):
            raise ValueError("bad question")
        questions.append({"question": q["question"], "options": options, "multiSelect": q.get("multiSelect") is True})
    if not questions:
        raise ValueError("no questions")
    return {"input": {"questions": questions}, "stop": ask["stop"] is True, "from": str(ask["from"])[:60]}


def serve(inbox, secret):
    def talk(conn):
        ask = None
        try:
            with conn:
                deliver_challenge(conn, secret)
                answer_challenge(conn, secret)
                ask = checked(json.loads(conn.recv_bytes(1_000_000)))
                ask.update(answers={}, done=threading.Event(), result=None)
                inbox.put(("add", ask))
                while not ask["done"].wait(0.3):
                    if conn.poll():  # the hook never speaks twice, so this means it left
                        inbox.put(("drop", ask))
                        return
                conn.send_bytes(json.dumps(ask["result"]).encode())
                conn.poll(2)  # let the hook read before closing
        except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError, AuthenticationError):
            if ask:  # Windows reports a departed hook as a broken pipe
                inbox.put(("drop", ask))
    if not WIN:
        os.makedirs(os.path.dirname(PIPE), mode=0o700, exist_ok=True)
        if os.path.exists(PIPE):
            os.remove(PIPE)  # left behind by a crash: only one copy of the pets runs at a time
    with Listener(PIPE, PIPE_KIND, backlog=32) as srv:  # Macs refuse callers when the line is full
        while True:
            try:
                conn = srv.accept()
            except OSError:
                continue
            threading.Thread(target=talk, args=(conn,), daemon=True).start()


class _Monitor(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("full", ctypes.c_long * 4), ("work", ctypes.c_long * 4), ("flags", ctypes.c_ulong)]


class _XScreen(ctypes.Structure):
    _fields_ = [("number", ctypes.c_int)] + [(n, ctypes.c_short) for n in "xywh"]


class _XRect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short), ("w", ctypes.c_ushort), ("h", ctypes.c_ushort)]


class _NSRect(ctypes.Structure):
    _fields_ = [(n, ctypes.c_double) for n in "xywh"]


class X11:
    """The few things Tk can't do on Linux: windows with a shape, and where the panels are."""
    def __init__(self):
        P, L, I = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
        self.x, self.ext = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXext.so.6")
        for f, result, *args in ((self.x.XOpenDisplay, P, ctypes.c_char_p), (self.x.XDefaultRootWindow, L, P), (self.x.XInternAtom, L, P, ctypes.c_char_p, I),
                                 (self.x.XFree, I, P), (self.x.XFlush, I, P), (self.x.XGetDefault, ctypes.c_char_p, P, ctypes.c_char_p, ctypes.c_char_p),
                                 (self.x.XGetWindowProperty, I, P, L, L, ctypes.c_long, ctypes.c_long, I, L, P, P, P, P, P),
                                 (self.x.XQueryTree, I, P, L, P, P, P, P), (self.x.XDisplayWidth, I, P, I), (self.x.XDisplayHeight, I, P, I),
                                 (self.ext.XShapeCombineRectangles, None, P, L, I, I, I, P, I, I, I)):
            f.restype, f.argtypes = result, args
        self.d = self.x.XOpenDisplay(None)
        if not self.d:
            raise OSError("no X display")
        self.root = self.x.XDefaultRootWindow(self.d)

    def numbers(self, name):
        """A property of the desktop, as a list of numbers; empty when the window manager doesn't set it."""
        kind, size, n, more, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        ref = ctypes.byref
        if self.x.XGetWindowProperty(self.d, self.root, self.x.XInternAtom(self.d, name.encode(), 0), 0, 1024, 0, 0, ref(kind), ref(size), ref(n), ref(more), ref(data)) or not data:
            return []
        found = list((ctypes.c_long * n.value).from_address(data.value)) if size.value == 32 else []
        self.x.XFree(data)
        return found

    def monitors(self):
        """left, top, right, bottom of every monitor."""
        whole = [(0, 0, self.x.XDisplayWidth(self.d, 0), self.x.XDisplayHeight(self.d, 0))]
        try:
            query = ctypes.CDLL("libXinerama.so.1").XineramaQueryScreens
        except OSError:
            return whole
        n = ctypes.c_int()
        query.restype, query.argtypes = ctypes.POINTER(_XScreen), [ctypes.c_void_p, ctypes.c_void_p]
        found = query(self.d, ctypes.byref(n))
        boxes = [(m.x, m.y, m.x + m.w, m.y + m.h) for m in found[:n.value]] if found else []
        if found:
            self.x.XFree(found)
        return boxes or whole

    def areas(self):
        """The monitors without their panels."""
        desk = (self.numbers("_NET_CURRENT_DESKTOP") or [0])[0]
        four = lambda v: [(v[i], v[i + 1], v[i] + v[i + 2], v[i + 1] + v[i + 3]) for i in range(0, len(v) - 3, 4)]
        each = four(self.numbers(f"_GTK_WORKAREAS_D{desk}"))  # Cinnamon and GNOME give one per monitor
        if each:
            return each
        whole = four(self.numbers("_NET_WORKAREA"))  # others give one box around all monitors
        if not whole:
            return self.monitors()
        w = whole[desk] if desk < len(whole) else whole[0]
        cut = [(max(l, w[0]), max(t, w[1]), min(r, w[2]), min(b, w[3])) for l, t, r, b in self.monitors()]
        return [c for c in cut if c[2] > c[0] and c[3] > c[1]] or [w]

    def shape(self, win):
        """Show only the parts of a window listed in win.parts."""
        win.winfo_pointerx()  # waits until the server knows the window
        top, root, parent, kids, n = win.winfo_id(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p(), ctypes.c_uint()
        while self.x.XQueryTree(self.d, top, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n)):
            if kids:
                self.x.XFree(kids)
            if parent.value in (0, root.value):
                break
            top = parent.value
        rects = (_XRect * len(win.parts))(*win.parts)
        self.ext.XShapeCombineRectangles(self.d, top, 0, 0, 0, rects, len(rects), 0, 0)
        self.x.XFlush(self.d)


@functools.lru_cache(None)
def x11(): return X11()


def mac_areas():
    """Every screen without the menu bar and the Dock, measured from the top left as Tk does."""
    o, P = ctypes.CDLL("/usr/lib/libobjc.A.dylib"), ctypes.c_void_p
    o.objc_getClass.restype = o.sel_registerName.restype = P
    o.objc_getClass.argtypes = o.sel_registerName.argtypes = [ctypes.c_char_p]
    def send(to, name, result=P, *args):
        big = result is _NSRect and os.uname().machine == "x86_64"
        f = ctypes.CFUNCTYPE(result, P, P, *[ctypes.c_ulong] * len(args))(ctypes.cast(o.objc_msgSend_stret if big else o.objc_msgSend, P).value)
        return f(to, o.sel_registerName(name), *args)
    screens = send(o.objc_getClass(b"NSScreen"), b"screens")
    each = [send(screens, b"objectAtIndex:", P, i) for i in range(send(screens, b"count", ctypes.c_ulong))]
    top = send(each[0], b"frame", _NSRect).h
    boxes = [send(s, b"visibleFrame", _NSRect) for s in each]
    return [(round(b.x), round(top - b.y - b.h), round(b.x + b.w), round(top - b.y)) for b in boxes]


@functools.lru_cache(1)
def areas(moment):
    return mac_areas() if MAC else x11().areas()


def work_area(x, y):
    """left, top, right, bottom of the screen nearest to (x, y), minus the taskbar."""
    if not WIN:
        far = lambda a: max(a[0] - x, 0, x - a[2]) + max(a[1] - y, 0, y - a[3])
        return min(areas(int(time.time()) // 2), key=far)  # looked up again every two seconds
    u = ctypes.windll.user32
    u.MonitorFromPoint.argtypes, u.MonitorFromPoint.restype = [wintypes.POINT, ctypes.c_ulong], ctypes.c_void_p
    u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    m = _Monitor(size=ctypes.sizeof(_Monitor))
    u.GetMonitorInfoW(u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2), ctypes.byref(m))
    return tuple(m.work)


def mouse_down():
    """Is the left button really down? Macs only."""
    held = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices").CGEventSourceButtonState
    held.restype, held.argtypes = ctypes.c_bool, (ctypes.c_int32, ctypes.c_uint32)
    return held(0, 0)


def bare(w):
    """No title bar, always on top, and see-through where nothing is drawn."""
    if MAC:  # overrideredirect windows can't be typed in on a Mac
        w.tk.call("::tk::unsupported::MacWindowStyle", "style", w, "plain", "none")
        w.attributes("-topmost", True, "-transparent", True)
        return
    w.overrideredirect(True)
    w.attributes("-topmost", True)
    if WIN:
        w.attributes("-transparentcolor", KEY)
    else:
        w.parts = []
        w.bind("<Map>", lambda e: e.widget is w and w.parts and x11().shape(w))


def see_through_image(canvas, x, y, img, tags=""):
    """Draw a picture at its top left corner. Macs only draw pictures over something solid, so there each square gets one underneath."""
    for px, py, pw, ph in img.parts if MAC else ():
        canvas.create_rectangle(x + px, y + py, x + px + pw, y + py + ph, fill="#262230", width=0, tags=tags)
    canvas.create_image(x, y, image=img, anchor="nw", tags=tags)


def cut_out(w, parts):
    """On Linux, trim the window to these boxes (x, y, width, height). Windows and Macs do it by colour."""
    if LINUX and parts is not w.parts:
        w.parts = parts
        if w.winfo_ismapped():
            x11().shape(w)


# What a pet says when clicked. Add lines or whole personalities here; the Appearance window picks them up.
PERSONALITIES = {
    "Productive": [
        "I hold things together. Professionally.", "Have you tried stapling it? I kid. Never staple.",
        "Under pressure is where I do my best work.", "I have opinions about your margins.",
        "One thing at a time. Then the next thing.", "I made a list of my lists.",
        "Small steps count. I count them.", "That tab has been open since Tuesday.",
        "Finish line spotted. Keep going.", "I alphabetized the taskbar in my mind.",
        "Two minutes of tidying? I'm in.", "Drink some water, then conquer the inbox.",
        "Done is my favorite word.", "Let's give this pile a deadline."],
    "Shy": [
        "oh! um... hello.", "that was nice. thank you.", "i found a leaf earlier. it was a good leaf.",
        "you're doing okay, i think.", "i was hoping you'd come by.", "i practiced saying hi. hi.",
        "is it alright if i stand here?", "your cursor is very gentle.",
        "i hummed a little. did you hear?", "sorry, i was watching the clouds on your wallpaper.",
        "i like it when it's quiet with you.", "i saved you a clover.",
        "um... you should take a little rest.", "i was brave today. i walked all the way over there."],
    "Cheerful": [
        "Hi!", "I like it here.", "You're back! Best part of my day!", "High five! I'll jump for it!",
        "Today is going to be a good one.", "I did a spin while you were away!",
        "You've got this, and I've got snacks!", "Look at you go!", "Everything is better with company!",
        "I'm glad you're here!", "Hooray for whatever you just did!", "My feet are happy today!",
        "Let's celebrate something small!", "You click, I smile. Great system!"],
    "Grumpy": [
        "What.", "I was having a perfectly good stand.", "Fine. Hello.", "Five more minutes of silence, please.",
        "The taskbar is drafty.", "You again. I suppose that's alright.", "I'm frowning on the inside too.",
        "Somebody moved my spot.", "I had plans. They were sitting.", "Hmph. Nice weather, I guess.",
        "Click gently. I'm vintage.", "I'll allow it. Once.", "My other foot was comfortable first.",
        "Don't tell anyone I like you."],
    "Dramatic": [
        "At last! My audience returns!", "I have crossed the entire taskbar for you!",
        "The cursor approaches. Destiny!", "I shall remember this click forever!",
        "Gasp! You noticed me!", "Tonight, I nap. Tomorrow, glory!", "Behold! My good side! Both of them!",
        "The floor caught me. We are bonded now.", "Bring me a snack, that I may live!",
        "I wept when you minimized that window.", "Such a click! Such feeling!",
        "What a day this has been!", "I faint! I recover! I bow!",
        "The spotlight, please. A little to the left."],
    "Sleepy": [
        "Mmf... hello.", "I was resting my eyes. All of them.", "Is it bedtime yet?", "Yaaawn. Sorry. Hi.",
        "I had a very nice dream.", "Five more minutes...", "This taskbar is surprisingly cozy.",
        "I'll walk over there after my nap.", "Zzz... oh! I'm awake.", "Blankets are a wonderful invention.",
        "You look like you could use a nap too.", "I counted sheep. They counted me back.",
        "Shhh. The icons are sleeping.", "Wake me for snacks."],
}


# Names and personalities of the two built-in pets; drawn pets keep theirs in their slot.
people = {  # "given": False on newer installs, which start with only Braid
    "Fern": {"name": "Fern", "personality": "Shy", "phrases": {}, "bubble": {}, "squeak": "High", "edits": {}, "removed": False, "given": True},
    "Clamp": {"name": "Clamp", "personality": "Productive", "phrases": {}, "bubble": {}, "squeak": "Low", "edits": {}, "removed": False, "given": True},
}


# ---- settings ----
SETTINGS = os.path.join(HERE, "settings.json")
DEFAULTS = {
    "Clamp": {"Body": "#22a09c", "Tie": "#f48c36", "Wires": "#96a0b0"},
    "Fern": {"Fur": "#a86038", "Tummy and spots": "#fae8cc", "Wings": "#8cb868", "Wing spots": "#f8d460"},
    "Bubble": {"Background": "#fff2a8", "Flower": "#f58ab8"},
}
colors = {k: dict(v) for k, v in DEFAULTS.items()}
options = {"Squeak": True, "Walk": True, "WaitMinutes": 3}


PITCH = {"Low": 700, "High": 1100}


def clean_lines(lines):
    """Non-empty phrases, without repeats, at a length a bubble can hold."""
    lines = ("".join(c for c in l if c.isprintable()).strip()[:200] for l in lines if isinstance(l, str))
    return list(dict.fromkeys(l for l in lines if l))[:100]


def read_person(who, saved):
    if isinstance(saved.get("name"), str) and saved["name"].strip():
        who["name"] = saved["name"].strip()[:20]
    if saved.get("personality") in PERSONALITIES:
        who["personality"] = saved["personality"]
    if isinstance(saved.get("phrases"), dict):
        who["phrases"] = {k: clean_lines(v) for k, v in saved["phrases"].items() if k in PERSONALITIES and isinstance(v, list) and clean_lines(v)}
    if saved.get("squeak") in ("Low", "High"):
        who["squeak"] = saved["squeak"]
    if isinstance(saved.get("bubble"), dict):
        who["bubble"] = {k: v for k, v in saved["bubble"].items() if k in DEFAULTS["Bubble"] and isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)}


def read_edits(saved):
    """Squares drawn over a built-in pet: per view, N rows of N, where "" means untouched. Anything odd is ignored."""
    good = lambda g: isinstance(g, list) and len(g) == N and all(isinstance(r, list) and len(r) == N and all(
        isinstance(c, str) and (c in ("", ".") or re.fullmatch(r"#[0-9a-fA-F]{6}", c)) for c in r) for r in g)
    return {v: saved[v] for v in ("front", "side") if good(saved.get(v))} if isinstance(saved, dict) else {}


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        for k in ("Squeak", "Walk"):
            options[k] = saved.get(k) is not False
        for key, who in people.items():
            mine = saved.get("Pets", {}).get(key, {})
            read_person(who, mine)
            who["removed"] = mine.get("removed") is True
            who["given"] = mine.get("given") is not False
            who["edits"] = read_edits(mine.get("edits"))
        if saved.get("WaitMinutes") in (1, 2, 3):
            options["WaitMinutes"] = saved["WaitMinutes"]
        for group, parts in colors.items():
            for part in parts:
                c = saved.get(group, {}).get(part, "")
                if re.fullmatch(r"#[0-9a-fA-F]{6}", c):
                    parts[part] = c
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # missing or damaged file: defaults


def save_settings():
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump({**colors, **options, "Pets": people}, f, indent=2)


def rgb(c): return [int(c[i:i + 2], 16) for i in (1, 3, 5)]
def darker(c): return "#%02x%02x%02x" % tuple(int(v * 0.65) for v in rgb(c))
def lighter(c): return "#%02x%02x%02x" % tuple(int(v + (255 - v) * 0.45) for v in rgb(c))
def brightness(c): return sum(w * (v / 255) ** 2.2 for w, v in zip((0.2126, 0.7152, 0.0722), rgb(c)))
def text_on(c): return "black" if brightness(c) > 0.18 else "white"  # whichever contrasts more


def bubble_colors(who):
    """A pet's own bubble colours; colors["Bubble"] fills in for a pet that never chose any."""
    return {**colors["Bubble"], **who["bubble"]}


def palette(name, c=None):
    """Sprite letters to colours, with this pet's chosen colours applied."""
    c, p = c or colors[name], dict(COLORS)
    if name == "Clamp":
        p.update(T=c["Body"], t=darker(c["Body"]), O=c["Tie"], S=c["Wires"])
    elif name == "Fern":
        p.update(B=c["Fur"], C=c["Tummy and spots"], g=c["Wings"], G=darker(c["Wings"]), Y=c["Wing spots"])
    else:
        p.update(P=c["Flower"], p=darker(c["Flower"]))
    return p


def picture(root, rows, pal, zoom):
    img = tk.PhotoImage(master=root, width=len(rows[0]), height=len(rows))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c != ".":
                img.put(pal[c], (x, y))
    img = img.zoom(zoom)
    img.parts = [(x * zoom, y * zoom, zoom, zoom) for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."]
    return img


# ---- pets the user draws ----
MY_PETS = os.path.join(HERE, "my_pets.json")
N = 20  # sprites are N x N; a drawing is N rows of N cells, each "." or "#rrggbb"


def blank(): return [["."] * N for _ in range(N)]
def drawn(grid): return any(c != "." for row in grid for c in row)


MAX_PETS = 5  # built-in and drawn together


def new_slot(name):
    return {"name": name, "personality": "Cheerful", "phrases": {}, "bubble": {}, "squeak": "High", "shown": False, "front": blank(), "side": blank()}


slots = []  # one per drawn pet


def read_drawing(s):
    """A checked slot from saved or shared data. Raises when anything about the drawing is off."""
    for view in ("front", "side"):
        g = s[view]
        if len(g) != N or any(len(r) != N or not all(c == "." or re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in r) for r in g):
            raise ValueError("bad drawing")
    slot = new_slot("My pet")
    read_person(slot, s)
    slot.update(front=[list(r) for r in s["front"]], side=[list(r) for r in s["side"]])
    return slot


def export_pet(slot, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"deskpet": 1, **{k: slot[k] for k in ("name", "personality", "phrases", "squeak", "front", "side")}, "bubble": bubble_colors(slot)}, f)


def import_pet(path):
    """A slot from a shared file. Only drawing and text are read; nothing in the file can run."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read(1_000_001)
        if len(text) > 1_000_000:
            raise ValueError("too big")
        s = json.loads(text)
        if s["deskpet"] != 1:
            raise ValueError("unknown version")
        slot = read_drawing(s)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise ValueError("This isn't a DeskPets design, or the file is damaged.")
    if not drawn(slot["front"]):
        raise ValueError("This design has no front view.")
    slot["name"] = "".join(c for c in slot["name"] if c.isprintable()).strip() or "My pet"
    return slot


PICTURES = "*.png *.bmp *.gif *.jpg *.jpeg *.tif *.tiff *.ico"
if LINUX:
    PICTURES += " " + PICTURES.upper()  # file names are case-sensitive there


def read_picture(path, limit=240):
    """Rows of (r, g, b, a) from any common picture, thinned to at most `limit` squares a side."""
    if not WIN:
        try:
            from PIL import Image
        except ImportError:
            raise ValueError("Opening pictures needs Pillow. Install it with: pip install Pillow")
        try:
            with Image.open(path, formats=["PNG", "BMP", "GIF", "JPEG", "TIFF", "ICO"]) as im:
                w, h = im.size
                if w * h <= 40_000_000:
                    px = im.convert("RGBA").load()
        except Exception:  # Pillow raises many kinds for a damaged file
            raise ValueError("This isn't a picture DeskPets can open, or the file is damaged.")
        if not 0 < w * h <= 40_000_000:
            raise ValueError("This picture is too big. Use one under 40 megapixels.")
        step = max(1, w / limit, h / limit)
        return [[px[int((i + 0.5) * step), int((j + 0.5) * step)] for i in range(max(1, int(w / step)))] for j in range(max(1, int(h / step)))]
    g, P = ctypes.windll.gdiplus, ctypes.c_void_p
    class Data(ctypes.Structure):
        _fields_ = [("w", ctypes.c_uint), ("h", ctypes.c_uint), ("stride", ctypes.c_int), ("format", ctypes.c_int), ("scan", P), ("reserved", P)]
    token, img, w, h, data = P(), P(), ctypes.c_uint(), ctypes.c_uint(), Data()
    startup = (ctypes.c_byte * 24)(1)  # GdiplusStartupInput: version 1, the rest zero
    if g.GdiplusStartup(ctypes.byref(token), startup, None):
        raise ValueError("Windows could not open pictures.")
    try:
        if g.GdipCreateBitmapFromFile(ctypes.c_wchar_p(os.path.abspath(path)), ctypes.byref(img)):
            raise ValueError("This isn't a picture DeskPets can open, or the file is damaged.")
        g.GdipGetImageWidth(img, ctypes.byref(w)); g.GdipGetImageHeight(img, ctypes.byref(h))
        w, h = w.value, h.value
        if not 0 < w * h <= 40_000_000:
            raise ValueError("This picture is too big. Use one under 40 megapixels.")
        if g.GdipBitmapLockBits(img, None, 1, 0x26200A, ctypes.byref(data)):  # read only, 32-bit BGRA
            raise ValueError("This isn't a picture DeskPets can open, or the file is damaged.")
        try:
            step, rows = max(1, w / limit, h / limit), []
            across = [int((i + 0.5) * step) * 4 for i in range(max(1, int(w / step)))]
            for j in range(max(1, int(h / step))):
                line = ctypes.string_at(data.scan + int((j + 0.5) * step) * data.stride, w * 4)
                rows.append([(line[i + 2], line[i + 1], line[i], line[i + 3]) for i in across])
            return rows
        finally:
            g.GdipBitmapUnlockBits(img, ctypes.byref(data))
    finally:
        if img:
            g.GdipDisposeImage(img)
        g.GdiplusShutdown(token)


def shrink(rows):
    """Any picture as an N x N drawing: a plain background goes, and the rest is fitted to stand on the bottom edge."""
    h, w = len(rows), len(rows[0])
    grid = [[c[:3] if c[3] >= 128 else None for c in r] for r in rows]
    corners = {grid[0][0], grid[0][-1], grid[-1][0], grid[-1][-1]}
    solid = not any(c is None for r in grid for c in r)
    near = lambda a, b: a is not None and max(abs(i - j) for i, j in zip(a, b)) <= 24  # JPEGs smudge a plain colour
    if solid and all(near(c, grid[0][0]) for c in corners):  # clear it inwards from the edges only
        back, todo = grid[0][0], [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
        while todo:
            x, y = todo.pop()
            if 0 <= x < w and 0 <= y < h and near(grid[y][x], back):
                grid[y][x] = None
                todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    ys = [y for y, r in enumerate(grid) if any(r)]
    xs = [x for x in range(w) if any(r[x] for r in grid)]
    if not ys:
        raise ValueError("This picture is blank.")
    if w == h and w % N == 0:  # already drawn on this grid, perhaps enlarged: keep every square where it is
        x0, y0, cw, ch = 0, 0, w, h
    else:
        x0, y0, cw, ch = xs[0], ys[0], xs[-1] - xs[0] + 1, ys[-1] - ys[0] + 1
    step = max(1, max(cw, ch) / N)
    nw, nh = max(1, min(N, round(cw / step))), max(1, min(N, round(ch / step)))
    out = blank()
    for j in range(nh):
        for i in range(nw):
            cells = [grid[y][x] for y in range(y0 + j * ch // nh, max(y0 + j * ch // nh + 1, y0 + (j + 1) * ch // nh))
                     for x in range(x0 + i * cw // nw, max(x0 + i * cw // nw + 1, x0 + (i + 1) * cw // nw))]
            seen = [c for c in cells if c]
            if 2 * len(seen) >= len(cells):
                best = max(set(seen), key=seen.count)
                if 3 * seen.count(best) < len(seen):  # a photo: no main colour, so mix them
                    best = tuple(sum(v) // len(seen) for v in zip(*seen))
                out[N - nh + j][(N - nw) // 2 + i] = "#%02x%02x%02x" % best
    if not drawn(out):
        raise ValueError("This picture is too thin to turn into a pet.")
    return out


def import_picture(path):
    """A slot whose front view is this picture. It walks facing the front until a side view is drawn."""
    name = "".join(c for c in os.path.splitext(os.path.basename(path))[0] if c.isprintable()).strip()[:20].strip()
    slot = new_slot(name or "My pet")
    slot["front"] = shrink(read_picture(path))
    return slot


def load_slots():
    try:
        with open(MY_PETS, encoding="utf-8") as f:
            saved = json.load(f)
        found = []
        for s in saved[:MAX_PETS]:
            slot = read_drawing(s)
            slot["shown"] = s["shown"] is True
            if drawn(slot["front"]) or drawn(slot["side"]) or not re.fullmatch(r"My pet( \d+)?", slot["name"]):  # skip untouched ones
                found.append(slot)
        slots[:] = found
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        try:  # keep the unreadable file, so a later save can't wipe the drawings in it
            os.replace(MY_PETS, MY_PETS + ".unreadable")
        except OSError:
            pass


def save_slots():
    with open(MY_PETS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(slots, f)
    os.replace(MY_PETS + ".tmp", MY_PETS)


SOUNDS = tempfile.gettempdir() if WIN else DATA  # /tmp is shared with other users


playing = None


def play(path):
    """Play a sound without waiting for it, or stop with None. Only one plays at a time."""
    if WIN:
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT if path else 0)
        except RuntimeError:
            pass  # no sound device
        return
    global playing
    if playing and playing.poll() is None:
        playing.terminate()
    player = next((p for p in (["afplay"], ["paplay"], ["pw-play"], ["aplay", "-q"]) if shutil.which(p[0])), None)
    playing = subprocess.Popen([*player, path], **QUIET) if player and path else None


def make_squeak(name, pitch):
    """Write a short two-chirp squeak and return its path."""
    rate, samples, phase = 22050, [], 0
    for length, low, high in ((0.09, 1.0, 1.7), (0.03, 0, 0), (0.12, 1.2, 1.9)):
        n = int(rate * length)
        for i in range(n):
            t = i / n
            phase += 2 * math.pi * pitch * (low + (high - low) * math.sin(math.pi * t)) / rate
            loud = math.sin(math.pi * t) * 0.25 if low else 0
            samples.append(int(32767 * loud * (math.sin(phase) + 0.3 * math.sin(2 * phase)) / 1.3))
    path = os.path.join(SOUNDS, f"deskpets-{name}.wav")
    with wave.open(path, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
        f.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return path


def squeak(path):
    if options["Squeak"]:
        play(path)


FLOWER = [
    "...ppp...",
    "..pPPPp..",
    ".pppPppp.",
    "pPPpYpPPp",
    "pPPYYYPPp",
    "pPPpYpPPp",
    ".pppPppp.",
    "..pPPPp..",
    "...ppp..."]


COLORS = {'K': '#262230', 'T': '#22a09c', 't': '#167478', 'S': '#96a0b0', 'O': '#f48c36', 'B': '#a86038', 'C': '#fae8cc', 'P': '#e88470', 'G': '#3e683e', 'g': '#8cb868', 'Y': '#f8d460', 'W': '#ffffff'}
CLAMP = [
    "....SSS......SSS....",
    "...S...S....S...S...",
    "...S...S....S...S...",
    "...S...S....S...S...",
    "....S..S....S..S....",
    "....S..S....S..S....",
    ".....SSKKKKKKSS.....",
    "....KKTTTTTTTTKK....",
    "....KTTTTTTTTTTK....",
    "...KTTWWTTTTWWTTK...",
    "...KTTWKTTTTKWTTK...",
    "...KTTTTTTTTTTTTK...",
    "..KTTTTTKKKKTTTTTK..",
    "..KTTTTTTTTTTTTTTK..",
    ".KTTTTTTTOOTTTTTTTK.",
    ".KTTTTTTOOOOTTTTTTK.",
    ".KtttttttOOtttttttK.",
    ".KKKKKKKKKKKKKKKKKK.",
    "....KK........KK....",
    "...KKK........KKK...",
]
CLAMP_BLINK = [
    "...KTTTTTTTTTTTTK...",
    "...KTTKKTTTTKKTTK...",
]
FERN = [
    "..KK............KK..",
    ".KBBK..........KBBK.",
    ".KBCBK..KKKK..KBCBK.",
    "..KBCBKKBBBBKKBCBK..",
    "...KBBBBBCCBBBBBK...",
    "....KBBCBBBBCBBK....",
    "....KBBBBBBBBBBK....",
    "....KBWKBBBBKWBK....",
    "....KBKKBBBBKKBK....",
    "....KPBCCCCCCBPK....",
    ".GG..KBCCKKCCBK..GG.",
    "GggG..KKCCCCKK..GggG",
    "GgYgGG.KBBBBK.GGgYgG",
    "GgYYgGKBBCCBBKGgYYgG",
    ".GggGGKBCCCCBKGGggG.",
    "..GGGGKBCCCCBKGGGG..",
    "...GgGKBCCCCBKGgG...",
    "....GGKBBCCBBKGG....",
    "......KBKBBKBK......",
    "......KKKKKKKK......",
]
FERN_BLINK = [
    "....KBBBBBBBBBBK....",
    "....KBKKBBBBKKBK....",
]


FERN_SIDE = [
    "...........KK.KK....",
    "...........KBKKBK...",
    "...........KCBKBK...",
    "...........KBBBBK...",
    "..........KBCBBBBK..",
    "..GGG.....KBBBWKBK..",
    ".GgggG....KBBBKKBBK.",
    ".GgYYgG...KBPBBCCKK.",
    ".GgYYggG..KBBCCCCK..",
    "..GggggGG.KBBKKKK...",
    "..KGGgggGKBBBK......",
    ".KCKBGGGGBBBBK......",
    "..KBBCBBBCBBBK......",
    "..KBBBBCBBBBBK......",
    "..KBBCCCCCCBBK......",
    "..KBKKBKKBKKBK......",
    "..KBKKBKKBKKBK......"]
FERN_WALK = [
    FERN_SIDE + [".KBKKBK..KBKKBK.....", ".KBK.KBK.KBK.KBK....", ".KKK.KKK.KKK.KKK...."],
    FERN_SIDE + ["...KBKBK..KBKBK.....", "...KBKBK..KBKBK.....", "...KKKKK..KKKKK....."]]
CLAMP_WALK = [
    CLAMP[:18] + ["....KK.......KKK....", "...KKK.............."],
    CLAMP[:18] + ["....KKK.......KK....", "..............KKK..."]]


def guess_mouth(front):
    # ponytail: just below the middle of the drawing; right for the templates. Let people place it if theirs look off.
    cells = [(x, y) for y, row in enumerate(front) for x, c in enumerate(row) if c != "."] or [(9, 0), (9, 19)]
    top, bottom = cells[0][1], cells[-1][1]
    head = [x for x, y in cells if y <= top + (bottom - top) // 2]  # so a tail doesn't pull it sideways
    return max(1, min(N - 2, (min(head) + max(head)) // 2)), min(N - 2, top + round((bottom - top) * 0.5))


class Pet:
    hop = False  # bounce while walking, for pets with a single side view

    def __init__(self, root, key, who, art, blink, blink_row, walk, start):
        self.root, self.key, self.who, self.last_line = root, key, who, None  # key never changes; who holds name and personality
        self.px = max(3, round(4 * root.winfo_fpixels("1i") / 96))
        self.size = 20 * self.px
        if art:
            self.art = {"open": art, "shut": art[:blink_row] + blink + art[blink_row + 2:]}
        for i, rows in enumerate(walk):
            self.art["right%d" % i], self.art["left%d" % i] = rows, [r[::-1] for r in rows]
        self.win = w = tk.Toplevel(root, bg=KEY)
        w.title(self.name); bare(w)
        self.pic = tk.Canvas(w, bg=KEY, highlightthickness=0) if MAC else tk.Label(w, bg=KEY, bd=0)
        self.pic.pack()
        self.worn = None
        self.paint()
        self.tune()
        l, t, r, b = work_area(0, 0)
        self.x, self.y, self.vy = l + int((r - l) * start), b - self.size, 0
        self.target, self.pause, self.tick = self.x, 60, 0
        self.queue, self.shown, self.bubble, self.bubble_ticks = [], None, None, 0
        self.grab, self.moved, self.hidden, self.all, self.treat_until = None, False, False, [self], 0
        self.menu = tk.Menu(w, tearoff=0)
        for click in ("<Button-2>", "<Control-Button-1>") if MAC else ("<Button-3>",):
            self.pic.bind(click, self.popup)
        self.pic.bind("<Button-1>", self.press)
        self.pic.bind("<B1-Motion>", self.drag)
        self.pic.bind("<ButtonRelease-1>", self.release)
        self.step()

    def paint(self):
        """Every frame is the original art with the user's own squares over it, so blinking and walking carry on."""
        edits, frames = self.who["edits"], {}
        # ponytail: past a quarter of the squares it counts as a new drawing, and the old blink and steps would show through, so they stop.
        self.redrawn = {v: sum(c != "" for r in g for c in r) > N * N // 4 for v, g in edits.items()}
        self.hop = self.redrawn.get("side", False)
        self.slot = {"front": self.over("open", "front"), "side": self.over("right0", "side")}
        for k in ("open", "shut", "right0", "right1"):
            view = "side" if k.startswith("right") else "front"
            frames[k] = self.slot[view] if self.redrawn.get(view) else self.over(k, view)
        for i in "01":
            frames["left" + i] = [r[::-1] for r in frames["right" + i]]
        same = {c: c for rows in frames.values() for r in rows for c in r}
        self.img = {k: picture(self.root, rows, same, self.px) for k, rows in frames.items()}
        self.add_treats()
        self.wear("open")

    def wear(self, look):
        img = self.img[look]
        if img is self.worn:
            return
        self.worn = img
        if MAC:
            self.pic.delete("all")
            self.pic.config(width=img.width(), height=img.height())
            see_through_image(self.pic, 0, 0, img)
        else:
            self.pic.config(image=img)
            cut_out(self.win, img.parts)

    def original(self, frame):
        pal = palette(self.key)
        return [[pal.get(c, ".") for c in r] for r in self.art[frame]]

    def over(self, frame, view):
        rows, edits = self.original(frame), self.who["edits"].get(view)
        return [[e or c for c, e in zip(r, er)] for r, er in zip(rows, edits)] if edits else rows

    def save_drawing(self):
        """Keep only the squares that differ from the original."""
        self.who["edits"] = {v: g for v, frame in (("front", "open"), ("side", "right0")) for g in
                             [[[c if c != o else "" for c, o in zip(r, orig)] for r, orig in zip(self.slot[v], self.original(frame))]] if any(c for r in g for c in r)}
        save_settings()

    @property
    def has_art(self): return drawn(self.slot["front"])

    @property
    def name(self): return self.who["name"]

    def rename(self, text):
        self.who["name"] = text.strip()[:20] or (f"My pet {slots.index(self.who) + 1}" if isinstance(self, Custom) else self.key)
        self.save()

    def save(self): save_settings()

    def phrases(self): return self.who["phrases"].get(self.who["personality"]) or PERSONALITIES[self.who["personality"]]

    def design(self):
        """This pet as a drawn pet's slot, to export."""
        return {**new_slot(self.name), **{k: self.who[k] for k in ("personality", "phrases", "squeak", "bubble")}, **self.slot}

    def tune(self): self.squeak = make_squeak(self.key, PITCH[self.who["squeak"]])

    def main_color(self): return next(iter(colors[self.key].values()))

    def chat(self):
        """Say a line that fits the personality, never the same one twice in a row."""
        lines = self.phrases()
        self.last_line = random.choice([l for l in lines if l != self.last_line] or lines)
        self.say(self.last_line)

    def treat(self):
        self.treat_until = time.time() + 5
        self.say(random.choice(["Crunchy. Thank you.", "For me? Best day."]))

    def mouth(self): return guess_mouth(self.slot["front"]) if self.redrawn.get("front") else (9, 11) if self.key == "Fern" else (9, 12)

    def add_treats(self):
        """Front views with a tiny cupcake at the mouth: three pink squares over a brown one."""
        x, y = self.mouth()
        for k in ("open", "shut"):
            img = self.img["treat " + k] = self.img[k].copy()
            img.parts = self.img[k].parts + [(cx * self.px, cy * self.px, self.px, self.px) for cx, cy in ((x - 1, y), (x, y), (x + 1, y), (x, y + 1))]
            for cx, cy, c in ((x - 1, y, "#ff8fc0"), (x, y, "#ff8fc0"), (x + 1, y, "#ff8fc0"), (x, y + 1, "#7a4a28")):
                img.put(c, to=(cx * self.px, cy * self.px, (cx + 1) * self.px, (cy + 1) * self.px))

    def popup(self, e):
        m, out = self.menu, [p for p in self.all if not p.hidden]
        m.delete(0, "end")
        m.add_command(label="Give a treat", command=self.treat)
        m.add_command(label="Settings", command=lambda: open_settings(self.root, self.all))
        m.add_command(label="My pets", command=lambda: open_pets(self.root, self.all))
        m.add_separator()
        for p in self.all:
            if p.hidden and p.has_art:
                m.add_command(label=f"Bring back {p.name}", command=p.show)
        m.add_command(label=f"Close {self.name}", command=self.hide if len(out) > 1 else self.root.destroy)
        if len(out) > 1:
            m.add_command(label="Close both" if len(out) == 2 else "Close all", command=self.root.destroy)
        m.tk_popup(e.x_root, e.y_root)

    def hide(self):
        """Close this pet only; another one takes over its waiting questions."""
        self.hidden = True
        self.close()
        waiting, self.queue = self.queue, []
        self.win.withdraw()
        ensure_someone(self.root, self.all)
        for ask in waiting:
            self.add(ask)

    def remove(self):
        """Delete this pet for good; a built-in one can be brought back."""
        self.hide()  # hands over its questions
        self.all.remove(self)
        self.win.after_cancel(self.job)
        self.win.destroy()
        self.forget()

    def forget(self):
        self.who["removed"] = True
        save_settings()

    def show(self):
        self.hidden = False
        self.win.deiconify()
        self.say("I'm back!")

    def press(self, e): self.grab, self.moved = (e.x_root - self.x, e.y_root - self.y, e.x_root, e.y_root), False
    def drag(self, e):
        if not self.grab:
            return
        gx, gy, sx, sy = self.grab
        if self.moved or abs(e.x_root - sx) + abs(e.y_root - sy) > 5:
            if not self.moved:
                squeak(self.squeak)
            self.moved = True
            self.x, self.y, self.vy = e.x_root - gx, e.y_root - gy, 0
            self.target = self.x
            self.win.geometry(f"+{self.x}+{self.y}")
    def release(self, e=None):
        if MAC and self.grab and mouse_down():  # a quick first move off the pet makes Tk report this early, so follow the mouse from here
            x, y = self.win.winfo_pointerxy()
            self.drag(types.SimpleNamespace(x_root=x, y_root=y))
            self.win.after(15, self.release)
            return
        self.grab = None
        if not self.moved:
            self.chat()

    def area(self): return work_area(self.x + self.size // 2, self.y + self.size // 2)

    def step(self):
        if self.hidden:
            self.job = self.win.after(300, self.step)
            return
        self.tick += 1
        l, t, r, b = self.area()
        floor, bob, falling = b - self.size, False, False
        look = "shut" if self.tick % 80 < 3 else "open"
        eating = time.time() < self.treat_until
        if not self.grab:
            self.x = max(l, min(r - self.size, self.x))
            if self.y < floor or self.vy < 0:
                falling = True
                self.vy += 0.6 * self.px
                self.y = int(self.y + self.vy)
                if self.y >= floor:  # land, with a small bounce after a long drop
                    self.y, self.vy = floor, -0.35 * self.vy if self.vy > 5 * self.px else 0
            elif self.bubble:
                self.y, bob = floor, self.shown and self.tick % 20 < 10
            elif self.pause > 0 or eating or not options["Walk"]:
                self.y = floor
                self.pause = max(0, self.pause - 1)
            elif abs(self.x - self.target) <= self.px:
                self.pause = random.randint(40, 200)
                self.target = max(l, min(r - self.size, self.x + random.randint(-400, 400)))
            else:
                way = 1 if self.target > self.x else -1
                self.x += max(1, self.px // 2) * way
                bob = self.hop and self.tick % 8 < 4
                look = ("right" if way > 0 else "left") + str(self.tick // 4 % 2)
        self.wear("treat " + look if eating else look)
        if LINUX and self.tick % 20 == 0 and not self.menu.winfo_ismapped():  # some window managers let others cover the pets
            for w in (self.win, self.bubble and self.bubble.win):
                w and w.lift()
        self.win.geometry(f"+{self.x}+{self.y - (self.px if bob else 0)}")
        if self.bubble and not self.shown:
            self.bubble_ticks -= 1
            if self.bubble_ticks <= 0:
                self.close()
        if self.bubble:
            self.bubble.place(self)
        self.job = self.win.after(20 if falling or self.grab else 50, self.step)

    def close(self):
        if self.bubble:
            self.bubble.win.destroy()
        self.bubble = self.shown = None

    def say(self, text):
        if self.shown or self.hidden:  # never cover a question
            return
        self.close()
        self.bubble, self.bubble_ticks = Bubble(self, self.name, text), 80

    def add(self, ask):
        if self.hidden:
            return next(p for p in self.all if not p.hidden).add(ask)
        self.queue.append(ask)
        if not self.shown:
            self.next()

    def drop(self, ask):
        if ask in self.queue:
            self.queue.remove(ask)
        if self.shown is ask:
            self.close(); self.next()

    def next(self):
        if not self.queue:
            return
        self.close()
        ask = self.shown = self.queue[0]
        q = next((q for q in ask["input"]["questions"] if q["question"] not in ask["answers"]), None)
        if q is None:
            return self.finish(ask, ask["answers"])
        def answer(text):
            ask["answers"][q["question"]] = text
            self.next()
        who = self.name + (f"  |  {ask['from']}" if ask["from"] else "")
        self.bubble = Bubble(self, who, q["question"], q, answer, lambda: self.finish(ask, None))

    def dismiss(self):
        """The flower was clicked: close the bubble. A question goes back to the assistant's own app."""
        self.finish(self.shown, None, quiet=True) if self.shown else self.close()

    def finish(self, ask, result, quiet=False):
        ask["result"] = result
        ask["done"].set()
        self.queue.remove(ask)
        self.close()
        if self.queue:
            self.next()
        elif not quiet:
            self.say("Got it. Passing that along." if result else "Okay, it's waiting in the app.")


class Custom(Pet):
    """A pet the user drew: one front view, and one side view that flips to face where it walks."""
    hop = True

    count = itertools.count()

    def __init__(self, root, slot, start):
        self.slot = slot
        super().__init__(root, f"mine{next(self.count)}", slot, None, None, 0, (), start)
        if not (self.slot["shown"] and drawn(self.slot["front"])):
            self.hidden = True
            self.win.withdraw()

    def design(self): return self.slot

    @property
    def has_art(self): return drawn(self.slot["front"])

    def save(self): save_slots()
    def save_drawing(self): save_slots()

    def forget(self):
        slots.remove(self.slot)
        save_slots()

    def main_color(self):
        """The most used colour that isn't outline-dark or white."""
        cells = [c for row in self.slot["front"] for c in row if c != "." and 0.03 < brightness(c) < 0.9]
        return max(set(cells), key=cells.count) if cells else DEFAULTS["Fern"]["Fur"]

    def mouth(self): return guess_mouth(self.slot["front"])

    def paint(self):
        front = self.slot["front"]
        side = self.slot["side"] if drawn(self.slot["side"]) else front
        pal = {c: c for g in (front, side) for row in g for c in row}
        make = lambda rows: picture(self.root, rows, pal, self.px)
        front, right, left = make(front), make(side), make([r[::-1] for r in side])
        self.img = {"open": front, "shut": front, "right0": right, "right1": right, "left0": left, "left1": left}
        self.add_treats()
        self.wear("open")

    def hide(self):
        self.slot["shown"] = False
        save_slots()
        super().hide()

    def show(self):
        self.slot["shown"] = True
        save_slots()
        super().show()


def outline_parts(pts, edge):
    """A polygon as one box per row of pixels, grown by the width of its outline."""
    corners, parts = list(zip(pts[::2], pts[1::2])), []
    for y in range(int(min(pts[1::2])), int(max(pts[1::2])) + 1):
        xs = sorted(x0 + (y + 0.5 - y0) * (x1 - x0) / (y1 - y0) for (x0, y0), (x1, y1) in zip(corners, corners[1:] + corners[:1]) if (y0 <= y + 0.5) != (y1 <= y + 0.5))
        parts += [(max(0, int(a) - edge), max(0, y - edge), int(b) - int(a) + 2 * edge + 1, 2 * edge + 1) for a, b in zip(xs[::2], xs[1::2])]
    return parts


class Bubble:
    # ponytail: no scrolling; four options with very long descriptions could run past a small screen.
    def __init__(self, pet, who, text, q=None, answer=None, skip=None):
        u = self.u = pet.px / 4
        wrap = int((320 if q else 230) * u)
        chosen = bubble_colors(pet.who)
        bg = self.bg = chosen["Background"]
        fg = text_on(bg)
        self.win = w = tk.Toplevel(pet.root, bg=KEY)
        w.withdraw(); bare(w)
        self.canvas = tk.Canvas(w, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        box = tk.Frame(self.canvas, bg=bg)
        def label(t, font, width=wrap):
            tk.Label(box, text=t, font=font, fg=fg, bg=bg, wraplength=width, justify="left").pack(anchor="w", pady=2)
        label(who, (FACE, 8, "bold"), wrap - int(30 * u))  # leaves room for the flower
        label(text, (FACE, 10, "bold" if q else "normal"))
        if q:
            checks = []
            for o in q.get("options") or []:
                t = o["label"] + ("\n" + o["description"] if o.get("description") else "")
                style = dict(text=t, font=(FACE, 10), wraplength=wrap - 30, justify="left", anchor="w", relief="solid", bd=1, bg="#fffdf0", fg="black")
                if q.get("multiSelect"):
                    v = tk.BooleanVar(w)
                    checks.append((v, o["label"]))
                    b = tk.Checkbutton(box, variable=v, **style)
                else:
                    b = tk.Button(box, command=lambda l=o["label"]: answer(l), **style)
                b.pack(fill="x", pady=3)
            label("Or type your own answer:", (FACE, 8))
            entry = tk.Entry(box, font=(FACE, 10), width=36, relief="solid", bd=1)
            entry.spoken = "Type your own answer"
            entry.pack(fill="x", pady=2)
            entry.bind("<Button-1>", lambda e: entry.focus_force())
            def send(_=None):
                parts = [l for v, l in checks if v.get()] + [entry.get().strip()]
                if any(parts):
                    answer(", ".join(p for p in parts if p))
            entry.bind("<Return>", send)
            row = tk.Frame(box, bg=bg); row.pack(fill="x", pady=(4, 0))
            tk.Button(row, text="Send", command=send, bg="#167478", fg="white", relief="flat", padx=14).pack(side="left")
            tk.Button(row, text="Answer in the app instead", command=skip, bg=bg, fg=fg, relief="flat").pack(side="right")
            for b in (*box.winfo_children(), *row.winfo_children()):
                if LINUX and b.winfo_class() in ("Button", "Checkbutton"):
                    b.config(highlightbackground=bg)
        box.update_idletasks()
        # room around the text: left/right padding, the flower poking out of the top right corner, and the tail
        self.w, self.h = box.winfo_reqwidth() + int(36 * u), box.winfo_reqheight() + int(46 * u)
        self.canvas.config(width=self.w, height=self.h)
        self.canvas.create_window(int(15 * u), int(18 * u), window=box, anchor="nw")
        self.close, self.flower = lambda: pet.dismiss(), picture(pet.root, FLOWER, palette("Bubble", chosen), max(2, round(3 * u)))
        see_through_image(self.canvas, self.w - self.flower.width(), 0, self.flower, "flower")
        self.canvas.tag_bind("flower", "<Button-1>", lambda e: self.close())
        self.canvas.tag_bind("flower", "<Enter>", lambda e: self.canvas.config(cursor="hand2"))
        self.canvas.tag_bind("flower", "<Leave>", lambda e: self.canvas.config(cursor=""))
        self.tx = None
        self.place(pet)
        w.title(f"{who}: {text}")
        w.deiconify()
        if q and WIN:  # screen readers announce this as an alert, by the title above
            w.update_idletasks()
            ctypes.windll.user32.NotifyWinEvent(2, wintypes.HWND(int(w.wm_frame(), 16)), 0, 0)

    def place(self, pet):
        l, t, r, b = pet.area()
        mid = pet.x + pet.size // 2
        x = max(l, min(r - self.w, mid - self.w // 2))
        self.win.geometry(f"+{x}+{max(t, pet.y - pet.px - self.h)}")
        u = self.u
        x0, y0, x1, y1, c = 2 * u, 8 * u, self.w - 8 * u, self.h - 16 * u, 18 * u
        tx = max(x0 + c + 10 * u, min(x1 - c - 10 * u, mid - x))
        if tx == self.tx:
            return
        self.tx = tx
        pts = []
        for cx, cy, a in ((x1 - c, y0 + c, -90), (x1 - c, y1 - c, 0), (x0 + c, y1 - c, 90), (x0 + c, y0 + c, 180)):
            if a == 90:  # the tail sits on the bottom edge, between the two lower corners
                pts += [tx + 10 * u, y1, tx, y1 + 13 * u, tx - 10 * u, y1]
            for i in range(10):
                th = math.radians(a + 10 * i)
                pts += [cx + c * math.cos(th), cy + c * math.sin(th)]
        self.canvas.delete("shape")
        self.canvas.create_polygon(pts, fill=self.bg, outline="#262230", width=2 * u, tags="shape")
        self.canvas.tag_lower("shape")
        if LINUX:
            cut_out(self.win, outline_parts(pts, round(u)) + [(self.w - self.flower.width() + x, y, w, h) for x, y, w, h in self.flower.parts])


PUPPY = [
    "....................",
    "......KKKKKKKK......",
    "...KKKBBBBBBBBKKK...",
    "..KEEKBBBCCBBBKEEK..",
    ".KEEEKBBBCCBBBKEEEK.",
    ".KEEEBBBBCCBBBBEEEK.",
    ".KEEEBKWBCCBWKBEEEK.",
    ".KEEEBKKBCCBKKBEEEK.",
    ".KEEKBBBCCCCBBBKEEK.",
    "..KK.KBCCKKCCBK.KK..",
    ".....KBCCCCCCBK.....",
    "......KBCPPCBK......",
    ".....KBBKPPKBBK.....",
    ".....KBBBKKBBBK.....",
    ".....KBBCCCCBBK.KK..",
    ".....KBCCCCCCBKKBBK.",
    ".....KBCCCCCCBKBBK..",
    ".....KBCCCCCCBBBK...",
    ".....KBKBBBBKBKK....",
    ".....KKKKKKKKKK....."]
PUPPY_SIDE = [
    "....................",
    "...........KKKKK....",
    "..........KBBBBBK...",
    ".KK......KEEBBBBK...",
    "KBBK.....KEEBBWKBK..",
    "KBBK.....KEEEBKKBBK.",
    ".KBBK....KEEEBBCCCKK",
    "..KBK....KEEEBCCCCCK",
    "..KBBK...KEEKBCCCKK.",
    "...KBKKKKKKKBBKPPK..",
    "...KBBBBBBBBBBKKK...",
    "...KBBBBBBBBBBK.....",
    "...KBBBBBBBBBBK.....",
    "...KBBCCCCCCBBK.....",
    "...KBBCCCCCCBBK.....",
    "...KBBKKKKKKBBK.....",
    "...KBBK....KBBK.....",
    "...KBBK....KBBK.....",
    "...KCCK....KCCK.....",
    "...KKKK....KKKK....."]
CAT = [
    "...KK..........KK...",
    "...KBK........KBK...",
    "...KBBK......KBBK...",
    "...KBPBKKKKKKBPBK...",
    "...KBPBEBEEBEBPBK...",
    "...KBBBEBEEBEBBBK...",
    "...KBBBBBEEBBBBBK...",
    "...KBYKBBBBBBKYBK...",
    "...KEYKBBPPBBKYEK...",
    "...KBBBBCKKCBBBBK...",
    "....KEBCCCCCCBEK....",
    ".....KKBCCCCBKK.....",
    "......KBBCCBBK......",
    ".....KBBCCCCBBK.KK..",
    ".....KEECCCCEEKKBBK.",
    ".....KBBCCCCBBK.KEK.",
    ".....KEECCCCEEKKBBK.",
    ".....KBBCCCCBBEEEK..",
    ".....KBKCBBCKBKKK...",
    ".....KKKKKKKKKK....."]
CAT_SIDE = [
    "...........KK..KK...",
    ".KK........KBKKBK...",
    "KBBK.......KBEBBK...",
    "KEEK......KBEBEBBK..",
    ".KBBK.....KBEBBYKBK.",
    "..KEEK....KEBBBYKBPK",
    "..KBBK....KBBBBBCCK.",
    "...KEK.....KBBCCCK..",
    "...KBBKKKKKKBBKKK...",
    "...KBBEBBEBBEBBK....",
    "...KBBEBBEBBEBBK....",
    "...KBBEBBEBBEBBK....",
    "...KBBCCCCCCCBBK....",
    "...KBBCCCCCCCBBK....",
    "...KBBKKKKKKKBBK....",
    "...KEEK.....KEEK....",
    "...KBBK.....KBBK....",
    "...KEEK.....KEEK....",
    "...KCCK.....KCCK....",
    "...KKKK.....KKKK...."]
BASE = {"K": "#262230", "W": "#ffffff"}
DEER = [re.sub("[GgY]", ".", r) for r in FERN]
DEER_SIDE = [re.sub("[GgY]", ".", r) for r in FERN_WALK[0]]
DEER_SIDE[10:12] = ["..KKKKKKKKBBBK......", ".KCKBBBBBBBBBK......"]  # the back, where the wings were
# Starting points for a drawing: front rows, side rows, colours.
TEMPLATES = {
    "Deer": (DEER, DEER_SIDE, COLORS),
    "Puppy": (PUPPY, PUPPY_SIDE, {**BASE, "B": "#d9a05b", "E": "#8a5a34", "C": "#fff0d8", "P": "#f08a94"}),
    "Cat": (CAT, CAT_SIDE, {**BASE, "B": "#8e929c", "E": "#3a3c46", "C": "#d9dbe1", "P": "#f28c9c", "Y": "#8ccf6a"}),
}


def template(name, outline=False):
    """A new drawn pet from a template, in its colours or as an outline to colour in."""
    front, side, pal = TEMPLATES[name]
    if outline:
        pal = {c: pal["K"] if c == "K" else "#ffffff" for c in pal}
    slot = new_slot("My pet")
    slot.update(front=[[pal.get(c, ".") for c in r] for r in front], side=[[pal.get(c, ".") for c in r] for r in side])
    return slot


# art, blink, blink row, walk, starting place. The first one listed is the first pet.
BUILT_IN = {
    "Fern": (FERN, FERN_BLINK, 7, FERN_WALK, 0.85),
    "Clamp": (CLAMP, CLAMP_BLINK, 9, CLAMP_WALK, 0.70),
}


def add_built_in(root, everyone, key):
    people[key]["removed"] = False
    pet = Pet(root, key, people[key], *BUILT_IN[key])
    pet.all = everyone
    everyone.append(pet)
    order = list(BUILT_IN)
    everyone.sort(key=lambda p: order.index(p.key) if p.key in order else len(order))
    return pet


def add_drawn(root, everyone, slot):
    pet = Custom(root, slot, max(0.05, 0.55 - 0.12 * slots.index(slot)))
    pet.all = everyone
    everyone.append(pet)
    return pet


def add_braid(root, everyone):
    slots.append(template("Cat"))
    slots[-1].update(name="Braid", bubble={"Background": "#e3e6ee", "Flower": "#f28c9c"}, shown=True)
    save_slots()
    return add_drawn(root, everyone, slots[-1])


def ensure_someone(root, everyone):
    """Somebody visible has to stay, to ask questions and hold the menu."""
    if all(p.hidden for p in everyone):
        pet = next((p for p in everyone if p.has_art), None) or (
            add_built_in(root, everyone, "Fern") if people["Fern"]["given"] and all(p.key != "Fern" for p in everyone) else add_braid(root, everyone))
        if pet.hidden:
            pet.show()


STARTUP = (os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeskPets.lnk") if WIN
           else os.path.expanduser("~/Library/LaunchAgents/org.deskpets.DeskPets.plist") if MAC
           else os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart", "deskpets.desktop"))
SHORTCUT = os.path.join(HERE, "DeskPets.lnk")
FACE = "Segoe UI" if WIN else "Helvetica Neue" if MAC else "sans-serif"
FONT, BOLD, CREAM = (FACE, 10), (FACE, 10, "bold"), "#fffdf0"
open_windows = {}


def window(root, title, pets):
    """A new window with this title, or None after raising the one already open."""
    w = open_windows.get(title)
    if w and w.winfo_exists():
        w.lift(); w.focus_force()
        return None
    w = open_windows[title] = tk.Toplevel(root, padx=16, pady=12)
    w.pets = pets
    w.title("DeskPets: " + title); w.resizable(False, False); w.attributes("-topmost", True)
    return w


def theme():
    """Colour every open window from the first pet: a light title bar over its main colour."""
    for w in open_windows.values():
        if not w.winfo_exists():
            continue
        main = w.pets[0].main_color()
        light, fg = lighter(main), text_on(main)
        def paint(x):
            kind = x.winfo_class()
            if getattr(x, "keep", False):  # swatches and pictures have their own colours
                pass
            elif kind in ("Toplevel", "Frame"):
                x.config(bg=main)
            elif kind == "Label":
                x.config(bg=main, fg=fg)
            elif kind == "Button" or kind == "Radiobutton" and not int(x["indicatoron"]):
                x.config(bg=light, fg="black", activebackground=CREAM, activeforeground="black", disabledforeground=darker(light))
                if kind == "Radiobutton":
                    x.config(selectcolor=CREAM)
            elif kind in ("Checkbutton", "Radiobutton"):
                x.config(bg=main, fg=fg, selectcolor=main, activebackground=main, activeforeground=fg, disabledforeground=light)
            if LINUX and kind in ("Button", "Checkbutton", "Radiobutton"):
                x.config(highlightbackground=main)  # the space for the keyboard focus ring
            for c in x.winfo_children():
                if c.winfo_class() != "Toplevel":
                    paint(c)
        paint(w)
        if not WIN:
            continue
        w.update_idletasks()
        r, g, b = rgb(light)
        for attribute, value in ((35, r | g << 8 | b << 16), (36, 0)):  # title bar and its text; Windows 10 ignores this
            v = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(w.wm_frame(), 16)), attribute, ctypes.byref(v), 4)


def make_shortcut(path):
    """Write a shortcut, or on a Mac or Linux a login item, that starts the pets."""
    if not WIN:
        command = ["/usr/bin/deskpets"] if PACKAGED else [sys.executable] if FROZEN else [sys.executable, os.path.abspath(__file__)]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if MAC:
            import plistlib
            with open(path, "wb") as f:
                plistlib.dump({"Label": "org.deskpets.DeskPets", "ProgramArguments": command, "RunAtLoad": True}, f)
        else:
            quoted = " ".join('"' + re.sub(r'(["`$\\])', r"\\\1", c).replace("\\", "\\\\").replace("%", "%%") + '"' for c in command)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"[Desktop Entry]\nType=Application\nName=DeskPets\nExec={quoted}\n")
        return
    target, args = (sys.executable, "") if FROZEN else (os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), f'"{os.path.abspath(__file__)}"')
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:DP_PATH); $s.TargetPath = $env:DP_TARGET; "
              "$s.Arguments = $env:DP_ARGS; $s.Save()")
    subprocess.run([POWERSHELL, "-NoProfile", "-Command", script], env={**os.environ, "DP_PATH": path, "DP_TARGET": target, "DP_ARGS": args},
                   creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL, timeout=30)
    if not os.path.exists(path):
        raise OSError("The shortcut could not be created.")


def swatch(parent, color, command, width=5):
    b = tk.Button(parent, width=width, relief="solid", bd=1, bg=color, activebackground=color, command=command)
    b.keep = True
    return b


ICONS = {
    "Draw": [
        "........KK.", ".......KPPK", "......KYKPK", ".....KYYYK.", "....KYYYK..", "...KYYYK...",
        "..KYYYK....", ".KWYYK.....", ".KWWK......", "KKKK.......", "KK........."],
    "Erase": [
        "...........", "......KKK..", ".....KPPPK.", "....KPPPPPK", "...KPPPPPK.", "..KWPPPPK..",
        ".KWWWPPK...", "KWWWWWK....", "KWWWWK.....", ".KKKK......", "..........."],
    "Undo": [
        "...........", "...K.......", "..KK.......", ".KKKKKKK...", "KKKKKKKKK..", ".KKKKKKKKK.",
        "..KK...KKK.", "...K....KK.", "........KK.", ".....KKKK..", ".....KKK..."]}


def icon(parent, name):
    pal = {"K": "#262230", "Y": "#f8c840", "P": "#f58ab8", "W": "#ffffff"}
    return picture(parent, ICONS[name], pal, max(1, round(parent.winfo_fpixels("1i") / 60)))


class Picker:
    """A colour picker that sits in the page. `aim` says what it is colouring and who hears about it."""
    W, H = 32, 24

    def __init__(self, parent):
        self.z = z = max(4, round(5 * parent.winfo_fpixels("1i") / 96))
        self.hsv, self.pick, self.square = (0, 0, 0), lambda c, done: None, None
        self.frame = f = tk.Frame(parent)
        self.title = tk.Label(f, font=FONT, anchor="w", justify="left", wraplength=self.W * z)
        self.title.pack(fill="x")
        def canvas(h):
            c = tk.Canvas(f, width=self.W * z, height=h, highlightthickness=1, highlightbackground="#262230", cursor="crosshair")
            c.pack(pady=(4, 0))
            return c
        self.sv, self.hue = canvas(self.H * z), canvas(3 * z)
        self.sv.create_image(1, 1, anchor="nw", tags="image")
        for i in range(self.W):
            self.hue.create_rectangle(i * z + 1, 0, i * z + z + 1, 3 * z + 2, width=0, fill=self.hex(i / self.W, 1, 1))
        for c, set_ in ((self.sv, self.set_sv), (self.hue, self.set_hue)):
            c.bind("<Button-1>", lambda e, s=set_: s(e, False))
            c.bind("<B1-Motion>", lambda e, s=set_: s(e, False))
            c.bind("<ButtonRelease-1>", lambda e, s=set_: s(e, True))
        row = tk.Frame(f); row.pack(fill="x", pady=(4, 0))
        self.now = tk.Label(row, width=5, relief="solid", bd=1); self.now.keep = True
        self.now.pack(side="left", padx=(0, 6))
        self.code = tk.StringVar(f)
        entry = tk.Entry(row, textvariable=self.code, width=9, font=FONT)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", self.typed)

    @staticmethod
    def hex(h, s, v): return "#%02x%02x%02x" % tuple(round(x * 255) for x in colorsys.hsv_to_rgb(h, s, v))

    def aim(self, title, color, pick):
        self.title.config(text=title)
        self.pick = pick
        self.show(color)

    def show(self, color):
        h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in rgb(color)))
        self.hsv = (h if s and v else self.hsv[0], s, v)  # greys have no hue of their own
        self.draw(color)

    def draw(self, color, typed=False):
        h, s, v = self.hsv
        z, w, t = self.z, self.W * self.z, self.H * self.z
        if self.square != h:
            self.square = h
            img = tk.PhotoImage(master=self.sv, width=self.W, height=self.H)
            img.put(" ".join("{" + " ".join(self.hex(h, x / (self.W - 1), 1 - y / (self.H - 1)) for x in range(self.W)) + "}" for y in range(self.H)))
            self.image = img.zoom(z)
            self.sv.itemconfig("image", image=self.image)
        self.sv.delete("mark"); self.hue.delete("mark")
        x, y = s * w, (1 - v) * t
        for r, c in ((6, "#000000"), (5, "#ffffff")):
            self.sv.create_oval(x - r, y - r, x + r, y + r, outline=c, width=2 if c == "#ffffff" else 1, tags="mark")
        self.hue.create_rectangle(h * w - 2, 1, h * w + 3, 3 * z, outline="#000000", fill="#ffffff", tags="mark")
        self.now.config(bg=color)
        if not typed:
            self.code.set(color)

    def set_sv(self, e, done):
        self.change(self.hsv[0], min(1, max(0, e.x / (self.W * self.z))), 1 - min(1, max(0, e.y / (self.H * self.z))), done)

    def set_hue(self, e, done):
        h, s, v = self.hsv
        self.change(min(0.999, max(0, e.x / (self.W * self.z))), s, v, done)

    def change(self, h, s, v, done):
        self.hsv = (h, s, v)
        c = self.hex(h, s, v)
        self.draw(c)
        self.pick(c, done)

    def typed(self, _):
        c = "#" + self.code.get().strip().lstrip("#").lower()
        if re.fullmatch(r"#[0-9a-f]{6}", c) and c != self.now["bg"]:
            h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in rgb(c)))
            self.hsv = (h if s and v else self.hsv[0], s, v)
            self.draw(c, typed=True)
            self.pick(c, True)


def twice(button, action, needed=lambda: True):
    """Make a button ask to be clicked a second time before it does something drastic."""
    text = button["text"]
    def calm():
        if button.winfo_exists():
            button.config(text=text)
    def click():
        if button["text"] == text and needed():
            button.config(text="Click again to confirm")
            button.after(4000, calm)
        else:
            calm()
            action()
    button.config(command=click)


# ---- AI assistants ----
CLAUDE = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")


def helper():
    """The command, as a list, that relays questions: a console program, so assistants can read its answer."""
    folder = os.path.dirname(sys.executable)
    if not WIN:
        return [os.path.join(folder, "DeskPets-ask")] if FROZEN else [sys.executable, os.path.abspath(__file__)]
    parts = [os.path.join(folder, "DeskPets-ask.exe")] if FROZEN else [os.path.join(folder, "python.exe"), os.path.abspath(__file__)]
    return [p.replace("\\", "/") for p in parts]


def is_ours(entry):
    text = json.dumps(entry)
    return "--hook" in text and ("pets.py" in text or "DeskPets-ask" in text)


def read_claude():
    """Claude Code's settings; {} when there are none yet. Raises when the file can't be understood."""
    try:
        with open(CLAUDE, encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        raise ValueError("unexpected contents")
    return data


def claude_connected():
    return any(is_ours(e) for e in read_claude().get("hooks", {}).get("PreToolUse", []))


def connect_claude(on):
    """Add or remove only our own hooks, keeping a copy of the file as it was."""
    data = read_claude()
    hooks = data.setdefault("hooks", {})
    for event in ("PreToolUse", "Stop"):
        entries = [e for e in hooks.get(event, []) if not is_ours(e)]
        if on:
            hook_ = {"type": "command", "command": helper()[0], "args": helper()[1:] + ["--hook"], "timeout": 200,
                     "statusMessage": "Asking through your desktop pet"}
            entries.append({**({"matcher": "AskUserQuestion"} if event == "PreToolUse" else {}), "hooks": [hook_]})
        hooks[event] = entries
        if not entries:
            del hooks[event]
    if not hooks:
        del data["hooks"]
    os.makedirs(os.path.dirname(CLAUDE), exist_ok=True)
    if os.path.exists(CLAUDE):
        shutil.copy2(CLAUDE, CLAUDE + ".deskpets-backup")
    with open(CLAUDE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(CLAUDE + ".tmp", CLAUDE)


def ask_command(question='--ask "Your question?" --option "First choice" --option "Second choice"'):
    """Works unchanged in PowerShell, Command Prompt and Bash, unless the program's path has a space."""
    if not WIN:
        return shlex.join(helper()) + " " + question
    exe, *rest = helper()
    if " " in exe:
        exe = "python" if rest else f'& "{exe}"'  # "&" is PowerShell's way to run a quoted path
    return " ".join([exe] + [f'"{r}"' for r in rest] + [question])


def instructions(who="Your name"):
    return ("When you need to ask me a question, run this command. It shows the question on my screen and prints my answer:\n\n"
            f"{ask_command()}\n\n"
            f"Leave out --option for an open question. Add --from \"{who}\" to show who is asking. "
            "I have a few minutes to answer, so let the command run for at least 200 seconds. "
            "If it exits with code 1, I did not answer there: ask me in the chat instead.")


HOME = os.path.expanduser("~")
CODEX = os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")
# Assistants that read one instructions file for every project. DeskPets adds a marked block to it, and removes only that.
RULES = {
    "ChatGPT (Codex)": os.path.join(CODEX, "AGENTS.md"),
    "Gemini (Gemini CLI, Antigravity)": os.path.join(HOME, ".gemini", "GEMINI.md"),
    "GitHub Copilot CLI": os.path.join(HOME, ".copilot", "copilot-instructions.md"),
}
# Assistants whose instructions are pasted in by hand, and where.
PASTE = {
    "Cursor": "In Cursor, open Settings, then Rules, and paste this as a User Rule.",
    "Copilot in VS Code": "In VS Code's Chat view, open the Chat Instructions menu, make a new instructions file for all your projects, and paste this.",
    "Windsurf": "In Windsurf's Cascade panel, open Rules or Memories, add a Global rule, and paste this.",
    "Cline": "In Cline, open the Rules panel, add a Global rule file, and paste this.",
    "opencode": "Paste this into AGENTS.md in the " + os.path.join(".config", "opencode") + " folder in your user folder.",
    "Another assistant": "Paste this into your assistant's rules or instructions. It works with any assistant that can run commands on " + PLACE + ".",
}
BLOCK = ("<!-- DeskPets: start -->", "<!-- DeskPets: end -->")


def rules_file(name):
    path = RULES[name]
    override = os.path.join(os.path.dirname(path), "AGENTS.override.md")  # Codex reads this one instead when it exists
    return override if "Codex" in name and os.path.exists(override) else path


def read_rules(path):
    """An instructions file split around our block: before, block, after. Raises when it can't be read safely."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        return "", "", ""
    if text.count(BLOCK[0]) != text.count(BLOCK[1]) or text.count(BLOCK[0]) > 1:
        raise ValueError("The DeskPets part of the file was edited by hand.")
    if BLOCK[0] not in text:
        return text, "", ""
    i, j = text.index(BLOCK[0]), text.index(BLOCK[1]) + len(BLOCK[1])
    if j <= i:
        raise ValueError("The DeskPets part of the file was edited by hand.")
    return text[:i], text[i:j], text[j:]


def rules_connected(name): return bool(read_rules(rules_file(name))[1])


def connect_rules(name, on):
    """Add or remove only our own block; everything else in the file stays as it was."""
    for path in {rules_file(name)} if on else {RULES[name], rules_file(name)}:
        before, block, after = read_rules(path)
        if on:
            if not block and before and not before.endswith("\n"):
                before += "\n"
            text = before + BLOCK[0] + "\n" + instructions(name.split(" (")[0]) + "\n" + BLOCK[1] + (after or "\n")
        elif block:
            text = before + after.removeprefix("\r").removeprefix("\n")
        else:
            continue
        if not text.strip():
            os.remove(path)  # there was nothing in it but us
            continue
        with open(path + ".deskpets-tmp", "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(path + ".deskpets-tmp", path)


def open_connect(root, pets):
    from tkinter import messagebox, ttk
    w = window(root, "AI assistants", pets)
    if not w:
        return
    tk.Label(w, text="Connect with one click", font=BOLD).pack(anchor="w")
    table = tk.Frame(w); table.pack(anchor="w", pady=(2, 10))
    def add(row, name, installed, connected, connect):
        """One assistant: its name, a button and how things stand."""
        tk.Label(table, text=name, font=FONT).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=2)
        button = tk.Button(table, font=FONT, padx=8, width=10)
        button.grid(row=row, column=1, pady=2)
        status = tk.Label(table, font=FONT)
        status.grid(row=row, column=2, sticky="w", padx=8)
        def refresh():
            try:
                on = connected()
                here = on or installed()
                status.config(text="Connected" if on else "Not connected" if here else "Not found on " + PLACE)
                button.config(text="Disconnect" if on else "Connect", command=lambda: change(not on), state="normal" if here else "disabled")
            except (OSError, ValueError, TypeError):
                status.config(text="Its settings file can't be read, so it was left alone.")
                button.config(text="Connect", state="disabled")
        def change(on):
            try:
                connect(on)
            except (OSError, ValueError, TypeError, AttributeError) as e:
                messagebox.showerror("DeskPets", f"The settings for {name} were not changed.\n{e}", parent=w)
            refresh()
        refresh()
    add(0, "Claude Code", lambda: True, claude_connected, connect_claude)
    for i, name in enumerate(RULES, 1):
        add(i, name, lambda n=name: os.path.isdir(os.path.dirname(RULES[n])), lambda n=name: rules_connected(n), lambda on, n=name: connect_rules(n, on))
    row = tk.Frame(w); row.pack(anchor="w")
    tk.Label(row, text="Or paste instructions into", font=BOLD).pack(side="left", padx=(0, 6))
    who = ttk.Combobox(row, values=list(PASTE), state="readonly", width=18, font=FONT)
    who.set("Cursor")
    who.pack(side="left")
    where = tk.Label(w, font=FONT, justify="left", anchor="nw", height=2, wraplength=round(5.2 * w.winfo_fpixels("1i")))
    where.pack(fill="x", pady=(4, 0))
    text = tk.Text(w, width=72, height=12, font=(FACE, 9), wrap="word", padx=6, pady=4)
    text.pack(pady=6)
    def asker(): return "Your name" if who.get() == "Another assistant" else who.get()
    def fill(_=None):
        where.config(text=PASTE[who.get()])
        text.config(state="normal")
        text.delete("1.0", "end")
        text.insert("1.0", instructions(asker()))
        text.config(state="disabled")
        who.selection_clear()
    who.bind("<<ComboboxSelected>>", fill)
    fill()
    tk.Label(w, text=f"Only assistants that can run commands on {PLACE} can reach your pets. The ChatGPT and Gemini websites and phone apps can't.",
             font=(FACE, 9), justify="left", wraplength=round(5.2 * w.winfo_fpixels("1i"))).pack(anchor="w", pady=(0, 6))
    def copy(t): w.clipboard_clear(); w.clipboard_append(t)
    def try_it():
        subprocess.Popen(helper() + ["--ask", "Can you see me okay?", "--option", "Yes", "--option", "No", "--from", "Test"], **QUIET)
    for label, command in (("Copy instructions", lambda: copy(instructions(asker()))), ("Copy command only", lambda: copy(ask_command())), ("Try it", try_it)):
        tk.Button(w, text=label, command=command, font=FONT, padx=6).pack(side="left", padx=(0, 6))
    tk.Button(w, text="Done", command=w.destroy, padx=14).pack(side="right")
    theme()
    w.focus_force()


# ---- uninstall ----
def program_files():
    """The program's own files, by name, so nothing else in the folder is ever touched."""
    folder = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
    if not FROZEN and os.path.exists(os.path.join(folder, ".git")):
        return folder, []  # a code project: its history isn't ours to delete
    if PACKAGED:
        return folder, [folder]  # removed by the system's own package tool
    if FROZEN and MAC:
        app = os.path.dirname(os.path.dirname(folder))  # DeskPets.app/Contents/MacOS
        return os.path.dirname(app), [app] if app.endswith(".app") else []
    names = ["DeskPets.exe", "DeskPets-ask.exe", "_internal"] if FROZEN else [
        "pets.py", "test_pets.py", "test_share.py", "test_exe.py", "test_uninstall.py", "test_security.py", "test_install.py", "test_first_run.py", "test_install_linux.py", "test_install_mac.py", "test_update.py", "build_linux.py", "installer.iss", "DeskPets.spec", "README.md", "LICENSE", ".gitignore", "__pycache__"]
    return folder, [p for p in (os.path.join(folder, n) for n in names) if os.path.exists(p)]


def data_files():
    """Settings, drawings, shortcuts and sounds."""
    desktop = os.path.join(os.path.expanduser("~"), "Desktop", "DeskPets.lnk")
    return [SECRET, SETTINGS, MY_PETS, MY_PETS + ".tmp", MY_PETS + ".unreadable", SHORTCUT, STARTUP, desktop, *([] if WIN else [PIPE, LOCK])] + [
        os.path.join(SOUNDS, n) for n in (os.listdir(SOUNDS) if os.path.isdir(SOUNDS) else []) if re.fullmatch(r"deskpets-(Clamp|Fern|mine\d+)\.wav", n)]


def remove_data():
    """Remove everything but the program. Returns what could not be removed."""
    left = []
    try:
        if claude_connected():
            connect_claude(False)
        data = data_files() + [CLAUDE + ".deskpets-backup"]
    except (OSError, ValueError, TypeError, AttributeError):
        left.append("the connection in Claude Code's settings")
        data = data_files()
    for name in RULES:
        try:
            connect_rules(name, False)
        except (OSError, ValueError):
            left.append(f"the DeskPets part of {RULES[name]}")
    play(None)  # let go of the sound file
    for path in data:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(path)
    for folder in {HERE, DATA}:
        try:
            os.rmdir(folder)  # only when empty
        except OSError:
            pass
    return left


def uninstall():
    """Remove everything. Returns what could not be removed; program files go once the pets have closed."""
    left = remove_data()
    folder, files = program_files()
    if not WIN:  # the same, with the system's own shell
        script = ('n=0; while kill -0 "$1" 2>/dev/null && [ $n -lt 200 ]; do sleep 0.3; n=$((n+1)); done; shift; '
                  + ("pkexec apt-get remove -y deskpets" if PACKAGED else 'for p in "$@"; do if [ -d "$p" ] && [ ! -L "$p" ]; then case "$p" in *.app|*/__pycache__) rm -rf -- "$p";; *) rmdir -- "$p";; esac; else rm -f -- "$p"; fi; done'))
        subprocess.Popen(["/bin/sh", "-c", script, "sh", str(os.getpid()), *files, *({folder, HERE, DATA} if not FROZEN else {DATA})], cwd="/", start_new_session=True, **QUIET)
        return left
    installer = os.path.join(folder, "unins000.exe")  # there when DeskPets-Setup.exe installed it; also clears Windows' list of apps
    if FROZEN and os.path.exists(installer):
        files = []
    else:
        installer = ""
    # A running program can't delete itself, so a small helper waits for it to close. Folders go only when empty.
    script = ("Wait-Process -Id $env:DP_PID -Timeout 60 -ErrorAction SilentlyContinue; Start-Sleep 1; "
              "if ($env:DP_INSTALLER) { Start-Process -FilePath $env:DP_INSTALLER -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'; exit }; "
              "foreach ($p in ($env:DP_FILES -split '\\|')) { if ($p) { Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue } }; "
              "foreach ($d in ($env:DP_FOLDERS -split '\\|')) { if ((Test-Path -LiteralPath $d) -and -not (Get-ChildItem -LiteralPath $d -Force)) { Remove-Item -LiteralPath $d -Force } }")
    subprocess.Popen([POWERSHELL, "-NoProfile", "-Command", script], cwd=os.environ.get("SystemRoot", "C:\\"),
                     env={**os.environ, "DP_PID": str(os.getpid()), "DP_INSTALLER": installer, "DP_FILES": "|".join(files), "DP_FOLDERS": "|".join({folder, HERE})},
                     **QUIET)
    return left


# ---- updates ----
RELEASES = "https://github.com/carteraspear/DeskPets/releases"


def fetch(url):
    """Open a page or file on GitHub. The only time DeskPets goes online, and only when asked to check for updates."""
    import ssl, urllib.request
    safe = ssl.create_default_context(cafile="/etc/ssl/cert.pem" if MAC else None)  # the packaged Mac app has no certificates of its own
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "DeskPets"}), timeout=20, context=safe)


def newest():
    """The version of the latest release. Its page forwards to one named after the version."""
    with fetch(RELEASES + "/latest") as page:
        found = re.fullmatch(re.escape(RELEASES) + r"/tag/v(\d+(?:\.\d+)+)", page.geturl())
    if not found:
        raise ValueError("no release found")
    return found[1]


def is_newer(version):
    return [int(n) for n in version.split(".")] > [int(n) for n in VERSION.split(".")]


def project_folder():
    """The folder when this runs from a Git copy of the project, else None."""
    folder = os.path.dirname(os.path.abspath(__file__))
    return folder if not FROZEN and not PACKAGED and os.path.exists(os.path.join(folder, ".git")) and shutil.which("git") else None


def installed_app():
    """What an update replaces: the Mac app, the Windows installer's folder or the Linux package. None when it was not installed."""
    folder, files = program_files()
    if PACKAGED:
        return folder
    if FROZEN and MAC:
        return files[0] if files and os.access(folder, os.W_OK) else None
    return folder if FROZEN and WIN and os.path.exists(os.path.join(folder, "unins000.exe")) else None


def download(version):
    """Fetch the installer for this system and check it against its published code. Returns its path."""
    name = "DeskPets-Setup.exe" if WIN else f"DeskPets-Mac-{'Apple' if platform.machine() == 'arm64' else 'Intel'}.dmg" if MAC else "deskpets.deb"
    url = f"{RELEASES}/download/v{version}/{name}"
    with fetch(url + ".sha256") as f:
        want = f.read(64).decode("ascii").lower()
    path, found = os.path.join(tempfile.mkdtemp(prefix="deskpets-update-"), name), hashlib.sha256()
    with fetch(url) as f, open(path, "wb") as out:
        while part := f.read(1 << 16):
            found.update(part)
            out.write(part)
    if found.hexdigest() != want:
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
        raise ValueError("The download doesn't match its published code, so it was deleted.")
    return path


def get_update(version):
    """Everything that can be done with the pets still open. Returns the installer, or None when the project folder was updated in place."""
    folder = project_folder()
    if not folder:
        return download(version)
    for args in (["fetch", "--quiet", "origin", "tag", "v" + version], ["merge", "--quiet", "--ff-only", "v" + version]):
        done = subprocess.run(["git", "-C", folder, *args], **{**QUIET, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}, text=True, timeout=120)
        if done.returncode:
            raise ValueError("Git could not update the project folder:\n" + done.stdout.strip()[-600:])


def install_update(version, path):
    """Start a helper that waits for the pets to close, installs, and opens them again. Pets and settings are in another folder and stay as they are."""
    app, again = installed_app(), ["--updated", version]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}  # or the new program would take itself for part of the old one
    if WIN:
        start = [os.path.join(app, "DeskPets.exe")] if path else [sys.executable, os.path.abspath(__file__)]
        # whatever happens to the installer, the pets come back and say how it went
        script = ("Wait-Process -Id $env:DP_PID -Timeout 60 -ErrorAction SilentlyContinue; Start-Sleep 1; "
                  "if ($env:DP_FILE) { try { Start-Process -FilePath $env:DP_FILE -ArgumentList '/SILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait } catch {}; "
                  "Remove-Item -LiteralPath (Split-Path -LiteralPath $env:DP_FILE) -Recurse -Force -ErrorAction SilentlyContinue }; "
                  "Start-Process -FilePath $env:DP_START -ArgumentList $env:DP_ARGS")
        subprocess.Popen([POWERSHELL, "-NoProfile", "-Command", script], cwd=os.environ.get("SystemRoot", "C:\\"),
                         env={**env, "DP_PID": str(os.getpid()), "DP_FILE": path or "", "DP_START": start[0], "DP_ARGS": subprocess.list2cmdline(start[1:] + again)}, **QUIET)
        return
    script = 'n=0; while kill -0 "$1" 2>/dev/null && [ $n -lt 200 ]; do sleep 0.3; n=$((n+1)); done; file=$2; app=$3; shift 3; '
    if path and MAC:  # the old app is only removed once the new one is in its place
        script += ('m=$(mktemp -d); rm -rf -- "$app.new"; if hdiutil attach "$file" -nobrowse -readonly -mountpoint "$m" && ditto "$m/DeskPets.app" "$app.new" && codesign --verify --deep "$app.new"; then '
                   'mv -- "$app" "$app.old" && { mv -- "$app.new" "$app" && rm -rf -- "$app.old" || mv -- "$app.old" "$app"; }; fi; '
                   'hdiutil detach "$m"; rm -rf -- "$app.new"; ')
    elif path:
        script += 'pkexec apt-get install -y "$file"; '
    if path:
        script += 'rm -rf -- "$(dirname "$file")"; '
    start = ["open", "-n", app, "--args"] if path and MAC else ["/usr/bin/deskpets"] if path else [sys.executable, os.path.abspath(__file__)]
    subprocess.Popen(["/bin/sh", "-c", script + 'exec "$@"', "sh", str(os.getpid()), path or "", app or "", *start, *again], cwd="/", env=env, start_new_session=True, **QUIET)


def in_background(w, work, done):
    """Run work() without freezing the pets, then done(result, error) back in the window, if it is still open."""
    box = []
    def run():
        try:
            box.append((work(), None))
        except Exception as e:  # offline, refused, damaged: all are told to the person
            box.append((None, e))
    def look():
        if w.winfo_exists():
            done(*box[0]) if box else w.after(100, look)
    threading.Thread(target=run, daemon=True).start()
    w.after(100, look)


def check_updates(root, w, button, note):
    from tkinter import messagebox
    def say(text, busy=False):
        note.config(text=text)
        button.config(state="disabled" if busy else "normal")
    def checked(version, error):
        if error:
            return say("Couldn't check. Are you online?")
        if not is_newer(version):
            return say(f"You have the newest version, {VERSION}.")
        say(f"Version {version} is out.")
        if not project_folder() and not installed_app():
            if messagebox.askyesno("DeskPets", f"DeskPets {version} is out. You have {VERSION}.\n\nThis copy can't update itself. Open the download page?", parent=w):
                open_releases()
            return
        if messagebox.askyesno("DeskPets", f"DeskPets {version} is out. You have {VERSION}.\n\nUpdate now? Your pets and settings are kept. The pets close for a moment and come back."
                               + (" You'll be asked for your password." if PACKAGED else ""), parent=w):
            say("Downloading...", True)
            in_background(w, lambda: get_update(version), lambda path, error: ready(version, path, error))
    def ready(version, path, error):
        if error:
            say("Not updated.")
            return messagebox.showerror("DeskPets", f"DeskPets was not updated.\n\n{error}", parent=w)
        install_update(version, path)
        root.destroy()
    say("Checking...", True)
    in_background(w, newest, checked)


def open_releases():
    import webbrowser
    webbrowser.open(RELEASES + "/latest")


def after_update(root, pets, version):
    """The first start after an update: say how it went."""
    if not is_newer(version):
        pet = next((p for p in pets if not p.hidden), None)
        return pet and pet.say(f"Updated to version {VERSION}.")
    from tkinter import messagebox
    if messagebox.askyesno("DeskPets", f"DeskPets {version} could not be installed, so you still have {VERSION}. Your pets are safe.\n\nOpen the download page to install it yourself?", icon="warning"):
        open_releases()


def ask_uninstall(root, w):
    from tkinter import messagebox
    folder, files = program_files()
    text = (f"Remove DeskPets from {PLACE}?\n\nThis deletes your settings, every pet you drew, the shortcuts and the connections to AI assistants. "
            + (f"The program in {folder} is deleted too." if files else f"The program folder {folder} stays, because it is a Git code project.")
            + (" You'll be asked for your password." if PACKAGED else "")
            + "\n\nThis can't be undone. Pets you exported are kept, so export any you want to save first.")
    if messagebox.askyesno("Uninstall DeskPets", text, parent=w, icon="warning", default="no"):
        left = uninstall()
        if left:
            messagebox.showwarning("Uninstall DeskPets", "These could not be removed:\n" + "\n".join(left), parent=w)
        root.destroy()


def open_settings(root, pets):
    from tkinter import messagebox
    w = window(root, "Settings", pets)
    if not w:
        return
    def check(text, value, command):
        v = tk.BooleanVar(w, value)
        tk.Checkbutton(w, text=text, variable=v, font=FONT, command=lambda: command(v)).pack(anchor="w", pady=2)
    def option(key):
        def set_(v):
            options[key] = v.get()
            save_settings()
        return set_
    def startup(v):
        try:
            if v.get():
                shutil.copy2(SHORTCUT, STARTUP) if os.path.exists(SHORTCUT) else make_shortcut(STARTUP)
            elif os.path.exists(STARTUP):
                os.remove(STARTUP)
        except (OSError, subprocess.SubprocessError) as e:
            v.set(os.path.exists(STARTUP))
            messagebox.showerror("DeskPets", f"The startup setting was not changed.\n{e}", parent=w)
    check("Start with Windows" if WIN else "Start when I log in", os.path.exists(STARTUP), startup)
    check("Squeak when moved", options["Squeak"], option("Squeak"))
    check("Walk around", options["Walk"], option("Walk"))
    row = tk.Frame(w); row.pack(anchor="w", pady=(8, 2))
    tk.Label(row, text="Minutes to wait for an answer:", font=FONT).pack(side="left")
    wait = tk.IntVar(w, options["WaitMinutes"])
    for m in (1, 2, 3):  # the hook in Claude Code's settings stops at 200 seconds
        tk.Radiobutton(row, text=str(m), value=m, variable=wait, font=FONT, command=lambda: option("WaitMinutes")(wait)).pack(side="left")
    tk.Button(w, text="Connect an AI assistant", command=lambda: open_connect(root, pets), font=FONT, padx=8).pack(anchor="w", pady=(10, 0))
    row = tk.Frame(w); row.pack(anchor="w", pady=(10, 0))
    update = tk.Button(row, text="Check for updates", font=FONT, padx=8, command=lambda: check_updates(root, w, update, note))
    update.pack(side="left")
    note = tk.Label(row, text=f"Version {VERSION}", font=(FACE, 8)); note.pack(side="left", padx=(8, 0))
    row = tk.Frame(w); row.pack(fill="x", pady=(14, 0))
    tk.Button(row, text="Uninstall DeskPets", command=lambda: ask_uninstall(root, w), font=(FACE, 8)).pack(side="left")
    tk.Button(row, text="Done", command=w.destroy, padx=14).pack(side="right")
    theme()
    w.focus_force()


def open_pets(root, pets):
    w = window(root, "My pets", pets)
    if w:
        show_pets(w)
        w.focus_force()


def page(w):
    """Empty the window for the next page."""
    for c in w.winfo_children():
        c.destroy()
    f = tk.Frame(w)
    f.pack()
    return f


def show_pets(w):
    """The list of pets: names, personalities, phrases, edit and delete."""
    from tkinter import filedialog, messagebox, ttk
    pets, f = w.pets, page(w)
    w.names, w.editor = {}, None
    def choose(pet, box):
        pet.who["personality"] = box.get()
        pet.save()
        box.selection_clear()
        pet.chat()
    def delete(pet):
        if messagebox.askyesno("DeskPets", f"Are you sure you want to delete {pet.name}?\nThis can't be undone. To keep a copy, export {pet.name} first.", parent=w, icon="warning", default="no"):
            pet.remove()
            show_pets(w)
    kinds = [("DeskPets design", "*.deskpet")]
    def export(pet):
        path = filedialog.asksaveasfilename(parent=w, title=f"Export {pet.name}", filetypes=kinds, defaultextension=".deskpet",
                                            initialfile=re.sub(r'[<>:"/\\|?*]', "", pet.name).strip(" .") or "My pet")
        if path:
            try:
                export_pet(pet.design(), path)
            except OSError as e:
                messagebox.showerror("DeskPets", f"The design was not saved.\n{e}", parent=w)
    def import_():
        path = filedialog.askopenfilename(parent=w, title="Import a pet", filetypes=[("Pets and pictures", "*.deskpet " + PICTURES), *kinds, ("Pictures", PICTURES)])
        if not path:
            return
        try:
            slot = import_pet(path) if path.lower().endswith(".deskpet") else import_picture(path)
        except (OSError, ValueError) as e:
            messagebox.showerror("DeskPets", str(e), parent=w)
            return
        slots.append(slot)
        add_drawn(pets[0].root, pets, slot).show()
        show_pets(w)
    for col, text in ((1, "Name"), (2, "Personality")):
        tk.Label(f, text=text, font=BOLD).grid(row=0, column=col, sticky="w", padx=4)
    for i, pet in enumerate(pets):
        row = 2 * i + 1
        pic = tk.Label(f, image=pet.img["open"], bg=CREAM, padx=2, pady=2)
        pic.keep = True
        pic.grid(row=row, column=0, rowspan=2, padx=(0, 10), pady=4)
        name = w.names[pet.key] = tk.StringVar(w, pet.name)
        name.trace_add("write", lambda *_, p=pet, v=name: p.rename(v.get()))
        tk.Entry(f, textvariable=name, width=18, font=FONT).grid(row=row, column=1, padx=4, sticky="s", pady=2)
        box = ttk.Combobox(f, values=list(PERSONALITIES), state="readonly", width=12, font=FONT)
        box.set(pet.who["personality"])
        box.grid(row=row, column=2, padx=4, sticky="s", pady=2)
        box.bind("<<ComboboxSelected>>", lambda e, p=pet, b=box: choose(p, b))
        tk.Button(f, text="Edit phrases", font=(FACE, 8), command=lambda p=pet: open_phrases(w, p)).grid(row=row + 1, column=2, padx=4, sticky="nw")
        for col, text, command, on in ((3, "Say something", pet.chat, not pet.hidden), (4, "Edit", lambda p=pet: Editor(w, p), True),
                                       (6, "\u2715", lambda p=pet: delete(p), len(pets) > 1)):
            tk.Button(f, text=text, command=command, font=FONT, padx=6, state="normal" if on else "disabled").grid(row=row, column=col, padx=(6, 0), sticky="s", pady=2)

        tk.Button(f, text="Export", command=lambda p=pet: export(p), font=FONT, padx=6, state="normal" if pet.has_art else "disabled").grid(row=row, column=5, padx=(6, 0), sticky="s", pady=2)

    bottom = tk.Frame(f)
    bottom.grid(row=99, column=0, columnspan=7, sticky="ew", pady=(10, 0))
    room = "normal" if len(pets) < MAX_PETS else "disabled"
    def create():
        used = {p.name for p in pets}
        slots.append(new_slot(next(n for n in (f"My pet {i}" for i in range(1, 99)) if n not in used)))
        Editor(w, add_drawn(pets[0].root, pets, slots[-1]), new=True)
    tk.Button(bottom, text="Create a new pet", command=create, font=BOLD, padx=8, state=room).pack(side="left")
    tk.Button(bottom, text="Import a pet", command=import_, font=FONT, padx=6, state=room).pack(side="left", padx=(6, 0))
    tk.Label(bottom, text=f"{len(pets)} of {MAX_PETS} pets", font=FONT).pack(side="left", padx=8)

    last = tk.Frame(f)
    last.grid(row=100, column=0, columnspan=7, sticky="ew", pady=(10, 0))
    tk.Button(last, text="Done", command=w.destroy, padx=14).pack(side="right")
    theme()


def part_colors(parent, current, defaults, changed, picker, prefix=""):
    """A row of named colour swatches that edit `current` through the page's picker, with a reset button."""
    swatches = {}
    def apply():
        for part, s in swatches.items():
            s.config(bg=current[part], activebackground=current[part])
        changed()
        theme()
    def aim(part):
        def pick(c, done):
            current[part] = c
            swatches[part].config(bg=c, activebackground=c)
            if done:
                apply()
        picker.aim(prefix + part, current[part], pick)
    def reset():
        current.update(defaults)
        apply()
        aim(next(iter(current)))
    for part, c in current.items():
        tk.Label(parent, text=part, font=FONT).pack(side="left", padx=(8, 3))
        swatches[part] = swatch(parent, c, lambda p=part: aim(p), 3)
        swatches[part].pack(side="left")
    tk.Button(parent, text="Reset", command=reset, font=(FACE, 8)).pack(side="left", padx=(8, 0))
    return aim


def open_phrases(parent, pet):
    """Edit what one pet says with its current personality, one phrase per line."""
    kind = pet.who["personality"]
    if "Phrases" in open_windows and open_windows["Phrases"].winfo_exists():
        open_windows["Phrases"].destroy()
    w = window(parent, "Phrases", parent.pets)
    tk.Label(w, text=f"What {pet.name} says when {kind.lower()}, one phrase per line:", font=FONT).pack(anchor="w")
    w.text = text = tk.Text(w, width=56, height=15, font=FONT, wrap="word", undo=True, padx=6, pady=4)
    text.pack(pady=6)
    def fill(lines): text.delete("1.0", "end"); text.insert("1.0", "\n".join(lines))
    fill(pet.phrases())
    def save():
        lines = clean_lines(text.get("1.0", "end").splitlines())
        if lines and lines != PERSONALITIES[kind]:
            pet.who["phrases"][kind] = lines
        else:  # empty or unchanged: use the originals
            pet.who["phrases"].pop(kind, None)
        pet.save()
        w.destroy()
    tk.Button(w, text="Save", command=save, font=BOLD, padx=14).pack(side="right")
    tk.Button(w, text="Cancel", command=w.destroy, font=FONT, padx=8).pack(side="right", padx=6)
    tk.Button(w, text="Original phrases", command=lambda: fill(PERSONALITIES[kind]), font=FONT, padx=8).pack(side="left")
    theme()
    text.focus_force()


class Editor:
    """Edit one pet. Every stroke saves itself. Built-in pets also have their named colours and a way back to the original."""
    def __init__(self, w, pet, new=False, welcome=False):
        from tkinter import ttk
        self.w, self.pet, self.color, self.last = w, pet, "#262230", None
        self.new, self.moving = new, None
        self.mine = isinstance(pet, Custom)
        self.steps, self.vanished = [], False
        f = page(w)
        self.look = self.art()
        f.bind("<Destroy>", lambda e: self.leave() if e.widget is f else None)
        w.editor = self
        self.cell = max(10, round(12 * f.winfo_fpixels("1i") / 96))
        if welcome:
            tk.Label(f, text="Welcome! Design your first pet", font=(FACE, 15, "bold")).pack(anchor="w")
            tk.Label(f, text=f"This is {pet.name}, ready to change. Recolor {pet.name}, draw on top, or press Clear and start your own.\n"
                     f"Press Save when you're happy. You can come back any time: right-click your pet and choose My pets.", font=FONT, justify="left").pack(anchor="w", pady=(2, 10))
        top = tk.Frame(f); top.pack(fill="x")
        tk.Button(top, text="Save", command=self.save, font=BOLD, padx=10).pack(side="left")
        tk.Label(top, text=pet.name, font=(FACE, 12, "bold")).pack(side="left", padx=10)
        self.shown = tk.BooleanVar(f, not pet.hidden)
        self.show_box = tk.Checkbutton(top, text="Show on desktop", variable=self.shown, font=FONT, command=self.toggle)
        self.show_box.pack(side="right")

        views = tk.Frame(f); views.pack(pady=8)
        self.canvas, self.items = {}, {}
        for col, (view, title) in enumerate((("front", "Front"), ("side", "Side, facing right"))):
            tk.Label(views, text=title, font=FONT).grid(row=0, column=col, sticky="w", padx=4)
            s = self.cell
            c = self.canvas[view] = tk.Canvas(views, width=N * s, height=N * s, highlightthickness=0, cursor="arrow")
            c.grid(row=1, column=col, padx=4)
            self.items[view] = [[c.create_rectangle(x * s, y * s, x * s + s, y * s + s, outline="#d4d4d4") for x in range(N)] for y in range(N)]
            c.create_rectangle(0, 0, 0, 0, outline="#e0208c", width=2, tags="hover", state="hidden")  # the square the pointer's tip is on
            c.bind("<Button-1>", lambda e, v=view: self.press(v, e.x, e.y))
            c.bind("<B1-Motion>", lambda e, v=view: (self.hover(v, e.x, e.y), self.drag(v, e.x, e.y)))
            c.bind("<Motion>", lambda e, v=view: self.hover(v, e.x, e.y))
            c.bind("<Leave>", lambda e, c=c: c.itemconfig("hover", state="hidden"))
            c.bind("<ButtonRelease-1>", lambda e: self.commit())

        self.picker = Picker(views)
        self.picker.frame.grid(row=0, column=2, rowspan=2, sticky="n", padx=(10, 0))

        self.icons = {t: icon(f, t) for t in ICONS}
        tools = tk.Frame(f); tools.pack(fill="x")
        self.tool = tk.StringVar(f, "Draw")
        for t in ("Draw", "Erase", "Fill"):
            tk.Radiobutton(tools, text=t, value=t, variable=self.tool, indicatoron=False, font=FONT, padx=8,
                           image=self.icons.get(t, ""), compound="left", command=self.aim).pack(side="left", padx=(0, 4), fill="y")
        tk.Button(tools, text="Undo", command=self.undo, font=FONT, padx=6, image=self.icons["Undo"], compound="left").pack(side="left", padx=(8, 0), fill="y")
        clear = tk.Button(tools, text="Clear", font=FONT, padx=6)
        twice(clear, lambda: self.replace(blank(), blank()), self.anything)
        clear.pack(side="left", padx=4, fill="y")

        paint = tk.Frame(f); paint.pack(fill="x", pady=(8, 0))
        tk.Label(paint, text="Color:", font=FONT).pack(side="left")
        self.swatch = swatch(paint, self.color, self.aim)
        self.swatch.pack(side="left", padx=(3, 8))
        self.used = tk.Frame(paint); self.used.pack(side="left")  # colours already in the drawing
        tk.Button(paint, text="Change this color everywhere", command=self.recolor, font=(FACE, 8)).pack(side="right")

        fill = tk.Frame(f); fill.pack(fill="x", pady=(8, 0))
        tk.Label(fill, text="Start from an outline:", font=FONT).pack(side="left")
        self.template = ttk.Combobox(fill, values=list(TEMPLATES), state="readonly", width=8, font=FONT)
        self.template.set("Cat")
        self.template.pack(side="left", padx=6)
        use = tk.Button(fill, text="Use outline", font=FONT, padx=6)
        twice(use, self.outline, self.anything)
        use.pack(side="left")
        self.aim()
        if not self.mine:
            back = tk.Button(fill, text=f"Original {pet.key}", font=FONT, padx=6)
            twice(back, lambda: self.replace(pet.original("open"), pet.original("right0")), lambda: bool(pet.who["edits"]))
            back.pack(side="left", padx=(6, 0))
            row = tk.Frame(f); row.pack(fill="x", pady=(8, 0))
            def recolored():
                self.steps.clear()  # they hold the old colours
                save_settings(); pet.paint(); self.look = self.art(); self.refresh()
            part_colors(row, colors[pet.key], DEFAULTS[pet.key], recolored, self.picker)
        row = tk.Frame(f); row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="Speech bubble:", font=FONT).pack(side="left")
        bubble = bubble_colors(pet.who)
        def changed():
            pet.who["bubble"] = dict(bubble)
            pet.save()
            pet.say("How does this look?")
        part_colors(row, bubble, DEFAULTS["Bubble"], changed, self.picker, "Speech bubble: ")
        row = tk.Frame(f); row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="Squeak:", font=FONT).pack(side="left")
        pitch = tk.StringVar(f, pet.who["squeak"])
        def retune():
            pet.who["squeak"] = pitch.get()
            pet.save()
            pet.tune()
            squeak(pet.squeak)
        for t in PITCH:
            tk.Radiobutton(row, text=t, value=t, variable=pitch, font=FONT, command=retune).pack(side="left")
        tk.Button(row, text="Save", command=self.save, font=BOLD, padx=14).pack(side="right")
        self.refresh()

    def save(self):
        """Every change is saved as it happens; this makes sure, says so if it failed, and goes back to the list."""
        from tkinter import messagebox
        try:
            self.pet.save()
        except OSError as e:
            messagebox.showerror("DeskPets", f"Your pet could not be saved, so this page stays open.\n{e}", parent=self.w)
            return
        if self.new and self.pet.hidden and self.pet.has_art:
            self.pet.show()
        show_pets(self.w)

    def art(self): return {v: [r[:] for r in self.pet.slot[v]] for v in ("front", "side")}

    def leave(self):
        """Leaving with the front cleared: the pet gets its last look back. Deleting is what the X in My pets is for."""
        if not self.pet.has_art and drawn(self.look["front"]) and any(p is self.pet for p in self.pet.all):
            self.pet.slot.update(self.look)
            self.pet.save_drawing()
            try:
                self.pet.paint()
                if self.vanished:
                    self.pet.show()
            except tk.TclError:
                pass  # DeskPets itself is closing

    def anything(self): return any(drawn(self.pet.slot[v]) for v in ("front", "side"))

    def grid(self, view): return self.pet.slot[view]

    def refresh(self):
        for view, items in self.items.items():
            for y, row in enumerate(self.grid(view)):
                for x, c in enumerate(row):
                    self.show_cell(view, x, y, c)
        self.after_change()

    def show_cell(self, view, x, y, c):
        self.canvas[view].itemconfig(self.items[view][y][x], fill=c if c != "." else ("#ffffff", "#f0f0f0")[(x + y) % 2])

    def after_change(self):
        """Update the Show box and the used colours."""
        self.shown.set(not self.pet.hidden)
        self.show_box.config(state="normal" if self.pet.has_art else "disabled")
        for b in self.used.winfo_children():
            b.destroy()
        cells = [c for v in self.items for row in self.grid(v) for c in row if c != "."]
        for c in sorted(set(cells), key=cells.count, reverse=True)[:10]:
            swatch(self.used, c, lambda c=c: self.use(c), 2).pack(side="left", padx=1)
        theme()

    def toggle(self):
        self.new = False  # they decided for themselves
        self.pet.show() if self.shown.get() else self.pet.hide()
        self.after_change()  # the last visible pet comes straight back

    def use(self, c):
        self.color = c
        self.swatch.config(bg=c, activebackground=c)
        if self.tool.get() == "Erase":
            self.tool.set("Draw")
        self.aim()

    def aim(self):
        """Point the picker at the drawing colour."""
        def pick(c, done):
            self.color = c
            self.swatch.config(bg=c, activebackground=c)
            if self.tool.get() == "Erase":
                self.tool.set("Draw")
        self.drawing = pick
        self.picker.aim("Drawing color", self.color, pick)

    def recolor(self):
        """Point the picker at every square of this colour. The squares are noted first, so passing over another colour can't merge the two."""
        cells = [(v, x, y) for v in self.items for y, row in enumerate(self.grid(v)) for x, c in enumerate(row) if c == self.color]
        if not cells:
            return
        self.moving = False
        def pick(c, done):
            if not self.moving:
                self.remember()
                self.moving = True
            for v, x, y in cells:
                self.pet.slot[v][y][x] = c
                self.show_cell(v, x, y, c)
            self.color = c
            self.swatch.config(bg=c, activebackground=c)
            if done:
                self.moving = False
                self.commit()
        self.picker.aim("Pick the new color for every matching square", self.color, pick)

    def remember(self):
        self.steps.append(self.art())
        del self.steps[:-50]

    def undo(self):
        if self.steps:
            self.pet.slot.update(self.steps.pop())
            self.commit(); self.refresh(); self.aim()

    def replace(self, front, side):
        self.remember()
        self.pet.slot.update(front=front, side=side)
        self.commit(); self.refresh()

    def outline(self):
        t = template(self.template.get(), outline=True)
        self.replace(t["front"], t["side"])

    def put(self, view, x, y):
        if 0 <= x < N and 0 <= y < N:
            c = self.pet.slot[view][y][x] = "." if self.tool.get() == "Erase" else self.color
            self.show_cell(view, x, y, c)

    def hover(self, view, px, py):
        c, s, x, y = self.canvas[view], self.cell, px // self.cell, py // self.cell
        inside = 0 <= x < N and 0 <= y < N
        c.itemconfig("hover", state="normal" if inside else "hidden")
        c.coords("hover", x * s + 1, y * s + 1, x * s + s - 1, y * s + s - 1)

    def press(self, view, px, py):
        x, y = px // self.cell, py // self.cell
        if not (0 <= x < N and 0 <= y < N):
            return
        if self.picker.pick is not self.drawing:  # it was colouring something else
            self.aim()
        self.remember()
        if self.tool.get() == "Fill":
            grid, todo = self.pet.slot[view], [(x, y)]
            old = grid[y][x]
            while todo and old != self.color:
                x, y = todo.pop()
                if 0 <= x < N and 0 <= y < N and grid[y][x] == old:
                    self.put(view, x, y)
                    todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        else:
            self.put(view, x, y)
            self.last = (x, y)

    def drag(self, view, px, py):
        if not self.last:
            return
        (x0, y0), x1, y1 = self.last, px // self.cell, py // self.cell
        n = max(abs(x1 - x0), abs(y1 - y0))
        for i in range(1, n + 1):  # fill the gaps a fast mouse leaves
            self.put(view, round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n))
        self.last = (x1, y1)

    def commit(self):
        self.last = None
        if any(p.has_art for p in self.pet.all):
            self.pet.save_drawing()
            self.pet.paint()
            if self.pet.has_art:
                self.look = self.art()
                if self.vanished:
                    self.vanished = False
                    self.pet.show()
            elif not self.pet.hidden:
                self.vanished = True
                self.pet.hide()  # nothing left to show
        # else: the only pet was cleared. Its last look stays on the desktop and in the file until something new is drawn.
        self.after_change()


def name_for_reader(e):
    """Tk tells screen readers nothing, but Windows reads a control's window text, so copy the label there.
    ponytail: text changed while showing is copied when the control is next focused or hovered."""
    try:
        text = getattr(e.widget, "spoken", None) or e.widget.cget("text")
        ctypes.windll.user32.SetWindowTextW(wintypes.HWND(e.widget.winfo_id()), str(text).replace("\n", ". "))
    except (tk.TclError, AttributeError):
        pass  # a frame or canvas: nothing to say


LOCK = os.path.join(DATA, "lock")


def only_copy():
    """False when the pets are already running. Keep what it returns: letting go of it gives up the place."""
    if WIN:
        ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\DeskPets")
        return ctypes.windll.kernel32.GetLastError() != 183  # 183: already running
    os.makedirs(DATA, mode=0o700, exist_ok=True)
    f = open(LOCK, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        return False


def mac_button():
    """Macs draw their own buttons and ignore the colours, so make one from a label."""
    class Button(tk.Label):
        def __init__(self, master=None, command=None, **k):
            self.command = command
            super().__init__(master, **{"relief": "raised", "bd": 2, "padx": 4, "pady": 3, "takefocus": 1, "highlightthickness": 0, **k})
            self.bind("<FocusIn>", lambda e: tk.Label.configure(self, highlightthickness=2))  # a ring drawn from the start leaves lines across the text
            self.bind("<FocusOut>", lambda e: tk.Label.configure(self, highlightthickness=0))
            self.bind("<Button-1>", lambda e: self["state"] != "disabled" and tk.Label.configure(self, state="active"))
            self.bind("<ButtonRelease-1>", self.let_go)
            for key in ("<space>", "<Return>"):
                self.bind(key, lambda e: self.invoke())
        def let_go(self, e):
            if self["state"] == "active":
                tk.Label.configure(self, state="normal")
                if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
                    self.invoke()
        def invoke(self):
            if self["state"] != "disabled" and self.command:
                return self.command()
        def configure(self, cnf=None, **k):
            if "command" in k:
                self.command = k.pop("command")
                if not k:
                    return
            return super().configure(cnf, **k)
        config = configure
        def winfo_class(self): return "Button"
    return Button


def start():
    """Build the pets; returns (root, list of pets)."""
    global tk
    import tkinter as tk
    if WIN:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk(className="DeskPets")
    root.withdraw()
    if MAC:
        tk.Button = mac_button()
        root.tk.call("tk", "scaling", 96 / 72)  # text as big as on Windows
    elif LINUX:
        dpi = x11().x.XGetDefault(x11().d, b"Xft", b"dpi")  # the desktop's own text size, which Tk doesn't read
        root.tk.call("tk", "scaling", max(96, min(384, float(dpi or 96))) / 72)
        braid = template("Cat")["front"]
        root.iconphoto(True, picture(root, braid, {c: c for row in braid for c in row}, 3))  # what the panel shows for our windows
    for event in ("<Map>", "<FocusIn>", "<Enter>") if WIN else ():
        root.bind_all(event, name_for_reader, add="+")
    for folder in (HERE, DATA)[:1 if WIN else 2]:
        os.makedirs(folder, mode=0o700, exist_ok=True)
    fresh = not any(os.path.exists(p) for p in (SETTINGS, MY_PETS, SECRET))  # the very first start
    load_settings()
    load_slots()
    everyone = []
    if fresh:
        for who in people.values():
            who.update(removed=True, given=False)
        save_settings()
        add_braid(root, everyone)
    for key in BUILT_IN:
        if not people[key]["removed"]:
            add_built_in(root, everyone, key)
    if not fresh:
        for slot in slots[:MAX_PETS - len(everyone)]:
            add_drawn(root, everyone, slot)
    ensure_someone(root, everyone)
    inbox = queue.Queue()
    threading.Thread(target=serve, args=(inbox, make_secret()), daemon=True).start()
    def pump():
        while not inbox.empty():
            what, ask = inbox.get()
            if what == "add":
                asker = "Fern" if ask["stop"] else "Clamp"
                next((p for p in everyone if p.key == asker), everyone[0]).add(ask)
            else:  # it may have moved to another pet
                for pet in everyone:
                    pet.drop(ask)
        root.after(100, pump)
    pump()
    if fresh:
        open_pets(root, everyone)
        Editor(open_windows["My pets"], everyone[0], welcome=True)
    return root, everyone


if __name__ == "__main__":
    if "--ask" in sys.argv:
        sys.exit(ask(sys.argv[1:]))
    elif "--remove-data" in sys.argv:  # run by the Windows uninstaller
        sys.exit(1 if remove_data() else 0)
    elif "--newest" in sys.argv:
        print(newest())
    elif "--hook" in sys.argv:
        try:
            out = hook(json.loads(sys.stdin.buffer.read()))
            if out:
                sys.stdout.buffer.write(json.dumps(out).encode())
        except Exception:
            pass  # no output means Claude Code asks its question the normal way
    else:
        place = only_copy()
        if place and MAC and FROZEN and re.match(r"/Volumes/|.*/AppTranslocation/", sys.executable):  # it would vanish, and take the assistants' connections with it
            subprocess.run(["osascript", "-e", 'display alert "Move DeskPets to Applications first" message "Drag DeskPets into your Applications folder, then open it from there."'], **QUIET)
        elif place:
            root, everyone = start()
            if len(sys.argv) == 3 and sys.argv[1] == "--updated" and re.fullmatch(r"\d+(\.\d+)+", sys.argv[2]):
                root.after(1500, after_update, root, everyone, sys.argv[2])
            root.mainloop()
