"""Self-check for Uninstall. Works on a throwaway copy with a throwaway user folder, never the real one."""
import json, os, shutil, subprocess, sys, tempfile, time

here = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1]); import pets, tkinter
from tkinter import messagebox
home = os.environ["USERPROFILE"]
for path in (pets.HERE, pets.DATA, pets.STARTUP, pets.CLAUDE, pets.SOUNDS): assert os.path.abspath(path).startswith(home), path
os.makedirs(os.path.dirname(pets.STARTUP)); os.makedirs(os.path.join(home, "Desktop"), exist_ok=True); os.makedirs(os.path.dirname(pets.CLAUDE))
for p in (pets.STARTUP, pets.SHORTCUT, os.path.join(home, "Desktop", "DeskPets.lnk")): open(p, "w").close()
json.dump({"theme": "dark"}, open(pets.CLAUDE, "w"))
root, everyone = pets.start(); pets.save_settings(); pets.save_slots(); pets.connect_claude(True)
pets.open_settings(root, everyone); w = pets.open_windows["Settings"]
def widgets(w): return [w] + [x for c in w.winfo_children() for x in widgets(c)]
b = next(b for b in widgets(w) if isinstance(b, tkinter.Button) and b["text"].startswith("Uninstall"))
messagebox.askyesno = lambda *a, **k: False
b.invoke(); assert os.path.exists(pets.SETTINGS) and pets.claude_connected()  # "No" changes nothing
messagebox.askyesno = lambda *a, **k: True
messagebox.showwarning = lambda t, m, **k: sys.exit(m)
b.invoke(); assert json.load(open(pets.CLAUDE)) == {"theme": "dark"}
'''
def run(git):
    home = os.path.realpath(tempfile.mkdtemp(dir=None if sys.platform == "win32" else "/tmp")); app = os.path.join(home, "Desk Pets"); os.makedirs(app); os.makedirs(os.path.join(home, "Temp"))
    for n in os.listdir(here):
        if n.endswith((".py", ".md", ".spec", ".iss")) or n in (".gitignore", "LICENSE"): shutil.copy2(os.path.join(here, n), app)
    if git: os.makedirs(os.path.join(app, ".git"))
    keep = os.path.join(app, "my thesis.txt"); open(keep, "w").close()
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "XDG_CONFIG_HOME")}
    env.update(USERPROFILE=home, HOME=home, APPDATA=os.path.join(home, "AppData"), TEMP=os.path.join(home, "Temp"), TMP=os.path.join(home, "Temp"),
               USER="uninstall%d" % git, LOGNAME="uninstall%d" % git)
    p = subprocess.run([sys.executable, "-c", CODE, app], env=env, capture_output=True, text=True, timeout=40)
    assert p.returncode == 0, p.stderr
    for _ in range(60):
        if git or not os.path.exists(os.path.join(app, "pets.py")): break
        time.sleep(0.25)
    time.sleep(1.5)
    found = sorted(os.path.relpath(os.path.join(d, f), home).replace("\\", "/") for d, _, fs in os.walk(home) for f in fs if "PowerShell" not in d)
    assert os.path.exists(keep)  # someone else's file in the same folder survives
    return [f for f in found if not f.startswith("Desk Pets/__pycache__")] if git else found

assert run(False) == [".claude/settings.json", "Desk Pets/my thesis.txt"], run(False)
left = run(True); assert "Desk Pets/pets.py" in left and not any(f.endswith((".json", ".lnk", ".wav", "-backup")) for f in left if f != ".claude/settings.json"), left
print("ok")
