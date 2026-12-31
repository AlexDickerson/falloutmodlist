"""Shares Alex's PC between threads that test in the real game. See README.md.

python game.py status
python game.py claim --as "Thread title" --for "what" [--slots 2 [--list changes.json] | --pc --install|--in-turn|--playing] [--minutes 20] [--wait 15] [--within 8]
python game.py run <claim> --plan plan.txt --out results\\name [--draw-every 0]
python game.py start <claim> --visit DebugRange        then: send <claim> "player.getav health", stop <claim>
python game.py renew <claim> [--minutes 20]
python game.py release <claim>
python game.py stop-all
python game.py claim ... --server          a copy on the Linux server instead, then run, start, send, stop and release as above
python game.py picture <claim> --out name.jpg [--note "what to look at"]    what a server copy shows, into the owner's review
python game.py debug <claim> [--copy N] break|read|detach ...    look inside a server copy's game; see SERVER.md
python game.py server-sync [--background|--stop]   brings the server's mod list up to the installed one; see SERVER.md

Exit code 0: done. 1: it went wrong. 2: not now, because someone else has the PC.
"""
import argparse
import contextlib
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import threading
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import own_list
import server
from pc import PC, Process

HERE = Path(__file__).resolve().parent
GAME, MANAGER, LOADER = "fallout4", "modorganizer", "f4se_loader"
BUSY = {GAME: "Fallout 4", MANAGER: "Mod Organizer", "wabbajack": "Wabbajack", "wabbajack-cli": "Wabbajack"}

DEFAULTS = {
    # Not "slots": config.json sets that to 0, so that a copy of this tool from before 2026-12-28, in a thread's old clone,
    # gets no new claim ("there are 0 slots"). Those could stop everyone's tests.
    "copies": 4,                # a fifth copy runs, but then all of them drop to about 30 fps at times
    "profile": "AI Tests",      # Mod Organizer's profile for tests, never the one that is played
    "played_profile": "New Features",
    "python": "",               # pythonw.exe for the host; empty: the one next to the Python that runs this
    "usvfs": "",                # usvfs_x64.dll for copies with their own list; empty: Mod Organizer's
    "ui_mods": ["PrismaUI F4"], # what --no-ui leaves out: our panels stay off without it, and it slows the game down
    "without_manager": False,   # start every copy as if it had a list of its own, so that Mod Organizer isn't needed
    "keep_minutes": 3,          # how long a copy that check.py is done with stays open for the next one
    "outside_job": False,       # only with Alex's yes: start Mod Organizer even from a terminal that keeps its programs in
    "stagger": 15,              # seconds between one copy running and the next start
    "pause": 75,                # seconds after Mod Organizer closed; it crashed once when started again after 11
    "quiet_minutes": 7,         # a game that records nothing for this long is stuck
    "ready_minutes": 6,         # until a game started with a visit has to be ready
    "gap_minutes": 3,           # what still fills the gap before an install when the last test ahead of it is over gets this long
    "idle_minutes": 10,         # a copy without a command for this long is taken back, but only while someone waits
    "pass_minutes": server.PASS_MINUTES,      # how long smaller claims may use the free slots ahead of one that can't start
    "free_mb": 3000,            # with less free memory than this, tests stop
    "quiet": [["SKKFastStartNewGame.esp", "1ED3"], ["IronManQuickStart.esp", "800"]],   # quests that take over a new game
}
LISTS = ("modlist.txt", "plugins.txt", "loadorder.txt")
MOST_SLOT_MINUTES, MOST_PC_MINUTES = 45, 120
STEP_MINUTES = 5            # a test that works in steps needs at least this long a gap: the start takes one minute or two
EMPTY = {"claims": {}, "games": {}, "requests": {}, "failed": {}, "withdrawn": {}, "cut": {}, "ending": [], "host": None, "manager": None, "loader": 0, "own_requests": {}, "started": 0, "closed": 0, "restore": None,
         "unsynced": False, "idle": {}, "passed": {}, "over": {}}


class NotNow(Exception):
    """Someone else has the PC. Exit code 2."""


class Trouble(Exception):
    """Exit code 1."""


class Cut(Trouble):
    """A test that filled the gap before an install, and was ended for it. Nothing is wrong with it. Exit code 2."""


def ahead_of_install(claims):
    """The claims that an install has to wait out. Not those that fill the gap or give their copy back after the current step."""
    return [c for c in claims if not (c["waiting"] or c["pc"] or c.get("fills") or c.get("steps"))]


def waits_for_install(claim):
    """A claim for the whole PC that goes before all tests. One made `in_turn` waits behind those that asked before it."""
    return claim["pc"] and claim["waiting"] and not claim.get("in_turn")


def held_for(claims):
    """Why free copies aren't given out while someone waits for the whole PC, in words, or None."""
    install = min((c for c in claims if waits_for_install(c)), key=lambda c: c["since"], default=None)
    running = [c for c in claims if c["slots"] and not c["waiting"]]
    if not install or not running:
        return None
    ahead = ahead_of_install(claims)
    slots = sorted(n for c in ahead or running for n in c["slots"])
    text = f"held for {install['who']} ({install['what']}), who waits for the whole PC: slot{'s' if len(slots) > 1 else ''} {', '.join(map(str, slots))} "
    if not ahead:
        return text + "should be free in a few minutes"
    end = datetime.fromtimestamp(max(c["until"] for c in ahead))
    return text + f"booked until {f'{end:%I:%M %p}'.lstrip('0')}. Tests that are over before that can still start"


def patiently(action, sleep=time.sleep):
    """Windows can refuse a file for a moment while another program, such as a virus scanner, looks at it. Tries for five seconds."""
    for _ in range(20):
        try:
            return action()
        except PermissionError:
            sleep(0.25)
    return action()


held = threading.local()


@contextlib.contextmanager
def locked(path):
    """One program at a time. Windows lets go by itself when a program dies."""
    if getattr(held, "here", False):
        raise Trouble("this program holds the lock already and would wait for itself: don't call the slot tool inside `with slots.state()`")
    held.here = True
    try:
        with only_one(path):
            yield
    finally:
        held.here = False


@contextlib.contextmanager
def only_one(path):
    with open(path, "a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            # Windows itself would try only once a second, and with many calls at a time some then never get their turn.
            deadline = time.monotonic() + 600       # the lock of a program that was ended has taken three minutes to come free
            while True:
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise Trouble("another call of this tool holds the lock and doesn't finish") from None
                    time.sleep(random.uniform(0.01, 0.06))
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


def running(record, processes):
    """The process that was written down as [pid, started], if it still runs."""
    return next((p for p in processes if record and [p.pid, p.started] == list(record[:2])), None)


# Codex may use free slots on the PC for one night (the owner, 2026-12-31 UTC), until the install round at 5:00 ET.
# After this time it is refused on the PC again, with nothing to switch off.
CODEX_PC_UNTIL = datetime(2026, 12, 31, 10, tzinfo=timezone.utc).timestamp()
CODEX_PC_MINUTES = 15       # one claim, however it is renewed while it runs


def is_codex(who):
    """By the name alone: it catches a forgotten --server, also from check.py."""
    return who.lower().startswith("codex")


class Slots:
    def __init__(self, folder, config, pc=None, clock=time.time, sleep=time.sleep):
        self.folder, self.c, self.pc, self.clock, self.sleep = Path(os.path.abspath(folder)), {**DEFAULTS, **config}, pc or PC(), clock, sleep
        self.tests = Path(self.c["logs"]) / "AITests"
        # What makes the list of this program's claims its own, see own_list.compose. {}: nothing, but without Mod Organizer.
        self.usual = {} if self.c["without_manager"] else None
        self.changes = self.usual

    # ------------------------------------------------------------ state
    @contextlib.contextmanager
    def state(self):
        """The shared state and the processes, tidied up. Changes are saved."""
        self.folder.mkdir(parents=True, exist_ok=True)
        file = self.folder / "state.json"
        with locked(self.folder / "lock"):
            s = {**json.loads(json.dumps(EMPTY)), **(json.loads(patiently(lambda: file.read_text(encoding="utf-8"))) if file.exists() else {})}
            processes = self.pc.processes({*BUSY, LOADER, "python", "pythonw"})
            self.tidy(s, processes)
            yield s, processes
            temp = file.with_suffix(".tmp")
            temp.write_text(json.dumps(s, indent=1), encoding="utf-8")
            patiently(lambda: os.replace(temp, file))

    def tidy(self, s, processes):
        now = self.clock()
        install = any(waits_for_install(c) and c["until"] > now for c in s["claims"].values())
        ahead = ahead_of_install(c for c in s["claims"].values() if c["until"] > now)
        for c in s["claims"].values():
            if c.get("fills") and not install:
                del c["fills"]                  # the install was called off, so this is a claim like any other
            elif c.get("fills") and not ahead:  # the install only waits for these now
                c["fills"] = min(c["fills"], now + self.c["gap_minutes"] * 60)
                c["until"] = min(c["until"], c["fills"])
        s["cut"] = {n: until for n, until in s["cut"].items() if until > now} | {n: now + 3600 for n, c in s["claims"].items() if c.get("fills") and c["until"] <= now}
        s["idle"] = {n: until for n, until in s["idle"].items() if until > now}
        if any(c["waiting"] and c["until"] > now for c in s["claims"].values()):
            for n, c in list(s["claims"].items()):
                if not (c["waiting"] or c["pc"]) and c.get("active") and c["until"] > now and \
                        (quiet := now - self.last_used(c)) > self.c["idle_minutes"] * 60:
                    del s["claims"][n]
                    s["idle"][n] = now + 3600
                    self.note("idle", n, c, quiet=round(quiet))
        s["over"] = {n: until for n, until in s["over"].items() if until > now}
        for n, c in s["claims"].items():
            if c["until"] <= now and not (c["pc"] and not c["waiting"] and not c.get("hold")):
                self.note("lapsed", n, c)
                if server.still_waits(s["claims"], c):
                    s["over"][n] = now + 3600
        # Whoever has the whole PC may have left the mod list half changed, so that claim never frees it by running out.
        s["claims"] = {k: c for k, c in s["claims"].items() if c["until"] > now or c["pc"] and not c["waiting"] and not c.get("hold")}
        # Those for copies with their own list have a key of their own: an older version of this tool, from another thread's
        # clone, would start them inside Mod Organizer, with the wrong list.
        for key in ("requests", "own_requests"):
            s[key] = {n: r for n, r in s[key].items() if r["claim"] in s["claims"]}
        s["withdrawn"] = {n: until for n, until in s["withdrawn"].items() if until > now}
        s["passed"] = {n: at for n, at in s["passed"].items() if n in s["claims"]}
        s["failed"] = {n: f for n, f in s["failed"].items() if f["claim"] in s["claims"]}
        for n, g in list(s["games"].items()):
            game = running(g["process"], processes)
            kept = g.get("parked", {}).get("until", 0) > now and not any(c["pc"] for c in s["claims"].values())
            if game and g["claim"] not in s["claims"] and not kept:      # its claim lapsed or was given back
                self.pc.end(game)
            if not game:
                del s["games"][n]
        s["ending"] = [e for e in s["ending"] if any(p.pid == e[0] and p.started in (e[1], 0) for p in processes)]
        if s["host"] and not running(s["host"], processes):
            # One that was only just asked for has no process yet, so its pid is 0.
            if s["host"][0] or now - s["host"][2] > 90 or not running(s["manager"], processes):
                s["host"] = None
        if s["manager"] and not running(s["manager"], processes):
            s["manager"], s["closed"] = None, now
        if s["restore"] and not any(p.name == MANAGER for p in processes):
            self.restore_profile(s["restore"])
            s["restore"] = None

    def others(self, s, processes):
        """Names of busy programs that this tool didn't start."""
        mine = {tuple(g["process"][:2]) for g in s["games"].values()}
        manager = s["manager"] or [0, 0]
        mine.add(tuple(manager[:2]))
        # Windows may no longer say when a game that is going away was started.
        mine.update(q for pid, started in s["ending"] for q in ((pid, started), (pid, 0)))
        return sorted({BUSY[p.name] for p in processes if p.name in BUSY and (p.pid, p.started) not in mine
                       and not (p.name == MANAGER and p.parent == manager[0] != 0)
                       and not (p.name == GAME and p.parent == s["loader"] != 0)})

    def claim_of(self, s, name):
        claim = s["claims"].get(name)
        if name in s["cut"]:
            raise Cut("this test filled the gap before an install and its time was up, so it was ended; claim again for the rest")
        if name in s["idle"]:
            raise Cut(f"this copy got no command for {self.c['idle_minutes']:g} minutes while others waited, so it was taken back; claim again")
        if name in s["over"]:
            raise Cut("this copy went ahead of a larger claim that still waits, so its booking couldn't be made longer; claim again")
        if not claim or claim["waiting"]:
            raise Trouble(f"there is no claim {name}; it was released or it ran out, or someone stopped all tests")
        return claim

    # ------------------------------------------------------------ claims
    def last_used(self, claim):
        """When the claim last did something: a call of this tool, or an answer of one of its consoles."""
        found = [claim["active"]]
        for n in claim["slots"]:
            with contextlib.suppress(OSError):
                found.append((self.copy(n) / "ConsoleBridge" / "outbox").stat().st_mtime)
        return max(found)

    def note(self, event, name, claim, **more):
        """One line in claims.log per thing that happens to a claim, to see afterwards where the time went."""
        line = {"at": round(self.clock(), 1), "event": event, "claim": name, **{k: claim[k] for k in ("who", "what", "pc", "slots")},
                **({"why_pc": claim["why_pc"]} if "why_pc" in claim else {}), **more}
        with contextlib.suppress(OSError):      # a test never fails because of its log
            with open(self.folder / "claims.log", "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")

    def claim(self, who, what, slots=1, pc=False, minutes=20, wait=0, within=None, steps=False, reuse=None, in_turn=False, playing=False, why_pc=None):
        """While an install waits for running tests, only claims that won't delay it get a free slot: those that are over `within`
        so many minutes, and are ended then, and those that work in `steps` and ask pc_wanted(claim) after each.
        With reuse, which returns the number of the installed version, one slot may come with a running game of that version, see park()."""
        self.check_minutes(minutes, pc)
        codex = is_codex(who)
        if codex:
            if self.clock() >= CODEX_PC_UNTIL:
                raise Trouble("Codex tests on the server only: claim --server")
            if pc or within is not None or steps:
                raise Trouble("Codex may claim plain slots on the PC, or claim --server")
            if self.changes is None:
                raise Trouble("on the PC, Codex tests only with its own list: add --list or --no-ui")
            minutes = min(minutes, CODEX_PC_MINUTES)
        if within is not None:
            if pc or not 0 < within <= MOST_SLOT_MINUTES:
                raise Trouble(f"--within is for slots, and for more than 0 and at most {MOST_SLOT_MINUTES} minutes")
            minutes = max(minutes, within)
        needs = STEP_MINUTES if steps else within
        if self.changes is not None and not (pc and self.changes == self.usual):
            if pc:
                raise Trouble("a list of your own is for slots, not for the whole PC")
            self.own_version("", self.changes)      # says now if it can't work, not after the wait
        if not 1 <= slots <= self.c["copies"]:
            raise Trouble(f"there are {self.c['copies']} slots")
        name, since, deadline = secrets.token_hex(3), self.clock(), self.clock() + wait * 60
        told = None
        while True:
            with self.state() as (s, processes):
                s["claims"].pop(name, None)
                if s["withdrawn"].pop(name, None):
                    raise NotNow("it was withdrawn")
                why, taken, passed = self.obstacle(s, processes, slots, pc, since, needs, in_turn, minutes)
                granted = {"who": who, "what": what, "slots": taken, "pc": pc, "waiting": bool(why),
                           "since": since, "until": self.clock() + minutes * 60}
                if codex:       # it comes after everyone: nothing while another claim waits or holds the whole PC
                    if self.clock() >= CODEX_PC_UNTIL:
                        why = "Codex's time on the PC is over: claim --server"
                    elif first := self.ahead_of_codex(s):
                        why = f"{first['who']} goes before Codex: {first['what']}"
                    granted["ends"] = granted["until"] = min(granted["until"], CODEX_PC_UNTIL)
                if why_pc and not pc:
                    granted["why_pc"] = why_pc      # for claims.log: why this test didn't go to the server
                if self.changes is not None and not pc:
                    granted["changes"] = self.changes
                if needs:
                    granted |= {"needs": needs, "steps": steps}
                if not pc:
                    granted["wants"] = slots
                if pc and in_turn:
                    granted["in_turn"] = True
                if pc and playing:
                    granted["playing"] = True       # nothing is installed, so tests on the server go on
                if not why and not pc and any(waits_for_install(c) for c in s["claims"].values()):
                    granted["fills"] = self.clock() + (86400 if steps else within * 60)     # steps end when the install's turn has come
                    granted["until"] = min(granted["until"], granted["fills"])
                if not why:
                    if pc:
                        granted["lists"] = self.lists()
                    else:
                        self.take(s, name, granted, reuse)
                    if passed:
                        for other in passed:
                            s["passed"].setdefault(other, self.clock())
                        granted |= {"passed": passed, "booked": granted["until"]}
                        self.note("passed", name, granted, ahead=passed)
                    s["claims"][name] = granted | {"active": self.clock()}
                    self.note("got", name, granted, waited=round(self.clock() - since))
                    return name, granted
                # Codex isn't written down: it never holds a place in the queue, also not for older copies of this tool.
                if self.clock() < deadline and not codex:
                    # Written down so that no new slots are given out before it. Lapses if this program dies.
                    s["claims"][name] = {**granted, "until": self.clock() + 30, "why": why}
                    if (kind := re.sub(r"\d+|:.*", "", why)) != told:
                        told = kind
                        self.note("waits", name, granted, why=why)
            if self.clock() >= deadline:
                self.note("refused", name, granted, why=why, waited=round(self.clock() - since))
                raise NotNow(why)
            self.sleep(5)

    @staticmethod
    def ahead_of_codex(s):
        """The claim of someone else that waits, or that is for the whole PC, or None."""
        return next((c for c in s["claims"].values() if not is_codex(c["who"]) and (c["waiting"] or c["pc"])), None)

    @staticmethod
    def check_minutes(minutes, pc):
        most = MOST_PC_MINUTES if pc else MOST_SLOT_MINUTES
        if not 0 < minutes <= most:
            raise Trouble(f"{'the whole PC' if pc else 'a slot'} can be claimed for at most {most} minutes at a time; renew it for longer")

    def lists(self):
        """What the played profile and the test profile hold, to see at the end whether only one of them changed."""
        profiles = Path(self.c["manager"]).parent / "profiles"
        return [hashlib.md5(b"".join((profiles / name / file).read_bytes() for file in LISTS)).hexdigest()
                for name in (self.c["played_profile"], self.c["profile"])]

    def obstacle(self, s, processes, slots, pc, since=float("inf"), needs=None, in_turn=False, minutes=0):
        """(why a claim can't be granted now or None, the slots it gets, the waiting claims that it goes ahead of)."""
        taken = {n for c in s["claims"].values() for n in c["slots"] if not c["waiting"]} | {int(n) for n, g in s["games"].items() if "parked" not in g}
        free = [n for n in range(1, self.c["copies"] + 1) if n not in taken]
        free.sort(key=lambda n: str(n) in s["games"])       # one with a parked game last
        ahead = []              # claims that asked for slots before this one and still wait
        gap = 0                 # minutes until the tests are over that an install waits for
        if not pc and any(waits_for_install(c) for c in s["claims"].values()):
            gap = (max((c["until"] for c in ahead_of_install(s["claims"].values())), default=0) - self.clock()) / 60
        fits = needs is not None and needs <= gap
        for name, c in s["claims"].items():
            if c["pc"] and c["until"] < self.clock():
                return f"{c['who']} had the whole PC and never gave it back ({c['what']}), so the mod list needs a check first", [], []
            if c.get("in_turn") and c["waiting"] and c["since"] > since:
                continue        # it asked later, so it waits behind this one
            if in_turn and c["waiting"] and c["since"] < since:
                return f"{c['who']} is ahead in the queue: {c['what']}", [], []
            if c["pc"] and not (c["waiting"] and (fits or pc and c["since"] >= since)):
                return c["waiting"] and held_for(s["claims"].values()) or f"{c['who']} {'waits for' if c['waiting'] else 'has'} the whole PC: {c['what']}", [], []
            if fits and not (c.get("needs", gap + 1) <= gap and c["wants"] <= len(free)):
                continue        # it can't start before the install anyway
            if c["waiting"] and not c["pc"] and not pc and c["since"] < since:
                ahead.append((name, c))
        # An install holds the free copies, so nobody goes ahead of anybody then.
        passing = not any(waits_for_install(c) for c in s["claims"].values())
        blocked, passed = server.queue_block(ahead, s["claims"], s["passed"], len(free), slots if passing else None,
                                             self.clock(), minutes, self.c["pass_minutes"])
        if blocked:
            return f"{blocked['who']} is ahead in the queue: {blocked['what']}", [], []
        if others := self.others(s, processes):
            return f"{' and '.join(others)} is open, and not by this tool", [], []
        if pc:
            if taken or s["games"]:
                return f"{len(taken or s['games'])} slots are taken", [], []
            return ("Mod Organizer is still closing" if s["manager"] else None), [], []
        if len(free) < slots:
            return f"only {len(free)} of {self.c['copies']} slots are free", [], []
        return None, free[:slots], passed

    # ------------------------------------------------------------ games that stay open
    def park(self, name, version, info):
        """Gives a claim back but leaves its game open for a few minutes. The slot counts as free at once: whoever gets it takes over
        the game if it is of use to them, and otherwise it is closed. False if the caller has to stop and release it.

        Only for a copy without Mod Organizer, because its keeper closes it in time when nobody else looks. To an older version of this
        tool, the game is one without a claim, and it closes it."""
        with self.state() as (s, _):
            claim = self.claim_of(s, name)
            found = [g for g in s["games"].values() if g["claim"] == name]
            if len(claim["slots"]) != 1 or len(found) != 1 or not found[0].get("own") or any(c["pc"] for c in s["claims"].values()):
                return False
            self.note("parked", name, claim)
            found[0] |= {"claim": "parked", "parked": {"until": self.clock() + self.c["keep_minutes"] * 60, "version": version, "info": info}}
            del s["claims"][name]
            self.log(f"copy {claim['slots'][0]} stays open for the next check")
            return True

    def take(self, s, name, granted, reuse):
        """Hands over a parked game that fits, and closes those that are in the way."""
        parked = {int(n): g for n, g in s["games"].items() if "parked" in g}
        wanted = reuse() if reuse and parked and self.changes is not None and len(granted["slots"]) == 1 else None
        fits = [n for n, g in parked.items() if wanted and g["parked"]["version"] == wanted]
        if fits:
            game = s["games"][str(fits[0])]
            granted |= {"slots": fits[:1], "reused": game.pop("parked")["info"]}
            game["claim"] = name
            self.log(f"copy {fits[0]} goes on with another check")
            return
        for n in set(granted["slots"]) & set(parked):
            pid, started = parked[n]["process"][:2]
            game = Process(pid, 0, GAME, started)
            for p in self.pc.processes({GAME}):
                if (p.pid, p.started) == (pid, started):
                    game = p
            self.pc.end(game)
            for _ in range(40):         # until it is gone, or a new game would find its slot taken
                if not running(parked[n]["process"], self.pc.processes({GAME})):
                    break
                self.sleep(0.25)
            else:
                raise Trouble(f"the last game in slot {n} doesn't close")
            del s["games"][str(n)]

    def renew(self, name, minutes):
        with self.state() as (s, _):
            claim = self.claim_of(s, name)
            self.check_minutes(minutes, claim["pc"])
            if "ends" in claim:     # Codex: a new short claim's worth, and only while nobody else waits
                if first := self.ahead_of_codex(s):
                    raise NotNow(f"{first['who']} waits, so this claim can't be renewed")
                minutes = min(minutes, CODEX_PC_MINUTES)
                claim["ends"] = min(self.clock() + minutes * 60, CODEX_PC_UNTIL)
            claim["until"] = min(self.clock() + minutes * 60, claim.get("fills", float("inf")), claim.get("ends", float("inf")))
            if server.still_waits(s["claims"], claim):
                claim["until"] = min(claim["until"], claim["booked"])
            claim["active"] = self.clock()

    def pc_wanted(self, name=None):
        """Who waits for the whole PC, or None. A long run gives its slot back then, and queues again for the rest.
        With the name of a claim made with `steps`: None as long as the install has to wait for others anyway."""
        with self.state() as (s, _):
            if name and self.claim_of(s, name).get("steps") and ahead_of_install(s["claims"].values()):
                return None
            return next((c["who"] for c in s["claims"].values() if waits_for_install(c)), None)

    def ends_install(self, name):
        """Whether releasing this claim ends the last install, so that the server can be brought up to date."""
        with self.state() as (s, _):
            claim = s["claims"].get(name)
            later = [c for n, c in s["claims"].items() if n != name and c["pc"] and not c.get("in_turn")]      # installs and play
            return bool(claim and claim["pc"] and not claim["waiting"] and not claim.get("in_turn") and not claim.get("playing") and not later)

    def release(self, name, synced=False):
        with self.state() as (s, processes):
            known = s["claims"].pop(name, None)
            if known:
                self.note("released", name, known, **({"quiet": round(self.clock() - self.last_used(known))} if known.get("active") else {}))
            if known and known["waiting"]:      # the call that waits sees this at its next look, and ends
                s["withdrawn"][name] = self.clock() + 60
            if known and "lists" in known:
                (played, test), (played_now, test_now) = known["lists"], self.lists()
                if synced or test != test_now:
                    s["unsynced"] = False
                elif played != played_now:
                    s["unsynced"] = True
            self.tidy(s, processes)
        if known:
            self.settle()
        return bool(known), s["unsynced"]

    def settle(self):
        """Once the last claim is gone, wait for Mod Organizer to close, so that its profile gets put back."""
        for _ in range(40):
            with self.state() as (s, _):
                if s["claims"] or not (s["manager"] or s["restore"]):
                    return
            self.sleep(2)

    def stop_all(self, who, minutes=10):
        """Takes the PC from everyone. Ends the games this tool started, and no others."""
        with self.state() as (s, processes):
            for k, c in s["claims"].items():
                if not (c["pc"] and not c["waiting"]):
                    self.note("stopped", k, c, by=who)
            s["claims"] = {k: c for k, c in s["claims"].items() if c["pc"] and not c["waiting"]}    # an install goes on
            s["claims"][secrets.token_hex(3)] = {"who": who, "what": "stopped all tests", "slots": [], "pc": True, "waiting": False,
                                                 "hold": True, "since": self.clock(), "until": self.clock() + minutes * 60}
            self.tidy(s, processes)
        for _ in range(40):
            with self.state() as (s, _):
                if not (s["games"] or s["manager"]):
                    return True
            self.sleep(2)
        return False

    def status(self):
        with self.state() as (s, processes):
            taken = {n: c for c in s["claims"].values() for n in c["slots"]}
            why_not = self.obstacle(s, processes, 1, False)[0]
            found = {
                "free_slots": 0 if why_not else self.c["copies"] - len(taken.keys() | {int(n) for n, g in s["games"].items() if "parked" not in g}),
                "why_not": why_not,
                "claims": [{"claim": k, **c, "until": datetime.fromtimestamp(c["until"]).strftime("%H:%M"),
                            "overdue": c["until"] < self.clock()} for k, c in s["claims"].items()],
                "test_profile_behind": s["unsynced"],
                "copies_running": sorted(map(int, s["games"])),
                "copies_kept_open": sorted(int(n) for n, g in s["games"].items() if "parked" in g),
                "open_by_someone_else": self.others(s, processes),
            }
        # Not under the lock, because the driver can take its time to answer.
        return {**found, "free_memory_mb": self.pc.free_memory(), "graphics": self.pc.graphics()}

    def own_version(self, version, changes):
        base = Path(self.c["manager"]).parent
        try:
            own_list.compose(base, base / "profiles" / self.c["profile"], changes)
            return own_list.version(version, changes)
        except (own_list.BadSpec, OSError) as error:
            raise Trouble(f"the list can't be used: {error}") from None

    def installed(self, changes=None):
        """MD5s of the test profile's lists and of every plugin and DLL in it. Two results compare only if these match.
        With a list of one's own, the version also covers every file that it changes."""
        changes = self.changes if changes is None else changes
        base, cache_file = Path(self.c["manager"]).parent, self.folder / "md5.json"
        profile = base / "profiles" / self.c["profile"]
        try:
            old = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        cache, found = {}, {f: hashlib.md5((profile / f).read_bytes()).hexdigest() for f in LISTS}
        for line in (profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines():
            mod = base / "mods" / line[1:]
            if not line.startswith("+") or not mod.is_dir():
                continue
            files = [f for f in mod.iterdir() if f.suffix.lower() in (".esp", ".esl", ".esm")]
            for file in [*files, *mod.glob("F4SE/Plugins/*.dll")]:
                key, stat = file.relative_to(base / "mods").as_posix(), file.stat()
                mark = [stat.st_size, stat.st_mtime_ns]
                known = old.get(key)
                if not known or known[:2] != mark:
                    with open(file, "rb") as f:
                        known = [*mark, hashlib.file_digest(f, "md5").hexdigest()]
                cache[key] = known
                found[key] = known[2]
        self.folder.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache), encoding="utf-8")
        # Python 3.12 and 3.14 spell the same folder differently, so the number doesn't depend on upper and lower case.
        spelled = sorted((name.lower(), md5) for name, md5 in found.items())
        version = hashlib.md5(json.dumps(spelled).encode()).hexdigest()[:8]
        if not changes:
            return {"version": version, "files": found}
        return {"version": self.own_version(version, changes), "installed": version, "changes": changes, "files": found}

    # ------------------------------------------------------------ Mod Organizer
    def ini(self):
        return Path(self.c["manager"]).parent / "ModOrganizer.ini"

    PROFILE = re.compile(rb"(?m)^selected_profile=(?:@ByteArray\((.*?)\)|(.*?))(?=\r?$)")

    def selected_profile(self):
        found = self.PROFILE.search(self.ini().read_bytes())
        return (found[1] or found[2] or b"").decode("utf-8") if found else ""

    def restore_profile(self, name):
        """Mod Organizer remembers the last profile it was started with, and Alex would then play the test one."""
        text = self.ini().read_bytes()
        new = self.PROFILE.sub(lambda _: b"selected_profile=@ByteArray(" + name.encode("utf-8") + b")", text)
        if new != text:
            temp = self.ini().with_suffix(".ini.slots-tmp")
            temp.write_bytes(new)
            patiently(lambda: os.replace(temp, self.ini()))

    def ensure_host(self, s, processes):
        """All copies have to start inside one Mod Organizer, because it runs only once and gives its files only to
        programs it started. So one host waits in there and starts copies for every thread. True if one was started."""
        if s["host"] or s["manager"] or any(p.name == MANAGER for p in processes) or self.clock() - s["closed"] < self.c["pause"]:
            return False
        python = Path(self.c["python"] or Path(sys.executable).with_name("pythonw.exe"))
        if "windowsapps" in str(python).lower():
            raise Trouble("Python from the Microsoft Store can't be the host: its processes have other names. Set python in config.json to another pythonw.exe")
        folder = str(Path(self.c["manager"]).parent)
        before = self.selected_profile()
        s["restore"] = self.c["played_profile"] if before in ("", self.c["profile"]) else before
        inner = subprocess.list2cmdline([str(HERE / "game.py"), "--state", str(self.folder), "host"])
        try:
            pid = self.pc.start_apart([str(Path(self.c["manager"])), "-p", self.c["profile"], "run", "-c", str(Path(self.c["loader"]).parent),
                                       "-a", inner, str(python)], folder, self.c["outside_job"])
        except PermissionError:
            raise Trouble("this terminal keeps every program it starts in a closed job, and Mod Organizer can't start the game from "
                          "in there. Nothing was started. Use another kind of terminal, or ask Alex about outside_job in config.json") from None
        started = next((p.started for p in self.pc.processes({MANAGER}) if p.pid == pid), 0)
        s["manager"], s["host"] = [pid, started], [0, 0, self.clock()]
        return True

    def manager_error(self, s):
        """What Mod Organizer logged if it couldn't start the host. It then shows a window and waits for a click."""
        log = self.ini().parent / "logs" / "mo_interface.log"
        if not s["host"] or s["host"][0] or not log.exists() or log.stat().st_mtime < s["host"][2] - 1:
            return None
        found = re.findall(r"(?m)^\[[^]]* E\] ((?:Error \d+|Failed to run) .*)", log.read_text(encoding="utf-8", errors="replace"))
        return found[0].strip() if found else None

    def log(self, text):
        with open(self.folder / "host.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")

    def host(self):
        """Runs inside Mod Organizer, until no copy has been needed for a minute."""
        me = next(p for p in self.pc.processes({"python", "pythonw"}) if p.pid == os.getpid())
        with self.state() as (s, _):
            s["host"] = [me.pid, me.started, self.clock()]
        self.log("host started")
        next_start, used = 0, self.clock()
        while True:
            with self.state() as (s, processes):
                if self.others(s, processes):
                    # Someone opened the game by hand. They come first.
                    self.log(f"{self.others(s, processes)} opened by someone else, so all tests stop")
                    s["claims"] = {k: c for k, c in s["claims"].items() if c["pc"]}
                    for g in s["games"].values():
                        g.pop("parked", None)
                    self.tidy(s, processes)
                if s["requests"] or any(not g.get("own") for g in s["games"].values()):
                    used = self.clock()
                if self.clock() - used > 60 or not any(c["slots"] for c in s["claims"].values()) and not s["games"]:
                    s["host"] = None
                    if s["restore"]:        # and again once Mod Organizer has closed, in case it writes its own
                        self.restore_profile(s["restore"])
                    self.log("host ends")
                    return
                due = next(iter(s["requests"].items()), None) if self.clock() >= next_start and not self.starting(s, processes) else None
                if due and self.pc.free_memory() < self.c["free_mb"] + 3000:
                    s["failed"][due[0]] = {"claim": due[1]["claim"], "why": "the PC has too little free memory for another copy"}
                    del s["requests"][due[0]]
                    due = None
            if due:
                self.start_copy(*due)
                next_start = self.clock() + self.c["stagger"]
            self.sleep(1)

    def start_copy(self, slot, request):
        # Now and then a game hangs while F4SE is loaded into it, with next to no CPU time used. The reason isn't known.
        for attempt in range(1, 4):
            with self.state() as (s, _):
                if slot not in s["requests"]:
                    return                  # its claim is gone
                loader = self.pc.start([self.c["loader"], "-forcesteamloader"], str(Path(self.c["loader"]).parent),
                                       {**request.get("env", {}), "IRONMAN_COPY": slot, "IRONMAN_DRAW_EVERY": str(request["draw_every"])})
                s["loader"], s["started"] = loader, self.clock()
            game, alive = None, False
            for _ in range(40):
                self.sleep(1)
                game = next((p for p in self.pc.processes({GAME}) if p.parent == loader), None)
                if game and self.pc.cpu(game.pid) > 5:
                    alive = True
                    break
            with self.state() as (s, processes):
                s["loader"] = 0
                if alive and slot in s["requests"]:
                    del s["requests"][slot]
                    s["games"][slot] = {"process": [game.pid, game.started], "claim": request["claim"], "since": self.clock()}
                    self.log(f"copy {slot} started, try {attempt}")
                    return
                self.end_start(s, loader)
                self.log(f"copy {slot} hung or lost its claim, try {attempt}")
            self.sleep(5)
        with self.state() as (s, _):
            if s["requests"].pop(slot, None):
                s["failed"][slot] = {"claim": request["claim"], "why": "the game hung at the start three times"}

    def end_start(self, s, loader):
        """Ends a loader and its game that didn't come up. Windows takes a moment to get rid of a game, and until then a call
        would take it for one opened by hand. So this waits for it with the state locked, which keeps out older versions of this
        tool too: check.py and others run the one in their thread's own clone."""
        for p in self.pc.processes({LOADER}):
            if p.pid == loader:
                self.pc.end(p)
        ended = [p for p in self.pc.processes({GAME}) if p.parent == loader]     # looked for after the loader, so that none can follow
        for p in ended:
            self.pc.end(p)
        pids = {p.pid for p in ended}
        for _ in range(120):
            if not (left := [p for p in self.pc.processes({GAME}) if p.pid in pids]):
                return
            self.sleep(0.5)
        s["ending"] += [[p.pid, p.started] for p in ended if p.pid in {q.pid for q in left}]

    # ------------------------------------------------------------ copies with their own list
    def own_folder(self, slot):
        return self.folder / "own" / f"slot-{slot}"

    def starting(self, s, processes):
        """One copy at a time, of either kind, because only one loader is written down. One that is a minute old was left behind,
        unless its loader or its game still runs: the host of an older version of this tool doesn't write down when it started."""
        return self.clock() < s["started"] + (60 if s["loader"] else self.c["stagger"]) or \
            s["loader"] != 0 and any(p.name == LOADER and p.pid == s["loader"] or p.name == GAME and p.parent == s["loader"] for p in processes)

    def start_own(self, slot):
        """Starts a copy with its own list, unless another copy was started a moment ago. Mod Organizer isn't involved: what
        it starts sees its files, so this must not run in its host."""
        folder, loader = self.own_folder(slot), 0
        with self.state() as (s, processes):
            request = s["own_requests"].get(slot)
            if not request or self.starting(s, processes):
                return
            if self.pc.free_memory() < self.c["free_mb"] + 3000:
                s["failed"][slot] = {"claim": request["claim"], "why": "the PC has too little free memory for another copy"}
                del s["own_requests"][slot]
                return
            # The state stays locked until the game is written down. Otherwise another call would take it for one opened by hand, and
            # the host of an older version would start its own copy meanwhile and write its loader over this one.
            tries = request["tries"] = request.get("tries", 0) + 1
            try:
                patiently(lambda: shutil.rmtree(folder) if folder.exists() else None, self.sleep)
                folder.mkdir(parents=True)
                (folder / "spec.json").write_text(json.dumps({
                    "base": str(Path(self.c["manager"]).parent), "game": str(Path(self.c["loader"]).parent), "profile": self.c["profile"],
                    "usvfs": self.c["usvfs"] or str(Path(self.c["manager"]).with_name("usvfs_x64.dll")), "changes": request["changes"]}), encoding="utf-8")
                python = self.c["python"] or str(Path(sys.executable).with_name("pythonw.exe"))
                keeper = self.pc.start([python, str(HERE / "game.py"), "--state", str(self.folder), "own", slot], str(HERE),
                                       {**request.get("env", {}), "IRONMAN_COPY": slot, "IRONMAN_DRAW_EVERY": str(request["draw_every"])})
                loader = self.own_loader(slot, keeper)
            except (OSError, Trouble) as error:
                s["failed"][slot] = {"claim": request["claim"], "why": f"its own list didn't start: {error}"}
                del s["own_requests"][slot]
                return
            s["started"], game, alive = self.clock(), None, False
            for _ in range(40):
                game = next((p for p in self.pc.processes({GAME}) if p.parent == loader), None)
                if game and self.pc.cpu(game.pid) > 5:
                    alive = True
                    break
                self.sleep(1)
            if alive:
                del s["own_requests"][slot]
                s["games"][slot] = {"process": [game.pid, game.started], "claim": request["claim"], "since": self.clock(), "own": True}
                self.log(f"copy {slot} started with its own list, try {tries}")
                return
            self.end_start(s, loader)
            self.log(f"copy {slot} with its own list hung, try {tries}")
            if tries >= 3:
                del s["own_requests"][slot]
                s["failed"][slot] = {"claim": request["claim"], "why": "the game hung at the start three times"}

    def own_loader(self, slot, keeper):
        started, wrong = self.own_folder(slot) / "started.json", self.own_folder(slot) / "error.txt"
        for _ in range(120):
            if started.exists():
                return json.loads(patiently(lambda: started.read_text(encoding="utf-8"), self.sleep))["pid"]
            if wrong.exists():
                raise Trouble(patiently(lambda: wrong.read_text(encoding="utf-8"), self.sleep))
            self.sleep(0.25)
        for p in self.pc.processes({"python", "pythonw"}):
            if p.pid == keeper:
                self.pc.end(p)
        raise Trouble("it wasn't ready after 30 seconds")

    def keep_own(self, slot):
        """Runs for as long as the copy, because its file system would go with this process. Ends the copy when its claim is gone."""
        folder = self.own_folder(slot)
        try:
            own_list.run(json.loads((folder / "spec.json").read_text(encoding="utf-8")), folder / "files",
                         [self.c["loader"], "-forcesteamloader"], self.watch_own, folder)
        except Exception as error:
            (folder / "error.tmp").write_text(f"{type(error).__name__}: {error}", encoding="utf-8")
            os.replace(folder / "error.tmp", folder / "error.txt")
            raise

    def watch_own(self):
        """The state ends games without a claim by itself. And if someone opens the game by hand, they come first."""
        with self.state() as (s, processes):
            if others := self.others(s, processes):
                self.log(f"{others} opened by someone else, so all tests stop")
                s["claims"] = {k: c for k, c in s["claims"].items() if c["pc"]}
                for g in s["games"].values():
                    g.pop("parked", None)
                self.tidy(s, processes)

    # ------------------------------------------------------------ tests
    def copy(self, slot):
        return self.tests / f"copy-{slot}"

    def play(self, name, plans, draw_every=1, until="finished", out=None, max_minutes=60, env=None):
        """Starts one copy per plan and waits: until each has played its plan, or until each is ready."""
        with self.state() as (s, processes):
            slots, changes = self.claim_of(s, name)["slots"], self.claim_of(s, name).get("changes")
            if len(plans) > len(slots):
                raise Trouble(f"{len(plans)} plans, but the claim has {len(slots)} slots")
            if others := self.others(s, processes):
                raise NotNow(f"{' and '.join(others)} is open, and not by this tool")
            if s["unsynced"]:
                raise NotNow(f"the last install changed the played profile but not {self.c['profile']}, so tests would run on an old list")
            slots = slots[:len(plans)]
            if busy := [n for n in slots if str(n) in s["games"] or str(n) in s["requests"] or str(n) in s["own_requests"]]:
                raise Trouble(f"a copy still runs in slot {busy[0]}; stop it first")
            for n, plan in zip(slots, plans):
                self.copy(n).mkdir(parents=True, exist_ok=True)
                for old in ("trace.tsv", "stop.txt"):
                    (self.copy(n) / old).unlink(missing_ok=True)
                (self.copy(n) / "plan.txt").write_text(plan, encoding="utf-8", newline="\n")
                s["failed"].pop(str(n), None)
                s["requests" if changes is None else "own_requests"][str(n)] = {"claim": name, "draw_every": draw_every, "env": env or {}} | ({} if changes is None else {"changes": changes})
        began, launches, open_slots = self.clock(), 0, set(slots)
        load = open(out / "load.csv", "w", encoding="utf-8") if out else None
        if load:
            load.write("time,pid,cpu_seconds,working_set_mb,private_mb,free_ram_mb,gpu_percent,vram_mb,vram_total_mb\n")
        problems = {}
        try:
            while open_slots:
                with self.state() as (s, processes):
                    claim = self.claim_of(s, name)
                    claim["until"] = min(max(claim["until"], self.clock() + 180), claim.get("fills", float("inf")), claim.get("ends", float("inf")))
                    claim["active"] = self.clock()
                    for n in list(open_slots):
                        problem = self.look(s, n, until)
                        if problem is not None:
                            open_slots.discard(n)
                            if problem:
                                problems[n] = problem
                    failure = self.manager_error(s) if changes is None else None
                    if failure and (manager := running(s["manager"], processes)):
                        self.pc.end(manager)        # takes its error window off the screen
                    waiting = [str(n) for n in slots if n in open_slots and (str(n) in s["requests"] or str(n) in s["own_requests"])]
                    if not failure and waiting and changes is None:
                        if launches < 2:            # it has crashed at its start once, so one more try
                            launches += self.ensure_host(s, processes)
                        elif not s["host"] and not s["manager"]:
                            failure = "it closed twice before it got to the game"
                    mine = [g["process"][0] for g in s["games"].values() if g["claim"] == name]
                if failure:
                    self.log(f"Mod Organizer failed: {failure}")
                    raise Trouble(f"Mod Organizer couldn't start the tests, and it wasn't tried again: {failure}")
                if waiting and changes is not None:
                    self.start_own(waiting[0])
                if load and mine:
                    free, graphics = self.pc.free_memory(), self.pc.graphics()
                    for pid in mine:
                        load.write(f"{datetime.now():%H:%M:%S},{pid},{self.pc.cpu(pid):.1f},0,0,{free},{graphics}\n")
                    load.flush()
                    if free < self.c["free_mb"]:
                        raise Trouble(f"only {free} MB of memory was left")
                if self.clock() - began > max_minutes * 60:
                    raise Trouble(f"not finished after {max_minutes:g} minutes")
                for n in open_slots:        # the game only takes a plan dated within the last minute
                    with contextlib.suppress(OSError):
                        os.utime(self.copy(n) / "plan.txt")
                if open_slots:
                    self.sleep(3)
        except BaseException:
            self.end_games(name)
            raise
        finally:
            if load:
                load.close()
            for n in slots:                 # never leave one behind: a later start would play it
                (self.copy(n) / "plan.txt").unlink(missing_ok=True)
        return slots, [f"copy {i}: {problems[n]}" for i, n in enumerate(slots, 1) if n in problems]

    def look(self, s, slot, until):
        """None while a copy is on its way, "" once it is where it should be, otherwise what went wrong."""
        key, trace = str(slot), self.copy(slot) / "trace.tsv"
        if key in s["failed"]:
            return s["failed"].pop(key)["why"]
        if key in s["requests"] or key in s["own_requests"]:
            return None
        text = trace.read_text(encoding="utf-8", errors="replace") if trace.exists() else ""
        state = re.findall(r"(?m)^suite\t(finished|ready|stopped.*)", text)
        game = s["games"].get(key)
        if until == "ready" and game and "ready" in state:
            return ""
        if not game:
            return "" if state and state[-1] == until else state[-1] if state else "the game closed or crashed before the end"
        last = max(trace.stat().st_mtime if trace.exists() else 0, game["since"])
        minutes = self.c["ready_minutes"] if until == "ready" else self.c["quiet_minutes"]
        if self.clock() - (game["since"] if until == "ready" else last) > minutes * 60:
            self.pc.end(Process(game["process"][0], 0, GAME, game["process"][1]))
            return f"not ready after {minutes} minutes, so it was stopped" if until == "ready" else f"recorded nothing for {minutes} minutes, so it was stopped"
        return None

    def end_games(self, name):
        with self.state() as (s, processes):
            for key in ("requests", "own_requests"):
                s[key] = {n: r for n, r in s[key].items() if r["claim"] != name}
            for g in s["games"].values():
                if g["claim"] == name and (game := running(g["process"], processes)):
                    self.pc.end(game)

    def collect(self, slots, out, began):
        for i, n in enumerate(slots, 1):
            to = out / f"copy-{i}"
            to.mkdir(parents=True, exist_ok=True)
            for file in [self.copy(n) / "trace.tsv", *self.copy(n).glob("*.log")]:
                if file.exists() and file.stat().st_mtime >= began and not re.search(r"\.\d+\.log$", file.name):
                    shutil.copy2(file, to)

    def run(self, name, plan, out, draw_every=1, max_minutes=60, env=None):
        plan, out, began = Path(plan), Path(out), self.clock()
        files = sorted(plan.glob("plan-*.txt"), key=lambda f: int(re.search(r"\d+", f.stem)[0])) if plan.is_dir() else [plan]
        if not files:
            raise Trouble(f"no plan-1.txt in {plan}")
        if out.exists():
            raise Trouble(f"{out} already exists; give each session its own folder")
        plans = [f.read_text(encoding="utf-8") for f in files]
        with self.state() as (s, _):
            claim = self.claim_of(s, name)
            slots = claim["slots"][:len(plans)]
        out.mkdir(parents=True)
        installed = self.installed(claim.get("changes"))
        (out / "installed.json").write_text(json.dumps(installed, indent=1), encoding="utf-8")
        for i, text in enumerate(plans, 1):
            (out / f"copy-{i}").mkdir()
            (out / f"copy-{i}" / "plan.txt").write_text(text, encoding="utf-8", newline="\n")
        try:
            _, problems = self.play(name, plans, draw_every, "finished", out, max_minutes, env)
        finally:
            self.collect(slots, out, began)     # also what a stopped run got to
        return problems, installed["version"]

    def start(self, name, visit, env=None):
        with self.state() as (s, _):
            count = len(self.claim_of(s, name)["slots"])
        plan = f"visit coc {visit}\n" + "".join(f"quiet {plugin} {quest}\n" for plugin, quest in self.c["quiet"])
        _, problems = self.play(name, [plan] * count, until="ready", env=env)
        if problems:
            self.end_games(name)
        return problems

    def slot(self, name, copy):
        with self.state() as (s, _):
            claim = self.claim_of(s, name)
            slots, claim["active"] = claim["slots"], self.clock()
            if not 1 <= copy <= len(slots) or str(slots[copy - 1]) not in s["games"]:
                raise Trouble(f"copy {copy} of this claim isn't running")
            return slots[copy - 1]

    def send(self, name, commands, copy=1, seconds=60):
        """Waits so many seconds for each command."""
        slot, request = self.slot(name, copy), f"slots-{secrets.token_hex(4)}"
        box = self.copy(slot) / "ConsoleBridge"
        if not (box / "ready.json").exists():
            raise Trouble("this copy has no console; Console Bridge is off, or older than 0.3.1")
        temp = box / "inbox" / f"{request}.tmp"
        temp.write_text("\n".join(commands) + "\n", encoding="utf-8")
        patiently(lambda: os.replace(temp, temp.with_suffix(".txt")), self.sleep)
        answer, deadline = box / "outbox" / f"{request}.json", self.clock() + seconds * len(commands)
        while not answer.exists():
            if self.clock() > deadline:
                raise Trouble(f"no answer within {seconds * len(commands):g} s")
            self.slot(name, copy)
            self.sleep(0.5)
        return json.loads(patiently(lambda: answer.read_text(encoding="utf-8"), self.sleep))

    def stop(self, name, out=None):
        """Lets the games close by themselves, so that they put their settings back, and ends those that don't."""
        with self.state() as (s, _):
            slots = self.claim_of(s, name)["slots"]
            since = min((g["since"] for g in s["games"].values() if g["claim"] == name), default=self.clock())
            mine = [n for n in slots if str(n) in s["games"]]
            for n in mine:
                (self.copy(n) / "stop.txt").touch()
        for _ in range(15):
            with self.state() as (s, _):
                if not any(str(n) in s["games"] for n in mine):
                    break
            self.sleep(2)
        else:
            self.end_games(name)
        if out:
            self.collect(mine, Path(out), since - 120)


# ---------------------------------------------------------------- command line
def picture(servers, a):
    """Saves what a server copy shows now and hands it to the owner's screenshot review, marked as the server's."""
    out = Path(a.out).resolve()
    if out.suffix.lower() not in (".jpg", ".jpeg"):
        raise Trouble("--out names a .jpg file")
    if out.exists():
        raise Trouble(f"{out} already exists; give each picture its own name")
    review = Path(servers.pc.c.get("review") or servers.folder.resolve().parents[1] / "Couch View" / "screenshots.py")
    if not a.no_review and not review.is_file():
        raise Trouble(f"the screenshot review isn't at {review}; set \"review\" in config.json, or use --no-review")
    claim, slot, jpeg = servers.picture(a.claim, a.copy, a.settle)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(jpeg)
    print(f"Saved {out} (server slot {slot}).")
    if a.no_review:
        return
    purpose = f"From the server (slot {slot}): {(a.note or claim['what']).strip()}"
    done = subprocess.run([sys.executable, "-B", str(review), "--as", claim["who"], "--for", purpose, str(out)],
                          capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise Trouble(f"the picture is saved, but the review didn't take it: {done.stderr.strip()[-400:]}")
    print(done.stdout.strip())


def on_server(servers, a):
    """The commands for a claim on the server."""
    if a.do == "renew":
        servers.renew(a.claim, a.minutes)
    elif a.do == "release":
        print("Released." if servers.release(a.claim) else "It was gone already.")
    elif a.do in ("run", "start"):
        env = dict(e.split("=", 1) if "=" in e else (e, "1") for e in a.env)
        if a.do == "run":
            problems, version = servers.run(a.claim, a.plan, a.out, a.draw_every, a.max_minutes, env)
            print(f"Recorded in {a.out}. Installed version {version}.")
        else:
            problems = servers.start(a.claim, a.visit, env)
        if problems:
            raise Trouble("; ".join(problems))
        print("Finished." if a.do == "run" else "Ready.")
    elif a.do == "send":
        show(servers.send(a.claim, a.commands, a.copy))
    elif a.do == "stop":
        servers.stop(a.claim, a.out)
    elif a.do == "picture":
        picture(servers, a)
    elif a.do == "debug":
        request = {"op": a.op}
        if a.op == "break":
            request |= {"offset": int(a.offset, 0), "seconds": a.seconds, "mem": a.mem, "inside": a.inside}
        elif a.op == "read":
            request |= {"mem": a.what}
        found = servers.debug(a.claim, request, a.copy, say=lambda text: print(text, flush=True))
        print(describe_debug(a.op, found))


def dump(memory):
    lines = []
    for m in memory:
        data = bytes.fromhex(m["hex"])
        lines.append(f"  {m['spec']} at {m['address']:#x}" + ("" if data else ": can't be read"))
        for i in range(0, len(data), 16):
            row = data[i:i + 16]
            text = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
            lines.append(f"    {i:04x}  {row.hex(' '):<47}  {text}")
    return lines


def describe_debug(op, found):
    if op == "detach":
        ran = "A running debugger was ended." if found["ran"] else "No debugger was running."
        return ran + (" A breakpoint it had left was taken out." if found["restored"] else "")
    if op == "read":
        return "\n".join([f"Fallout4.exe starts at {found['base']:#x} in this run.", *dump(found["memory"])])
    left = found["left"]
    after = f"Breakpoint {'STILL SET' if left['breakpoint'] else 'removed'}, debugger detached, " \
            f"game {'runs' if left['game_runs'] else 'HAS ENDED'}."
    if not found["hit"]:
        return f"Not hit ({'within ' + format(found['seconds'], 'g') + ' s' if found['why'] == 'not hit' else found['why']}). {after}"
    lines = [f"Hit {found['at']} on thread {found['thread']}. Fallout4.exe starts at {found['base']:#x} in this run.", "Backtrace:"]
    lines += [f"  {i:2}  {frame}" for i, frame in enumerate(found["backtrace"])]
    regs = list(found["registers"].items())
    lines += ["Registers:", *("  " + "  ".join(f"{n:<3} {v:016x}" for n, v in regs[i:i + 4]) for i in range(0, len(regs), 4))]
    if found["memory"]:
        lines += ["Memory:", *dump(found["memory"])]
    return "\n".join([*lines, after])


def show(answer):
    for r in answer["results"]:
        print(r["error"] or r["output"].rstrip())
    if answer["error"] or any(r["error"] for r in answer["results"]):
        raise Trouble(answer["error"] or "a command was not run")


def waits_for(claim):
    """How many slots a waiting claim wants, in words."""
    wants = claim.get("wants")
    return "slots" if not wants else f"{wants} slot{'s' if wants > 1 else ''}"


def waiting(claim):
    if not claim.get("waiting"):
        return ""
    return f" (waiting: {claim['why']})" if claim.get("why") else " (waiting)"


def describe(status):
    lines = [f"{status['free_slots']} slots free" + (f": {status['why_not']}" if status["why_not"] else "")]
    if status["test_profile_behind"]:
        lines.append("The test profile is behind the played one, so no test starts")
    for c in status["claims"]:
        what = "whole PC" if c["pc"] else f"slot {', '.join(map(str, c['slots']))}" if c["slots"] else waits_for(c)
        what += " with its own list" if c.get("changes") else ""
        what += " in the gap before an install" if c.get("fills") else ""
        lines.append(f"  {c['claim']}  {what}{waiting(c)}, until {c['until']}{', OVERDUE' if c['overdue'] else ''}: {c['who']}, {c['what']}")
    lines.append(f"Copies running: {', '.join(map(str, status['copies_running'])) or 'none'}")
    if status["copies_kept_open"]:
        lines.append(f"Of these, free and only kept open for the next check: {', '.join(map(str, status['copies_kept_open']))}")
    lines.append(f"Opened by someone else: {', '.join(status['open_by_someone_else']) or 'nothing'}")
    lines.append(f"Free memory: {status['free_memory_mb']} MB. GPU %, video memory used, in all: {status['graphics']}")
    if found := status.get("server"):
        lines.append(f"Server: {found['error']}" if "error" in found else
                     f"Server: {found['slots']} slots, version {found['version'] or 'none'}, copies running: {', '.join(map(str, found['running'])) or 'none'}")
        if "sync_failed" in found:
            lines.append(f"  !!! The last sync to the server failed: {found['sync_failed']}")
        for c in found["claims"]:
            what = f"server slot {', '.join(map(str, c['slots']))}" if c["slots"] else f"server {waits_for(c)}{waiting(c)}"
            lines.append(f"  {c['claim']}  {what}, until {c['until']}: {c['who']}, {c['what']}")
    return "\n".join(lines)


def read_changes(file, leave_out=()):
    """The changes to the list from a .json file, plus mods to leave out. Folders in it can be relative to that file."""
    if leave_out:
        changes = read_changes(file) or {}
        return {**changes, "without": sorted({*changes.get("without", []), *leave_out})}
    if not file:
        return None
    try:
        changes = json.loads(Path(file).read_text(encoding="utf-8-sig"))
        here = Path(file).resolve().parent
        if "add" in changes:
            changes["add"] = [str(here / f) for f in changes["add"]]
        if "replace" in changes:
            changes["replace"] = {mod: str(here / f) for mod, f in changes["replace"].items()}
        return changes
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise Trouble(f"can't read the list {file}: {error}") from None


WHY_PC = "pictures", "frame-rate", "interface", "personal", "real-input", "ai", "other", "none"


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", default=os.environ.get("IRONMAN_SLOTS", HERE), help="folder with config.json and the shared state")
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("status").add_argument("--json", action="store_true")
    sync = sub.add_parser("server-sync", help="bring the server's mod list up to the installed one").add_mutually_exclusive_group()
    sync.add_argument("--background", action="store_true", help="start it and return at once, always with exit code 0")
    sync.add_argument("--stop", action="store_true", help="end a running one, before the mods change")
    p = sub.add_parser("claim")
    p.add_argument("--as", dest="who", required=True, help="the thread's title")
    p.add_argument("--for", dest="what", required=True)
    p.add_argument("--slots", type=int, default=1)
    p.add_argument("--server", action="store_true", help="a copy on the Linux server; see SERVER.md")
    p.add_argument("--pc", action="store_true", help="the whole PC; say --install, --in-turn or --playing with it")
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--install", action="store_true", help="with --pc: installs, DLL swaps and compiles, which go before all tests")
    kind.add_argument("--in-turn", action="store_true", help="with --pc: speed trials and other measurements, which wait behind earlier tests")
    kind.add_argument("--playing", action="store_true", help="with --pc: Alex plays. It goes before all tests like an install, but nothing is installed, so tests on the server go on")
    p.add_argument("--why-pc", choices=WHY_PC, help="for a copy on this PC: why it isn't on the server; none: it could have been")
    p.add_argument("--list", dest="changes", help="a .json file with changes to the test profile's list, only for these copies; see README.md")
    p.add_argument("--no-ui", action="store_true", help="without PrismaUI, for every test that isn't about our panels; also gives copies a list of their own")
    p.add_argument("--minutes", type=float, default=20)
    p.add_argument("--wait", type=float, default=0, help="minutes to wait if it isn't free")
    p.add_argument("--within", type=float, help="the test is surely over within so many minutes, start of the game included, so it may use a copy that is held for an install; it is ended then")
    for name in ("renew", "release", "run", "start", "send", "stop"):
        p = sub.add_parser(name)
        p.add_argument("claim")
        if name == "renew":
            p.add_argument("--minutes", type=float, default=20)
        elif name == "release":
            p.add_argument("--synced", action="store_true", help="after an install: the test profile needs no change")
            p.add_argument("--no-sync", action="store_true", help="after an install: don't start the sync to the server, such as for a half done one or when Alex plays next")
        elif name == "run":
            p.add_argument("--plan", required=True, help="a file, or a folder with plan-1.txt, plan-2.txt, ... for several copies")
            p.add_argument("--out", required=True)
            p.add_argument("--draw-every", type=int, default=1, help="draw the world in every nth frame; 0: never")
            p.add_argument("--max-minutes", type=float, default=60)
        elif name == "start":
            p.add_argument("--visit", required=True, help="the cell to start in, such as DebugRange")
        if name in ("run", "start"):
            p.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="an environment variable for the game; can be given several times")
        elif name == "send":
            p.add_argument("commands", nargs="+")
            p.add_argument("--copy", type=int, default=1)
        elif name == "stop":
            p.add_argument("--out", help="folder for the logs")
    p = sub.add_parser("picture", help="save what a server copy of your own shows and send it to the screenshot review")
    p.add_argument("claim")
    p.add_argument("--out", required=True, help="a new .jpg file")
    p.add_argument("--note", help="what the owner should look at; without it, the claim's --for")
    p.add_argument("--copy", type=int, default=1)
    p.add_argument("--settle", type=float, default=4, help="seconds to watch before the frame is kept")
    p.add_argument("--no-review", action="store_true", help="only save the file")
    p = sub.add_parser("debug", help="look inside the game of a server copy of your own; see SERVER.md")
    p.add_argument("claim")
    p.add_argument("--copy", type=int, default=1)
    ops = p.add_subparsers(dest="op", required=True)
    b = ops.add_parser("break", help="wait for the game to reach an offset, report once, and let it go on")
    b.add_argument("offset", help="from the start of Fallout4.exe, as in the Address Library: 0x1234abc")
    b.add_argument("--seconds", type=float, default=30, help="how long to wait for the hit, at most 600")
    b.add_argument("--mem", action="append", default=[], metavar="WHAT", help="also show memory: rcx, rdx+0x10:32, 0x2f000:8, @address")
    b.add_argument("--inside", action="store_true", help="the offset is inside a function, on the first byte of an instruction")
    r = ops.add_parser("read", help="show memory without stopping the game")
    r.add_argument("what", nargs="+", help="offset[:bytes] from Fallout4.exe's start, or @address[:bytes]")
    ops.add_parser("detach", help="end a waiting breakpoint of this copy")
    sub.add_parser("stop-all").add_argument("--as", dest="who", default="Alex")
    sub.add_parser("host", help=argparse.SUPPRESS)
    sub.add_parser("own", help=argparse.SUPPRESS).add_argument("slot")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    slots = Slots(a.state, json.loads((Path(a.state) / "config.json").read_text(encoding="utf-8")))
    if a.do == "server-sync":
        if a.background:
            if "server" in slots.c:
                server.sync_in_background(slots.folder)
                print(f"The sync runs on its own; see {slots.folder / 'server-sync.log'}")
            return
        servers = server.ServerSlots(slots)
        if a.stop:
            if not servers.stop_sync():
                raise Trouble("the sync didn't stop within a minute")
            return
        server.install_agent(servers)
        servers.sync()
        return
    if a.do == "claim" and a.server:
        if a.pc or a.within is not None:
            raise Trouble("--server is for plain slots, without --pc or --within")
        name, claim = server.ServerSlots(slots).claim(a.who, a.what, a.slots, a.minutes, a.wait,
                                                      read_changes(a.changes, slots.c["ui_mods"] if a.no_ui else ()))
        print(f"Claim {name}: server slot {', '.join(map(str, claim['slots']))}, for {a.minutes:g} minutes. Release it when you are done.")
        return
    # A claim of the server's starts with an s; the PC's are six hex digits.
    if getattr(a, "claim", "").startswith("s"):
        on_server(server.ServerSlots(slots), a)
        return
    if a.do == "debug":
        raise Trouble("debug works on server claims only, which start with s")
    if a.do == "picture":
        raise Trouble("picture works on server claims only, which start with s; on the PC use game-checks/pictures.py")
    if a.do == "host":
        try:
            slots.host()
        except Exception as error:
            slots.log(f"host failed: {error!r}")
            raise
    elif a.do == "own":
        slots.keep_own(a.slot)
    elif a.do == "status":
        status = slots.status()
        if "server" in slots.c:
            status["server"] = server.ServerSlots(slots).status()
        print(json.dumps(status, indent=1) if a.json else describe(status))
    elif a.do == "claim":
        changes = read_changes(a.changes, slots.c["ui_mods"] if a.no_ui else ())
        slots.changes = slots.usual if changes is None else changes
        if a.pc != (a.install or a.in_turn or a.playing):
            raise Trouble("--pc takes --install, for installs, swaps and compiles, --in-turn, for measurements, or --playing, while Alex plays; none goes without --pc")
        if not a.pc and not a.why_pc:
            raise Trouble(f"a copy on this PC needs --why-pc ({', '.join(WHY_PC)}). If nothing needs the PC, use --server")
        name, claim = slots.claim(a.who, a.what, a.slots, a.pc, a.minutes, a.wait, a.within, in_turn=a.in_turn, playing=a.playing, why_pc=a.why_pc)
        if (a.install or a.playing) and "server" in slots.c and not server.ServerSlots(slots).stop_sync():
            print("The sync to the server still reads the mods; it didn't stop within a minute.", file=sys.stderr)
        print(f"Claim {name}: {'the whole PC' if a.pc else 'slot ' + ', '.join(map(str, claim['slots']))}, for {a.minutes:g} minutes. Release it when you are done.")
        if claim.get("ends"):
            print(f"It ends at {datetime.fromtimestamp(claim['ends']):%H:%M} at the latest, also while a test runs.")
        if claim.get("fills"):
            print(f"An install waits, and this fills the gap before it. So it ends after {a.within:g} minutes, or {slots.c['gap_minutes']} minutes after the last test ahead of the install, and can't be renewed.")
    elif a.do == "renew":
        slots.renew(a.claim, a.minutes)
    elif a.do == "release":
        sync_next = "server" in slots.c and not a.no_sync and slots.ends_install(a.claim)
        known, unsynced = slots.release(a.claim, a.synced)
        print("Released." if known else "It was gone already.")
        if sync_next and not unsynced:
            server.sync_in_background(slots.folder)
            print(f"The server is being brought up to date; see {slots.folder / 'server-sync.log'}")
        if unsynced:
            print("The played profile changed and the test profile didn't, so no test starts until it is brought up to date under a --pc claim, or released with --synced.")
    elif a.do in ("run", "start"):
        env = dict(e.split("=", 1) if "=" in e else (e, "1") for e in a.env)
        if a.do == "run":
            problems, version = slots.run(a.claim, a.plan, a.out, a.draw_every, a.max_minutes, env)
            print(f"Recorded in {a.out}. Installed version {version}.")
        else:
            problems = slots.start(a.claim, a.visit, env)
        if problems:
            raise Trouble("; ".join(problems))
        print("Finished." if a.do == "run" else "Ready.")
    elif a.do == "send":
        show(slots.send(a.claim, a.commands, a.copy))
    elif a.do == "stop":
        slots.stop(a.claim, a.out)
    elif a.do == "stop-all":
        if "server" in slots.c:
            try:
                server.ServerSlots(slots).stop_all()
            except server.ServerTrouble as error:
                print(f"The server's tests may still run: {error}", file=sys.stderr)
        if not slots.stop_all(a.who):
            raise Trouble("Mod Organizer is still open; close it by hand")
        print("All tests are stopped, and none starts for the next 10 minutes. Starting the game or Mod Organizer keeps them away after that.")


if __name__ == "__main__":
    sys.modules.setdefault("game", sys.modules[__name__])      # server.py imports the lock from here
    try:
        main()
    except (Trouble, NotNow, server.ServerTrouble) as error:
        later = isinstance(error, (NotNow, Cut, server.ServerNotNow))
        print(f"{'Not now: ' if later else ''}{error}", file=sys.stderr)
        sys.exit(2 if later else 1)
