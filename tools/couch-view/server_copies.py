"""The test copies on the Linux server, for couch_view.py: who has each slot, and its picture over SSH.

Reads the slot tool's config.json and server-state.json, never asks the server for them, and starts ssh only while a browser
looks at a claimed slot. A copy's number here is minus its slot, so that it can't be taken for a process on the PC.
See ../game-slots/server_grab.py for the other end."""
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

FPS, QUALITY = 10, 70
RETRY = 10          # seconds before a slot without a picture is asked again
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def load(file):
    for _ in range(3):
        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            time.sleep(0.05)
    return {}


def frames(pipe):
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


class Servers:
    def __init__(self, folder, popen=subprocess.Popen, clock=time.time):
        """folder: the slot tool's, or None."""
        self.folder, self.popen, self.clock = folder and Path(folder), popen, clock
        self.failed = {}

    def config(self):
        return load(self.folder / "config.json").get("server") if self.folder else None

    def claimed(self):
        """{slot: claim} of the claims that have a slot."""
        if not self.config():
            return {}
        claims = load(self.folder / "server-state.json").get("claims", {})
        return {n: {**c, "claim": name} for name, c in claims.items()
                if not c.get("waiting") and c.get("until", 0) > self.clock() for n in c.get("slots", [])}

    def status(self, claim):
        """What the dashboard says under a PC copy, for a claim on the server: the check at work, since and until when, and
        the list. Words come from the slot tool's watch.py, which its folder holds."""
        seen = load(self.folder / "watch.json").get("seen", {}).get(claim["claim"], {})
        found = {"step": "In use", "began": seen.get("began", claim.get("since")), "unsure": seen.get("unsure", True),
                 "until": claim.get("until"), "mods": None}
        try:
            if str(self.folder) not in sys.path:
                sys.path.append(str(self.folder))
            import watch
            step = watch.check_step(self.folder / "steps" / f"{claim['claim']}.json")
            found["mods"] = watch.own_list(claim.get("changes"))
            if step:
                found["step"] = step["text"]
        except (ImportError, OSError, KeyError, TypeError, AttributeError, ValueError):
            pass        # an older slot tool, or a file in another shape: the tile still has its picture and names
        return found

    def copies(self):
        """Like couch_view.labels() gives for the PC's, with the status."""
        try:
            return [{"pid": -n, "slot": -n, "who": c["who"], "what": c["what"], **self.status(c)} for n, c in sorted(self.claimed().items())]
        except (KeyError, TypeError, AttributeError, ValueError):
            return []       # a file in a shape of another version must not take the PC's pictures with it

    def source(self, number, limit=0):
        """(pictures, stop) of the copy -slot, or None. The picture always has the game's own size."""
        slot, config = -number, self.config()
        if slot not in self.claimed() or self.clock() - self.failed.get(slot, -RETRY) < RETRY:
            return None
        folder = config["folder"]
        command = f"exec python3 '{folder}/server_grab.py' '{folder}' {slot} {FPS} {QUALITY}"
        ssh = self.popen([*config["ssh"], command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         creationflags=NO_WINDOW)
        stopped = []

        def pictures():
            got = False
            for jpeg in frames(ssh.stdout):
                got = True
                yield jpeg
            if not got and not stopped:
                self.failed[slot] = self.clock()

        def stop():
            stopped.append(True)
            try:
                ssh.stdin.close()       # the grabber ends by itself when this closes
                ssh.wait(3)
            except (OSError, subprocess.TimeoutExpired):
                ssh.kill()
                ssh.wait()

        return pictures(), stop

    def or_else(self, local):
        """A source for Pictures that takes the server's copies itself and hands the others to `local`."""
        return lambda pid, limit: self.source(pid, limit) if pid < 0 else local(pid, limit)
