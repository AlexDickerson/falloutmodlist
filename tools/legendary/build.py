"""IronManNoLegendaries.esp: takes the legendary mechanic out of the game.

    python -B build.py --snapshot <_live-plugins> --data <game Data> --out <folder> [--with <new plugin> ...]

Every record is copied from the version that wins now, so this plugin loads after them and is rebuilt when they change.
- Parts in a legendary slot keep only what is seen or names the gun; other parts lose only their legendary share.
- No part marked legendary (the star), none adds FeaturedItem (the forced inspect view).
- Chances to turn legendary or drop a legendary are 0, and the lists of legendary enemies hold the normal ones.
- Parts in aligned-parts.txt lose what lifted a named gun above its normal version; quarantined guns are taken from people who carry them.
- The effects themselves (ENCH, MGEF, PERK) are not touched, so any of them can be given to a gun again.
Nothing is deleted: parts keep their editor IDs, so quests and scripts that hand one out still work.
"""
import argparse, collections, hashlib, json, os, re

import plugins as P
from plugins import WEAPON as W, ARMOR as A, FEATURED, MASTER, prop

ME = "IronManNoLegendaries.esp"
F = lambda n: (MASTER, n)
LEGENDARY_FLAG, CONSTANT = 0x10, 0x40
KEY_LEGENDARY, CHANCE = F(0x1CF26C), F(0x16556E)
SLOTS = {F(0x1E32C8), ("aquila.esp", 0x857), ("reaper.esp", 0x54), ("factor.esp", 0x8CA), ("officersrevolver.esp", 0x832)}
DROP_CHANCES = [F(0x03F1E4), F(0x05F430), F(0x240103), F(0x240102), F(0x247555)]
UNSCRAPPABLE = F(0x1CC46A)
# legendary versions of the armor piercing, limb damage and cheaper VATS stats
PIERCE = F(0x097341)
STATS = {PIERCE, F(0x1EF5D9), F(0x1F1D63), F(0x1F57E5), F(0x1F579E)}
BULLETS = {F(0x1E73BA), F(0x1B88D4)}       # explosive and incendiary bullets
LOOK_W = {W[n] for n in "MaterialSwaps ColorRemappingIndex AttackSound AttackSound2D AttackLoop AttackFailSound IdleSound EquipSound "
          "UnEquipSound FastEquipSound IsNonPlayable IsPlayerOnly ZoomDataOverlay".split()}
LOOK_A = {A[n] for n in "MaterialSwaps ColorRemappingIndex AddonIndex BodyPart".split()}
CALIBER = {W[n] for n in "Ammo NPCAmmoList OverrideProjectile ImpactDataSet CritEffect AmmoCapacity DamageTypeValues NumProjectiles".split()}

# In a legendary slot, but not a legendary effect: only the star and the forced view go.
WHOLE = {("dlcnukaworld.esm", 0x04703C),   # Overboss Tesla Coils, the power armor's own part
         ("dlcnukaworld.esm", 0x035E72),   # makes an item unplayable
         ("cwauto5.esp", 0x74)}            # The Inquisitor fires gamma rounds through this part
# Legendary effects inside ordinary parts that carry neither the mark nor the keyword.
HIDDEN = {("attachpack.esp", 0x004C5E), ("attachpack.esp", 0x0388FC), ("alphacccamike14.esp", 0x86B), ("bo24coslo.esp", 0x952),
          ("cross_coa.esl", 0x8F0), ("cross_vertibirdflightsuit.esl", 0x8F0), ("d50ae.esp", 0x92E), ("d50ae.esp", 0x92F), ("d50ae.esp", 0x930),
          ("g11.esp", 0x8F4), ("iw_nv4.esp", 0x90), ("iw_nv4.esp", 0xF4), ("iw_nv4.esp", 0x10D), ("iw_nv4.esp", 0x125), ("iw_nv4.esp", 0x138),
          ("m1garand.esp", 0x817), ("[cod]sig-family.esp", 0x2B)}
# Named legendary, but it is how the part works: explosive barrels, special rounds, poison on a poisoned blade. Ammunition and perk kits
# built as parts were already taken out of the game and wait for a decision of their own.
WORKING = re.compile(r"(?i)^(00CWmod_melee_ScrewdriverShiv_Poisoned|00M_mod_head_Makeshift(Mace_Flaming|Axe_Deathclaw)|00Dakmod_1887_Ammo_PulseSlug|"
                     r"mod_PayloadRifle_Barrel(Sticky|50MG)_\w+|ColtBeretta_Muzzle_Bio|_mod_mgp_Module2|_MR_mod_(Barrel_G_SS|mag_HE))$")
ROUNDS = re.compile(r"(?i)ammun?i?|perk|\[kit\]|hollow point|\[ammo|bullet|22ammo")
# The normal list for legendary lists whose name doesn't lead to one.
NORMAL = {"LCharSuperMutantAllLegendary": "LCharSuperMutantAllRanged", "DLC01_LCharRaiderLegendary": "LCharRaider", "DLC04_LCharRaiderLegendary": "LCharRaider"}
# People used directly in their legendary version, not through a list.
PEOPLE = {F(0x184752): "Raider Scavver", F(0x16CA41): "Radroach", F(0x2499C4): "Radroach",
          ("dlccoast.esm", 0x014456): "Enraged Fog Crawler", ("dlccoast.esm", 0x00F10B): "Mirelurk Queen"}
# What stays of a part's description when its effect goes: the author's own words, never new ones. Quoted lines always stay.
WORDS = {"mod_Custom_LightInDarkness": "And the light shineth in darkness and the darkness comprehended it not",
         "mod_WattzLaserGun_Paint_Brotherhood": "Custom Brotherhood paint that was made by Paladin Brandis.",
         "mod_WattzLaserGun_Paint_America": "Previously belonged to unnamed patriot, it was deactivated and left in Jamaica Plain for future generations.",
         "mod_M1Garand_ThisMachine_Legendary": "You can hide, but you can't run from capitalism!",
         "mod_D50AE_Material_Gold": "Gold.", "mod_D50AE_Material_Hardened": "Case Hardened.", "mod_D50AE_Material_Painted": "Painted Black."}

# Quarantined guns (out of the game's sources, records stay) that somebody carries: person, {what goes: what they get instead}.
CARRIED = {("tumba_gunner_collection.esp", 0xA59): {   # a Gunner boss with the D-38 Shell Launcher and its rocket shells
    ("tumba_gunner_collection.esp", 0x948): ("cwauto5.esp", 0xAC9), ("tumba_gunner_collection.esp", 0xA98): F(0x06738A)}}


def aligned():
    """{part: (editor ID, properties that go, text cut from the description)}"""
    out = {}
    for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "aligned-parts.txt"), encoding="utf-8"):
        if l.strip() and l[0] != "#":
            part, edid, gone, cut = [x.strip() for x in l.split("|")]
            out[part.rsplit(":", 1)[0], int(part.rsplit(":", 1)[1], 16)] = edid, gone.split(), [c.strip() for c in cut.split(" ; ") if c.strip()]
    return out


# Armor penetration is what these rounds are for (or, on the hollow point, what they give up), so it stays with them.
PIERCING = {("hkm23.esp", 0x72), ("alphacccamike14.esp", 0x86B), ("combinedarmsexpack.esp", 0x9366)}
# Wattz paints that also color the beam: the color is a look and stays, the effect and its extra damage go.
BEAM = {("wattz3000mkii.esp", 0x78), ("wattz3000mkii.esp", 0xE5)}


# Sentences about an effect, cut out of the text of parts that keep the rest of their description.
CUT = re.compile(r"(?i)(plated armor has a )?chance to reflect damage|refills faster reloads, ap on crts|refills ap on crts|"
                 r"refills faster reloads, ?|(?<!refills )fast(er)? reloads,?|ap on crts|slow (down )?time (on low health|when health is low)[,.]?|"
                 r"damage delt to limbs is increased by 25%|70% more damage against robots\.?|\bRefills,? (?=increase|$)")


def words(edid, text, rest=False):
    assert WORDS.get(edid, "") in text, edid
    if rest and edid not in WORDS:
        return re.sub(r"[ \t]+", " ", CUT.sub("", text)).strip(" ,")
    return WORDS.get(edid) or " ".join(re.findall(r'"[^"]+"', text))


def rules(r, m, names, name):
    """Kept properties of a part, and whether an effect went. None: leave the part alone."""
    weapon = m.form not in ("ARMO",)
    E, look = (W, LOOK_W) if weapon else (A, LOOK_A)
    rows = [prop(r, x) for x in m.props]
    named = lambda k: names.get(k, "") if k else ""
    keyword = lambda q: q[0] == E["Keywords"] and re.search(r"(?<!dn_)HasLegendary", named(q[2]))
    enchanted = lambda q: q[0] == E["Enchantments"] and re.search("legend", named(q[2]), re.I)
    featured = lambda q: q[0] == E["Keywords"] and q[2] == FEATURED
    slot, flagged = m.point in SLOTS, bool(r.flags & LEGENDARY_FLAG)
    if not (slot or flagged or r.key in HIDDEN or any(featured(q) for q in rows)):
        if not any(keyword(q) or enchanted(q) for q in rows) or WORKING.match(r.edid) or \
                ROUNDS.search("%s %s %s" % (r.edid, name, named(m.point))):
            return None
    keep = []
    effect = any(keyword(q) or enchanted(q) for q in rows) or r.key in HIDDEN
    if slot and r.key not in WHOLE:
        generic = re.match(r"(?i)(dlc03_)?mod_Legendary_", r.edid) and r.key[0].endswith(".esm")
        caliber = weapon and any(q[0] == W["Ammo"] for q in rows)
        for x, q in zip(m.props, rows):
            beam = r.key in BEAM and q[0] in (W["ImpactDataSet"], W["OverrideProjectile"])
            if q[0] in look or caliber and q[0] in CALIBER or beam:
                keep.append(x)
            elif caliber and q[0] == W["AttackDamage"] and q[1] == 0:
                keep.append(x)
            elif q[0] == E["Keywords"] and not keyword(q) and not featured(q) and q[2] is not None and not (generic and q[2] == UNSCRAPPABLE):
                keep.append(x)
        gone = [q for x, q in zip(m.props, rows) if x not in keep]
        effect = any(q[0] not in (E["Value"], E["Weight"]) and not featured(q) and q[2] != UNSCRAPPABLE for q in gone)
        return keep, effect
    if r.key in WHOLE:
        return [x for x, q in zip(m.props, rows) if not featured(q)], False
    marks = " ".join(named(q[2]) for q in rows)
    for x, q in zip(m.props, rows):
        crit = weapon and q[0] in (W["CriticalChargeBonus"], W["CriticalDamageMult"]) and ("_Criticals" in marks or r.key in HIDDEN)
        vats = weapon and q[0] == W["AttackActionPointCost"] and q[3] < 0 and "VATSGun" in marks
        stat = effect and q[0] == E["ActorValues"] and q[2] in STATS and not (r.key in PIERCING and q[2] == PIERCE)
        bullet = weapon and q[0] == W["OverrideProjectile"] and q[2] in BULLETS
        endless = weapon and flagged and q[0] == W["AmmoCapacity"] and q[1] == 0 and q[3] == 0
        pierce = effect and q[0] == E["Enchantments"] and (r.key in HIDDEN or "enchModArmorPenetration" == named(q[2]) and "ArmorPenetrating" in marks)
        if keyword(q) or enchanted(q) or featured(q) or crit or vats or stat or bullet or endless or pierce:
            effect |= bool(bullet or endless)
            continue
        keep.append(x)
    return keep, effect


def bonus(r, m, names, plan, extra):
    """A part from aligned-parts.txt: what rules() leaves, less the named properties. Each must be there."""
    edid, gone, _ = extra
    assert r.edid == edid, (r.edid, edid)
    keep, hit = [], set()
    for x in (plan[0] if plan else m.props):
        q = prop(r, x)
        name = next(n for n, i in W.items() if i == q[0])
        stat = "%s=%s:%06X" % (name, *q[2]) if q[2] else ""
        word = "%s=%s:%s" % (name, q[2][0], names.get(q[2], "")) if q[2] else ""
        found = {name, stat, word} & set(gone)
        if found and (q[2] or q[0] == W["CriticalDamageMult"]):
            hit |= found
        else:
            keep.append(x)
    assert hit == set(gone), (edid, set(gone) - hit)
    return keep, True


def shorter(text, cuts):
    """The description without what was said about a bonus"""
    if cuts == ["="]:
        return ""
    text = re.sub(r"\s+", " ", text)
    for c in cuts:
        assert c in text, (c, text)
        text = text.replace(c, "")
    return re.sub(r" +", " ", text).strip()


def main():
    ap = argparse.ArgumentParser()
    for n in ("snapshot", "data", "out"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--with", dest="extra", action="append", default=[])
    ap.add_argument("--held", default="", help="plugins whose guns are changed in their own build, comma separated")
    a = ap.parse_args()
    load = P.Load(a.snapshot, a.data, a.extra)
    # Gun names are rebuilt from this plugin and load after it: reading them would drop a record they already got from us,
    # and their next rebuild would bring the forced inspect view back.
    load.plugins = [p for p in load.plugins if p.name != ME.lower() and not p.name.startswith("ironmangunnames")]
    load.rank = {p.name: i for i, p in enumerate(load.plugins)}
    won = load.winners({"OMOD", "GLOB", "LVLN", "LVLI", "NPC_", "WEAP", "KYWD", "ENCH", "SPEL", "GMST"})
    names = {k: r.edid for k, r in won.items() if r.sig in ("KYWD", "ENCH", "SPEL", "OMOD")}
    w, out, log = P.Writer(load), collections.defaultdict(list), []
    say = lambda *x: log.append("\t".join(str(v) for v in x))
    label = lambda k: "%s:%06X" % k

    # a part of a mod that has left the list needs no change
    textless, align = set(), {k: v for k, v in aligned().items() if k[0] in load.rank}
    for k, r in won.items():
        if r.sig != "OMOD":
            continue
        m = P.Mod(r)
        try:
            title = load.text(r.plugin, r.get("FULL"), "FULL") if r.get("FULL") else ""
        except LookupError as e:   # fine for parts that stay as they are; copying a part stops at the same error
            title, textless = "", textless | {str(e)}
        plan = rules(r, m, names, title)
        extra = align.pop(k, None)
        if extra:
            plan = bonus(r, m, names, plan, extra)
        if plan is None or plan[0] == m.props and not r.flags & LEGENDARY_FLAG and not plan[1]:
            continue
        keep, effect = plan
        about = r.get("DESC")
        change = {"DATA": keep}
        if effect and about is not None:
            about = load.text(r.plugin, about, "DESC")
            told = shorter(about, extra[2]) if extra else \
                words(r.edid, about, m.point not in SLOTS and not r.flags & LEGENDARY_FLAG and r.key not in HIDDEN)
            change["DESC"] = told.encode("cp1252") + b"\0"
        gone = [x for x in m.props if x not in keep]
        show = lambda x: (lambda q: next(n for n, i in (A if m.form == "ARMO" else W).items() if i == q[0]) + "=*+"[q[1]] +
                          (names.get(q[2]) or label(q[2]) if q[2] else "%g" % q[3]))(prop(r, x))
        say("PART", label(k), r.edid, r.plugin.display, title,
            "star" if r.flags & LEGENDARY_FLAG else "", "gone: " + "; ".join(map(show, gone)), "kept: " + "; ".join(map(show, keep)),
            "text: %s -> %s" % (re.sub(r"\s+", " ", about), told) if "DESC" in change else "")
        out["OMOD"].append((r, r.flags & ~LEGENDARY_FLAG, lambda r=r, c=change: w.copy(r, c)))

    assert not align, ("parts to align that aren't in the list", align)

    for k in DROP_CHANCES + [CHANCE]:
        r = won[k]
        assert r.sig == "GLOB"
        fields = [(s, bytes(4) if s == "FLTV" else d) for s, d in r.fields]
        say("CHANCE", label(k), r.edid, P.struct.unpack("<f", r.get("FLTV"))[0], "-> 0")
        out["GLOB"].append((r, r.flags | CONSTANT, lambda f=fields: f))
    for k, r in won.items():
        if r.sig == "GMST" and r.edid.startswith("fDiffMultLegendary") and r.get("DATA") != bytes(4):
            say("SETTING", label(k), r.edid, r.plugin.display, "-> 0")
            out["GMST"].append((r, r.flags, lambda r=r: [(s, bytes(4) if s == "DATA" else d) for s, d in r.fields]))

    lists = {r.edid: r for r in won.values() if r.sig == "LVLN"}
    normal = collections.defaultdict(collections.Counter)
    for r in won.values():
        if r.sig == "NPC_" and r.get("LTPT") and r.get("TPLT"):
            t = won.get(r.ref(r.get("TPLT")))
            if t and t.sig == "LVLN":
                normal[r.ref(r.get("LTPT"))][t.edid] += 1
    for name, r in lists.items():
        if not re.search("legend", name, re.I) or re.search("no_?legend", name, re.I):
            continue
        plain = re.sub(r"_?(Ambush)?_?Legendary", "", name)
        plain = plain if plain in lists and plain != name else NORMAL.get(name) or next(iter(dict(normal[r.key].most_common(1))), None)
        if not plain:
            say("ENEMIES LEFT, only used by other legendary lists", label(r.key), name, r.plugin.display)
            continue
        t = lists[plain]
        assert t is not r and not re.search("legend", plain, re.I), name
        say("ENEMIES", label(r.key), name, r.plugin.display, "-> " + plain)

        def make(r=r, t=t):
            f = [(s, d) for s, d in r.fields if s in ("EDID", "OBND", "LVLD", "LVLM", "LVLF")]
            f = [(s, bytes(len(d)) if s == "LVLD" else d) for s, d in f]
            return f + [("LLCT", b"\1"), ("LVLO", P.struct.pack("<HH", 1, 0) + w.put(t.key) + P.struct.pack("<HBB", 1, 0, 0))]
        out["LVLN"].append((r, r.flags, make))

    for k, name in PEOPLE.items():
        r = won[k]
        old = load.text(r.plugin, r.get("FULL"), "FULL")
        assert old == "Legendary " + name, (label(k), old)
        kw = [x for x in r.refs("KWDA") if x != KEY_LEGENDARY]
        spells = [r.ref(d) for s, d in r.fields if s == "SPLO"]
        stay = [x for x in spells if not re.search("legend", names.get(x, ""), re.I)]
        say("PERSON", label(k), r.edid, r.plugin.display, old, "->", name, "abilities gone:", [names.get(x) for x in spells if x not in stay],
            "kept:", [names.get(x) for x in stay])

        def make(r=r, name=name, kw=kw, stay=stay):
            f = w.copy(r, {"FULL": name.encode() + b"\0", "KSIZ": P.p32(len(kw)), "KWDA": b"".join(map(w.put, kw)), "SPCT": P.p32(len(stay)) if stay else None})
            gone = [r.ref(d) for s, d in r.fields if s == "SPLO"]
            result, i = [], 0
            for s, d in f:
                if s == "SPLO":
                    i += 1
                    if gone[i - 1] not in stay:
                        continue
                result.append((s, d))
            return result
        out["NPC_"].append((r, r.flags, make))

    for person, swap in CARRIED.items():
        r = won[person]
        items = [r.ref(d[:4]) for s, d in r.fields if s == "CNTO"]
        assert all(items.count(old) == 1 and won[old].sig == won[new].sig for old, new in swap.items()), (r.edid, items)
        say("CARRIED", label(person), r.edid, r.plugin.display, *["%s -> %s" % (won[o].edid, won[n].edid) for o, n in swap.items()],
            "also carries: " + ", ".join(won[k].edid if k in won else label(k) for k in items if k not in swap))

        def make(r=r, swap=swap):
            f = w.copy(r)
            assert [s for s, _ in f] == [s for s, _ in r.fields]
            return [(s, w.put(swap[r.ref(d[:4])]) + d[4:]) if s == "CNTO" and r.ref(d[:4]) in swap else (s, new)
                    for (s, new), (_, d) in zip(f, r.fields)]
        out["NPC_"].append((r, r.flags, make))

    held = set(a.held.lower().split(",")) if a.held else {"weaponbalance.esp", "ironmangunbuilds.esp", "geartestbuilds.esp"}
    later = []
    for k, r in won.items():
        if r.sig == "WEAP" and FEATURED in r.refs("KWDA") and k != F(0x065DEC):   # not the homing beacon, a quest item
            if r.plugin.name in held:
                later.append(k)
                say("GUN LATER", label(k), r.edid, r.plugin.display)
                continue
            if r.flags & 4:
                say("GUN SKIPPED, not playable", label(k), r.edid, r.plugin.display)
                continue
            kw = [x for x in r.refs("KWDA") if x != FEATURED]
            say("GUN", label(k), r.edid, r.plugin.display)
            out["WEAP"].append((r, r.flags, lambda r=r, kw=kw: w.copy(r, {"KSIZ": P.p32(len(kw)), "KWDA": b"".join(map(w.put, kw))})))

    data, masters = P.plugin_bytes(w, out, "Claude for Alex", "Takes out legendary weapons, armor and enemies. Built by tools/legendary.")
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, ME), "wb") as f:
        f.write(data)
    sources = sorted({r.plugin.name for rows in out.values() for r, _, _ in rows}, key=load.rank.get)
    with open(os.path.join(a.out, "changes.tsv"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    with open(os.path.join(a.out, "built-from.txt"), "w", encoding="utf-8") as f:
        for n in sources:
            p = load.plugins[load.rank[n]]
            f.write("%s  %s\n" % (hashlib.md5(open(p.path, "rb").read()).hexdigest(), p.display))
    print(ME, hashlib.md5(data).hexdigest(), len(data), "bytes,", len(masters), "masters,", {k: len(v) for k, v in out.items()})
    print("last source in the load order:", sources[-1], "| guns left to the gun build:", len(later), "| missing plugins:", load.missing, "| names not read:", sorted(textless))


if __name__ == "__main__":
    main()
