"""Which outfits can show up in this list, and where their meshes are. Writes survey.json."""
import json, os, struct, zlib
from pathlib import Path
from lib import WORK, DATA

LIVE = Path(os.environ["SLEEVES_PLUGINS"])          # a copy of the list's plugins, with plugins.txt
TOP = {b"ARMO", b"ARMA", b"LVLI", b"OTFT", b"CONT", b"NPC_", b"COBJ", b"FLST", b"CELL", b"WRLD"}
REFS = {b"LVLI": {b"LVLO"}, b"OTFT": {b"INAM"}, b"CONT": {b"CNTO"}, b"NPC_": {b"CNTO", b"DOFT", b"SOFT"}, b"REFR": {b"NAME"},
        b"COBJ": {b"CNAM"}, b"FLST": {b"LNAM"}}


def subs(d):
    i, big = 0, None
    while i + 6 <= len(d):
        t, n = d[i:i + 4], struct.unpack_from("<H", d, i + 4)[0]
        i += 6
        if big is not None:
            n, big = big, None
        if t == b"XXXX":
            big = struct.unpack_from("<I", d, i)[0]
            i += n
            continue
        yield t, d[i:i + n]
        i += n


def walk(path):
    """Yields the header of the file, then every record of the groups that matter."""
    with open(path, "rb", buffering=1 << 20) as f:
        h = f.read(24)
        yield b"TES4", 0, 0, f.read(struct.unpack_from("<I", h, 4)[0])
        while True:
            h = f.read(24)
            if len(h) < 24:
                return
            t, size, flags, fid = h[:4], *struct.unpack_from("<III", h, 4)
            if t == b"GRUP":
                if struct.unpack_from("<I", h, 12)[0] == 0 and h[8:12] not in TOP:
                    f.seek(size - 24, 1)
                continue
            if t not in REFS and t not in (b"ARMO", b"ARMA"):
                f.seek(size, 1)
                continue
            d = f.read(size)
            if flags & 0x40000:
                d = zlib.decompress(d[4:])
            yield t, fid, flags, d


def main():
    enabled = [l[1:].strip() for l in (LIVE / "plugins.txt").read_text(encoding="utf-8-sig").splitlines() if l.startswith("*")]
    base = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
    base += sorted(p.name for p in DATA.glob("cc*.es[lm]"))
    order = base + [p for p in enabled if p not in base]
    armo, arma, used, missing = {}, {}, {}, []
    for plugin in order:
        path = LIVE / plugin if (LIVE / plugin).exists() else DATA / plugin
        if not path.exists():
            missing.append(plugin)
            continue
        records = walk(path)
        masters = [v[:-1].decode("latin1") for k, v in subs(next(records)[3]) if k == b"MAST"]

        def key(fid, masters=masters, plugin=plugin):
            i = fid >> 24
            return f"{(masters[i] if i < len(masters) else plugin).lower()}|{fid & 0xFFFFFF:06x}"
        for t, fid, flags, d in records:
            if t in (b"ARMO", b"ARMA"):
                found = {"plugin": plugin, "flags": flags, "models": {}, "addons": [], "slots": 0, "edid": "", "race": None}
                for k, v in subs(d):
                    if k == b"EDID":
                        found["edid"] = v[:-1].decode("latin1")
                    elif k == b"BOD2":
                        found["slots"] = struct.unpack_from("<I", v)[0]
                    elif k in (b"MOD2", b"MOD3", b"MOD4", b"MOD5") and t == b"ARMA":
                        found["models"][k.decode()] = v[:-1].decode("latin1").lower()
                    elif k == b"MODL" and t == b"ARMO" and len(v) == 4:
                        found["addons"].append(key(struct.unpack("<I", v)[0]))
                    elif k == b"RNAM" and len(v) == 4:
                        found["race"] = key(struct.unpack("<I", v)[0])
                (armo if t == b"ARMO" else arma)[key(fid)] = found
            else:
                wanted = REFS[t]
                for k, v in subs(d):
                    if k in wanted and (len(v) >= 4):
                        ref = struct.unpack_from("<I", v, 4 if k == b"LVLO" else 0)[0]
                        kind = used.setdefault(key(ref), {})
                        kind[t.decode()] = kind.get(t.decode(), 0) + 1
        print(plugin, len(armo), len(arma), flush=True)
    json.dump({"armo": armo, "arma": arma, "used": used, "missing": missing, "order": order}, open(WORK / "survey.json", "w"))
    print("missing", missing)


main()
