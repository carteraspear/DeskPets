"""Self-check for the question pipe: strangers, impostors and nonsense are refused. Close the pets first."""
import json, os, subprocess, sys, tempfile, threading, time
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
import pets

tmp = tempfile.mkdtemp(); pets.SETTINGS, pets.MY_PETS = os.path.join(tmp, "s.json"), os.path.join(tmp, "m.json")
os.makedirs(pets.DATA, mode=0o700, exist_ok=True)
key = pets.make_secret(); assert len(key) == 32 and pets.make_secret() == key

def ask(): return subprocess.run([sys.executable, pets.__file__, "--ask", "Delete it?", "--option", "Yes"], capture_output=True, timeout=30)
# an impostor that got the pipe name first can't answer for the user
srv = Listener(pets.PIPE, pets.PIPE_KIND, authkey=b"x" * 32); got = []
def impostor():
    try: srv.accept().send_bytes(b'{"Delete it?": "Yes"}')
    except (AuthenticationError, OSError, EOFError) as e: got.append(type(e).__name__)
t = threading.Thread(target=impostor); t.start(); r = ask(); t.join(20); srv.close()
assert r.returncode == 1 and r.stdout == b"" and got, (r, got)

root, everyone = pets.start(); fern, clamp = everyone
for p in everyone: pets.WIN and p.win.attributes("-disabled", True)
def spin(seconds, cond=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not cond(): root.update(); time.sleep(0.03)
    return cond()
good = {"input": {"questions": [{"question": "Hi?", "options": [{"label": "Yes"}]}]}, "stop": False, "from": "t"}
def listening():  # the socket file shows up a moment before it accepts anyone
    try: Client(pets.PIPE, pets.PIPE_KIND).close(); return True
    except OSError: return False
assert spin(10, listening)
crowd = [Client(pets.PIPE, pets.PIPE_KIND) for _ in range(10)]; [c.close() for c in crowd]  # many at once are all let in
stalled = Client(pets.PIPE, pets.PIPE_KIND)  # connects and says nothing: must not block others
for wrong in (None, b"y" * 32):  # a stranger without the key
    done = []
    def stranger():
        try:
            c = Client(pets.PIPE, pets.PIPE_KIND, authkey=wrong)
            c.send_bytes(json.dumps(good).encode()); c.recv_bytes(); c.recv_bytes()
        except (AuthenticationError, OSError, EOFError): pass
        done.append(1)
    threading.Thread(target=stranger, daemon=True).start(); assert spin(10, lambda: done) and not clamp.shown
for bad in ([], {}, {**good, "input": {"questions": []}}, {**good, "input": {"questions": [{"question": 5}]}}, {**good, "input": {"questions": [{"question": "x", "options": [{"label": ""}]}]}},
            {**good, "input": {"questions": "abc"}}, {**good, "input": None}):
    with Client(pets.PIPE, pets.PIPE_KIND, authkey=key) as c: c.send_bytes(json.dumps(bad).encode()); spin(0.3); assert not clamp.shown, bad
c = Client(pets.PIPE, pets.PIPE_KIND, authkey=key); c.send_bytes(json.dumps(good).encode())
assert spin(10, lambda: clamp.shown)  # and the real thing still works
c.close(); stalled.close()
assert pets.clean_lines(["a\u202eb", "\x00", "ok"]) == ["ab", "ok"] and (not pets.WIN or os.path.isabs(pets.POWERSHELL) and os.path.exists(pets.POWERSHELL))
if not pets.WIN: assert os.stat(pets.SECRET).st_mode & 0o77 == 0 and os.stat(pets.DATA).st_mode & 0o77 == 0  # nobody else can read or reach them
root.destroy()
print("ok")
