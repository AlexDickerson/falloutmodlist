"""Turns the results of fire_rates.py into IronMan_FireRates.txt.

    python -B build.py <results folder> <IronMan_FireRates.txt> [name or part of a name to explain ...]

Prints what it could not match, and how the named guns got their number.
"""
import csv
import os
import statistics
import sys
from collections import Counter, defaultdict

STANDARD = 20 / 2.2
results, target, explain = sys.argv[1], sys.argv[2], [x.lower() for x in sys.argv[3:]]


def read(name):
    with open(os.path.join(results, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def speed(length, shots):
    """Shots per second of a looping animation, or None if it fires nothing."""
    times = []
    for t in sorted(shots):
        if not times or t - times[-1] > 0.005:
            times.append(t)
    if not times or length <= 0:
        return None
    looped = len(times) / length
    if len(times) < 3:
        return looped
    # Some animations pause before they start over. A magazine rarely lasts that long, so go by the time between shots.
    steady = (len(times) - 1) / (times[-1] - times[0])
    return looped if abs(looped / steady - 1) < 0.03 else steady


folders = defaultdict(dict)
for r in read("clips.tsv"):
    if r["length"] != "unreadable" and (s := speed(float(r["length"]), map(float, r["shots"].split()))):
        folders[r["folder"]][r["file"]] = s


def hip(folder):
    """The rate from the hip, and whether aiming differs."""
    clips = folders[folder]
    ready = [s for n, s in clips.items() if "sighted" not in n] or list(clips.values())
    rate = statistics.median(ready)
    return rate, any(abs(s / rate - 1) > 0.03 for s in clips.values())


entries = []
for r in read("races.tsv"):
    if r["perspective"] != "1" or r["actor keywords"] or not r["target keywords"]:
        continue
    for path in r["folders"].split("|"):
        path = path.replace("\\", "/").lower().strip("/")
        path = path[7:] if path.startswith("meshes/") else path
        if path in folders:
            if "/powerarmor/" not in path:
                entries.append((frozenset(r["target keywords"].split()), path))
            break
entries = list(dict.fromkeys(entries))
guns = [g for g in read("guns.tsv") if g["type"] == "9"]
usage = Counter(k for g in guns for k in g["keywords"].split())

rows, unmatched, mixed, uneven = [], [], [], []
for g in guns:
    keys = set(g["keywords"].split())
    fits = [e for e in entries if e[0] <= keys]
    if not fits:
        # The rest of the entry's keywords can come from parts, so go by the gun's rarest keyword that has entries.
        near = [(min(usage[k] for k in e[0] & keys), e) for e in entries if e[0] & keys]
        rare = min((n for n, _ in near), default=99)
        fits = [e for n, e in near if n == rare] if rare <= 12 else []
    if not fits:
        unmatched.append(g)
        continue
    # The entry whose keywords are the most particular to this gun wins, then the one that asks for the fewest.
    best = min(min(usage[k] or 999 for k in e[0]) for e in fits)
    fits = [e for e in fits if min(usage[k] or 999 for k in e[0]) == best]
    fits.sort(key=lambda e: (not e[0] <= keys, len(e[0]) if not e[0] <= keys else -len(e[0]), e[1]))
    rate, aim = hip(fits[0][1])
    others = sorted({round(hip(e[1])[0], 2) for e in fits})
    if others[-1] / others[0] > 1.03:
        mixed.append((g["name"], round(rate, 2), others))
    if aim:
        uneven.append((g["name"], fits[0][1].rsplit("animations/", 1)[-1]))
    rows.append((g, rate))
    if any(x in g["name"].lower() for x in explain):
        print("%s: %.2f x speed %s = %.0f per minute, from %s, keywords %s; all: %s" % (
            g["name"], rate, g["speed"], 60 * rate * float(g["speed"]), fits[0][1].rsplit("animations/", 1)[-1],
            " ".join(sorted(fits[0][0])), others))

with open(target, "w", encoding="utf-8", newline="\n") as out:
    out.write("# Shots per second of a gun's own automatic fire animation, before the gun's speed. Guns that are missing count as 9.09.\n"
              "# Made by tools/fire-rates. plugin|record|shots per second\n")
    for g, rate in sorted(rows, key=lambda x: x[0]["gun"]):
        plugin, record = g["gun"].rsplit(":", 1)
        out.write("%s|%s|%.2f\n" % (plugin, record, rate))

print(len(guns), "guns,", len(rows), "with a rate,", sum(abs(r / STANDARD - 1) > 0.03 for _, r in rows), "of them not standard")
print("rates:", sorted(Counter(round(r, 1) for _, r in rows).items()))
print("no animation found:", len(unmatched), [g["name"] for g in unmatched][:150])
print("differs between grips or parts:", len(mixed), mixed[:60])
print("aiming differs from the hip:", len(uneven), uneven[:60])
