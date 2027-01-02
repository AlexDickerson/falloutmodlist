"""Sorts the guns of the live plugins into families and writes IronMan_GunFamilies.txt.

python build.py <folder with the live plugins and plugins.txt> <game Data folder> <esp.py folder> <output file>

The rules below use the round, the weapon type keywords and the bolt action flag. They get most
guns right; the names under EXCEPTIONS are the ones they get wrong. Guns without a family are printed.
"""
import collections
import re
import struct
import sys

plugins_dir, data_dir, esp_dir, out_path = sys.argv[1:5]
sys.path.insert(0, esp_dir)
import esp  # noqa: E402

FAMILIES = {
    "bolt": "Bolt and lever actions, single shots",
    "semi": "Full-power rifles that reload themselves",
    "assault": "5.56 rifles, AKs and other light rifles",
    "smg": "Submachine guns and pistol-round carbines",
    "shotgun": "Shotguns",
    "lmg": "Light machine guns",
    "pistol": "Pistols and revolvers",
}

FULL_POWER = set("308Caliber 3006Caliber 303Caliber 762x54R 792mm 300Magnum 50Caliber 20mm 280Caliber "
                 "408cheytac 4570 3030Caliber 4440Caliber".split())
LIGHT = set("556 545mm HandmadeRound 300BLK 223Caliber 9x39mm 30Caliber 47mmCaseless".split())
PISTOL = set("10mm 127mm 22Caliber 32Caliber 357Caliber 38Caliber 44 45Caliber 455Caliber 762mmTokarev 9mm".split())
SMALL_FAST = {"46mm", "57mm"}
SHELLS = {"20GaugeShell", "410GaugeShell", "ShotgunShell"}

# By name. Same-named guns from different mods share a line.
EXCEPTIONS = {
    "lmg": """M249 SAW;M244;Red Maker;The Nomad;Greed Machine;Bootlegger;Greased Lightning;Green Meanie;M1918 BAR;
        Huot Automatic Rifle;Bren Mk1;Combat Machine Gun;MG 34;BLOWtorch;Buster;Buzzkill;Cipher;Gold Star;RPK;
        Shoulder Mounted M2;West-Tek B7KOM;Faded Glory;Hot Rodder;Phalanx""",
    "bolt": "PTRD-41;The Headhunter;Lee-Enfield;Pipe Bolt-Action;Accuracy International L115A3;PGW C14 Timberwolf",
    "shotgun": "KS-23",
    "pistol": "FN Five-seveN",
    "assault": "Winchester Model 1907;Trench Cleaner;Hurt Me Plenty;The Long Arm;Ruger Model 44;Valkyrie;"
               "Combat Rifle;Radium Rifle;Ruger 10/22;Insecticide",
    "smg": """HK MP9;PP-19 Bizon;SIG Sauer 12.7mm SMG;Sandman;American 180;Silenced .22 SMG;Calico M100;TEC-22;
        Handmade SMG;Pipe Dream;Scavver's SMG;Tooth and Nail;Skorpion vz. 61;Bloodlust;Ingram MAC-10;
        Anarchist's Annihilator;No Mercy;The Daywalker;PP-91 Kedr;SR-2 Veresk;BIOHAZARD;Fluorite;Vapor;HK UMP;
        Submachine Gun;Colt M1928A1 Thompson;TNP-45 Submachine Gun;Spitfire Carbine;Devastator;Furious Flakker;Commonwealth Carbine;
        Wilkinson Arms Linda;Civil Unrest;Marauder Machine Pistol;M16K;M3 Grease Gun;Enfield MP-45;Fatal Flurry;
        Enforcer Mk2;Prototype PCR;Soviet Submachine Gun;Handmade Assault SMG;Whisper;PPS-43;PPSh-41;CS/LS6;
        HK MP5;HK MP5K;Admiral's Pride;Ashen Skies;BANISHER;DUCAT;MOT;RAZORWIRE;ULTIMATUM;Carl Gustaf m/45;
        Jormungandr;The Fire Breather;Sten Mk II;Suomi KP-31""",
    "": "Microgun;D-38 Shell Launcher;Red Flare;Tenderizer;Electromagnetic Driver",
}
BY_NAME = {n.strip(): fam for fam, names in EXCEPTIONS.items() for n in names.split(";")}

GUN, NOT_PLAYABLE, BOLT = 9, 0x100000, 0x400000


def read_guns():
    plugins, _ = esp.load_order(None, data_dir, None, copy=plugins_dir)
    keywords, ammo, guns = {}, {}, {}
    for p in plugins:
        if p.name == "fallout4.esm" and p.localized:
            esp.load_strings(p, data_dir)
        for sig, form, flags, at, size in p.records(("KYWD", "AMMO", "WEAP")):
            key, seen = p.key(form), {}
            for s, v in esp.subs(p.data(flags, at, size)):
                seen.setdefault(s, v)  # attachments repeat FULL after the gun's own
            editor_id = seen.get("EDID", b"").rstrip(b"\0").decode("latin1")
            if sig == "KYWD":
                keywords[key] = editor_id
            elif sig == "AMMO":
                ammo[key] = editor_id
            elif "DNAM" in seen:
                d, k = seen["DNAM"], seen.get("KWDA", b"")
                name = p.text(seen["FULL"]) if "FULL" in seen else ""
                guns[key] = {
                    "id": editor_id, "name": name or guns.get(key, {}).get("name", ""),
                    "ammo": p.key(struct.unpack_from("<I", d, 0)[0]),
                    "flags": struct.unpack_from("<I", d, 48)[0], "anim": d[54],
                    "keys": [p.key(x) for x in struct.unpack(f"<{len(k) // 4}I", k)],
                }
    for g in guns.values():
        g["ammo"] = re.sub(r"^(IronMan_|Munitions_|DLC0\d_|MAC_)?(Ammo_?)?", "", ammo.get(g["ammo"], ""))
        g["keys"] = {keywords.get(k, "") for k in g["keys"]}
        g["name"] = " ".join(g["name"].replace("|", "/").split()).removeprefix("[Weapon] ")
    return {k: g for k, g in guns.items()
            if g["anim"] == GUN and not g["flags"] & NOT_PLAYABLE and g["ammo"] and g["name"]
            and not g["id"].startswith("Workshop")}


def family(g):
    has = lambda *types: any("WeaponType" + t in g["keys"] for t in types)
    if g["name"] in BY_NAME:
        return BY_NAME[g["name"]]
    round_ = g["ammo"]
    if round_ in SHELLS or has("Shotgun") and round_ in FULL_POWER:
        return "shotgun"
    if has("Minigun", "HeavyGun", "Explosive", "MissileLauncher", "GatlingLaser", "Flamer"):
        return ""
    if has("Pistol") and round_ in FULL_POWER | LIGHT | PISTOL | {"2mmEC"}:
        return "pistol"
    if round_ in PISTOL:
        return "pistol"
    if round_ in SMALL_FAST:
        return "smg"
    if round_ in FULL_POWER | LIGHT:
        return "bolt" if g["flags"] & BOLT else "semi" if round_ in FULL_POWER else "assault"
    return ""


def main():
    guns = read_guns()
    sorted_guns = collections.defaultdict(list)
    for (plugin, form), g in guns.items():
        sorted_guns[family(g)].append((g["name"], plugin, form, g["ammo"]))
    unused = set(BY_NAME) - {g["name"] for g in guns.values()}
    if unused:
        print("exceptions that match no gun:", "; ".join(sorted(unused)))
    print("no family:", "; ".join(sorted(f"{n} ({a})" for n, _, _, a in sorted_guns[""])))
    with open(out_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("# Gun families, made by tools/gun-families/build.py. Read by our script extender plugins.\n"
                "# plugin|form ID in that plugin|family|name. The name is only for the reader.\n"
                "# A gun that isn't listed has no family. Lines for mods that aren't installed are skipped.\n")
        for fam, title in FAMILIES.items():
            f.write(f"\n# {title}\n")
            for name, plugin, form, _ in sorted(sorted_guns[fam], key=lambda x: (x[0].lower(), x[1:])):
                f.write(f"{plugin}|{form:06X}|{fam}|{name}\n")
            print(fam, len(sorted_guns[fam]))


main()
