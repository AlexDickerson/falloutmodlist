"""Small Fallout 4 plugin reader: load order, records, subrecords, strings."""
import mmap
import os
import struct
import zlib

BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm",
        "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]


def lines(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return [l.rstrip("\r\n") for l in f if l.strip() and l[0] != "#"]


def subs(data):
    """Yield (signature, bytes), honouring XXXX for oversized fields."""
    pos, big, n = 0, None, len(data)
    while pos + 6 <= n:
        sig = bytes(data[pos:pos + 4])
        size = struct.unpack_from("<H", data, pos + 4)[0]
        pos += 6
        if sig == b"XXXX":
            big = struct.unpack_from("<I", data, pos)[0]
            pos += size
            continue
        if big is not None:
            size, big = big, None
        yield sig.decode("latin1"), bytes(data[pos:pos + size])
        pos += size


def read_ba2(path, want):
    out = {}
    with open(path, "rb") as f:
        _, _, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
        if kind != b"GNRL":
            return out
        f.seek(names_at)
        names = []
        for _ in range(count):
            size = struct.unpack("<H", f.read(2))[0]
            names.append(f.read(size).decode("latin1").replace("\\", "/").lower())
        for i, name in enumerate(names):
            if want(name):
                f.seek(24 + 36 * i)
                offset, packed, size = struct.unpack_from("<QII", f.read(36), 16)
                f.seek(offset)
                raw = f.read(packed or size)
                out[name] = zlib.decompress(raw) if packed else raw
    return out


def string_table(raw, has_length):
    count = struct.unpack_from("<I", raw, 0)[0]
    base, out = 8 + 8 * count, {}
    for i in range(count):
        key, at = struct.unpack_from("<II", raw, 8 + 8 * i)
        at += base + (4 if has_length else 0)
        out[key] = raw[at:raw.index(b"\0", at)].decode("utf-8", "replace")
    return out


class Plugin:
    def __init__(self, path, name):
        self.path, self.name = path, name.lower()
        self.display = name
        with open(path, "rb") as f:
            self.buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        size, self.flags = struct.unpack_from("<II", self.buf, 4)
        self.master_names = [v.rstrip(b"\0").decode("cp1252")
                             for s, v in subs(self.buf[24:24 + size]) if s == "MAST"]
        self.masters = [m.lower() for m in self.master_names]
        low = self.name
        self.esm = bool(self.flags & 1) or low.endswith((".esm", ".esl"))
        self.light = bool(self.flags & 0x200) or low.endswith(".esl")
        self.localized = bool(self.flags & 0x80)
        self.strings = None

    def key(self, raw):
        """Form ID in this file -> (owner plugin, object id), or None for 0."""
        if not raw:
            return None
        i = raw >> 24
        return (self.masters[i] if i < len(self.masters) else self.name, raw & 0xFFFFFF)

    def groups(self):
        pos = 24 + struct.unpack_from("<I", self.buf, 4)[0]
        while pos < len(self.buf):
            size = struct.unpack_from("<I", self.buf, pos + 4)[0]
            yield self.buf[pos + 8:pos + 12].decode("latin1"), pos, size
            pos += size

    def walk(self, pos, end):
        """Yield records and ('GRUP', label, type, 0, 0) markers in a range."""
        while pos < end:
            sig = self.buf[pos:pos + 4]
            if sig == b"GRUP":
                label, kind = struct.unpack_from("<Ii", self.buf, pos + 8)
                yield "GRUP", label, kind, pos, struct.unpack_from("<I", self.buf, pos + 4)[0]
                pos += 24
                continue
            size, flags, form = struct.unpack_from("<III", self.buf, pos + 4)
            yield sig.decode("latin1"), form, flags, pos + 24, size
            pos += 24 + size

    def records(self, wanted):
        for sig, pos, size in self.groups():
            if sig in wanted:
                for rec in self.walk(pos + 24, pos + size):
                    if rec[0] != "GRUP":
                        yield rec

    def data(self, flags, offset, size):
        raw = self.buf[offset:offset + size]
        return zlib.decompress(raw[4:]) if flags & 0x40000 and size > 4 else raw

    def text(self, raw):
        if not self.localized:
            return raw.rstrip(b"\0").decode("cp1252", "replace")
        key = struct.unpack("<I", raw[:4])[0]
        return (self.strings or {}).get(key, "") if key else ""


def load_order(mo2, data, profile, skip=(), pending=(), copy=None):
    """Active plugins in game order, each opened from the mod folder that wins.

    pending: plugin files not installed yet, read in place of the installed copies.
    copy: a folder with every mod plugin and plugins.txt, read instead of the MO2 folder.
    """
    if copy:
        prof, dirs = copy, [copy]
    else:
        prof = os.path.join(mo2, "profiles", profile)
        dirs = [os.path.join(mo2, "overwrite")]
        dirs += [os.path.join(mo2, "mods", l[1:])
                 for l in lines(os.path.join(prof, "modlist.txt")) if l[0] == "+"]
    dirs.append(data)
    where = {os.path.basename(p).lower(): p for p in pending}
    for d in dirs:
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.lower().endswith((".esp", ".esm", ".esl")):
                    where.setdefault(f.lower(), os.path.join(d, f))
    names = list(BASE)
    ccc = os.path.join(os.path.dirname(data.rstrip("/\\")), "Fallout4.ccc")
    if os.path.exists(ccc):
        names += [l.strip() for l in lines(ccc) if l.strip().lower() in where]
    seen = {n.lower() for n in names}
    names += [l[1:] for l in lines(os.path.join(prof, "plugins.txt"))
              if l[0] == "*" and l[1:].lower() not in seen]
    missing = [n for n in names if n.lower() not in where]
    plugins = [Plugin(where[n.lower()], os.path.basename(where[n.lower()]))
               for n in names if n.lower() in where and n.lower() not in skip]
    plugins.sort(key=lambda p: not p.esm)
    return plugins, missing


def load_strings(plugin, data):
    """English .strings (names) for a localized plugin."""
    stem = plugin.name.rsplit(".", 1)[0]
    want = f"strings/{stem}_en.strings"
    folder = os.path.dirname(plugin.path)
    for f in os.listdir(folder):
        low = f.lower()
        if low.endswith(".ba2") and low.startswith(stem) and (
                "interface" in low or "main" in low or "string" in low) or low == "fallout4 - interface.ba2":
            for raw in read_ba2(os.path.join(folder, f), lambda n: n == want).values():
                plugin.strings = string_table(raw, False)
                return True
    loose = os.path.join(folder, "Strings")
    if os.path.isdir(loose):
        for f in os.listdir(loose):
            if f.lower() == f"{stem}_en.strings":
                with open(os.path.join(loose, f), "rb") as h:
                    plugin.strings = string_table(h.read(), False)
                return True
    return False
