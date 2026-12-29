"""Build the enemy loadout plugin from loadouts.json.

usage: build.py <output folder>

Every list is either "pick" (one entry, weighted by the number beside it) or
"all" (every entry handed out, with the percent chance of each one). An "id" with a plugin name edits that list;
a bare "id" makes a new list of ours. "filter" makes the items use only the
builds that carry that keyword, such as sniper rifles. "count" (or "counts" per
entry) rolls an entry several times. A list of numbers in "counts" splits the entry's weight between them,
so one or two of a round can be equally likely. In "all" an entry can be
[rolls, percent]. "same" rolls once and hands out that result every time.
"chance_global" names the global that sets the chance of nothing.

"rows" is "all" for a list that names an entry twice: [entry, rolls, percent].
"empty" makes a list give nothing.

"pools" are sets of guns. A "pick" that names a pool gets every gun in it
written into the list, sharing the pool's weight, so the game sees flat lists.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ALL_LEVELS, EACH, USE_ALL = 1, 2, 4
LIGHT = 0x200


def sub(sig, data):
    return sig.encode() + struct.pack("<H", len(data)) + data


def record(sig, form, body, flags=0):
    return struct.pack("<4sIIIIHH", sig.encode(), len(body), flags, form, 0, 131, 0) + body


def spread(shares):
    """Whole entry counts that come close to the given shares, in as short a list as will do."""
    total = sum(shares.values())
    best = None
    for size in range(len(shares), 256):
        exact = {k: v / total * size for k, v in shares.items()}
        counts = {k: max(1, int(v)) for k, v in exact.items()}
        for k in sorted(exact, key=lambda k: counts[k] - exact[k])[:max(0, size - sum(counts.values()))]:
            counts[k] += 1
        real = sum(counts.values())
        if real > 255:
            break
        error = max(abs(counts[k] / real / (v / total) - 1) for k, v in shares.items())
        if best is None or error < best[0]:
            best = error, counts
        if error <= 0.1:
            break
    if best is None:
        raise ValueError(f"{len(shares)} different entries do not fit in one list")
    return best[1]


def build(spec):
    masters, names, pools = spec["masters"], spec["names"], spec.get("pools", {})
    lists = {}
    for group in spec["groups"].values():
        for name, l in group.items():
            if name in lists or name in names or name in pools:
                raise ValueError(f"{name}: listed twice")
            lists[name] = l

    def form(text):
        if "|" not in text:
            own = int(text, 16)
            if not 0x800 <= own <= 0xFFF:
                raise ValueError(f"new list ids run from 800 to FFF: {text}")
            return len(masters) << 24 | own
        plugin, number = text.split("|")
        return masters.index(plugin) << 24 | int(number, 16)

    def ref(name):
        return form(lists[name]["id"] if name in lists else names[name])

    records, used = [], set()
    for name, l in lists.items():
        if sum(kind in l for kind in ("pick", "all", "rows", "empty")) != 1:
            raise ValueError(f"{name}: needs one of pick, all, rows or empty")
        if "empty" in l:
            entries = []
        elif "all" in l or "rows" in l:
            rows = l.get("rows") or [[n, *(v if isinstance(v, list) else [1, v])] for n, v in l["all"].items()]
            entries = [(ref(n), 100 - chance, rolls) for n, rolls, chance in rows]
        else:
            rolls = l.get("counts", {})
            picks = {}
            for n, k in l["pick"].items():
                guns = [form(g) for g in pools[n].values()] if n in pools else [ref(n)]
                each = rolls.get(n, l.get("count", 1))
                each = each if isinstance(each, list) else [each]
                for g in guns:
                    for times in each:
                        picks[g, times] = picks.get((g, times), 0) + k / len(guns) / len(each)
            if any(n in pools for n in l["pick"]):
                picks = spread(picks)
            entries = [(g, 0, times) for (g, times), k in picks.items() for _ in range(int(k))]
        if any(not 0 <= none < 100 for _, none, _ in entries):
            raise ValueError(f"{name}: chances run from 1 to 100")
        if any(rolls < 1 for _, _, rolls in entries):
            raise ValueError(f"{name}: rolls start at 1")
        if len(entries) > 255 or not entries and "empty" not in l:
            raise ValueError(f"{name}: {len(entries)} entries")
        me = form(l["id"])
        if me in used:
            raise ValueError(f"{name}: id used twice")
        used.add(me)
        body = sub("EDID", name.encode() + b"\0") + sub("OBND", bytes(12))
        body += sub("LVLD", bytes([l.get("chance_none", 0)])) + sub("LVLM", b"\0")
        flags = USE_ALL if "all" in l or "rows" in l else ALL_LEVELS if l.get("same") else ALL_LEVELS | EACH
        body += sub("LVLF", bytes([flags]))
        if "chance_global" in l:
            body += sub("LVLG", struct.pack("<I", form(l["chance_global"])))
        if entries:
            body += sub("LLCT", bytes([len(entries)]))
        for e, none, rolls in sorted(entries):
            body += sub("LVLO", struct.pack("<HHIHBB", 1, 0, e, rolls, none, 0))
        if "filter" in l:
            body += sub("LLKC", struct.pack("<II", form(l["filter"]), 100))
        if "legendary" in l:
            body += sub("LVSG", struct.pack("<I", form(l["legendary"])))
        records.append((me, record("LVLI", me, body)))

    group = b"".join(r for _, r in sorted(records))
    group = struct.pack("<4sI4sIII", b"GRUP", len(group) + 24, b"LVLI", 0, 0, 0) + group
    own = [f & 0xFFFFFF for f in used if f >> 24 == len(masters)]
    head = sub("HEDR", struct.pack("<fII", 1.0, len(records) + 1, max(own + [0x7FF]) + 1))
    head += sub("CNAM", b"Fallout Iron Man\0")
    for m in masters:
        head += sub("MAST", m.encode() + b"\0") + sub("DATA", bytes(8))
    return record("TES4", 0, head, LIGHT) + group


if __name__ == "__main__":
    with open(os.path.join(HERE, "loadouts.json"), encoding="utf-8") as f:
        spec = json.load(f)
    path = os.path.join(sys.argv[1], spec["plugin"])
    with open(path, "wb") as f:
        f.write(build(spec))
    count = sum(len(g) for g in spec["groups"].values())
    print(path, os.path.getsize(path), "bytes,", count, "lists in", len(spec["groups"]), "groups")
