"""Find missing files and broken record links in the active load order. Read-only on the modlist.

python3 scan.py --mo2 <MO2 folder> --data <game Data folder> --out <folder>
"""
import argparse
import csv
import gzip
import json
import os
import re
import struct
import time
from collections import Counter, defaultdict

import esp
import files as vf

BASE = {b.lower() for b in esp.BASE}
u32 = lambda b, o=0: struct.unpack_from("<I", b, o)[0]
FACE = "meshes/actors/character/facegendata/"

# Subrecords holding links: offsets of single links, or 'all' for a plain list,
# or ('step', size) for the first field of each fixed-size entry.
ANY = {"KWDA": "all", "PTRN": [0], "MODS": [0], "MO2S": [0], "MO3S": [0], "MO4S": [0], "MO5S": [0],
       "DSTD": [8, 12], "DMDS": [0], "PRPS": ("step", 8), "APPR": "all", "CNTO": [0]}
LINKS = {
    "WEAP": {"ETYP": [0], "EITM": [0], "BIDS": [0], "BAMT": [0], "YNAM": [0], "ZNAM": [0], "INRD": [0],
             "LNAM": [0], "WAMD": [0], "WZMD": [0], "CNAM": [0], "NNAM": [0], "FNAM": [29], "CRDT": [8],
             "DNAM": [0, 40, 44, 73, 77, 81, 85, 89, 93, 97, 101], "DAMA": ("step", 8)},
    "ARMO": {"EITM": [0], "YNAM": [0], "ZNAM": [0], "ETYP": [0], "BIDS": [0], "BAMT": [0], "RNAM": [0],
             "INRD": [0], "MODL": [0], "TNAM": [0], "DAMA": ("step", 8)},
    "ARMA": {"RNAM": [0], "NAM0": [0], "NAM1": [0], "NAM2": [0], "NAM3": [0], "MODL": [0], "SNDD": [0], "ONAM": [0]},
    "AMMO": {"YNAM": [0], "ZNAM": [0], "DNAM": [0]},
    "OMOD": {"MNAM": "all", "FNAM": "all", "LNAM": [0]},
    "COBJ": {"YNAM": [0], "ZNAM": [0], "CNAM": [0], "BNAM": [0], "ANAM": [0], "FNAM": "all", "FVPA": ("step", 8)},
    "NPC_": {"RNAM": [0], "VTCK": [0], "TPLT": [0], "INAM": [0], "SNAM": [0], "SPLO": [0], "PRKR": [0],
             "PNAM": [0], "HCLF": [0], "BCLF": [0], "CNAM": [0], "DOFT": [0], "SOFT": [0], "DPLT": [0],
             "ZNAM": [0], "WNAM": [0], "ATKR": [0], "PKID": [0], "FTST": [0], "TPTA": "all"},
    "LVLI": {"LVLO": [4], "LVLG": [0], "LLKC": ("step", 8)},
    "LVLN": {"LVLO": [4], "LVLG": [0], "LLKC": ("step", 8)},
    "LVSP": {"LVLO": [4]},
    "FLST": {"LNAM": [0]},
    "OTFT": {"INAM": "all"},
    "EXPL": {"EITM": [0], "MNAM": [0], "DATA": [0, 4, 8, 12, 16, 20]},
    "PROJ": {"DATA": [16, 20, 32, 36, 52, 56, 60, 80, 84, 89]},
    "ALCH": {"YNAM": [0], "ZNAM": [0], "EFID": [0], "CUSD": [0]},
    "SPEL": {"EFID": [0], "ETYP": [0]}, "ENCH": {"EFID": [0]},
    "MISC": {"YNAM": [0], "ZNAM": [0], "CVPA": ("step", 8)},
    "CONT": {"SNAM": [0], "QNAM": [0], "TNAM": [0], "ONAM": [0]},
    "IPDS": {"PNAM": ("step", 8)},
    "SOUN": {"SDSC": [0]},
    "KSSM": {"DNAM": [0], "ENAM": [0], "VNAM": [0], "KNAM": [0], "RNAM": [4]},
    "HDPT": {"HNAM": [0], "TNAM": [0], "CNAM": [0], "RNAM": [0]},
    "REFR": {"NAME": [0], "XEZN": [0], "XESP": [0], "XTEL": [0], "XLRL": [0], "XLKR": [0, 4], "XLRT": "all"},
    "ACHR": {"NAME": [0], "XEZN": [0], "XESP": [0], "XLRL": [0], "XLKR": [0, 4]},
    "SCOL": {"ONAM": [0]},
    "RACE": {"SAKD": [0], "STKD": [0], "SRAC": [0]},
}
KIND = {".nif": ("model", "meshes"), ".bto": ("model", "meshes"), ".tri": ("model", "meshes"),
        ".bgsm": ("material", "materials"), ".bgem": ("material", "materials"),
        ".dds": ("texture", "textures"), ".hkx": ("animation", "meshes"), ".hkt": ("animation", "meshes"),
        ".wav": ("sound", "sound"), ".xwm": ("sound", "sound"), ".fuz": ("sound", "sound"),
        ".swf": ("menu", "interface"), ".bik": ("video", "video"), ".bk2": ("video", "video")}
# Original material names in a swap are only a lookup key, not a file the game opens.
# Attack events in RACE can end in ".hkt" but are event names.
IGNORE_PATHS = {("MSWP", "BNAM"), ("RACE", "ATKE")}


def ext(path):
    return "." + path.rsplit(".", 1)[-1].lower()


class Reader:
    def __init__(self, b):
        self.b, self.p = b, 0

    def get(self, f):
        v = struct.unpack_from("<" + f, self.b, self.p)[0]
        self.p += struct.calcsize("<" + f)
        return v

    def text(self):
        n = self.get("H")
        self.p += n
        return self.b[self.p - n:self.p].decode("cp1252", "replace")


def vmad(b, quest=False):
    """Script names, [(script, property, raw form ID)], fragment script names."""
    r = Reader(b)
    r.get("h")
    fmt = r.get("h")
    names, objs = [], []

    def obj(where):
        if fmt == 2:
            r.p += 4
            objs.append((*where, r.get("I")))
        else:
            objs.append((*where, r.get("I")))
            r.p += 4

    def value(t, where):
        if t == 1:
            obj(where)
        elif t == 2:
            r.text()
        elif t in (3, 4):
            r.p += 4
        elif t == 5:
            r.p += 1
        elif t in (6, 7):
            for _ in range(r.get("I")):
                member = r.text()
                k = r.get("B")
                r.p += 1
                value(k, (where[0], where[1] + "." + member))
        elif 11 <= t <= 17:
            for _ in range(r.get("I")):
                value(t - 10, where)
        elif t:
            raise ValueError(f"property type {t}")

    for _ in range(r.get("H")):
        s = r.text()
        r.p += 1
        if s:
            names.append(s)
        for _ in range(r.get("H")):
            prop = r.text()
            t = r.get("B")
            r.p += 1
            value(t, (s, prop))
    rest = b[r.p:]
    if quest and len(rest) >= 3 and struct.unpack_from("<H", rest, 1)[0] == 0:
        rest = b""              # names a fragment script but never calls it
    frags = {m.decode("latin1") for m in re.findall(rb"(?:\w+:)*Fragments:\w+:\w+", rest)}
    return names, objs, frags


def template_links(b):
    """OBTS: one built-in parts combination."""
    inc, props = struct.unpack_from("<II", b)
    kws = b[15]
    out = [("keyword", u32(b, 16 + 4 * i)) for i in range(kws)]
    pos = 16 + 4 * kws + 2
    for _ in range(inc):
        out.append(("part", u32(b, pos)))
        pos += 7
    return out + prop_links(b, pos, props)


def omod_links(b):
    inc, props = struct.unpack_from("<II", b)
    out = [("attach point", u32(b, 16))]
    n = u32(b, 20)
    out += [("parent slot", u32(b, 24 + 4 * i)) for i in range(n)]
    pos = 24 + 4 * n
    pos += 4 + 8 * u32(b, pos)
    for _ in range(inc):
        out.append(("included part", u32(b, pos)))
        pos += 7
    return out + prop_links(b, pos, props)


def prop_links(b, pos, props):
    out = []
    for i in range(props):
        kind = b[pos + 24 * i]
        if kind in (4, 6):
            out.append((f"property {struct.unpack_from('<H', b, pos + 24 * i + 8)[0]}", u32(b, pos + 24 * i + 12)))
    return out


def as_path(raw):
    """The text if this subrecord is a file path, else None."""
    if len(raw) < 6 or raw[-1] != 0:
        return None
    dot = raw.rfind(b".", len(raw) - 6)
    if dot < 0 or raw[dot:-1].lower().decode("latin1") not in KIND:
        return None
    s = raw[:-1].decode("cp1252", "replace")
    return s if s.isprintable() else None


def parse(p, sig, form, flags, data):
    rec = {"type": sig, "from": p.name, "edid": "", "name": "", "paths": [], "links": [], "scripts": [], "anim": []}
    table = LINKS.get(sig, {})
    previous = None
    for name, raw in esp.subs(data):
        last, previous = previous, name
        if name == "EDID":
            rec["edid"] = raw.rstrip(b"\0").decode("cp1252", "replace")
            continue
        if name == "FULL":
            rec["name"] = "" if p.localized else p.text(raw)
            continue
        path = as_path(raw)
        if path:
            if (sig, name) not in IGNORE_PATHS:
                rec["paths"].append((name, path))
            continue
        if sig == "RACE" and name == "SAPT":
            if last != "SAPT":
                rec["anim"].append([])      # one animation set; the game tries its folders in order
            rec["anim"][-1].append(raw.rstrip(b"\0").decode("cp1252", "replace"))
            continue
        try:
            if name == "VMAD":
                names, objs, frags = vmad(raw, sig == "QUST")
                rec["scripts"] += names + sorted(frags)
                rec["links"] += [(f"script {s}.{k}", p.key(v)) for s, k, v in objs if v]
                continue
            if name == "OBTS":
                rec["links"] += [("template " + k, p.key(v)) for k, v in template_links(raw) if v]
                continue
            if name == "DATA" and sig == "OMOD":
                rec["links"] += [(k, p.key(v)) for k, v in omod_links(raw) if v]
                continue
        except (struct.error, ValueError, IndexError) as e:
            rec["links"].append((f"UNREADABLE {name}: {e}", None))
            continue
        how = table.get(name) or ANY.get(name)
        if how is None:
            continue
        if how == "all":
            at = range(0, len(raw) - 3, 4)
        elif isinstance(how, tuple):
            at = range(0, len(raw) - 3, how[1])
        else:
            at = [o for o in how if o + 4 <= len(raw)]
        rec["links"] += [(name, p.key(u32(raw, o))) for o in at if u32(raw, o) not in (0, 0xFFFFFFFF)]
    return rec


def reach(recs):
    """Which mod records can turn up: 'yes' without crafting, 'craft' through an attachment recipe.

    Starts from everything mods place in the world, every base game record they change, and their quests.
    The dev-only gear test room doesn't count. Items handed out by a DLL or RobCo Patcher aren't seen."""
    test = lambda r: r["from"].startswith("geartest")
    seen, todo = {}, []

    def visit(k, how):
        if k in recs and k not in seen and not test(recs[k]):
            seen[k] = how
            todo.append(k)

    def spread(how):
        while todo:
            k = todo.pop()
            for _, t in recs[k]["links"]:
                if t in recs and recs[t]["type"] != "COBJ":
                    visit(t, how)
            for t in by_keyword.get(k, ()):
                visit(t, how)

    by_keyword = defaultdict(list)          # gunshot sounds are picked by weapon keyword
    for k, r in recs.items():
        if r["type"] == "KSSM":
            for f, t in r["links"]:
                if f == "KNAM" and t and t[0] not in BASE:
                    by_keyword[t].append(k)
    for k, r in recs.items():
        if test(r):
            continue
        if r["type"] in ("REFR", "ACHR"):
            for _, t in r["links"]:
                visit(t, "yes")
        elif (k[0] in BASE and r["type"] not in ("COBJ", "OMOD", "KYWD")) or r["type"] == "QUST":
            visit(k, "yes")
    spread("yes")
    for r in list(recs.values()):
        if r["type"] == "COBJ":
            for f, t in r["links"]:
                if f == "CNAM" and t in recs and recs[t]["type"] == "OMOD" and t not in seen \
                        and any(g == "MNAM" and seen.get(x) == "yes" for g, x in recs[t]["links"]):
                    visit(t, "craft")
    spread("craft")
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mo2", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--profile", default="Simple Ammo Switch")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    say = lambda *x: print(f"{time.time() - t0:6.1f}s", *x, flush=True)

    plugins, no_file = esp.load_order(a.mo2, a.data, a.profile)
    say(len(plugins), "plugins; listed but missing:", no_file)
    vfs = vf.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
    say(len(vfs.index), "files the game can load")

    exists, winners = {}, {}
    for p in plugins:
        base = p.name in BASE
        for sig, pos, size in p.groups():
            for sg, form, flags, off, n in p.walk(pos + 24, pos + size):
                if sg == "GRUP":
                    continue
                k = p.key(form)
                exists[k] = sg
                if base:
                    continue
                if flags & 0x20:
                    winners.pop(k, None)
                    continue
                winners[k] = (p, sg, form, flags, off, n)
    say(len(exists), "records,", len(winners), "won by mods")

    problems, edids = [], {}
    recs = {}
    for k, (p, sg, form, flags, off, n) in winners.items():
        recs[k] = parse(p, sg, form, flags, p.data(flags, off, n))
    say("records read")

    fid = lambda k: f"{k[0]}:{k[1]:06X}"
    seen_in_game = reach(recs)
    users = defaultdict(set)
    for k, r in recs.items():
        for _, t in r["links"]:
            if t in recs and r["type"] not in ("REFR", "ACHR"):
                users[t].add(k)

    def found(path, kind):
        if path in vfs.index:
            return True
        if kind == "sound":
            return any(path[:-3] + e in vfs.index for e in ("wav", "xwm", "fuz"))
        return kind == "animation" and path[:-3] + "hkt" in vfs.index

    def add(kind, key, where, what, note=""):
        r = recs[key] if key else {}
        if kind != "link" and what in vfs.unloaded:
            note = (note + "; " if note else "") + "only in an archive the game doesn't load: " + vfs.unloaded[what]
        if what in vfs.hidden:
            note = (note + "; " if note else "") + "hidden in MO2: " + " / ".join(vfs.hidden[what])
        problems.append(dict(kind=kind, plugin=r.get("from", ""), type=r.get("type", ""), id=fid(key) if key else "",
                             edid=r.get("edid", ""), name=r.get("name", ""), field=where, missing=what, note=note))

    builtin = defaultdict(list)
    active = {p.name for p in plugins}
    models, materials, textures = defaultdict(list), defaultdict(list), defaultdict(list)
    for k, r in recs.items():
        for field, raw in r["paths"]:
            kind, root = KIND[ext(raw)]
            path = vf.norm(raw, root)
            if kind == "sound" and not path.startswith("sound/") or path.startswith("sound/data/"):
                path = "sound/" + path.split("data/")[-1]
            if not found(path, kind):
                add(kind, k, field, path)
            elif path.endswith(".nif"):
                models[path].append(k)
            elif kind == "material":
                materials[path].append(("record", k))
        for t, target in r["links"]:
            if t.startswith("UNREADABLE"):
                add("unreadable", k, t, "")
            elif target not in exists:
                if target[0] == "fallout4.esm" and target[1] < 0x800:
                    builtin[target[1]].append(k)    # defined by the game program, not by a plugin
                    continue
                note = ""
                if target[0] not in active:
                    note = "plugin not active"
                add("link", k, t, fid(target), note)
        for s in set(r["scripts"]):
            path = "scripts/" + s.replace(":", "/").lower() + ".pex"
            if path not in vfs.index:
                add("script", k, "VMAD", path)
        for group in r["anim"]:
            paths = [vf.norm(f, "meshes").rstrip("/") for f in group]
            there = [f for f in paths if f in vfs.folders or f in vfs.index]
            if paths and paths[0] not in there:
                add("animation", k, "SAPT", paths[0],
                    "main folder missing, uses " + there[0] if there else "no folder of this set exists")
    say(len(problems), "problems in records;", len(models), "models to open")

    bad = 0
    for path, owners in models.items():
        if vfs.index[path][1]:
            continue            # base game file
        try:
            mats, texs, hkx = vf.nif_refs(vfs.read(path))
        except Exception as e:
            add("unreadable", owners[0], path, "", f"{type(e).__name__}: {e}")
            bad += 1
            continue
        for m in mats:
            materials[vf.norm(m, "materials")].append((path, owners[0]))
        for slot, t in texs:
            textures[vf.norm(t, "textures")].append((path, owners[0], slot))
        for h in hkx:
            if not found(vf.norm(h, "meshes"), "animation"):
                add("animation", owners[0], path, vf.norm(h, "meshes"), "behavior file named in the model")
    say(len(materials), "materials to open;", bad, "unreadable models")
    for path, uses in materials.items():
        if path not in vfs.index:
            for src, k in uses:
                if src != "record":
                    add("material", k, src, path)
            continue
        if vfs.index[path][1]:
            continue
        try:
            for slot, t in vf.material_refs(vfs.read(path)):
                textures[vf.norm(t, "textures")].append((path, uses[0][1], slot))
        except Exception as e:
            add("unreadable", uses[0][1], path, "", f"{type(e).__name__}: {e}")
    for path, uses in textures.items():
        if path not in vfs.index:
            for src, k, slot in uses:
                add("texture", k, src, path, slot)
    say(len(textures), "textures checked")

    # A mod that copies a base game record copies its faults too. Mark those.
    want = {(x["id"].rsplit(":", 1)[0], int(x["id"].rsplit(":", 1)[1], 16)) for x in problems if x["id"]}
    want = {k for k in want if k[0] in BASE}
    original = {}
    for p in plugins:
        if p.name in BASE and want:
            types = {recs[k]["type"] for k in want} - {"REFR", "ACHR"}
            for sg, form, flags, off, n in p.records(types):
                if p.key(form) in want:
                    r = parse(p, sg, form, flags, p.data(flags, off, n))
                    original[p.key(form)] = {vf.norm(v, KIND[ext(v)][1]) for _, v in r["paths"]} \
                        | {"scripts/" + v.replace(":", "/").lower() + ".pex" for v in r["scripts"]} \
                        | {vf.norm(v, "meshes").rstrip("/") for g in r["anim"] for v in g} | {fid(t) for _, t in r["links"] if t}
    for x in problems:
        if x["id"] and x["missing"]:
            owner, num = x["id"].rsplit(":", 1)
            if x["missing"] in original.get((owner, int(num, 16)), ()):
                x["note"] = (x["note"] + "; " if x["note"] else "") + "same in the base game"

    mod_of = {p.name: os.path.basename(os.path.dirname(p.path)) for p in plugins}
    for x in problems:
        x["mod"] = mod_of.get(x["plugin"], "")
        x["used by"] = x["in game"] = ""
        if x["id"]:
            owner, num = x["id"].rsplit(":", 1)
            x["in game"] = seen_in_game.get((owner, int(num, 16)), "")
            x["used by"] = "; ".join(sorted({f"{recs[u]['type']} {recs[u]['name'] or recs[u]['edid']}"
                                             for u in users[(owner, int(num, 16))]
                                             if not recs[u]["from"].startswith("geartest")})[:6])
    problems.sort(key=lambda x: (x["kind"], x["mod"].lower(), x["edid"].lower(), x["missing"]))
    os.makedirs(a.out, exist_ok=True)
    cols = ["kind", "mod", "plugin", "type", "id", "edid", "name", "field", "missing", "in game", "note", "used by"]
    ident = lambda x: (x["kind"], x["id"], x["field"], x["missing"])
    old_file = os.path.join(a.out, "problems.tsv")
    if os.path.exists(old_file):
        with open(old_file, newline="", encoding="utf-8") as f:
            old = {ident(x): x for x in csv.DictReader(f, delimiter="\t")}
        now = {ident(x): x for x in problems}
        with open(os.path.join(a.out, "changes.tsv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, ["change"] + cols, delimiter="\t")
            w.writeheader()
            w.writerows({"change": "new", **now[i]} for i in now if i not in old)
            w.writerows({"change": "fixed", **old[i]} for i in old if i not in now)
        say(sum(i not in old for i in now), "new and", sum(i not in now for i in old), "fixed since the last scan")
    with open(old_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, delimiter="\t")
        w.writeheader()
        w.writerows(problems)
    with open(os.path.join(a.out, "archives.tsv"), "w", encoding="utf-8") as f:
        f.writelines("\t".join(x) + "\n" for x in sorted(vfs.problems))
    with open(os.path.join(a.out, "builtin.tsv"), "w", encoding="utf-8") as f:
        f.writelines(f"{i:06X}\t{len(u)}\t{'; '.join(recs[k]['edid'] for k in u[:5])}\n" for i, u in sorted(builtin.items()))
    with open(os.path.join(a.out, "hidden.tsv"), "w", encoding="utf-8") as f:
        f.writelines(f"{m}\t{where}\t{n}\n" for n, (m, where) in sorted(vfs.hidden.items(), key=lambda x: (x[1], x[0])))
    with gzip.open(os.path.join(a.out, "records.jsonl.gz"), "wt", encoding="utf-8") as f:
        for k, r in recs.items():
            if r["type"] not in ("REFR", "ACHR"):
                f.write(json.dumps([fid(k), r["type"], r["from"], r["edid"], r["name"], seen_in_game.get(k, ""), r["paths"],
                                    [[w, fid(t)] for w, t in r["links"] if t]]) + "\n")
    with gzip.open(os.path.join(a.out, "files.txt.gz"), "wt", encoding="utf-8") as f:
        f.writelines(f"{n}\t{v[0]}\n" for n, v in vfs.index.items() if not v[1])
    summary = {"plugins": len(plugins), "plugins listed but missing": no_file, "files": len(vfs.index),
               "records from mods": len(recs), "models opened": len(models), "materials": len(materials),
               "problems": Counter(x["kind"] for x in problems),
               "problems by whether it can turn up": Counter(x["in game"] or "no" for x in problems)}
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    say(json.dumps(summary))


if __name__ == "__main__":
    main()
