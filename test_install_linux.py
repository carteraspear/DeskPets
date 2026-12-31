"""Self-check for deskpets.deb: installs, runs and removes for real, so only on throwaway machines. Run with sudo rights and a display."""
import json, os, subprocess, sys, tempfile, time
from multiprocessing.connection import Client
assert "pets" not in sys.modules
home = tempfile.mkdtemp(); env = {**os.environ, "HOME": home}
for k in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"): env.pop(k, None)
data = os.path.join(home, ".local/share/DeskPets"); login = os.path.join(home, ".config/autostart/deskpets.desktop"); claude = os.path.join(home, ".claude/settings.json")
def sudo(*c): subprocess.run(["sudo", "-n", *c], check=True, timeout=300, stdout=subprocess.DEVNULL)
def inside(code):  # runs with the installed copy
    return subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, '/usr/share/deskpets'); sys.dont_write_bytecode = True; import pets; " + code], check=True, env=env, cwd="/", capture_output=True, text=True, timeout=60).stdout.strip()

sudo("apt-get", "install", "-y", os.path.abspath("deskpets.deb"))
assert inside("print(pets.PACKAGED, pets.HERE)") == f"True {data}"
subprocess.run(["desktop-file-validate", "/usr/share/applications/deskpets.desktop"], check=True)
app = subprocess.Popen(["deskpets"], env=env)
try:
    pipe = inside("print(pets.PIPE)")
    for _ in range(100):
        time.sleep(0.2); assert app.poll() is None, "it closed by itself"
        if os.path.exists(pipe): break
    else: raise AssertionError("it never started listening")
    time.sleep(0.5)  # the socket file shows up a moment before it accepts anyone
    assert [p["name"] for p in json.load(open(os.path.join(data, "my_pets.json")))] == ["Braid"]
    with Client(pipe, "AF_UNIX", authkey=open(os.path.join(data, "pipe.key"), "rb").read()) as c:
        c.send_bytes(json.dumps({"input": {"questions": [{"question": "Hi?", "options": []}]}, "stop": False, "from": "test"}).encode())
        assert not c.poll(2)  # waiting for a person
    assert subprocess.run(["deskpets"], env=env, timeout=20).returncode == 0 and app.poll() is None  # a second copy steps aside
finally:
    app.kill(); app.wait()
app = subprocess.Popen(["deskpets"], env=env); time.sleep(4); assert app.poll() is None; app.kill(); app.wait()  # starts again after a crash
# the button in Settings: replaces the package, brings the pets back, and leaves the drawings alone
import build_linux, shutil
mine = os.path.join(data, "my_pets.json"); drawing = open(mine, "rb").read()
shutil.move("deskpets.deb", "first.deb"); build_linux.build("99.0"); new = os.path.join(tempfile.mkdtemp(), "deskpets.deb"); shutil.move("deskpets.deb", new); shutil.move("first.deb", "deskpets.deb"); os.chmod(os.path.dirname(new), 0o755)
tools = tempfile.mkdtemp(); f = os.path.join(tools, "pkexec"); open(f, "w").write('#!/bin/sh\nexec sudo -n "$@"\n'); os.chmod(f, 0o755)  # nobody here to type a password
real = env["PATH"]; env["PATH"] = tools + ":" + real
inside(f"pets.install_update(pets.VERSION, {new!r})")
def pid(): return subprocess.run(["pgrep", "-f", "deskpets/pets.py --updated"], capture_output=True, text=True).stdout.split()
for _ in range(150):
    time.sleep(0.2)
    if pid(): break
else: raise AssertionError("the pets did not come back")
time.sleep(4); assert pid() and open(mine, "rb").read() == drawing and not os.path.exists(new)
assert subprocess.run(["dpkg-query", "-W", "-f", "${Version}", "deskpets"], capture_output=True, text=True).stdout == "99.0"
for p in pid(): os.kill(int(p), 9)
env["PATH"] = real; time.sleep(1)
inside("pets.make_shortcut(pets.STARTUP); pets.connect_claude(True)")
subprocess.run(["desktop-file-validate", login], check=True); assert "/usr/share/deskpets/pets.py" in open(claude).read()
assert inside("print(pets.remove_data())") == "[]"
assert not os.path.exists(data) and not os.path.exists(login) and json.load(open(claude)) == {}
sudo("apt-get", "remove", "-y", "deskpets"); assert not os.path.exists("/usr/share/deskpets") and not os.path.exists("/usr/bin/deskpets")
print("ok")
