"""Dump the winning loot and character records of a load order to JSON.

usage: extract.py <MO2 root> <game Data folder> <profile> <out.json>
Read-only on both folders. Needs esp.py next to it.
"""
import json
import os
import re
import struct
import sys
import time

import esp

ITEMS = {"WEAP", "ARMO", "AMMO", "ALCH", "MISC", "KEYM", "BOOK", "NOTE", "OMOD"}
WANTED = ITEMS | {"LVLI", "LVLN", "NPC_", "OTFT", "GLOB", "FACT", "RACE", "KYWD",
                  "QUST", "FLST"}


def u32(b, o=0):
    return struct.unpack_from("<I", b, o)[0]


def kid(key):
    return f"{key[0]}|{key[1]:06X}" if key else None


def vmad_scripts(data, ref):
    """Scripts and properties of a VMAD block; stops quietly at fragments."""
    pos = 0

    def take(fmt):
        nonlocal pos
        v = struct.unpack_from("<" + fmt, data, pos)
        pos += struct.calcsize("<" + fmt)
        return v[0] if len(v) == 1 else v

    def text():
        nonlocal pos
        n = take("H")
        s = data[pos:pos + n].decode("cp1252", "replace")
        pos += n
        return s

    def value(kind):
        if kind in (0, 6):
            return None
        if kind == 1:
            take("H")
            take("h")
            return ref(take("I"))
        if kind == 2:
            return text()
        if kind == 3:
            return take("i")
        if kind == 4:
            return round(take("f"), 4)
        if kind == 5:
            return bool(take("B"))
        if kind == 7:
            return members(take("I"))
        if 11 <= kind <= 17:
            return [value(kind - 10) for _ in range(take("I"))]
        raise ValueError(kind)

    def members(n):
        out = {}
        for _ in range(n):
            name = text()
            kind = take("B")
            take("B")
            out[name] = value(kind)
        return out

    take("HH")
    out = []
    for _ in range(take("H")):
        name = text()
        take("B")
        out.append({"script": name, "props": members(take("H"))})
    return out


def parse(sig, plugin, flags, body):
    ref = lambda raw: kid(plugin.key(raw))
    r = {"t": sig}
    entries = []
    if flags & 0x4:
        r["np"] = 1                      # not playable
    for s, d in esp.subs(body):
        if s == "EDID" and "e" not in r:
            r["e"] = d.rstrip(b"\0").decode("cp1252", "replace")
        elif s == "FULL" and "n" not in r:
            r["n"] = plugin.text(d)
        elif sig in ("LVLI", "LVLN"):
            if s == "LVLD":
                r["cn"] = d[0]
            elif s == "LVLM":
                r["max"] = d[0]
            elif s == "LVLF":
                r["f"] = d[0]
            elif s == "LVLG" and u32(d):
                r["g"] = ref(u32(d))
            elif s == "LVLO":
                entries.append([struct.unpack_from("<H", d)[0], ref(u32(d, 4)),
                                struct.unpack_from("<H", d, 8)[0], d[10]])
            elif s == "LVSG" and u32(d):
                r["epic"] = ref(u32(d))
            elif s == "LLKC":
                r["kc"] = [[ref(u32(d, i)), u32(d, i + 4)] for i in range(0, len(d) - 7, 8)]
        elif sig == "OTFT" and s == "INAM":
            entries += [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
        elif sig == "FLST" and s == "LNAM":
            entries.append(ref(u32(d)))
        elif sig == "GLOB" and s == "FLTV":
            r["v"] = struct.unpack("<f", d)[0]
        elif sig == "WEAP" and s == "LNAM" and u32(d):
            r["ammo"] = ref(u32(d))
        elif sig == "WEAP" and s == "DNAM":
            r["dn"] = d.hex()
        elif sig in ("WEAP", "ARMO") and s == "KWDA":
            r["kw"] = [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
        elif sig == "ARMO" and s == "BOD2":
            r["slots"] = u32(d)
        elif sig in ("WEAP", "ARMO") and s in ("TNAM", "CNAM") and len(d) == 4 and u32(d):
            r["tpl"] = ref(u32(d))
        elif sig == "ALCH" and s == "ENIT":
            r["af"] = u32(d, 4)
        elif sig == "NPC_":
            if s == "ACBS":
                f, _, lvl, lo, hi, _, tf = struct.unpack_from("<IhHHHhH", d)
                r.update(f=f, lvl=lvl, lo=lo, hi=hi, tf=tf)
            elif s == "TPLT" and u32(d):
                r["tpl"] = ref(u32(d))
            elif s == "TPTA":
                r["ta"] = [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
            elif s == "SNAM":
                r.setdefault("fac", []).append([ref(u32(d)), struct.unpack_from("<b", d, 4)[0]])
            elif s == "CNTO":
                r.setdefault("inv", []).append([ref(u32(d)), struct.unpack_from("<i", d, 4)[0]])
            elif s == "DOFT" and u32(d):
                r["out"] = ref(u32(d))
            elif s == "INAM" and u32(d):
                r["die"] = ref(u32(d))
            elif s == "RNAM" and u32(d):
                r["race"] = ref(u32(d))
            elif s == "PFRN" and u32(d):
                r["pa"] = ref(u32(d))
            elif s == "KWDA":
                r["kw"] = [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
            elif s == "VMAD":
                try:
                    r["vm"] = vmad_scripts(d, ref)
                except (ValueError, struct.error):
                    r["vm"] = "unread"
        elif sig == "QUST":
            if s == "VMAD":
                try:
                    r["vm"] = vmad_scripts(d, ref)
                except (ValueError, struct.error):
                    r["vm"] = "unread"
            elif s == "DNAM":
                r["qf"] = struct.unpack_from("<H", d)[0]
    if entries:
        r["x"] = entries
    return r


def robco(mo2, profile):
    """RobCo Patcher files that add to leveled lists: [list, item, level, count, chance none]."""
    prof = os.path.join(mo2, "profiles", profile, "modlist.txt")
    found, seen = [], set()
    for name in [l[1:] for l in esp.lines(prof) if l[0] == "+"]:
        root = os.path.join(mo2, "mods", name, "F4SE", "Plugins", "RobCo_Patcher", "leveledList")
        for folder, _, files in os.walk(root):
            for f in files:
                rel = os.path.relpath(os.path.join(folder, f), root).lower()
                if not f.lower().endswith(".ini") or rel in seen:
                    continue
                seen.add(rel)
                for line in open(os.path.join(folder, f), encoding="utf-8-sig", errors="replace"):
                    line = line.strip()
                    if not line or line[0] in ";/#":
                        continue
                    m = re.fullmatch(r"filterByLLs=([^:]+):addToLLs=([^:]+)", line)
                    found.append({"mod": name, "line": line, "ok": bool(m)})
                    if m:
                        fid = lambda s: "%s|%06X" % (s.split("|")[0].strip().lower(),
                                                     int(s.split("|")[1], 16) & 0xFFFFFF)
                        adds = []
                        for a in m[2].split(","):
                            item, lvl, cnt, none = a.split("~")
                            adds.append([int(lvl), fid(item), int(cnt), int(none)])
                        found[-1].update(lists=[fid(x) for x in m[1].split(",")], adds=adds)
    return found


def ini(path):
    out = {}
    if os.path.exists(path):
        for l in open(path, encoding="utf-8-sig", errors="replace"):
            if "=" in l and l.strip()[0] not in ";#":
                k, v = l.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def main(mo2, data, profile, out):
    t0 = time.time()
    plugins, missing = esp.load_order(mo2, data, profile)
    won = {}
    for p in plugins:
        if p.localized:
            esp.load_strings(p, data)
        for sig, form, flags, off, size in p.records(WANTED):
            if sig not in WANTED:        # dialogue and scenes sit inside the quest group
                continue
            key = p.key(form)
            chain = won[key][4] if key in won else []
            won[key] = (p, sig, flags, (off, size), chain + [p.display])
    records = {}
    for key, (p, sig, flags, (off, size), chain) in won.items():
        if flags & 0x20:                 # deleted
            continue
        r = parse(sig, p, flags, p.data(flags, off, size))
        r["p"] = chain
        # Older records have leftover bytes where "chance none" sits: 155 and 210 in Fallout4.esm.
        if sig in ("LVLI", "LVLN") and struct.unpack_from("<H", p.buf, off - 4)[0] < 69:
            for entry in r.get("x", []):
                entry[3] = 0
        records[kid(key)] = r
    active = [l[1:] for l in esp.lines(os.path.join(mo2, "profiles", profile, "modlist.txt"))
              if l[0] == "+"]
    level = {}
    if "Unleveled World - F4SE" in active:
        level = ini(os.path.join(mo2, "mods", "Unleveled World - F4SE", "F4SE", "Plugins",
                                 "GLXRM_UnleveledWorld.ini"))
    result = {"built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "profile": profile,
              "plugins": [p.display for p in plugins], "missing": missing,
              "unleveled": level, "robco": robco(mo2, profile), "records": records}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, separators=(",", ":"))
    print(f"{len(plugins)} plugins, {len(records)} records, missing {missing}, "
          f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(*sys.argv[1:5])
