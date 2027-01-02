"""Merge visual mods' records into IronManVisuals.esp.

    python merge.py <plugin snapshot> <profile> <survey.json> <ids.json> <out> <visuals.txt> <load before this plugin>

<visuals.txt> may name IronManVisuals.esp itself: then the other plugins are added to it and its numbers stay.

Takes every new record, and every changed record whose version here is the one the game uses. Nothing is left out for its
type, except that world and cell edits stop the build: those mods come later. Writes the plugin, ids.tsv and report.json.
ids.json keeps the numbers the same from one build to the next; never edit or delete it.
"""
import collections, json, os, struct, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "gun-merge"), str(Path(__file__).resolve().parent)]
import links
from db import DB, BASE
from esp import fields, pack_fields

NAME = "IronManVisuals.esp"
FIRST_BLOCK = 0x400                # numbers from 400000, clear of IronManGuns.esp, so that the plugins can be combined later
WORLD = {"CELL", "WRLD", "REFR", "ACHR", "LAND", "NAVM", "NAVI", "PGRE", "PHZD"}
# Links of the types that the gun merge never met.
links._whole.update({"HDPT": set("HNAM TNAM CNAM RNAM".split()), "LTEX": set("TNAM MNAM GNAM".split()), "SCOL": {"ONAM"}})
links._whole.update({"ASPC": {"RDAT"}, "REGN": {"RDMO", "WNAM"}, "SOUN": {"SDSC"}, "WTHR": set("GNAM MNAM NNAM IMSP WGDR".split())})
links.FIXED.update({"CLMT WLST": ((0, 8), 12), "REGN RDSA": ((0,), 12), "REGN RDWT": ((0, 8), 12), "RFCT DATA": ((0, 4), 0),
                    "WTHR SNAM": ((0,), 0), "WTHR UNAM": ((0, 8, 16), 0)})
# Types whose links links.py knows. Another type is only taken when none of its master numbers change.
KNOWN = set("""HDPT LTEX GRAS TXST MSWP ALCH IPCT IPDS ARMO ARMA QUST OMOD ACTI AACT GMST SCOL ADDN
ASPC REGN SOUN WTHR CLMT RFCT SPEL MGEF NPC_ LVLN NOTE TERM FLST SNDR SNCT COBJ KYWD GLOB STAT SPGD PACK PERK LCTN MESG ARTO ENCH IMGS
GDRY LGTM""".split())
ORDER = """GMST KYWD AACT TXST GLOB HDPT ACTI ARMO LTEX MISC STAT SCOL GRAS WEAP ALCH PROJ HAZD ARMA LIGH IMGS LGTM IPCT IPDS WTHR REGN
QUST IDLE RACE SNDR EFSH EXPL SPGD GDRY RFCT OMOD MSWP ADDN
MGEF SPEL ENCH NPC_ LVLN NOTE TERM PACK FLST PERK LCTN MESG ARTO SNCT COBJ SOUN ASPC CLMT""".split()


def chosen(db, sources):
    """{key: (plugin, record)} to take, and the changed records another plugin overrules."""
    keep, lost = {}, collections.Counter()
    for key, versions in db.ver.items():
        mine = [v for v in versions if v[0] in sources]
        if not mine:
            continue
        winner = db.win(key)
        if winner is None or winner[0] in sources or key[0] in sources:
            keep[key] = winner if winner and winner[0] in sources else mine[-1]
        else:
            lost[f"{mine[-1][0]} {mine[-1][1].sig.decode()} to {winner[0]}"] += 1
    return keep, lost


def main():
    snap, prof, survey, idfile, out, listing, before = sys.argv[1:]
    db = DB(snap, prof, survey)
    sources = {l.strip().lower() for l in open(listing, encoding="utf-8") if l.strip()}
    assert sources <= set(db.order), sources - set(db.order)
    before = before.lower()
    for n in db.order:                                    # a plugin that stays may not need one that goes
        need = {m.lower() for m in db.p[n].masters} & sources
        if need and n not in sources:
            print("relink afterwards:", n, sorted(need))
    assert not [n for n in sources if db.p[n].flags & 0x80], "a plugin with its text in separate files"
    keep, lost = chosen(db, sources)
    for key, (n, r) in keep.items():
        assert r.sig.decode() not in WORLD, (n, r.sig, key)
        for other, _ in db.ver[key]:
            if key[0] in sources and db.pos[other] >= db.pos[before]:
                continue                                  # a later change to a record of ours stays a change
                                                          # what we beat now has to load before us, and we before what beats us
            assert other in sources or other in db.dev or db.pos[other] < db.pos[before], (key, other)

    ids = json.load(open(idfile)) if os.path.exists(idfile) else {}
    def number(k):
        if k[0] == NAME.lower():
            return k[1]
        block = f"{k[0]}|{k[1] >> 12:X}"
        if block not in ids:
            ids[block] = max(ids.values(), default=FIRST_BLOCK - 1) + 1
        return ids[block] << 12 | k[1] & 0xFFF

    raw = {}
    need = {"fallout4.esm"}
    for key, (n, r) in keep.items():
        p, sig = db.p[n], r.sig.decode()
        raw[key] = [(f, v, db.field(p, sig, f.decode("latin1"), v)) for f, v in r.fields()]
        need |= {q[0] for _, _, L in raw[key] for _, q in L if q[0] not in sources}
        need |= {key[0]} - sources
        if sig not in KNOWN:
            need |= {m.lower() for m in p.masters if m.lower() in BASE}
    base = ["fallout4.esm", "dlcrobot.esm", "dlcworkshop01.esm", "dlccoast.esm", "dlcworkshop02.esm", "dlcworkshop03.esm", "dlcnukaworld.esm"]
    low = [b for b in base if b in need] + sorted(need - set(base), key=lambda n: db.pos[n])
    spelled = {m.lower(): m for p in db.p.values() for m in p.masters}
    masters = [spelled[m] for m in low]
    index = {m: i for i, m in enumerate(low)}
    me = len(masters)

    def fid(k):
        return me << 24 | number(k) if k[0] in sources else index[k[0]] << 24 | k[1]

    groups, problems = collections.defaultdict(list), []
    for key in sorted(keep):
        n, r = keep[key]
        p, sig = db.p[n], r.sig.decode()
        if sig not in KNOWN:
            same = [low.index(m.lower()) if m.lower() in low else None for m in p.masters] == list(range(len(p.masters)))
            if key[0] in sources or not same:
                problems.append((n, sig, [m for m in p.masters]))
        new = []
        for f, v, L in raw[key]:
            b = bytearray(v)
            for o, q in L:
                if q[0] in sources and q not in keep:
                    problems.append((n, sig, r.edid, f, "link to nothing", q))
                    continue
                struct.pack_into("<I", b, o, fid(q))
            new.append((f, bytes(b)))
        data = pack_fields(new)
        groups[sig].append((fid(key), struct.pack("<4sIIIQ", r.sig, len(data), r.flags & ~0x40000, fid(key), r.vc) + data))
    assert not problems, problems[:20]
    assert set(groups) <= set(ORDER), set(groups) - set(ORDER)
    body, count = b"", 0
    for sig in ORDER:
        if sig in groups:
            g = b"".join(d for _, d in sorted(groups[sig]))
            body += struct.pack("<4sI4sIII", b"GRUP", len(g) + 24, sig.encode(), 0, 0, 0) + g
            count += len(groups[sig]) + 1
    top = max(number(k) for k in keep if k[0] in sources) + 1
    head = [(b"HEDR", struct.pack("<fII", 1.0, count, top)), (b"CNAM", b"Iron Man\0")]
    for m in masters:
        head += [(b"MAST", m.encode("cp1252") + b"\0"), (b"DATA", bytes(8))]
    h = pack_fields(head)
    os.makedirs(out, exist_ok=True)
    Path(out, NAME).write_bytes(struct.pack("<4sIIIIHH", b"TES4", len(h), 0, 0, 0, 131, 0) + h + body)
    json.dump(ids, open(idfile, "w", newline="\n"), indent=0, sort_keys=True)
    with open(Path(out, "ids.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("plugin\told\tnew\ttype\teditor ID\n")
        for k in sorted(keep):
            if k[0] in sources:
                f.write(f"{db.p[k[0]].name}\t{k[1]:06X}\t{number(k):06X}\t{keep[k][1].sig.decode()}\t{keep[k][1].edid}\n")
    report = dict(guns=sorted(sources - {NAME.lower()}), empty=[], masters=masters, records=len(keep), before=before, lost=lost,
                  types=collections.Counter(f"{'new' if k[0] in sources else 'changed'} {r.sig.decode()}" for k, (n, r) in keep.items()))
    json.dump(report, open(Path(out, "report.json"), "w"), indent=1)
    print(len(keep), "records, masters", masters)
    print(dict(report["types"]))
    print("another plugin wins, left out:", dict(lost))
    print("links that were broken before:", len([b for b in db.broken if b[0].lower() in sources]))


if __name__ == "__main__":
    main()
