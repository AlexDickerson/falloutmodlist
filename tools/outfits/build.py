"""Build IronManOutfits.esp and its test room containers from outfits.txt. See README.md."""
import argparse
import csv
import hashlib
import json
import os
import re
import struct
from collections import defaultdict

import esp

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN, BOXES = "IronManOutfits.esp", "GearTestOutfits.esp"
OWN = MAIN.lower()
HUMAN = ("fallout4.esm", 0x013746)
SKIP_PLUGINS = {OWN, BOXES.lower()}
RECORDS = ("ARMO", "ARMA", "OMOD", "KYWD", "MSWP")
LIMBS = [("Torso", {41}), ("Arm", {42, 43}), ("Leg", {44, 45})]
BODY = {33} | set(range(36, 46))        # slots every outfit fills, so loose pieces can't go on top
PLATES = set(range(41, 46))             # slots an armor set may fill, so any underarmor fits below it
# IDs are permanent, by name, in ids.json: saves refer to items by ID.
RANGES = {"ARMO": (0x800, 0xA00), "ARMA": (0xA00, 0xE00), "MSWP": (0xE00, 0x1000), "CONT": (0x800, 0x900)}
# Keywords worth keeping from the pieces. The rest belong to attachments and naming rules.
ALL_KEYWORDS = [("fallout4.esm", 0x0F4AE9), ("fallout4.esm", 0x07820B)]   # ObjectTypeArmor, DogmeatNoVisualsOnRetrieve
KEEP_KEYWORDS = {"ArmorBodyPartChest", "VaultSuitKeyword", "RR302BoSDisguise"}
ADDON, COLOR, SWAP, RATING, WEIGHT, VALUE, RESIST = 7, 12, 13, 6, 4, 5, 9
# How much of the body each slot stands for when energy and other resistances are blended.
SHARE = {41: 0.4, 42: 0.15, 43: 0.15, 44: 0.15, 45: 0.15}
COAT = {37, 51, 61}
# First person models that the mods name but don't ship. Without a model nothing shows, with a missing one a red marker does.
NOT_SHIPPED = {"cross\\mo\\crossaa_mo_overcoat01_m_1st_dummy.nif"}
BOX_MODEL = b"SetDressing\\FirstAidHanging\\FirstAidKitHanging_Pharm.nif\0"
BOX_MODT = bytes.fromhex(
    "0400000004000000000000000200000001000000850805e964647300bf80ace65c64038a64647300bf80ace6428dd66a"
    "64647300bf80ace6f38e12c4646473001cdb88c585bf8bab6267736ddd9823f8")
BOX_OBND = bytes.fromhex("efff0000e3ff120010000300")

u32 = lambda raw, at=0: struct.unpack_from("<I", raw, at)[0]
z = lambda text: text.encode("cp1252") + b"\0"
text = lambda raw: raw.rstrip(b"\0").decode("cp1252")


class Game:
    """Winning copy of every record we need."""

    def __init__(self, folders, plugins_txt):
        where = {}
        for d in folders:
            for f in os.listdir(d):
                if f.lower().endswith((".esp", ".esm", ".esl")):
                    where.setdefault(f.lower(), os.path.join(d, f))
        names = list(esp.BASE) + [l[1:] for l in esp.lines(plugins_txt) if l[0] == "*"]
        seen, plugins = set(), []
        for n in names:
            low = n.lower()
            if low in where and low not in seen and low not in SKIP_PLUGINS:
                seen.add(low)
                plugins.append(esp.Plugin(where[low], os.path.basename(where[low])))
        plugins.sort(key=lambda p: not p.esm)
        self.plugins = plugins
        self.order = {p.name: i for i, p in enumerate(plugins)}
        self.rec, self.by_edid = {}, defaultdict(list)
        for p in plugins:
            for sig, form, flags, at, size in p.records(RECORDS):
                self.rec[p.key(form)] = (sig, flags, list(esp.subs(p.data(flags, at, size))), p)
        for k in self.rec:
            self.by_edid[self.edid(k).lower()].append(k)

    def get(self, k, sig):
        return [v for s, v in self.rec[k][2] if s == sig]

    def edid(self, k):
        v = self.get(k, "EDID")
        return text(v[0]) if v else ""

    def slots(self, k):
        v = self.get(k, "BOD2")
        return {i + 30 for i in range(32) if u32(v[0]) >> i & 1} if v else set()

    def keys(self, k, sig):
        p = self.rec[k][3]
        return [p.key(u32(v, i)) for v in self.get(k, sig) for i in range(0, len(v), 4)]

    def armo(self, edid):
        found = [k for k in self.by_edid[edid.lower()] if self.rec[k][0] == "ARMO"]
        assert len(found) == 1, f"armor {edid}: {found}"
        return found[0]

    def props(self, p, raw, at, count):
        """Property list of an attachment or template: [(property, function, value, value 2)]."""
        out = []
        for _ in range(count):
            kind, how, prop = raw[at], raw[at + 4], struct.unpack_from("<H", raw, at + 8)[0]
            a, b = raw[at + 12:at + 16], raw[at + 16:at + 20]
            v1 = p.key(u32(a)) if kind in (4, 6) else struct.unpack("<f" if kind == 1 else "<i", a)[0]
            v2 = struct.unpack("<f" if kind in (1, 6) else "<i", b)[0]
            out.append((prop, how, v1, v2))
            at += 24
        return out

    def attachment(self, k):
        """(attach point, model, includes, properties)"""
        p, raw = self.rec[k][3], self.get(k, "DATA")[0]
        n_inc, n_prop = struct.unpack_from("<II", raw)
        at = 24 + 4 * u32(raw, 20)
        at += 4 + 8 * u32(raw, at)
        inc = [p.key(u32(raw, at + 7 * i)) for i in range(n_inc)]
        if self.rec[k][1] & 0x80:       # a collection picks one part at random: take the first
            inc = inc[:1]
        model = self.get(k, "MODL")
        return (p.key(u32(raw, 16)), bool(model and model[0].strip(b"\0")), inc,
                self.props(p, raw, at + 7 * n_inc, n_prop))

    def default_build(self, k):
        """(attachments, direct properties) of the default combination."""
        combos = []
        p = self.rec[k][3]
        for v in self.get(k, "OBTS"):
            n_inc, n_prop = struct.unpack_from("<II", v)
            at = 18 + 4 * v[15]
            combos.append((v[14], [p.key(u32(v, at + 7 * i)) for i in range(n_inc)],
                           self.props(p, v, at + 7 * n_inc, n_prop)))
        combos.sort(key=lambda c: not c[0])
        return combos[0][1:] if combos else ([], [])

    def accepts(self, k, mod):
        point = self.attachment(mod)[0]
        wants = self.keys(mod, "MNAM")
        return point in self.keys(k, "APPR") and (not wants or bool(set(wants) & set(self.keys(k, "KWDA"))))


# ---------------------------------------------------------------- the table

def read_table(path):
    sets, kits, gears, out, box, heads = {}, {}, {}, [], None, {}

    def expand(words, table):
        done = []
        for w in words:
            done += table[w[1:]] if w[0] == "$" else [w]
        return done
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line[0] == "#":
                continue
            m = re.match(r"(set|kit|gear) (\S+) = (.*)", line)
            if line[0] == "[":
                box = line[1:-1]
            elif m and m[1] == "set":
                sets[m[2]] = expand(m[3].split(), sets)
            elif m and m[1] == "kit":
                kits[m[2]] = expand(m[3].split(), kits)
            elif m:
                slot, male, female = m[3].split()
                gears[m[2]] = (m[2], int(slot), male, female)
            elif line.startswith("head "):
                heads.setdefault(box, []).extend(line[5:].split())
            else:
                cells = [c.strip() for c in line.split("|")] + [""]
                looks = []                          # (editor id pattern, may be ignored)
                for w in cells[2].split():
                    looks += [(x, True) for x in kits[w[1:]]] if w[0] == "$" else [(w, False)]
                pieces = expand(cells[1].split(), sets)
                out.append((box, cells[0], [p for p in pieces if p[0] != "+"], looks,
                            [gears[p[1:]] for p in pieces if p[0] == "+"]))
    names = [o[1] for o in out]
    assert len(set(names)) == len(names), "two outfits share a name"
    return out, heads, gears


# ---------------------------------------------------------------- looks

class Piece:
    """One armor record with its attachments resolved to models, looks and numbers."""

    def __init__(self, g, k, looks, used):
        self.k, self.slots = k, g.slots(k)
        mods, direct = g.default_build(k)
        limb = next((n for n, s in LIMBS if self.slots & s), "Torso")
        for i, (pattern, _) in enumerate(looks):
            only, _, pattern = pattern.rpartition("/")      # PIECE/LOOK: a look for one piece only
            if only and only.lower() != g.edid(k).lower():
                continue
            found = [m for m in g.by_edid[pattern.replace("*", limb).lower()]
                     if g.rec[m][0] == "OMOD" and g.accepts(k, m)]
            found = [m for m in found if m[0] == k[0]] or found
            if not found:
                continue
            assert len(found) == 1, f"{pattern} on {g.edid(k)}: {found}"
            used.add(i)
            point = g.attachment(found[0])[0]
            mods = [m for m in mods if m in g.rec and g.attachment(m)[0] != point] + found
        self.models = []
        props = list(direct)
        stack = list(mods)
        while stack:
            m = stack.pop(0)
            if m not in g.rec:
                continue
            # Niero's mods ship these skins as blurry placeholders; the real ones aren't on Nexus.
            assert not any(b"requires free skin pack" in v.lower() for v in g.get(m, "DESC")), \
                f"{g.edid(k)}: {g.edid(m)} is a low-res placeholder skin"
            _, model, inc, more = g.attachment(m)
            props += more
            stack = inc + stack
            if model:                   # an accessory: comes along as an attachment, as in the mod
                self.models.append(m)
        raw = g.get(k, "FNAM")[0]
        self.rating, self.index = struct.unpack_from("<HH", raw)
        self.value, self.weight = struct.unpack_from("<if", g.get(k, "DATA")[0])
        p = g.rec[k][3]
        self.resist = defaultdict(float)
        for v in g.get(k, "DAMA"):
            for i in range(0, len(v), 8):
                self.resist[p.key(u32(v, i))] += u32(v, i + 4)
        base = {RATING: self.rating, WEIGHT: self.weight, VALUE: self.value}
        total = dict(base)
        self.color, self.swaps = None, []
        # The game starts from the value an attachment sets, then adds.
        for prop, how, a, b in sorted(props, key=lambda q: q[1] == 2):
            if prop == ADDON:
                self.index = a if how == 0 else self.index + a
            elif prop == COLOR and how == 0:
                self.color = a
            elif prop == SWAP and a in g.rec:
                self.swaps = self.swaps + [a]
            elif prop in base:
                total[prop] = a if how == 0 else total[prop] + (base[prop] * a if how == 1 else a)
            elif prop == RESIST and how == 2:
                self.resist[a] += b
        self.rating, self.weight, self.value = total[RATING], total[WEIGHT], total[VALUE]
        have = defaultdict(list)
        at = None
        for sig, v in g.rec[k][2]:
            if sig == "INDX":
                at = struct.unpack("<H", v)[0]
            elif sig == "MODL" and at is not None:
                have[at].append(p.key(u32(v)))
        want = self.index
        if want not in have:            # no model at this index: the closest one below, else the lowest
            want = max([i for i in have if i <= want], default=min(have))
        self.addons = [a for a in have[want] if a in g.rec and HUMAN in g.keys(a, "RNAM") + g.keys(a, "MODL")]
        assert self.addons, f"{g.edid(k)} has no human model at index {want}"
        self.index = want
        self.share = 1.0 if 33 in self.slots else sum(SHARE.get(s, 0) for s in self.slots)
        if not self.share and self.slots & COAT:
            self.share = 0.7


class Gear:
    """An accessory that the mod sells as two attachments, one per sex, made into a model record.

    An attachment can't look at the wearer's sex, a model record has a male and a female file.
    """

    def __init__(self, g, gear, pieces):
        self.name, self.slot, *mods = gear
        self.mods = []
        for e in mods:
            found = [(m, q) for m in g.by_edid[e.lower()] if g.rec[m][0] == "OMOD" for q in pieces if g.accepts(q.k, m)]
            assert len({m for m, _ in found}) == 1, f"gear {self.name}: {e} fits {found}"
            self.mods.append(found[0][0])
            self.host = found[0][1]
        points = {g.attachment(m)[0] for m in self.mods}
        assert len(points) == 1, f"gear {self.name}: two attach points"
        for q in pieces:                # it replaces the piece's own attachment on that point
            q.models = [m for m in q.models if g.attachment(m)[0] not in points]


def material(raw):
    name = text(raw).replace("/", "\\").lower()
    return name[10:] if name.startswith("materials\\") else name


def merge_swaps(g, swaps):
    """Substitutions of several material swaps as one list, later ones winning."""
    out = {}
    for m in swaps:
        entry = None
        for sig, v in g.rec[m][2]:
            if sig == "BNAM":
                entry = [("BNAM", v)]
                if material(v):             # some mods have blank lines
                    out[material(v)] = entry
            elif sig in ("SNAM", "FNAM", "CNAM") and entry:
                entry.append((sig, v))
    return out


# ---------------------------------------------------------------- writing

def field(sig, data):
    sig = sig.encode()
    if len(data) > 0xFFFF:
        return struct.pack("<4sHI", b"XXXX", 4, len(data)) + struct.pack("<4sH", sig, 0) + data
    return struct.pack("<4sH", sig, len(data)) + data


def record(sig, form, fields, flags=0):
    data = b"".join(field(s, d) for s, d in fields)
    return struct.pack("<4sIIIIHH", sig.encode(), len(data), flags, form, 0, 131, 0) + data


def group(sig, records):
    body = b"".join(records)
    return struct.pack("<4sI4siII", b"GRUP", 24 + len(body), sig.encode(), 0, 0, 0) + body if records else b""


class Ids:
    def __init__(self, path):
        self.path = path
        self.known = json.load(open(path)) if os.path.exists(path) else {}
        self.used = set()

    def get(self, kind, name, owner="main"):
        table = self.known.setdefault(f"{owner} {kind}", {})
        low, high = RANGES[kind]
        if name not in table:
            table[name] = max(table.values(), default=low - 1) + 1
            assert table[name] < high, f"out of {kind} IDs"
        self.used.add((owner, kind, name))
        return table[name]

    def save(self):
        with open(self.path, "w", newline="\n") as f:
            json.dump(self.known, f, indent=1)
            f.write("\n")


class Writer:
    def __init__(self, g, ids):
        self.g, self.ids = g, ids
        self.addons, self.mswps, self.armos = {}, {}, []
        self.refs = {"fallout4.esm"}
        self.pending = []           # records as (sig, id, fields with keys still in place)

    # Fields keep record keys until the master list is known: ("SIG", key) or ("SIG", [parts]).
    def swap(self, swaps):
        """One material swap that does the work of all of them."""
        swaps = list(dict.fromkeys(swaps))
        if len(swaps) == 1:
            return swaps[0]
        name = " + ".join("%s:%06X" % s for s in swaps)
        if name not in self.mswps:
            form = self.ids.get("MSWP", name)
            fields = [("EDID", z(f"IronManOutfit_Swap_{form:03X}"))]
            for entry in merge_swaps(self.g, swaps).values():
                fields += entry
            self.mswps[name] = (OWN, form)
            self.pending.append(("MSWP", form, fields))
        return self.mswps[name]

    def addon(self, k, swaps, slots):
        """The model record itself, or a copy with the look baked in."""
        g = self.g
        p = g.rec[k][3]
        if not swaps and slots == g.slots(k):
            return k
        name = "%s:%06X" % k + "".join(" + %s:%06X" % s for s in swaps)
        if slots != g.slots(k):
            name += " slots " + ",".join(map(str, sorted(slots)))
        if name in self.addons:
            return self.addons[name]
        form = self.ids.get("ARMA", name)
        fields = []
        subs = g.rec[k][2]
        gone = [s[3] for s, v in subs if s in ("MOD4", "MOD5") and text(v).lower() in NOT_SHIPPED]
        subs = [(s, v) for s, v in subs if not re.fullmatch("MO[45][A-Z]|MOD[45]", s) or s[2 if s[2] in "45" else 3] not in gone]
        for i, (sig, v) in enumerate(subs):
            if sig == "EDID":
                v = z(f"IronManOutfit_AA_{form:03X}")
            elif sig == "BOD2":
                v = struct.pack("<I", sum(1 << s - 30 for s in slots)) + v[4:]
            elif sig in ("RNAM", "MODL", "SNDD", "ONAM", "NAM0", "NAM1", "NAM2", "NAM3"):
                v = p.key(u32(v))
            elif re.fullmatch("MO[2-5]S", sig):
                if swaps:
                    continue
                v = p.key(u32(v))
            fields.append((sig, v))
            m = re.fullmatch("MO([2-5])[TC]|MOD([2-5])", sig)
            if m and swaps:
                n = m[1] or m[2]
                if i + 1 < len(subs) and subs[i + 1][0] in (f"MO{n}T", f"MO{n}C"):
                    continue
                own = [p.key(u32(x)) for x in g.get(k, f"MO{n}S")]
                fields.append((f"MO{n}S", self.swap(own + swaps)))
        self.addons[name] = (OWN, form)
        self.pending.append(("ARMA", form, fields))
        return self.addons[name]

    def gear_addon(self, q):
        """Model record for an accessory, painted like the piece it belongs to."""
        g, swaps = self.g, q.host.swaps
        name = "gear " + " ".join("%s:%06X" % m for m in q.mods) + f" slot {q.slot}" + "".join(" + %s:%06X" % s for s in swaps)
        if name not in self.addons:
            form = self.ids.get("ARMA", name)
            like = q.host.addons[0]
            p = g.rec[like][3]
            fields = [("EDID", z(f"IronManOutfit_AA_{form:03X}")), ("BOD2", struct.pack("<I", 1 << q.slot - 30)),
                      ("RNAM", p.key(u32(g.get(like, "RNAM")[0]))), ("DNAM", g.get(like, "DNAM")[0])]
            for n, m in zip("23", q.mods):
                own = [g.rec[m][3].key(u32(v)) for v in g.get(m, "MODS")]
                fields.append((f"MOD{n}", g.get(m, "MODL")[0]))
                fields += [(f"MO{n}T", v) for v in g.get(m, "MODT")]
                if own + swaps:
                    fields.append((f"MO{n}S", self.swap(own + swaps)))
            fields += [("MODL", p.key(u32(v))) for v in g.get(like, "MODL")]
            self.addons[name] = (OWN, form)
            self.pending.append(("ARMA", form, fields))
        return self.addons[name]

    def outfit(self, name, pieces, gears=()):
        g, form = self.g, self.ids.get("ARMO", name)
        notes = []
        chosen = []                                     # [key, swaps, slots]
        for q in pieces:
            own = [[a, q.swaps, g.slots(a)] for a in q.addons]
            for a in own:
                for b in chosen:
                    both = a[2] & b[2]
                    if both:
                        notes.append(f"{g.edid(b[0])} gives up slot {','.join(map(str, sorted(both)))} to {g.edid(a[0])}")
                        b[2] = b[2] - both
                        assert b[2], f"{name}: {g.edid(a[0])} hides {g.edid(b[0])}"
            chosen += own
        addons = [self.addon(*c) for c in chosen] + [self.gear_addon(q) for q in gears]
        colors = {round(q.color, 3) for q in pieces if q.color is not None}
        if len(colors) > 1:
            notes.append(f"palette positions differ: {sorted(colors)}")
        # The world model comes from the chest piece, else a coat. Armored suits fill slot 41 too, so they go last.
        body = next((q for q in pieces if 41 in q.slots and 33 not in q.slots), None) \
            or next((q for q in pieces if q.slots & COAT), None) \
            or next((q for q in pieces if 41 in q.slots), None) or pieces[0]
        slots = set().union(*(q.slots for q in pieces))
        for q in gears:
            assert q.slot not in slots, f"{name}: slot {q.slot} of {q.name} is taken"
            slots.add(q.slot)
        suit = max((q for q in pieces if 33 in q.slots), key=lambda q: q.rating, default=None)
        rest = [q for q in pieces if q is not suit]
        if suit:
            slots |= BODY
            blend = lambda get: int(get(suit) + sum(q.share * get(q) for q in rest) + 0.500001)
        else:           # an armor set: the average piece, counting only the body parts it covers
            assert slots <= PLATES, f"{name} has no clothes and fills {sorted(slots - PLATES)}"
            covered = sum(q.share for q in rest)
            blend = lambda get: int(sum(q.share * get(q) for q in rest) / covered + 0.500001)
        resist = {d: blend(lambda q: q.resist.get(d, 0)) for d in sorted({d for q in pieces for d in q.resist})}
        words = list(ALL_KEYWORDS)
        for q in pieces:
            for w in g.keys(q.k, "KWDA"):
                if w in g.rec and w not in words and g.edid(w) in KEEP_KEYWORDS:
                    words.append(w)
        p = g.rec[body.k][3]
        fields = [("EDID", z(f"IronManOutfit_{form:03X}"))]
        fields.append(("OBND", g.get(body.k, "OBND")[0]))
        fields += [("PTRN", p.key(u32(v))) for v in g.get(body.k, "PTRN")]
        fields.append(("FULL", z(name)))
        # An item holds one enchantment. The clothes go first.
        effects = {g.rec[q.k][3].key(u32(v)): g.edid(q.k) for q in ([suit] if suit else []) + rest for v in g.get(q.k, "EITM")}
        fields += [("EITM", e) for e in list(effects)[:1]]
        notes += [f"effect of {who} dropped" for who in list(effects.values())[1:]]
        notes += [f"script of {g.edid(q.k)} dropped" for q in pieces if g.get(q.k, "VMAD")]
        for a, b in (("MOD2", "2"), ("MOD4", "4")):
            for v in g.get(body.k, a):
                fields.append((a, v))
                fields += [(f"MO{b}T", t) for t in g.get(body.k, f"MO{b}T")]
                own = [p.key(u32(x)) for x in g.get(body.k, f"MO{b}S")]
                if own + body.swaps:
                    fields.append((f"MO{b}S", self.swap(own + body.swaps)))
        fields.append(("BOD2", struct.pack("<I", sum(1 << s - 30 for s in slots))))
        fields.append(("RNAM", HUMAN))
        fields += [("KSIZ", struct.pack("<I", len(words))), ("KWDA", words)]
        fields.append(("DESC", z("")))
        for a in addons:
            fields += [("INDX", b"\0\0"), ("MODL", a)]
        value, weight = int(sum(q.value for q in pieces)), sum(q.weight for q in pieces)
        fields.append(("DATA", struct.pack("<ifI", value, weight, 0)))
        rating = int(max(q.rating for q in pieces) + 0.5)      # tools/armor-tiers put every piece on a tier
        fields.append(("FNAM", struct.pack("<HHB3x", rating, 0, 0)))
        if any(resist.values()):
            fields.append(("DAMA", [x for d, n in resist.items() if n for x in (d, n)]))
        # One default combination: accessories as attachments, and a palette position if the pieces
        # had one, set directly like on the General's uniform.
        extras = list(dict.fromkeys(m for q in pieces for m in q.models))
        props = []
        if colors:
            color = body.color if body.color is not None else sorted(colors)[0]
            props.append([struct.pack("<IIIffI", 1, 0, COLOR, color, 0, 0)])
        for q in pieces:
            if q.models and q.swaps:        # the models carry their looks already, accessories don't
                props.append([struct.pack("<III", 4, 2, SWAP), self.swap(q.swaps), struct.pack("<II", 1, 0)])
        for m in extras:
            assert not any(p[0] in (ADDON, COLOR, SWAP) for p in g.attachment(m)[3]), g.edid(m)
        if extras:
            fields.append(("APPR", list(dict.fromkeys(g.attachment(m)[0] for m in extras))))
        if props or extras:
            combo = [struct.pack("<II4xhBBH", len(extras), len(props), -1, 1, 0, 0)]
            for m in extras:
                combo += [m, bytes([0, 0, 1])]
            fields += [("OBTE", struct.pack("<I", 1)), ("OBTS", sum(props, combo)), ("STOP", b"")]
        self.pending.append(("ARMO", form, fields))
        self.armos.append(dict(name=name, id="%03X" % form, rating=rating, weight=round(weight, 1), value=value,
                               pieces=[g.edid(q.k) for q in pieces], index=[q.index for q in pieces],
                               extras=[g.edid(m) for m in extras] + [q.name for q in gears], notes=notes,
                               resist={"%s:%06X" % d: n for d, n in resist.items() if n}, words=words))
        return form

    def write(self, path, records, note, display, order, next_id):
        def keys(v):
            if isinstance(v, tuple):
                yield v
            elif isinstance(v, list):
                for x in v:
                    if isinstance(x, tuple):
                        yield x
        used = {k[0] for _, _, f in records for _, v in f for k in keys(v)} | {"fallout4.esm"}
        me = os.path.basename(path).lower()
        masters = sorted(used - {me}, key=lambda n: order[n])
        assert len(masters) <= 254
        index = {m: i << 24 for i, m in enumerate(masters + [me])}
        def raw(v):
            if isinstance(v, bytes):
                return v
            return struct.pack("<I", index[v[0]] | v[1] if isinstance(v, tuple) else v)
        flat = lambda v: v if isinstance(v, bytes) else b"".join(map(raw, v if isinstance(v, list) else [v]))
        out = defaultdict(list)
        for sig, form, fields in sorted(records, key=lambda r: r[1]):
            out[sig].append(record(sig, index[me] | form, [(s, flat(v)) for s, v in fields]))
        head = [("HEDR", struct.pack("<fII", 1.0, len(records) + len(out), next_id)), ("CNAM", z("Iron Man")),
                ("SNAM", z(note))]
        for m in masters:
            head += [("MAST", z(display[m])), ("DATA", bytes(8))]
        blob = record("TES4", 0, head, 0x200) + b"".join(group(s, out[s]) for s in ("ARMO", "ARMA", "CONT", "MSWP"))
        with open(path, "wb") as f:
            f.write(blob)
        print(f"{os.path.basename(path)}: {', '.join(f'{len(out[s])} {s}' for s in out)}, {len(masters)} masters, "
              f"{len(blob)} bytes, md5 {hashlib.md5(blob).hexdigest()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugins", nargs="+", required=True, help="folders with the plugins, first match wins")
    ap.add_argument("--order", required=True, help="plugins.txt")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    g = Game(a.plugins, a.order)
    table, heads, _ = read_table(os.path.join(HERE, "outfits.txt"))
    ids = Ids(os.path.join(HERE, "ids.json"))
    w = Writer(g, ids)
    boxes = defaultdict(list)
    for box, name, pieces, looks, gears in table:
        used = set()
        parts = [Piece(g, g.armo(e), looks, used) for e in pieces]
        for i, (pattern, optional) in enumerate(looks):
            assert optional or i in used, f"{name}: {pattern} fits no piece"
        boxes[box].append(w.outfit(name, parts, [Gear(g, x, parts) for x in gears]))
    os.makedirs(a.out, exist_ok=True)
    display = {p.name: p.display for p in g.plugins}
    display[OWN] = MAIN
    order = dict(g.order)
    order[OWN] = len(order)
    w.write(os.path.join(a.out, MAIN), w.pending, "Full outfits. Rebuild with tools/outfits after any change to the "
            "armor mods it uses.", display, order, 0x1000)
    crates = []
    for box, forms in boxes.items():
        form = ids.get("CONT", box, "boxes")
        items = [(OWN, f) for f in forms] + [g.armo(e) for e in heads.get(box, [])]
        crates.append(("CONT", form, [
            ("EDID", z(f"GearTestOutfits_{form:03X}")), ("OBND", BOX_OBND), ("FULL", z(box)), ("MODL", BOX_MODEL),
            ("MODT", BOX_MODT), ("COCT", struct.pack("<I", len(items)))]
            + [("CNTO", [k, 1]) for k in items] + [("DATA", struct.pack("<Bf", 2, 0.0))]))
    w.write(os.path.join(a.out, BOXES), crates, "Dev only. Built together with IronManOutfits.esp.", display, order, 0x900)
    ids.save()
    with open(os.path.join(a.out, "outfits.csv"), "w", newline="", encoding="utf-8-sig") as f:
        c = csv.writer(f)
        c.writerow(["id", "outfit", "rating", "weight", "value", "resistances", "pieces", "accessories", "notes"])
        for r in w.armos:
            c.writerow([r["id"], r["name"], r["rating"], r["weight"], r["value"],
                        "; ".join(f"{k}={v}" for k, v in r["resist"].items()), " ".join(r["pieces"]),
                        " ".join(r["extras"]), "; ".join(r["notes"])])
    words = {k for r in w.armos for k in r["words"]}
    print("keywords kept:", ", ".join(sorted(g.edid(k) for k in words)))
    print("armor records used from:", len({g.armo(e)[0] for _, _, ps, _, _ in table for e in ps}), "plugins")


if __name__ == "__main__":
    main()
