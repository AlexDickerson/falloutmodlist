"""Build IronManSuits.esp, IronManSuits2.esp and IronManSuits3.esp from suits.py. See README.md. The numbers are the same as in f4se/shared/SuitParts.h."""
import argparse
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(HERE, "..", "outfits"))
import build as outfits             # noqa: E402
from build import Game, Gear, Ids, Piece, Writer, group, record, z      # noqa: E402
from suits import SUITS             # noqa: E402

MAIN = "IronManSuits.esp"
OWN = MAIN.lower()
# The first plugin is light and nearly full. Suits marked second go into another, which has the first as a master.
SECOND = "IronManSuits2.esp"
# And a third, with the first two as masters, for what the second has no room for: suits marked third.
THIRD = "IronManSuits3.esp"
FIRST_PART, FIRST_PROTECTION, FIRST_PAINTS = 0x800, 0x900, 0x930
ZONES = ["Torso", "Head", "Left Arm", "Right Arm", "Left Leg", "Right Leg", "Extras", "Styles"]
LIMBS = [n for n in ZONES if n not in ("Head", "Extras", "Styles")]
TIERS = [0, 10, 30, 50, 20, 40]       # the position is part of a keyword's ID, so new ones go last
OPTIONS = 32
PLATED = {41: "Torso", 42: "Left Arm", 43: "Right Arm", 44: "Left Leg", 45: "Right Leg"}      # armor slots
KEYWORDS, ADD = 3, 2
ENCHANTMENTS, DAMAGE_TYPES, ACTOR_VALUES = 0, 9, 10      # armor properties
ATTACH_POINT, MOD_ASSOCIATION = 2, 5
FREE = {"KYWD": (0x940, 0xA00), "ARMO": (0xA00, 0xA40), "OMOD": (0xA40, 0xC40), "COBJ": (0xC40, 0xE40), "MSWP": (0xE40, 0xE80), "MISC": (0xE80, 0xEC0), "ARMA": (0xEC0, 0x1000)}
# Its armor IDs are apart from the first plugin's, so that an ID alone says which plugin a suit is in.
SECOND_FREE = {"KYWD": (0x800, 0x900), "ARMO": (0x900, 0x940), "OMOD": (0x940, 0xC00), "COBJ": (0xC00, 0xEC0), "MSWP": (0xEC0, 0xF00), "MISC": (0xF00, 0xF40), "ARMA": (0xF40, 0x1000)}
THIRD_FREE = {"KYWD": (0x800, 0x900), "ARMO": (0x980, 0x9C0), "OMOD": (0x9C0, 0xC80), "COBJ": (0xC80, 0xF40), "MSWP": (0xF40, 0xF80), "MISC": (0xF80, 0xFC0), "ARMA": (0xFC0, 0x1000)}
WHOLE_GROUPS = ("KYWD", "MSWP", "ARMO", "ARMA", "MISC", "FLST", "OMOD", "COBJ")

# A loose part is shown as the armor piece it comes from. Without a ground model it is the small crate of a loose armor mod.
LOOSE_MOD = ("fallout4.esm", 0x135C17)
CRATE = [("OBND", bytes.fromhex("f2fffcff00000e0005000700")), ("PTRN", ("fallout4.esm", 0x248769))]
CRATE_MODEL = [("MODL", z("Props\\ModsPartBox\\ModCrate.nif")), ("MODT", bytes.fromhex(
    "0400000004000000000000000200000001000000a694eaf564647300ccd97ad77ff8ec9664647300ccd97ad7"
    "6111397664647300ccd97ad771d5d693646473001cdb88c592294f856267736d9716e4b2"))]

# The workbench sorts an item's slots by this list of the game. Slots that aren't on it land in the middle of the others,
# in no useful order, so the suits' slots are added to it in this order.
SLOT_LIST = ("fallout4.esm", 0x05F814)      # do_ModMenuSlotKeywordList
SLOT_ORDER = [f"{zone}{what}" for zone in LIMBS for what in ("", " Color")] + [
    "Footwear", "Harness", "Glow", "Helmet Armor", "Uniform", "Vest", "Jacket Color", "Filters", "Logo", "Cover", "Knee Pads", "Knee Pad Color", "Glove Color", "Chest Color", "Cut", "Chest Gear", "Pants", "Shirt", "Gear", "Headset", "Backpack", "Visor", "Legwear", "Neck Cover", "Suspenders", "Armguards", "Lamp Color", "Visor Light", "Chest Armor", "Left Arm Armor", "Right Arm Armor", "Left Leg Armor", "Right Leg Armor", "Overcoat", "Gloves", "Mask Glass", "Torso Plate", "Harness", "Left Arm Plate", "Right Arm Plate", "Left Leg Plate", "Right Leg Plate", "Left Bandolier", "Left Pouches", "Right Bandolier", "Right Pouches", "Visor", "Configuration", "Paint", "Decal", "Gorget Logo", "Chest Emblem", "Plating", "Mask", "Eye Mod", "Headlamp", "Symbol", "Headphones", "Patch", "Helmet", "Helmet Camo", "Beret", "Balaclava", "Balaclava Camo", "Headgear", "Goggles", "Nightvision", "Lamp", "CROSSap_HeadLamp", "CROSSap_Headset", "Eyewear", "Gas Mask", "CROSSap_Gasmask_Cannister", "Coat", "Undershirt", "Jacket", "Color", "Arm Patch", "Belt", "Radio", "Coat Belt", "Armband", "T-Shirt", "Fatigues", "Underclothes", "Role"]

ints = lambda *v: struct.pack(f"<{len(v)}I", *v)


class Owned:
    """The IDs of one of the two plugins."""

    def __init__(self, ids, owner):
        self.ids, self.owner = ids, owner

    def get(self, kind, name):
        return self.ids.get(kind, name, self.owner)


class Plugin:
    def __init__(self, g, ids, name=MAIN, base=None, owner="main"):
        """base is the plugin that this one adds to: its keywords, and those of the ones before it, are used, not made again."""
        self.name, self.own, self.base = name, name.lower(), base
        self.chain = base.chain + [base] if base else []
        ids = Owned(ids, owner)
        self.g, self.ids, self.records, self.swaps, self.shared, self.aps = g, ids, [], {}, set(), dict(base.aps) if base else {}
        self.w = Writer(g, ids)             # makes model records for accessories
        self.w.pending = self.records
        self.paints = {n: [] for n in range(8)}

    def add(self, sig, name, fields, form=None):
        """EDID first. A field is bytes, a record key, or a list of both."""
        form = form or self.ids.get(sig, name)
        self.records.append((sig, form, [("EDID", z("IronManSuit_" + name.replace(" ", "")))] + fields))
        return self.own, form

    def keyword(self, name, kind=0, shown=None, form=None):
        if self.chain and form:           # Suit Parts finds these by their place in the first plugin
            return self.chain[0].keyword(name, kind, shown, form)
        key = None
        for p in self.chain:
            known = p.ids.ids.known.get(f"{p.ids.owner} KYWD", {}).get(name)
            if known and (p.own, known) in p.shared:
                key = p.own, known
                break
        if not key:
            key = self.own, form or self.ids.get("KYWD", name)
        if kind == ATTACH_POINT:
            self.aps[name.removeprefix("ap_")] = key
        if key[0] == self.own and key not in self.shared:
            self.shared.add(key)
            self.add("KYWD", name, [("CNAM", bytes(4)), ("TNAM", ints(kind))] + ([("FULL", z(shown))] if shown else []), key[1])
        return key

    def part(self, zone, option):
        assert option < OPTIONS
        n = ZONES.index(zone) * OPTIONS + option
        return self.keyword(f"Part_{zone}_{option}", form=FIRST_PART + n), n + 1

    def protection(self, zone, rating):
        assert rating in TIERS, f"{zone}: {rating} is not a tier"
        return self.keyword(f"Protection_{zone}_{rating}", form=FIRST_PROTECTION + ZONES.index(zone) * 8 + TIERS.index(rating))

    def swap(self, name, look):
        """A material swap record: one that exists, several as one, or one made from a list."""
        if isinstance(look[0][1], str):
            if name not in self.swaps:
                fields = []
                for old, new, *color in look:
                    fields += [("BNAM", z(old)), ("SNAM", z(new))] + [("CNAM", struct.pack("<f", c)) for c in color]
                self.swaps[name] = self.add("MSWP", name, fields)
            return self.swaps[name]
        return self.w.swap(look)

    def option(self, name, shown, point, target, keywords=(), rating=0, about="", swaps=(), opens=(), loose=None, gives=None, model=(), extra=()):
        """An attachment and its recipe for the armor workbench.

        loose is the item that it becomes when another part takes its place. The recipe asks for that item, so the part only comes
        from another suit. Without it, the attachment is free.
        gives is a piece whose energy and radiation resistance and effects come and go with this. swaps paint the whole suit. opens are attach points that only exist while this is attached.
        model is a mesh that comes with this.
        """
        props = [[struct.pack("<III", 4, ADD, KEYWORDS), k, struct.pack("<If", 1, 0)] for k in keywords]
        props += [[struct.pack("<III", 4, ADD, outfits.SWAP), m, struct.pack("<If", 1, 0)] for m in swaps]
        if gives:
            props += [[struct.pack("<III", 4, ADD, ENCHANTMENTS), self.g.rec[gives.k][3].key(outfits.u32(v)), struct.pack("<If", 1, 0)] for v in self.g.get(gives.k, "EITM")]
            props += [[struct.pack("<III", 6, ADD, DAMAGE_TYPES), d, struct.pack("<fI", n, 0)] for d, n in gives.resist.items() if n]
        props += extra
        if rating:
            props.append([struct.pack("<IIIIIf", 0, ADD, outfits.RATING, rating, 0, 0)])
        data = [ints(0, len(props)) + b"\0\0" + b"ARMO" + b"\0\0", point, ints(len(opens)), *opens, ints(0)] + sum(props, [])
        mod = self.add("OMOD", name, [("FULL", z(shown)), ("DESC", z(about)), *model, ("DATA", data), ("MNAM", target)] + ([("LNAM", loose)] if loose else []))
        self.add("COBJ", "co_" + name, ([("FVPA", [loose, ints(1)])] if loose else []) + [("DESC", z("")), ("CNAM", mod), ("INTV", struct.pack("<HH", 1, 0))])
        return mod

    def loose(self, name, shown, value, armor):
        """The item that a part becomes. It lies and shows in the inventory as its armor piece does on the ground."""
        g, p = self.g, self.g.rec[armor][3]
        model = g.get(armor, "MOD2")
        if model and model[0].strip(b"\0"):
            frame = [("OBND", g.get(armor, "OBND")[0])] + [("PTRN", p.key(outfits.u32(v))) for v in g.get(armor, "PTRN")]
            mesh = [("MODL", model[0])] + [("MODT", v) for v in g.get(armor, "MO2T")] + [("MODC", v) for v in g.get(armor, "MO2C")]
            mesh += [("MODS", p.key(outfits.u32(v))) for v in g.get(armor, "MO2S")]
        else:
            print(f"  {shown}: {g.edid(armor)} has no ground model, so it stays a crate")
            frame, mesh = CRATE, CRATE_MODEL
        return self.add("MISC", "loose_" + name, frame + [("FULL", z(shown))] + mesh + [("KSIZ", ints(1)), ("KWDA", [LOOSE_MOD]), ("DATA", struct.pack("<if", value, 0.5))])

    def recolor(self, key):
        assert self.g.rec[key][0] == "MSWP", f"{key} is no material swap"
        return key

    def piece(self, armor, looks, used):
        """An armor with these looks. A swap of materials with themselves changes nothing, so it is left out."""
        g = self.g
        q = Piece(g, g.armo(armor), looks, used)
        same = lambda m: not g.get(m, "CNAM") and [v.lower() for v in g.get(m, "BNAM")] == [v.lower() for v in g.get(m, "SNAM")]
        q.swaps = [m for m in q.swaps if not same(m)]
        return q

    def part_of(self, name, pieces):
        """An attachment of another mod that fits one of these pieces."""
        g = self.g
        found = {m for m in g.by_edid[name.lower()] if g.rec[m][0] == "OMOD" and any(g.accepts(q.k, m) for q in pieces)}
        found = found or {m for m in g.by_edid[name.lower()] if g.rec[m][0] == "OMOD"}      # such as a lamp for another piece
        assert len(found) == 1, f"{name}: {found}"
        return found.pop()

    def model_of(self, mod):
        """The mesh that an attachment of another mod adds, if it has one."""
        return [(t, v) for t in ("MODL", "MODT") for v in self.g.get(mod, t)]

    def borrowed(self, mod):
        """What an attachment of another mod does besides its mesh: effects, keywords, resistances, actor values and swaps.

        Not its weight, value or rating, and not the keywords that only put words in the item's name.
        """
        g, p, raw = self.g, self.g.rec[mod][3], self.g.get(mod, "DATA")[0]
        count, props = struct.unpack_from("<I", raw, 4)[0], []
        for at in range(len(raw) - 24 * count, len(raw), 24):
            form, prop = raw[at], struct.unpack_from("<H", raw, at + 8)[0]
            if prop not in (ENCHANTMENTS, KEYWORDS, DAMAGE_TYPES, ACTOR_VALUES, outfits.SWAP):
                continue
            value = raw[at + 12:at + 16]
            if form in (4, 6):
                value = p.key(outfits.u32(value))
                if prop == outfits.SWAP and value not in g.rec:
                    continue
                if prop == KEYWORDS and value in g.rec and g.edid(value).lower().startswith("dn_"):
                    continue
            props.append([raw[at:at + 12], value, raw[at + 16:at + 24]])
        return props

    def palette_color(self, name, pieces):
        """The property of an attachment that only picks a position on the color palette, else None.

        A head has one paint, so it can take that as the mod does. A swap of a material with itself left the Riot helmet as it was.
        """
        props = self.g.attachment(self.part_of(name, pieces))[3]
        if any(q[0] == outfits.SWAP and q[2] in self.g.rec for q in props):
            return None
        for q in props:
            if q[0] == outfits.COLOR:
                return [struct.pack("<IIIffI", 1, 0, outfits.COLOR, q[2], 0, 0)]

    def look(self, name, pieces, palette=(), paint=""):
        """The material swaps of an attachment that fits one of these pieces."""
        g = self.g
        mod = self.part_of(name, pieces)
        assert not any(b"requires free skin pack" in v.lower() for v in g.get(mod, "DESC")), f"{name} is a low-res placeholder skin"
        props = g.attachment(mod)[3]
        swaps = [q[2] for q in props if q[0] == outfits.SWAP and q[2] in g.rec]
        color = [q[2] for q in props if q[0] == outfits.COLOR]
        if not swaps and color and palette:     # a position on the color palette, as for the limbs
            swaps = [self.swap(paint, [(m, m, color[0]) for m in palette])]
        assert swaps, f"{name} paints nothing"
        return swaps

    def suit(self, name, s):
        g, short, used = self.g, name.replace(" ", ""), set()
        styles, coats = s.get("styles", {}), s.get("coats", {})
        by_name = {e: self.piece(e, [], used) for e in s["base"] + [e for e, _ in styles.values()]}
        base = list(by_name.values())
        whole = s.get("whole")        # the style that is the whole suit: it has what its armor has
        if coats and not s.get("repaints"):       # the paint is an attachment of the whole suit, so no model may bring its own
            for q in base:
                assert not q.swaps or None not in [next(iter(c.values())) for c in coats.values()], f"{name} comes with a paint of its own"
                q.swaps = []
        target = self.keyword(f"ma_{short}", MOD_ASSOCIATION)
        points, mods, models, words, slots = [], [], [], [], set()
        rating = 0
        for e, q in by_name.items():
            slots |= q.slots
            for a in q.addons if e in s["base"] else ():
                models.append((0, self.w.addon(a, q.swaps, g.slots(a) & s.get("worn", g.slots(a)))))

        opened = {p for _, choices in styles.values() for _, opens in choices.values() for p in opens}

        # What the chosen armors have themselves, by name. Other mods have keywords of the same names.
        theirs = {g.edid(k): k for e in [a for a, _ in styles.values()] + s["base"] for sig in ("APPR", "KWDA") for k in g.keys(g.armo(e), sig) if k in g.rec}

        def opening(what):
            """An attach point that a choice brings: the armor's own, so that the mod's parts fit, or one of ours."""
            if what not in theirs:
                return self.keyword(f"ap_{what}", ATTACH_POINT, what)
            self.aps[what] = theirs[what]
            return theirs[what]

        def point(what):
            key = self.keyword(f"ap_{what}", ATTACH_POINT, what)
            if what not in opened:
                points.append(key)
            return key

        limbs = {}
        for zone, armor in s["limbs"].items():
            at, first = point(zone), None
            for n, (size, look) in enumerate(s["sizes"].items()):
                if (zone, size) in s.get("without", ()):
                    continue
                look = None if zone in s.get("plain", ()) else look     # a piece that has no sizes
                sized = s.get("size_armor", {}).get(size, {}).get(zone, armor)     # a size that is an armor of its own
                q = self.piece(sized, [(look, False)] if look else [], used)
                assert not look or 0 in used, f"{look} doesn't fit {armor}"
                used.clear()
                assert s.get("repaints") or not q.swaps and (q.color is None or None not in s["paints"].values()), f"{armor} {size} has a paint of its own"
                keyword, index = self.part(zone, n)
                models += [(index, a) for a in q.addons]
                slots |= q.slots
                limbs.setdefault(zone, q)
                loose = self.loose(f"{short}_{zone}_{size}", f"{size} {name.removesuffix(' Armor')} {zone}", int(q.value), q.k) if n else None     # the lightest is free
                mod = self.option(f"{short}_{zone}_{size}", f"{size} {zone}", at, target, [keyword, self.protection(zone, q.rating)], q.rating // 5, loose=loose)
                print(f"  {name}, {zone}, {size}: rating {q.rating}, {[g.edid(a) for a in q.addons]}")
                first = first or mod
            mods.append(first)
            if not any(only in ("", zone) for only, _, _ in (p.rpartition("/") for p in s["paints"])):
                continue        # nothing paints this piece
            at, colored = point(f"{zone} Color"), False
            for paint, look in s["paints"].items():
                only, _, paint = paint.rpartition("/")
                if only and only != zone:
                    continue
                words_here = []
                if look:
                    if isinstance(look, tuple):
                        look = [self.recolor(look)]
                    elif isinstance(look, str):
                        q = self.piece(armor, [(look, False)], used)
                        assert 0 in used and (q.swaps or q.color is not None), f"{look} is no paint for {armor}"
                        used.clear()
                        # A position on the color palette can only be set per item, but a swap of a material with itself may bring one.
                        look = q.swaps or [(m, m, q.color) for m in s.get("palette", ())]
                        assert look, f"{look} paints nothing on {armor}"
                    keyword = self.keyword(f"Paint_{short}_{zone}_{paint}")
                    self.paints[ZONES.index(zone)] += [keyword, self.swap(f"{short}_{paint}", look) if isinstance(look[0][1], str) else self.w.swap(look)]
                    words_here = [keyword]
                mod = self.option(f"{short}_{zone}_{paint}", f"{paint} {zone}", at, target, words_here)      # the bench lists bare names
                if not colored:     # the zone's first paint is what it starts with
                    mods.append(mod)
                    colored = True
        if not limbs and "head" not in s and not whole:       # one rating for all limbs, set on the suit itself
            rating = max(q.rating for q in base)
            if rating or not s.get("pieces"):       # plates give their own
                words += [self.protection(zone, rating) for zone in LIMBS]

        with_gear = outfits.read_table(os.path.join(HERE, "..", "outfits", "outfits.txt"))[2]
        n, chosen = 0, []
        for what, (armor, choices) in styles.items():
            at = point(what)
            for i, (shown, (look, opens)) in enumerate(choices.items()):
                here, piece, model = [], None, []
                if look:
                    looks = [look] if isinstance(look, str) else look      # two attachments may pick the mesh together
                    q = self.piece(armor, [(one, False) for one in looks], used)
                    assert len(used) == len(looks), f"{look} doesn't fit {armor}"
                    assert q.rating == int(q.rating), f"{look}: {q.rating}"      # a part's rating and keyword are whole numbers
                    q.rating = int(q.rating)
                    used.clear()
                    keyword, index = self.part("Styles", n)
                    n += 1
                    here, piece = [keyword], q
                    chosen.append(q)
                    armored = q.rating if what == s.get("head") else 0      # the head is as safe as what is on it
                    if armored:
                        here.append(self.protection("Head", armored))
                    if what == whole and q.rating:      # a suit with plates has its rating from them
                        here += [self.protection(zone, q.rating) for zone in LIMBS]
                        armored = q.rating
                    for p in [p for p in opens if p in s.get("under", ())]:     # the choice leaves skin bare without it
                        under = Gear(g, with_gear[s["extras"][p][p]], base)
                        models.append((index, self.w.gear_addon(under)))
                        slots.add(under.slot)
                    fix = s.get("fixes", {}).get(shown)
                    fix = [self.swap(f"{short}_{shown}_Fix", fix)] if fix else []
                    models += [(index, self.w.addon(a, ([] if coats else q.swaps) + fix, g.slots(a))) for a in q.addons]
                    if "head" in s:     # the mod's attachment may bring a mesh that others clip onto, such as the lamp's mount
                        source = self.part_of(look, base)
                        model = self.model_of(source)
                mod = self.option(f"{short}_{what}_{shown}", shown, at, target, here, q.rating if look and what in (s.get("head"), whole) else 0, opens=[opening(p) for p in opens if p not in s.get("under", ())], gives=piece if "head" in s or whole else None, model=model)
                if i == 0:
                    mods.append(mod)
        if whole:       # what the armor has at index 0 for slots that no choice covers, such as gloves, is always on
            armor = styles[whole][0]
            covered = set().union(*(g.slots(a) for q in chosen for a in q.addons))
            always, at = g.rec[by_name[armor].k], None
            for sig, v in always[2]:
                if sig == "INDX":
                    at = struct.unpack("<H", v)[0]
                elif sig == "MODL" and at == 0 and len(v) == 4:
                    a = always[3].key(outfits.u32(v))
                    if not g.slots(a) & covered:
                        models.append((0, self.w.addon(a, [], g.slots(a))))
        over = {a if isinstance(a, str) else a[0] for choices in s.get("pieces", {}).values() for a in choices.values() if a}
        painted = base + list(limbs.values()) + [self.piece(a, [], used) for a in sorted(over)]       # what a paint or a mesh may be for
        for what, choices in s.get("meshes", {}).items():
            at = point(what)
            for i, (shown, look) in enumerate(choices.items()):
                source = self.part_of(look, painted) if look else None
                shell, words_here, armored = None, [], 0
                if what == s.get("head"):       # the helmet itself is a mesh: it has what the armor has
                    shell = base[0]
                    armored = shell.rating
                    words_here = [self.protection("Head", armored)] if armored else []
                mod = self.option(f"{short}_{what}_{shown}", shown, at, target, words_here, armored, model=self.model_of(source) if look else (), extra=self.borrowed(source) if look else (), gives=shell)
                if i == 0:
                    mods.append(mod)
        for what, choices in coats.items():
            at = point(what)
            for i, (shown, look) in enumerate(choices.items()):
                title = shown if what == "Color" or what in shown else f"{shown} {what}"
                extra = ()
                if isinstance(look, tuple):
                    swaps = [self.recolor(look)]
                elif isinstance(look, list) and isinstance(look[0], str):      # one color that each piece has its own attachment for
                    swaps = list(dict.fromkeys(m for one in look for m in self.look(one, painted)))
                    swaps = [self.w.swap(swaps)]
                elif isinstance(look, list):
                    swaps = [self.swap(f"{short}_{shown}", look)]
                elif look and "head" in s and (color := self.palette_color(look, painted)):
                    swaps, extra = (), [color]
                else:
                    swaps = self.look(look, painted, s.get("palette", ()), f"{short}_{shown}") if look else ()
                mod = self.option(f"{short}_{what}_{shown}", title, at, target, swaps=swaps, extra=extra)
                if i == 0:
                    mods.append(mod)
        n = 0
        for what, choices in s["extras"].items():
            at = point(what)
            mod = self.option(f"{short}_{what}_None", f"No {what}", at, target)
            if at in points:
                mods.append(mod)
            for shown, gear in choices.items():
                q = Gear(g, with_gear[gear], base)
                keyword, index = self.part("Extras", n)
                n += 1
                models.append((index, self.w.gear_addon(q)))
                slots.add(q.slot)
                self.option(f"{short}_{what}_{shown}", shown, at, target, [keyword])
        for what, choices in s.get("pieces", {}).items():       # whole armors that the mod wears over the base one
            at = point(what)
            for i, (shown, armor) in enumerate(choices.items()):
                q, here = None, []
                if armor:
                    worn_as, *looks = [armor] if isinstance(armor, str) else armor
                    q = self.piece(worn_as, [(one, False) for one in looks], used)
                    assert len(used) == len(looks), f"{looks} don't fit {worn_as}"
                    used.clear()
                    keyword, index = self.part("Extras", n)
                    n += 1
                    here = [keyword]
                    if q.rating:        # a plate gives its rating to the parts of the body it covers
                        here += [self.protection(PLATED[slot], int(q.rating)) for slot in sorted(q.slots) if slot in PLATED]
                    # painted_pieces: the pieces' own colors are part of the choice
                    models += [(index, self.w.addon(a, q.swaps if s.get("painted_pieces") else [], g.slots(a))) for a in q.addons]
                    slots |= q.slots
                mod = self.option(f"{short}_{what}_{shown}", shown, at, target, here, gives=q)
                if i == 0:
                    mods.append(mod)
        # A helmet that no choice stands for is itself the item, with its own rating.
        fixed = "head" in s and s["head"] not in styles and s["head"] not in s.get("meshes", {})
        if fixed and base[0].rating:
            words.append(self.protection("Head", int(base[0].rating)))
        if "head" in s:
            body = by_name[styles[s["head"]][0]] if s["head"] in styles else base[0]
        else:
            slots |= outfits.BODY
            body = limbs.get("Torso") or next((q for q in base if 41 in q.slots and 33 not in q.slots), None) or next((q for q in base if q.slots & outfits.COAT), None) or next(q for q in [*base, *painted] if 33 in q.slots)
        p = g.rec[body.k][3]
        pieces = base + list(limbs.values())
        colors = {round(q.color, 3): q.color for q in base if q.color is not None}
        assert len(colors) < 2
        fields = [("OBND", g.get(body.k, "OBND")[0])] + [("PTRN", p.key(outfits.u32(v))) for v in g.get(body.k, "PTRN")] + [("FULL", z(f"Modular {name}"))]      # the fixed outfits have the plain names
        worn = [] if ("head" in s and not fixed) or whole else base        # a helmet has nothing of its own: each choice gives what its piece has
        effects = [g.rec[q.k][3].key(outfits.u32(v)) for q in worn for v in g.get(q.k, "EITM")]
        fields += [("EITM", e) for e in effects[:1]]
        for a, b in (("MOD2", "2"), ("MOD4", "4")):
            for v in g.get(body.k, a):
                fields += [(a, v)] + [(f"MO{b}T", t) for t in g.get(body.k, f"MO{b}T")]
                own = [p.key(outfits.u32(x)) for x in g.get(body.k, f"MO{b}S")]
                if own + body.swaps:
                    fields.append((f"MO{b}S", self.w.swap(own + body.swaps)))
        words = list(outfits.ALL_KEYWORDS) + [target] + [theirs[k] for k in s.get("keywords", ())] + words
        slots = s.get("worn", slots)
        fields += [("BOD2", ints(sum(1 << i - 30 for i in slots))), ("RNAM", outfits.HUMAN), ("KSIZ", ints(len(words))), ("KWDA", words), ("DESC", z(""))]
        for index, a in models:
            fields += [("INDX", struct.pack("<H", index)), ("MODL", a)]
        fields.append(("DATA", struct.pack("<ifI", int(sum(q.value for q in pieces)), sum(q.weight for q in pieces), 0)))
        fields.append(("FNAM", struct.pack("<HHB3x", int(rating), 0, 0)))
        resist = {d: int(sum((1 if q in base else q.share) * q.resist.get(d, 0) for q in worn + list(limbs.values())) + 0.5) for q0 in pieces for d in q0.resist}
        if any(resist.values()):
            fields.append(("DAMA", [x for d, v in sorted(resist.items()) if v for x in (d, v)]))
        fields.append(("APPR", points))
        props = [struct.pack("<IIIffI", 1, 0, outfits.COLOR, c, 0, 0) for c in colors.values()]
        combo = [struct.pack("<II4xhBBH", len(mods), len(props), -1, 1, 0, 0)] + [x for m in mods for x in (m, bytes([0, 0, 1]))] + props
        fields += [("OBTE", ints(1)), ("OBTS", combo), ("STOP", b"")]
        key = self.add("ARMO", short, fields)
        print(f"{name}: {key[1]:03X}, {len(models)} models, {len(points)} attach points, slots {sorted(slots)}")

    def write(self, path):
        for zone, pairs in self.paints.items():
            if pairs and not self.base:
                self.add("FLST", f"Paints_{zone}", [("LNAM", k) for k in pairs], FIRST_PAINTS + zone)
        # the outfits code calls its own plugin by another name
        own = lambda v: (self.own, v[1]) if isinstance(v, tuple) and v[0] == outfits.OWN else v
        records = [(s, form, [(a, [own(x) for x in v] if isinstance(v, list) else own(v)) for a, v in f]) for s, form, f in self.records]
        seen = collections.Counter(r[1] for r in records)
        assert len(seen) == len(records), f"{self.name}: IDs used twice {[(r[0], r[2][0][1]) for r in records if seen[r[1]] > 1][:8]}"
        order, display = dict(self.g.order), {p.name: p.display for p in self.g.plugins}
        for p in self.chain:
            order[p.own], display[p.own] = len(order), p.name
        assert set(self.aps) <= set(SLOT_ORDER), f"no place in the workbench for {set(self.aps) - set(SLOT_ORDER)}"
        slots = self.g.keys(SLOT_LIST, "LNAM") + [self.aps[name] for name in SLOT_ORDER if name in self.aps]
        used = {x[0] for _, _, f in records for _, v in f for x in (v if isinstance(v, list) else [v]) if isinstance(x, tuple)} | {k[0] for k in slots} | {"fallout4.esm"}
        # The paint lists that this one replaces, whole: the entries of the plugins before it, then its own.
        lists = {zone: [(p.own, k[1]) if k[0] == outfits.OWN else k for p in self.chain for k in p.paints[zone]] + [own(k) for k in pairs]
                 for zone, pairs in self.paints.items() if pairs} if self.base else {}
        used |= {k[0] for keys in lists.values() for k in keys}
        masters = sorted(used - {self.own}, key=lambda n: order[n])
        index = {m: i << 24 for i, m in enumerate(masters + [self.own])}
        raw = lambda v: v if isinstance(v, bytes) else struct.pack("<I", index[v[0]] | v[1] if isinstance(v, tuple) else v)
        flat = lambda v: b"".join(map(raw, v)) if isinstance(v, list) else raw(v)
        out = {s: [] for s in WHOLE_GROUPS}
        for sig, form, fields in sorted(records, key=lambda r: r[1]):
            out[sig].append(record(sig, index[self.own] | form, [(s, flat(v)) for s, v in fields]))
        for zone, keys in lists.items():     # Suit Parts reads one list of paints for each zone
            words = [("LNAM", raw(k)) for k in keys]
            out["FLST"].append(record("FLST", index[OWN] | FIRST_PAINTS + zone, [("EDID", z(f"IronManSuit_Paints_{zone}"))] + words))
        edid = self.g.get(SLOT_LIST, "EDID")[0]
        out["FLST"].insert(0, record("FLST", index[SLOT_LIST[0]] | SLOT_LIST[1], [("EDID", edid)] + [("LNAM", raw(k)) for k in slots]))
        head = [("HEDR", struct.pack("<fII", 1.0, len(records) + 1 + sum(map(bool, out.values())), 0x1000)), ("CNAM", z("AlexDickerson")),
                ("SNAM", z("Suits whose parts are attachments. Needs SuitParts.dll. Rebuild with tools/suits."))]
        for m in masters:
            head += [("MAST", z(display[m])), ("DATA", bytes(8))]
        with open(path, "wb") as f:
            f.write(record("TES4", 0, head, 0x200) + b"".join(group(s, out[s]) for s in WHOLE_GROUPS))
        print(f"{path}: {', '.join(f'{len(v)} {s}' for s, v in out.items())}, masters {masters}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugins", nargs="+", required=True, help="folders with the plugins, first match wins")
    ap.add_argument("--order", required=True, help="plugins.txt")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    outfits.RANGES = FREE
    outfits.SKIP_PLUGINS |= {OWN, SECOND.lower(), THIRD.lower()}
    outfits.RECORDS += ("FLST",)
    ids = Ids(os.path.join(HERE, "ids.json"))
    plugin = Plugin(Game(a.plugins, a.order), ids)
    for name, s in SUITS.items():
        if not s.get("second") and not s.get("third"):
            plugin.suit(name, s)
    built = [plugin]
    for owner, name, ranges in (("second", SECOND, SECOND_FREE), ("third", THIRD, THIRD_FREE)):
        outfits.RANGES = ranges
        built.append(Plugin(plugin.g, ids, name, built[-1], owner))
        for shown, s in SUITS.items():
            if s.get(owner):
                built[-1].suit(shown, s)
    os.makedirs(a.out, exist_ok=True)
    for p in reversed(built):       # a later one may add keywords to the first
        if p.records:
            p.write(os.path.join(a.out, p.name))
    ids.save()


if __name__ == "__main__":
    main()
