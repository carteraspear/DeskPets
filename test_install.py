"""Self-check for DeskPets-Setup.exe: installs, runs and uninstalls for real, so only on GitHub's throwaway machines."""
import json, os, subprocess, sys, time, winreg

if not os.environ.get("GITHUB_ACTIONS"): sys.exit("This installs and removes DeskPets for real. It only runs on GitHub.")
env = os.path.expandvars
app, data = env(r"%LOCALAPPDATA%\Programs\DeskPets"), env(r"%APPDATA%\DeskPets")
start = env(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\DeskPets.lnk")
startup = env(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeskPets.lnk")
claude = env(r"%USERPROFILE%\.claude\settings.json")
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

def setup(): return subprocess.run(["DeskPets-Setup.exe", *SILENT], timeout=90).returncode
def listed():  # in Windows' list of apps
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall") as k:
        return any("7C1B6B0E" in winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0]))
def wait(what, cond):
    for _ in range(120):
        if cond(): return
        time.sleep(0.5)
    raise AssertionError(what)
def frozen(code):  # runs our code as if it were the installed program
    code = f"import sys; sys.frozen = True; sys.executable = {os.path.join(app, 'DeskPets.exe')!r}; import pets; " + code
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)
def used():  # leave the traces a person would
    os.makedirs(data, exist_ok=True); os.makedirs(os.path.dirname(claude), exist_ok=True)
    for f in ("settings.json", "pipe.key"): open(os.path.join(data, f), "w").close()
    import pets; json.dump([{"name": "Keep me", **pets.template("Cat")}], open(os.path.join(data, "my_pets.json"), "w"))
    open(startup, "w").close()
    with open(claude, "w") as f: json.dump({"theme": "dark"}, f)
    frozen("pets.connect_claude(True)")
    with open(claude) as f: assert "DeskPets-ask.exe" in f.read()
def gone():
    wait("the program stayed", lambda: not os.path.exists(app))
    wait("still in the list of apps", lambda: not listed())
    for p in (data, start, startup): assert not os.path.exists(p), p
    with open(claude) as f: assert json.load(f) == {"theme": "dark"}

assert setup() == 0 and os.path.exists(start) and listed()
subprocess.run([sys.executable, "test_exe.py", app], check=True, timeout=120)
pet = subprocess.Popen([os.path.join(app, "DeskPets.exe")]); time.sleep(5); assert pet.poll() is None
assert setup() != 0  # won't replace the program while the pets are out
pet.kill(); pet.wait(); time.sleep(1)
used(); assert setup() == 0 and os.path.exists(os.path.join(data, "my_pets.json"))  # an update keeps drawings
# the button in Settings: replaces the program, brings the pets back, and leaves the drawings alone
import shutil, tempfile
mine = os.path.join(data, "my_pets.json"); drawing = open(mine, "rb").read()
stale = os.path.join(app, "_internal", "stale.txt"); open(stale, "w").close()
copy = os.path.join(tempfile.mkdtemp(), "DeskPets-Setup.exe"); shutil.copy2("DeskPets-Setup.exe", copy)
frozen(f"pets.install_update(pets.VERSION, {copy!r})")
def running(): return "DeskPets.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq DeskPets.exe"], capture_output=True, text=True).stdout
wait("the update left old files", lambda: not os.path.exists(stale)); wait("the pets did not come back", running); time.sleep(4); assert running() and open(mine, "rb").read() == drawing and not os.path.exists(copy)
subprocess.run(["taskkill", "/F", "/IM", "DeskPets.exe"], check=True); time.sleep(1)
subprocess.run([os.path.join(app, "unins000.exe"), *SILENT], check=True, timeout=90); gone()  # Windows' own list of apps
assert setup() == 0; used(); frozen("assert pets.uninstall() == []"); gone()  # the button in Settings
print("ok")
