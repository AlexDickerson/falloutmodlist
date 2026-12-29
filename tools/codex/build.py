"""Makes codexdata.js, the data of the encyclopedia page in Field Inventory, from the plugins of the mod list.

usage: build.py <plugins folder with plugins.txt> <game Data folder> <items.json> <codexdata.js>

It only reads the two folders. items.json has the guns, outfits and rounds that get a page: the records.json of the
content tracker page. Who carries a gun or round is worked out from the plugins. The numbers of guns, armor and ammo aren't in the result, because the game gives them live. Those
of enemies are, so run this again after a change to enemies, their gear or the leveled lists.
"""
import collections
import json
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DROPS = os.path.join(HERE, "..", "..", "enemy-drops")
RATES = os.path.join(HERE, "..", "..", "f4se", "plugins", "item-card-info", "data")
sys.path.insert(0, DROPS)
import esp      # noqa: E402
import extract  # noqa: E402
import pages    # noqa: E402

HUMAN = "fallout4.esm|013746"
SKIN = "fallout4.esm|000D64"  # the naked human
SKIP_AREAS = ("Far Harbor", "Nuka-World")  # not in the bestiary yet
KEPT = {"NPC_", "LVLN", "RACE", "ARMO", "ARMA", "WEAP", "AMMO", "ALCH", "MISC", "AVIF", "BPTD", "FACT", "OMOD"}
TRAITS, STATS, FACTIONS, MODEL, INVENTORY = 0, 1, 2, 6, 8  # what an NPC can take from a template
# Bits of the body slots, counted from slot 30.
REGIONS = [("Head", 0b110000000000000011), ("Body", 1 << 11 | 1 << 3), ("Arms", 1 << 12 | 1 << 13 | 1 << 3), ("Legs", 1 << 14 | 1 << 15 | 1 << 3)]
RESISTS = [("DamageResist", "Damage"), ("EnergyResist", "Energy"), ("ElectricResist", "Electric"), ("FireResist", "Fire"),
           ("FrostResist", "Cold"), ("PoisonResist", "Poison"), ("RadResistExposure", "Radiation")]


def u32(b, o=0):
    return struct.unpack_from("<I", b, o)[0]


def plugins(folder, data):
    names = [n[1:] for n in esp.lines(os.path.join(folder, "plugins.txt")) if n[0] == "*" and n[1:] not in esp.BASE]
    found, missing = [], []
    for n in esp.BASE + names:
        file = next((p for p in (os.path.join(folder, n), os.path.join(data, n)) if os.path.exists(p)), None)
        found.append(esp.Plugin(file, n)) if file else missing.append(n)
    return [p for p in found if p.esm] + [p for p in found if not p.esm], missing


def parse(sig, p, flags, body):
    ref = lambda raw: extract.kid(p.key(raw))
    part = ""
    r = {"t": sig, "np": bool(flags & 4), "fac": [], "wear": [], "x": [], "parts": []}
    for s, d in esp.subs(body):
        if s == "EDID" and "e" not in r:
            r["e"] = d.rstrip(b"\0").decode("cp1252", "replace")
        elif s == "FULL" and "n" not in r:
            r["n"] = p.text(d)
        elif s == "PRPS":
            r["pr"] = {ref(u32(d, i)): struct.unpack_from("<f", d, i + 4)[0] for i in range(0, len(d) - 7, 8)}
        elif sig == "LVLN" and s == "LVLO":
            r["x"].append(ref(u32(d, 4)))
        elif sig == "NPC_":
            if s == "ACBS":
                r["tf"] = struct.unpack_from("<H", d, 14)[0]
            elif s == "TPLT":
                r["tpl"] = ref(u32(d))
            elif s == "TPTA":
                r["ta"] = [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
            elif s == "SNAM":
                r["fac"].append(ref(u32(d)))
            elif s == "OBTS":  # one set of parts, after its keywords
                r["x"] += [ref(u32(d, 18 + 4 * d[15] + 7 * i)) for i in range(u32(d))]
            elif s in ("RNAM", "WNAM"):
                r[s] = ref(u32(d))
        elif sig == "RACE" and s in ("WNAM", "GNAM") and len(d) == 4:
            r[s] = ref(u32(d))
        elif sig == "ARMO":
            if s == "BOD2":
                r["slots"] = u32(d)
            elif s == "FNAM":
                r["rating"] = struct.unpack_from("<H", d)[0]
        elif sig == "WEAP":
            if s == "DNAM":
                r["ammo"] = ref(u32(d))
            elif s == "KWDA":
                r["kw"] = [ref(u32(d, i)) for i in range(0, len(d) - 3, 4)]
        elif sig == "OMOD" and s == "DATA":
            r["at"] = ref(u32(d, 16))
        elif sig == "BPTD":
            if s == "BPTN":
                part = p.text(d)
            elif s == "BPND":
                r["parts"].append([part, round(struct.unpack_from("<f", d)[0], 2)])
    return r


def read(folder, data):
    order, missing = plugins(folder, data)
    won = {}
    for p in order:
        if p.localized:
            esp.load_strings(p, data)
        for sig, form, flags, off, size in p.records(KEPT | {"KYWD"}):
            if sig in KEPT or sig == "KYWD":
                won[p.key(form)] = (p, sig, flags, off, size)
    out = {}
    for key, (p, sig, flags, off, size) in won.items():
        if not flags & 0x20:
            out[extract.kid(key)] = parse(sig, p, flags, p.data(flags, off, size))
    print(f"{len(order)} plugins, {len(out)} records, missing {missing}")
    return out, order


class Enemies:
    def __init__(self, records):
        self.r = records
        self.id = {r["e"].lower(): k for k, r in records.items() if r["t"] in ("NPC_", "LVLN") and r.get("e")}
        self.av = {r.get("e"): k for k, r in records.items() if r["t"] == "AVIF"}

    def above(self, k, slot):
        r = self.r[k]
        if r["t"] != "NPC_" or not r.get("tf", 0) >> slot & 1:
            return None
        ta = r.get("ta") or []
        return (ta[slot] if slot < len(ta) else None) or r.get("tpl")

    def leaves(self, k, slot, seen=()):
        """The NPC records that a slot can come from."""
        if k not in self.r or k in seen:
            return []
        if self.r[k]["t"] == "LVLN":
            return [y for x in self.r[k]["x"] for y in self.leaves(x, slot, seen + (k,))]
        up = self.above(k, slot)
        return self.leaves(up, slot, seen + (k,)) if up else [k]

    def usual(self, k, slot):
        return collections.Counter(self.leaves(k, slot)).most_common(1)[0][0]

    def everyone(self, k, seen):
        """All records on the way down from a list or an NPC to those it is made of."""
        if k in self.r and k not in seen:
            seen.add(k)
            for x in self.r[k]["x"] if self.r[k]["t"] == "LVLN" else [self.above(k, TRAITS)]:
                self.everyone(x, seen)
        return seen

    def race(self, k):
        return self.r[self.usual(k, TRAITS)].get("RNAM")

    def skin(self, k):
        return self.r[self.usual(k, TRAITS)].get("WNAM") or self.r.get(self.race(k), {}).get("WNAM")

    def built(self, k):
        """The NPC that says which parts a robot is made of, if it is one: one of them plugs into its skeleton."""
        core = lambda x: self.r[x]["t"] == "NPC_" and any(self.r.get(self.r.get(m, {}).get("at"), {}).get("e") == "ap_Bot_BotCore" for m in self.r[x]["x"])
        return next((x for x in (k, self.usual(k, TRAITS), *self.leaves(k, TRAITS)) if core(x)), None)

    def stats(self, k):
        own, race = self.r[self.usual(k, STATS)].get("pr", {}), self.r.get(self.race(k), {}).get("pr", {})
        value = lambda name: round(own.get(self.av.get(name), 0) + race.get(self.av.get(name), 0))
        return value("Health"), {label: value(name) for name, label in RESISTS if value(name)}


def label_ammo(name):
    return re.sub(r" (Round|Shell|Cartridge)s?$", "", name)


def main(folder, data, items_file, out_file):
    r, order = read(folder, data)
    e = Enemies(r)
    items = json.load(open(items_file, encoding="utf-8"))
    lost = [i for *_, tabs in pages.ENEMIES for _, i in tabs if i.lower() not in e.id]
    assert not lost, lost

    # The tabs of a page. A creature's are its kinds, by name.
    beasts = []
    for group, name, kind, tabs in pages.ENEMIES:
        rows = [[label, e.id[i.lower()], None] for label, i in tabs]
        if len(rows) == 1 and e.race(rows[0][1]) != HUMAN:
            root, kinds = rows[0][1], collections.OrderedDict()
            for leaf in e.leaves(root, TRAITS):
                if r[leaf].get("n") and not re.search("legendary|corpse|dead", r[leaf]["n"], re.I):
                    kinds.setdefault(r[leaf]["n"], leaf)
            named = [n for n in kinds if name.split()[-1].lower() in n.lower()] or [name]
            rows, looks = [], set()
            for n in sorted(named, key=lambda n: (n.lower() != name.lower(), len(n))):
                leaf = kinds.get(n)
                look = json.dumps([e.skin(leaf or root), e.stats(leaf or root)])
                if look not in looks:  # some differ only in name
                    looks.add(look)
                    short = re.sub(r"\s+", " ", re.sub(re.escape(name), "", n, flags=re.I)).strip()
                    rows.append([short or name, root, leaf])
        beasts.append((group, name, kind, rows))

    # Chances, with the calculation of the enemy drops page
    with tempfile.TemporaryDirectory() as tmp:
        file = lambda n: os.path.join(tmp, n)
        esp.load_order, extract.robco = lambda *_: (order, []), lambda *_: []
        real = esp.lines
        esp.lines = lambda p: real(p) if os.path.exists(p) else []
        extract.main("", data, "", file("records.json"))
        spawns = {i["k"]: i["form"] for i in items if i["kind"] == "enemy" and i["form"] in r}
        json.dump(sorted({row[1] for b in beasts for row in b[3]} | set(spawns.values())), open(file("types.json"), "w"))
        subprocess.run(["node", os.path.join(HERE, "chances.js"), DROPS, file("records.json"), file("types.json"), file("out.json")], check=True)
        chances = json.load(open(file("out.json")))

    # Who carries each gun and round, from these plugins: what items.json says may predate the gun or the loadouts
    odds = {k: dict(chances[root]) for k, root in spawns.items()}
    loaded = collections.defaultdict(list)
    for k, x in r.items():
        if x["t"] == "AMMO" and x.get("n"):
            loaded[x["n"]].append(k)
    for i in items:
        if i["kind"] in ("gun", "ammo"):
            forms = [i["k"]] if i["kind"] == "gun" else loaded.get(i["n"], [])
            best = {k: max((p.get(f, 0) for f in forms), default=0) for k, p in odds.items()}
            i["by"] = [[k, round(100 * p, 1)] for k, p in best.items() if p]

    def words(k):
        return " ".join(r[x].get("e") or "" for x in r[k].get("kw", []) if x in r)

    def gear(root):
        """[[label, chance in percent], ...]: guns by the round they fire, then the rest."""
        sums, singles = collections.Counter(), []
        for k, p in chances[root]:
            i = r.get(k)
            if not i or not i.get("n") or i["np"]:
                continue
            if i["t"] == "WEAP":
                w = words(k)
                if re.search(r"WeaponType(\w*Grenade|\w*Mine\b|Thrown|Molotov)", w):
                    sums["Grenades and mines"] = 1 - (1 - sums["Grenades and mines"]) * (1 - p)
                elif i.get("ammo") in r and r[i["ammo"]].get("n") and not re.search(r"WeaponType(Melee|HandToHand|Unarmed)", w):
                    sums[label_ammo(r[i["ammo"]]["n"]) + " guns"] += p
                else:
                    sums["Melee weapons"] += p
            elif i["t"] in ("ALCH", "MISC") and p >= 0.05 and not re.match("Bottle ?cap", i["n"], re.I):
                singles.append([i["n"], p])
        guns = sorted(sums.items(), key=lambda x: -x[1])[:5]
        rest = sorted(singles, key=lambda x: -x[1])[:7 - min(5, len(guns))]
        return [[n, max(1, round(100 * min(1, p)))] for n, p in [*guns, *rest] if p >= 0.01]

    def armor(root, natural):
        """What stops damage at each part of the body: usually, and at best."""
        rows = []
        for region, bits in REGIONS:
            worn = sorted(((r[k]["rating"], p) for k, p in chances[root] if r.get(k, {}).get("t") == "ARMO" and r[k].get("rating") and r[k].get("slots", 0) & bits), reverse=True)
            total, usual = 0, 0
            for rating, p in worn:
                total += p / (2 if region in ("Arms", "Legs") else 1)  # left and right are two items
                if total >= 0.5:
                    usual = rating
                    break
            best = next((rating for rating, p in worn if p >= 0.01), 0)
            rows.append([region, natural + usual, natural + max(best, usual)])
        if rows[2][1:] == rows[3][1:]:
            rows[2:] = [["Arms and legs", *rows[2][1:]]]
        return rows

    def dress(root, human):
        """The likeliest clothes and armor that go together, for the picture."""
        used, out = 0, []
        worn = [(p, k) for k, p in chances[root] if r.get(k, {}).get("t") == "ARMO" and r[k].get("slots")]
        clothes = max(((p, k) for p, k in worn if human and r[k]["slots"] & 8), default=None)  # however many kinds they choose from
        worn = [x for x in worn if x[0] >= 0.15 or x == clothes]
        for p, k in sorted(worn, key=lambda x: (not r[x[1]]["slots"] & 8, -x[0], x[1])):
            if not r[k]["slots"] & used:
                used |= r[k]["slots"]
                out.append(k)
        return out

    by_edid = {x["e"]: k for k, x in r.items() if x["t"] == "ARMO" and x.get("e")}
    enemies, owner = [], {}
    for n, (group, name, kind, rows) in enumerate(beasts):
        human = e.race(rows[0][1]) == HUMAN
        page = {"id": "enemy|" + name, "name": name, "group": group, "kind": kind, "tabs": []}
        for label, root, leaf in rows:
            who = leaf or root
            health, resist = e.stats(who)
            race = r.get(e.race(who), {})
            tab = {"name": label, "health": health, "resist": resist, "gear": gear(root)}
            if chances[root] and any(r.get(k, {}).get("rating") for k, _ in chances[root]):
                tab["armor"] = armor(root, resist.get("Damage", 0))
            if label in pages.SUITS:  # the suit isn't in their inventory
                tab["armor"] = [["Suit", pages.SUIT_ARMOR, pages.SUIT_ARMOR]]
            tab["parts"] = body(r.get(race.get("GNAM"), {}).get("parts", []))
            if label in pages.SUITS:
                suit = pages.RAIDER_SUIT if name == "Raider" else pages.SOLDIER_SUIT
                tab["wear"] = [by_edid[i] for i in (*suit, pages.FRAMES.get(name, "ArmorPoweredFrame"))]
            elif e.built(who):
                tab["wear"] = [e.built(who)]
            else:
                tab["wear"] = [*dress(root, human), *([SKIN, HUMAN] if human else [k for k in (e.skin(who), pages.HEADS.get(name), e.race(who)) if k])]  # the race has the head
            page["tabs"].append(tab)
        enemies.append(page)
        for _, root, _ in rows:
            for k in e.everyone(root, set()):
                owner.setdefault(k, n)

    # Every other NPC goes to the page of what it is made from, or else of its race or its faction, if that is clear.
    def clear(of):
        votes = collections.defaultdict(collections.Counter)
        for k, n in owner.items():
            if r[k]["t"] == "NPC_":
                for x in of(k):
                    votes[x][n] += 1
        return {x: c.most_common(1)[0][0] for x, c in votes.items() if c.most_common(1)[0][1] >= 0.9 * sum(c.values())}
    races = clear(lambda k: [e.race(k)] if e.race(k) != HUMAN and e.leaves(k, TRAITS) else [])
    factions = clear(lambda k: r[e.usual(k, FACTIONS)]["fac"] if e.leaves(k, FACTIONS) else [])
    kills, mixed = dict(owner), 0
    for k, x in r.items():
        if k in owner or x["t"] not in ("NPC_", "LVLN") or not e.leaves(k, TRAITS):
            continue
        made = collections.Counter(owner[i] for i in e.everyone(k, set()) if i in owner).most_common()
        if len(made) > 1 and made[0][1] < 0.9 * sum(n for _, n in made):
            mixed += 1  # it can be several creatures; the game tells whose body it has, see src/Codex.cpp
            continue
        guess = [made[0][0]] if made else [races[e.race(k)]] if e.race(k) in races else []
        if not guess and e.race(k) == HUMAN and e.leaves(k, FACTIONS):
            guess = [n for n, _ in collections.Counter(factions[f] for f in r[e.usual(k, FACTIONS)]["fac"] if f in factions).most_common(1)]
        if guess:
            kills[k] = guess[0]

    # Guns, armor and ammo: pages by name
    types = {i["k"]: i for i in items if i["kind"] == "enemy" and i["area"] not in SKIP_AREAS and i["area"] != "Legendary bonus"}

    def carriers(rows):
        best = {}
        for i in rows:
            for k, p in i.get("by", []):
                if k in types and "mixed" not in types[k]["n"] and "legendary" not in types[k]["n"]:
                    best[types[k]["n"]] = max(best.get(types[k]["n"], 0), p)
        return [[n, max(1, round(p))] for n, p in sorted(best.items(), key=lambda x: -x[1])[:5] if p >= 0.5]

    def grouped(kind, by):
        out = collections.OrderedDict()
        for i in items:
            if i["kind"] == kind:
                out.setdefault(i[by] or i["n"], []).append(i)
        return sorted(out.items(), key=lambda x: x[0].lower())

    rates = {}
    for at, _, files in os.walk(RATES):
        if "IronMan_FireRates.txt" in files:
            for line in esp.lines(os.path.join(at, "IronMan_FireRates.txt")):
                f, k, rate = line.split("|")[:3]
                rates[f"{f.lower()}|{k}"] = float(rate)

    group_of = dict(pages.GUN_GROUPS)
    guns = []
    for name, rows in grouped("gun", "n"):
        rows.sort(key=lambda i: -sum(p for _, p in i["by"]))  # the one that is carried most stands for all
        kind = rows[0]["type"] or ("energy" if re.search(pages.ENERGY_ROUNDS, rows[0]["round"]) else "")
        g = {"id": "gun|" + name, "name": re.sub(r"^\[\w+\] ", "", name), "group": group_of.get(kind, group_of[""]), "forms": [i["k"] for i in rows], "round": rows[0]["round"], "by": carriers(rows)}
        if rows[0]["k"] in rates:
            g["rate"] = rates[rows[0]["k"]]
        guns.append(g)
    guns.sort(key=lambda g: [label for _, label in pages.GUN_GROUPS].index(g["group"]))

    armors = []
    for name, rows in grouped("armor", "g"):
        tabs = []
        for i in rows:
            label = i["n"][len(name):].strip(" ,()") if i["n"].startswith(name) else i["n"]
            label = re.sub(r"^Set,? ?", "", label).replace("(", "").replace(")", "") or "Standard"
            tab = next((t for t in tabs if t["name"] == label), None)
            if tab:
                tab["forms"].append(i["k"])  # the same set without the clothes under it
            else:
                tabs.append({"name": label, "forms": [i["k"]]})
        rating = max(i["rating"] for i in rows)
        group = "Power armor" if "power armor" in name.lower() else "Heavy" if rating >= 50 else "Medium" if rating >= 30 else "Light" if rating >= 10 else "Clothing"
        loose = sorted({by_edid[p] for i in rows for p in i.get("pieces", []) if p in by_edid})
        armors.append({"id": "armor|" + name, "name": name, "group": group, "tabs": tabs, "loose": loose, "by": carriers(rows)})
    order_a = ["Clothing", "Light", "Medium", "Heavy", "Power armor"]
    armors.sort(key=lambda a: order_a.index(a["group"]))

    fired = collections.defaultdict(collections.Counter)
    for g in guns:
        fired[g["round"]][g["group"]] += 1
    by_name = collections.defaultdict(list)
    for k, x in r.items():
        if x["t"] == "AMMO" and x.get("n") and not x["np"]:
            by_name[x["n"]].append(k)
    rounds = []
    known = {i["n"] for i in items if i["kind"] == "ammo"}
    for name, rows in grouped("ammo", "n"):
        base = label_ammo(name)
        more = [n for n in by_name if n not in known and not re.search("Bundle|Core$|Fuse$|Rocket Shell", n) and re.match(re.escape(base) + r"( Round)?[ ,(]", n)]
        top = fired[name].most_common(1)[0][0] if fired[name] else ""
        group = {"Pistols": "Pistol", "Submachine guns": "Pistol", "Shotguns": "Shotgun", "Energy weapons": "Energy", "Heavy and special": "Heavy and special", "": "Heavy and special"}.get(top, "Rifle")
        rounds.append({"id": "ammo|" + name, "name": name, "group": group, "by": carriers(rows),
                       "tabs": [{"name": "Standard" if n == name else re.sub("Round$", "", n[len(base):]).strip(" ,"), "forms": by_name[n]} for n in [name, *sorted(more)] if by_name[n]]})
    order_r = ["Pistol", "Rifle", "Shotgun", "Energy", "Heavy and special"]
    rounds = sorted((x for x in rounds if x["tabs"]), key=lambda x: order_r.index(x["group"]))

    who = collections.defaultdict(lambda: collections.defaultdict(list))
    for k, n in sorted(kills.items()):
        plugin, form = k.split("|")
        who[plugin][n].append(form)
    lines = ["// Made by tools/codex/build.py from the plugins of the mod list. Don't edit: the next run undoes it.", "window.CODEX = {"]
    for key, rows in (("enemies", enemies), ("guns", guns), ("armor", armors), ("ammo", rounds)):
        lines.append(f'"{key}": [\n' + ",\n".join(json.dumps(x, separators=(",", ":")) for x in rows) + "\n],")
    lines.append('"kills": ' + json.dumps({p: {n: " ".join(f) for n, f in x.items()} for p, x in who.items()}, separators=(",", ":")).replace('},"', '},\n"') + "\n};")
    with open(out_file, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print({k: len(v) for k, v in (("enemies", enemies), ("guns", guns), ("armor", armors), ("ammo", rounds), ("NPCs", kills))}, mixed, "mixed lists,", os.path.getsize(out_file), "bytes")


def body(parts):
    """Parts of the body where a hit counts for more or less than usual."""
    named = {}
    for name, times in parts:
        name = {"Body": "Back"}.get(name, name) if times < 1 else name
        if name and times != 1 and re.fullmatch(r"[A-Z][A-Za-z ]+", name) and name not in ("Root", "Camera", "Weapon"):
            named[name] = times
    return sorted(([n, t] for n, t in named.items()), key=lambda x: -x[1])[:5]


if __name__ == "__main__":
    main(*sys.argv[1:5])
