"""Build the GearTest plugins from gear.json. See README.md."""
import argparse
import csv
import json
import os
import re
import struct
from collections import defaultdict

import esp
import pex

MAIN = "GearTest.esp"
ROOM = 0x09BD2A             # DebugRange: Bethesda's own firing range, unused by the game
# Wall-mounted first aid kits: small, fixed in place, and they open forward, so they
# stack. The clean one holds gear, the vandalized one attachments.
BOXES = {"gear": 0x07132E, "mods": 0x0D5C67}
# Saves remember containers and actors by ID, so an ID never changes meaning between builds.
# 800 to 9FF were used by early builds that renumbered everything; they stay retired.
IDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ids.json")
FIRST_ID, LAST_ID = 0xA00, 0xFFF
MAX_MASTERS = 250           # the format allows 254
MAX_ITEMS = 70              # per gear locker
MAX_MODS = 200              # per attachment locker
OFFICIAL = {n.lower() for n in esp.BASE}
HUMAN = ["fallout4.esm", 0x013746]
POWER_ARMOR = ["fallout4.esm", 0x01D31E]

# Records that exist only for traps, robots, companions, menus or Bethesda's own tests.
SKIP = re.compile(r"NonPlayable|Workshop|Firework|Obsolete|GasTrap|TestHunting|^Unarmed|^espE_|"
                  r"NukeMissile|LibertyPrime|^TrapAmmo|MirelurkSpawn|^Companion|CompAmmo|COPY0000|"
                  r"BuzzBlade|AssaultronBlade|_Reload$|^HC_|openMenu|Dummy|StackDisplay", re.I)

# (plugin, base, x, y, rotation). The room has its own weapon and armor benches. Users stand
# on a bench's -y side, so a quarter turn back (4.7124) makes it face the range. IDs go by
# position in this list: add new ones at the end.
FURNITURE = [
    ("fallout4.esm", 0x02079E, -1150, 100, 1.5708),     # empty power armor frames
    ("fallout4.esm", 0x02079E, -1150, 300, 1.5708),
    ("fallout4.esm", 0x02079E, -1150, 500, 1.5708),
    ("fallout4.esm", 0x157FEB, -950, 350, 0.0),         # power armor station
    ("fallout4.esm", 0x12F2F5, -1180, -270, 4.7124),    # chemistry station
    ("fallout4.esm", 0x1865B9, -1160, -130, 4.7124),    # cooking stove
    ("dlcnukaworld.esm", 0x017D26, -1215, -430, 4.7124),    # Nuka-Mixer
    ("dlcrobot.esm", 0x001F16, -1050, 780, 0.0),        # robot workbench
]

# Enemies standing on the range, by editor id. Each target copies its stats, armor
# and looks from the live record, so balance changes show up without a rebuild.
TARGETS = [
    "EncRaider02", "EncRaider01Boss",
    "EncGunner04SweaterArmor_TGC", "EncGunner04TacticalArmor_TGC", "EncGunner04FullKevlar_TGC",
    "EncBoSSoldier03", "EncSynth03", "EncSynthCourser03",
    "encFeralGhoul05", "encFeralGhoulGlowing01", "EncSuperMutant02Rifle", "EncMutantHound01",
    "EncProtectron02", "encMrGutsy02", "EncAssaultron02", "EncSentryBot02",
    "EncMirelurk02", "EncRadscorpion02", "EncYaoGuai02", "EncDeathclaw02", "EncSMBehemoth02",
]
# Parts taken from another record, by template slot: 0 is traits, 8 is inventory. The game
# builds its power armor soldiers this way. Leveled records are avoided, because they
# pick a new rank on every reset.
PARTS = {"EncBoSSoldier03": {0: "EncBoSTraitsSoldierMale02", 8: "EncBoS_PowerArmor_Semi_Template"}}
# Parts records that this plugin copies as the base game has them. IronManPowerArmor.esp takes
# the frame off the Brotherhood one, but the range needs a target in power armor.
OWN_PARTS = {"EncBoS_PowerArmor_Semi_Template"}
TARGET_SCRIPT = "IronManRangeTarget"
STAY = 0x01CC29             # DefaultStayAtEditorLocationNoCombat. Without a package they walk off.
STAND_IN = "EncGunner05"    # record layout for enemies that a mod adds
# Traits, stats, spells, base data, inventory, attack data and keywords come from the
# enemy. Factions, AI, packages and scripts do not, so targets start no fights.
FROM_ENEMY = 0x198B
DROP = {"FULL", "SHRT", "VMAD", "SNAM", "PKID", "NTRM", "DPLT", "LTPT", "LTPC", "TPLT", "TPTA"}


# ---------------------------------------------------------------- sorting gear

def natural(rec):
    return (rec["name"].lower(), rec["edid"].lower())


def slot_group(rec, kws):
    """Name of the locker group for a piece of armor or clothing."""
    s = {i + 30 for i in range(32) if rec["slots"] >> i & 1}
    race = list(rec.get("race") or [])
    if "ClothingDogmeat" in kws or "dogmeat" in rec["edid"].lower():
        return "Armor: Dogmeat"
    if "ArmorTypePower" in kws or race == POWER_ARMOR:
        return "Power armor pieces"
    if race and race != HUMAN:
        return "Armor: other races"
    if 33 in s:
        return "Outfits"
    if 41 in s:
        return "Armor: chest"
    if s & {42, 43}:
        return "Armor: arms"
    if s & {44, 45}:
        return "Armor: legs"
    if s & {30, 31, 46}:
        return "Headgear"
    if s & {32, 47, 48, 49, 52}:
        return "Eyewear and masks"
    if s & {36, 37, 38, 39, 40}:
        return "Under armor layers"
    return "Backpacks, gloves and extras"


def aid_group(rec, kws):
    if rec["name"].startswith("[Settings]"):
        return "Aid: mod settings items"
    if "ObjectTypeDrink" in kws or "ObjectTypeAlcohol" in kws or "ObjectTypeNukaCola" in kws:
        return "Aid: drinks"
    if "ObjectTypeFood" in kws or (rec.get("aid", 0) & 2 and "ObjectTypeChem" not in kws):
        return "Aid: food"
    return "Aid: chems and medicine"


def chunk(name, items, size):
    """Split a long group alphabetically into evenly sized lockers."""
    items = sorted(items, key=natural)
    n = -(-len(items) // size)
    if n < 2:
        return [(name, items)]
    step = -(-len(items) // n)
    return [(f"{name} ({i + 1} of {n})", items[i * step:(i + 1) * step]) for i in range(n)]


def sort_gear(gear):
    recs = gear["records"]
    by = {tuple(r["key"]): r for r in recs}
    edid = lambda k: by[tuple(k)]["edid"] if k and tuple(k) in by else ""
    mods = {p["name"].lower(): p["mod"] for p in gear["plugins"]}
    skipped = []

    def usable(r):
        if not r["name"].strip():
            return False
        if r["flags"] & 4 or SKIP.search(r["edid"]):
            skipped.append(r)
            return False
        return True

    guns, melee, thrown, groups = defaultdict(list), [], [], defaultdict(list)
    pa_only = set()
    for r in recs:
        if r["type"] == "FLST" and r["key"][0] == "powerarmorweapons.esp" and r["key"][1] == 0x800:
            pa_only = {tuple(k) for k in r["list"] if k}
    pa_guns = []
    for r in recs:
        kws = {edid(k) for k in r.get("kw", [])}
        if r["type"] == "WEAP" and usable(r):
            gun = tuple(r["key"]) in pa_only or r["ammo"] and r["anim"] == 9
            if gun and "unique" in r["edid"].lower():
                continue            # unique guns stay out of the boxes
            if tuple(r["key"]) in pa_only:
                pa_guns.append(r)
            elif r["anim"] in (10, 11):
                thrown.append(r)
            elif r["ammo"] and r["anim"] == 9:
                guns[tuple(r["ammo"])].append(r)
            else:
                melee.append(r)
        elif r["type"] == "ARMO" and r["name"].strip():
            if "playerCannotEquip" in kws:
                skipped.append(r)
            elif usable(r):
                groups[slot_group(r, kws)].append(r)
        elif r["type"] == "ALCH" and usable(r):
            groups[aid_group(r, kws)].append(r)
        elif r["type"] == "BOOK" and "PerkMagKeyword" in kws and usable(r):
            groups["Magazines and bobbleheads"].append(r)
        elif r["type"] == "MISC" and "BobbleheadKeyword" in kws and usable(r):
            groups["Magazines and bobbleheads"].append(r)

    lockers = []            # (zone, name, [(record, count)])
    ones = lambda items: [(r, 1) for r in items]
    small = []
    for ammo, items in sorted(guns.items(), key=lambda kv: (by[kv[0]]["name"] if kv[0] in by else "~").lower()):
        if len(items) < 4:
            small += [(r, ammo) for r in items]
            continue
        for name, part in chunk("Guns: " + by[ammo]["name"], items, MAX_ITEMS):
            lockers.append(("gear", name, ones(part) + [(by[ammo], 1000)]))
    round_for = {tuple(r["key"]): a for r, a in small}
    for name, part in chunk("Guns: rare rounds", [r for r, _ in small], MAX_ITEMS):
        ammos = sorted({round_for[tuple(r["key"])] for r in part} & set(by))
        lockers.append(("gear", name, ones(part) + [(by[a], 500) for a in ammos]))
    pa_ammo = sorted({tuple(r["ammo"]) for r in pa_guns if r["ammo"] and tuple(r["ammo"]) in by})
    if pa_guns:
        lockers.append(("gear", "Guns: power armor only",
                        ones(sorted(pa_guns, key=natural)) + [(by[a], 1000) for a in pa_ammo]))
    lockers += [("gear", n, ones(p)) for n, p in chunk("Melee", melee, MAX_ITEMS)]
    lockers += [("gear", n, [(r, 25) for r in p]) for n, p in chunk("Grenades and mines", thrown, MAX_ITEMS)]
    ammo = [r for r in recs if r["type"] == "AMMO" and usable(r)]
    lockers += [("gear", n, [(r, 1000) for r in p]) for n, p in chunk("Ammo", ammo, MAX_ITEMS)]
    for name in ("Power armor pieces", "Outfits", "Armor: chest", "Armor: arms", "Armor: legs", "Headgear",
                 "Eyewear and masks", "Under armor layers", "Backpacks, gloves and extras", "Armor: Dogmeat",
                 "Armor: other races", "Aid: chems and medicine", "Aid: food", "Aid: drinks",
                 "Aid: mod settings items", "Magazines and bobbleheads"):
        count = 10 if name.startswith("Aid") else 1
        if groups[name]:
            lockers += [("gear", n, [(r, count) for r in p]) for n, p in chunk(name, groups[name], MAX_ITEMS)]
    scrap = [r for r in recs if r["type"] == "MISC" and r["key"][0] in OFFICIAL
             and re.fullmatch(r"c_\w+_scrap", r["edid"]) and r["name"]]
    lockers.append(("gear", "Crafting materials", [(r, 1000) for r in sorted(scrap, key=natural)]))

    # Loose attachments, one locker per mod. Anything an attachment record hands
    # back to the player counts, plus mod-added misc items named like one.
    loose = {tuple(r["loose"]) for r in recs if r.get("loose")}
    per_mod = defaultdict(list)
    for r in recs:
        if r["type"] == "MISC" and r["name"].strip() and (
                tuple(r["key"]) in loose or "miscmod" in r["edid"].lower() and r["key"][0] not in OFFICIAL):
            owner = r["key"][0]
            per_mod["Base game" if owner in OFFICIAL else mods.get(owner, owner)].append(r)
    for mod in sorted(per_mod, key=str.lower):
        lockers += [("mods", n, ones(p)) for n, p in chunk("Mods: " + mod, per_mod[mod], MAX_MODS)]
    return lockers, skipped


# ---------------------------------------------------------------- writing plugins

def field(sig, data):
    if len(data) > 0xFFFF:
        return struct.pack("<4sHI", b"XXXX", 4, len(data)) + struct.pack("<4sH", sig, 0) + data
    return struct.pack("<4sH", sig, len(data)) + data


def zstring(text):
    return text.encode("cp1252", "replace") + b"\0"


def record(sig, form, data, flags=0):
    return struct.pack("<4sIIIIHH", sig, len(data), flags, form, 0, 131, 0) + data


def group(label, kind, body):
    return struct.pack("<4sI4siII", b"GRUP", 24 + len(body), label, kind, 0, 0) + body


def header(masters, count, next_id):
    data = field(b"HEDR", struct.pack("<fII", 1.0, count, next_id)) + field(b"CNAM", zstring("AlexDickerson"))
    data += field(b"SNAM", zstring("Dev only. Rebuild with tools/gear-test-cell after any mod change."))
    for m in masters:
        data += field(b"MAST", zstring(m)) + field(b"DATA", bytes(8))
    return record(b"TES4", 0, data, 0x200)      # light plugin


class Ids:
    """Permanent object IDs by name, kept in ids.json. Names that disappear keep theirs."""

    def __init__(self):
        self.known = {}
        if os.path.exists(IDS):
            with open(IDS) as f:
                self.known = json.load(f)

    def __getitem__(self, name):
        if name not in self.known:
            self.known[name] = max(self.known.values(), default=FIRST_ID - 1) + 1
            assert self.known[name] <= LAST_ID, "out of IDs: start a new plugin"
        return self.known[name]

    def save(self):
        with open(IDS, "w", newline="\n") as f:
            json.dump(self.known, f, indent=0)


def write_lockers(path, lockers, order, display, templates, ids):
    """One plugin of container records. Returns [(name, object id)]."""
    owners = {r["key"][0] for _, _, items in lockers for r, _ in items} | {"fallout4.esm"}
    masters = sorted(owners, key=order.__getitem__)
    index = {m: i for i, m in enumerate(masters)}
    assert len(masters) <= MAX_MASTERS
    body, out = b"", []
    for zone, name, items in lockers:
        form, template = ids[name], templates[zone]
        data = field(b"EDID", zstring(f"GearTest_Box_{form:03X}"))
        data += field(b"OBND", template["OBND"]) + field(b"FULL", zstring(name))
        data += field(b"MODL", template["MODL"]) + field(b"MODT", template["MODT"])
        data += field(b"COCT", struct.pack("<I", len(items)))
        for r, count in items:
            data += field(b"CNTO", struct.pack("<Ii", index[r["key"][0]] << 24 | r["key"][1], count))
        data += field(b"DATA", struct.pack("<Bf", 2, 0.0))      # 2 = respawns
        body += record(b"CONT", len(masters) << 24 | form, data)
        out.append((name, form))
    blob = header([display[m] for m in masters], len(lockers) + 1, LAST_ID + 1) + group(b"CONT", 0, body)
    with open(path, "wb") as f:
        f.write(blob)
    return out, len(masters)


def target_record(form, name, enemy, parts, layout):
    """An NPC that takes everything that matters in a fight from `enemy`."""
    data = field(b"EDID", zstring(name))
    text = TARGET_SCRIPT.encode()
    data += field(b"VMAD", struct.pack("<hhHH", 6, 2, 1, len(text)) + text + struct.pack("<BH", 0, 0))
    for sig, raw in layout:
        if sig in DROP or sig == "EDID":
            continue
        if sig == "ACBS":
            raw = bytearray(raw)
            struct.pack_into("<I", raw, 0, struct.unpack_from("<I", raw)[0] | 8)     # respawns
            struct.pack_into("<H", raw, 14, FROM_ENEMY)
        elif sig == "AIDT":
            # Unaggressive, cowardly, and helps nobody. The rest goes too: some creatures have a
            # radius in which they attack anyone, whatever their aggression.
            raw = bytes(2) + raw[2:5] + bytes(len(raw) - 5)
        elif sig == "RNAM":             # the template fields sit right before the race
            data += field(b"TPLT", struct.pack("<I", enemy))
            data += field(b"TPTA", struct.pack("<13I", *(parts.get(i, enemy) if FROM_ENEMY >> i & 1 else 0 for i in range(13))))
        data += field(sig.encode(), bytes(raw))
        if sig == "AIDT":
            data += field(b"PKID", struct.pack("<I", STAY))
    return record(b"NPC_", form, data)


def own_part(form, name, fields):
    """A copy of a base game record, without its name, which sits in the game's string tables."""
    return record(b"NPC_", form, field(b"EDID", zstring(name))
                  + b"".join(field(k.encode(), v) for k, v in fields if k not in ("EDID", "FULL", "SHRT")))


def split_by_masters(lockers):
    parts, cur, owners = [], [], set()
    for locker in lockers:
        need = {r["key"][0] for r, _ in locker[2]}
        if cur and len(owners | need) + 1 > MAX_MASTERS:
            parts.append(cur)
            cur, owners = [], set()
        cur.append(locker)
        owners |= need
    return parts + [cur]


ROWS = 5                    # the top box sits just above head height
WIDE, HIGH, LOWEST = 38.0, 35.0, 40.0
ARRIVAL = -496.0            # x of the spot where coc puts the player, at y -424, facing +y
DOORWAY = 60.0              # half width
SECTIONS = [("Guns",), ("Melee", "Grenades", "Ammo"),
            ("Power armor", "Outfits", "Armor", "Headgear", "Eyewear", "Under armor", "Backpacks"),
            ("Aid", "Magazines", "Crafting")]


def section(name):
    return next(i for i, starts in enumerate(SECTIONS) if name.startswith(starts))


def placements(lockers):
    """Stacks right behind the arrival point. Returns (x, y, z, rotation) per locker.

    Seen from the arrival point, gear is a wall with a doorway in the middle: weapons on
    the left, armor and aid on the right. Attachments line both sides of the aisle behind
    it, in order along the near side and back along the far side. Every stack reads from
    top to bottom, and stacks read from left to right.
    """
    gear = [n for z, n, _ in lockers if z == "gear"]
    mods = sum(z == "mods" for z, _, _ in lockers)
    stacks = lambda n: -(-n // ROWS)
    columns = {"gear": [], "mods": []}

    # Facing the gear wall means looking toward -y, so left is +x.
    sizes = [stacks(sum(section(n) == i for n in gear)) for i in range(len(SECTIONS))]
    x = ARRIVAL + DOORWAY + WIDE / 2 + (sizes[0] + sizes[1] - 1) * WIDE + 20
    for i, size in enumerate(sizes):
        if i == 2:
            x = ARRIVAL - DOORWAY - WIDE / 2
        columns["gear"].append([(x - WIDE * c, -560.0, 0.0) for c in range(size)])
        x -= WIDE * size + 20

    near = (stacks(mods) + 1) // 2
    half = near // 2
    xs = [ARRIVAL - DOORWAY - WIDE / 2 - WIDE * c for c in reversed(range(half))]
    xs += [ARRIVAL + DOORWAY + WIDE / 2 + WIDE * c for c in range(near - half)]
    far = stacks(mods) - near
    line = [(x, -564.0, 3.14159) for x in xs]
    line += [(ARRIVAL + WIDE * ((far - 1) / 2 - c), -745.0, 0.0) for c in range(far)]
    columns["mods"].append(line)

    used, out = defaultdict(int), []
    for zone, name, _ in lockers:
        part = section(name) if zone == "gear" else 0
        n = used[zone, part]
        used[zone, part] += 1
        x, y, turn = columns[zone][part][n // ROWS]
        out.append((x, y, LOWEST + HIGH * (ROWS - 1 - n % ROWS), turn))
    return out


def extra_boxes(path, ids):
    """Named containers in a plugin made elsewhere, such as GearTestBuilds.esp."""
    p = esp.Plugin(path, os.path.basename(path))
    out = []
    for sig, form, flags, off, size in p.records(("CONT",)):
        if p.key(form)[0] == p.name:
            fields = dict(esp.subs(p.data(flags, off, size)))
            out.append((fields["FULL"].rstrip(b"\0").decode("cp1252"), form & 0xFFFFFF))
    # Boxes placed by an earlier build come first, so that they keep their spots.
    return sorted(out, key=lambda b: (ids.known.get(b[0], LAST_ID + 1), b[0].lower()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gear", default="gear.json")
    ap.add_argument("--data", required=True, help="game Data folder, for the room and locker records")
    ap.add_argument("--out", required=True)
    ap.add_argument("--boxes", action="append", default=[],
                    help="a plugin with more containers: outfits and armor sets go right of the armor, the rest left of the guns")
    a = ap.parse_args()
    with open(a.gear) as f:
        gear = json.load(f)
    order = {p["name"].lower(): i for i, p in enumerate(gear["plugins"])}
    display = {p["name"].lower(): p["name"] for p in gear["plugins"]}

    base = esp.Plugin(os.path.join(a.data, "Fallout4.esm"), "Fallout4.esm")
    templates, room = {}, None
    for sig, form, flags, off, size in base.records(("CONT",)):
        for zone, box in BOXES.items():
            if form == box:
                templates[zone] = dict(esp.subs(base.data(flags, off, size)))
    for sig, form, flags, off, size in base.records(("CELL",)):
        if sig == "CELL" and form == ROOM:
            room = list(esp.subs(base.data(flags, off, size)))
    assert len(templates) == len(BOXES) and room
    layouts = {}
    for sig, form, flags, off, size in base.records(("NPC_",)):
        fields = list(esp.subs(base.data(flags, off, size)))
        name = fields[0][1].rstrip(b"\0").decode("cp1252")
        if name in TARGETS or name in OWN_PARTS or name == STAND_IN:
            layouts[name] = fields
    wanted = set(TARGETS) | {p for parts in PARTS.values() for p in parts.values()}
    enemies = {r["edid"]: r["key"] for r in gear["records"] if r["type"] == "NPC_" and r["edid"] in wanted}
    targets = [t for t in TARGETS if t in enemies]
    if len(targets) < len(TARGETS):
        print("not in this load order:", ", ".join(sorted(set(TARGETS) - set(targets))))

    lockers, skipped = sort_gear(gear)
    os.makedirs(a.out, exist_ok=True)
    ids = Ids()
    helpers, spots, refs, rows = [], placements(lockers), [], []
    parts = split_by_masters(lockers)
    owners = sorted({enemies[t][0] for t in enemies} | {f[0] for f in FURNITURE}, key=order.__getitem__)
    at = 0
    for n, part in enumerate(parts):
        name = f"GearTest{chr(65 + n)}.esp"
        boxes, masters = write_lockers(os.path.join(a.out, name), part, order, display, templates, ids)
        helpers.append(name)
        print(name, len(boxes), "lockers,", masters, "masters")
        for (label, form), locker in zip(boxes, part):
            refs.append(((len(owners) + n) << 24 | form, spots[at], label))
            for r, count in locker[2]:
                rows.append((label, r["name"], r["edid"], r["type"], count, r["key"][0], "%06X" % r["key"][1]))
            at += 1
    wall = [x for (_, (x, y, *_), _), (zone, *_) in zip(refs, (b for part in parts for b in part)) if zone == "gear"]
    ends = {"left": max(wall), "right": min(wall)}
    for path in a.boxes:
        boxes = extra_boxes(path, ids)
        columns = -(-len(boxes) // ROWS)
        side = "right" if all(name.startswith(("Outfits", "Armor sets", "Geared outfits")) for name, _ in boxes) else "left"
        first = ends["left"] + 20 + WIDE * columns if side == "left" else ends["right"] - 20 - WIDE
        for i, (name, form) in enumerate(boxes):
            refs.append(((len(owners) + len(helpers)) << 24 | form,
                         (first - WIDE * (i // ROWS), -560.0, LOWEST + HIGH * (ROWS - 1 - i % ROWS), 0.0), name))
        ends[side] = first if side == "left" else first - WIDE * (columns - 1)
        helpers.append(os.path.basename(path))
        print(helpers[-1], len(boxes), "boxes placed at the", side, "end")
    refs += [(owners.index(owner) << 24 | form, (x, y, 0.0, rot), f"furniture {i}")
             for i, (owner, form, x, y, rot) in enumerate(FURNITURE)]

    # The room itself is the base game record, with its name written as text
    # because this plugin has no string tables.
    own = len(owners) + len(helpers)
    cell = b"".join(field(k.encode(), zstring("Gear Test Range") if k == "FULL" else v) for k, v in room)
    placed = b""
    for form, (x, y, z, rot), name in refs:
        placed += record(b"REFR", own << 24 | ids[name],
                         field(b"NAME", struct.pack("<I", form))
                         + field(b"DATA", struct.pack("<6f", x, y, z, 0.0, 0.0, rot)))
    npcs, copies = b"", {}
    for name in sorted(OWN_PARTS):
        copies[name] = own << 24 | ids["part " + name]
        npcs += own_part(copies[name], f"GearTest_Part_{name}", layouts[name])
    for i, name in enumerate(targets):
        npc, actor = ids["npc " + name], ids["actor " + name]
        link = lambda n: copies.get(n) or owners.index(enemies[n][0]) << 24 | enemies[n][1]
        npcs += target_record(own << 24 | npc, f"GearTest_Target_{name}", link(name),
                              {slot: link(n) for slot, n in PARTS.get(name, {}).items()},
                              layouts.get(name) or layouts[STAND_IN])
        placed += record(b"ACHR", own << 24 | actor,
                         field(b"NAME", struct.pack("<I", own << 24 | npc))
                         + field(b"DATA", struct.pack("<6f", 512.0 + 256 * i, 700.0, 0.0, 0.0, 0.0, 3.14159)))
    label = struct.pack("<I", ROOM)
    children = group(label, 6, group(label, 9, placed))
    block = group(struct.pack("<i", ROOM // 10 % 10), 3, record(b"CELL", ROOM, cell) + children)
    block = group(struct.pack("<i", ROOM % 10), 2, block)
    blob = header([display[m] for m in owners] + helpers, len(refs) + 2 * len(targets) + len(copies) + 7, LAST_ID + 1)
    ids.save()
    blob += group(b"NPC_", 0, npcs) + group(b"CELL", 0, block)
    with open(os.path.join(a.out, MAIN), "wb") as f:
        f.write(blob)
    print(MAIN, len(refs), "placed objects,", len(targets), "targets")
    os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
    with open(os.path.join(a.out, "Scripts", TARGET_SCRIPT + ".pex"), "wb") as f:
        f.write(pex.target_script())

    with open(os.path.join(a.out, "contents.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["locker", "item", "editor id", "type", "count", "plugin", "id"])
        w.writerows(rows)
    with open(os.path.join(a.out, "skipped.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["item", "editor id", "type", "plugin", "id"])
        w.writerows((r["name"], r["edid"], r["type"], r["key"][0], "%06X" % r["key"][1]) for r in skipped)
    print(len(lockers), "lockers,", len(rows), "entries,", len(skipped), "skipped")


if __name__ == "__main__":
    main()
