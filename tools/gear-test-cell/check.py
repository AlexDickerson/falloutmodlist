"""Re-read built GearTest plugins from disk and check every reference."""
import argparse
import json
import os
import re
import struct
import sys

import esp
import pex

ap = argparse.ArgumentParser()
ap.add_argument("--gear", default="gear.json")
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--needs", action="append", default=[], help="a plugin the added boxes take items from")
a = ap.parse_args()
with open(a.gear) as f:
    gear = json.load(f)
known = {tuple(r["key"]): r["type"] for r in gear["records"]}
order = {p["name"].lower(): i for i, p in enumerate(gear["plugins"])}
problems, containers, targets, spots = [], {}, set(), {}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ids.json")) as f:
    fixed = json.load(f)
if len(set(fixed.values())) != len(fixed):
    problems.append("two names share an ID")


def tree(buf, pos, end):
    """Groups must nest exactly; returns the record count."""
    n = 0
    while pos < end:
        size = struct.unpack_from("<I", buf, pos + 4)[0]
        n += 1
        if buf[pos:pos + 4] == b"GRUP":
            n += tree(buf, pos + 24, pos + size)
            pos += size
        else:
            pos += 24 + size
    if pos != end:
        problems.append("group sizes do not add up")
    return n


for path in a.needs:
    p = esp.Plugin(path, os.path.basename(path))
    known.update({p.key(r[1]): r[0] for r in p.records(("ARMO", "WEAP", "LVLI"))})

files = sorted(f for f in os.listdir(a.out) if f.lower().endswith(".esp"))
base = esp.Plugin(os.path.join(a.data, "Fallout4.esm"), "Fallout4.esm")
for name in esp.BASE:
    p = base if name == "Fallout4.esm" else esp.Plugin(os.path.join(a.data, name), name)
    known.update({p.key(f): s for s, f, *_ in p.records(("FURN", "RACE"))})
for name in sorted(files, key=lambda n: n == "GearTest.esp"):
    p = esp.Plugin(os.path.join(a.out, name), name)
    start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
    count = struct.unpack_from("<I", p.buf, 24 + 6 + 4)[0]
    if tree(p.buf, start, len(p.buf)) != count:
        problems.append(f"{name}: header record count is wrong")
    if len(p.masters) > 254 or not p.light:
        problems.append(f"{name}: {len(p.masters)} masters, light={p.light}")
    ranks = [order.get(m, 10_000) for m in p.masters]
    # Plugins made elsewhere keep the master order of the file they came from.
    if re.fullmatch(r"GearTest[A-Z]?\.esp", name) and ranks != sorted(ranks):
        problems.append(f"{name}: masters out of load order")
    known.update({p.key(r[1]): r[0] for r in p.records(("LVLI",))})
    ids = set()
    for sig, pos, size in p.groups():
        for rec, form, flags, off, length in p.walk(pos + 24, pos + size):
            if rec == "GRUP":
                continue
            key = p.key(form)
            if form in ids or (key[0] == p.name and not 0x800 <= key[1] <= 0xFFF):
                problems.append(f"{name}: bad id {form:08X}")
            ids.add(form)
            fields = list(esp.subs(p.data(flags, off, length)))
            if rec == "CONT":
                containers[key] = dict(fields)["FULL"]
                items = [struct.unpack("<Ii", v) for k, v in fields if k == "CNTO"]
                if struct.unpack("<I", dict(fields)["COCT"])[0] != len(items):
                    problems.append(f"{name}: item count wrong")
                problems += [f"{name}: missing item {p.key(i)}" for i, _ in items if p.key(i) not in known]
            elif rec == "REFR":
                target = p.key(struct.unpack("<I", dict(fields)["NAME"])[0])
                if target not in containers and known.get(target) != "FURN":
                    problems.append(f"{name}: missing base {target}")
                if target in containers:
                    if key[1] != fixed.get(containers[target].rstrip(b"\0").decode("cp1252")):
                        problems.append(f"{name}: {containers[target]} is not at its fixed ID")
                    spots[target] = struct.unpack("<6f", dict(fields)["DATA"])
            elif rec == "NPC_":
                f = dict(fields)
                if f["EDID"].startswith(b"GearTest_Part_"):     # a copy that a target takes parts from
                    known[key] = rec
                    furniture = p.key(struct.unpack("<I", f.get("PFRN", bytes(4)))[0])
                    if known.get(furniture) != "FURN" or p.masters[0] != "fallout4.esm":
                        problems.append(f"{name}: power armor part without its frame")
                    continue
                targets.add(key)
                links = [f["TPLT"]] + [f["TPTA"][i:i + 4] for i in range(0, 52, 4)] + [f["RNAM"]]
                for raw in {x for x in links if any(x)}:
                    link = p.key(struct.unpack("<I", raw)[0])
                    if known.get(link) not in ("NPC_", "RACE"):
                        problems.append(f"{name}: target points at missing {link}")
                if any(f["AIDT"][:2]) or any(f["AIDT"][5:]):
                    problems.append(f"{name}: target could start a fight")
                if f.get("PKID") != struct.pack("<I", 0x01CC29) or p.masters[0] != "fallout4.esm":
                    problems.append(f"{name}: target without its stay-put package")
                if b"IronManRangeTarget" not in f["VMAD"]:
                    problems.append(f"{name}: target without its script")
            elif rec == "ACHR":
                if p.key(struct.unpack("<I", dict(fields)["NAME"])[0]) not in targets:
                    problems.append(f"{name}: missing target {form:08X}")
            elif rec == "CELL":
                src = next(r for r in base.records(("CELL",)) if r[0] == "CELL" and r[1] == form)
                old = list(esp.subs(base.data(*src[2:])))
                if [x for x in old if x[0] != "FULL"] != [x for x in fields if x[0] != "FULL"]:
                    problems.append("room record differs from the base game beyond its name")
    print(name, len(ids), "records", len(p.masters), "masters")
if set(spots) != set(containers):
    problems.append("some lockers are not placed")
boxes = sorted(spots.values())
for i, p in enumerate(boxes):
    for q in boxes[i + 1:]:
        if q[0] - p[0] >= 36:
            break
        if abs(p[1] - q[1]) < 32 and p[5] == q[5] and abs(p[2] - q[2]) < 32:
            problems.append(f"lockers overlap at {p[:3]}")
print("lockers span x %.0f to %.0f, y %.0f to %.0f, z %.0f to %.0f"
      % sum(((min(c), max(c)) for c in list(zip(*boxes))[:3]), ()))
if not pex.selftest(a.data):
    problems.append("the script writer no longer reproduces Bethesda's file")
with open(os.path.join(a.out, "Scripts", "IronManRangeTarget.pex"), "rb") as f:
    if f.read() != pex.target_script():
        problems.append("the target script is out of date")
print(len(targets), "targets")
print("\n".join(problems[:20]) or "OK: every item, locker, target and master resolves")
sys.exit(bool(problems))
