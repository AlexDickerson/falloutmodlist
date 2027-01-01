"""Finds the guns whose own empty reload shows where the slide or bolt stays, and writes the list for Slide Lock.

python build.py <rows.json> <removal.json> <IronMan_SlideLock.txt> <folder with animations> [...]"""
import json
import math
import pathlib
import sys

from hkx import Anim

BOLT = 29           # WeaponBolt in the first person skeleton
OTHERS = {30: "WeaponExtra1", 31: "WeaponExtra2", 32: "WeaponExtra3"}
LOOK = 0.35         # seconds into the reload: before any hand reaches the slide
LONG = 0.4          # seconds it has to stay there
SHORT = 0.8         # game units: less isn't a slide that locks


def locked(path):
    """(usual place, way to where it stays, when the reload has it there, other parts), or None if this reload starts as it ends.

    An empty gun's slide stays back. An open bolt gun is the other way round: its bolt rests back and stays forward.
    The other parts are (bone name, usual place, way) of what stays there with the bolt, such as a charging handle."""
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
    if far < SHORT or held < LONG or abs(back[1]) < 0.8 * far:  # y is along the barrel
        return None
    others = []
    for bone, name in OTHERS.items():
        if bone not in anim.bones:
            continue
        track = anim.bones.index(bone)
        rest = anim.at(track, times[-1])[0]
        ways = [[a - b for a, b in zip(anim.at(track, t)[0], rest)] for t in times[look:look + int(LONG * 60) + 1]]
        way = ways[0]
        length = math.hypot(*way)
        # The same way as the bolt, about as far, and just as still. A magazine or a hammer moves some other way.
        if 0.7 * far < length < 1.4 * far and math.copysign(1, back[1]) * way[1] > 0.95 * length and all(math.dist(w, way) < 0.15 * length for w in ways):
            others.append((name, rest, way))
    return closed, back, next(t for t, x in zip(times, away) if x >= 0.9 * far), others


def main(guns, removal, out, *folders):
    clips = {}
    for folder in folders:
        for path in pathlib.Path(folder).rglob("*"):
            where = path.as_posix().lower()
            if path.name.lower() == "wpnreload.hkx" and "_1stperson" in where and "powerarmor" not in where:
                clips[where.split("animations/", 1)[-1].rsplit("/", 1)[0]] = path
    gone = json.loads(pathlib.Path(removal).read_text(encoding="utf-8"))
    mods = {mod.lower() for mod in gone["whole_mods"]}
    dropped = {f"{gun['plugin']}:{gun['form']}".lower() for gun in gone["removed_guns"]}

    # Rounds in the magazine that an open slide would show, found by looking at the gun in the game.
    hidden = {k.lower(): v for k, v in json.loads(pathlib.Path(__file__).with_name("hidden.json").read_text(encoding="utf-8")).items()}

    lines, forward, missing = [], [], {}
    place = lambda v: " ".join(f"{round(x, 2) + 0.0:.2f}" for x in v)
    more = pathlib.Path(__file__).with_name("more-guns.json")  # added after the survey that made rows.json
    # A later survey of the default build must not replace a specific reload and its filters.
    rows = json.loads(pathlib.Path(guns).read_text(encoding="utf-8"))
    extra = json.loads(more.read_text(encoding="utf-8"))
    overrides = {row["k"].lower() for row in extra if "mag" in row or "hammer" in row}
    for gun in [row for row in rows if row["k"].lower() not in overrides] + extra:
        plugin, form = gun["k"].split(":")
        if plugin.lower() in mods or gun["k"].lower() in dropped:
            continue
        if "hammer" in gun:
            bone, angle, taken = gun["hammer"]
            line = f"{plugin}|{form}|hammer|{bone}|{angle:g}|{taken:.2f}|{gun['name']}"
            if "position" in gun:
                line += "|position|" + " ".join(f"{v:g}" for v in gun["position"])
            for ref in gun.get("with", []):
                owner, local = ref.rsplit(":", 1)
                line += f"|with|{owner}|{local}"
            lines.append(line)
            continue
        folder = (gun["r"] or {}).get("clip")
        if not folder:
            continue
        if folder not in clips:
            missing.setdefault(folder, []).append(gun["name"])
            continue
        found = locked(clips[folder])
        if found:
            closed, back, taken, others = found
            line = f"{plugin}|{form}|{place(closed)}|{place(back)}|{taken:.2f}|{gun['name']}"
            for kind in ("mag", "with"):
                for ref in gun.get(kind, []):
                    owner, local = ref.rsplit(":", 1)
                    line += f"|{kind}|{owner}|{local}"
            lines.append(line + "".join(f"|{bone}|{place(rest)}|{place(way)}" for bone, rest, way in others)
                         + "".join(f"|hide|{part}" for part in hidden.get(gun["k"].lower(), [])))
        else:
            forward.append(gun["name"])
    lines.sort(key=lambda line: line.split("|")[6 if "|hammer|" in line else 5])
    head = ["# Guns whose slide or bolt stays back when they are empty, or forward if they fire from an open bolt. Made by tools/slide-lock/build.py.",
            "# plugin|form ID|usual place of the slide x y z|from there to where it stays x y z|when the empty reload has it there, in seconds|name",
            "# plugin|form ID|hammer|bone|forward angle about local X in degrees|handoff seconds|name",
            "# and for each part of the model that isn't seen while the slide is held: |hide|name",
            "# optional |mag|plugin|form ID and |with|plugin|form ID. Match one of each group present.",
            "# and for each part that moves with it: |bone|usual place x y z|from there to where it stays x y z"]
    pathlib.Path(out).write_text("\n".join(head + lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} guns lock. {len(forward)} reload with the slide closed: {', '.join(sorted(set(forward)))}")
    print(f"No copy of these {len(missing)} animation folders:")
    for folder, names in sorted(missing.items()):
        print(f"{folder}\t{', '.join(sorted(set(names)))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
