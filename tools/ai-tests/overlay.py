"""Lay recorded runs over the plays: what enemies should do against what they did.

python overlay.py --out page.html [--runs hole-up=<session folder>] ... [--sim hole-up=<folder>] ... [--json delta.json]

A play is in plays/plays.json: where everyone should be and when, in the modules of tools/killhouse/layout.py, and marks,
which are things that should have happened by some second. The scenario is the one with the play's name; hole-up:search=<folder>
takes another. --sim is the same for runs of the simulator
in tools/ai-sim, which are labeled as such. Without either the page shows only the plays.
"""
import argparse
import json
import math
import os
import re
import statistics

import report
from scenarios import HERE, IN_HOUSE, M, SPOTS

import layout  # noqa: E402, found through scenarios

LETTERS = "ABCDEFGHIJ"              # in the order of layout.SPOTS
METERS = M / 70
AFTER = 60                          # seconds shown past the end of the play
DOOR, DOUBLE = 0.75, 1.5            # width of the gaps, in modules
SIZE = {"jersey": (1, .375), "crate": (.41, .45), "vault": (.52, .53), "cabinet": (.31, .53)}      # as build.PROPS
PLAYS = os.path.join(HERE, "plays")


def sessions(folder):
    folders = [os.path.join(folder, d) for d in sorted(os.listdir(folder)) if d.startswith("copy-")] or [folder]
    for f in folders:
        path = os.path.join(f, "trace.tsv")
        _, runs = report.read_trace(path)
        about, _ = report.add_log(os.path.join(f, "EnemyAwareness.log"), runs)
        for run, player in zip(runs, read_player(path)):
            run.player, run.about = player, about
            yield run


def read_player(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            kind, *rest = line.rstrip("\n").split("\t")
            if kind == "run":
                out.append([])
            elif kind == "player" and len(rest) >= 3:
                out[-1].append((float(rest[0]), float(rest[1]), float(rest[2])))
    return out


def start_of(run, kind):
    """The second of the recording at which the play starts."""
    if kind == "noise":
        return run.step("noise")
    if kind == "kill":
        return max(t for t, text in run.steps if text.endswith(".kill"))
    if kind == "moves":                         # when the player leaves the place they were put, which takes a moment itself
        put = next(i for i, (t, *_) in enumerate(run.player) if t > 0.5)
        return next(t for t, *at in run.player[put:] if math.dist(at, run.player[put][1:]) > 20)
    gone = next((t for t, text in run.steps if text.startswith("vanish")), run.length)
    before = [(t, x, y) for t, x, y in run.player if t < gone]
    time = before[-1][0]                        # when the player got to where they stay
    for t, *at in reversed(before):
        if math.dist(at, before[-1][1:]) > 20:
            break
        time = t
    return time


def place(track, time):
    """Where a track of (time, x, y) is at a time."""
    if time <= track[0][0]:
        return track[0][1:3]
    for a, b in zip(track, track[1:]):
        if time <= b[0]:
            f = (time - a[0]) / ((b[0] - a[0]) or 1)
            return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f
    return track[-1][1:3]


def played(play, real):
    """The time within the drawing for a real second: some steps are drawn faster than they are."""
    for beat in play["beats"]:
        (a, b), (c, d) = beat["real"], beat["t"]
        if real <= b:
            return c + (d - c) * (real - a) / (b - a)
    return play["beats"][-1]["t"][1]


def closest(plan, real):
    """The mean distance when every place in the plan is given to the enemy that suits best. Who does a job doesn't matter."""
    if not plan or not real:
        return None
    best = {0: 0.0}
    for spot in plan:
        step = {}
        for used, cost in best.items():
            for i, at in enumerate(real):
                if not used >> i & 1:
                    key = used | 1 << i
                    step[key] = min(step.get(key, math.inf), cost + math.dist(spot, at))
        best = step or best
    return min(best.values()) / min(len(plan), len(real)) * METERS


def reached(mark, tracks):
    """The first second at which enough living enemies are where the mark wants them, or None. The trace shows a death a
    moment late, so whoever is dead after one second never counts."""
    tracks = {name: rows for name, rows in tracks.items() if not any("D" in f for t, _, _, f in rows if t <= 1)}
    times = sorted({t for rows in tracks.values() for t, *_ in rows if t >= 0})
    at = {name: {t: (x, y, f) for t, x, y, f in rows} for name, rows in tracks.items()}
    areas = mark.get("areas") or [mark["area"]]
    for t in times:
        here = [row for row in (rows.get(t) for rows in at.values()) if row and "D" not in row[2]]
        if mark.get("fired"):
            here = [r for r in here if "F" in r[2]]
        if all(sum(x0 < x < x1 and y0 < y < y1 for x, y, _ in here) >= mark["n"] for x0, y0, x1, y1 in areas):
            return round(t, 1)
    return None


def passed(mark, run, zero):
    """The first second at which somebody walks through a doorway the way the mark says, or the second one with nth 2."""
    firsts = sorted(t - zero for e in run.house if (t := min((t for t, way in run.passes(e, mark["door"], zero) if way == mark["way"]), default=None)) is not None)
    nth = mark.get("nth", 1)
    return round(firsts[nth - 1], 1) if len(firsts) >= nth else None


def compare(play, runs):
    end = play["beats"][-1]["real"][1]
    plan = {name: track for name, track in play["who"].items() if name != "you" and name not in play.get("dead", {})}
    everyone = any(LETTERS.index(name) >= IN_HOUSE for name in plan)        # the outpost counts only where it has a part
    who = range(len(LETTERS) if everyone else IN_HOUSE)
    out = []
    for run in runs:
        zero = start_of(run, play["start"])
        tracks = {LETTERS[e]: [(round(t - zero, 2), x / M, y / M, f) for t, x, y, f in run.rows[e]] for e in who if e in run.rows}
        gaps = []
        for beat in play["beats"]:
            t = beat["real"][1]
            alive = [place(rows, t) for rows in tracks.values() if "D" not in max((r for r in rows if r[0] <= t), default=rows[0])[3]]
            gap = closest([place(track, played(play, t)) for track in plan.values()], alive)
            gaps.append(None if gap is None else round(gap, 1))
        out.append({"gaps": gaps, "marks": [passed(mark, run, zero) if "door" in mark else reached(mark, tracks) for mark in play["marks"]],
                    "who": {name: thin(rows, end + AFTER) for name, rows in tracks.items()},
                    "died": {name: died for name, rows in tracks.items() if (died := next((t for t, *_, f in rows if "D" in f), None)) is not None},
                    "fired": {name: sorted({round(t) for t, *_, f in rows if "F" in f and -3 <= t <= end + AFTER}) for name, rows in tracks.items()},
                    "you": thin([(round(t - zero, 2), x / M, y / M) for t, x, y in run.player], end + AFTER, until_gone=True)})
    return out


def thin(rows, until, until_gone=False):
    """Twice a second is enough to draw. A player who vanishes is moved far away, which isn't drawn."""
    out, last = [], None
    for t, x, y, *_ in rows:
        if not -4 <= t <= until:
            continue
        if until_gone and out and math.dist(out[-1][1:], (x, y)) > 5:
            break
        if last is None or t - last >= 0.5:
            out.append([round(t, 1), round(x, 2), round(y, 2)])
            last = t
    return out


def walls():
    gap = {"door": DOOR, "double": DOUBLE}
    out = [[x0, y0, x1, y1, [[start + 1, gap[kind]] for kind, start in openings]] for x0, y0, x1, y1, openings in layout.WALLS]
    w, h = layout.HALL
    return out + [[0, 0, w, 0, []], [0, h, w, h, []], [0, 0, 0, h, []], [w, 0, w, h, []]]


def spread(values):
    values = sorted(v for v in values if v is not None)
    return f"{statistics.median(values):.0f} s, from {values[0]:.0f} to {values[-1]:.0f}" if values else "never"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", action="append", default=[])
    ap.add_argument("--sim", action="append", default=[])
    ap.add_argument("--note", action="append", default=[], help="<play>=<text>, shown with its runs: how they differ from the play")
    ap.add_argument("--json")
    a = ap.parse_args()
    with open(os.path.join(PLAYS, "plays.json"), encoding="utf-8") as f:
        plays = json.load(f)
    recorded = {}
    notes = dict(item.split("=", 1) for item in a.note)
    for simulated, item in [(False, item) for item in a.runs] + [(True, item) for item in a.sim]:
        names, _, folder = item.partition("=")
        name, _, scenario = names.partition(":")
        scenario = scenario or name
        play = next(p for p in plays if p["id"] == name)
        runs = [r for r in sessions(folder) if r.name == scenario and r.ended]
        if not runs:
            raise SystemExit(f"no finished runs of {scenario} in {folder}")
        result = compare(play, runs)
        about = "simulator" if simulated else runs[0].about[0] if runs[0].about else "unknown build"
        # Runs of the same build are counted together, and the page compares the builds.
        build = "Simulated" if simulated else re.sub(r"^.* v([\d.]+?)(\.0)?$", r"\1", about)
        entry = recorded.setdefault(name, {"scenario": scenario, "runs": []})
        before = sum(r["build"] == build for r in entry["runs"])
        for i, r in enumerate(result, before + 1):
            r["build"] = build
            r["label"] = f"Simulated {i}" if simulated else f"{build}, run {i}"
        entry["runs"] += result
        if name in notes:
            entry["note"] = notes[name]
        print(f"{name}: {len(runs)} runs of {scenario}, {about}")
        for i, mark in enumerate(play["marks"]):
            times = [r["marks"][i] for r in result]
            print(f"  {mark['text']}: planned by {mark['by']:g} s, reached in {sum(t is not None for t in times)} of {len(times)}: {spread(times)}")
        for i, beat in enumerate(play["beats"]):
            print(f"  {beat['name']}: {statistics.median(r['gaps'][i] for r in result):.0f} m from the plan at {beat['real'][1]} s")
    with open(os.path.join(PLAYS, "page.html"), encoding="utf-8") as f:
        page = f.read()
    data = {"WALLS": walls(), "COVER": layout.COVER, "SIZE": SIZE, "PLAYS": plays, "RECORDED": recorded}
    script = "".join(f"const {k} = {json.dumps(v, ensure_ascii=False, separators=(',', ':'))};\n" for k, v in data.items())
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page.replace("/*DATA*/", script.replace("</", "<\\/")))
    if a.json:
        with open(a.json, "w") as f:
            json.dump({k: [{"gaps": r["gaps"], "marks": r["marks"]} for r in v["runs"]] for k, v in recorded.items()}, f, indent=1)


if __name__ == "__main__":
    main()
