"""Shows what each copy of the game is testing, who waits, and what finished. See README.md, "The view for Alex".

python watch.py                               prints the view once
python watch.py --issue owner/repo/12         keeps the text of that GitHub issue current, until it is ended

It only reads. It never takes the slot tool's lock, claims anything or touches a game, so a test can't notice it.
"""
import argparse
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from game import DEFAULTS, LISTS, held_for
from pc import PC

HERE = Path(__file__).resolve().parent
GAME = "fallout4"
LOOK, REST, BEAT = 10, 30, 300      # seconds between looks, at least between two updates, and at most between two updates
QUIET = 180                         # a copy that recorded nothing for this long isn't playing a plan any more
KEEP = 15                           # finished tests on the page


def load(file, empty=None):
    """None, or `empty`, if the file isn't there or is being replaced at this moment."""
    for _ in range(5):
        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            break
        except (OSError, ValueError):
            time.sleep(0.05)
    return empty


def write(file, what):
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(what, indent=1), encoding="utf-8")
    os.replace(temp, file)


# ---------------------------------------------------------------- reading
def plan_step(folder, since):
    """How far a copy is with its plan, or None if it has recorded nothing since then."""
    trace, plan = folder / "trace.tsv", folder / "plan-taken.txt"
    try:
        changed, text = trace.stat().st_mtime, trace.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    runs = re.findall(r"(?m)^run\t(\d+)\t([^\t\r\n]+)", text)
    if changed < since or not runs:
        return None
    try:
        total = len(re.findall(r"(?m)^run\s", plan.read_text(encoding="utf-8", errors="replace"))) if plan.stat().st_mtime >= since else 0
    except OSError:
        total = 0
    ended = len(re.findall(r"(?m)^end\t", text))
    if re.search(r"(?m)^suite\tfinished", text):
        return {"text": f"played all {len(runs)} runs" if len(runs) > 1 else f"played {runs[0][1]}", "over": True, "changed": changed}
    number, name = runs[-1]
    of = f" of {total}" if total >= int(number) else ""
    return {"text": f"run {number}{of}: {name}", "over": False, "changed": changed,
            "ended": f"stopped after {ended}{f' of {total}' if total else ''} runs"}


def check_step(file):
    """What check.py wrote down about the checks of a claim, or None."""
    step = load(file)
    if not step:
        return None
    counts = ", ".join(f"{step['counts'][s]} {word}" for s, word in (("failed", "failed"), ("unknown", "couldn't tell"), ("partly", "passed in part"), ("passed", "passed")) if step["counts"].get(s))
    if not step["doing"]:
        return {"text": counts or "no check ran", "over": True, "build": step["build"]}
    shared = " shared between the copies" if step["shared"] else ""
    return {"text": f"checking {step['doing']}, {counts or 'none done'} so far, {step['of']} in all{shared}", "over": False, "build": step["build"],
            "ended": f"stopped during {step['doing']}" + (f", {counts} before" if counts else "")}


def own_list(changes):
    """A list of one's own in words, or None if it is the installed one."""
    if changes is None:
        return None
    name = lambda path: re.split(r"[\\/]", str(path).rstrip("\\/"))[-1]
    parts = [f"{word} {', '.join(map(name, changes[key]))}" for key, word in (("without", "without"), ("add", "plus"), ("replace", "with another")) if changes.get(key)]
    parts += [f"changed {key}" for key in changes if key not in ("without", "add", "replace") and changes[key]]
    return "its own list: " + "; ".join(parts) if parts else "the installed list"


def installed(folder):
    """The build number of the test profile as of the last test, calculated the way Slots.installed does."""
    config = {**DEFAULTS, **load(folder / "config.json", {})}
    profile = Path(config.get("manager", "")).parent / "profiles" / config["profile"]
    try:
        return version(folder / "md5.json", profile, tuple(f.stat().st_mtime_ns for f in (folder / "md5.json", *(profile / name for name in LISTS))))
    except OSError:
        return None


@functools.lru_cache(maxsize=1)
def version(cache, profile, marks):
    """The lists count too, but aren't in md5.json. Reads them only when a file changed (marks), to stay out of Mod Organizer's way."""
    found = {**{name: hashlib.md5((profile / name).read_bytes()).hexdigest() for name in LISTS}, **{k: v[2] for k, v in load(cache, {}).items()}}
    return hashlib.md5(json.dumps(sorted((k.lower(), md5) for k, md5 in found.items())).encode()).hexdigest()[:8]


class Watch:
    def __init__(self, folder, tests, pc=None, clock=time.time):
        self.folder, self.tests, self.pc, self.clock = Path(folder), Path(tests), pc or PC(), clock

    def steps(self, name, claim, state, games, began):
        """{copy: step} of a claim. Whoever has the whole PC may start games past this tool, which only their recordings show."""
        checks, found = check_step(self.folder / "steps" / f"{name}.json"), {}
        for n in claim["slots"]:
            if checks:
                found[n] = checks
                continue
            step, known = plan_step(self.tests / f"copy-{n}", began), state["games"].get(str(n))
            if step:
                found[n] = step
            elif known and known["process"][:2] in games:
                found[n] = {"text": "the game is running", "over": False}
            elif str(n) in {**state.get("requests", {}), **state.get("own_requests", {})}:
                found[n] = {"text": "the game is starting", "over": False}
            else:
                found[n] = {"text": "no game running at the moment", "over": False}
        if claim["pc"]:
            for folder in self.tests.glob("copy-*"):
                step = plan_step(folder, began)
                if step:
                    if not step["over"] and self.clock() - step["changed"] > QUIET:
                        step = {**step, "text": step["ended"], "over": True}
                    found[int(folder.name[5:])] = step
        return dict(sorted(found.items()))

    def look(self):
        now, state = self.clock(), load(self.folder / "state.json")
        if state is None:
            return None
        games = [[p.pid, p.started] for p in self.pc.processes({GAME})]
        memory = load(self.folder / "watch.json", {"seen": {}, "finished": [], "at": None})
        first, gap = memory["at"] is None, memory["at"] is not None and now - memory["at"] > 120
        # The file is only tidied when someone calls the slot tool, so what ran out is still in it.
        claims = {k: c for k, c in state["claims"].items() if c["until"] > now or c["pc"] and not c["waiting"] and not c.get("hold")}
        # The server's claims are in a file of their own (server.py). The server itself isn't asked.
        remote = {k: {**c, "pc": False, "server": True} for k, c in load(self.folder / "server-state.json", {}).get("claims", {}).items() if c["until"] > now}
        held, seen = [], {}
        for k, c in {**claims, **remote}.items():
            if c["waiting"]:
                seen[k] = {"waiting": True}
                continue
            old = memory["seen"].get(k)
            if old and not old["waiting"]:
                mine = {**old}
            else:       # one that was never seen waiting got its turn at once, unless this program wasn't there to see it
                missed = first or gap
                mine = {"waiting": False, "began": now if old and not missed else c["since"], "unsure": missed}
            steps = self.server_steps(k, c) if c.get("server") else self.steps(k, c, state, games, mine["began"])
            mine |= {"who": c["who"], "what": c["what"], "pc": c["pc"], "slots": c["slots"], "fills": bool(c.get("fills")), "steps": {str(n): s for n, s in steps.items()}, "list": own_list(c.get("changes"))}
            if c.get("server"):
                mine["server"] = True
            seen[k] = mine
            held.append({**mine, "until": c["until"], "overdue": c["until"] < now})
        finished = memory["finished"]
        for k, old in memory["seen"].items():
            if k not in seen and not old["waiting"]:
                finished.insert(0, self.ending(k, old, None if gap else now))
        finished = finished[:KEEP * 4]
        write(self.folder / "watch.json", {"seen": seen, "finished": finished, "at": now})

        mine = [g["process"][:2] for g in state["games"].values()]
        server = None
        if total := self.server_slots():
            server = {"slots": total, "held": sorted((h for h in held if h.get("server")), key=lambda h: h["slots"]), "waiting": self.queue(remote)}
        held = [h for h in held if not h.get("server")]
        busy = {n for h in held for n in h["slots"]}
        return {"at": now, "server": server, "kept": held_for(claims.values()), "held": sorted(held, key=lambda h: (not h["pc"], h["slots"])), "waiting": self.queue(claims),
                "free": [] if any(h["pc"] for h in held) else [n for n in range(1, 5) if n not in busy],
                "stray": sum(g not in mine for g in games) if not any(h["pc"] for h in held) else 0,
                "behind": state.get("unsynced", False), "build": installed(self.folder), "heavy": self.heavy(), "finished": together(finished)[:KEEP]}

    def server_slots(self):
        """How many slots the server has, or 0 if config.json names no server."""
        config = load(self.folder / "config.json", {})
        return config["server"].get("slots", 3) if "server" in config else 0

    def server_steps(self, name, claim):
        """{slot: step} of a claim on the server. Only check.py writes down on this PC what it is doing there."""
        checks = check_step(self.folder / "steps" / f"{name}.json")
        return {n: checks or {"text": "in use", "over": False} for n in claim["slots"]}

    def ending(self, name, old, to):
        """What is known about a claim that is gone. Its last recordings may be newer than the last look."""
        steps = dict(old["steps"])
        checks = check_step(self.folder / "steps" / f"{name}.json")
        for n in steps:
            # A server slot's number says nothing about the PC's copy of the same number.
            steps[n] = checks or (None if old.get("server") else plan_step(self.tests / f"copy-{n}", old["began"])) or steps[n]
        return {**{k: old[k] for k in ("who", "what", "pc", "began", "unsure", "list")}, "server": old.get("server", False), "to": to,
                "results": [s["text"] if s["over"] else s.get("ended", "") for s in ([checks] if checks else steps.values())]}

    @staticmethod
    def queue(claims):
        """In the order in which the slot tool serves them: whoever wants the whole PC first, then by time. Several copies of one call are one entry."""
        found = {}
        for c in sorted((c for c in claims.values() if c["waiting"]), key=lambda c: (not c["pc"] or bool(c.get("in_turn")), c["since"])):
            entry = found.setdefault((c["who"], c["what"]), {"who": c["who"], "what": c["what"], "pc": c["pc"], "since": c["since"], "copies": 0, "why": c.get("why")})
            entry["copies"] += c.get("wants") or 1
        return list(found.values())

    def heavy(self):
        """Who does heavy work next to the games: plugin scans, xEdit, archives."""
        found = []
        for file in sorted(self.folder.parent.glob("heavy-*/*.txt")):
            try:
                found.append(file.read_text(encoding="utf-8-sig", errors="replace").strip().splitlines()[0])
            except (OSError, IndexError):
                pass
        return found


def together(finished):
    """The copies of one call end one by one. They are one test."""
    found = []
    for f in finished:
        same = next((o for o in found if (o["who"], o["what"], o.get("server")) == (f["who"], f["what"], f.get("server")) and abs(o["began"] - f["began"]) < 120), None)
        if same:
            same["results"] = same["results"] + f["results"]
        else:
            found.append({**f})
    return found


# ---------------------------------------------------------------- the page
def safe(text):
    """Text of a thread, so that GitHub shows it as it is and notifies nobody."""
    return re.sub(r"([@#])(?=\w)", "\\1\u200b", re.sub(r"([\\`*_\[\]<>|~])", r"\\\1", " ".join(str(text).split())))


def clock_time(at, now=None):
    t = datetime.fromtimestamp(at)
    day = "" if now and t.date() == datetime.fromtimestamp(now).date() else f"{t:%b} {t.day}, "
    return f"{day}{t:%I:%M %p}".replace(" 0", " ") if day else f"{t:%I:%M %p}".lstrip("0")


def lasted(seconds):
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 90 else f"{minutes / 60:.1f} h"


def tally(results):
    """Equal results of several copies only once."""
    results = [r for r in results if r]
    return "; ".join(f"{safe(r)}" + (f" (in {results.count(r)} copies)" if results.count(r) > 1 else "") for r in dict.fromkeys(results))


def server_part(server, now):
    out = ["## On the server", ""]
    for h in server["held"]:
        since = f"{'since' if not h['unsure'] else 'since some time after'} {clock_time(h['began'], now)}"
        steps = tally([s["text"] for s in h["steps"].values() if s["text"] != "in use"])
        out += [f"### {safe(h['who'])}", safe(h["what"]), "", f"Has server slot{'s' if len(h['slots']) > 1 else ''} {', '.join(map(str, h['slots']))}, {since}."
                + (f" Runs on {safe(h['list'])}." if h["list"] else "") + (f" Now: {steps}." if steps else ""), ""]
    free = sorted(set(range(1, server["slots"] + 1)) - {n for h in server["held"] for n in h["slots"]})
    if free:
        out += [f"Free: server slot{'s' if len(free) > 1 else ''} {', '.join(map(str, free))}", ""]
    if server["waiting"]:
        out += ["Waiting for the server, next one first:", ""]
        out += [f"{i}. **{safe(w['who'])}**: {safe(w['what'])}<br>Waiting since {clock_time(w['since'], now)}" for i, w in enumerate(server["waiting"], 1)] + [""]
    return out


def page(v):
    now, out = v["at"], []
    copies = sum(max(len(h["steps"]), len(h["slots"])) for h in v["held"])
    busy = next((f"{safe(h['who'])} has the whole PC" for h in v["held"] if h["pc"]), f"{copies} of 4 copies in use" if v["held"] else "Nothing is being tested")
    server = v.get("server")
    used = sum(len(h["slots"]) for h in server["held"]) if server else 0
    if used and not v["held"]:
        busy = "Nothing is being tested on the PC"
    there = f" {used} of {server['slots']} server slots in use." if used else ""
    out += [f"**{busy}{f', {len(v['waiting'])} waiting' if v['waiting'] else ''}.{there}**", "",
            f"Updated {clock_time(now)}, PC time. This page changes at least every {BEAT // 60} minutes; if that time is older, the PC is off or this view has stopped.", ""]
    if v["stray"]:
        out += ["Fallout 4 is open and no test started it, so tests are held back.", ""]
    if v["behind"]:
        out += ["The test copies are behind the list you play, so no test starts until that is fixed.", ""]
    out += ["## Being tested now", ""]
    for h in v["held"]:
        where = "the whole PC" if h["pc"] else f"cop{'ies' if len(h['slots']) > 1 else 'y'} {', '.join(map(str, h['slots']))}"
        since = f"{'since' if not h['unsure'] else 'since some time after'} {clock_time(h['began'], now)}"
        out += [f"### {safe(h['who'])}", safe(h["what"]), "", f"Has {where}, {since}." + (f" Booked until {clock_time(h['until'], now)} and overdue." if h["overdue"] else "")
                + (f" Runs on {safe(h['list'])}." if h["list"] else "") + (" Fills the gap before the next install." if h["fills"] else ""), ""]
        out += [f"- Copy {n}: {safe(s['text'])}" + (f", ended {clock_time(s['changed'], now)}" if s["over"] and "changed" in s else "") for n, s in h["steps"].items()] + [""]
    if v["free"]:
        out += [f"Free: cop{'ies' if len(v['free']) > 1 else 'y'} {', '.join(map(str, v['free']))}" + (f", {safe(v['kept'])}" if v["kept"] else ""), ""]
    if v["waiting"]:
        out += ["## Waiting, next one first", ""]
        out += [f"{i}. **{safe(w['who'])}**: {safe(w['what'])}<br>Wants {'the whole PC' if w['pc'] else f'up to {w['copies']} copies' if w['copies'] > 1 else 'one copy or more'}, waiting since {clock_time(w['since'], now)}" + (f": {safe(w['why'])}" if w.get("why") else "")
                for i, w in enumerate(v["waiting"], 1)] + [""]
    if server:
        out += server_part(server, now)
    if v["finished"]:
        out += ["## Finished", ""]
        for f in v["finished"]:
            when = f"{clock_time(f['to'], now)}, {'at most ' if f['unsure'] else ''}{lasted(f['to'] - f['began'])}" if f["to"] else "ended while this view was off"
            out += [f"- **{safe(f['who'])}**: {safe(f['what'])}<br>{when}" + (f". {tally(f['results'])}" if any(f["results"]) else "")
                    + (f". On {safe(f['list'])}" if f["list"] else "") + (". Ran on the server" if f.get("server") else "")]
        out += [""]
    if v["heavy"]:
        out += [f"Other heavy work on the PC: {', '.join(map(safe, v['heavy']))}", ""]
    if v["build"]:
        out += [f"Build of the installed list at the last test: `{v['build']}`", ""]
    return "\n".join(out)


def publish(text, issue):
    """Through the gh that is signed in on this PC, so there is no key in here."""
    owner, repo, number = issue.split("/")
    done = subprocess.run([shutil.which("gh") or "gh", "api", "-X", "PATCH", f"repos/{owner}/{repo}/issues/{number}", "--input", "-", "--silent"],
                          input=json.dumps({"body": text}), text=True, encoding="utf-8", capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise OSError(done.stderr.strip()[:300])


def without_time(text):
    return re.sub(r"(?m)^Updated .*$", "", text)


def follow(watch, send, sleep=time.sleep, clock=time.time, log=print, rounds=None):
    """Sends the page when it changed, and now and then when it didn't, so that a stopped view shows."""
    sent, at, wait, after = None, float("-inf"), REST, float("-inf")
    while rounds is None or rounds > 0:
        rounds = rounds and rounds - 1
        try:
            view = watch.look()
            text = page(view) if view else None
            if text and clock() >= after and (without_time(text) != without_time(sent or "") or clock() - at >= BEAT):
                after = clock() + wait          # also after a failure, so that nothing is sent in a tight loop
                send(text)
                sent, at, wait = text, clock(), REST
                after = at + wait
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            wait = min(wait * 2, 1800)
            after = clock() + wait
            log(f"{datetime.now():%Y-%m-%d %H:%M:%S} {type(error).__name__}: {error}")
        sleep(LOOK)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", default=os.environ.get("IRONMAN_SLOTS", HERE), help="the slot tool's folder, with config.json and state.json")
    ap.add_argument("--issue", help="owner/repo/number of a GitHub issue in a private repo")
    a = ap.parse_args(argv)
    folder = Path(a.state)
    watch = Watch(folder, Path(json.loads((folder / "config.json").read_text(encoding="utf-8"))["logs"]) / "AITests")
    if not a.issue:
        sys.stdout.reconfigure(encoding="utf-8")
        view = watch.look()
        print(page(view) if view else "Nobody has used the slot tool yet.")
        return

    def log(text):
        file = folder / "watch.log"
        if file.exists() and file.stat().st_size > 200_000:
            os.replace(file, file.with_suffix(".old.log"))
        with open(file, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    follow(watch, lambda text: publish(text, a.issue), log=log)


if __name__ == "__main__":
    main()
