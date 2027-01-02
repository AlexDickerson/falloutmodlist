"""Point a plugin that stays at the merged plugin, where it changed or used records of the plugins that went in.

    python relink.py <build folder> <plugin> <out folder>
    python relink.py <build folder> <plugin> <out folder> --back <plugin name> [<plugin name> ...]

Uses ids.tsv of the build. The first merged master becomes IronManVisuals.esp, the others leave the list, and every form number
follows. --back does the reverse: the named plugins become masters again, in place of IronManVisuals.esp. Stops when a field holds something that looks like a number to change but that links.py doesn't list.
"""
import collections, struct, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "gun-merge"), str(Path(__file__).resolve().parent)]
import links
import merge                                # adds the links of the visual types
from esp import Plugin, fields, pack_fields

args = sys.argv[1:]
back = args[args.index("--back") + 1:] if "--back" in args else []
build, path, out = map(Path, args[:3])
ME = merge.NAME.lower()
ids = {}                                 # record -> the same record under its new plugin and number
for line in (build / "ids.tsv").read_text(encoding="utf-8").splitlines()[1:]:
    a, old, new = line.split("\t")[:3]
    if a.lower() == ME:
        continue
    one, two = (a.lower(), int(old, 16)), (ME, int(new, 16))
    if back:
        ids[two] = one
    else:
        ids[one] = two
gone = {a for a, _ in ids}
p = Plugin(str(path))
low = [m.lower() for m in p.masters]
assert gone & set(low), f"{path.name} has nothing to change"
masters = [m for m in p.masters if m.lower() not in gone]
at = next(i for i, m in enumerate(low) if m in gone)
masters[at:at] = [m for m in (back or [merge.NAME]) if m.lower() not in [x.lower() for x in masters]]
index = {m.lower(): i for i, m in enumerate(masters)}


def fid(x):
    """The new form number of an old one."""
    at = x >> 24
    if at >= len(low):
        return len(masters) << 24 | x & 0xFFFFFF
    owner, number = ids[low[at], x & 0xFFFFFF] if low[at] in gone else (low[at], x & 0xFFFFFF)
    return index[owner] << 24 | number


moved = {i for i in range(len(low) + 1) if i == len(low) and len(masters) != len(low) or i < len(low) and (low[i] in gone or index[low[i]] != i)}
own = {r.fid for r in p.recs}
for i in moved - {len(low)}:                 # the records of every plugin whose number changes, to recognise a link by
    if low[i] not in gone:
        q = Plugin(str(next(f for f in path.parent.iterdir() if f.name.lower() == low[i])))
        own |= {i << 24 | r.fid & 0xFFFFFF for r in q.recs if r.fid >> 24 == len(q.masters)}
count, odd = collections.Counter(), collections.Counter()


NUMBERS = {("WTHR", "DATA")}             # packed single bytes, never a link: a chance match here says nothing


def record(head, raw):
    sig, size, flags, form, rest = struct.unpack("<4sIIIQ", head)
    import zlib
    data = zlib.decompress(raw[4:]) if flags & 0x40000 and raw else raw
    new, hit = [], False
    for f, v in fields(data):
        b, name = bytearray(v), f.decode("latin1")
        known = set(links.offsets(sig.decode(), name, v))
        for o in known:
            x = struct.unpack_from("<I", v, o)[0]
            if x in (0, 0xFFFFFFFF) or x >> 24 not in moved:
                continue
            if name in links.MAYBE and not (x in own or x >> 24 < len(low) and (low[x >> 24], x & 0xFFFFFF) in ids):
                odd[sig.decode(), name, "number or link", f"{x:08X}"] += 1
                continue
            struct.pack_into("<I", b, o, fid(x))
            count["links"] += fid(x) != x
            hit = True
        for o in range(len(v) - 3):
            x = struct.unpack_from("<I", v, o)[0]
            if x >> 24 in moved and o not in known and (x in own or x >> 24 < len(low) and (low[x >> 24], x & 0xFFFFFF) in ids) and (sig.decode(), name) not in NUMBERS:
                odd[sig.decode(), name, "aligned" if o % 4 == 0 else "odd place", f"{x:08X}"] += 1
        new.append((f, bytes(b)))
    if fid(form) != form:
        count["records"] += 1
    if not hit:                              # nothing inside changed: keep the bytes, packed or not
        return struct.pack("<4sIIIQ", sig, size, flags, fid(form), rest) + raw
    data = pack_fields(new)
    return struct.pack("<4sIIIQ", sig, len(data), flags & ~0x40000, fid(form), rest) + data


def walk(b, i, end):
    o = bytearray()
    while i < end:
        sig, size, label, kind, rest = struct.unpack_from("<4sIIIQ", b, i)
        if sig == b"GRUP":
            inner = walk(b, i + 24, i + size)
            if kind in (1, 6, 7, 8, 9, 10):        # the label of a group of children is its parent's number
                label = fid(label)
            o += struct.pack("<4sIIIQ", sig, len(inner) + 24, label, kind, rest) + inner
            i += size
        else:
            o += record(b[i:i + 24], b[i + 24:i + 24 + size])
            i += 24 + size
    return bytes(o)


b = path.read_bytes()
size = struct.unpack_from("<I", b, 4)[0]
body = walk(b, 24 + size, len(b))
head, first = [], True
for f, v in fields(b[24:24 + size]):
    assert f != b"ONAM", "a list of overridden references: not handled"
    if f == b"MAST":
        if first:
            for m in masters:
                head += [(b"MAST", m.encode("cp1252") + b"\0"), (b"DATA", bytes(8))]
        first = False
    elif f != b"DATA":
        head.append((f, v))
h = pack_fields(head)
out.mkdir(parents=True, exist_ok=True)
(out / path.name).write_bytes(b[:4] + struct.pack("<I", len(h)) + b[8:24] + h + body)

# --- read it back: the same records and fields, and every link to the same record as before
q = Plugin(str(out / path.name))
same = lambda plugin, x: (lambda k: ids.get(k, k) if plugin is p else k)(plugin.owner(x))
assert q.masters == masters and len(p.recs) == len(q.recs)
for r, s in zip(p.recs, q.recs):
    assert (r.sig, r.vc, r.flags & ~0x40000, same(p, r.fid)) == (s.sig, s.vc, s.flags & ~0x40000, same(q, s.fid)), (r.sig, hex(r.fid))
    a, c = r.fields(), s.fields()
    assert [(f, len(v)) for f, v in a] == [(f, len(v)) for f, v in c], hex(r.fid)
    for (f, v), (_, w) in zip(a, c):
        L = [o for o in links.offsets(r.sig.decode(), f.decode("latin1"), v)]
        x, y = bytearray(v), bytearray(w)
        for o in L:
            m, n = struct.unpack_from("<I", v, o)[0], struct.unpack_from("<I", w, o)[0]
            assert m == n or same(p, m) == same(q, n), (r.sig, hex(r.fid), f, o)
            x[o:o + 4] = y[o:o + 4] = bytes(4)
        assert x == y, (r.sig, hex(r.fid), f)
print(path.name, dict(count), "masters", len(low), "->", len(masters))
for k, n in odd.items():
    if k[2] != "odd place":
        print("  look at:", *k, n)
print("  chance hits at odd places:", sum(n for k, n in odd.items() if k[2] == "odd place"))
