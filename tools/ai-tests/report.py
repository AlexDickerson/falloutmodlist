"""Judge a recorded test session.

python report.py <folder with trace.tsv and EnemyAwareness.log> [--before <folder of an earlier session>]

A folder that holds copy-1, copy-2 and so on, from several copies of the game, is judged as one session.

A goal, which the AI isn't expected to reach yet, says REACHED or NOT YET and doesn't count as a failure.

Writes results.json into the folder. Exit code 0: all passed, 1: something failed, 2: the session is incomplete.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from typing import NamedTuple

from scenarios import IN_HOUSE, M, SCENARIOS, SPOTS

LOG_LINE = re.compile(r"^\[(\d\d:\d\d:\d\d\.\d+)\] \[[^\]]*\] \[[^\]]*\] (.*)$")
EVENTS = [("shout", re.compile(r"^([0-9A-F]{8}) shouts")), ("detect", re.compile(r"^([0-9A-F]{8}) detects the player")),
          ("lose", re.compile(r"^([0-9A-F]{8}) lost track of the player")),
          ("body", re.compile(r"^([0-9A-F]{8}) finds the body of .* raises the alarm")),
          ("fell", re.compile(r"^([0-9A-F]{8}) fell\b"))]
# What a shout did for each enemy near it. Only counted, for whoever works on the plugin.
HEARD = re.compile(r"^ +[0-9A-F]{8}, [\d.]+ m from [0-9A-F]{8}, (hears it .*)$")


class Event(NamedTuple):
    time: float
    kind: str
    enemy: int


class Run:
    """One run. Enemies are numbered by where they stand, in the order of layout.SPOTS."""

    def __init__(self, number, name, wall, first=None):
        self.number, self.name, self.wall = number, name, wall
        self.rows, self.player, self.steps, self.log = {}, [], [], []
        self.clock = []                         # (time, local time), only when the game ran faster than real time
        self.length, self.ended, self.first = 0.0, None, first

    enemies = property(lambda self: sorted(self.rows))
    house = property(lambda self: [e for e in self.enemies if e < IN_HOUSE])
    outpost = property(lambda self: [e for e in self.enemies if e >= IN_HOUSE])

    @staticmethod
    def names(who):
        return ", ".join(SPOTS[e][0] for e in who)

    def time_of(self, wall):
        """When in the run something happened that a log dates by the wall clock."""
        if len(self.clock) < 2 or wall <= self.clock[0][1]:
            return (wall - self.wall).total_seconds()
        a, b = next(((a, b) for a, b in zip(self.clock, self.clock[1:]) if wall <= b[1]), self.clock[-2:])
        span = (b[1] - a[1]).total_seconds()
        return a[0] + (b[0] - a[0]) * ((wall - a[1]).total_seconds() / span if span else 0.0)

    def step(self, text):
        return next(t for t, s in self.steps if s.startswith(text))

    def events(self, kind, enemy):
        return [e for e in self.log if e.kind == kind and e.enemy == enemy]

    def joined(self, enemy, since=0.0):
        """When the enemy first was in combat, or None."""
        return next((t for t, _, _, f in self.rows[enemy] if t >= since and "C" in f), None)

    def last_combat(self, enemy):
        return max((t for t, _, _, f in self.rows[enemy] if "C" in f), default=0.0)

    def in_combat_at(self, enemy, time):
        return any("C" in f for t, _, _, f in self.rows[enemy] if abs(t - time) <= 1)

    def died(self, enemy):
        return next((t for t, _, _, f in self.rows[enemy] if "D" in f), None)

    def first_shot(self):
        return min((t for rows in self.rows.values() for t, _, _, f in rows if "F" in f), default=None)

    def inside(self, enemy, box):
        x0, y0, x1, y1 = (v * M for v in box)
        return any(x0 < x < x1 and y0 < y < y1 for _, x, y, _ in self.rows[enemy])

    def enters(self, enemy, y, between, inward):
        """When the enemy first walks in over the line at y, between two x, in modules. inward: 1 if in is north, else -1."""
        rows, line = self.rows[enemy], y * M
        return next((b[0] for a, b in zip(rows, rows[1:]) if (a[2] < line) != (b[2] < line) and (b[2] > a[2]) == (inward > 0)
                     and between[0] * M < (a[1] + b[1]) / 2 < between[1] * M), None)

    def passes(self, enemy, door, since=0.0):
        """Every time the enemy goes through a gap in a wall, (x0, y0, x1, y1) in modules: (time, 1 for east or north, else -1)."""
        x0, y0, x1, y1 = (v * M for v in door)
        out = []
        for a, b in zip(self.rows[enemy], self.rows[enemy][1:]):
            across, along = (1, 2) if x0 == x1 else (2, 1)          # which way the wall runs
            line, low, high = (x0, y0, y1) if x0 == x1 else (y0, x0, x1)
            if b[0] >= since and (a[across] < line) != (b[across] < line) and low < (a[along] + b[along]) / 2 < high:
                out.append((b[0], 1 if b[across] > a[across] else -1))
        return out

    def shots(self, since, until):
        """Who fired between these times."""
        return [e for e in self.enemies if any("F" in f for t, _, _, f in self.rows[e] if since <= t <= until)]

    def farthest(self, enemy):
        """How far from its place at the start the enemy gets, in units."""
        rows = self.rows[enemy]
        return max(((x - rows[0][1]) ** 2 + (y - rows[0][2]) ** 2) ** 0.5 for _, x, y, _ in rows)

    def distance(self, enemy, since, until):
        at = [(x, y) for t, x, y, _ in self.rows[enemy] if since <= t <= until]
        return sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for a, b in zip(at, at[1:]))


def read_trace(path):
    runs, suite = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.endswith("\n"):
                break                       # cut off by a crash
            kind, *rest = line.rstrip("\n").split("\t")
            if kind == "suite":
                suite.append(rest)
            elif kind == "run":
                runs.append(Run(int(rest[0]), rest[1], datetime.fromisoformat(rest[2])))
            elif kind == "clock":
                runs[-1].clock.append((float(rest[0]), datetime.fromisoformat(rest[1])))
            elif kind == "step":
                runs[-1].steps.append((float(rest[0]), rest[1]))
            elif kind == "player":
                runs[-1].player.append((float(rest[0]), float(rest[1]), float(rest[2])))
            elif kind == "enemy":
                run, ref = runs[-1], int(rest[1], 16)
                run.first = ref if run.first is None else run.first     # rows are in order of ID
                run.rows.setdefault(ref - run.first, []).append((float(rest[0]), float(rest[2]), float(rest[3]), rest[5]))
            elif kind == "end":
                runs[-1].length, runs[-1].ended = float(rest[0]), rest[1]
    return suite, runs


def add_log(path, runs):
    """Puts the awareness plugin's lines on the timeline of the runs. Returns its version and build lines, and how the
    shouts went."""
    about, shouts = [], Counter()
    if not os.path.exists(path):
        return about, shouts
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = LOG_LINE.match(line.rstrip("\r\n"))
            if not m:
                continue
            text = m[2]
            if text.startswith("Build: ") or re.match(r"EnemyAwareness v?\d", text):
                about.append(text)
            if hit := HEARD.match(text):
                shouts[hit[1]] += 1
            if re.match(r"[0-9A-F]{8} shouts", text):
                shouts["all"] += 1
                shouts["no voice line"] += "(no voice line)" in text
            for kind, pattern in EVENTS:
                hit = pattern.match(text)
                if not hit:
                    continue
                clock = datetime.strptime(m[1][:15], "%H:%M:%S.%f").time()
                for run in runs:
                    at = datetime.combine(run.wall.date(), clock)
                    if at < run.wall - timedelta(hours=12):
                        at += timedelta(days=1)         # a run over midnight
                    time = run.time_of(at)
                    enemy = (int(hit[1], 16) & 0xFFF) - (run.first or 0)
                    if -0.1 <= time <= run.length and 0 <= enemy < len(SPOTS):
                        run.log.append(Event(time, kind, enemy))
    return about, shouts


def judge(runs):
    results = {}
    for name, scenario in SCENARIOS.items():
        mine = [r for r in runs if r.name == name]
        if not mine:
            continue
        valid = [r for r in mine if r.ended == "done" and r.rows and scenario.worked(r)]
        checks = []
        for check in scenario.checks:
            seen = [(r.number, *check.judge(r)) for r in valid]
            counted = [ok for _, ok, _ in seen if ok is not None]       # None: the run says nothing about this
            passed = sum(counted)
            # Too few usable runs is no result, not a failure of the AI.
            enough = len(valid) * 2 >= len(mine) and counted
            verdict = "NO RESULT" if not enough else "PASS" if passed >= check.share * len(counted) - 1e-9 else "FAIL"
            if check.goal and enough:
                verdict = "REACHED" if verdict == "PASS" else "NOT YET"
            checks.append({"check": check.text, "verdict": verdict, "passed": passed, "runs": len(counted), "needed": check.share,
                           "seen": [{"run": n, "passed": ok if ok is None else bool(ok), "what": what} for n, ok, what in seen]})
        results[name] = {"runs": len(mine), "usable": len(valid), "checks": checks}
    return results


def show(session, before=None):
    old = {(n, c["check"]): c for n, s in (before or {}).get("scenarios", {}).items() for c in s["checks"]}
    lines = [*(session["awareness"] or ["no EnemyAwareness.log"]), f"Session: {session['end']}" + (f", {session['copies']} copies" if "copies" in session else "")]
    if session["shouts"]:
        lines.append("Shouts: " + ", ".join(f"{n} {what}" for what, n in session["shouts"].items()))
    for name, s in session["scenarios"].items():
        lines += ["", f"{name}: {SCENARIOS[name].about}"]
        if s["usable"] < s["runs"]:
            lines.append(f"  {s['runs'] - s['usable']} of {s['runs']} runs didn't go as set up and don't count")
        for c in s["checks"]:
            was = old.get((name, c["check"]))
            change = f"  (before: {was['verdict']} {was['passed']}/{was['runs']})" if was else ""
            lines.append(f"  {c['verdict']:9} {c['passed']}/{c['runs']}  {c['check']}{change}")
            for r in c["seen"]:
                if not r["passed"] or c["verdict"] not in ("PASS", "REACHED"):
                    lines.append(f"              run {r['run']}: {r['what']}")
    return "\n".join(lines)


def read_session(folder):
    """How it ended, its runs, and what add_log returns."""
    suite, runs = read_trace(os.path.join(folder, "trace.tsv"))
    about, shouts = add_log(os.path.join(folder, "EnemyAwareness.log"), runs)
    end = next((s[0] for s in reversed(suite) if s[0] == "finished" or s[0].startswith("stopped")), "the game closed or crashed before the end")
    return end, runs, about, shouts


def evaluate(folder):
    copies = sorted((int(m[1]), entry.path) for entry in os.scandir(folder) if (m := re.fullmatch(r"copy-(\d+)", entry.name)))
    if not copies:
        end, runs, about, shouts = read_session(folder)
        return {"awareness": about, "end": end, "shouts": dict(shouts), "scenarios": judge(runs)}
    ends, runs, about, shouts = {}, [], [], Counter()
    for number, path in copies:
        if not os.path.exists(os.path.join(path, "trace.tsv")):
            ends[number] = "recorded nothing"
            continue
        ends[number], mine, lines, heard = read_session(path)
        for run in mine:
            run.number = f"{run.number} of copy {number}"
        runs += mine
        about += [line for line in lines if line not in about]
        shouts += heard
    bad = [f"copy {n}: {end}" for n, end in ends.items() if end != "finished"]
    return {"awareness": about, "end": "; ".join(bad) or "finished", "copies": len(copies), "shouts": dict(shouts), "scenarios": judge(runs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--before")
    a = ap.parse_args()
    session = evaluate(a.folder)
    with open(os.path.join(a.folder, "results.json"), "w", encoding="utf-8") as f:
        json.dump(session, f, indent=1)
    print(show(session, evaluate(a.before) if a.before else None))
    verdicts = [c["verdict"] for s in session["scenarios"].values() for c in s["checks"]]
    if session["end"] != "finished" or not verdicts or "NO RESULT" in verdicts:
        sys.exit(2)
    sys.exit("FAIL" in verdicts)


if __name__ == "__main__":
    main()
