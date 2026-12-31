"""Self-check for the Mac disk image: installs, runs and removes for real, so only on throwaway machines. Usage: test_install_mac.py DeskPets.dmg"""
import json, os, plistlib, shutil, subprocess, sys, tempfile, time
import pets
app, mount = "/Applications/DeskPets.app", tempfile.mkdtemp()
def run(*c, **k): return subprocess.run(c, check=True, capture_output=True, text=True, timeout=120, **k).stdout
run("hdiutil", "attach", sys.argv[1], "-nobrowse", "-mountpoint", mount)
assert os.path.islink(os.path.join(mount, "Applications"))
shutil.copytree(os.path.join(mount, "DeskPets.app"), app, symlinks=True); run("hdiutil", "detach", mount)
run("codesign", "--verify", "--deep", app)  # Apple silicon refuses to run a damaged or unsigned bundle
info = plistlib.load(open(app + "/Contents/Info.plist", "rb")); assert info["CFBundleExecutable"] == "DeskPets" and not info["LSBackgroundOnly"], info
run(sys.executable, "test_exe.py", app + "/Contents/MacOS")
run("open", app)  # the way a person opens it
for _ in range(150):
    time.sleep(0.2)
    if os.path.exists(pets.PIPE): break
else: raise AssertionError("it never started listening")
pid = int(run("pgrep", "-f", app + "/Contents/MacOS/DeskPets$")); time.sleep(2); os.kill(pid, 0)
if "--shots" in sys.argv: run("screencapture", "-x", "shot-installed.png")
inside = f"import sys; sys.frozen = True; sys.executable = {app + '/Contents/MacOS/DeskPets'!r}; import os, pets; "
run(sys.executable, "-c", inside + "pets.make_shortcut(pets.STARTUP); pets.connect_claude(True)")
run("plutil", "-lint", pets.STARTUP); assert "DeskPets-ask" in open(pets.CLAUDE).read() and app in open(pets.STARTUP).read()
os.kill(pid, 15); time.sleep(1)
# the button in Settings: replaces the app, brings the pets back, and leaves the drawings alone
mine = os.path.join(pets.DATA, "my_pets.json"); drawing = open(mine, "rb").read(); stale = app + "/Contents/Resources/stale.txt"; open(stale, "w").close()
copy = os.path.join(tempfile.mkdtemp(), "DeskPets.dmg"); shutil.copy2(sys.argv[1], copy)
run(sys.executable, "-c", inside + f"pets.install_update(pets.VERSION, {copy!r})")
def back(): return subprocess.run(["pgrep", "-f", app + "/Contents/MacOS/DeskPets --updated"], capture_output=True, text=True).stdout.split()
for _ in range(300):
    time.sleep(0.2)
    if back(): break
else: raise AssertionError(("the pets did not come back", os.listdir("/Applications")))
time.sleep(4); assert back() and not os.path.exists(stale) and not os.path.exists(copy) and open(mine, "rb").read() == drawing
assert not os.path.exists(app + ".old") and not os.path.exists(app + ".new")
if "--shots" in sys.argv: run("screencapture", "-x", "shot-updated.png")
for p in back(): os.kill(int(p), 15)
time.sleep(1)
run(sys.executable, "-c", inside + "assert pets.uninstall() == []")
for _ in range(100):
    if not os.path.exists(app): break
    time.sleep(0.2)
time.sleep(1)
for p in (app, pets.DATA, pets.STARTUP): assert not os.path.exists(p), (p, os.listdir(p) if os.path.isdir(p) else "")
assert json.load(open(pets.CLAUDE)) == {}
print("ok")
