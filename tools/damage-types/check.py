"""Compare IronManDamageTypes.esp with the records it was built from.

usage: python check.py <IronManDamageTypes.esp> <folder with the source plugins> [<folder> ...]

Prints every field that differs, with form IDs shown as plugin:id. Only the fields the build changes should appear.
"""
import difflib
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))


def subrecords(data):
    at, size = 0, None
    while at < len(data):
        sig, length = data[at:at + 4], struct.unpack_from("<H", data, at + 4)[0]
        at += 6
        if sig == b"XXXX":
            size = struct.unpack_from("<I", data, at)[0]
            at += length
            continue
        length, size = size or length, None
        yield sig, data[at:at + length]
        at += length


def load(path, wanted):
    """The masters, flags and wanted records of a plugin, by (plugin, id)."""
    data = open(path, "rb").read()
    size, flags = struct.unpack_from("<II", data, 4)
    header = list(subrecords(data[24:24 + size]))
    masters = [d.rstrip(b"\0").decode("cp1252").lower() for s, d in header if s == b"MAST"]
    files = masters + [os.path.basename(path).lower()]
    found, at = {}, 24 + size

    def walk(at, end):
        while at < end:
            sig, size, flags, form = struct.unpack_from("<4sIII", data, at)
            if sig == b"GRUP":
                if data[at + 8:at + 12] in wanted or struct.unpack_from("<I", data, at + 12)[0] != 0:
                    walk(at + 24, at + size)
                at += size
                continue
            body = data[at + 24:at + 24 + size]
            if flags & 0x40000:
                body = zlib.decompress(body[4:])
            key = (sig, files[min(form >> 24, len(masters))], form & 0xFFFFFF)
            found[key] = (flags & ~0x40000, list(subrecords(body)))
            at += 24 + size

    walk(at, len(data))
    return files, flags, found


def form(files, word):
    index = word >> 24
    return f"{files[index] if index < len(files) else '?'}:{word & 0xFFFFFF:06X}"


def same(old_files, old, new_files, new):
    """Equal apart from form IDs, whose first byte depends on a plugin's own master order."""
    if len(old) != len(new):
        return False
    for i, (a, b) in enumerate(zip(old, new)):
        if a == b:
            continue
        if i < 3 or a >= len(old_files) or b >= len(new_files) or old_files[a] != new_files[b]:
            return False
        if old[i - 3:i] != new[i - 3:i]:
            return False
    return True


def words(files, data):
    values = struct.unpack(f"<{len(data) // 4}I", data[:len(data) // 4 * 4])
    return " ".join(form(files, v) if v > 0xFFF else str(v) for v in values)


def main():
    output, folders = sys.argv[1], sys.argv[2:]
    with open(os.path.join(HERE, "targets.tsv"), encoding="cp1252") as f:
        rows = [line.rstrip("\r\n").split("\t") for line in f][1:]
    wanted = {row[1].encode() for row in rows}
    files, flags, built = load(output, wanted)
    print(f"{len(built)} records, {len(rows)} targets, light {bool(flags & 0x200)}, masters {', '.join(files[:-1])}")
    sources = {}
    for action, sig, plugin, id_, editor_id, source, _, name in rows:
        if source not in sources:
            path = next(p for p in (os.path.join(f, source) for f in folders) if os.path.exists(p))
            sources[source] = load(path, wanted)
        old_files, old_plugin_flags, found = sources[source]
        key = (sig.encode(), plugin.lower(), int(id_, 16))
        print(f"\n{action} {sig} {plugin}:{id_} {editor_id} (from {source})")
        if key not in built:
            print("  MISSING")
            continue
        (old_flags, old), (new_flags, new) = found[key], built[key]
        if old_flags != new_flags:
            print(f"  record flags {old_flags:X} -> {new_flags:X}")
        localized = old_plugin_flags & 0x80
        texts = (b"FULL", b"DESC", b"DNAM") if sig == "MGEF" else (b"FULL", b"DESC")
        named = False
        match = difflib.SequenceMatcher(None, [s for s, _ in old], [s for s, _ in new], False)
        for kind, a, b, c, d in match.get_opcodes():
            if kind != "equal":
                print("  -", *[(s.decode(), words(old_files, x)) for s, x in old[a:b]])
                print("  +", *[(s.decode(), words(files, x)) for s, x in new[c:d]])
                continue
            for (field, x), (_, y) in zip(old[a:b], new[c:d]):
                if field == b"FULL" and not named:  # later ones name a weapon's part templates
                    named = True
                    text = y.rstrip(b"\0").decode("cp1252")
                    if text != name:
                        print(f"  WRONG NAME {text!r}, expected {name!r}")
                elif localized and field in texts:
                    if x != b"\0\0\0\0" or y.strip(b"\0"):
                        print(f"  text {field.decode()}: {x.hex()} -> {y!r}")
                elif not same(old_files, x, files, y):
                    print(f"  {field.decode()}: {words(old_files, x)}\n     -> {words(files, y)}")


if __name__ == "__main__":
    main()
