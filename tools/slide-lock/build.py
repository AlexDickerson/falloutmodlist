"""Finds the guns whose own empty reload shows the slide or bolt locked back, and writes the list for Slide Lock.

python build.py <rows.json> <removal.json> <IronMan_SlideLock.txt> <folder with animations> [...]"""
import json
import math
import pathlib
import sys

from hkx import Anim

BOLT = 29           # WeaponBolt in the first person skeleton
LOOK = 0.35         # seconds into the reload: before any hand reaches the slide
LONG = 0.4          # seconds it has to stay there
SHORT = 0.8         # game units: less isn't a slide that locks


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


def main(guns, removal, out, *folders):
    clips = {}
    for folder in folders:
        for path in pathlib.Path(folder).rglob("*"):
            where = path.as_posix().lower()
            if path.name.lower() == "wpnreload.hkx" and "_1stperson" in where and "powerarmor" not in where:
                clips[where.split("animations/", 1)[-1].rsplit("/", 1)[0]] = path
    gone = json.load(open(removal, encoding="utf-8"))
    mods = {mod.lower() for mod in gone["whole_mods"]}
    dropped = {f"{gun['plugin']}:{gun['form']}".lower() for gun in gone["removed_guns"]}

    lines, forward, missing = [], [], {}
    place = lambda v: " ".join(f"{round(x, 2) + 0.0:.2f}" for x in v)
    for gun in json.load(open(guns, encoding="utf-8")):
        plugin, form = gun["k"].split(":")
        folder = (gun["r"] or {}).get("clip")
        if not folder or plugin.lower() in mods or gun["k"].lower() in dropped:
            continue
        if folder not in clips:
            missing.setdefault(folder, []).append(gun["name"])
            continue
        found = locked(clips[folder])
        if found:
            closed, back, taken = found
            lines.append(f"{plugin}|{form}|{place(closed)}|{place(back)}|{taken:.2f}|{gun['name']}")
        else:
            forward.append(gun["name"])
    lines.sort(key=lambda line: line.rsplit("|", 1)[-1])
    head = ["# Guns whose slide or bolt stays back when they are empty. Made by tools/slide-lock/build.py.",
            "# plugin|form ID|closed slide x y z|from there to locked x y z|when the empty reload has it back, in seconds|name"]
    pathlib.Path(out).write_text("\n".join(head + lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} guns lock. {len(forward)} reload with the slide closed: {', '.join(sorted(set(forward)))}")
    print(f"No copy of these {len(missing)} animation folders:")
    for folder, names in sorted(missing.items()):
        print(f"{folder}\t{', '.join(sorted(set(names)))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
