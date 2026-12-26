"""Dump the numbers of every item type from a copy of the active plugins, for comparing them.

    python -B survey.py --snapshot <_live-plugins> --data <game Data> --out items.json.gz

Read-only. Keeps the last loaded version of each record and only the fields listed in WANT, as hex.
Form IDs inside the fields are relative to the plugin in "p"; its masters are in "plugins".
Reads plugins only, never the mods folder. Takes esp.py from tools/missing-assets.
"""
import argparse, collections, gzip, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp

COMMON = {"EDID", "FULL", "KWDA"}
WANT = {
    "WEAP": {"DNAM", "WAMD", "WZMD", "EITM", "INRD", "CRDT", "DAMA", "BAMT", "CNAM", "ETYP"},
    "AMDL": {"DNAM"},
    "ZOOM": {"GNAM"},
    "ARMO": {"DATA", "FNAM", "BOD2", "EITM", "RNAM", "DAMA", "TNAM"},
    "ALCH": {"DATA", "ENIT", "EFID", "EFIT", "ETIP"},
    "AMMO": {"DATA", "DNAM", "ONAM"},
    "EXPL": {"DATA", "EITM"},
    "PROJ": {"DATA", "DNAM"},
    "MISC": {"DATA"},
    "BOOK": {"DATA"},
    "KEYM": {"DATA"},
    "ENCH": {"ENIT", "EFID", "EFIT"},
    "SPEL": {"SPIT", "EFID", "EFIT"},
    "MGEF": {"DATA"},
    "HAZD": {"DNAM"},
    "LVLI": {"LVLF", "LVLD", "LVLM", "LVLG", "LVLO"},
    "OMOD": {"DATA"},
    "CONT": {"CNTO", "DATA"},
    "FACT": {"VENC", "VENV", "VEND"},
    "COBJ": {"FVPA", "CNAM", "BNAM", "INTV"},
}


def main():
    ap = argparse.ArgumentParser()
    for name in ("snapshot", "data", "out"):
        ap.add_argument("--" + name, required=True)
    a = ap.parse_args()
    names = esp.BASE + [l[1:] for l in esp.lines(os.path.join(a.snapshot, "plugins.txt"))
                        if l[0] == "*" and l[1:] not in esp.BASE]
    plugins, missing = [], []
    for n in names:
        path = next((p for p in (os.path.join(a.snapshot, n), os.path.join(a.data, n)) if os.path.exists(p)), None)
        if path:
            plugins.append(esp.Plugin(path, n))
        else:
            missing.append(n)
    plugins.sort(key=lambda p: not p.esm)
    won = {}
    for i, p in enumerate(plugins):
        for sig, form, flags, at, size in p.records(WANT):
            if sig in WANT:
                key = p.key(form)
                won[key] = (sig, i, flags, at, size, won.get(key, (0, 0, 0, 0, 0, i))[5])
    for p in plugins:
        if p.localized:
            esp.load_strings(p, a.data)
    records = {}
    for (owner, form), (sig, i, flags, at, size, first) in won.items():
        p, fields = plugins[i], []
        for s, d in esp.subs(p.data(flags, at, size)):
            if s in COMMON or s in WANT[sig]:
                fields.append([s, p.text(d) if s == "FULL" else d.rstrip(b"\0").decode("cp1252", "replace")
                               if s == "EDID" else d.hex()])
        records["%s:%06X" % (owner, form)] = dict(t=sig, p=i, flags=flags, f=fields)
    with gzip.open(a.out, "wt", encoding="utf-8") as f:
        json.dump(dict(plugins=[[p.display, p.masters] for p in plugins], missing=missing, records=records),
                  f, separators=(",", ":"))
    print(len(plugins), "plugins, missing:", missing)
    print(collections.Counter(r["t"] for r in records.values()), os.path.getsize(a.out), "bytes")


if __name__ == "__main__":
    main()
