"""Self-check for Check for updates. Nothing here goes online or touches the real pets."""
import hashlib, io, json, os, shutil, subprocess, sys, tempfile, time, tkinter
import pets

tmp = os.path.realpath(tempfile.mkdtemp(dir=None if pets.WIN else "/tmp"))
pets.SETTINGS, pets.MY_PETS = os.path.join(tmp, "s.json"), os.path.join(tmp, "m.json")
def ver(v): pets.VERSION = v
mine = pets.VERSION
ver("1.9"); assert pets.is_newer("1.10") and pets.is_newer("2.0") and not pets.is_newer("1.9") and not pets.is_newer("1.8"); ver(mine)

# only a release of this project counts
class Page(io.BytesIO):
    def __init__(self, data=b"", url=""): super().__init__(data); self.url = url
    def geturl(self): return self.url
def refused(f):
    try: f()
    except ValueError: return True
pets.fetch = lambda url: Page(url=pets.RELEASES + "/tag/v3.2"); assert pets.newest() == "3.2"
for bad in ("https://evil.example/releases/tag/v9.9", pets.RELEASES, pets.RELEASES + "/tag/v9.9;x", pets.RELEASES + "/tag/nightly"):
    pets.fetch = lambda url: Page(url=bad); assert refused(pets.newest), bad

# a download is kept only when it matches its published code
asked, body = [], os.urandom(200_000); code = hashlib.sha256(body).hexdigest()
def site(published):
    def fetch(url): asked.append(url); return Page(published.encode() if url.endswith(".sha256") else body)
    return fetch
pets.fetch = site(code.upper() + "  file\r\n"); path = pets.download("3.2")
assert open(path, "rb").read() == body and all(u.startswith(pets.RELEASES + "/download/v3.2/") for u in asked); shutil.rmtree(os.path.dirname(path))
real, made = tempfile.mkdtemp, []
tempfile.mkdtemp = lambda *a, **k: (made.append(real(*a, **k)), made[-1])[1]
for bad in ("0" * 64, "", "not a code"):
    pets.fetch = site(bad); assert refused(lambda: pets.download("3.2")), bad
tempfile.mkdtemp = real; assert len(made) == 3 and not any(map(os.path.exists, made))

# a Git copy: pulls the release in place, comes back, and keeps drawings
if shutil.which("git"):
    def git(where, *a): subprocess.run(["git", "-C", where, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True)
    origin, copy = os.path.join(tmp, "origin"), os.path.join(tmp, "my copy"); os.makedirs(origin); git(origin, "init", "-q")
    here = os.path.dirname(os.path.abspath(__file__))
    for n in ("pets.py", ".gitignore"): shutil.copy2(os.path.join(here, n), origin)
    git(origin, "add", "-A"); git(origin, "commit", "-qm", "one"); git(tmp, "clone", "-q", origin, copy)
    with open(os.path.join(origin, "pets.py"), "w") as f: f.write("import sys, os\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'came-back.txt'), 'w').write(' '.join(sys.argv[1:]))\n")
    git(origin, "commit", "-qam", "two"); git(origin, "tag", "v99.0")
    drawing = json.dumps([{"name": "Keep me"}]); open(os.path.join(copy, "my_pets.json"), "w").write(drawing)
    def there(code): return subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {copy!r}); sys.dont_write_bytecode = True; import pets\n" + code], capture_output=True, text=True, timeout=60)
    p = there("try: pets.get_update('98.0')\nexcept ValueError: print('refused')"); assert p.stdout.strip() == "refused", p  # no such release
    p = there("assert pets.get_update('99.0') is None; pets.install_update('99.0', None)"); assert p.returncode == 0, p.stderr
    back = os.path.join(copy, "came-back.txt"); end = time.time() + 30
    while time.time() < end and not (os.path.exists(back) and open(back).read()): time.sleep(0.1)
    assert open(back).read() == "--updated 99.0" and open(os.path.join(copy, "my_pets.json")).read() == drawing

# the button
root, everyone = pets.start()
for p in everyone: pets.WIN and p.win.attributes("-disabled", True)
from tkinter import messagebox
said, did, answer = [], [], [False]
messagebox.askyesno = lambda t, m, **k: (said.append(m), answer[0])[1]
messagebox.showerror = lambda t, m, **k: said.append(m)
pets.install_update = lambda *a: did.append(a); pets.open_releases = lambda: did.append("page")
pets.open_settings(root, everyone); w = pets.open_windows["Settings"]
def widgets(w): return [w] + [x for c in w.winfo_children() for x in widgets(c)]
button = next(b for b in widgets(w) if isinstance(b, tkinter.Button) and b["text"] == "Check for updates")
note = next(x for x in button.master.winfo_children() if x is not button); assert note["text"] == "Version " + mine
if "--shots" in sys.argv:
    from PIL import ImageGrab
    for _ in range(30): root.update(); time.sleep(0.03)
    ImageGrab.grab((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save("shot-update.png")
def press():
    button.invoke(); assert button["state"] == "disabled"; end = time.time() + 10
    while time.time() < end and w.winfo_exists() and button["state"] == "disabled": root.update(); time.sleep(0.02)
def offline(): raise OSError("no network")
pets.newest = offline; press(); assert "online" in note["text"] and not said
pets.newest = lambda: mine; press(); assert "newest" in note["text"] and not said
pets.newest = lambda: "99.0"; pets.project_folder = lambda: None; pets.installed_app = lambda: None
press(); assert "can't update itself" in said[-1] and not did
answer[0] = True; press(); assert did == ["page"]; did.clear()
pets.installed_app = lambda: tmp; answer[0] = False; press(); assert "pets and settings are kept" in said[-1] and not did  # "No" changes nothing
answer[0] = True; pets.get_update = lambda v: (_ for _ in ()).throw(ValueError("damaged")); press(); assert "damaged" in said[-1] and not did
# afterwards the pet says so, or a failed update is owned up to
heard = []; type(everyone[0]).say = lambda self, text: heard.append(text)
pets.after_update(root, everyone, mine); assert heard == [f"Updated to version {mine}."]
answer[0] = False; pets.after_update(root, everyone, "99.0"); assert "could not be installed" in said[-1] and "pets are safe" in said[-1] and len(heard) == 1
answer[0] = True; pets.get_update = lambda v: "file"; button.invoke(); end = time.time() + 10
while time.time() < end and not did:
    root.update(); time.sleep(0.02)
assert did == [("99.0", "file")]
try: root.winfo_exists(); raise AssertionError("the pets stayed open")
except tkinter.TclError: pass
shutil.rmtree(tmp, ignore_errors=True); print("ok")
