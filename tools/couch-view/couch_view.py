"""A page on the home network that shows the running test copies of Fallout 4. See README.md.

python couch_view.py --slots <the slot tool's folder> [--data <folder for the key and log>]
python couch_view.py --data <folder> --url        prints the links

It only reads. Pictures are taken while a browser asks for them, and only of windows of Fallout4.exe.
No file is ever served from disk. Windows only, standard library only, plus couch_capture.exe next to
this file (built from couch_capture.cpp), which takes the pictures.
"""
import argparse
import ctypes
import hashlib
import hmac
import itertools
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import server_copies

PORT = 8765
RULE = "Fallout couch view"         # the firewall rule, and the scheduled task
GAME = "fallout4.exe"
FPS = 15                            # pictures a second of each copy that is being looked at
QUALITY = 70                        # of the JPEGs
SMALL = 960                         # width of the pictures in the grid
IDLE = 3.0                          # seconds without a request after which a copy's capture ends
HELPER = "couch_capture.exe"


# ---------------------------------------------------------------- the key
def load_key(folder):
    """The secret of this PC, made on first use."""
    file = Path(folder) / "key.txt"
    try:
        key = file.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        key = ""
    if len(key) < 20:
        file.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_urlsafe(24)
        file.write_text(key, encoding="ascii")
    return key


def allowed(query, key):
    """Whether a request's query carries the key."""
    given = parse_qs(query).get("key", [""])[0]
    return bool(key) and hmac.compare_digest(given.encode("utf-8"), key.encode("utf-8"))


# ---------------------------------------------------------------- labels
def read_state(folder):
    """state.json of the slot tool, read only and without its lock. {} if it can't be read."""
    for _ in range(3):
        try:
            return json.loads((Path(folder) / "state.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            time.sleep(0.05)
    return {}


def labels(state, copies):
    """For [(pid, started)]: which slot each is, which thread has it and what for."""
    claims, games = state.get("claims", {}), state.get("games", {})
    whole = next((c for c in claims.values() if c.get("pc") and not c.get("waiting")), None)
    found = []
    for pid, started in copies:
        slot, claim = next(((n, claims.get(g.get("claim"))) for n, g in games.items() if list(g.get("process", []))[:2] == [pid, started]), (None, None))
        claim = claim or whole
        found.append({"pid": pid, "slot": slot and int(slot),
                      "who": claim["who"] if claim else "Not started by a test",
                      "what": claim["what"] if claim else ""})
    return sorted(found, key=lambda c: (c["slot"] is None, c["slot"] or 0, c["pid"]))


# ---------------------------------------------------------------- Windows
class Entry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
                ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]


class Windows:
    """The running copies and their pictures."""

    def __init__(self):
        H, P, B = wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL
        self.kernel, self.user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")

        def declare(dll, name, result, *args):
            f = getattr(dll, name)
            f.restype, f.argtypes = result, list(args)

        declare(self.kernel, "CreateToolhelp32Snapshot", H, wintypes.DWORD, wintypes.DWORD)
        declare(self.kernel, "Process32FirstW", B, H, ctypes.POINTER(Entry))
        declare(self.kernel, "Process32NextW", B, H, ctypes.POINTER(Entry))
        declare(self.kernel, "CloseHandle", B, H)
        declare(self.kernel, "OpenProcess", H, wintypes.DWORD, B, wintypes.DWORD)
        declare(self.kernel, "GetProcessTimes", B, H, P, P, P, P)
        self.callback = ctypes.WINFUNCTYPE(B, H, wintypes.LPARAM)
        declare(self.user, "EnumWindows", B, self.callback, wintypes.LPARAM)
        declare(self.user, "GetWindowThreadProcessId", wintypes.DWORD, H, ctypes.POINTER(wintypes.DWORD))
        declare(self.user, "IsWindowVisible", B, H)
        declare(self.user, "GetWindowRect", B, H, ctypes.POINTER(wintypes.RECT))

        # Real pixels on a scaled screen.
        declare(self.user, "SetProcessDpiAwarenessContext", B, H)
        self.user.SetProcessDpiAwarenessContext(H(-4))

    def started(self, pid):
        """The same number that the slot tool keeps with a pid."""
        handle = self.kernel.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return 0
        try:
            t = [wintypes.FILETIME() for _ in range(4)]
            if not self.kernel.GetProcessTimes(handle, *map(ctypes.byref, t)):
                return 0
            return (t[0].dwHighDateTime << 32) + t[0].dwLowDateTime
        finally:
            self.kernel.CloseHandle(handle)

    def pids(self):
        """The processes that are Fallout4.exe."""
        snapshot = self.kernel.CreateToolhelp32Snapshot(2, 0)     # TH32CS_SNAPPROCESS
        if snapshot in (None, ctypes.c_void_p(-1).value):
            return []
        found = []
        try:
            entry = Entry(size=ctypes.sizeof(Entry))
            more = self.kernel.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                if entry.name.lower() == GAME:
                    found.append(entry.pid)
                more = self.kernel.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            self.kernel.CloseHandle(snapshot)
        return found

    def windows(self):
        """{pid: window} of the running copies: each one's largest visible window."""
        pids, best = set(self.pids()), {}

        def each(window, _):
            pid = wintypes.DWORD()
            self.user.GetWindowThreadProcessId(window, ctypes.byref(pid))
            if pid.value in pids and self.user.IsWindowVisible(window):
                r = wintypes.RECT()
                self.user.GetWindowRect(window, ctypes.byref(r))
                area = (r.right - r.left) * (r.bottom - r.top)
                if area > best.get(pid.value, (0, None))[0]:
                    best[pid.value] = (area, window)
            return True

        if pids:
            self.user.EnumWindows(self.callback(each), 0)
        return {pid: window for pid, (_, window) in best.items()}

    def copies(self):
        return [(pid, self.started(pid)) for pid in self.windows()]

    def source(self, pid, limit):
        """(pictures, stop) of the copy's window, at most `limit` wide (0: full size). None if there is none."""
        window = self.windows().get(pid)        # looked up anew each time, so nothing but the game is ever captured
        if not window:
            return None
        helper = subprocess.Popen([str(Path(__file__).with_name(HELPER)), str(window), str(limit), str(FPS), str(QUALITY)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW)

        def stop():
            helper.kill()
            helper.wait()
            helper.stdin.close()

        return frames(helper.stdout), stop


def frames(pipe):
    """The JPEGs from the helper's output: a 4-byte length before each."""
    with pipe:
        while True:
            head = pipe.read(4)
            if len(head) < 4:
                return
            length = struct.unpack("<I", head)[0]
            jpeg = pipe.read(length)
            if len(jpeg) < length:
                return
            yield jpeg


class Stream:
    """One capture that is running, and its latest picture."""

    def __init__(self, pictures, stop, numbers, clock):
        self.stop, self.clock = stop, clock
        self.new = threading.Condition()
        self.number, self.jpeg, self.mark, self.taken, self.changed = 0, None, None, 0.0, 0.0
        self.ended, self.asked = False, clock()
        threading.Thread(target=self.read, args=(pictures, numbers), daemon=True).start()

    def read(self, pictures, numbers):
        try:
            for jpeg in pictures:
                mark = hashlib.md5(jpeg).digest()
                with self.new:
                    now = self.clock()
                    if mark != self.mark:
                        self.mark, self.changed = mark, now
                    self.jpeg, self.taken, self.number = jpeg, now, next(numbers)
                    self.new.notify_all()
        except (OSError, ValueError):
            pass
        finally:
            with self.new:
                self.ended = True
                self.new.notify_all()


class Pictures:
    """Captures run while somebody keeps asking. More viewers don't mean more captures."""

    def __init__(self, source, clock=time.monotonic, wait=1.0):
        self.source, self.clock, self.wait = source, clock, wait
        self.lock, self.streams, self.numbers = threading.Lock(), {}, itertools.count(1)

    def stream(self, pid, limit):
        with self.lock:
            found = self.streams.get((pid, limit))
            # A capture that ended is started again, but not more than once a second.
            if found and found.ended and self.clock() - found.asked >= 1:
                found.stop()
                found = None
            if not found:
                source = self.source(pid, limit)
                if not source:
                    self.streams.pop((pid, limit), None)
                    return None
                found = self.streams[(pid, limit)] = Stream(*source, self.numbers, self.clock)
            if not found.ended:
                found.asked = self.clock()
            return found

    def get(self, pid, limit, after=0):
        """(number, jpeg, seconds since it was taken, seconds since it last looked different), or None.
        Waits a moment for a picture other than number `after`; the jpeg is None if there is none yet."""
        wait = self.wait
        if pid < 0:         # a copy on the server: one size, and a short wait, so that a slow server holds no browser connection
            limit, wait = 0, min(wait, 0.2)
        try:
            stream = self.stream(pid, limit)
        except OSError:
            return None
        if not stream:
            return None
        with stream.new:
            stream.new.wait_for(lambda: stream.ended or (stream.number and stream.number != after), wait)
            if stream.ended or not stream.number:
                return None
            now = self.clock()
            return (stream.number, stream.jpeg if stream.number != after else None,
                    now - stream.taken, now - stream.changed)

    def sweep(self):
        """Ends the captures that nobody has asked for lately."""
        with self.lock:
            old = [k for k, s in self.streams.items() if self.clock() - s.asked > IDLE]
            stopped = [self.streams.pop(k) for k in old]
        for stream in stopped:
            stream.stop()

    def watch(self):
        while True:
            time.sleep(1)
            self.sweep()


# ---------------------------------------------------------------- the server
PAGE = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>Fallout test copies</title>
<style>
html,body{margin:0;height:100%;background:#111;color:#ddd;font:14px system-ui,sans-serif}
body{display:flex;flex-direction:column}
#note{padding:6px 10px;color:#fc6;display:none}
#grid{flex:1;min-height:0;display:grid;gap:6px;padding:6px;grid-auto-rows:minmax(0,1fr)}
figure{margin:0;display:flex;flex-direction:column;min-height:0;min-width:0;background:#1c1c1c;cursor:pointer;position:relative}
img{flex:1;min-height:0;width:100%;object-fit:contain}
figcaption{padding:4px 8px}
b{margin-right:8px}
.old img{filter:grayscale(1) brightness(.6)}
.badge{position:absolute;top:8px;left:8px;background:#a60;color:#fff;padding:3px 8px;display:none}
.old .badge{display:block}
#grid.one figure{display:none}
#grid.one figure.big{display:flex}
</style>
<div id="note"></div><div id="grid"></div>
<script>
const key = new URLSearchParams(location.search).get('key')
const url = (path, more) => path + '?' + new URLSearchParams({key, ...more})
const grid = document.getElementById('grid'), note = document.getElementById('note'), tiles = new Map()
let big = null
const sleep = ms => new Promise(done => setTimeout(done, ms))
function say(text) { note.textContent = text; note.style.display = text ? 'block' : 'none' }

function layout() {
  if (!tiles.has(big)) big = null
  grid.className = big ? 'one' : ''
  for (const [pid, t] of tiles) t.figure.classList.toggle('big', pid === big)
  const columns = big || tiles.size < 2 ? 1 : tiles.size < 5 ? 2 : 3
  grid.style.gridTemplateColumns = `repeat(${columns}, minmax(0, 1fr))`
}

function add(pid) {
  const figure = document.createElement('figure')
  figure.innerHTML = '<img alt=""><div class="badge"></div><figcaption><b></b><span></span></figcaption>'
  figure.onclick = () => { big = big === pid ? null : pid; layout() }
  const tile = {figure, last: Date.now(), age: 0, same: 0, number: 0, size: ''}
  tiles.set(pid, tile)
  grid.append(figure)
  follow(pid, tile)
  return tile
}

// One request for each picture: the PC answers when it has a new one, so a slow network gets fewer, not late ones.
async function follow(pid, tile) {
  while (tiles.get(pid) === tile) {
    let pause = 500
    if (!document.hidden && (!big || big === pid)) {
      try {
        const size = big === pid ? 'full' : 'small'
        if (size !== tile.size) { tile.size = size; tile.number = 0 }
        const answer = await fetch(url('/shot', {pid, size, after: tile.number}), {signal: AbortSignal.timeout(8000)})
        if (answer.ok) {
          if (answer.status === 200) {
            const image = tile.figure.querySelector('img'), before = image.src
            image.src = URL.createObjectURL(await answer.blob())
            await image.decode().catch(() => {})
            if (before) URL.revokeObjectURL(before)
            tile.number = Number(answer.headers.get('X-Number'))
          }
          tile.age = Number(answer.headers.get('X-Age'))
          tile.same = Number(answer.headers.get('X-Unchanged'))
          tile.last = Date.now()
          pause = 5
        }
      } catch (error) {}
    } else {
      tile.last = Date.now()
      pause = 200
    }
    await sleep(pause)
  }
}

function mark() {
  for (const tile of tiles.values()) {
    const stopped = (Date.now() - tile.last) / 1000 + tile.age, age = Math.round(Math.max(stopped, tile.same))
    const old = stopped > 5 || tile.same > 10
    tile.figure.classList.toggle('old', old)
    tile.figure.querySelector('.badge').textContent = old ? `Old picture: ${stopped > 5 ? 'none' : 'no change'} for ${age} s` : ''
  }
}

async function list() {
  for (;;) {
    if (!document.hidden) {
      try {
        const answer = await fetch(url('/state'), {signal: AbortSignal.timeout(8000)})
        if (answer.status === 403) { say('The link has no valid key. Use the link from "Laptop link.txt".'); return }
        const {copies} = await answer.json(), seen = new Set(copies.map(c => c.pid))
        for (const [pid, tile] of tiles) if (!seen.has(pid)) { tile.figure.remove(); tiles.delete(pid) }
        for (const c of copies) {
          const tile = tiles.get(c.pid) || add(c.pid)
          tile.figure.querySelector('b').textContent = (c.slot < 0 ? `Server copy ${-c.slot} · ` : c.slot ? `Copy ${c.slot} · ` : '') + c.who
          tile.figure.querySelector('span').textContent = c.what + (c.step ? ` · ${c.step}` : '')
        }
        say(copies.length ? '' : 'No copy of the game is running.')
        layout()
      } catch (error) {
        say("Can't reach the PC. Any pictures here are old.")
      }
    }
    await sleep(2000)
  }
}

addEventListener('keydown', e => { if (e.key === 'Escape') { big = null; layout() } })
setInterval(mark, 1000)
list()
</script>
"""


def handler(key, copies, pictures, state, note=lambda text: None, remote=lambda: []):
    """`copies` gives [(pid, started)], `state` the slot tool's state, `note` writes to the log."""
    seen = set()        # other devices that opened the page since the start

    class Handler(BaseHTTPRequestHandler):
        timeout = 30
        protocol_version = "HTTP/1.1"       # one connection for many pictures
        disable_nagle_algorithm = True      # or each picture waits for the last one's receipt
        server_version, sys_version = "couch-view", ""

        def log_message(self, *args):
            pass                # a request line carries the key

        def reply(self, status, kind="text/plain; charset=utf-8", body=b"", **headers):
            self.send_response(status)
            for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                                "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", **headers}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlsplit(self.path)
            if not allowed(url.query, key):
                return self.reply(403, body=b"Not allowed")
            if url.path == "/":
                device = self.client_address[0]
                if not device.startswith("127.") and device not in seen:
                    seen.add(device)
                    note("page opened by another device")       # the address isn't written down
                return self.reply(200, "text/html; charset=utf-8", PAGE.encode("utf-8"))
            if url.path == "/state":
                return self.reply(200, "application/json", json.dumps({"copies": labels(state(), copies()) + remote()}).encode("utf-8"))
            if url.path == "/shot":
                query = parse_qs(url.query)
                try:
                    pid = int(query["pid"][0])
                    after = int(query.get("after", ["0"])[0])
                except (KeyError, ValueError):
                    return self.reply(400)
                found = pictures.get(pid, 0 if query.get("size") == ["full"] else SMALL, after)
                if not found:
                    return self.reply(503, body=b"No picture")
                number, jpeg, age, unchanged = found
                return self.reply(204 if jpeg is None else 200, "image/jpeg", jpeg or b"",
                                  **{"X-Number": str(number), "X-Age": f"{age:.1f}", "X-Unchanged": f"{unchanged:.1f}"})
            return self.reply(404)

    return Handler


class Server(ThreadingHTTPServer):
    allow_reuse_address = False         # on Windows it would let a second program take the same port
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                            # a browser that went away, and pythonw has nowhere to print to


def rule_allows(output, program):
    """Whether netsh's description of the firewall rule names this program."""
    return program.lower() in output.lower()


def address():
    """Everyone on the home network once the firewall rule is there, only this PC before.
    Listening to the network without a rule would make Windows ask, and a "no" leaves a rule that blocks."""
    try:
        done = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE}", "verbose"],
                              capture_output=True, text=True, errors="replace", timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return "127.0.0.1"
    return "0.0.0.0" if done.returncode == 0 and rule_allows(done.stdout, sys.executable) else "127.0.0.1"


def links(key, port):
    """The computer's name, and its address on the home network, which also works where names don't."""
    hosts = [socket.gethostname()]
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))     # sends nothing; only picks the outgoing network card
            hosts.append(s.getsockname()[0])
    except OSError:
        pass
    return [f"http://{host}:{port}/?key={key}" for host in hosts]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slots", help="the slot tool's folder, for the labels")
    ap.add_argument("--data", default=Path(__file__).resolve().parent, help="where the key and the log are kept")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--url", action="store_true", help="print the links and stop")
    a = ap.parse_args(argv)
    key = load_key(a.data)
    if a.url:
        print("\n".join(links(key, a.port)))
        return
    def note(text):
        with open(Path(a.data) / "couch-view.log", "a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")

    try:
        windows = Windows()
        if not Path(__file__).with_name(HELPER).is_file():
            raise OSError(f"{HELPER} is missing, run install.ps1")
        remote = server_copies.Servers(a.slots)
        pictures = Pictures(remote.or_else(windows.source))
        threading.Thread(target=pictures.watch, daemon=True).start()
        server = Server((address(), a.port),
                        handler(key, windows.copies, pictures, lambda: read_state(a.slots) if a.slots else {}, note, remote.copies))
        server.serve_forever()
    except OSError as error:
        note(error)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
