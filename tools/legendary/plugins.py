"""Shared by build.py and check.py: the load order from a snapshot, and records copied into a new plugin's numbering."""
import os, struct, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp

u32 = lambda b, o=0: struct.unpack_from("<I", b, o)[0]
p32 = lambda v: struct.pack("<I", v)
MOD_PROPERTY = 24
# weapon and armor property numbers used here (xEdit's wbWeaponPropertyEnum and wbArmorPropertyEnum)
WEAPON = {n: i for i, n in enumerate(
    "Speed Reach MinRange MaxRange AttackDelaySec Unknown5 OutOfRangeDamageMult SecondaryDamage CriticalChargeBonus HitBehaviour Rank "
    "Unknown11 AmmoCapacity Unknown13 Unknown14 Type IsPlayerOnly NPCsUseAmmo HasChargingReload IsMinorCrime IsFixedRange HasEffectOnDeath "
    "HasAlternateRumble IsNonHostile IgnoreResist IsAutomatic CantDrop IsNonPlayable AttackDamage Value Weight Keywords AimModel "
    "AimModelMinConeDegrees AimModelMaxConeDegrees AimModelConeIncreasePerShot AimModelConeDecreasePerSec AimModelConeDecreaseDelayMs "
    "AimModelConeSneakMultiplier AimModelRecoilDiminishSpringForce AimModelRecoilDiminishSightsMult AimModelRecoilMaxDegPerShot "
    "AimModelRecoilMinDegPerShot AimModelRecoilHipMult AimModelRecoilShotsForRunaway AimModelRecoilArcDeg AimModelRecoilArcRotateDeg "
    "AimModelConeIronSightsMultiplier HasScope ZoomDataFOVMult FireSeconds NumProjectiles AttackSound AttackSound2D AttackLoop AttackFailSound "
    "IdleSound EquipSound UnEquipSound SoundLevel ImpactDataSet Ammo CritEffect BashImpactDataSet BlockMaterial Enchantments "
    "AimModelBaseStability ZoomData ZoomDataOverlay ZoomDataImageSpace ZoomDataCameraOffsetX ZoomDataCameraOffsetY ZoomDataCameraOffsetZ "
    "EquipSlot SoundLevelMult NPCAmmoList ReloadSpeed DamageTypeValues AccuracyBonus AttackActionPointCost OverrideProjectile HasBoltAction "
    "StaggerValue SightedTransitionSeconds FullPowerSeconds HoldInputToPower HasRepeatableSingleFire MinPowerPerShot ColorRemappingIndex "
    "MaterialSwaps CriticalDamageMult FastEquipSound DisableShells HasChargingAttack ActorValues".split())}
ARMOR = {n: i for i, n in enumerate("Enchantments BashImpactDataSet BlockMaterial Keywords Weight Value Rating AddonIndex BodyPart "
                                    "DamageTypeValue ActorValues Health ColorRemappingIndex MaterialSwaps".split())}
MASTER = "fallout4.esm"
FEATURED = (MASTER, 0x1B3FAC)


class Load:
    """Active plugins of a snapshot. extra: plugins that aren't in it yet or newer builds of
    ones that are: "path", or "path=Plugin.esp" to place a new one right after Plugin.esp."""

    def __init__(self, snapshot, data, extra=()):
        listed = [l[1:] for l in esp.lines(os.path.join(snapshot, "plugins.txt")) if l[0] == "*"]
        new = {}
        for e in extra:
            path, _, after = e.partition("=")
            name, low = os.path.basename(path), [l.lower() for l in listed]
            new[name.lower()] = path
            if name.lower() not in low:
                if after.lower() not in low:
                    raise SystemExit("where does %s go? Use --with \"path=Plugin.esp\"" % name)
                listed.insert(low.index(after.lower()) + 1, name)
        self.plugins, self.missing = [], []
        known = {n.lower() for n in esp.BASE}
        for n in esp.BASE + [l for l in listed if l.lower() not in known]:
            path = new.get(n.lower()) or next((p for p in (os.path.join(snapshot, n), os.path.join(data, n)) if os.path.exists(p)), None)
            self.plugins.append(esp.Plugin(path, n)) if path else self.missing.append(n)
        self.plugins.sort(key=lambda p: not p.esm)
        self.rank = {p.name: i for i, p in enumerate(self.plugins)}
        self.data = data
        self.long = {}

    def winners(self, kinds):
        """{(plugin, id): (kind, plugin, flags, header, fields)} as a lazy reader of the last version of each record"""
        won = {}
        for p in self.plugins:
            for sig, form, flags, at, size in p.records(kinds):
                won[p.key(form)] = Record(sig, p, p.key(form), flags, at, size)
        return won

    def text(self, p, raw, kind):
        """What a FULL or DESC says, also when the plugin keeps its texts in string tables"""
        if not p.localized:
            return raw.rstrip(b"\0").decode("cp1252")
        n = u32(raw) if len(raw) == 4 else 0
        if not n:
            return ""
        if kind == "DESC":
            if p.name not in self.long:
                self.long[p.name] = self.tables(p, ".dlstrings", True)
            return self.long[p.name][n]
        if p.strings is None:
            p.strings = self.tables(p, ".strings", False)
        return p.strings[n]

    def tables(self, p, ending, sized):
        stem, folder = p.name.rsplit(".", 1)[0], os.path.dirname(p.path)
        want = "strings/%s_en%s" % (stem, ending)
        for place in dict.fromkeys((folder, self.data)):
            loose = os.path.join(place, "Strings", "%s_en%s" % (stem, ending))
            if os.path.exists(loose):
                return esp.string_table(open(loose, "rb").read(), sized)
            for f in sorted(os.listdir(place)):
                low = f.lower()
                if low.endswith(".ba2") and (low == "fallout4 - interface.ba2" or low.startswith(stem) and "texture" not in low):
                    for raw in esp.read_ba2(os.path.join(place, f), lambda n: n == want).values():
                        return esp.string_table(raw, sized)
        raise LookupError("no English texts found for " + p.name)


class Record:
    def __init__(self, sig, plugin, key, flags, at, size):
        self.sig, self.plugin, self.key, self.flags, self.at, self.size = sig, plugin, key, flags, at, size
        self._fields = None

    @property
    def fields(self):
        if self._fields is None:
            self._fields = list(esp.subs(self.plugin.data(self.flags, self.at, self.size)))
        return self._fields

    @property
    def header(self):
        return bytes(self.plugin.buf[self.at - 24:self.at])

    def get(self, name):
        return next((d for s, d in self.fields if s == name), None)

    @property
    def edid(self):
        return (self.get("EDID") or b"").rstrip(b"\0").decode("cp1252", "replace")

    def ref(self, raw):
        return self.plugin.key(u32(raw) if isinstance(raw, bytes) else raw)

    def refs(self, name):
        d = self.get(name) or b""
        return [self.ref(d[i:i + 4]) for i in range(0, len(d) // 4 * 4, 4)]


class Mod:
    """A weapon or armor part's DATA, split up. props: raw 24 bytes each."""

    def __init__(self, r):
        d = r.get("DATA")
        inc, n = struct.unpack_from("<II", d)
        self.form, self.point = d[10:14].decode("latin1"), r.ref(d[16:20])
        slots = u32(d, 20)
        i = 24 + 4 * slots
        i += 4 + 8 * u32(d, i)
        self.head_end, self.slots, self.count = i, slots, inc
        self.props = [d[i + 7 * inc + MOD_PROPERTY * j:][:MOD_PROPERTY] for j in range(n)]
        assert i + 7 * inc + MOD_PROPERTY * n == len(d), r.edid


def prop(r, x):
    """(property number, how: 0 set, 1 multiply, 2 add, record or None, first value as float)"""
    return struct.unpack_from("<H", x, 8)[0], x[4], r.ref(x[12:16]) if x[0] in (4, 6) else None, struct.unpack_from("<f", x, 12)[0]


# ---- copying into another plugin's numbering -------------------------------------------------------------------------
ONE = {"NPC_": "INAM VTCK TPLT LTPT LTPC RNAM SPLO WNAM ANAM ATKR SPOR OCOR GWOR ECOR FCPL RCLR PKID CNAM PNAM HCLF BCLF ZNAM GNAM CSCR PFRN "
               "DOFT SOFT DPLT CRIF FTST FTYP PTRN STCP SNAM PRKR CNTO ATKW ATKS ATKT CS2K",
       "WEAP": "PTRN STCP EITM ETYP BIDS BAMT YNAM ZNAM INRD NNAM INAM LNAM WAMD WZMD CNAM MODS MO4S",
       "OMOD": "LNAM MODS"}
MANY = {"NPC_": "TPTA KWDA APPR", "WEAP": "KWDA APPR", "OMOD": "MNAM FNAM"}
PAIRS = {"NPC_": "PRPS", "WEAP": "DAMA CVPA", "OMOD": ""}
AT = {"WEAP": {"DNAM": [0, 40, 44] + list(range(73, 105, 4)), "FNAM": [29], "CRDT": [8]}}
PLAIN = {"NPC_": "EDID OBND ACBS COCT AIDT DATA DNAM NAM5 NAM6 NAM4 MWGT NAM8 QNAM KSIZ MSDK MSDV TETI TEND PRKZ SPCT NAM7 MRSV FMRI FMRS "
                 "FMIN ATKE CS2H CS2E CS2F OBTE OBTF STOP",
         "WEAP": "EDID OBND MODL MODT MODC MODF ICON MICO EAMT KSIZ OBTE OBTF STOP MOD4 MO4T MO4C MO4F FLTR MASE DEST DSTD DSTF DMDL DMDT",
         "OMOD": "EDID MODL MODT MODC MODF NAM1 FLTR"}
KINDS = {t: {f: how for how, table in (("one", ONE), ("many", MANY), ("pairs", PAIRS), ("plain", PLAIN)) for f in table[t].split()}
         for t in ("NPC_", "WEAP", "OMOD")}


class Writer:
    """Collects records, then numbers their masters in load order."""

    def __init__(self, load):
        self.load, self.used, self.index = load, set(), None

    def put(self, key):
        if key is None:
            return bytes(4)
        self.used.add(key[0])
        return p32((self.index[key[0]] if self.index else 0) << 24 | key[1])

    def moved(self, r, d, i=0):
        raw = d[i:i + 4]
        return raw if raw in (bytes(4), b"\xff" * 4) else self.put(r.ref(raw))

    def template(self, r, d):
        """OBTS: a gun's or a person's ready-made combination of parts"""
        inc, n = struct.unpack_from("<II", d)
        kw, i = d[15], 16
        out = d[:i] + b"".join(self.moved(r, d, i + 4 * j) for j in range(kw))
        i += 4 * kw
        out += d[i:i + 2]
        i += 2
        for _ in range(inc):
            out += self.moved(r, d, i) + d[i + 4:i + 7]
            i += 7
        for _ in range(n):
            out += self.property(r, d[i:i + 24])
            i += 24
        assert i == len(d) == len(out), r.edid
        return out

    def property(self, r, x):
        return x[:12] + (self.moved(r, x, 12) if x[0] in (4, 6) else x[12:16]) + x[16:]

    def mod_data(self, r, props):
        d, m = r.get("DATA"), Mod(r)
        out = p32(m.count) + p32(len(props)) + d[8:16] + self.moved(r, d, 16) + d[20:24]
        out += b"".join(self.moved(r, d, 24 + 4 * i) for i in range(m.slots)) + d[24 + 4 * m.slots:m.head_end]
        for j in range(m.count):
            i = m.head_end + 7 * j
            out += self.moved(r, d, i) + d[i + 4:i + 7]
        return out + b"".join(self.property(r, x) for x in props)

    def copy(self, r, change=None):
        """The record's fields in the new numbering. change: {field: new bytes, None to drop, or a list of kept OMOD properties}"""
        change, out = change or {}, []
        kinds = KINDS[r.sig]
        for s, d in r.fields:
            if s in change:
                v = change[s]
                if s == "DATA" and isinstance(v, list):
                    v = self.mod_data(r, v)
                if v is not None:
                    out.append((s, v))
                continue
            if s in ("FULL", "SHRT", "DESC"):
                d = self.load.text(r.plugin, d, s).encode("cp1252") + b"\0"
            elif s == "DATA" and r.sig == "OMOD":
                d = self.mod_data(r, Mod(r).props)
            elif s == "OBTS":
                d = self.template(r, d)
            elif s in AT.get(r.sig, {}):
                for i in AT[r.sig][s]:
                    d = d[:i] + self.moved(r, d, i) + d[i + 4:]
            elif s == "ATKD":
                d = d[:8] + self.moved(r, d, 8) + d[12:]
            elif s == "VMAD":
                d = self.scripts(r, d)
            else:
                how = kinds.get(s)
                if how == "one":
                    d = self.moved(r, d) + d[4:]
                elif how == "many":
                    d = b"".join(self.moved(r, d, i) for i in range(0, len(d), 4))
                elif how == "pairs":
                    d = b"".join(self.moved(r, d, i) + d[i + 4:i + 8] for i in range(0, len(d), 8))
                else:
                    assert how == "plain", ("unknown field", r.sig, r.edid, s, len(d))
            out.append((s, d))
        return out

    def scripts(self, r, d):
        """VMAD: script properties of the record itself (no fragments)"""
        out, i = bytearray(d), 6
        version, order, count = struct.unpack_from("<HHH", d)
        assert version >= 5 and order == 2, (r.edid, version, order)

        def value(kind, i):
            if kind == 1:
                out[i + 4:i + 8] = self.moved(r, d, i + 4)
                return i + 8
            if kind == 2:
                return i + 2 + struct.unpack_from("<H", d, i)[0]
            if kind in (3, 4):
                return i + 4
            if kind == 5:
                return i + 1
            if kind in (6, 7):
                return members(i) if kind == 7 else i
            n, i = u32(d, i), i + 4
            for _ in range(n):
                i = value(kind - 10, i)
            return i

        def members(i):
            n, i = u32(d, i), i + 4
            for _ in range(n):
                i += 2 + struct.unpack_from("<H", d, i)[0]
                i = value(d[i], i + 2)
            return i

        for _ in range(count):
            i += 2 + struct.unpack_from("<H", d, i)[0] + 1
            n = struct.unpack_from("<H", d, i)[0]
            i += 2
            for _ in range(n):
                i += 2 + struct.unpack_from("<H", d, i)[0]
                i = value(d[i], i + 2)
        assert i == len(d), ("script block", r.edid, i, len(d))
        return bytes(out)


def pack(fields):
    out = b""
    for s, d in fields:
        if len(d) > 65535:
            out += b"XXXX" + struct.pack("<HI", 4, len(d)) + s.encode() + b"\0\0" + d
        else:
            out += s.encode("latin1") + struct.pack("<H", len(d)) + d
    return out


def plugin_bytes(writer, records, author, about):
    """records: {kind: [(record, new flags, function giving its fields)]}. Runs twice: once to find the masters, once to number them."""
    for rows in records.values():
        for r, _, make in rows:
            writer.put(r.key)
            make()
    rank = writer.load.rank
    names = sorted(writer.used, key=rank.get)
    assert len(names) <= 253, len(names)
    writer.index = {n: i for i, n in enumerate(names)}
    body, count = b"", 0
    for kind in sorted(records):
        rows = b""
        for r, flags, make in sorted(records[kind], key=lambda x: (rank[x[0].key[0]], x[0].key[1])):
            d = pack(make())
            rows += kind.encode() + struct.pack("<III", len(d), flags & ~0x40000, u32(writer.put(r.key))) + r.header[16:24] + d
            count += 1
        if rows:
            body += b"GRUP" + struct.pack("<I4sIII", len(rows) + 24, kind.encode(), 0, 0, 0) + rows
            count += 1
    shown = {p.name: p.display for p in writer.load.plugins}
    head = [("HEDR", struct.pack("<fII", 1.0, count, 0x800)), ("CNAM", author.encode() + b"\0"), ("SNAM", about.encode() + b"\0")]
    for n in names:
        head += [("MAST", shown[n].encode("cp1252") + b"\0"), ("DATA", bytes(8))]
    head = pack(head)
    return b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head + body, names
