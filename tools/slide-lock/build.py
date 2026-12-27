"""Finds the guns whose own empty reload shows the slide or bolt locked back, and writes the list for Slide Lock.

python build.py <guns.tsv> <guns.json> <IronMan_SlideLock.txt> <animation folder> [...]"""
import collections
import csv
import json
import math
import pathlib
import sys

from hkx import Anim

BOLT = 29           # WeaponBolt in the first person skeleton
LOOK = 0.35         # seconds into the reload: before any hand reaches the slide
LONG = 0.4          # seconds it has to stay there
SHORT = 0.8         # game units: less isn't a slide that locks

# The table of positions names the folder of the pose from the hip. These guns have their reload in another one.
RELOADS = {"45autopistol.esp": "pistol/45auto"}


def locked(path):
    """(closed place, way back, when the reload has the slide back), or None if this reload doesn't start with it back."""
    anim = Anim(path)
    track = anim.bones.index(BOLT)
    times = [i / 60 for i in range(int(anim.dur * 60) + 1)]
    places = [anim.at(track, t)[0] for t in times]
    closed = places[-1]
    away = [math.dist(p, closed) for p in places]
    look = min(int(LOOK * 60), len(places) - 1)
    back = [a - b for a, b in zip(places[look], closed)]
    far = away[look]
    held = 0
    for x in away[look:]:
        if abs(x - far) > 0.15 * far:
            break
        held += 1 / 60
    # Forward is +y. An open bolt gun is the other way round: its bolt goes forward when it is empty.
    if far < SHORT or held < LONG or -back[1] < 0.8 * far:
        return None
    return closed, back, next(t for t, x in zip(times, away) if x >= 0.9 * far)


def main(positions, records, out, *folders):
    clips = {}
    for folder in folders:
        for path in pathlib.Path(folder).rglob("*"):
            where = path.as_posix().lower()
            if path.name.lower() == "wpnreload.hkx" and "_1stperson" in where and "powerarmor" not in where:
                clips[where.split("animations/", 1)[-1].rsplit("/", 1)[0]] = path
    ids = collections.defaultdict(list)
    for gun in json.load(open(records, encoding="utf-8")):
        if not gun["u"]:
            ids[gun["n"], gun["p"].lower()].append(gun["id"])

    lines, forward, missing = [], [], []
    for gun in csv.DictReader(open(positions, encoding="utf-8"), delimiter="\t"):
        name, plugin, folder = gun["gun"], gun["plugin"].lower(), gun["hip_folder"]
        folder = RELOADS.get(plugin, folder)
        if folder not in clips:
            missing.append(f"{name} ({folder})")
            continue
        found = locked(clips[folder])
        if not found:
            forward.append(name)
            continue
        closed, back, taken = found
        place = lambda v: " ".join(f"{round(x, 2) + 0.0:.2f}" for x in v)
        for form in ids[name, plugin]:
            lines.append(f"{plugin}|{form}|{place(closed)}|{place(back)}|{taken:.2f}|{name}")
    lines = sorted(set(lines), key=lambda line: line.rsplit("|", 1)[-1])
    head = ["# Guns whose slide or bolt stays back when they are empty. Made by tools/slide-lock/build.py.",
            "# plugin|form ID|closed slide x y z|from there to locked x y z|when the empty reload has it back, in seconds|name"]
    pathlib.Path(out).write_text("\n".join(head + lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} guns lock. {len(forward)} reload with the slide closed: {', '.join(sorted(set(forward)))}")
    print(f"No reload animation at hand for {len(missing)}: {', '.join(sorted(missing))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
