"""What our own plugins change, each looked at once in the running game: recipes, explosions, survival rules, enemy stats, game
settings, power armor, loadouts, electric and fire damage, and guns that load round by round.

python check.py --file extra/installed.py --list {} ...

What is expected comes from the plugins of the list that this copy of the game runs, read when the check starts. Nothing is
written to them. The two checks of the stations need our panels, so don't use --no-ui for those.

Not covered:
- The Brotherhood armor bench. Its recipes need the keyword Tumba_WorkbenchBOS_Keyword, and no furniture in the list has it, so
  there is no bench to open. recipes-chemistry says so if that changes.
- uSPECIALPoints and fSprintActionPointsDrainMult. Derived Stats writes them after the plugins, see its README."""
import contextlib
import functools
import json
import re
import statistics
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parent, HERE.parents[2] / "outfits", HERE.parents[2] / "game-slots"):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
import esp
import own_list
import weapon_bench as wb
from checks import HEAVY, JUMPSUIT, M4, Wrong, check, replaced, settings, wrong_item
from power_armor_guns import POWER_ARMOR, SUIT, ZEKE, ask, in_suit, wears_suit
from session import HOME, OPEN, CantTell

BASE_GAME = "fallout4.esm"
broken = set()      # the faults that are on


@contextlib.contextmanager
def _fault(name):
    broken.add(name)
    try:
        yield
    finally:
        broken.discard(name)


def fault(name):
    return lambda game, kit: _fault(name)


# ---------------------------------------------------------------- the plugins of this list
def text(raw):
    return raw.rstrip(b"\0").decode("cp1252", "replace")


class Data:
    """The records of the list, by (plugin that made it, number)."""

    def __init__(self, base, game_data, profile, changes):
        layers, listed = own_list.compose(base, base / "profiles" / profile, changes)
        where = {}
        for folder in [base / "overwrite", *reversed(layers), game_data]:
            if folder.is_dir():
                for file in folder.iterdir():
                    if file.suffix.lower() in own_list.PLUGINS:
                        where.setdefault(file.name.lower(), file)
        names = list(esp.BASE)
        extra = game_data.parent / "Fallout4.ccc"
        if extra.exists():
            names += esp.lines(extra)
        names += [line[1:] for line in listed.splitlines() if line.startswith("*")]
        names = [n for n in dict.fromkeys(n.strip().lower() for n in names) if n in where]
        self.plugins = sorted((esp.Plugin(str(where[n]), where[n].name) for n in names), key=lambda p: not p.esm)
        self.by_name = {p.name: p for p in self.plugins}
        self.first = {}         # what the numbers of a plugin's forms start with in the game
        full = light = 0
        for p in self.plugins:
            if p.light:
                self.first[0xFE000 | light] = p.name
                light += 1
            else:
                self.first[full] = p.name
                full += 1

    def __getitem__(self, name):
        if name.lower() not in self.by_name:
            raise CantTell(f"{name} is not in this list")
        return self.by_name[name.lower()]

    @functools.cached_property
    def _indexes(self):
        return {}

    def all(self, sig):
        """{key: the last plugin that has the record, and the record}"""
        if sig not in self._indexes:
            self._indexes[sig] = {p.key(r[1]): (p, r) for p in self.plugins for r in p.records({sig})}
        return self._indexes[sig]

    def fields(self, sig, key):
        """The plugin that wins and its fields, as a list, because some come several times."""
        if key not in self.all(sig):
            raise CantTell(f"{key[0]} {key[1]:06X} is no {sig} in this list")
        p, r = self.all(sig)[key]
        return p, list(esp.subs(p.data(*r[2:])))

    def key(self, form):
        """What a number from the game stands for."""
        number = int(form, 16)
        light = number >> 24 == 0xFE
        return self.first.get(number >> 12 if light else number >> 24), number & (0xFFF if light else 0xFFFFFF)

    def name(self, sig, key):
        return text(dict(self.fields(sig, key)[1]).get("EDID", b""))

    def keywords(self, sig, key):
        p, found = self.fields(sig, key)
        return {k for name, b in found if name == "KWDA" for k in refs(p, b)}

    def named(self, sig, name):
        return next(k for k in self.all(sig) if self.name(sig, k) == name)


def refs(plugin, raw, start=0, step=4):
    return [plugin.key(struct.unpack_from("<I", raw, i)[0]) for i in range(start, len(raw) - 3, step)]


@functools.lru_cache(1)
def _data(base, game_data, profile, changes, version):
    return Data(Path(base), Path(game_data), profile, json.loads(changes))


def data(game):
    c = game.slots.c
    return _data(str(Path(c["manager"]).parent), str(Path(c["loader"]).parent / "Data"), c["profile"], json.dumps(game.slots.changes or {}), game.slots.installed()["version"])


def number(form):
    """(plugin, "0758AF") as the checks write it, as a key."""
    return form[0].lower(), int(form[1], 16)


def written(key):
    return key[0], f"{key[1]:06X}"


# ---------------------------------------------------------------- people
@contextlib.contextmanager
def alone(game):
    """The people of the room are away and nobody thinks, so that what is placed stands still and gets nobody else's shots."""
    game.ready(OPEN)
    others = [a["id"] for a in game.actors() if not a["dead"]]
    before = {a["id"] for a in game.actors()}
    game.run(*(f"{a}.disable" for a in others), "tcai", "player.modav health 20000", "!wait 1")
    try:
        yield
    finally:
        new = [a["id"] for a in game.actors() if a["id"] not in before]
        game.run(*(f"{a}.disable" for a in new), "tcai", "player.modav health -20000", "player.resethealth", *(f"{a}.enable" for a in others), "!wait 2")


def place(game, base, wait=2):
    before = {a["id"] for a in game.actors()}
    game.run(f"player.placeatme {game.form(*base)} 1", f"!wait {wait}")
    new = [a["id"] for a in game.actors() if a["id"] not in before]
    if len(new) != 1:
        raise CantTell(f"{len(new)} people appeared instead of one")
    return new[0]


def bare(game, who, health=None):
    """Takes everything off. Only taking it off first takes its armor away too."""
    game.run(f"{who}.unequipall", "!wait 1.5", f"{who}.removeallitems", *([f"{who}.setav health {health}"] if health else []), "!wait 1")


def dressed(game, base, armor, health):
    who = place(game, base)
    bare(game, who, health)
    form = game.form(*armor)
    game.run(f"{who}.additem {form} 1", f"{who}.equipitem {form}", "!wait 2")
    if not re.search(rf"\({form}\)\s+- Worn", game.run(f"{who}.showinventory")[0]):
        raise CantTell(f"{who} doesn't wear {form}")
    return who


def value(game, who, stat):
    """Of somebody's stat. The game answers with the command's long name, and prints conditions of people nearby in between."""
    found = re.findall(rf"(?im)^getactorvalue: {stat} >>\s*(-?[\d.]+)", game.run(f"{who}.getav {stat}")[0])
    if not found:
        raise CantTell(f"no answer to {who}.getav {stat}")
    return float(found[-1])


def carried(game, who):
    """[(kind, key, how many, worn)] of what somebody has."""
    d, found = data(game), []
    for count, form, rest in re.findall(r"(?m)^(\d+) - .*?\(([0-9A-F]{8})\)(.*)$", game.run(f"{who}.showinventory")[0]):
        key = d.key(form)
        kind = next((s for s in ("WEAP", "ARMO", "AMMO") if key in d.all(s)), "")
        found.append((kind, key, int(count), "Worn" in rest))
    return found


# ---------------------------------------------------------------- 1. recipes
@functools.lru_cache(1)
def recipes(d):
    """What is made by the recipes that IronManRecipes.esp took from the chemistry station, less what another one there still makes."""
    mine = d["IronManRecipes.esp"]
    station = d.named("KYWD", "WorkbenchChemlab")
    kept = set()

    def of(plugin, record):
        f = dict(esp.subs(plugin.data(*record[2:])))
        bench = refs(plugin, f["BNAM"][:4])[0] if "BNAM" in f else None
        return bench, refs(plugin, f["CNAM"][:4])[0] if "CNAM" in f else None
    for plugin, record in d.all("COBJ").values():
        bench, item = of(plugin, record)
        if bench == station and item:
            kept.add(item)
    ours, gone = {mine.key(r[1]): of(mine, r) for r in mine.records({"COBJ"})}, set()
    for plugin in d.plugins:
        if plugin is mine:
            break
        for record in plugin.records({"COBJ"}):
            if (key := plugin.key(record[1])) in ours and of(plugin, record)[0] == station and ours[key][1]:
                gone.add(ours[key][1])
    return gone - kept, kept


@check("recipes-chemistry", pc=True, fault=fault("recipes"))
def chemistry(game, kit):
    import stations
    d = data(game)
    gone, kept = recipes(d)
    if "recipes" in broken:         # as if the grenades, which stay, had been taken out too
        gone = gone | {k for k in kept if "grenade" in (d.name("WEAP", k).lower() if k in d.all("WEAP") else "")}
    bench = d.named("KYWD", "Tumba_WorkbenchBOS_Keyword") if "tumba_bos_armor_collection.esp" in d.by_name else None
    if bench and any(bench in d.keywords("FURN", k) for k in d.all("FURN")):
        raise CantTell("there is a Brotherhood armor bench now, which this check doesn't open")
    stations.stock(game)
    offered = {}
    with stations.station(game, "chemistry"):
        for kind in range(len(wb.page(game)["slots"])):
            wb.step(game, wb.page(game)["slot"], kind)
            now = wb.page(game)
            if now["slot"] != kind or len(now["mods"]) != now["slots"][kind]["count"]:
                raise CantTell(f"the page is at kind {now['slot']} instead of {kind}, with {len(now['mods'])} recipes")
            offered |= {d.key(f"{m['id']:08X}"): m["name"] for m in now["mods"]}
    if len(set(offered) & kept) < 50:
        raise CantTell(f"the page offers only {len(offered)} things, so it wasn't read right")
    if wrong := sorted(offered[k] for k in set(offered) & gone):
        raise Wrong(f"The chemistry station still offers {len(wrong)} of the {len(gone)} removed things: {', '.join(wrong[:6])}.")
    return f"The chemistry station offers {len(offered)} things, and none of the {len(gone)} guns and clothes that were taken out."


T60 = "140C3D 140C3F 140C42 140C45 140C49".split()      # both arms and legs, and the chest
STATION = "GearTest.esp", "000B6B"          # the room's power armor station, at -950, 350


@check("recipes-power-armor-repair", pc=True, last=True, fault=fault("repair"))
def repair(game, kit):
    """Wears a T-60, breaks a piece of it with explosions, and repairs that at the station."""
    suit, blast = game.form(*SUIT), game.form("Fallout4.esm", "0E574F")
    game.run("player.unequipall", "player.removeallitems", *(f"player.additem {game.form('Fallout4.esm', s)} 50" for s in wb.SCRAP), "!wait 1")
    game.run(f"{suit}.enable", "!wait 1", *(f"{suit}.additem {game.form('Fallout4.esm', p)} 1" for p in T60), "!wait 1")
    game.run("player.modav health 20000")
    try:
        with in_suit(game):
            for _ in range(10):
                game.run(f"player.placeatme {blast} 1", "!wait 1")
                worn = [k for kind, k, _, on in carried(game, "player") if on and k[1] in {int(p, 16) for p in T60}]
                if len(worn) < len(T60):
                    break
            else:
                raise CantTell("no piece of the suit broke")
        game.run(f"{suit}.enable", f"{suit}.setpos x -950", f"{suit}.setpos y 420", "!wait 1", "player.setpos x -950", "player.setpos y 230", "player.setangle z 0", "!wait 1.5")
        since = len(wb.said(game))
        game.run(f"{game.form(*STATION)}.activate player", "!wait 6")
        if "PowerArmorModMenu" not in game.state()["menus"] or "bench: sent" not in wb.said(game, since):
            raise CantTell(f"the power armor station didn't open, only {game.state()['menus']}")
        try:
            pieces = wb.page(game)["guns"]
            at = next((i for i, g in enumerate(pieces) if g["health"] <= 0), None)
            if at is None:
                raise CantTell(f"the station shows no broken piece: {pieces}")
            move = at - wb.page(game)["gun"]           # the page doesn't always open on the first piece
            wb.rig().keys(game, *([wb.RIGHT] * move if move > 0 else [wb.LEFT] * -move))
            game.run("!wait 1")
            before = wb.page(game)
            if before["gun"] != at:
                raise CantTell(f"the page went to piece {before['gun']} instead of {at}")
            if not before["repair"]:
                raise Wrong(f"The station has no repair recipe for the {pieces[at]['name']}.")
            if "repair" not in broken:
                wb.rig().keys(game, 82)      # R
            game.run("!wait 2.5")
            after = wb.page(game)["guns"][at]
        finally:
            wb.rig().keys(game, wb.TAB, wb.TAB)
            game.run("!wait 3")
    finally:
        game.run("player.modav health -20000", "player.resethealth", f"{suit}.disable", "!wait 1")
    if after["health"] < 1:
        raise Wrong(f"The broken {after['name']} has {after['health']:.0%} health after repairing it.")
    return f"A broken {after['name']} is whole again for {', '.join(f'''{n['need']} {n['name']}''' for n in before['repair'])}."


# ---------------------------------------------------------------- 2. and 8. damage
RAIDER, MUTANT = ("Fallout4.esm", "0758AF"), ("Fallout4.esm", "0EDCC6")
FRAG, PULSE = ("Fallout4.esm", "0E574F"), ("Fallout4.esm", "15B07E")          # what the grenades leave when they go off
TESLA, FLAMER = ("DLCRobot.esm", "003E07"), ("Fallout4.esm", "0E5881")
TYPES = {"energy": "dtEnergy", "fire": "dtFire", "electric": "dtElectrical"}
STEP = "kind raw resistance used armor natural damage_mult threshold_mult reduction game_share share per_second pellets".split()


def logged(game):
    file = game.log_file("DamageThreshold-hits.tsv")
    return [line.split("\t") for line in game.text(file).splitlines() if line[:1] != "#"] if file else []


def steps(lines, who):
    """(kind, numbers, damage after armor, time) of every hit on somebody, one for each kind of its damage."""
    found, last = [], None
    for line in lines:
        if line[0] == "armor":
            last = line if line[4].endswith(who) else None
        elif line[0] == "step" and last and line[1] == last[1]:
            found.append((line[2], dict(zip(STEP, line[2:])), float(last[18]), int(last[19])))
    return found


def rating(d, armor, kind):
    """What a piece of armor has against a kind of damage. Fire and electric damage meet the energy rating if there is none of their own."""
    p, found = d.fields("ARMO", number(armor))
    f = dict(found)
    if kind == "physical":
        return struct.unpack_from("<H", f["FNAM"])[0]
    typed = {d.name("DMGT", key): struct.unpack_from("<I", f["DAMA"], 8 * i + 4)[0] for i, key in enumerate(refs(p, f.get("DAMA", b""), step=8))}
    return typed.get(TYPES[kind]) or typed.get("dtEnergy", 0)


def covers_body(d, armor):
    """Whether it lies on torso, arms and legs, as the outfits do that fill the body slot, and not on the head."""
    slots = struct.unpack_from("<I", dict(d.fields("ARMO", number(armor))[1])["BOD2"])[0]
    return bool(slots & 1 << 3) and not slots & sum(1 << n - 30 for n in (30, 31, 32, 46, 47, 48, 49, 50, 52))


def close(what, found, wanted, slack):
    if abs(found - wanted) > slack:
        raise Wrong(f"{what} is {found:.1f}, but should be {wanted:.1f}.")


@check("explosion-armor", fault=wrong_item(HEAVY, JUMPSUIT))
def explosion(game, kit):
    """The same explosion at the feet of two raiders, one in heavy armor and one in clothes."""
    d = data(game)
    if not covers_body(d, HEAVY):
        raise CantTell("the heavy outfit covers other parts of the body than this check works with")
    armor = rating(d, HEAVY, "physical") * 5 / 6         # on five of the six parts of the body
    p, found = d.fields("EXPL", number(FRAG))
    full, took = struct.unpack_from("<f", dict(found)["DATA"], 28)[0], []
    with alone(game):
        for clothes in (JUMPSUIT, HEAVY):
            who = dressed(game, RAIDER, clothes, 3000)
            old = len(logged(game))
            game.run(f"{who}.placeatme {game.form(*FRAG)} 1", "!wait 3")
            hit = next((s for s in steps(logged(game)[old:], who) if s[0] == "physical"), None)
            if not hit:
                raise CantTell("the explosion didn't hit the raider")
            took.append((float(hit[1]["raw"]), float(hit[1]["armor"]) + float(hit[1]["natural"]), hit[2]))
            game.run(f"{who}.disable", "!wait 1")
    (raw, _, plain), (raw2, met, less) = took
    if min(raw, raw2) < 0.9 * full or abs(raw - raw2) > 5:
        raise CantTell(f"the explosions reached the raiders with {raw:.0f} and {raw2:.0f} of {full:.0f} damage")
    close("What the raider in heavy armor met the explosion with", met, armor, 0.2)
    close("The damage to the raider in clothes", plain, raw, 0.5)
    close("The damage to the raider in heavy armor", less, raw2 - armor, 0.5)
    return f"A frag grenade's explosion does {plain:.0f} to a raider in clothes and {less:.0f} to one in heavy armor. The armor stops {met:.1f}, its rating averaged over the body."


def arm(game, gun):
    """Takes a gun in hand, loaded. Better before anybody is there to start a fight, in which a reload can be slow or refused."""
    form = game.form(*gun)
    game.run(f"player.additem {form} 1", "!wait 1", f"player.equipitem {form}", "!wait 2")
    held = game.state()["gun"]
    if not held or held["id"] != form:
        raise CantTell(f"{form} isn't in hand")
    game.hold(form, held["ammo"], 300)
    return form


def fire(game, gun, target, seconds):
    """Shoots at somebody who stands in front of the player, and returns the new lines of the hit log."""
    arm(game, gun)
    game.aim(target)
    old = len(logged(game))
    game.run(f"!press PrimaryAttack {seconds}", f"!wait {seconds + 3}")
    return logged(game)[old:]


def in_front(game, who):
    game.run(f"{who}.setpos x {HOME[0] + 230}", f"{who}.setpos y {HOME[1]}", "!wait 1")


def stats_of(d, base):
    """Health and the like of somebody without clothes: what the person's record says, and what their race adds."""
    p, found = d.fields("NPC_", number(base))
    f, total = dict(found), {}
    if struct.unpack_from("<H", f["ACBS"], 14)[0] & 2:
        raise CantTell(f"{base[1]} takes its stats from another record")
    race = refs(p, f["RNAM"])[0]
    for plugin, fields in ((p, found), d.fields("RACE", race)):
        for name, raw in fields:
            if name == "PRPS":
                for i, key in enumerate(refs(plugin, raw, step=8)):
                    if key in d.all("AVIF"):
                        stat = d.name("AVIF", key).lower()
                        total[stat] = total.get(stat, 0) + struct.unpack_from("<f", raw, 8 * i + 4)[0]
    return total


@check("electric-damage", fault=fault("electric"))
def electric(game, kit):
    """A super mutant's electric rating differs from its energy rating, so it shows which one counts."""
    d = data(game)
    stats = stats_of(d, MUTANT)
    wanted, other = stats["electricresist"], stats["energyresist"]
    if abs(wanted - other) < 5:
        raise CantTell("a super mutant's electric and energy rating are the same now, so another target is needed")
    with alone(game):
        arm(game, TESLA)
        who = place(game, MUTANT)
        bare(game, who, 20000)
        if "electric" in broken:
            game.run(f"{who}.modav electricresist 20", "!wait 0.5")
        in_front(game, who)
        hits = [s for s in steps(fire(game, TESLA, who, 0.1), who)]
        if not hits:
            raise CantTell("the Tesla Rifle didn't hit the super mutant")
        old = len(logged(game))
        game.run(f"{who}.placeatme {game.form(*PULSE)} 1", "!wait 4")
        pulse = [dict(zip(STEP, line[7:])) | {"part": line[20]} for line in logged(game)[old:] if line[0] == "effect" and line[1].endswith(who)]
        if not pulse:
            raise CantTell("the pulse grenade's explosion didn't reach the super mutant")
    kind, numbers, after, _ = hits[0]
    if kind != "electric" or pulse[0]["kind"] != "electric":
        raise Wrong(f"The Tesla Rifle does {kind} damage and the pulse grenade {pulse[0]['kind']}. Both should be electric.")
    raw = float(numbers["raw"])
    close("What the super mutant met the Tesla Rifle with", float(numbers["armor"]) + float(numbers["natural"]), wanted, 0.2)
    close("The Tesla Rifle's damage after armor", after, max(raw - wanted, 0.05 * raw), 0.5)
    close("What the super mutant met the pulse grenade with", float(pulse[0]["armor"]) + float(pulse[0]["natural"]), wanted, 0.2)
    share = float(pulse[0]["share"])
    close("The pulse grenade's damage after armor", float(pulse[0]["raw"]) * share, float(pulse[0]["raw"]) - wanted, 0.5)
    return (f"A super mutant's electric rating is {wanted:g} and its energy rating {other:g}. The Tesla Rifle did {after:.0f} of {raw:.0f}, "
            f"and a pulse grenade {float(pulse[0]['raw']) * share:.0f} of {float(pulse[0]['raw']):.0f}: both met the electric rating.")


@check("flamer-rate", fault=wrong_item(HEAVY, JUMPSUIT))
def flamer(game, kit):
    d = data(game)
    armor = rating(d, HEAVY, "fire")
    with alone(game):
        who = dressed(game, RAIDER, HEAVY, 20000)
        natural = stats_of(d, RAIDER).get("fireresist", 0)
        in_front(game, who)
        hits = [s for s in steps(fire(game, FLAMER, who, 3), who) if s[0] == "fire"]
    if len(hits) < 10:
        raise CantTell(f"the flamer hit the raider only {len(hits)} times")
    raw, met = float(hits[0][1]["raw"]), float(hits[0][1]["armor"]) + float(hits[0][1]["natural"])
    wanted = armor + natural
    close("What the raider in heavy armor met the flamer with", met, wanted, 0.2)
    share = max((10 * raw - wanted) / (10 * raw), 0.05)
    close("The damage of a flamer's hit after armor", statistics.median(s[2] for s in hits), raw * share, 0.15)
    gap = statistics.median(b[3] - a[3] for a, b in zip(hits, hits[1:]))
    if not 70 <= gap <= 130:
        raise Wrong(f"The flamer hits every {gap:.0f} ms, but the armor rule counts on 100.")
    return (f"The flamer hits every {gap:.0f} ms for {raw:g}. Of a second's {10 * raw:g}, heavy armor stops {met:g}, so each hit does "
            f"{statistics.median(s[2] for s in hits):.1f}. Met one by one, they would do {0.05 * raw:.2f}.")


# ---------------------------------------------------------------- 3. survival
RULES = "HC_Rules"


def rules(game):
    return {n: float(v) for n, v in re.findall(r"(?m)^(HC_Rule_\w+) = ([\d.]+)", game.run("help HC_Rule_ 3")[0])}


def difficulty(game):
    return int(re.search(r"iDifficulty:GamePlay = (\d+)", game.run("help iDifficulty 0")[0])[1])


def choose_survival(game):
    """Goes through the pause menu, because only that tells the game's survival quest."""
    down, up, accept = "!press 40:Down 0.1", "!press 38:Up 0.1", "!press 13:Accept 0.1"
    step = lambda key, times=1, wait=0.5: game.run(*[key, f"!wait {wait}"] * times)
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 2")
    try:
        step(down, 5)               # Settings
        step(accept, wait=1.5)
        step(up)                    # the pointer stands on Controls, the second entry, and Gameplay is above it
        step(accept, wait=1.5)
        step(up)                    # the same: Difficulty is above Invert Y
        step("!press 39:Right 0.1", 6, 0.6)     # it is the last one
        step("!press Pause 0.1", 2, 1.5)        # back twice, then it asks
        if "MessageBoxMenu" not in game.state()["menus"]:
            raise CantTell("the game didn't ask whether to change the difficulty")
        step(down, wait=0.8)
        step(accept, wait=2)
    finally:
        game.run('cgf "UI.CloseMenu" "PauseMenu"', "!wait 3")


@check("survival-needs", last=True, own_list=True, fault=fault("survival"))
def survival(game, kit):
    d = data(game)
    p, found = d.fields("FLST", d.named("FLST", RULES))
    on = {d.name("GLOB", refs(p, raw)[0]) for name, raw in found if name == "LNAM"}
    wanted = {n: float(n in on) for n in (d.name("GLOB", k) for k in d.all("GLOB")) if n.startswith("HC_Rule_")}
    if len(on) != 6 or len(wanted) != 9:
        raise CantTell(f"the list has {len(on)} of {len(wanted)} survival rules on, instead of 6 of 9")
    if game.slots.changes is None:
        raise CantTell("run it with --list {}: the choice is written to the settings of the profile, and only a list of its own has a copy of them")
    if not any(rules(game).values()):       # else an earlier run in this game chose it, as with --prove
        choose_survival(game)
        if difficulty(game) != 6:
            raise CantTell(f"the difficulty is {difficulty(game)} instead of 6")
    if "survival" in broken:
        game.run("set HC_Rule_SleepEffects to 1")
    try:
        have = rules(game)
    finally:
        if "survival" in broken:
            game.run("set HC_Rule_SleepEffects to 0")
    if have != wanted:
        raise Wrong("On Survival, " + ", ".join(f"{n} is {have.get(n)} instead of {v:g}" for n, v in wanted.items() if have.get(n) != v) + ".")
    return f"On Survival, {', '.join(sorted(n[8:] for n in wanted if not wanted[n]))} are off, and the other {len(on)} rules are on."


# ---------------------------------------------------------------- 4. enemy stats
ENEMIES = {"raider": RAIDER, "synth": ("Fallout4.esm", "063EA0"), "super mutant": MUTANT, "deathclaw": ("Fallout4.esm", "01DB4C")}
STATS = "health damageresist energyresist fireresist electricresist frostresist poisonresist".split()


@check("enemy-stats", fault=fault("stats"))
def enemies(game, kit):
    d, said, wrong = data(game), [], []
    ours = {d["IronManEnemyStats.esp"].key(r[1]) for r in d["IronManEnemyStats.esp"].records({"NPC_"})}
    with alone(game):
        for name, base in ENEMIES.items():
            if number(base) not in ours:
                raise CantTell(f"IronManEnemyStats.esp doesn't have the {name}")
            wanted = stats_of(d, base)
            who = place(game, base)
            game.run(f"{who}.unequipall", "!wait 1.5")
            if "stats" in broken:
                game.run(f"{who}.modav damageresist 15", "!wait 0.5")
            have = {s: value(game, who, s) for s in STATS}
            game.run(f"{who}.disable", "!wait 0.5")
            wrong += [f"{name}: {s} is {have[s]:g} instead of {wanted.get(s, 0):g}" for s in STATS if abs(have[s] - max(wanted.get(s, 0), 0)) > 0.51]
            said.append(f"{name} {have['health']:g} health, {have['damageresist']:g} and {have['energyresist']:g} against bullets and energy")
    if wrong:
        raise Wrong(f"Not as in the plugin: {'; '.join(wrong)}.")
    return f"{len(STATS)} stats of each match the plugin: {'; '.join(said)}."


# ---------------------------------------------------------------- 5. game settings
OURS = re.compile(r"ironman|(game|weapon|enemygun|enemylaser|attachment|scoure)balance|perkoverhaul|leveledlistfixes|ammolootsources|companionrobotguns|survivalneedsoff|selectfire|ammoswitch|ammomodifiers|gunnoise|weaponstrength")
WRITTEN_LATER = {"uspecialpoints", "fsprintactionpointsdrainmult"}       # by Derived Stats


@check("game-settings", fault=settings(fNPCHealthLevelBonus=5))
def gmst(game, kit):
    d, found, ours = data(game), {}, set()
    for p in d.plugins:
        for r in p.records({"GMST"}):
            f = dict(esp.subs(p.data(*r[2:])))
            name = text(f["EDID"])
            found[name.lower()] = name, struct.unpack("<f" if name[0].lower() == "f" else "<i", f["DATA"][:4])[0] if name[0].lower() in "fiub" else None
            if OURS.match(p.name):
                ours.add(name.lower())
    checked, wrong = sorted(ours - WRITTEN_LATER), []
    if strange := [n for n in checked if found[n][1] is None or n[0] not in "fi"]:
        raise CantTell(f"getgs can't read {', '.join(strange)}")
    for key in checked:
        name, wanted = found[key]
        have = game.number(f"getgs {name}")
        if abs(have - wanted) > 0.0051:
            wrong.append(f"{name} is {have:g} instead of {wanted:g}")
    if wrong:
        raise Wrong(f"{len(wrong)} of {len(checked)} game settings: {'; '.join(wrong[:8])}.")
    return f"All {len(checked)} game settings that our plugins change have the value of the plugin that wins. The other {len(ours & WRITTEN_LATER)} are written by Derived Stats."


# ---------------------------------------------------------------- 6. power armor
def removed_suits(d):
    """Suits and frames that IronManPowerArmor.esp switches off: (key, place, cell's editor ID or None if it can be asked from anywhere)"""
    p, found = d["IronManPowerArmor.esp"], []
    for sig, start, size in p.groups():
        cell = None
        for r in p.walk(start + 24, start + size) if sig in ("CELL", "WRLD") else ():
            if r[0] == "GRUP":
                cell = p.key(r[1]) if r[2] in (6, 8, 9) else cell
            elif r[0] == "REFR" and r[2] & 0x800:
                f = dict(esp.subs(p.data(*r[2:])))
                base = refs(p, f["NAME"])[0]
                if base in d.all("FURN") and "Workbench" not in d.name("FURN", base):
                    always = bool(r[2] & 0x400)
                    if always or sig == "CELL":
                        found.append((p.key(r[1]), struct.unpack_from("<f", f["DATA"])[0], None if always else cell))
    return found


def off(game, key, x):
    ref = game.form(*written(key))
    if "suits" in broken:
        game.run(f"{ref}.enable", "!wait 1")
    try:
        if abs((at := ask(game, ref, "getpos x")) - x) > 40:       # the game moves one of them by 32 when its building loads
            raise CantTell(f"{ref} is at x {at:.0f} instead of {x:.0f}, where the plugin has it")
        return ask(game, ref, "getdisabled") == 1
    finally:
        if "suits" in broken:
            game.run(f"{ref}.disable")


def visit(game, cell, wanted):
    game.run(f"coc {cell}")
    for _ in range(40):
        game.slots.sleep(1.5)
        with contextlib.suppress(CantTell, ValueError):       # refused while it loads
            s = game.state()
            if s["cell"] == wanted and not s["paused"] and "LoadingMenu" not in s["menus"]:
                game.run("!wait 2")
                return
    raise CantTell(f"the player didn't get to {cell}")


@check("removed-suits", last=True, fault=fault("suits"))
def suits(game, kit):
    d, there = data(game), []
    sample = removed_suits(d)
    if len(sample) < 6:
        raise CantTell(f"the plugin only has {len(sample)} suits that this check can ask for")
    try:
        for key, x, cell in sorted(sample, key=lambda s: s[2] is not None):
            if cell:
                visit(game, d.name("CELL", cell), game.form(*written(cell)))
            if not off(game, key, x):
                there.append(f"{key[0]} {key[1]:06X}")
    finally:
        visit(game, "DebugRange", game.form("Fallout4.esm", "09BD2A"))
    if there:
        raise Wrong(f"{len(there)} of {len(sample)} removed suits are still there: {', '.join(there)}.")
    return f"{len(sample)} removed suits and frames are gone: {sum(s[2] is None for s in sample)} outdoors and {sum(s[2] is not None for s in sample)} in {len({s[2] for s in sample if s[2]})} buildings."


SOLDIERS = [("Fallout4.esm", n) for n in ("077D21", "16015F", "160161", "160160", "152695")]      # semi, auto, big gun, missile, on the Prydwen


def guns(d, things):
    """The guns among what somebody has, each with the ammo it can take: its own, or that of an attachment for it. The game doesn't
    say which attachments the gun of somebody else has."""
    found = []
    for kind, key, _, worn in things:
        if kind != "WEAP":
            continue
        p, fields = d.fields("WEAP", key)
        own = refs(p, dict(fields)["DNAM"][:4])[0]
        if own and own in d.all("AMMO"):
            found.append((key, worn, {own} | conversions(d).get(key, set())))
    return found


@functools.lru_cache(1)
def conversions(d):
    """{weapon: ammo that an attachment for it changes to}. They share a keyword."""
    by_keyword, result = {}, {}
    for key, (p, r) in d.all("OMOD").items():
        f = dict(esp.subs(p.data(*r[2:])))
        raw = f.get("DATA", b"")
        if len(raw) < 8 or "MNAM" not in f:
            continue
        for i in range(struct.unpack_from("<I", raw, 4)[0]):
            entry = raw[len(raw) - 24 * (i + 1):][:24]
            if len(entry) == 24 and entry[0] in (4, 6) and struct.unpack_from("<H", entry, 8)[0] == 61:     # the property that names the ammo
                if (ammo := refs(p, entry[12:16])[0]) in d.all("AMMO"):
                    for keyword in refs(p, f["MNAM"]):
                        by_keyword.setdefault(keyword, set()).add(ammo)
    for key in d.all("WEAP"):
        if both := d.keywords("WEAP", key) & by_keyword.keys():
            result[key] = set().union(*(by_keyword[k] for k in both))
    return result


@check("brotherhood-no-power-armor", fault=fault("soldiers"))
def soldiers(game, kit):
    d, wrong = data(game), []
    ours = {d["IronManPowerArmor.esp"].key(r[1]) for r in d["IronManPowerArmor.esp"].records({"NPC_"})}
    suit = game.form(*POWER_ARMOR)
    with alone(game):
        for base in SOLDIERS:
            if number(base) not in ours:
                raise CantTell(f"IronManPowerArmor.esp doesn't have {base[1]}")
            who = place(game, ZEKE if "soldiers" in broken else base, 4)
            things, name = carried(game, who), d.name("NPC_", number(base))
            if ask(game, who, f"wornhaskeyword {suit}"):
                wrong.append(f"{name} wears power armor")
            if not any(kind == "ARMO" and worn and struct.unpack_from("<I", dict(d.fields("ARMO", key)[1])["BOD2"])[0] & 1 << 3 for kind, key, _, worn in things):
                wrong.append(f"{name} has no clothes")
            if not any(worn for _, worn, _ in guns(d, things)):
                wrong.append(f"{name} has no gun in hand")
            game.run(f"{who}.disable", "!wait 0.5")
    if wrong:
        raise Wrong(f"{'; '.join(wrong)}.")
    return f"{len(SOLDIERS)} Brotherhood soldiers whose records had power armor wear none, and have clothes and a gun in hand."


# ---------------------------------------------------------------- 7. loadouts
GROUPS = {"raider": ("Fallout4.esm", "02898B"), "Gunner": ("Fallout4.esm", "0DE969"), "Triggerman": ("Fallout4.esm", "083AD6")}
BOSS = "Fallout4.esm", "07533E"
EACH = 5


@check("loadouts-guns", fault=fault("guns"))
def armed(game, kit):
    d, wrong, seen = data(game), [], set()
    with alone(game):
        for name, base in GROUPS.items():
            for _ in range(EACH):
                who = place(game, base)
                if "guns" in broken:
                    game.run(f"{who}.removeallitems", "!wait 1")
                things = carried(game, who)
                has = {key for kind, key, count, _ in things if kind == "AMMO" and count}
                mine = guns(d, things)
                if not mine:
                    wrong.append(f"a {name} has no gun, only {', '.join(d.name(k, key) for k, key, *_ in things if k) or 'nothing'}")
                wrong += [f"a {name} has no ammo for the {d.name('WEAP', key)}" for key, _, takes in mine if not takes & has]
                seen |= {key for key, *_ in mine}
                game.run(f"{who}.disable", "!wait 0.3")
    if wrong:
        raise Wrong(f"{len(wrong)} of {EACH * len(GROUPS)}: {'; '.join(wrong[:6])}.")
    return f"{EACH} each of raiders, Gunners and Triggermen have a gun and ammo for it. They had {len(seen)} different guns."


@check("loadouts-boss", fault=fault("boss"))
def boss(game, kit):
    d, found = data(game), []
    with alone(game):
        for _ in range(EACH):
            who = place(game, BOSS)
            if "boss" in broken:
                game.run(f"{who}.unequipall", "!wait 1.5")
            worn = [d.name("ARMO", key) for kind, key, _, on in carried(game, who) if kind == "ARMO" and on]
            stats = lambda: [value(game, who, s) for s in ("damageresist", "energyresist")]
            full = stats()
            game.run(f"{who}.unequipall", "!wait 1.5")
            found.append((worn, [a - b for a, b in zip(full, stats())]))
            game.run(f"{who}.disable", "!wait 0.3")
    if none := [worn for worn, gain in found if not worn or max(gain) <= 0]:
        raise Wrong(f"{len(none)} of {EACH} raider bosses have no armor: {'; '.join(', '.join(w) or 'nothing on' for w in none)}.")
    return f"{EACH} raider bosses wear armor. Against bullets and energy: {', '.join(f'{a:g} and {b:g}' for _, (a, b) in found)}."


@check("loadouts-no-power-armor", fault=fault("rolls"))
def rolls(game, kit):
    """Rolls every list of the plugin. Those that are a suit themselves are for the enemies who wear one."""
    d = data(game)
    suit, entries = number(POWER_ARMOR), {}
    pieces = {k for k in d.all("ARMO") if suit in d.keywords("ARMO", k)}
    mine = [d["IronManLoadouts.esp"].key(r[1]) for r in d["IronManLoadouts.esp"].records({"LVLI"})]
    is_suit = lambda key: any(w in d.name("LVLI", key) for w in ("Armor_Power_Raider", "Armor_Power_T51", "Armor_Power_T60_Set_AtomCat"))
    chosen = [k for k in mine if not is_suit(k) or "rolls" in broken]
    wrong, things = [], 0
    for key in chosen:
        said = json.loads(game.run(f"!roll {key[0]} {key[1]:06X} | count=200 | level=50")[0])
        things += len(said["items"])
        if bad := [i["name"] for i in said["items"] if d.key(i["id"]) in pieces]:
            wrong.append(f"{d.name('LVLI', key)} gives {', '.join(bad[:3])}")
    if things < 500:
        raise CantTell(f"the lists gave only {things} different things")
    if wrong:
        raise Wrong(f"{len(wrong)} of {len(chosen)} lists give power armor: {'; '.join(wrong[:5])}.")
    return f"{len(chosen)} lists, rolled 200 times each at level 50, give no power armor. The other {len(mine) - len(chosen)} are the suits that a few enemies wear."


# ---------------------------------------------------------------- 9. round by round
SINGLE = {"Browning Auto-5": ("CWAuto5.esp", "000AC9"), "Winchester Model 1887": ("Dak1887.esp", "000F9E"),
          "Vintage Repeater": ("DakVintageRepeater.esp", "000F0D"), "Streetsweeper": ("STREETSWEEPER.esp", "000800")}


def loads(game, shots):
    """Fires, reloads, and returns the rounds in the gun each time that changed."""
    for _ in range(shots):
        if game.shots(0.1) != 1:
            raise CantTell("a shot didn't take one round")
        game.settle()
    states = game.watch(9, 0.1, first=("!press ReadyWeapon",))
    if not any(s["gun_state"] == 4 for s in states):
        raise CantTell("the gun didn't reload")
    counts = [states[0]["gun"]["loaded"]]
    for s in states:
        if s["gun"]["loaded"] != counts[-1]:
            counts.append(s["gun"]["loaded"])
    return counts, sum(s["gun_state"] == 4 for s in states) * 0.1


def filled(game):
    """The gun's capacity once it is full. While rounds go in one by one, the game gives the rounds in the gun as its capacity, so hold()
    can return in the middle of that."""
    last = None
    for _ in range(40):
        s = game.state()
        now = s["gun"]["loaded"], s["gun"]["capacity"]
        if s["gun_state"] not in game.BUSY and now == last and now[0] == now[1]:
            return now[1]
        last = now
        game.run("!wait 0.7")
    raise CantTell(f"the gun never was full and at rest: {last[0]} of {last[1]}")


def round_by_round(id, name, gun):
    @check(id, fault=wrong_item(gun, M4))
    def run(game, kit):
        """After one shot, one round goes in. That looks the same in the count as a full reload, so two shots have to go in one after the other."""
        form = game.form(*gun)
        game.run("player.unequipall", f"player.additem {form} 1", "!wait 1", f"player.equipitem {form}", "!wait 2")
        held = game.state()["gun"]
        if not held or held["id"] != form:
            raise CantTell(f"the {name} isn't in hand")
        game.hold(form, held["ammo"], 60)
        full = filled(game)
        one, short = loads(game, 1)
        two, long = loads(game, 2)
        if one != [full - 1, full] or two != [full - 2, full - 1, full]:
            raise Wrong(f"The {name} holds {full}. After one shot its count went {one}, after two {two}. It should load one round at a time.")
        if long < short + 0.3:
            raise Wrong(f"The {name} takes {short:.1f} s for one round and {long:.1f} s for two, so it plays a whole reload for one.")
        return f"The {name} loads one round after one shot, in {short:.1f} s, and two after two, one at a time, in {long:.1f} s."


for id, name in (("single-auto5", "Browning Auto-5"), ("single-1887", "Winchester Model 1887"), ("single-repeater", "Vintage Repeater"), ("single-streetsweeper", "Streetsweeper")):
    round_by_round(id, name, SINGLE[name])
