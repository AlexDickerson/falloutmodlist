"""Add the low-res skin recipes to IronManRecipes.esp.

Niero's CROSS mods and Handmaiden offer skins at the armor bench that are only blurry placeholders
in the Nexus files. Attachment recipes have no bench keyword to change, so each override keeps
everything but points its created object at nothing, and the bench no longer lists the skin.

    python3 hide_low_res.py --plugins DIR --order plugins.txt --recipes IronManRecipes.esp --out DIR
"""
import argparse
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "outfits"))
import esp                                      # noqa: E402
from build import Game, field, u32              # noqa: E402

MARK = b"requires free skin pack"
NAME = "IronManRecipes.esp"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugins", required=True)
    ap.add_argument("--order", required=True)
    ap.add_argument("--recipes", required=True, help="the version to extend, without these recipes")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    assert os.path.abspath(a.recipes) != os.path.abspath(os.path.join(a.out, NAME)), "would overwrite its input"
    g = Game([a.plugins], a.order)
    skins = {k for k, r in g.rec.items() if r[0] == "OMOD" and any(MARK in v.lower() for v in g.get(k, "DESC"))}
    files = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(a.plugins, "*.es*"))}
    last = {}                                   # recipe -> (flags, fields, plugin) of the winner
    for n in g.order:
        if n in files and n != NAME.lower():
            p = esp.Plugin(files[n], os.path.basename(files[n]))
            for _, form, flags, at, size in p.records(("COBJ",)):
                last[p.key(form)] = (flags, list(esp.subs(p.data(flags, at, size))), p)
    made = lambda r: next((r[2].key(u32(v)) for s, v in r[1] if s == "CNAM" and len(v) == 4), None)
    hide = {k: r for k, r in last.items() if made(r) in skins}

    raw = open(a.recipes, "rb").read()
    old = esp.Plugin(a.recipes, NAME)
    masters = list(old.masters)
    before = len(masters)
    masters += sorted({k[0] for k in hide} - set(masters), key=list(g.order).index)
    assert len(masters) <= 254
    own = len(masters)
    move = lambda form: (own << 24 | form & 0xFFFFFF) if form >> 24 >= before else form

    head = u32(raw, 4)
    top = list(esp.subs(raw[24:24 + head]))
    out, added = {}, []
    for sig, form, flags, at, size in old.records(("KYWD", "COBJ")):
        fields = [(s, struct.pack("<I", move(u32(v))) if s in ("BNAM", "CNAM") and len(v) == 4 and sig == "COBJ" else v)
                  for s, v in esp.subs(old.data(flags, at, size))]
        assert old.key(form) not in hide, "already in this version"
        out.setdefault(sig, []).append((move(form), flags, fields))
    for k, (flags, fields, p) in sorted(hide.items()):
        fields = [(s, b"\0" * 4 if s == "CNAM" else v) for s, v in fields]
        assert {s for s, _ in fields} <= {"EDID", "DESC", "CNAM", "INTV"}, f"{k} has other links to renumber"
        assert not p.localized, f"{p.display} is localized"
        out["COBJ"].append((masters.index(k[0]) << 24 | k[1], flags & ~0x40000, fields))
        added.append(k)

    names = {n: os.path.basename(files[n]) for n in masters if n in files}
    count = sum(map(len, out.values())) + len(out)
    body = b""
    for s, v in top:
        if s == "HEDR":
            v = v[:4] + struct.pack("<I", count) + v[8:]
        if s in ("MAST", "DATA"):
            continue
        body += field(s, v)
    for m in [v for s, v in top if s == "MAST"] + [names[n].encode("cp1252") + b"\0" for n in masters[before:]]:
        body += field("MAST", m) + field("DATA", b"\0" * 8)
    data = raw[:4] + struct.pack("<I", len(body)) + raw[8:24] + body
    for sig, records in out.items():
        block = b""
        for form, flags, fields in records:
            d = b"".join(field(s, v) for s, v in fields)
            block += struct.pack("<4sIIIIHH", sig.encode(), len(d), flags, form, 0, 131, 0) + d
        data += struct.pack("<4sI4siII", b"GRUP", 24 + len(block), sig.encode(), 0, 0, 0) + block
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, NAME), "wb") as f:
        f.write(data)
    print(f"{NAME}: {len(old.masters)} -> {len(masters)} masters, {len(added)} recipes added, {len(data)} bytes")


if __name__ == "__main__":
    main()
