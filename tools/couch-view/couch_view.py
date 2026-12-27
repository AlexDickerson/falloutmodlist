"""A page on the home network that shows the running test copies of Fallout 4. See README.md.

python couch_view.py --slots <the slot tool's folder> [--data <folder for the key and log>]
python couch_view.py --data <folder> --url        prints the links

It only reads. Pictures are taken while a browser asks for them, and only of windows of Fallout4.exe.
No file is ever served from disk. Windows only, standard library only.
"""
import argparse
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PORT = 8765
RULE = "Fallout couch view"         # the firewall rule, and the scheduled task
GAME = "fallout4.exe"
FRESH = 0.9                         # seconds a picture is reused, so more viewers don't mean more captures
SMALL = 960                         # width of the pictures in the grid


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


class Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG), ("planes", wintypes.WORD),
                ("bits", wintypes.WORD), ("compression", wintypes.DWORD), ("image", wintypes.DWORD), ("xppm", wintypes.LONG),
                ("yppm", wintypes.LONG), ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class Parameter(ctypes.Structure):
    _fields_ = [("guid", GUID), ("count", wintypes.ULONG), ("type", wintypes.ULONG), ("value", ctypes.c_void_p)]


class Parameters(ctypes.Structure):
    _fields_ = [("count", ctypes.c_uint), ("parameter", Parameter * 1)]


class Startup(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("callback", ctypes.c_void_p), ("thread", wintypes.BOOL), ("codecs", wintypes.BOOL)]


class Windows:
    """The running copies and their pictures."""

    def __init__(self):
        H, P, B = wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL
        self.kernel, self.user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
        self.gdi, self.plus, self.ole = ctypes.WinDLL("gdi32"), ctypes.WinDLL("gdiplus"), ctypes.WinDLL("ole32")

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
        declare(self.user, "IsIconic", B, H)
        declare(self.user, "IsHungAppWindow", B, H)
        declare(self.user, "GetWindowRect", B, H, ctypes.POINTER(wintypes.RECT))
        declare(self.user, "PrintWindow", B, H, H, wintypes.UINT)
        declare(self.gdi, "CreateCompatibleDC", H, H)
        declare(self.gdi, "CreateDIBSection", H, H, P, wintypes.UINT, ctypes.POINTER(P), H, wintypes.DWORD)
        declare(self.gdi, "SelectObject", H, H, H)
        declare(self.gdi, "DeleteObject", B, H)
        declare(self.gdi, "DeleteDC", B, H)
        declare(self.gdi, "SetStretchBltMode", ctypes.c_int, H, ctypes.c_int)
        declare(self.gdi, "StretchBlt", B, H, *[ctypes.c_int] * 4, H, *[ctypes.c_int] * 4, wintypes.DWORD)
        declare(self.plus, "GdiplusStartup", ctypes.c_int, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(Startup), P)
        declare(self.plus, "GdipCreateBitmapFromHBITMAP", ctypes.c_int, H, H, ctypes.POINTER(P))
        declare(self.plus, "GdipSaveImageToStream", ctypes.c_int, P, P, ctypes.POINTER(GUID), ctypes.POINTER(Parameters))
        declare(self.plus, "GdipDisposeImage", ctypes.c_int, P)
        declare(self.ole, "CreateStreamOnHGlobal", ctypes.c_long, H, B, ctypes.POINTER(P))
        declare(self.ole, "GetHGlobalFromStream", ctypes.c_long, P, ctypes.POINTER(H))
        declare(self.ole, "CLSIDFromString", ctypes.c_long, wintypes.LPCWSTR, ctypes.POINTER(GUID))
        declare(self.kernel, "GlobalLock", P, H)
        declare(self.kernel, "GlobalUnlock", B, H)

        # Real pixels on a scaled screen.
        declare(self.user, "SetProcessDpiAwarenessContext", B, H)
        self.user.SetProcessDpiAwarenessContext(H(-4))
        token = ctypes.c_size_t()
        if self.plus.GdiplusStartup(ctypes.byref(token), ctypes.byref(Startup(1)), None):
            raise OSError("GDI+ did not start")
        self.jpeg, self.quality = GUID(), GUID()
        self.ole.CLSIDFromString("{557CF401-1A04-11D3-9A73-0000F81EF32E}", ctypes.byref(self.jpeg))
        self.ole.CLSIDFromString("{1D5BE4B5-FA4A-452D-9CDD-5DB35105E7EB}", ctypes.byref(self.quality))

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

    def bitmap(self, width, height):
        header = Header(ctypes.sizeof(Header), width, -height, 1, 32)
        bits = ctypes.c_void_p()
        dc = self.gdi.CreateCompatibleDC(None)
        image = self.gdi.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not dc or not image:
            self.gdi.DeleteDC(dc)
            raise OSError("no memory for a picture")
        return dc, image, self.gdi.SelectObject(dc, image)

    def free(self, dc, image, before):
        self.gdi.SelectObject(dc, before)
        self.gdi.DeleteObject(image)
        self.gdi.DeleteDC(dc)

    def picture(self, pid, limit=0):
        """A JPEG of the copy's window, at most `limit` wide (0: full size). None if there is none to take."""
        window = self.windows().get(pid)        # looked up anew each time, so nothing but the game is ever captured
        if not window or self.user.IsIconic(window) or self.user.IsHungAppWindow(window):
            return None
        r = wintypes.RECT()
        self.user.GetWindowRect(window, ctypes.byref(r))
        width, height = r.right - r.left, r.bottom - r.top
        if width < 1 or height < 1:
            return None
        full = self.bitmap(width, height)
        try:
            if not self.user.PrintWindow(window, full[0], 2):      # PW_RENDERFULLCONTENT: covered windows too
                return None
            if not limit or width <= limit:
                return self.encode(full[1])
            small = self.bitmap(limit, max(1, height * limit // width))
            try:
                self.gdi.SetStretchBltMode(small[0], 4)            # HALFTONE
                self.gdi.StretchBlt(small[0], 0, 0, limit, max(1, height * limit // width), full[0], 0, 0, width, height, 0x00CC0020)
                return self.encode(small[1])
            finally:
                self.free(*small)
        finally:
            self.free(*full)

    def encode(self, image, quality=80):
        bitmap, stream = ctypes.c_void_p(), ctypes.c_void_p()
        if self.plus.GdipCreateBitmapFromHBITMAP(image, None, ctypes.byref(bitmap)):
            return None
        try:
            if self.ole.CreateStreamOnHGlobal(None, True, ctypes.byref(stream)):
                return None
            table = ctypes.cast(stream, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            try:
                value = wintypes.ULONG(quality)
                parameters = Parameters(1, (Parameter * 1)(Parameter(self.quality, 1, 4, ctypes.cast(ctypes.byref(value), ctypes.c_void_p))))
                if self.plus.GdipSaveImageToStream(bitmap, stream, ctypes.byref(self.jpeg), ctypes.byref(parameters)):
                    return None
                # IStream::Seek from the current place says how long it is. The memory block can be longer.
                seek = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_longlong, wintypes.DWORD, ctypes.POINTER(ctypes.c_ulonglong))(table[5])
                length, memory = ctypes.c_ulonglong(), wintypes.HANDLE()
                seek(stream, 0, 1, ctypes.byref(length))
                self.ole.GetHGlobalFromStream(stream, ctypes.byref(memory))
                start = self.kernel.GlobalLock(memory)
                try:
                    return ctypes.string_at(start, length.value)
                finally:
                    self.kernel.GlobalUnlock(memory)
            finally:
                ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(table[2])(stream)    # Release
        finally:
            self.plus.GdipDisposeImage(bitmap)


class Pictures:
    """The latest picture of each copy. One capture at a time, as Windows queues them anyway."""

    def __init__(self, take, clock=time.monotonic):
        self.take, self.clock, self.lock, self.kept = take, clock, threading.Lock(), {}

    def get(self, pid, limit):
        """(jpeg, seconds since it was taken, seconds since it last looked different), or None."""
        if self.lock.acquire(timeout=3):        # a stuck capture must not pile up requests
            try:
                now = self.clock()
                old = self.kept.get((pid, limit))
                if not old or now - old["taken"] >= FRESH:
                    jpeg = self.take(pid, limit)
                    if jpeg is None:
                        self.kept.pop((pid, limit), None)
                        return None
                    mark, now = hashlib.md5(jpeg).digest(), self.clock()
                    changed = old["changed"] if old and old["mark"] == mark else now
                    self.kept[(pid, limit)] = {"jpeg": jpeg, "mark": mark, "taken": now, "changed": changed}
                    self.kept = {k: v for k, v in self.kept.items() if now - v["taken"] < 60}
            finally:
                self.lock.release()
        found = self.kept.get((pid, limit))
        if not found:
            return None
        now = self.clock()
        return found["jpeg"], now - found["taken"], now - found["changed"]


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
  const tile = {figure, last: Date.now(), age: 0, same: 0}
  tiles.set(pid, tile)
  grid.append(figure)
  follow(pid, tile)
  return tile
}

async function follow(pid, tile) {
  while (tiles.get(pid) === tile) {
    const began = Date.now()
    if (!document.hidden && (!big || big === pid)) {
      try {
        const answer = await fetch(url('/shot', {pid, size: big === pid ? 'full' : 'small'}), {signal: AbortSignal.timeout(8000)})
        if (answer.ok) {
          const image = tile.figure.querySelector('img'), before = image.src
          image.src = URL.createObjectURL(await answer.blob())
          if (before) URL.revokeObjectURL(before)
          tile.age = Number(answer.headers.get('X-Age'))
          tile.same = Number(answer.headers.get('X-Unchanged'))
          tile.last = Date.now()
        }
      } catch (error) {}
    } else {
      tile.last = Date.now()
    }
    await sleep(Math.max(100, 1000 - (Date.now() - began)))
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
          tile.figure.querySelector('b').textContent = (c.slot ? `Copy ${c.slot} · ` : '') + c.who
          tile.figure.querySelector('span').textContent = c.what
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


def handler(key, copies, pictures, state):
    """`copies` gives [(pid, started)], `state` the slot tool's state."""
    class Handler(BaseHTTPRequestHandler):
        timeout = 30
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
                return self.reply(200, "text/html; charset=utf-8", PAGE.encode("utf-8"))
            if url.path == "/state":
                return self.reply(200, "application/json", json.dumps({"copies": labels(state(), copies())}).encode("utf-8"))
            if url.path == "/shot":
                query = parse_qs(url.query)
                try:
                    pid = int(query["pid"][0])
                except (KeyError, ValueError):
                    return self.reply(400)
                found = pictures.get(pid, 0 if query.get("size") == ["full"] else SMALL)
                if not found:
                    return self.reply(503, body=b"No picture")
                jpeg, age, unchanged = found
                return self.reply(200, "image/jpeg", jpeg, **{"X-Age": f"{age:.1f}", "X-Unchanged": f"{unchanged:.1f}"})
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
    try:
        windows = Windows()
        server = Server((address(), a.port), handler(key, windows.copies, Pictures(windows.picture), lambda: read_state(a.slots) if a.slots else {}))
        server.serve_forever()
    except OSError as error:
        with open(Path(a.data) / "couch-view.log", "a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {error}\n")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
