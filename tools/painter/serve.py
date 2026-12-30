"""Zone painter: serves the page, saves map folders, runs the build.

    python serve.py <maps folder> [--port 8770] [--install <mod folder> --slots <state.json>]
                    [--build <command> <arg> ...]

A map folder holds map.json, zones.png and optionally height.png (format in README.md).
--install copies a built map into one mod folder, where Mod Organizer finds it. It writes nowhere else in the mod
list, and refuses while a game, Mod Organizer or Wabbajack runs, or while the whole PC is claimed or queued for
(--slots, the game slot tool's state.json). It only replaces a map already installed there, whose one master is
Fallout4.esm, backs the folder up first and logs each install (<maps folder>/_backups).
--build must come last. The map folder is added to the command as its last argument.
"""
import argparse
import base64
import http.server
import json
import os
import re
import shutil
import struct
import subprocess
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def write_grey(path, side, values):
    """8-bit greyscale PNG, unfiltered rows."""
    rows = b"".join(b"\0" + values[y * side:(y + 1) * side] for y in range(side))
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def read_grey(path):
    """Reads what write_grey wrote."""
    with open(path, "rb") as f:
        data = f.read()
    side = struct.unpack(">I", data[16:20])[0]
    at, packed = 8, b""
    while at < len(data):
        size = struct.unpack(">I", data[at:at + 4])[0]
        if data[at + 4:at + 8] == b"IDAT":
            packed += data[at + 8:at + 8 + size]
        at += 12 + size
    rows = zlib.decompress(packed)
    if len(rows) != side * (side + 1) or any(rows[::side + 1]):
        raise ValueError("zones.png was not saved by the painter")
    return b"".join(rows[y * (side + 1) + 1:(y + 1) * (side + 1)] for y in range(side))


def check_height(png, side):
    if png[:8] != b"\x89PNG\r\n\x1a\n" or len(png) < 29:
        raise ValueError("The heightmap is not a PNG")
    width, height, depth, colour = struct.unpack(">IIBB", png[16:26])
    if (width, height, depth, colour) != (side, side, 16, 0):
        raise ValueError("The heightmap must be a 16-bit greyscale PNG, %d x %d" % (side, side))


def save(folder, body):
    meta, side = body["map"], body["map"]["cells"] * 32 + 1
    zones = base64.b64decode(body["zones"])
    if not 1 <= meta["cells"] <= 11 or len(zones) != side * side:
        raise ValueError("Map size and zones do not match")
    height = base64.b64decode(body["height"]) if body.get("height") else None
    if height:
        check_height(height, side)
    os.makedirs(folder, exist_ok=True)
    write_grey(os.path.join(folder, "zones.png"), side, zones)
    target = os.path.join(folder, "height.png")
    if height:
        with open(target, "wb") as f:
            f.write(height)
    elif os.path.exists(target):
        os.remove(target)
    with open(os.path.join(folder, "map.json"), "w") as f:
        json.dump(meta, f, indent=1)


def load(folder):
    with open(os.path.join(folder, "map.json")) as f:
        out = {"map": json.load(f), "height": None}
    out["zones"] = base64.b64encode(read_grey(os.path.join(folder, "zones.png"))).decode()
    target = os.path.join(folder, "height.png")
    if os.path.exists(target):
        with open(target, "rb") as f:
            out["height"] = base64.b64encode(f.read()).decode()
    return out


def running():
    """Names of the running programs, lower case."""
    listed = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace",
                            check=True)
    return {line.split('","')[0].strip('"').lower() for line in listed.stdout.splitlines() if line}


def blocked(programs, slots, now):
    """Why the mod list must not be written now, or None. Anything unreadable raises, which also refuses."""
    for start, why in (("fallout4", "A game is running (yours or a test copy)"), ("f4se_loader", "A game is starting"),
                       ("modorganizer", "Mod Organizer is open"), ("wabbajack", "Wabbajack is running (a compile)")):
        if any(name.startswith(start) for name in programs):
            return why
    with open(slots) as f:
        for claim in json.load(f)["claims"].values():
            held = not claim["waiting"] and not claim.get("hold")     # in use, even past its time
            if claim["pc"] and (claim["until"] > now or held):
                return "The whole PC is claimed or queued for by %s: %s" % (claim["who"], claim["what"])


def masters(plugin):
    """Masters named in a plugin's header."""
    with open(plugin, "rb") as f:
        head = f.read(24)
        data = f.read(struct.unpack_from("<I", head, 4)[0])
    if head[:4] != b"TES4":
        raise ValueError("Not a plugin: " + plugin)
    at, found = 0, []
    while at < len(data):
        kind, size = struct.unpack_from("<4sH", data, at)
        if kind == b"MAST":
            found.append(data[at + 6:at + 6 + size].rstrip(b"\0").decode("cp1252"))
        at += 6 + size
    return found


def install(folder, mod, slots, programs=running):
    """Copy a built map into the mod folder. Other maps already there stay."""
    why = blocked(programs(), slots, time.time())
    if why:
        raise ValueError(why + ". Nothing was installed; try again once it is over.")
    if not os.path.isdir(mod):
        raise ValueError("The mod folder is missing: " + mod)
    out = os.path.join(folder, "out")
    plugins = [n for n in os.listdir(out) if n.lower().endswith(".esp")] if os.path.isdir(out) else []
    if not plugins:
        raise ValueError("Build the map first")
    if not os.path.exists(os.path.join(mod, plugins[0])):
        raise ValueError(plugins[0] + " is not installed yet. The first install of a new map is Modlist Manager's.")
    if masters(os.path.join(out, plugins[0])) != ["Fallout4.esm"]:
        raise ValueError("The map needs more than Fallout4.esm (a DLC piece?). Ask Modlist Manager to install it.")
    backups = os.path.join(os.path.dirname(os.path.abspath(folder)), "_backups")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    shutil.copytree(mod, os.path.join(backups, stamp))
    for old in sorted(n for n in os.listdir(backups) if os.path.isdir(os.path.join(backups, n)))[:-3]:
        shutil.rmtree(os.path.join(backups, old))
    shutil.copytree(out, mod, dirs_exist_ok=True)
    with open(os.path.join(backups, "install.log"), "a") as f:
        f.write("%s installed %s from %s; the server copy of the list needs a sync\n" % (stamp, plugins[0], folder))
    return plugins[0]


def handler(maps, build, port, mod, slots):
    hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}

    class Handler(http.server.BaseHTTPRequestHandler):
        def send(self, code, data, kind="application/json"):
            if not isinstance(data, bytes):
                data = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def route(self):
            # Other web pages must not reach the build command: check the host, and the content type on posts.
            if self.headers.get("Host") not in hosts:
                raise PermissionError("Wrong host")
            if self.command == "POST" and self.headers.get("Content-Type") != "application/json":
                raise PermissionError("Wrong content type")
            if self.command == "GET" and self.path == "/":
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            if self.command == "GET" and self.path == "/maps":
                found = [n for n in os.listdir(maps) if os.path.exists(os.path.join(maps, n, "map.json"))]
                return self.send(200, {"maps": sorted(found), "canBuild": bool(build), "canInstall": bool(mod and slots)})
            kind, _, name = self.path.strip("/").partition("/")
            if not NAME.match(name):
                raise ValueError("Names are letters, digits, - and _")
            folder = os.path.join(maps, name)
            if self.command == "GET" and kind == "map":
                return self.send(200, load(folder))
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if kind == "map":
                save(folder, body)
                return self.send(200, {"saved": folder})
            if kind == "build" and build:
                done = subprocess.run(build + [folder], capture_output=True, text=True, errors="replace")
                return self.send(200, {"ok": done.returncode == 0, "log": (done.stdout + done.stderr)[-4000:]})
            if kind == "install" and mod and slots:
                return self.send(200, {"plugin": install(folder, mod, slots)})
            self.send(404, {"error": "Not found"})

        def handle_one(self):
            try:
                self.route()
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, struct.error, zlib.error) as e:
                self.send(400, {"error": str(e)})

        do_GET = do_POST = handle_one

        def log_message(self, *args):
            pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("maps")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--install", default="", help="the mod folder a built map is copied into")
    ap.add_argument("--slots", default="", help="the game slot tool's state.json; --install needs it")
    ap.add_argument("--build", nargs=argparse.REMAINDER, default=[])
    a = ap.parse_args()
    os.makedirs(a.maps, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler(a.maps, a.build, a.port, a.install, a.slots))
    print("Zone painter at http://127.0.0.1:%d" % a.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
