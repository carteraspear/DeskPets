"""Self-check for the packaged programs in dist/DeskPets, or in the folder given. Close the pets first."""
import json, os, re, subprocess, sys, tempfile, time
from multiprocessing.connection import Client, Listener
import pets

folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist", "DeskPets")
home = tempfile.mkdtemp(dir=None if pets.WIN else "/tmp"); env = {**os.environ, "APPDATA" if pets.WIN else "HOME": home}; exe = ".exe" if pets.WIN else ""
data = os.path.join(home, "DeskPets" if pets.WIN else "Library/Application Support/DeskPets"); os.makedirs(data); PIPE = pets.PIPE if pets.WIN else os.path.join(data, os.path.basename(pets.PIPE)); key = os.urandom(32)
with open(os.path.join(data, "pipe.key"), "wb") as f: f.write(key)
def ask(*args, **k):
    return subprocess.Popen([os.path.join(folder, "DeskPets-ask" + exe), *args], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **k)

p = ask("--newest"); out = p.communicate(timeout=60)[0]; assert re.fullmatch(rb"\d+(\.\d+)+\s*", out), out  # the packaged program can reach GitHub safely
p = ask("--ask", "Anyone?"); assert p.communicate(timeout=30)[0] == b"" and p.returncode == 1  # pets closed

# the relay, answered by a stand-in for the pets
def reply(p, text, stdin=None):
    if stdin: p.stdin.write(stdin); p.stdin.close(); p.stdin = None
    with srv.accept() as c:
        q = json.loads(c.recv_bytes())["input"]["questions"][0]["question"]
        c.send_bytes(json.dumps({q: text}).encode())
        out = p.communicate(timeout=30)[0]
    return out
with Listener(PIPE, pets.PIPE_KIND, authkey=key) as srv:
    assert reply(ask("--ask", "Lunch?", "--option", "Yes"), "Oui \u00e9").decode().strip() == "Oui \u00e9"
    out = json.loads(reply(ask("--hook"), "Yes", json.dumps({"hook_event_name": "Stop", "last_assistant_message": "Push it?"}).encode()))
    assert out["decision"] == "block" and out["reason"].endswith("Yes")

# the pets themselves, on a first run: start, listen, take a question, stay up
os.remove(os.path.join(data, "pipe.key"))
app = subprocess.Popen([os.path.join(folder, "DeskPets" + exe)], env=env)
try:
    for _ in range(100):
        time.sleep(0.2)
        assert app.poll() is None, "DeskPets.exe closed by itself"
        if os.path.basename(PIPE) in os.listdir(r"\\.\pipe" if pets.WIN else data): break
    else: raise AssertionError("DeskPets.exe never started listening")
    with open(os.path.join(data, "pipe.key"), "rb") as f: key = f.read()
    with open(os.path.join(data, "my_pets.json"), encoding="utf-8") as f: assert [p["name"] for p in json.load(f)] == ["Braid"]
    with Client(PIPE, pets.PIPE_KIND, authkey=key) as c:
        c.send_bytes(json.dumps({"input": {"questions": [{"question": "Hi?", "options": []}]}, "stop": False, "from": "test"}).encode())
        assert not c.poll(2)  # waiting for a person
    time.sleep(1); assert app.poll() is None
finally:
    app.kill()
print("ok")
