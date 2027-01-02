"""Checks a round of the mod list in the real game, before Alex plays it. See README.md.

Each call also needs --slots "<game-slots folder>" and --as "<thread title>".

python check.py --round round.json --out results\\name             every check
python check.py --out results\\name --only util-load,health-500    some of them
python check.py --out results\\name --file my_checks.py            util-load, plugins and the checks in that file
python check.py --round round.json --out results\\name --file extra/parts_and_reloads.py --full --copies 4
                                                                 everything, shared between up to four copies of the game
python check.py --round round.json --out results\\name --prove     and whether each one notices a fault

Exit code 0: everything passed. 1: something failed. 2: not now, someone else has the PC.
3: nothing failed, but a check couldn't measure or didn't notice its fault.
"""
import argparse
import contextlib
import importlib.util
import json
import subprocess
import sys
import time
import traceback
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "game-slots"))
from checks import CHECKS, ROOM, Wrong          # noqa: E402
from game import Cut, NotNow, Slots, Trouble, read_changes         # noqa: E402
from on_server import ServerCopy                # noqa: E402
from picture_queue import hand_over             # noqa: E402
from session import CantTell, Game              # noqa: E402


def read_kit(round):
    """The items of the round's test kit. Two checks that want the same one share it, and the larger count wins."""
    kit = {}
    for section in round.get("sections", []):
        for owner in [section, *section.get("items", [])]:
            for entry in owner.get("kit", []):
                key = entry["plugin"].lower(), int(entry["id"], 16)
                if key not in kit or kit[key].get("count", 1) < entry.get("count", 1):
                    kit[key] = {"label": f"{entry['plugin']} {entry['id']}", **entry}
    return list(kit.values())


def load_file(path):
    """Runs a thread's own file of checks. Its @check adds them to CHECKS like those in checks.py. Returns their names.
    A file that borrows functions from another file gets that file's checks registered too. Those are left out."""
    known = [c.id for c in CHECKS]
    spec = importlib.util.spec_from_file_location("extra_checks", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    CHECKS[len(known):] = [c for c in CHECKS[len(known):] if c.run.__module__ == "extra_checks"]
    names = [c.id for c in CHECKS[len(known):]]
    if getattr(module, "PC_ONLY", False):
        for c in CHECKS[len(known):]:
            c.pc = True
    if double := {n for n in names if (known + names).count(n) > 1}:
        raise ValueError(f"there is a check called {', '.join(sorted(double))} already")
    if not names:
        raise ValueError(f"{path} has no function with @check")
    return names


def exit_code(results):
    if any(r["state"] == "failed" for r in results):
        return 1
    return 3 if any(r["state"] == "unknown" or r.get("notices_fault") is False for r in results) else 0


def attempt(check, game, kit):
    """(state, note): passed, partly, failed, or unknown if the check itself didn't work."""
    try:
        if check.controls:
            game.ready()
        note = check.run(game, kit)
        return ("partly" if check.left else "passed"), note
    except Wrong as error:
        return "failed", str(error)
    except CantTell as error:
        return "unknown", str(error)
    except (Trouble, NotNow):       # the game or the claim is gone, which the caller deals with
        raise
    except Exception as error:      # a mistake in one check mustn't cost the copy the rest of them
        return "unknown", f"{type(error).__name__}: {error}"


EVERYWHERE = "util-load", "plugins"      # each copy of the game does these
MARKS = ".board"
OLDEST = 45     # minutes after which a game is no longer left open for others
SPOILS = "tina-barrels", "tina-barrels-2"       # the camera leaves the player for good: no more pictures or shots in this game, so they run last
RESTARTS = 2        # new games for the rest of a run whose game stopped


class Stuck(Exception):
    """A menu that can't be closed: every later check in this game would get no answer."""


class NothingLeft(Exception):
    """The other copies took the last checks while this one was still waiting."""


def without_own_list(chosen):
    """The checks for a run without a list of its own, and the names of those that need one."""
    return [c for c in chosen if not c.own_list], [c.id for c in chosen if c.own_list]


class Board:
    """Hands out the checks. With a folder, several calls share them: whoever makes a check's folder first has it."""

    def __init__(self, chosen, folder=None, copy=1, seconds=None, server=False, mixed=False):
        """server: the board as a server copy sees it, without the checks that need the PC."""
        self.folder, self.copy, self.taken, self.server = folder, copy, set(), server
        groups = {}
        for c in chosen:
            if c.id not in EVERYWHERE:
                groups.setdefault(c.group or c.id, []).append(c)
        self.groups = {}
        if server:
            groups = {k: g for k, g in groups.items() if not any(c.pc for c in g)}
        # The longest first, or one copy ends up with it when the others are done. One that was never timed may be long.
        def order(item):
            group = item[1]
            # Give PC workers first pick of the work that Ubuntu can't take.
            shared = mixed and not any(c.pc for c in group)
            return self.turn(group), shared, -sum((seconds or {}).get(c.id, 1e6) for c in group)

        for key, group in sorted(groups.items(), key=order):
            self.groups[key] = group

    @staticmethod
    def turn(group):
        return 0 if any(c.fresh for c in group) else 4 if any(c.id in SPOILS for c in group) else 3 if any(c.last for c in group) else 2 if any(c.alone for c in group) else 1

    def mark(self, name):
        """Whether this copy is the first to ask for it."""
        if self.folder:
            try:
                (self.folder / name).mkdir()
                return True
            except FileExistsError:
                return False
        new = name not in self.taken
        self.taken.add(name)
        return new

    def left(self):
        return [k for k in self.groups if not ((self.folder / f"check-{k}").exists() if self.folder else f"check-{k}" in self.taken)]

    def next(self, fresh=False):
        """The next checks to do, which belong together, or None."""
        for key in self.left():
            group = self.groups[key]
            if (self.turn(group) == 0 or not fresh) and self.mark(f"check-{key}"):
                return group
        return None

    def rest(self):
        found = []
        while group := self.next():
            found.append(group)
        return found

    def playing(self, on):
        if self.folder and not self.server:     # a server copy shares no settings with the others
            file = self.folder / f"playing-{self.copy}"
            file.touch() if on else file.unlink(missing_ok=True)

    def others(self):
        return [f for f in self.folder.glob("playing-*") if f.name != f"playing-{self.copy}"] if self.folder else []


def tell(slots, claim, doing, results, of, shared, build):
    """Writes down what a claim is doing, for the view in tools/game-slots/watch.py. A check never fails because of it."""
    with contextlib.suppress(OSError):
        folder = slots.folder / "steps"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.json"):
            if time.time() - old.stat().st_mtime > 86400:
                old.unlink(missing_ok=True)
        counts = {s: sum(r["state"] == s for r in results.values()) for s in ("passed", "partly", "failed", "unknown")}
        temp = folder / f"{claim}.tmp"
        temp.write_text(json.dumps({"doing": doing, "counts": counts, "of": of, "shared": shared, "build": build}), encoding="utf-8")
        temp.replace(folder / f"{claim}.json")


def claim_for(slots, board, who, what, wait, why_pc=None):
    """Queues for a copy, but no longer than there is something to do."""
    sleep = slots.sleep

    def until_nothing_is_left(seconds):
        if not board.left():
            raise NothingLeft
        sleep(seconds)
    slots.sleep = until_nothing_is_left
    try:
        return slots.claim(who, what, minutes=30, wait=wait, steps=True, why_pc=why_pc)[0]
    finally:
        slots.sleep = sleep


def merged(old, new):
    """The worse of two results of the same check, with what is known about its fault."""
    if not old:
        return new
    order = "failed", "unknown", "partly", "passed"
    proof = next((r for r in (old, new) if "notices_fault" in r), {})
    return {**{k: proof[k] for k in ("notices_fault", "with_fault") if k in proof}, **min(old, new, key=lambda r: order.index(r["state"]))}


def reusable(chosen, prove, anyway=False):
    """Whether these checks may share a game with other runs. What a load doesn't undo, such as setgs, an MCM switch or what a
    plugin keeps in memory, could make a later check pass or fail wrongly, so each check has to say that it is safe."""
    return (anyway or not prove) and not any(c.fresh or c.last or c.alone or not (c.again or anyway) for c in chosen if c.id not in EVERYWHERE)


def purpose(chosen, full):
    """What a run is for, in words that someone watching the test view understands."""
    many = f"{len(chosen)} game check{'s' if len(chosen) != 1 else ''}"
    if full:
        return f"Full check of the mod list ({many})"
    areas = list(dict.fromkeys(c.id.split("-")[0] for c in chosen if c.id not in ("util-load", "plugins"))) or ["whether the game loads"]
    return f"{many}: {', '.join(areas[:3])}{f' and {len(areas) - 3} more' if len(areas) > 3 else ''}"


def play(slots, chosen, kit, out, prove, say=print, clock=time.time, who="Game checks", wait=0, board=None, what=None, reuse=False):
    """Runs the checks in one copy of the game and returns {id: result}. Queues for that copy for up to `wait` minutes.
    With a shared board, it does its part of them, and returns None if nothing was left for it.
    When someone waits for the whole PC, it closes the game after the current check and queues again for the rest.
    With reuse, it takes over a running game if there is one, and leaves its own open for the next run. What fails in a game that
    was taken over runs again in a new one, and only that counts."""
    results, shared = {}, board is not None
    server = getattr(slots, "server", False)        # a copy on the Linux server
    board = board or Board(chosen)
    what = what or purpose(chosen, False)
    everywhere = {c.id: c for c in chosen if c.id in EVERYWHERE}
    doubts = {}         # what failed in a game that was taken over, before it ran again in a new one
    deaths, restarts = {}, 0        # {check: how often the game stopped during it}
    mine, first, builds, group = [], None, [], []      # mine: checks that this copy has taken from the board for later

    def session(claim, began, folder, info):
        """One game. Returns who waits for the PC if it stopped for them. info: what is known about a game that was taken over."""
        nonlocal group, reuse, restarts
        group, usable, version, ready, doing, again = [], False, None, False, None, False

        def one(check):
            nonlocal doing
            doing = check.id
            slots.renew(claim, 20)
            tell(slots, claim, check.id, results, len(chosen), shared, builds[-1])
            start = clock()
            state, note = attempt(check, game, kit)
            result = {"state": state, "note": note} | ({"left": check.left} if state == "partly" else {})
            if prove and check.fault and state in ("passed", "partly") and (check.id not in EVERYWHERE or board.mark(f"prove-{check.id}")):
                with check.fault(game, kit):
                    found, why = attempt(check, game, kit)
                result |= {"notices_fault": found == "failed", "with_fault": why}
            say(f"{state:8} {check.id}: {note}" + (f"\n         with a fault: {found}, {why}" if "with_fault" in result else ""))
            keep(check.id, result | ({"reused": True} if info else {}) | ({"in_a_used_game": doubts[check.id]} if check.id in doubts else {}) | {"seconds": round(clock() - start, 1)})
            if check.controls:
                with contextlib.suppress(CantTell, ValueError, KeyError):
                    if game.calm():
                        say(f"{check.id} left a fight behind, which was ended")
                open_menu = False
                with contextlib.suppress(CantTell, ValueError, KeyError):   # a game that doesn't answer shows up at the next check
                    open_menu = not game.unstick()
                if open_menu:
                    raise Stuck(f"{check.id} left a menu open that doesn't close")
                # A player who can't get out of power armor would fail every gun check after this one.
                if state in ("failed", "unknown") and game.in_a_suit():
                    raise Stuck(f"{check.id} left the player in power armor")

        def keep(id, result):
            at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            results[id] = merged(results.get(id), {**result, "at": at, "build": builds[-1]})

        def several(checks):
            for check in checks:
                one(check)

        def leave_open():
            """For the next run, if this game is as good as new. It has to have passed what is only checked at its start."""
            start = info["start"] if info else {id: results.get(id) for id in EVERYWHERE}
            if prove or not (reuse and base and all(r and r["state"] == "passed" for r in start.values())) or \
                    any(r["state"] not in ("passed", "partly") for r in results.values()) or clock() - game.began > OLDEST * 60:
                return False
            try:
                with slots.state() as (s, _):
                    number, since = s["claims"][claim]["slots"][0], s["games"][str(s["claims"][claim]["slots"][0])]["since"]
                slots.collect([number], Path(folder), since - 120)
                return slots.park(claim, version, {**base, "version": version, "start": start})
            except (OSError, KeyError, Trouble) as error:
                say(f"this game can't stay open: {error}")
                return False

        def wanted():
            """Only asked after a group of checks, so that every game gets something done."""
            return (board.left() or mine) and slots.pc_wanted(claim)

        try:
            board.playing(True)
            builds.append(slots.installed()["version"])
            version = builds[-1]
            game = Game(slots, claim, began)
            if info:
                try:
                    if info["version"] != version:
                        raise CantTell("something else is installed now")
                    game.again(info)
                except (CantTell, Trouble, ValueError, KeyError, OSError) as error:
                    say(f"a new game is needed: {error}")
                    slots.stop(claim)
                    slots.sleep(2)
                    info = None
                    game = Game(slots, claim, clock())
                else:
                    say("goes on in a game that another run left open")
                    for id in EVERYWHERE:
                        if id in everywhere:
                            keep(id, {**info["start"][id], "note": f"When this game started for an earlier run: {info['start'][id]['note']}"})
            if info:
                pass
            elif problems := slots.start(claim, ROOM):
                note = f"The game didn't get to the test room: {'; '.join(problems)}."
                say(note)
                keep("util-load", {"state": "failed", "note": note})
                return None
            ready = True        # from here on, a game that stops is worth another one
            if "util-load" in everywhere and not info:
                one(everywhere["util-load"])
            # Reloads and action points depend on these, so every check starts from the same numbers.
            if not info:
                with contextlib.suppress(CantTell):     # the checks themselves will say what is wrong with the game
                    game.set(agility=5, intelligence=5, endurance=5)
            while group := board.next(fresh=True):
                several(group)
                if by := wanted():
                    return by
            base = info
            if not info and (board.left() or mine or "plugins" in everywhere):
                # The way the tests start a game doesn't tell plugins about a new game, and some wait for that. Loading does.
                try:
                    base = game.base()
                except (CantTell, ValueError, KeyError, OSError) as error:
                    say(f"no save was loaded, so some plugins may not be at work: {error}")
            if "plugins" in everywhere and not info:
                one(everywhere["plugins"])
            while group := mine.pop(0) if mine else board.next():
                if any(c.alone for c in group) and not server:
                    mine.extend(board.rest())      # so that no other copy starts now
                    while board.others():
                        slots.renew(claim, 20)
                        slots.sleep(3)
                several(group)
                if by := wanted():
                    return by
            if info and (again := [c for c in chosen if c.id not in EVERYWHERE and results.get(c.id, {}).get("state") in ("failed", "unknown")]):
                # The game may be to blame, so a new one decides.
                for c in again:
                    say(f"{c.id} runs again in a new game, because this one wasn't new")
                    doubts[c.id] = results.pop(c.id)
                    mine.append([c])
                reuse = False
                return "a new game"
            usable = not any(c.last or c.id in SPOILS or results[c.id]["state"] == "unknown" for c in chosen if c.id in results)
        except Stuck as error:
            say(str(error))
            rest = [c for c in group or [] if c.id not in results]
            if rest:
                mine.insert(0, rest)
            if restarts < RESTARTS and (mine or board.left()):
                again = True
                restarts += 1
                say("a new game is started for the rest")
                return "a stuck game"
        except NotNow as error:         # an install landed and the server doesn't hold the new list yet: nothing wrong with the list
            say(f"not run: {error}")
        except Cut:                     # it took too long for the gap before an install, so what it was at has to run again
            if rest := [c for c in group or [] if c.id not in results]:
                mine.insert(0, rest)
            return "The next install"
        except Trouble as error:        # the game closed or stopped answering, so the rest can't run
            text = traceback.format_exc(limit=2)
            say(f"stopped: {error}\n{text}")
            during = f" during {doing}" if doing else ""
            keep("util-load", {"state": "failed", "note": f"The game stopped during the checks{during}: {error}."})
            rest = [c for c in group or [] if c.id not in results]
            if doing:
                deaths[doing] = deaths.get(doing, 0) + 1
                if deaths[doing] > 1:       # it may be the cause
                    for c in [c for c in rest if c.id == doing]:
                        keep(c.id, {"state": "unknown", "note": "The game stopped during this check twice."})
                        rest.remove(c)
            try:
                with slots.state() as (s, _):
                    slots.claim_of(s, claim)        # not if the copy was taken: released, or all tests stopped
                again = ready and restarts < RESTARTS
            except Trouble:
                pass
            if again:
                restarts += 1
                if rest:
                    mine.insert(0, rest)
                say("a new game is started for the rest")
                return "a stopped game"
            for check in rest:
                keep(check.id, {"state": "unknown", "note": "The game stopped during this check or before it."})
        finally:
            if builds:
                tell(slots, claim, "", results, len(chosen), shared, builds[-1])
            try:
                if not (usable and not server and (hand_over(slots, claim, game.began, folder, say) or leave_open())):
                    try:
                        slots.stop(claim, folder)
                    except Cut:
                        pass
                    except Trouble as error:        # someone took the copy away; what ran so far still gets written down
                        say(f"the game couldn't be closed: {error}")
                    finally:
                        if not again:       # the next game goes into the same copy, without queueing again
                            slots.release(claim)
            finally:
                board.playing(False)

    def report():
        return {"at": max((r["at"] for r in results.values()), default=""), "build": builds[-1], "minutes": round((clock() - first) / 60, 1), "from": first, "to": clock(), "results": results}

    why_pc = f"{sum(bool(c.pc) for c in chosen)} of {len(chosen)} checks need the PC"      # for claims.log
    held = None         # a copy that stays claimed, to start a new game in it
    while True:
        try:
            claim = held or (claim_for(slots, board, who, what, wait, why_pc) if shared and not mine else None)
            info, held = None, None
            if not claim:
                claim, granted = slots.claim(who, what, minutes=30, wait=wait, steps=True, reuse=(lambda: slots.installed()["version"]) if reuse else None, why_pc=why_pc)
                info = granted.get("reused")
        except NothingLeft:
            break
        except NotNow as error:
            if not builds:
                raise
            say(f"the rest didn't run: {error}")
            break
        began = clock()     # after the wait, so that the logs of the slot's last game don't count
        if shared and not mine and not board.left():
            slots.release(claim)
            break
        first = began if first is None else first
        by = session(claim, began, out / f"part-{len(builds) + 1}" if builds else out, info)
        if not by:
            break
        if by == "a new game":
            continue
        if by in ("a stopped game", "a stuck game"):
            held = claim
            slots.sleep(5)
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / "so-far.json").write_text(json.dumps(report(), indent=1), encoding="utf-8")
        say(f"{by} {'changes the list' if server else 'waits for the whole PC'}, so this game is closed. The rest follows after that.")
    return report() if builds else None


# ------------------------------------------------------------ several copies
def together(reports, chosen):
    """One report from those of all copies. A check that several did counts as its worst result."""
    results = {}
    for copy, report in sorted(reports.items()):
        for id, r in report["results"].items():
            if r["state"] in ("failed", "unknown") and len(reports) > 1:
                r = {**r, "copy": copy}
            results[id] = merged(results.get(id), r)
    first = min(reports.values(), key=lambda r: r["from"])
    # A server running the synced base has a different ID from the PC's private list.
    pc = [r for r in reports.values() if not r.get("server_base")]
    if not pc:
        raise Trouble("no PC report for the full check, see the individual server reports")
    last = max(pc, key=lambda r: r["to"])
    summary = {**first, "build": last["build"], "to": max(r["to"] for r in reports.values())}
    if len(pc) < len(reports):
        summary["server_base"] = True
    summary.update(minutes=round((summary["to"] - first["from"]) / 60, 1), copies=len(reports), results=results)
    return complete(summary, chosen)


def complete(report, chosen):
    for c in chosen:
        report["results"].setdefault(c.id, {"state": "unknown", "note": "It didn't run, because a game stopped before it or the PC wasn't free again.", "at": report["at"], "build": report["build"]})
    return report


def share(launch, copies, chosen, out, sleep=time.sleep):
    """Starts one call of this program per copy, each with its own claim, and puts their results together."""
    marks = out / MARKS
    marks.mkdir(parents=True)
    calls = {n: launch(n) for n in range(1, copies + 1)}
    codes = {}
    while len(codes) < copies:
        for n, call in calls.items():
            if n not in codes and call.poll() is not None:
                codes[n] = call.poll()
                (marks / f"playing-{n}").unlink(missing_ok=True)        # it may have died without saying so
        sleep(1)
    reports = {n: json.loads(f.read_text(encoding="utf-8")) for n in calls if (f := out / f"copy-{n}" / "results.json").exists()}
    if not reports:
        if set(codes.values()) == {2}:
            raise NotNow("no copy of the game was free, see above")
        raise Trouble("none of the calls came back with results, see above")
    return together(reports, chosen)


def mark_server(results):
    """Says where a result comes from, also in the note, which Alex's page shows."""
    for result in results.values():
        result["on"] = "server"
        result["note"] = f"{result.get('note', '')} (server copy, without PrismaUI)".lstrip()


def again_on_pc(report, chosen, run):
    """What failed or couldn't be measured on the server runs again on the PC, which decides until the difference is explained.
    run(checks) returns a report of the PC's. The server's result is kept under on_server."""
    doubted = [c for c in chosen if (r := report["results"].get(c.id)) and r.get("on") == "server" and r["state"] in ("failed", "unknown")]
    if not doubted:
        return []
    groups = {c.group for c in doubted if c.group}
    again = [c for c in chosen if c in doubted or c.group in groups]       # a group only works as a whole
    second = run([c for c in chosen if c in again or c.id in EVERYWHERE])
    if second:
        for name in EVERYWHERE:
            if new := second["results"].get(name):
                report["results"][name] = merged(report["results"].get(name), new)
    for c in again:
        if c.id not in EVERYWHERE and (new := second and second["results"].get(c.id)):
            report["results"][c.id] = {**new, "on_server": report["results"][c.id]}
    return [c.id for c in doubted if report["results"][c.id].get("on") != "server" and report["results"][c.id]["state"] in ("passed", "partly")]


def known_seconds(file):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


ISOLATED = {
    "bullet-time-toggle": "isolated PC list with BulletTime.ini and the game in front",
    "interactions-sexchange": "isolated list with the Quick Start quest",
}


def selection(names, level, targeted):
    if targeted:
        return names, {}
    skip = {name: reason for name, reason in ISOLATED.items() if name in names}
    if level != "release":
        names = [name for name in names if name != "area-cells-time"]
    return [name for name in names if name not in skip], skip


BASE_FILES = {
    "parts_and_reloads", "damage_types", "ak_magazines", "burst", "still_sights",
    "five_fixes", "reload_key", "muzzle_flash", "magazine_ammo", "weapon_keys", "power_armor_guns",
}


def base_workers(chosen):
    """Keep list-specific checks and their groups local. The board respects pc for the whole group."""
    here = Path(__file__).resolve().parent
    reviewed = {here / "checks.py"} | {here / "extra" / (name + ".py") for name in BASE_FILES}
    local = {"test-kit", "test-kit-again", *ISOLATED}
    return [replace(c, pc=True) if c.id in local or c.own_list or Path(c.run.__code__.co_filename).resolve() not in reviewed
            else c for c in chosen]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slots", required=True, help="the game-slots folder with config.json and the shared state")
    ap.add_argument("--as", dest="who", required=True, help="the thread's title, for the claim")
    ap.add_argument("--for", dest="what", help='what the run is for, shown in the test view, such as "Full check of the 6:24 PM install"')
    ap.add_argument("--round", help="the round's file, for its test kit")
    ap.add_argument("--out", required=True)
    ap.add_argument("--level", choices=("routine", "deep", "release"),
                    help="routine uses two reloads per weapon. Release requires --full and adds the sweep and cell timing")
    ap.add_argument("--only", help="names of checks, with commas")
    ap.add_argument("--prove", action="store_true", help="also break each thing on purpose, to see whether its check notices")
    ap.add_argument("--file", action="append", default=[], help="a .py file with more checks; can be given several times")
    ap.add_argument("--full", action="store_true", help="with --file: the usual checks too, not only those of the files")
    ap.add_argument("--list", dest="changes", help="a .json file with changes to the mod list, only for these copies; see tools/game-slots/README.md")
    ap.add_argument("--no-ui", action="store_true", help="without PrismaUI, for checks that aren't about our panels; not for the full check of an install round")
    ap.add_argument("--fresh", action="store_true", help="always start a new game, and close it afterwards")
    ap.add_argument("--reuse-anyway", action="store_true", help="also share a game for checks that aren't marked as safe for that, to find out whether they are; with --prove, whether they still notice a fault there")
    ap.add_argument("--copies", type=int, default=1, help="share the checks between up to so many copies of the game")
    ap.add_argument("--server", type=int, default=0, help="copies on the Linux server besides --copies, for the checks that don't need the PC; with --copies 0, the server only")
    ap.add_argument("--server-base", action="store_true",
                    help="share a round with synced server copies, keeping --list entirely on the PC")
    ap.add_argument("--not-installing", action="store_true", help="with --server: whoever holds the whole PC installs nothing, such as during Alex's play, so server copies don't wait for them")
    ap.add_argument("--copy", type=int, help=argparse.SUPPRESS)      # this call is one of them
    ap.add_argument("--wait", type=float, default=120, help="minutes to queue for a free copy of the game, 120 if left out")
    a = ap.parse_args(argv)
    if a.level == "deep":
        ap.error("--level deep is retired. Omit it for routine checks or use --full --level release for a full release")
    if a.level == "release" and (not a.full or a.only is not None):
        ap.error("--level release requires --full and cannot be combined with --only")
    try:
        extra = [name for file in a.file for name in load_file(file)]
    except (OSError, ValueError) as error:
        ap.error(str(error))
    if (a.level or a.server_base) and a.round and not a.only:
        a.full = True       # installer passes --full only when no options were supplied
    level = a.level or "routine"
    names = a.only.split(",") if a.only else ["util-load", "plugins", *extra] if extra and not a.full else [c.id for c in CHECKS]
    if unknown := set(names) - {c.id for c in CHECKS}:
        ap.error(f"no check called {', '.join(sorted(unknown))}")
    names, skipped = selection(names, level, a.only)
    if not names:
        ap.error("no checks selected, use --only for a dedicated setup")
    out, chosen = Path(a.out), [c for c in CHECKS if c.id in names]
    if out.exists() and not a.copy:
        ap.error(f"{out} already exists; give each session its own folder")
    slots = Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
    try:
        slots.changes = read_changes(a.changes, slots.c["ui_mods"] if a.no_ui else ())
        # The full check of an install round goes through Mod Organizer, because Alex plays through it.
        if slots.changes is None and not (a.round or a.full) and (a.only or a.file):
            slots.changes = slots.usual
    except Trouble as error:
        ap.error(str(error))
    if a.only and set(names).intersection(ISOLATED):
        if not a.changes:
            ap.error("these checks need an explicit isolated --list")
        if a.server or len(names) != 1:
            ap.error("run each isolated setup by itself on the PC")
    if slots.changes is None:
        chosen, left_out = without_own_list(chosen)
        if left_out and not a.copy:
            print(f"Left out, because they only run with --list: {', '.join(left_out)}. Run them by name with --list {{}} file.")
    if not (0 if a.server else 1) <= a.copies <= slots.c["copies"]:
        ap.error(f"--copies can be 1 to {slots.c['copies']}, or 0 with --server")
    if a.server_base:
        if not (a.server and a.round and a.copies and a.changes):
            ap.error("--server-base needs --server, --round, --list and PC copies")
        # Only checks reviewed for the base list. New extra files stay on the PC by default.
        chosen = base_workers(chosen)
    if a.server:
        if a.round and not a.copies:
            ap.error("--round needs --copies 1 or more, so that util-load and plugins run on the installed list with PrismaUI")
        most = slots.c.get("server", {}).get("slots", 3)
        if "server" not in slots.c or not 1 <= a.server <= most:
            ap.error(f"--server can be 1 to {most}, with a \"server\" in config.json")
        if not a.copies:
            if left_out := [c.id for c in chosen if c.pc]:
                chosen = [c for c in chosen if not c.pc]
                if not a.copy:
                    print(f"Left out, because they need the PC: {', '.join(left_out)}")
            if not chosen:
                ap.error("all of these checks need the PC")
    slots.check_level = level
    what = a.what or purpose(chosen, not a.only and (not extra or a.full))
    times = slots.folder / "seconds.json"       # how long each check took the last time
    copies = min(a.copies, len(Board(chosen).groups))
    servers = min(a.server, len(Board(chosen, server=True).groups))
    if a.server and not a.copies:
        servers = max(servers, 1)       # also when all that was asked for is what every copy does at its start
    kit = read_kit(json.loads(Path(a.round).read_text(encoding="utf-8"))) if a.round else []
    if (copies > 1 or servers) and not a.copy:
        call = [sys.executable, "-u", str(Path(sys.argv[0]).resolve()), *(sys.argv[1:] if argv is None else argv)]
        report = share(lambda n: subprocess.Popen([*call, "--copy", str(n)]), copies + servers, chosen, out)
        if servers and copies:
            def on_pc(checks):
                print(f"Again on the PC, because the server's copy didn't pass them: {', '.join(c.id for c in checks if c.id not in EVERYWHERE)}")
                try:
                    return play(slots, checks, kit, out / "again-on-pc", a.prove, who=a.who, wait=a.wait, what=what)
                except NotNow as error:
                    print(f"They couldn't run again: {error}")
            if differ := again_on_pc(report, chosen, on_pc):
                print(f"These passed on the PC and not on the server, so they should stay on the PC until that is explained: {', '.join(differ)}")
    else:
        on_server = bool(a.copy) and a.copy > copies and bool(a.server)
        board = Board(chosen, out / MARKS, a.copy, known_seconds(times), server=on_server, mixed=a.server_base) if a.copy else None
        out = out / f"copy-{a.copy}" if a.copy else out
        say = (lambda text: print(f"[{a.copy}{' server' if on_server else ''}] {text}")) if a.copy else print
        if on_server:
            slots = ServerCopy(slots, None if a.server_base else slots.changes, not_installing=a.not_installing)
            slots.check_level = level
        report = play(slots, chosen, kit, out, a.prove, say, who=a.who, wait=a.wait, board=board, what=what,
                      reuse=not (a.copy or a.round or a.full or a.fresh) and slots.changes is not None and reusable(chosen, a.prove, a.reuse_anyway))
        if a.copy:
            if report:
                if on_server:
                    mark_server(report["results"])
                    if a.server_base:
                        report["server_base"] = True
                out.mkdir(parents=True, exist_ok=True)
                (out / "results.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
            return 0
        complete(report, chosen)
    report["level"] = level
    for name, reason in skipped.items():
        print(f"skipped  {name}: {reason}")
        report["results"][name] = dict(state="skipped", note=reason, at=report["at"], build=report["build"])
    times.write_text(json.dumps(known_seconds(times) | {k: r["seconds"] for k, r in report["results"].items() if "seconds" in r and r.get("on") != "server"}, indent=1), encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    results = list(report["results"].values())
    count = {s: sum(r["state"] == s for r in results) for s in ("passed", "partly", "failed", "unknown", "skipped")}
    print(f"Build {report['build']}, {report['minutes']} minutes" + (f" in {report['copies']} copies" if "copies" in report else "") + ": " + ", ".join(f"{n} {s}" for s, n in count.items()))
    if report.get("server_base"):
        ids = sorted({r["build"] for r in results if r.get("on") == "server"})
        print(f"Synced server builds: {', '.join(ids) or 'no remaining server results'}")
    if older := sorted(k for k, r in report["results"].items() if r["build"] != report["build"] and not (a.server_base and r.get("on") == "server")):
        print(f"Someone installed something in between. These ran on an earlier build: {', '.join(older)}")
    return exit_code(results)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except NotNow as error:
        print(f"Not now: {error}", file=sys.stderr)
        sys.exit(2)
