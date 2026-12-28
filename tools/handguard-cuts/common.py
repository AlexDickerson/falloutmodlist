"""Where things are: the MO2 instance, the profile, and the files and records that win in it.

Set FO4_MO2, FO4_PROFILE and FO4_DATA to point somewhere else."""
import mmap
import os
import struct
import zlib

MO2 = os.environ.get("FO4_MO2", r"E:\Games\Mods\Fallout 4\Fallout Iron Man")
PROFILE = os.environ.get("FO4_PROFILE", "Simple Ammo Switch")
DATA = os.environ.get("FO4_DATA", r"E:\Games\GOG Galaxy\Games\Fallout 4 GOTY\Data")
OWN_MOD = "Iron Man - Handguards"          # never read back our own output
OWN_PLUGIN = "IronManHandguards.esp"
BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm",
        "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]


def lines(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return [l.rstrip("\r\n") for l in f if l.strip() and l[0] != "#"]


def folders():
    """mod folders, the winner first"""
    prof = os.path.join(MO2, "profiles", PROFILE, "modlist.txt")
    out = [os.path.join(MO2, "overwrite")]
    out += [os.path.join(MO2, "mods", l[1:]) for l in lines(prof) if l[0] == "+" and l[1:] != OWN_MOD]
    return out + [DATA]


def loose(path):
    """the loose file that wins for a data path such as meshes/a/b.nif, and the mod it comes from"""
    for d in folders():
        p = os.path.join(d, *path.split("/"))
        if os.path.exists(p):
            return p, os.path.basename(d)
    raise SystemExit(f"no loose file {path} in the profile")


def subs(data):
    """(signature, bytes) of a record's subrecords"""
    pos, big = 0, None
    while pos + 6 <= len(data):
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


class Plugin:
    def __init__(self, path, name):
        self.path, self.name, self.display = path, name.lower(), name
        with open(path, "rb") as f:
            self.buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        size, self.flags = struct.unpack_from("<II", self.buf, 4)
        self.master_names = [v.rstrip(b"\0").decode("cp1252") for s, v in subs(self.buf[24:24 + size]) if s == "MAST"]
        self.masters = [m.lower() for m in self.master_names]
        self.esm = bool(self.flags & 1) or self.name.endswith((".esm", ".esl"))

    def key(self, raw):
        """form id in this file -> (owner plugin, object id), None for 0"""
        if not raw:
            return None
        i = raw >> 24
        return (self.masters[i] if i < len(self.masters) else self.name, raw & 0xFFFFFF)

    def labels(self):
        """the top groups' signatures"""
        pos = 24 + struct.unpack_from("<I", self.buf, 4)[0]
        while pos < len(self.buf):
            yield self.buf[pos + 8:pos + 12].decode("latin1")
            pos += struct.unpack_from("<I", self.buf, pos + 4)[0]

    def records(self, wanted):
        """(signature, form id, flags, data) of the records in the wanted top groups"""
        pos = 24 + struct.unpack_from("<I", self.buf, 4)[0]
        while pos < len(self.buf):
            size = struct.unpack_from("<I", self.buf, pos + 4)[0]
            if self.buf[pos + 8:pos + 12].decode("latin1") in wanted:
                at, end = pos + 24, pos + size
                while at < end:
                    if self.buf[at:at + 4] == b"GRUP":
                        at += 24
                        continue
                    sig = self.buf[at:at + 4].decode("latin1")
                    n, flags, form = struct.unpack_from("<III", self.buf, at + 4)
                    raw = self.buf[at + 24:at + 24 + n]
                    yield sig, form, flags, (zlib.decompress(raw[4:]) if flags & 0x40000 and n > 4 else raw)
                    at += 24 + n
            pos += size


class Order:
    """the profile's active plugins in game order, and every record of the wanted kinds with its override chain"""

    def __init__(self, kinds=("OMOD", "WEAP", "MISC", "COBJ")):
        where = {}
        for d in folders():
            if os.path.isdir(d):
                for f in os.listdir(d):
                    if f.lower().endswith((".esp", ".esm", ".esl")):
                        where.setdefault(f.lower(), os.path.join(d, f))
        names = list(BASE)
        ccc = os.path.join(os.path.dirname(DATA), "Fallout4.ccc")
        if os.path.exists(ccc):
            names += [l.strip() for l in lines(ccc) if l.strip().lower() in where]
        seen = {n.lower() for n in names}
        names += [l[1:] for l in lines(os.path.join(MO2, "profiles", PROFILE, "plugins.txt"))
                  if l[0] == "*" and l[1:].lower() not in seen]
        plugins = [Plugin(where[n.lower()], n) for n in names
                   if n.lower() in where and n.lower() != OWN_PLUGIN.lower()]
        plugins.sort(key=lambda p: not p.esm)
        self.by_name = {p.name: p for p in plugins}
        self.rank = {p.name: i for i, p in enumerate(plugins)}
        self.chain = {}
        for p in plugins:
            for sig, form, flags, data in p.records(set(kinds)):
                self.chain.setdefault(p.key(form), []).append((p, sig, form, flags, data))

    def get(self, key, plugin=None):
        """(plugin, flags, subrecords) of the winning record, or of one plugin's copy"""
        for p, sig, form, flags, data in reversed(self.chain[key]):
            if plugin is None or p.name == plugin.lower():
                return p, flags, list(subs(data))
        raise KeyError((key, plugin))
