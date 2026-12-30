"""A queue for pictures from the game, so that a thread that only wants to see something needs no copy of its own. See README.md.

python picture_queue.py add --as "<thread title>" --series series.json [--build 1a2b3c4d | --not-build 1a2b3c4d]
python picture_queue.py status [<request>]
python picture_queue.py withdraw <request>
python picture_queue.py serve

add, status and withdraw only touch files, so they also work where the game doesn't run, such as through folder access.
Exit code 0: done. 1: it went wrong. 2: status <request>: not finished yet. 3: finished, but pictures are missing.
"""
import argparse
import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "game-slots"))
from checks import ROOM                                             # noqa: E402
from game import Cut, NotNow, Slots, Trouble, locked, patiently          # noqa: E402
from session import MENUS, CantTell, Game                                  # noqa: E402

# pictures.py is only imported where it is needed: it brings checks along, and check.py imports this file.
TRIES = 2               # for each entry; one that crashes the game must not do so forever
GONE = 120              # seconds without a sign of life, after which another process may serve the queue
FAIR_MINUTES = 5        # then a copy is given back if someone waits for one
OVERDUE = 3600          # a request this old with nobody at work is worth shouting about


class Replaced(Exception):
    """Another process serves the queue now, or nothing is left to do."""


class Queue:
    """A folder for each request: request.json from whoever asks, result.json and the pictures from whoever serves."""

    def __init__(self, folder, clock=time.time):
        self.folder, self.clock = Path(folder), clock
        self.all = self.folder / "asked"        # not "requests": copies of this file from before December 26 look there, and know less

    # ------------------------------------------------------------ requests
    def add(self, who, series, build="", not_build=""):
        if not isinstance(series, list) or not series:
            raise ValueError("a series is a list with at least one entry")
        names_of(series)
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        name = f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        temp = self.folder / "new" / name       # nobody sees it before it is complete
        temp.mkdir(parents=True)
        self.all.mkdir(exist_ok=True)
        write(temp / "request.json", {"who": who, "at": f"{now:%Y-%m-%dT%H:%M:%SZ}", "build": build, "not_build": not_build, "series": series})
        patiently(lambda: os.replace(temp, self.all / name))
        return name

    def names(self):
        return sorted(f.name for f in self.all.iterdir()) if self.all.is_dir() else []

    def read(self, name):
        """The request, with what became of each of its entries."""
        folder = self.all / name
        if not re.fullmatch(r"[\w-]+", name) or not (folder / "request.json").exists():
            raise ValueError(f"there is no request {name}")
        request, file = load(folder / "request.json"), folder / "result.json"
        request["entries"] = load(file) if file.exists() else [{"state": "waiting", "tries": 0} for _ in request["series"]]
        if (folder / "withdrawn").exists():
            for e in request["entries"]:
                e["state"] = "withdrawn" if e["state"] == "waiting" else e["state"]
        return request

    def withdraw(self, name):
        self.read(name)
        (self.all / name / "withdrawn").touch()

    def note(self, name, number, **what):
        """Writes down what became of an entry. Only the one process that serves the queue does this."""
        entries = self.read(name)["entries"]
        entries[number] |= what
        write(self.all / name / "result.json", entries)

    def waiting(self, build=None, but=()):
        """(entries done or tried so far, request, number of its next entry) of each request that isn't finished. `but` are
        pairs of a request and a number to leave out."""
        found = []
        for name in self.names():
            r = self.read(name)
            left = [n for n, e in enumerate(r["entries"]) if e["state"] == "waiting" and (name, n) not in but]
            fits = build is None or (not r["build"] or r["build"] == build) and r["not_build"] != build
            if left and fits:
                found.append((sum(e["tries"] for e in r["entries"]), name, left[0]))
        return found

    def next(self, build, but=()):
        """Each request gets one entry in turn, so that a long one doesn't hold up the short ones."""
        return min(self.waiting(build, but), default=(0, None, None))[1:]

    # ------------------------------------------------------------ why nothing happens
    def fail(self, why):
        """Keeps why no pictures can be taken, for whoever asks. Only serve.log would know otherwise."""
        write(self.folder / "failed.json", {"why": why, "at": self.clock()})

    def recovered(self):
        (self.folder / "failed.json").unlink(missing_ok=True)

    def alarm(self):
        """What is wrong with the queue, in loud words, or "". Only while something waits."""
        waiting = self.waiting()
        if not waiting:
            return ""
        lines = []
        if (file := self.folder / "failed.json").exists():
            f = load(file)
            lines.append(f"!!! THE QUEUE FAILED {ago(self.clock() - f['at'])} AGO: {f['why']}")
        now = self.server()
        oldest = min(datetime.strptime(self.read(name)["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() for _, name, _ in waiting)
        if (not now or not now["claim"]) and self.clock() - oldest > OVERDUE:
            lines.append(f"!!! A REQUEST HAS WAITED {ago(self.clock() - oldest)} AND NO GAME IS TAKING PICTURES.")
        if lines:
            copied = datetime.fromtimestamp((HERE / "picture_queue.py").stat().st_mtime, timezone.utc)
            lines.append(f"!!! This copy of the tools is from {copied:%Y-%m-%d}. If main has changed since, update {HERE.parent} from it.")
        return "\n".join(lines)

    # ------------------------------------------------------------ who serves
    def server(self):
        file = self.folder / "server.json"
        found = load(file) if file.exists() else None
        return found if found and self.clock() - found["beat"] < GONE else None

    def lead(self, token, claim=""):
        """Only one process serves the queue. One with a running game takes over from one that still waits for its turn."""
        with locked(self.folder / "lock"):
            now = self.server()
            if now and now["token"] != token and (now["claim"] or not claim):
                return False
            write(self.folder / "server.json", {"token": token, "claim": claim, "beat": self.clock()})
            return True

    def beat(self, token):
        with locked(self.folder / "lock"):
            now = self.server()
            if not now or now["token"] != token:
                return False
            write(self.folder / "server.json", {**now, "beat": self.clock()})
            return True

    def resign(self, token, seen):
        """False if a request came in that this process hasn't looked at. Whoever left it saw that someone serves."""
        with locked(self.folder / "lock"):
            now = self.server()
            if now and now["token"] == token:
                if set(self.names()) - seen:
                    return False
                (self.folder / "server.json").unlink()
            return True

    @contextlib.contextmanager
    def beating(self, token):
        over = threading.Event()

        def go_on():
            while not over.wait(GONE / 4):
                with contextlib.suppress(OSError, Trouble):
                    self.beat(token)
        threading.Thread(target=go_on, daemon=True).start()
        try:
            yield
        finally:
            over.set()


def ago(seconds):
    return f"{seconds / 3600:.0f} h" if seconds >= 5400 else f"{max(seconds, 0) / 60:.0f} min"


def names_of(series):
    from pictures import read_series
    return read_series(series)


def load(file):
    return json.loads(patiently(lambda: file.read_text(encoding="utf-8")))


def write(file, what):
    temp = file.with_suffix(f".{secrets.token_hex(3)}.tmp")
    temp.write_text(json.dumps(what, indent=1), encoding="utf-8")
    patiently(lambda: os.replace(temp, file))


USUAL = frozenset(MENUS)        # a copy, because some files of checks add the menus that they leave open


def fit(game):
    """Why no picture should be taken in this game now, or None. Some menus stay for good, such as the HUD of power armor."""
    s = game.state()
    left = ", ".join(sorted(set(s["menus"]) - USUAL))
    return f"these menus are open: {left}" if left else "it is paused" if s["paused"] else None


def queue_of(slots):
    return Queue(Path(slots.folder).resolve().parent / "pictures")


# ---------------------------------------------------------------- serving
def missing_part(entry, folder):
    """The entry without the poses, or a lineup without the wearers, that are there already."""
    if "lineup" in entry:
        from pictures import lineup_names
        return {**entry, "lineup": [m for m in entry["lineup"] if not all((folder / n).exists() for n in lineup_names(entry, m))]}
    if "gun" not in entry:
        return entry
    there = lambda pose: all((folder / n).exists() for n in names_of([{**entry, "poses": [pose]}]))
    return {**entry, "poses": [p for p in entry.get("poses", ["hip"]) if not there(p)]}


class Server:
    def __init__(self, slots, queue, token, say=print, studio=None, play=Game):
        from pictures import Studio
        self.slots, self.queue, self.token, self.say, self.studio, self.play = slots, queue, token, say, studio or Studio, play
        self.seen, self.taken = set(), 0

    def claim(self, wait):
        """Queues for a copy, but only as long as there is something to do and nobody hands over a running one."""
        slots, sleep = self.slots, self.slots.sleep

        def while_needed(seconds):
            if not self.queue.waiting() or not self.queue.beat(self.token):
                raise Replaced
            sleep(seconds)
        slots.sleep = while_needed
        try:
            claim = slots.claim("Picture queue", "pictures that threads asked for", minutes=20, wait=wait, steps=True, why_pc="pictures")[0]
        finally:
            slots.sleep = sleep
        if self.queue.beat(self.token) and self.queue.lead(self.token, claim):
            return claim
        slots.release(claim)
        raise Replaced

    def serve(self, claim=None, began=0, wait=120):
        """Until nothing is left that fits the installed build. `claim` has a running game, which started at `began`."""
        barren = 0
        with self.queue.beating(self.token):
            while True:
                self.seen = set(self.queue.names())
                if not claim and not self.queue.waiting():
                    if self.queue.resign(self.token, self.seen):
                        return
                    continue
                before = self.taken
                try:
                    if claim:
                        go_on = self.session(claim, began)
                    else:
                        go_on = self.session(self.claim(wait))
                except Replaced:
                    self.say("nothing is left, or another process does the rest")
                    if self.queue.resign(self.token, self.seen):
                        return
                    continue
                except (NotNow, Trouble) as error:
                    self.say(f"stopped: {error}")
                    if isinstance(error, Trouble) and not isinstance(error, Cut):      # NotNow and Cut are the usual "someone else has the PC"
                        self.queue.fail(str(error))
                    go_on = True
                    # Never keep starting games that lead to nothing. A handed over one that is of no use doesn't count.
                    barren = 0 if self.taken > before else barren + (not claim)
                    if barren >= 2 or isinstance(error, NotNow):
                        self.say("the requests stay in the queue")
                        self.queue.resign(self.token, set(self.queue.names()))
                        return
                if not go_on and self.queue.resign(self.token, self.seen):
                    return
                claim = None
                self.queue.lead(self.token)      # without a game, so that someone can hand one over

    def session(self, claim, began=None):
        """One game. True if there may be more to do in another one."""
        slots, queue, mine = self.slots, self.queue, True
        try:
            build, tried = slots.installed()["version"], set()      # the second try gets another game
            if not queue.next(build)[0]:
                self.say(f"nothing in the queue is for build {build}")
                return False
            start = slots.clock()
            if began is None:
                began = start
                if problems := slots.start(claim, ROOM):
                    raise Trouble("; ".join(problems))
                game = self.play(slots, claim, began)
                fresh = lambda: game.reload(base=True)
            else:
                with slots.state() as (s, _):       # it may run in Mod Organizer or without it, and that decides where it saves
                    slots.changes = s["claims"][claim].get("changes")
                game = self.play(slots, claim, began)
                fresh = game.back
            try:
                # The same numbers as for checks, whose games come here too.
                game.set(agility=5, intelligence=5, endurance=5)
                fresh()
            except (CantTell, ValueError) as error:
                raise Trouble(f"this game can't be used: {error}") from None
            with slots.state() as (s, _):
                pid = s["games"][str(s["claims"][claim]["slots"][0])]["process"][0]
            while True:
                self.seen = set(queue.names())
                name, number = queue.next(build, tried)
                if not name:
                    return bool(queue.waiting(build))
                slots.renew(claim, 20)
                if why := fit(game):        # before the entry's try is counted, because it's not to blame
                    raise Trouble(f"this game can't be used any more: {why}")
                tried.add((name, number))
                self.one(game, pid, claim, build, name, number)
                if by := slots.pc_wanted(claim):
                    self.say(f"{by} waits for the whole PC, so this game is closed")
                    return True
                if slots.clock() - start > FAIR_MINUTES * 60 and self.others_wait():
                    self.say("someone waits for a copy, so this one is given back")
                    return True
        finally:
            try:
                slots.stop(claim)
            except Trouble:
                pass            # the claim is gone, and with it the game
            finally:
                slots.release(claim)
                slots.changes = slots.usual

    def others_wait(self):
        with self.slots.state() as (s, _):
            return any(c["waiting"] for c in s["claims"].values())

    def one(self, game, pid, claim, build, name, number):
        folder, request = self.queue.all / name, self.queue.read(name)
        entry, tries = request["series"][number], request["entries"][number]["tries"]
        self.queue.note(name, number, tries=tries + 1)      # before it, in case this process ends in the middle

        def say(text):
            self.say(f"{name} {text}")
            with open(folder / "notes.txt", "a", encoding="utf-8") as f:
                f.write(f"Build {build}. {text}\n")

        def finish(why, last):
            wanted = names_of([entry])
            files = [n for n in wanted if (folder / n).exists()]
            there = files == wanted         # it can also go wrong after the last picture
            self.taken += there
            if there:
                self.queue.recovered()
            if why:
                say(f"{entry['item']}, {entry['subject']}: try {tries + 1} of {TRIES} {'ended badly' if there else 'left pictures out'}, {why}")
            self.queue.note(name, number, state="taken" if there else "missing" if last else "waiting", why="" if there else why or "the pictures weren't saved", files=files,
                            builds=sorted({*request["entries"][number].get("builds", []), build}))
        last_try = tries + 1 >= TRIES
        try:
            self.studio(game, pid, folder, say).take(missing_part(entry, folder))
        except Trouble as error:
            with self.slots.state() as (s, _):
                ours = claim in s["claims"]
            if ours:
                finish(str(error), last_try)
            else:                       # someone stopped all tests, which says nothing about this entry
                self.queue.note(name, number, tries=tries)
            raise
        except (CantTell, ValueError, KeyError, IndexError, TypeError, OSError) as error:
            finish(str(error) if isinstance(error, CantTell) else f"{type(error).__name__}: {error}", last_try)
            try:
                game.back()
            except (CantTell, ValueError) as worse:
                raise Trouble(f"this game can't be used any more: {worse}") from None
        else:
            finish("", True)


# ---------------------------------------------------------------- starting it
def launch(slots_folder, log, *more):
    """A process of its own that outlives this one. Not from another job than this terminal's: if that ends with the terminal,
    the claim runs out, its game is ended, and the requests stay."""
    installed = log.parent / "tools" / "game-checks" / "picture_queue.py"      # whoever hands over may have an older one
    command = [sys.executable, str(installed if installed.exists() else HERE / "picture_queue.py"), "--slots", str(slots_folder), "serve", *more]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with open(log, "a", encoding="utf-8") as out:
        subprocess.Popen(command, cwd=log.parent, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out)


def hand_over(slots, claim, began, out=None, say=print, launch=launch):
    """Gives a claim with a running game in the test room to the queue, if that has something to do. Collects the logs first.
    False if the caller has to close the game and release the claim itself. Never spoils what the caller did before."""
    if slots.changes:       # requests are for the installed list, and the process that serves them would note its build
        return False
    queue, token = queue_of(slots), secrets.token_hex(4)
    try:
        if not queue.names() or not queue.next(slots.installed()["version"])[0]:
            return False
        if by := slots.pc_wanted(claim):
            say(f"The picture queue doesn't take this game: {by} waits for the whole PC.")
            return False
        if why := fit(Game(slots, claim, began)):
            say(f"The picture queue doesn't take this game: {why}.")
            return False
        with slots.state() as (s, _):
            slot = s["claims"][claim]["slots"][0]
            since = s["games"][str(slot)]["since"]
        if not queue.lead(token, claim):
            say("The picture queue doesn't take this game: another one is taking the pictures.")
            return False
        if out:
            slots.collect([slot], Path(out), since - 120)
        slots.renew(claim, 5)           # the new process renews it; without one, the game is ended after that
        with slots.state() as (s, _):
            s["claims"][claim] |= {"who": "Picture queue", "what": "pictures that threads asked for"}
        launch(slots.folder, queue.folder / "serve.log", "--token", token, "--claim", claim, "--began", str(began))
        say("This game now takes the pictures that other threads asked for, and closes after that.")
        return True
    except (OSError, ValueError, KeyError, CantTell, Trouble) as error:
        say(f"the picture queue can't use this game: {error}")
        with contextlib.suppress(OSError, ValueError, Trouble):
            queue.resign(token, set(queue.names()))
        return False


# ---------------------------------------------------------------- command line
def describe(queue, name=None):
    lines = [alarm] if (alarm := queue.alarm()) else []
    if not name:
        now = queue.server()
        lines.append("A game is taking pictures" if now and now["claim"] else "Waiting for a free copy of the game" if now else "Nobody serves the queue right now")
    names = [name] if name else queue.names()
    for n in names:
        r = queue.read(n)
        count = {s: sum(e["state"] == s for e in r["entries"]) for s in ("waiting", "taken", "missing", "withdrawn")}
        if not name and not count["waiting"] and n not in names[-5:]:
            continue
        only = f", only build {r['build']}" if r["build"] else f", not build {r['not_build']}" if r["not_build"] else ""
        lines.append(f"{n}  {r['who']}: {', '.join(f'{c} {s}' for s, c in count.items() if c)}{only}")
        if name:
            for e, wanted in zip(r["entries"], r["series"]):
                lines.append(f"  {e['state']:9} {wanted['item']}, {wanted['subject']}{': ' + e['why'] if e.get('why') else ''}"
                             f"{' (build ' + ', '.join(e['builds']) + ')' if e.get('builds') else ''}")
                lines += [f"            {f}" for f in e.get("files", [])]
            if len({b for e in r["entries"] for b in e.get("builds", [])}) > 1:
                lines.append("  These are from more than one build, so don't compare them with each other.")
            lines.append(f"  in {queue.all / n}")
    return "\n".join(lines)


def main(argv=None):
    installed = HERE.parents[2] / "game"        # as in Stream Work\_slots: pictures\tools\game-checks next to game
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slots", default=installed if (installed / "config.json").exists() else None, help="the game-slots folder; the queue is in the folder pictures next to it")
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("add")
    p.add_argument("--as", dest="who", required=True, help="the thread's title")
    p.add_argument("--series", required=True, help="a JSON list of what to take, see README.md")
    only = p.add_mutually_exclusive_group()
    only.add_argument("--build", default="", help="only on this build, such as 1a2b3c4d")
    only.add_argument("--not-build", default="", help="on any build but this one, such as the one before an install")
    sub.add_parser("status").add_argument("request", nargs="?")
    sub.add_parser("withdraw").add_argument("request")
    p = sub.add_parser("serve")
    p.add_argument("--wait", type=float, default=120, help="minutes to queue for a free copy of the game")
    for hidden in ("--token", "--claim", "--began"):
        p.add_argument(hidden, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.slots:
        ap.error("--slots is needed, the game-slots folder with config.json")
    queue = Queue(Path(a.slots).resolve().parent / "pictures")
    try:
        if a.do == "add":
            series = json.loads(Path(a.series).read_text(encoding="utf-8-sig"))
            name = queue.add(a.who, series, a.build, a.not_build)
            print(f"Request {name}. The pictures get to {queue.all / name}")
            if alarm := queue.alarm():
                print(alarm)
            if queue.server():
                print("Someone serves the queue already.")
            elif os.name == "nt":
                launch(a.slots, queue.folder / "serve.log")
                print("Started a process that takes them as soon as a copy of the game is free.")
            else:
                print("Nobody serves the queue right now. The next check run that ends takes them. To have them without one, run "
                      "picture_queue.py serve in a session on the PC.")
        elif a.do == "status":
            print(describe(queue, a.request))
            if a.request:
                states = {e["state"] for e in queue.read(a.request)["entries"]}
                return 2 if "waiting" in states else 3 if states != {"taken"} else 0
        elif a.do == "withdraw":
            queue.withdraw(a.request)
            print("Withdrawn. What was taken stays.")
        else:
            queue.folder.mkdir(parents=True, exist_ok=True)
            token = a.token or secrets.token_hex(4)
            if not queue.lead(token, a.claim or ""):
                print("Someone serves the queue already.")
                return 0
            say = lambda text: print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}", flush=True)
            slots = Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
            try:
                Server(slots, queue, token, say).serve(a.claim, float(a.began or 0), a.wait)
            except Exception as error:      # such as two files of different ages
                queue.fail(f"{type(error).__name__}: {error}")
                queue.resign(token, set(queue.names()))
                raise
    except (ValueError, KeyError, OSError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
