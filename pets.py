"""DeskPets: two desktop pets that relay Claude Code questions.
  pythonw pets.py         run the pets
  python  pets.py --hook  called by Claude Code: event JSON on stdin, answer JSON on stdout
"""
import ctypes, getpass, json, math, os, queue, random, re, shutil, struct, sys, tempfile, threading, time, wave, winsound
from ctypes import wintypes
from multiprocessing.connection import Client, Listener

PIPE = r"\\.\pipe\DeskPets-" + getpass.getuser()
KEY = "#ff00ff"  # transparent colour


# ---- hook side ----
def find_question(msg):
    # ponytail: only a message whose last line ends in "?" counts; mid-message questions are missed.
    msg = msg.replace("\r", "").replace("**", "").replace("`", "").strip()
    if not msg.rstrip('*_)" ').endswith("?"):
        return None
    para = msg.split("\n\n")[-1].strip()
    return para if len(para) <= 600 else "..." + para[-600:]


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
    load_settings()
    with Client(PIPE, "AF_PIPE") as c:  # raises when the pets are not running
        c.send_bytes(json.dumps({"input": data, "stop": stop, "from": os.path.basename(ev.get("cwd", "").rstrip("\\/"))}).encode())
        if not c.poll(options["WaitMinutes"] * 60):  # then Claude asks in the app
            return None
        answers = json.loads(c.recv_bytes())
    if not answers:
        return None
    if stop:
        return {"decision": "block", "reason": "The user answered your question through their desktop pet.\n"
                f"Question: {q}\nTheir answer: {answers[q]}"}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "updatedInput": {**data, "answers": answers}}}


# ---- pet side ----
def serve(inbox):
    def talk(conn):
        ask = None
        try:
            with conn:
                ask = json.loads(conn.recv_bytes())
                ask.update(answers={}, done=threading.Event(), result=None)
                inbox.put(("add", ask))
                while not ask["done"].wait(0.3):
                    if conn.poll():  # the hook never speaks twice, so this means it left
                        inbox.put(("drop", ask))
                        return
                conn.send_bytes(json.dumps(ask["result"]).encode())
                conn.poll(2)  # let the hook read before closing
        except (OSError, EOFError, ValueError):
            if ask:  # Windows reports a departed hook as a broken pipe
                inbox.put(("drop", ask))
    with Listener(PIPE, "AF_PIPE") as srv:
        while True:
            try:
                conn = srv.accept()
            except OSError:
                continue
            threading.Thread(target=talk, args=(conn,), daemon=True).start()


class _Monitor(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("full", ctypes.c_long * 4), ("work", ctypes.c_long * 4), ("flags", ctypes.c_ulong)]


def work_area(x, y):
    """left, top, right, bottom of the screen nearest to (x, y), minus the taskbar."""
    u = ctypes.windll.user32
    u.MonitorFromPoint.argtypes, u.MonitorFromPoint.restype = [wintypes.POINT, ctypes.c_ulong], ctypes.c_void_p
    u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    m = _Monitor(size=ctypes.sizeof(_Monitor))
    u.GetMonitorInfoW(u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2), ctypes.byref(m))
    return tuple(m.work)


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
        "Today has excellent wiggle potential.", "I did a spin while you were away!",
        "You've got this, and I've got snacks!", "Look at you go!", "Everything is better with company!",
        "I named that icon Gerald!", "Hooray for whatever you just did!", "My feet are happy today!",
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
        "They will write ballads about this Tuesday!", "I faint! I recover! I bow!",
        "The spotlight, please. A little to the left."],
    "Sleepy": [
        "Mmf... hello.", "I was resting my eyes. All of them.", "Is it bedtime yet?", "Yaaawn. Sorry. Hi.",
        "I dreamed I was a very soft folder.", "Five more minutes...", "This taskbar is surprisingly cozy.",
        "I'll walk over there after my nap.", "Zzz... oh! I'm awake.", "Blankets are a wonderful invention.",
        "You look like you could use a nap too.", "I counted sheep. They counted me back.",
        "Shhh. The icons are sleeping.", "Wake me for snacks."],
}


# Names and personalities of the two built-in pets; drawn pets keep theirs in their slot.
people = {"Clamp": {"name": "Clamp", "personality": "Productive"}, "Fern": {"name": "Fern", "personality": "Shy"}}


# ---- settings ----
SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")
DEFAULTS = {
    "Clamp": {"Body": "#22a09c", "Tie": "#f48c36", "Wires": "#96a0b0"},
    "Fern": {"Fur": "#a86038", "Tummy and spots": "#fae8cc", "Wings": "#8cb868", "Wing spots": "#f8d460"},
    "Bubble": {"Background": "#fff2a8", "Flower": "#f58ab8"},
}
colors = {k: dict(v) for k, v in DEFAULTS.items()}
options = {"Squeak": True, "Walk": True, "WaitMinutes": 3}


def read_person(who, saved):
    if isinstance(saved.get("name"), str) and saved["name"].strip():
        who["name"] = saved["name"].strip()[:20]
    if saved.get("personality") in PERSONALITIES:
        who["personality"] = saved["personality"]


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        for k in ("Squeak", "Walk"):
            options[k] = saved.get(k) is not False
        for key, who in people.items():
            read_person(who, saved.get("Pets", {}).get(key, {}))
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
def text_on(c): return "black" if sum(w * v for w, v in zip((0.3, 0.59, 0.11), rgb(c))) > 130 else "white"


def palette(name):
    """Sprite letters to colours, with this pet's chosen colours applied."""
    c, p = colors[name], dict(COLORS)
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
    return img.zoom(zoom)


# ---- pets the user draws ----
MY_PETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "my_pets.json")
N = 20  # sprites are N x N; a drawing is N rows of N cells, each "." or "#rrggbb"


def blank(): return [["."] * N for _ in range(N)]
def drawn(grid): return any(c != "." for row in grid for c in row)


slots = [{"name": f"My pet {i}", "personality": "Cheerful", "shown": False, "front": blank(), "side": blank()} for i in (1, 2, 3)]


def load_slots():
    try:
        with open(MY_PETS, encoding="utf-8") as f:
            saved = json.load(f)
        for slot, s in zip(slots, saved):
            for view in ("front", "side"):
                g = s[view]
                if len(g) != N or any(len(r) != N or not all(c == "." or re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in r) for r in g):
                    raise ValueError("bad drawing")
            read_person(slot, s)
            slot.update(shown=s["shown"] is True, front=[list(r) for r in s["front"]], side=[list(r) for r in s["side"]])
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError):
        try:  # keep the unreadable file, so a later save can't wipe the drawings in it
            os.replace(MY_PETS, MY_PETS + ".unreadable")
        except OSError:
            pass


def save_slots():
    with open(MY_PETS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(slots, f)
    os.replace(MY_PETS + ".tmp", MY_PETS)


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
    path = os.path.join(tempfile.gettempdir(), f"deskpets-{name}.wav")
    with wave.open(path, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
        f.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return path


def squeak(path):
    if options["Squeak"]:
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except RuntimeError:
            pass  # no sound device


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


class Pet:
    hop = False  # bounce while walking, for pets with a single side view

    def __init__(self, root, key, who, art, blink, blink_row, walk, start, pitch):
        self.root, self.key, self.who, self.last_line = root, key, who, None  # key never changes; who holds name and personality
        self.px = max(3, round(4 * root.winfo_fpixels("1i") / 96))
        self.size = 20 * self.px
        if art:
            self.art = {"open": art, "shut": art[:blink_row] + blink + art[blink_row + 2:]}
        for i, rows in enumerate(walk):
            self.art["right%d" % i], self.art["left%d" % i] = rows, [r[::-1] for r in rows]
        self.win = w = tk.Toplevel(root, bg=KEY)
        w.title(self.name); w.overrideredirect(True); w.attributes("-topmost", True, "-transparentcolor", KEY)
        self.pic = tk.Label(w, bg=KEY, bd=0)
        self.pic.pack()
        self.paint()
        self.squeak = make_squeak(key, pitch)
        l, t, r, b = work_area(0, 0)
        self.x, self.y, self.vy = l + int((r - l) * start), b - self.size, 0
        self.target, self.pause, self.tick = self.x, 60, 0
        self.queue, self.shown, self.bubble, self.bubble_ticks = [], None, None, 0
        self.grab, self.moved, self.hidden, self.all = None, False, False, [self]
        self.menu = tk.Menu(w, tearoff=0)
        self.pic.bind("<Button-3>", self.popup)
        self.pic.bind("<Button-1>", self.press)
        self.pic.bind("<B1-Motion>", self.drag)
        self.pic.bind("<ButtonRelease-1>", self.release)
        self.step()

    def paint(self):
        pal = palette(self.key)
        self.img = {k: picture(self.root, rows, pal, self.px) for k, rows in self.art.items()}
        self.pic.config(image=self.img["open"])

    @property
    def name(self): return self.who["name"]

    def rename(self, text):
        self.who["name"] = text.strip()[:20] or (f"My pet {slots.index(self.who) + 1}" if isinstance(self, Custom) else self.key)
        self.save()

    def save(self): save_settings()

    def chat(self):
        """Say a line that fits the personality, never the same one twice in a row."""
        self.last_line = random.choice([l for l in PERSONALITIES[self.who["personality"]] if l != self.last_line])
        self.say(self.last_line)

    def popup(self, e):
        m, out = self.menu, [p for p in self.all if not p.hidden]
        m.delete(0, "end")
        m.add_command(label="Give a snack", command=lambda: self.say(random.choice(["Crunchy. Thank you.", "For me? Best day."])))
        m.add_command(label="Settings", command=lambda: open_settings(self.root, self.all))
        m.add_command(label="Appearance", command=lambda: open_appearance(self.root, self.all))
        m.add_separator()
        for p in self.all:
            if p.hidden and (not isinstance(p, Custom) or drawn(p.slot["front"])):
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
        if all(p.hidden for p in self.all):  # someone has to stay to ask questions
            self.all[0].show()
        for ask in waiting:
            self.add(ask)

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
    def release(self, e):
        self.grab = None
        if not self.moved:
            self.chat()

    def area(self): return work_area(self.x + self.size // 2, self.y + self.size // 2)

    def step(self):
        if self.hidden:
            self.win.after(300, self.step)
            return
        self.tick += 1
        l, t, r, b = self.area()
        floor, bob, falling = b - self.size, False, False
        look = "shut" if self.tick % 80 < 3 else "open"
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
            elif self.pause > 0 or not options["Walk"]:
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
        self.pic.config(image=self.img[look])
        self.win.geometry(f"+{self.x}+{self.y - (self.px if bob else 0)}")
        if self.bubble and not self.shown:
            self.bubble_ticks -= 1
            if self.bubble_ticks <= 0:
                self.close()
        if self.bubble:
            self.bubble.place(self)
        self.win.after(20 if falling or self.grab else 50, self.step)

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

    def finish(self, ask, result):
        ask["result"] = result
        ask["done"].set()
        self.queue.remove(ask)
        self.close()
        if self.queue:
            self.next()
        else:
            self.say("Got it. Passing that along." if result else "Okay, it's waiting in the app.")


class Custom(Pet):
    """A pet the user drew: one front view, and one side view that flips to face where it walks."""
    hop = True

    def __init__(self, root, i, start):
        self.slot = slots[i]
        super().__init__(root, f"mine{i}", self.slot, None, None, 0, (), start, 900)
        if not (self.slot["shown"] and drawn(self.slot["front"])):
            self.hidden = True
            self.win.withdraw()

    def save(self): save_slots()

    def paint(self):
        front = self.slot["front"]
        side = self.slot["side"] if drawn(self.slot["side"]) else front
        pal = {c: c for g in (front, side) for row in g for c in row}
        make = lambda rows: picture(self.root, rows, pal, self.px)
        front, right, left = make(front), make(side), make([r[::-1] for r in side])
        self.img = {"open": front, "shut": front, "right0": right, "right1": right, "left0": left, "left1": left}
        self.pic.config(image=front)

    def hide(self):
        self.slot["shown"] = False
        save_slots()
        super().hide()

    def show(self):
        self.slot["shown"] = True
        save_slots()
        super().show()


class Bubble:
    # ponytail: no scrolling; four options with very long descriptions could run past a small screen.
    def __init__(self, pet, who, text, q=None, answer=None, skip=None):
        u = self.u = pet.px / 4
        wrap = int((320 if q else 230) * u)
        bg = self.bg = colors["Bubble"]["Background"]
        fg = text_on(bg)
        self.win = w = tk.Toplevel(pet.root, bg=KEY)
        w.withdraw(); w.overrideredirect(True); w.attributes("-topmost", True, "-transparentcolor", KEY)
        self.canvas = tk.Canvas(w, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        box = tk.Frame(self.canvas, bg=bg)
        def label(t, font, width=wrap):
            tk.Label(box, text=t, font=font, fg=fg, bg=bg, wraplength=width, justify="left").pack(anchor="w", pady=2)
        label(who, ("Segoe UI", 8, "bold"), wrap - int(30 * u))  # leaves room for the flower
        label(text, ("Segoe UI", 10, "bold" if q else "normal"))
        if q:
            checks = []
            for o in q.get("options") or []:
                t = o["label"] + ("\n" + o["description"] if o.get("description") else "")
                style = dict(text=t, font=("Segoe UI", 10), wraplength=wrap - 30, justify="left", anchor="w", relief="solid", bd=1, bg="#fffdf0", fg="black")
                if q.get("multiSelect"):
                    v = tk.BooleanVar(w)
                    checks.append((v, o["label"]))
                    b = tk.Checkbutton(box, variable=v, **style)
                else:
                    b = tk.Button(box, command=lambda l=o["label"]: answer(l), **style)
                b.pack(fill="x", pady=3)
            label("Or type your own answer:", ("Segoe UI", 8))
            entry = tk.Entry(box, font=("Segoe UI", 10), width=36, relief="solid", bd=1)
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
        box.update_idletasks()
        # room around the text: left/right padding, the flower poking out of the top right corner, and the tail
        self.w, self.h = box.winfo_reqwidth() + int(36 * u), box.winfo_reqheight() + int(46 * u)
        self.canvas.config(width=self.w, height=self.h)
        self.canvas.create_window(int(15 * u), int(18 * u), window=box, anchor="nw")
        self.flower = picture(pet.root, FLOWER, palette("Bubble"), max(2, round(3 * u)))
        self.canvas.create_image(self.w, 0, image=self.flower, anchor="ne", tags="flower")
        self.tx = None
        self.place(pet)
        w.deiconify()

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


STARTUP = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeskPets.lnk")
SHORTCUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DeskPets.lnk")
open_windows = {}


def window(root, title):
    """A new window with this title, or None after raising the one already open."""
    w = open_windows.get(title)
    if w and w.winfo_exists():
        w.lift(); w.focus_force()
        return None
    w = open_windows[title] = tk.Toplevel(root, padx=16, pady=12)
    w.title("DeskPets " + title); w.resizable(False, False); w.attributes("-topmost", True)
    return w


def open_settings(root, pets):
    from tkinter import messagebox
    w = window(root, "Settings")
    if not w:
        return
    font = ("Segoe UI", 10)
    def check(text, value, command):
        v = tk.BooleanVar(w, value)
        tk.Checkbutton(w, text=text, variable=v, font=font, command=lambda: command(v)).pack(anchor="w", pady=2)
    def option(key):
        def set_(v):
            options[key] = v.get()
            save_settings()
        return set_
    def startup(v):
        try:
            if v.get():
                shutil.copy2(SHORTCUT, STARTUP)
            elif os.path.exists(STARTUP):
                os.remove(STARTUP)
        except OSError as e:
            v.set(os.path.exists(STARTUP))
            messagebox.showerror("DeskPets", f"Windows would not change the startup shortcut.\n{e}", parent=w)
    check("Start with Windows", os.path.exists(STARTUP), startup)
    check("Squeak when moved", options["Squeak"], option("Squeak"))
    check("Walk around", options["Walk"], option("Walk"))
    row = tk.Frame(w); row.pack(anchor="w", pady=(8, 2))
    tk.Label(row, text="Minutes to wait for an answer:", font=font).pack(side="left")
    wait = tk.IntVar(w, options["WaitMinutes"])
    for m in (1, 2, 3):  # the hook in Claude Code's settings stops at 200 seconds
        tk.Radiobutton(row, text=str(m), value=m, variable=wait, font=font, command=lambda: option("WaitMinutes")(wait)).pack(side="left")
    tk.Button(w, text="Done", command=w.destroy, padx=14).pack(anchor="e", pady=(10, 0))
    w.focus_force()


def open_appearance(root, pets):
    from tkinter import ttk
    w = window(root, "Appearance")
    if not w:
        return
    tabs = ttk.Notebook(w)
    tabs.pack()
    mine, who, colour = tk.Frame(tabs, padx=12, pady=10), tk.Frame(tabs, padx=12, pady=10), tk.Frame(tabs, padx=12, pady=4)
    w.names = [tk.StringVar(w, p.name) for p in pets]  # shared by the tabs, so a rename shows in all of them
    for p, v in zip(pets, w.names):
        v.trace_add("write", lambda *_, p=p, v=v: p.rename(v.get()))
    tabs.add(mine, text="Draw a pet"); tabs.add(who, text="Names and personality"); tabs.add(colour, text="Colors")
    w.editor = Editor(mine, pets[2:], w.names[2:], pets[1].name)
    color_tab(colour, pets, w.names)
    fresh = lambda e: ([c.destroy() for c in who.winfo_children()], people_tab(who, pets, w.names))
    tabs.bind("<<NotebookTabChanged>>", fresh)  # redrawn so new drawings show their picture
    w.tabs = tabs
    people_tab(who, pets, w.names)
    tk.Button(w, text="Done", command=w.destroy, padx=14).pack(anchor="e", pady=(10, 0))
    w.focus_force()


def people_tab(w, pets, names):
    from tkinter import ttk
    font = ("Segoe UI", 10)
    for col, text in enumerate(("Name", "Personality")):
        tk.Label(w, text=text, font=("Segoe UI", 10, "bold")).grid(row=0, column=col + 1, sticky="w", padx=4, pady=(4, 2))
    def choose(pet, box):
        pet.who["personality"] = box.get()
        pet.save()
        box.selection_clear()
        pet.chat()
    for row, (pet, name) in enumerate(zip(pets, names), 1):
        tk.Label(w, image=pet.img["open"]).grid(row=row, column=0, padx=(0, 10), pady=3)
        tk.Entry(w, textvariable=name, width=18, font=font).grid(row=row, column=1, padx=4)
        box = ttk.Combobox(w, values=list(PERSONALITIES), state="readonly", width=12, font=font)
        box.set(pet.who["personality"])
        box.grid(row=row, column=2, padx=4)
        box.bind("<<ComboboxSelected>>", lambda e, p=pet, b=box: choose(p, b))
        tk.Button(w, text="Say something", command=pet.chat, font=font, padx=6, state="disabled" if pet.hidden else "normal").grid(row=row, column=3, padx=(8, 0))


def color_tab(w, pets, names):
    from tkinter import colorchooser
    swatches = {}
    def apply(group):
        for (g, part), s in swatches.items():
            s.config(bg=colors[g][part], activebackground=colors[g][part])
        save_settings()
        for p in pets[:2]:
            if group in (p.key, None):
                p.paint()
        if group in ("Bubble", None):
            next(p for p in pets if not p.hidden).say("How does this look?")
    def pick(group, part):
        c = colorchooser.askcolor(colors[group][part], parent=w, title=f"{group}: {part}")[1]
        if c:
            colors[group][part] = c
            apply(group)
    def reset():
        for g in colors:
            colors[g].update(DEFAULTS[g])
        apply(None)
    row = 0
    for group, parts in colors.items():
        title = {"textvariable": names[list(people).index(group)]} if group in people else {"text": group}
        tk.Label(w, font=("Segoe UI", 11, "bold"), **title).grid(row=row, column=0, sticky="w", pady=(8, 2))
        row += 1
        for part in parts:
            tk.Label(w, text=part, font=("Segoe UI", 10)).grid(row=row, column=0, sticky="w", padx=(10, 40))
            s = swatches[group, part] = tk.Button(w, width=10, relief="solid", bd=1, bg=parts[part], activebackground=parts[part],
                                                  command=lambda g=group, p=part: pick(g, p))
            s.grid(row=row, column=1, pady=3)
            row += 1
    tk.Button(w, text="Reset colors", command=reset, padx=8).grid(row=row, column=0, sticky="w", pady=(14, 0))


class Editor:
    """Small pixel editor: three slots, a front and a side view, three tools. Every stroke saves itself."""
    def __init__(self, parent, pets, names, fern_name):
        self.names = names
        self.pets, self.i, self.color, self.last = pets, 0, "#262230", None
        self.undo_steps = [[], [], []]
        self.cell = max(10, round(12 * parent.winfo_fpixels("1i") / 96))
        font = ("Segoe UI", 10)
        top = tk.Frame(parent); top.pack(fill="x")
        self.pick_slot = tk.IntVar(parent, 0)
        for i in range(3):
            tk.Radiobutton(top, text=f" {i + 1} ", value=i, variable=self.pick_slot, indicatoron=False, font=font,
                           command=lambda: self.open(self.pick_slot.get())).pack(side="left", padx=(0, 4))
        tk.Label(top, text="Name:", font=font).pack(side="left", padx=(8, 2))
        self.name = tk.Entry(top, width=16, font=font)
        self.name.pack(side="left")
        self.shown = tk.BooleanVar(parent)
        self.show_box = tk.Checkbutton(top, text="Show on desktop", variable=self.shown, font=font, command=self.toggle)
        self.show_box.pack(side="right")

        views = tk.Frame(parent); views.pack(pady=8)
        self.canvas, self.items = {}, {}
        for col, (view, title) in enumerate((("front", "Front"), ("side", "Side, facing right"))):
            tk.Label(views, text=title, font=font).grid(row=0, column=col, sticky="w", padx=4)
            c = self.canvas[view] = tk.Canvas(views, width=N * self.cell, height=N * self.cell, highlightthickness=1, highlightbackground="#888", cursor="pencil")
            c.grid(row=1, column=col, padx=4)
            s = self.cell
            self.items[view] = [[c.create_rectangle(x * s, y * s, x * s + s, y * s + s, outline="#d4d4d4") for x in range(N)] for y in range(N)]
            c.bind("<Button-1>", lambda e, v=view: self.press(v, e.x, e.y))
            c.bind("<B1-Motion>", lambda e, v=view: self.drag(v, e.x, e.y))
            c.bind("<ButtonRelease-1>", lambda e: self.commit())

        tools = tk.Frame(parent); tools.pack(fill="x")
        self.tool = tk.StringVar(parent, "Draw")
        for t in ("Draw", "Erase", "Fill"):
            tk.Radiobutton(tools, text=t, value=t, variable=self.tool, indicatoron=False, font=font, padx=10).pack(side="left", padx=(0, 4))
        tk.Label(tools, text="Color:", font=font).pack(side="left", padx=(8, 2))
        self.swatch = tk.Button(tools, width=5, relief="solid", bd=1, bg=self.color, activebackground=self.color, command=self.choose)
        self.swatch.pack(side="left")
        self.used = tk.Frame(tools); self.used.pack(side="left", padx=8)  # colours already in the drawing

        fill = tk.Frame(parent); fill.pack(fill="x", pady=(8, 0))
        for text, command in ((f"{fern_name} outline", lambda: self.fern(True)), (f"{fern_name} in color", lambda: self.fern(False)),
                              ("Clear", lambda: self.replace(blank(), blank()))):
            tk.Button(fill, text=text, command=command, font=font, padx=6).pack(side="left", padx=(0, 4))
        tk.Button(fill, text="Undo", command=self.undo, font=font, padx=6).pack(side="right")
        self.open(0)

    @property
    def slot(self): return slots[self.i]

    def open(self, i):
        self.i, self.last = i, None
        self.name.config(textvariable=self.names[i])
        self.refresh()

    def refresh(self):
        for view in self.items:
            for y in range(N):
                for x in range(N):
                    self.show_cell(view, x, y)
        self.after_change()

    def show_cell(self, view, x, y):
        c = self.slot[view][y][x]
        self.canvas[view].itemconfig(self.items[view][y][x], fill=c if c != "." else ("#ffffff", "#f0f0f0")[(x + y) % 2])

    def after_change(self):
        """Update the used colours and the Show box."""
        self.shown.set(not self.pets[self.i].hidden)
        self.show_box.config(state="normal" if drawn(self.slot["front"]) or self.shown.get() else "disabled")
        for b in self.used.winfo_children():
            b.destroy()
        cells = [c for v in ("front", "side") for row in self.slot[v] for c in row if c != "."]
        for c in sorted(set(cells), key=cells.count, reverse=True)[:12]:
            tk.Button(self.used, width=2, relief="solid", bd=1, bg=c, activebackground=c, command=lambda c=c: self.use(c)).pack(side="left", padx=1)

    def use(self, c):
        self.color = c
        self.swatch.config(bg=c, activebackground=c)
        if self.tool.get() == "Erase":
            self.tool.set("Draw")

    def choose(self):
        from tkinter import colorchooser
        c = colorchooser.askcolor(self.color, parent=self.swatch, title="Pick a color")[1]
        if c:
            self.use(c)

    def remember(self):
        steps = self.undo_steps[self.i]
        steps.append({v: [r[:] for r in self.slot[v]] for v in ("front", "side")})
        del steps[:-50]

    def undo(self):
        if self.undo_steps[self.i]:
            self.slot.update(self.undo_steps[self.i].pop())
            self.refresh(); self.commit()

    def replace(self, front, side):
        self.remember()
        self.slot.update(front=front, side=side)
        self.refresh(); self.commit()

    def fern(self, outline):
        pal = palette("Fern")
        if outline:
            pal = {c: pal["K"] if c == "K" else "#ffffff" for c in pal}
        self.replace(*([[pal.get(c, ".") for c in row] for row in art] for art in (FERN, FERN_WALK[0])))

    def put(self, view, x, y):
        if 0 <= x < N and 0 <= y < N:
            self.slot[view][y][x] = "." if self.tool.get() == "Erase" else self.color
            self.show_cell(view, x, y)

    def press(self, view, px, py):
        x, y = px // self.cell, py // self.cell
        if not (0 <= x < N and 0 <= y < N):
            return
        self.remember()
        if self.tool.get() == "Fill":
            old, todo = self.slot[view][y][x], [(x, y)]
            while todo and old != self.color:
                x, y = todo.pop()
                if 0 <= x < N and 0 <= y < N and self.slot[view][y][x] == old:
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
        save_slots()
        pet = self.pets[self.i]
        pet.paint()
        if not pet.hidden and not drawn(self.slot["front"]):
            pet.hide()  # nothing left to show
        self.after_change()

    def toggle(self):
        pet = self.pets[self.i]
        pet.show() if self.shown.get() else pet.hide()


def start():
    """Build the pets; returns (root, clamp, fern)."""
    global tk
    import tkinter as tk
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    root.withdraw()
    load_settings()
    load_slots()
    clamp = Pet(root, "Clamp", people["Clamp"], CLAMP, CLAMP_BLINK, 9, CLAMP_WALK, 0.70, 700)
    fern = Pet(root, "Fern", people["Fern"], FERN, FERN_BLINK, 7, FERN_WALK, 0.85, 1100)
    everyone = [clamp, fern] + [Custom(root, i, 0.55 - 0.15 * i) for i in range(3)]
    for pet in everyone:
        pet.all = everyone
    inbox = queue.Queue()
    threading.Thread(target=serve, args=(inbox,), daemon=True).start()
    def pump():
        while not inbox.empty():
            what, ask = inbox.get()
            if what == "add":
                (fern if ask["stop"] else clamp).add(ask)
            else:  # it may have moved to another pet
                for pet in everyone:
                    pet.drop(ask)
        root.after(100, pump)
    pump()
    return root, clamp, fern


if __name__ == "__main__":
    if "--hook" in sys.argv:
        try:
            out = hook(json.loads(sys.stdin.buffer.read()))
            if out:
                sys.stdout.buffer.write(json.dumps(out).encode())
        except Exception:
            pass  # no output means Claude Code asks its question the normal way
    else:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\DeskPets")
        if ctypes.windll.kernel32.GetLastError() != 183:  # 183: already running
            start()[0].mainloop()
