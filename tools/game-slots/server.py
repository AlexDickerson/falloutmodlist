"""Game slots on a Linux server, as seen from the PC. game.py uses it for claims made with --server; see SERVER.md.

The queue is on the PC, in server-state.json next to the PC's own state.json. It is apart from that on purpose: a copy of
game.py from before the server slots never sees these claims, so they can't block it or an install.
"""
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tarfile
import threading
import time
from datetime import datetime
from pathlib import Path

import own_list
from server_agent import patch_case

HERE = Path(__file__).resolve().parent
DEFAULTS = {
    "ssh": [],                  # the command that reaches the server, such as ["ssh", "-i", "<key file>", "<user>@<server>"]
    "folder": "",               # the agent's folder on the server
    "slots": 3,                 # measured: three copies hold 60 fps each
    "leave_out": [],            # mods that never go to the server, on top of the config's ui_mods
    "time_zone": "",            # TZ for the game, one that Linux and Windows both read, such as "EST5EDT"
    "upload_mb_per_second": 50, # gentle enough for tests that run on the PC meanwhile
}
# The library that AITestRunner needs and Wine lacks, taken from the PC's Windows.
LIBRARY = "msvcp140_atomic_wait.dll"
MOST_MINUTES = 45
PERSONAL = "(personal)"     # a mod with this in its name is for this PC's own game and never goes to the server


class ServerTrouble(Exception):
    """Exit code 1."""


class ServerNotNow(ServerTrouble):
    """Exit code 2."""


class SyncStopped(ServerNotNow):
    pass


@contextlib.contextmanager
def if_free(path):
    """Yields whether this program got the lock; the system lets go of it when a program dies."""
    with open(path, "a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def masters(path):
    """The plugins that a plugin needs, from its header. Nothing for a file that isn't one."""
    with open(path, "rb") as f:
        head = f.read(24)
        if len(head) < 24 or head[:4] != b"TES4":
            return []
        data, at, found = f.read(int.from_bytes(head[4:8], "little")), 0, []
    while at + 6 <= len(data):
        size = int.from_bytes(data[at + 4:at + 6], "little")
        if data[at:at + 4] == b"MAST":
            found.append(data[at + 6:at + 6 + size].split(b"\0")[0].decode("cp1252"))
        at += 6 + size
    return found


def layout(base, profile, spec, leave_out, library=None):
    """What the game folder holds beyond the plain game, as Mod Organizer shows it: {lower case path: (path, source, size, time)}
    and the text of plugins.txt."""
    base, profile = Path(base), Path(profile)
    for name in leave_out:
        if name in spec.get("replace", {}) or any(Path(f).name == name for f in spec.get("add", [])):
            raise ServerTrouble(f"{name} never goes to the server")
    on = set(own_list.enabled((profile / "modlist.txt").read_text(encoding="utf-8-sig")))
    personal = {name for name in on if PERSONAL in name.lower()}
    for name in [*spec.get("replace", {}), *(Path(f).name for f in spec.get("add", []))]:
        if PERSONAL in name.lower():
            raise ServerTrouble(f"{name} never goes to the server")
    changes = {**spec, "without": sorted(set(spec.get("without", [])) | (set(leave_out) & on) | personal)}
    layers, plugins = own_list.compose(base, profile, changes)
    found = {}
    for layer in [*layers, base / "overwrite"]:
        for folder, inner, names in os.walk(layer):
            inner[:] = [d for d in inner if not d.lower().endswith(".mohidden") and d != ".git"]
            for file in names:
                path = Path(folder) / file
                name = path.relative_to(layer).as_posix()
                low = name.lower()
                if low == "meta.ini" or low.endswith((".mohidden", ".pdb")) or ".save." in low or low.startswith("tools/") \
                        or layer == base / "overwrite" and low.endswith(".log"):
                    continue
                target = name[5:] if low.startswith("root/") else "Data/" + name
                stat = path.stat()
                found[target.lower()] = (target, str(path), stat.st_size, int(stat.st_mtime))
    private = {p.lower() for name in personal for p in own_list.plugins_in(base / "mods" / name)}
    for low, (target, source, *_) in found.items():
        if low.endswith((".esp", ".esm", ".esl")) and (needs := sorted(m for m in masters(source) if m.lower() in private)):
            raise ServerTrouble(f"{target} needs {', '.join(needs)}, from a mod that never goes to the server, so it can't go either")
    if library:
        stat = Path(library).stat()
        found[LIBRARY] = (LIBRARY, str(library), stat.st_size, int(stat.st_mtime))
    return found, plugins


def difference(wanted, holds):
    """What to upload and what to remove so that a tree that holds `holds` {path: [size, time]} holds `wanted`."""
    send = [w for low, w in wanted.items() if holds.get(low, (None,))[1:] != [w[2], w[3]]]
    remove = [entry[0] for low, entry in holds.items() if low not in wanted]
    return send, remove


class Remote:
    """Calls server_agent.py over SSH."""

    def __init__(self, ssh, folder, limit):
        self.ssh, self.folder, self.limit = ssh, folder, limit

    def command(self, *words):
        return [*self.ssh, " ".join(["python3", f"'{self.folder}/server_agent.py'", f"'{self.folder}'", *words])]

    def run(self, command, data, seconds=600):
        try:
            done = subprocess.run(command, input=data, capture_output=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            raise ServerTrouble("the server didn't answer in time") from None
        if done.returncode == 255:
            raise ServerNotNow(f"the server can't be reached: {done.stderr.decode(errors='replace').strip()[:200]}")
        if done.returncode:
            raise ServerTrouble(f"server: {done.stderr.decode(errors='replace').strip()[-400:]}")
        return done.stdout

    def call(self, what, **args):
        return json.loads(self.run(self.command(what), json.dumps(args).encode()) or b"{}")

    def upload(self, tree, files, check=lambda: None):
        """files: [(path on the server, source on this PC, size, time)]. One stream, no faster than the limit."""
        pipe = subprocess.Popen(self.command("receive", str(tree)), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        done, start = 0, time.time()
        try:
            with tarfile.open(fileobj=pipe.stdin, mode="w|", bufsize=1 << 20, format=tarfile.PAX_FORMAT) as tar:
                for target, source, _, mtime in files:
                    time.sleep(max(0, done / (self.limit * 1e6) - (time.time() - start)))
                    check()
                    info = tarfile.TarInfo(target)
                    try:
                        info.size, info.mtime, info.mode = os.path.getsize(source), mtime, 0o644
                    except FileNotFoundError:
                        if Path(source).parent.name.lower() == "overwrite" or "overwrite" in Path(source).parts:
                            continue        # the game on this PC writes and removes files there all the time
                        raise ServerTrouble(f"{source} is gone; are the mods being changed? Run the sync again") from None
                    with open(source, "rb") as f:
                        tar.addfile(info, Checked(f, check))
                    done += info.size
        except SyncStopped:
            pipe.kill()
            pipe.communicate()
            raise
        except BrokenPipeError:
            pass
        _, error = pipe.communicate()
        if pipe.returncode:
            raise ServerTrouble(f"the upload failed: {error.decode(errors='replace').strip()[-400:]}")
        return done

    def debugger(self, script):
        """Puts server_debug.py on the server, under a name of its contents, and starts it. -> the running ssh."""
        data = Path(script).read_bytes()
        file = f"{self.folder}/server_debug-{hashlib.sha256(data).hexdigest()[:8]}.py"
        self.run([*self.ssh, f"cat > '{file}.$$' && mv '{file}.$$' '{file}'"], data, seconds=60)
        return subprocess.Popen([*self.ssh, f"python3 '{file}' '{self.folder}'"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)

    def watcher(self, slot, fps, quality, seconds):
        """Starts server_grab.py on one copy's window -> the running ssh. It ends when its stdin closes."""
        line = f"timeout {seconds} python3 '{self.folder}/server_grab.py' '{self.folder}' {slot} {fps} {quality}"
        return subprocess.Popen([*self.ssh, line], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def picture(self, slot, settle):
        """One JPEG of the copy's window. A new grabber's first frames can be what was on the server's screen before,
        so it takes frames for `settle` seconds and keeps the last one."""
        pipe = self.watcher(slot, PICTURE_FPS, PICTURE_QUALITY, int(settle) + 60)
        frames = []

        def read():
            began = None
            while len(head := pipe.stdout.read(4)) == 4:
                size = struct.unpack("<I", head)[0]
                frame = pipe.stdout.read(size)
                if len(frame) != size:
                    return
                frames.append(frame)
                began = began or time.monotonic()
                if time.monotonic() - began >= settle and len(frames) >= PICTURE_FRAMES:
                    return

        reader = threading.Thread(target=read, daemon=True)
        try:
            reader.start()
            reader.join(settle + 40)        # the window may take FIND_SECONDS of server_grab.py to show
            late = reader.is_alive()
        finally:
            with contextlib.suppress(OSError):
                pipe.stdin.close()
            pipe.kill()
            pipe.wait()
        reader.join(5)
        if late or len(frames) < PICTURE_FRAMES:
            raise ServerTrouble("the server sent no picture; is the copy still running? `start` it first")
        return frames[-1]

    def collect(self, slot, to):
        data = self.run(self.command("collect"), json.dumps({"slot": slot}).encode())
        unpack(data, to)


class Checked:
    """A file that looks, while it is read, whether to stop: the large archives take a while."""

    def __init__(self, file, check):
        self.file, self.check = file, check

    def read(self, size=-1):
        self.check()
        return self.file.read(size)


def unpack(data, to):
    """The agent's tar of logs. Only plain files, by their names alone."""
    import io
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|") as tar:
        for member in tar:
            if member.isfile():
                with tar.extractfile(member) as source:
                    (Path(to) / Path(member.name).name).write_bytes(source.read())


PASS_MINUTES = 10
PICTURE_FPS, PICTURE_QUALITY, PICTURE_FRAMES = 4, 95, 8


def still_waits(claims, claim):
    """Whether a claim that this one went ahead of is still in the queue."""
    return any(claims.get(n, {}).get("waiting") for n in claim.get("passed", ()))


def queue_block(ahead, claims, passed, free, slots, now, minutes, pass_minutes):
    """The queue of the PC's slots and of the server's. Returns (the claim that goes first, or None, and those gone ahead of).

    A smaller claim may use free slots ahead of one that can't start with them. That goes on for pass_minutes from the first time,
    and after that only for a claim whose booking is over before the passed one could start anyway, so it isn't kept waiting for
    ever. Whoever went ahead can't renew past that booking while the other one still waits. ahead: [(name, claim)], waiting, older.
    slots: how many the new claim wants, None if it may not go ahead of anyone."""
    names = []
    for name, c in ahead:
        wants = c.get("wants")          # a claim of an older version of this tool doesn't say, so nobody goes ahead of it
        if not wants or slots is None or slots > free or wants <= free:
            return c, []
        if now - passed.get(name, now) >= pass_minutes * 60:
            ends = sorted(o["until"] for o in claims.values() if not o["waiting"] for _ in o["slots"])
            short = wants - free
            if short > len(ends) or now + minutes * 60 > ends[short - 1]:
                return c, []
        names.append(name)
    return None, names


class ServerSlots:
    def __init__(self, slots, remote=None, clock=time.time, sleep=time.sleep):
        """slots: the PC's Slots, for its folder, config, lock and installed list."""
        self.pc, self.folder, self.clock, self.sleep = slots, slots.folder, clock, sleep
        if "server" not in slots.c:
            raise ServerTrouble("config.json has no \"server\", so there are no server slots; see SERVER.md")
        self.c = {**DEFAULTS, **slots.c["server"]}
        self.remote = remote or Remote(self.c["ssh"], self.c["folder"], self.c["upload_mb_per_second"])
        self.leave_out = [*self.c["leave_out"], *slots.c["ui_mods"]]
        self.profile = Path(slots.c["manager"]).parent / "profiles" / slots.c["profile"]

    # ------------------------------------------------------------ claims
    @contextlib.contextmanager
    def state(self):
        from game import locked, patiently
        self.folder.mkdir(parents=True, exist_ok=True)
        file = self.folder / "server-state.json"
        with locked(self.folder / "server-lock"):
            s = json.loads(patiently(lambda: file.read_text(encoding="utf-8"))) if file.exists() else {"claims": {}, "stop": []}
            s.setdefault("passed", {})
            now = self.clock()
            for name, c in list(s["claims"].items()):
                if c["until"] <= now:
                    s["stop"] += c["slots"]         # its games are ended by the next one who reaches the server
                    del s["claims"][name]
            s["passed"] = {n: at for n, at in s["passed"].items() if n in s["claims"]}
            yield s
            temp = file.with_suffix(".tmp")
            temp.write_text(json.dumps(s, indent=1), encoding="utf-8")
            patiently(lambda: os.replace(temp, file))

    def has(self, name):
        with self.state() as s:
            return name in s["claims"]

    def claim_of(self, s, name):
        claim = s["claims"].get(name)
        if not claim or claim["waiting"]:
            raise ServerTrouble(f"there is no claim {name}; it was released or it ran out")
        return claim

    def note(self, event, name, claim, **more):
        """Into the PC's claims.log, marked, so that tests that went to the server can be counted."""
        self.pc.note(event, name, {**claim, "pc": False}, server=True, **more)

    def build(self):
        """What the server holds, or why it can't be used."""
        build = self.remote.call("info")["build"]
        if not build:
            raise ServerNotNow("the server holds no complete mod list; run `python game.py server-sync`")
        here = self.pc.installed({})["version"]
        if build["installed"]["version"] != here:
            raise ServerNotNow(f"the server holds version {build['installed']['version']} and the PC {here}; run `python game.py server-sync`")
        return build

    def claim(self, who, what, slots=1, minutes=20, wait=0, changes=None):
        if not 1 <= slots <= self.c["slots"]:
            raise ServerTrouble(f"there are {self.c['slots']} server slots")
        if not 0 < minutes <= MOST_MINUTES:
            raise ServerTrouble(f"a slot can be claimed for at most {MOST_MINUTES} minutes at a time")
        if changes:
            self.wanted(changes)        # says now if the list can't work
        self.build()
        name, since, deadline = "s" + secrets.token_hex(3), self.clock(), self.clock() + wait * 60
        while self.syncing():
            if self.clock() >= deadline:
                raise ServerNotNow("the server's mod list is being brought up to date")
            self.sleep(5)
        while True:
            with self.state() as s:
                s["claims"].pop(name, None)
                taken = {n for c in s["claims"].values() if not c["waiting"] for n in c["slots"]}
                free = [n for n in range(1, self.c["slots"] + 1) if n not in taken]
                ahead = [(n, c) for n, c in s["claims"].items() if c["waiting"] and c["since"] < since]
                first, passed = queue_block(ahead, s["claims"], s["passed"], len(free), slots, self.clock(), minutes,
                                            self.pc.c.get("pass_minutes", PASS_MINUTES))
                why = f"{first['who']} is ahead in the queue: {first['what']}" if first else \
                    f"only {len(free)} of {self.c['slots']} server slots are free" if len(free) < slots else None
                entry = {"who": who, "what": what, "slots": [] if why else free[:slots], "waiting": bool(why), "since": since,
                         "until": self.clock() + minutes * 60, "changes": changes or {}, "wants": slots}
                if not why:
                    if passed:
                        for other in passed:
                            s["passed"].setdefault(other, self.clock())
                        entry |= {"passed": passed, "booked": entry["until"]}
                    s["claims"][name] = entry
                    self.note("got", name, entry, waited=round(self.clock() - since))
                    s["stop"] = [n for n in s["stop"] if n not in entry["slots"]]
                elif self.clock() < deadline:
                    s["claims"][name] = entry | {"until": self.clock() + 30, "why": why}
            if not why:
                self.remote.call("stop", slots=entry["slots"], wait=False)     # whatever an earlier claim left there
                return name, entry
            if self.clock() >= deadline:
                self.note("refused", name, entry, why=why, waited=round(self.clock() - since))
                raise ServerNotNow(why)
            self.sleep(5)

    def renew(self, name, minutes):
        if not 0 < minutes <= MOST_MINUTES:
            raise ServerTrouble(f"a slot can be claimed for at most {MOST_MINUTES} minutes at a time")
        with self.state() as s:
            claim = self.claim_of(s, name)
            until = self.clock() + minutes * 60
            claim["until"] = min(until, claim["booked"]) if still_waits(s["claims"], claim) else until

    def keep(self, name):
        """A running test keeps its claim."""
        with self.state() as s:
            claim = self.claim_of(s, name)
            claim["until"] = max(claim["until"], self.clock() + 180)
            return claim

    def release(self, name):
        with self.state() as s:
            claim = s["claims"].pop(name, None)
        if claim:
            self.note("released", name, claim)
        if claim and claim["slots"]:
            self.remote.call("stop", slots=claim["slots"], wait=False)
        return bool(claim)

    def stop_all(self):
        with self.state() as s:
            s["claims"] = {}
        self.remote.call("stop", slots=list(range(1, self.c["slots"] + 1)), wait=False)

    def status(self):
        with self.state() as s:
            claims = [{"claim": k, **c, "until": datetime.fromtimestamp(c["until"]).strftime("%H:%M")} for k, c in s["claims"].items()]
        try:
            info = self.remote.call("info")
            server = {"version": (info["build"] or {}).get("installed", {}).get("version"), "running": info["running"],
                      "free_memory_mb": info["free_mb"], "disk_free_mb": info["disk_free_mb"], "graphics": info["graphics"]}
        except ServerTrouble as error:
            server = {"error": str(error)}
        failed = self.folder / "server-sync-error"
        if failed.exists():
            server["sync_failed"] = failed.read_text(encoding="utf-8")
        return {"slots": self.c["slots"], "claims": claims, **server}

    # ------------------------------------------------------------ the mod list
    def library(self):
        return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / LIBRARY

    def wanted(self, changes):
        library = self.library()
        try:
            return layout(self.pc.c["manager"] and Path(self.pc.c["manager"]).parent, self.profile, changes, self.leave_out,
                          library if library.exists() else None)
        except (own_list.BadSpec, OSError) as error:
            raise ServerTrouble(f"the list can't be used: {error}") from None

    def settings(self, changes):
        """The game's .ini files with the claim's values."""
        found = {}
        for name, target in (("fallout4.ini", "Fallout4.ini"), ("fallout4custom.ini", "Fallout4Custom.ini"), ("fallout4prefs.ini", "Fallout4Prefs.ini")):
            if (self.profile / name).is_file():
                text = (self.profile / name).read_text(encoding="cp1252", errors="replace")
                values = {k.lower(): v for k, v in changes.get("ini", {}).items()}.get(name)
                found[target] = own_list.with_values(text, values) if values else text
        return found

    def syncing(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        with if_free(self.folder / "server-sync-lock") as free:
            return not free

    def stop_sync(self, seconds=60):
        """Ends a running sync, so that an install can change the mods. True once none runs."""
        if not self.syncing():
            return True
        (self.folder / "server-sync.stop").touch()
        for _ in range(seconds * 4):
            if not self.syncing():
                return True
            self.sleep(0.25)
        return False

    def check_stop(self):
        if (self.folder / "server-sync.stop").exists():
            raise SyncStopped("the sync was stopped; run it again when the mods are no longer changing")

    def sync(self, say=print, wait_minutes=MOST_MINUTES):
        """Brings the server's base tree up to the installed list. Only reads on this PC. One at a time, and stop_sync() ends it."""
        self.folder.mkdir(parents=True, exist_ok=True)
        with if_free(self.folder / "server-sync-lock") as free:
            if not free:
                raise ServerNotNow("a sync is running already")
            (self.folder / "server-sync.stop").unlink(missing_ok=True)
            failed = self.folder / "server-sync-error"      # for status: a sync in the background has nobody to tell
            try:
                version = self.bring_up_to_date(say, wait_minutes)
                failed.unlink(missing_ok=True)
                return version
            except SyncStopped:
                raise
            except Exception as error:
                failed.write_text(f"{datetime.now().isoformat(timespec='seconds')} {error}", encoding="utf-8")
                raise
            finally:
                (self.folder / "server-sync.stop").unlink(missing_ok=True)

    def bring_up_to_date(self, say, wait_minutes):
        began = self.clock()
        while running := self.remote.call("info")["running"]:     # new claims already wait
            if self.clock() - began > wait_minutes * 60:
                raise ServerNotNow(f"copies {running} still run on the server")
            self.check_stop()
            self.sleep(10)
        installed = self.pc.installed({})
        self.check_stop()
        wanted, _ = self.wanted({})
        self.check_stop()
        listing = self.remote.call("listing")
        spelled = {name.lower(): name.rsplit("/", 1)[-1] for name in [*listing["folders"], *listing["files"]]}
        on_server = {name.lower(): [name, *found] for name, found in listing["files"].items()}
        info = self.remote.call("info")
        written = set(info["written"])       # what earlier syncs wrote
        holds = {low: on_server[low] for low in written if low in on_server}
        holds |= {low: on_server[low] for low in wanted if low in on_server}
        send, remove = difference(wanted, holds)
        send = [(patch_case(spelled, target), source, size, mtime) for target, source, size, mtime in send]
        size = sum(f[2] for f in send)
        free = info["disk_free_mb"] * 1048576
        if size > free:
            raise ServerTrouble(f"{size / 1e9:.1f} GB to send and only {free / 1e9:.1f} GB free on the server")
        say(f"{len(send)} files to send ({size / 1e9:.2f} GB), {len(remove)} to remove")
        self.check_stop()
        self.remote.call("sync_begin", remove=remove, adding=sorted(wanted))
        if send:
            self.remote.upload("base", send, self.check_stop)
        # The record holds the list's version from before the copy. A change meanwhile makes it differ, and the next claim says so.
        self.remote.call("sync_commit", written=sorted(wanted), build={"installed": installed, "at": datetime.now().isoformat(timespec="seconds")})
        say(f"the server holds version {installed['version']}, after {self.clock() - began:.0f} s")
        return installed["version"]

    # ------------------------------------------------------------ tests
    def start_copies(self, name, plans, env, draw_every, minutes, say=print):
        claim = self.keep(name)
        slots, changes = claim["slots"], claim["changes"]
        if len(plans) > len(slots):
            raise ServerTrouble(f"{len(plans)} plans, but the claim has {len(slots)} slots")
        slots = slots[: len(plans)]
        build = self.build()
        wanted, plugins = self.wanted(changes)
        base, _ = self.wanted({}) if changes else (wanted, None)
        listing = self.remote.call("listing")
        spelled = {n.lower(): n.rsplit("/", 1)[-1] for n in [*listing["folders"], *listing["files"]]}
        on_server = {n.lower(): n for n in listing["files"]}
        send = [(patch_case(spelled, t), source, size, mtime) for low, (t, source, size, mtime) in wanted.items()
                if base.get(low, (None,) * 4)[1:] != (source, size, mtime)]
        written = set(self.remote.call("info")["written"])
        remove = [on_server[low] for low in written - set(wanted) if low in on_server]
        if self.c["time_zone"]:
            env = {"TZ": self.c["time_zone"], **env}
        for n, plan in zip(slots, plans):
            self.keep(name)
            self.remote.call("prepare", slot=n, remove=remove)
            if send:
                self.remote.upload(n, send)
            self.remote.call("start", slot=n, plan=plan, plugins=plugins, ini=self.settings(changes), env=env,
                             draw_every=draw_every, minutes=minutes)
        return slots

    def watch(self, name, slots, until, load=None, max_minutes=60):
        """Until each copy is where it should be. Returns {slot: what went wrong}."""
        began, open_slots, problems = self.clock(), set(slots), {}
        while open_slots:
            self.keep(name)
            answer = self.remote.call("poll", slots=sorted(open_slots))
            for n in sorted(open_slots):
                found = answer["slots"][str(n)]
                state = found["states"]
                if until == "ready" and "ready" in state and not found["over"]:
                    open_slots.discard(n)
                elif found["over"]:
                    open_slots.discard(n)
                    if not state or state[-1] != until:
                        problems[n] = found["why"] or (state[-1] if state else "the game closed or crashed before the end")
                elif found["quiet"] is not None and found["quiet"] > self.pc.c["quiet_minutes"] * 60 and until == "finished":
                    self.remote.call("stop", slots=[n], wait=False)
                    open_slots.discard(n)
                    problems[n] = f"recorded nothing for {self.pc.c['quiet_minutes']} minutes, so it was stopped"
                if load and found["pid"]:
                    percent, used, total = answer["graphics"].split(",")
                    load.write(f"{datetime.now():%H:%M:%S},{found['pid']},0,{found['rss_mb']},0,{answer['free_mb']},{percent},{used},{total}\n")
            if load:
                load.flush()
            if self.clock() - began > max_minutes * 60:
                raise ServerTrouble(f"not finished after {max_minutes:g} minutes")
            if open_slots:
                self.sleep(5)
        return problems

    def run(self, name, plan, out, draw_every=1, max_minutes=60, env=None):
        plan, out = Path(plan), Path(out)
        files = sorted(plan.glob("plan-*.txt"), key=lambda f: int(re.search(r"\d+", f.stem)[0])) if plan.is_dir() else [plan]
        if not files:
            raise ServerTrouble(f"no plan-1.txt in {plan}")
        if out.exists():
            raise ServerTrouble(f"{out} already exists; give each session its own folder")
        plans = [f.read_text(encoding="utf-8") for f in files]
        changes = self.keep(name)["changes"]
        out.mkdir(parents=True)
        installed = self.build()["installed"]
        if changes:
            installed = {"version": own_list.version(installed["version"], changes), "installed": installed["version"],
                         "changes": changes, "files": installed["files"]}
        (out / "installed.json").write_text(json.dumps(installed, indent=1), encoding="utf-8")
        for i, text in enumerate(plans, 1):
            (out / f"copy-{i}").mkdir()
            (out / f"copy-{i}" / "plan.txt").write_text(text, encoding="utf-8", newline="\n")
        slots, finished = [], False
        try:
            slots = self.start_copies(name, plans, env or {}, draw_every, max_minutes)
            with open(out / "load.csv", "w", encoding="utf-8") as load:
                load.write("time,pid,cpu_seconds,working_set_mb,private_mb,free_ram_mb,gpu_percent,vram_mb,vram_total_mb\n")
                problems = self.watch(name, slots, "finished", load, max_minutes)
            finished = True
        finally:
            if slots and not finished:
                self.remote.call("stop", slots=slots, wait=False)
            for i, n in enumerate(slots, 1):        # also what a stopped run got to
                self.remote.collect(n, out / f"copy-{i}")
        return [f"copy {i}: {problems[n]}" for i, n in enumerate(slots, 1) if n in problems], installed["version"]

    def start(self, name, visit, env=None, minutes=MOST_MINUTES):
        count = len(self.keep(name)["slots"])
        plan = f"visit coc {visit}\n" + "".join(f"quiet {plugin} {quest}\n" for plugin, quest in self.pc.c["quiet"])
        slots = self.start_copies(name, [plan] * count, env or {}, 1, minutes)
        problems = self.watch(name, slots, "ready", max_minutes=self.pc.c["ready_minutes"])
        if problems:
            self.remote.call("stop", slots=slots, wait=False)
        return [f"copy {i}: {problems[n]}" for i, n in enumerate(slots, 1) if n in problems]

    def send(self, name, commands, copy=1, seconds=60):
        slots = self.keep(name)["slots"]
        if not 1 <= copy <= len(slots):
            raise ServerTrouble(f"copy {copy} of this claim isn't running")
        return self.remote.call("send", slot=slots[copy - 1], commands=commands, seconds=seconds * len(commands))

    def debug(self, name, request, copy=1, say=print, every=2):
        """One request to the debugger of one of the claim's copies. While it runs, the server hears from us; it takes
        its breakpoint out as soon as it doesn't."""
        slots = self.keep(name)["slots"]
        if not 1 <= copy <= len(slots):
            raise ServerTrouble(f"the claim has no copy {copy}")
        pipe = self.remote.debugger(HERE / "server_debug.py")
        over, lost = threading.Event(), []

        def tell(data):
            pipe.stdin.write(data)
            pipe.stdin.flush()

        def alive():
            try:
                count = 0
                while not over.wait(every):
                    tell(b"\n")
                    count += 1
                    if count % 15 == 0:
                        self.keep(name)         # the claim stays ours while we wait, or the waiting ends
            except (OSError, ValueError):
                pass                            # the other side has ended
            except ServerTrouble as error:
                lost.append(error)
                with contextlib.suppress(OSError):
                    pipe.stdin.close()

        sign = threading.Thread(target=alive, daemon=True)
        try:
            tell(json.dumps({**request, "slot": slots[copy - 1]}).encode() + b"\n")
            sign.start()
            for line in iter(pipe.stdout.readline, b""):
                answer = json.loads(line)
                if "armed" in answer:
                    a = answer["armed"]
                    say(f"Breakpoint set at {a['at']} ({a['threads']} threads held). Waiting up to {a['seconds']:g} s; "
                        "make the game do what calls it now.")
                elif "error" in answer:
                    raise ServerTrouble(f"debugger: {answer['error']}")
                else:
                    if lost:
                        raise lost[0]
                    return answer["done"]
            error = pipe.stderr.read().decode(errors="replace").strip()
            raise ServerTrouble(f"the debugger ended without an answer: {error[-400:] or 'no message'}")
        finally:
            over.set()
            with contextlib.suppress(OSError, ValueError):
                pipe.stdin.close()              # also after Ctrl+C: the server takes the breakpoint out at once
            try:
                pipe.wait(30)
            except subprocess.TimeoutExpired:
                pipe.kill()

    def picture(self, name, copy=1, settle=4):
        """What one of the claim's copies shows now -> (claim, slot, JPEG)."""
        claim = self.keep(name)
        slots = claim["slots"]
        if not 1 <= copy <= len(slots):
            raise ServerTrouble(f"the claim has no copy {copy}")
        return claim, slots[copy - 1], self.remote.picture(slots[copy - 1], settle)

    def stop(self, name, out=None):
        slots = self.keep(name)["slots"]
        self.remote.call("stop", slots=slots)
        if out:
            for i, n in enumerate(slots, 1):
                to = Path(out) / f"copy-{i}"
                to.mkdir(parents=True, exist_ok=True)
                self.remote.collect(n, to)


def sync_in_background(folder):
    """Starts `game.py server-sync` on its own, with its output in server-sync.log. Never an error to the caller."""
    command = [sys.executable, str(HERE / "game.py"), "--state", str(folder), "server-sync"]
    with open(Path(folder) / "server-sync.log", "ab") as log:
        options = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "cwd": str(HERE)}
        if os.name != "nt":
            subprocess.Popen(command, start_new_session=True, **options)
            return
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        try:        # out of the terminal's job, which may end with the installer
            subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
        except PermissionError:
            subprocess.Popen(command, creationflags=flags, **options)


def install_agent(server):
    """Puts this folder's server_agent.py and server_grab.py, the couch view's pictures, on the server."""
    r = server.remote
    for name in ("server_agent.py", "server_grab.py"):
        r.run([*r.ssh, f"cat > '{r.folder}/{name}'"], (HERE / name).read_bytes())
