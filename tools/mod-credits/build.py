"""Writes IronMan_ModCredits.txt: which mod and author each plugin comes from.

python build.py <IronManOutfits.esp> --parts <IronManShared*.esp> ... --sources <sources.tsv> ... [--out <file>]

Reads modlist/mods.csv, modlist/plugins.csv, extra.csv and the gun mods' tables in guns/, and asks the Nexus for each mod's name and author.
Our shared attachments credit the mod their model was made from: sources.tsv says which model that is, and
model-folders.csv which plugin's mod ships it.
Needs no key. The author is what the mod page says, not the author field inside the plugin.
"""
import argparse
import csv
import json
import re
import struct
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUTFITS = ROOT / "tools/outfits"
OUT = ROOT / "f4se/plugins/ui/item-card-info/data/ItemCardInfo/F4SE/Plugins/IronMan_ModCredits.txt"
sys.path.insert(0, str(OUTFITS))
import esp  # noqa: E402

SHORT = 28  # letters that stay readable on the item card

# Author fields that don't separate the names, or were cut off by the Nexus.
AUTHORS = {
    "GhostFc3s BZW MyCart nightfangofwolves": "GhostFc3s, BZW, MyCart, nightfangofwolves",
    "GhostFc3s Nimrout512 MyCart nightfangofwolves": "GhostFc3s, Nimrout512, MyCart, nightfangofwolves",
    "GhostFC3S MYCART BZW": "GhostFC3S, MYCART, BZW",
    "Darkman Nova Soda Spiff Scrivener": "Darkman, Nova, Soda, Spiff, Scrivener",
    "Darkman NovaFinch": "Darkman, NovaFinch",
    "DogtoothCG Unoctium": "DogtoothCG, Unoctium",
    "Vallas - Valerie OhDeer Drifter AbsoluteZero": "Vallas, Valerie, OhDeer, Drifter, AbsoluteZero",
    "Vallas -Valerie and the fellas Drifter Deer HeroicPie-": "Vallas, Valerie and the fellas, Drifter, Deer, HeroicPie",
    "MsValerie-Drifter": "MsValerie, Drifter",
    "FafnyB-Laedenware-GroveZ": "FafnyB, Laedenware, GroveZ",
    "FX0x01 - F34R - Navaro - luchadordev - N": "FX0x01, F34R, Navaro, luchadordev and others",
    "FX0x01 - Ha_ru - Navaro - Net": "FX0x01, Ha_ru, Navaro and others",
}

# Records of our own plugins or the game's that still hold a removed mod's work: plugin, record ID, mod, author.
KEPT = [("Fallout4.esm", 0x5BBA7, "Valentine's Revolver", "Kaseichan")]

# Several mods merged into one MO2 folder that has the ID of only one of them.
MOD_NAMES = {"AssetsTumbajumba": "Tumbajamba's armor mods"}

# our merged plugins: plugin, list of the mods in it, number blocks
MERGED = [("IronManGuns.esp", "guns/gun-mods.tsv", "guns/sources.tsv"),
          ("IronManVisuals.esp", "visuals/visual-mods.tsv", "visuals/sources.tsv")]


def ask_nexus(ids):
    found = {}
    for i in range(0, len(ids), 20):  # the answer never holds more than 20
        mods = ",".join('{gameDomain:"fallout4",modId:%d}' % n for n in ids[i:i + 20])
        query = "{legacyModsByDomain(ids:[%s]){nodes{modId name author uploader{name}}}}" % mods
        request = urllib.request.Request("https://api.nexusmods.com/v2/graphql", json.dumps({"query": query}).encode(),
                                         {"Content-Type": "application/json", "User-Agent": "mod-credits/1.0"})
        for node in json.load(urllib.request.urlopen(request))["data"]["legacyModsByDomain"]["nodes"]:
            found[node["modId"]] = node
    return found


def clean(text):
    return re.sub(r"\s+", " ", text.replace("|", "/")).strip()


def author_of(node):
    name = clean(node["author"] or "")
    if name.lower() in ("", "me"):
        name = clean(node["uploader"]["name"])
    if name in AUTHORS:
        return AUTHORS[name]
    name = re.sub(r"\s+-\s*|\s*-\s+", ", ", name).replace("feat_", "feat.")
    return re.sub(r"(, others?|,? and others?)$", " and others", name)


def shorten(authors):
    """The first names that fit, then "and others"."""
    if len(authors) <= SHORT:
        return authors
    more = authors.endswith(" and others")
    names = [re.sub(r" aka .*", "", n) for n in authors.removesuffix(" and others").split(", ")]
    if len(names) <= 2 and not more:
        return ", ".join(names)
    room = SHORT - len(" and others")
    kept = names[0]
    for name in names[1:]:
        if len(kept) + 2 + len(name) > room:
            break
        kept += ", " + name
    return kept + " and others"


def outfit_sources(path):
    """Outfit record ID -> plugins its models come from."""
    plugin = esp.Plugin(str(path), "IronManOutfits.esp")
    ids = json.load(open(OUTFITS / "ids.json"))
    copies = {}  # a repainted copy of a model is named after the records it was made from
    for name, form in ids["main ARMA"].items():
        name = re.sub(r" slots? [\d,]+", "", name.removeprefix("gear "))
        copies[form] = [m.lower() for m in re.findall(r"(?:^| \+ |(?<=[0-9A-F]{6}) )(.+?):[0-9A-F]{6}", name)]
    names = {form: name for name, form in ids["main ARMO"].items()}
    for _, form, flags, offset, size in plugin.records({"ARMO"}):
        sources = []
        for sig, value in esp.subs(plugin.data(flags, offset, size)):
            if sig == "MODL" and len(value) == 4:
                owner, model = plugin.key(struct.unpack("<I", value)[0])
                sources += copies[model] if owner == plugin.name else [owner]
        yield form & 0xFFFFFF, names[form & 0xFFFFFF], list(dict.fromkeys(sources))


def part_sources(paths, tables):
    """Plugin name, attachment record ID, plugin whose mod its model comes from."""
    made_from = {}
    for table in tables:
        for row in csv.DictReader(open(table, encoding="utf-8"), delimiter="\t"):
            made_from[row["file"].lower()] = row["made from"].lower()
    folders = {r["folder"]: r["plugin"].lower() for r in csv.DictReader(open(HERE / "model-folders.csv", encoding="utf-8"))}
    for path in paths:
        plugin = esp.Plugin(str(path), path.name)
        for _, form, flags, offset, size in plugin.records({"OMOD"}):
            if plugin.key(form)[0] != plugin.name:
                continue  # a change to another mod's attachment, which keeps that mod's credit
            subs = dict(esp.subs(plugin.data(flags, offset, size)))
            model = "meshes/" + subs["MODL"].rstrip(b"\0").decode("cp1252").lower().replace("\\", "/")
            model = made_from.get(model, model)  # a few parts use a mod's own file
            fits = [f for f in folders if model.startswith(f)]
            if not fits:
                sys.exit(f"{path.name} {form & 0xFFFFFF:X}: add the folder of {model} to model-folders.csv")
            yield path.name, form & 0xFFFFFF, folders[max(fits, key=len)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("outfits", type=Path)
    parser.add_argument("--parts", type=Path, nargs="+", required=True)
    parser.add_argument("--sources", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    mods = {r["mod"]: r["nexus_mod_id"] for r in csv.DictReader(open(ROOT / "modlist/mods.csv", encoding="utf-8"))}
    plugins = {}  # lower case name -> (name, mod, Nexus ID)
    for row in csv.DictReader(open(ROOT / "modlist/plugins.csv", encoding="utf-8")):
        if row["mod_enabled"] == "yes":
            plugins[row["plugin"].lower()] = (row["plugin"], row["mod"], int(mods.get(row["mod"]) or 0))
    for row in csv.DictReader(open(HERE / "extra.csv", encoding="utf-8")):
        plugins[row["plugin"].lower()] = (row["plugin"], row["mod"], int(row["nexus_mod_id"] or 0))

    merged = set()  # plugins whose records are in one of our merged plugins
    for _, mod_list, _ in MERGED:
        for row in csv.DictReader(open(ROOT / mod_list, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
            for name in row["plugins"].split(" | "):
                merged.add(name.lower())
                plugins[name.lower()] = (name, row["mod"], int(row["nexus_mod_id"]))

    nexus = ask_nexus(sorted({n for _, _, n in plugins.values() if n}))
    credits, without = {}, []
    for low, (name, mod, number) in sorted(plugins.items()):
        if number in nexus:
            node = nexus[number]
            title = MOD_NAMES.get(mod) or re.sub(r"^-+ ?DEFUNCT ?-+ ?| - DELETED$", "", clean(node["name"]))
            credits[low] = (name, title, author_of(node))
        else:
            without.append(f"{name} ({mod})")

    lines = ["# Which mod and author an item comes from. Made by tools/mod-credits/build.py, don't edit by hand.",
             "# plugin|* or record ID|mod|author|short author, for the item card"]
    for low, (name, mod, author) in credits.items():
        if low in merged:
            continue
        lines.append(f"{name}|*|{mod}|{author}|{shorten(author)}")
    for plugin, _, blocks in MERGED:
        for row in csv.DictReader(open(ROOT / blocks, encoding="utf-8"), delimiter="\t"):
            low = row["plugin"].lower()
            if low in merged and low in credits:
                _, mod, author = credits[low]
                numbers = "-".join(f"{int(n, 16):X}" for n in row["numbers"].split("-"))
                lines.append(f"{plugin}|{numbers}|{mod}|{author}|{shorten(author)}")
    for name, form, mod, author in KEPT:
        lines.append(f"{name}|{form:X}|{mod}|{author}|{shorten(author)}")
    own = 0
    base = {n.lower() for n in esp.BASE}
    for form, outfit, sources in outfit_sources(args.outfits):
        makers = [credits[s] for s in sources if s not in base]  # an error here means a mod has no author yet
        if makers:
            mod = ", ".join(dict.fromkeys(m[1] for m in makers))
            author = ", ".join(dict.fromkeys(m[2] for m in makers))
            lines.append(f"IronManOutfits.esp|{form:X}|{mod}|{author}|{shorten(author)}")
            own += 1
    parts = 0
    for name, form, source in part_sources(args.parts, args.sources):
        _, mod, author = credits[source]
        lines.append(f"{name}|{form:X}|{mod}|{author}|{shorten(author)}")
        parts += 1
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(credits)} plugins, {own} outfits, {parts} attachments")
    print("No Nexus mod, so no credit:", "; ".join(without))


if __name__ == "__main__":
    main()
