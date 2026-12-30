"""Suits whose limbs, paints and extras are attachments (plugins/suit-parts, tools/suits): do the chosen parts show, does each limb
have its own rating, and does it all survive a save?

python check.py --file extra/suits.py ...

Set SUIT_PICTURES to a folder to keep pictures of the suits on someone, in first person and in the preview."""
import contextlib
import json
import os
import re
import time
from pathlib import Path

from checks import M4, RIFLE_AMMO, ROOM, SHOOTER, Wrong, check
from session import OPEN, CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"


# SUIT_ACTOR="Plugin.esm:ID" puts the pictures on someone else, such as a woman.
if os.environ.get("SUIT_ACTOR"):
    SHOOTER = tuple(os.environ["SUIT_ACTOR"].split(":"))
PLUGIN = "IronManSuits.esp"
PICTURE_SPOT = (512, 256)     # where "coc IronManPictureRoom" puts the player
FACING = 160                  # a wearer's heading there: towards the player, a little to the side
SECOND = "IronManSuits2.esp"     # the suits that the first had no room for
THIRD = "IronManSuits3.esp"
PLUGINS = {"main": PLUGIN, "second": SECOND, "third": THIRD}
IDS = json.loads((Path(__file__).parents[2] / "suits" / "ids.json").read_text(encoding="utf-8"))
LEATHER, RECON, METAL, COMBAT, IEX, HELMET, RIOT, RIOT_HELMET = (f"{IDS['main ARMO'][n]:06X}" for n in (
    "LeatherArmor", "BoSReconArmor", "MetalArmor", "CombatArmor", "IEXExpeditionSuit", "BoSReconHelmet", "RiotArmor", "RiotHelmet"))
HEAVY_ARM, WHITE_LEGS = ["LeatherArmor_Left Arm_Heavy"], ["LeatherArmor_Left Leg_White", "LeatherArmor_Right Leg_White"]
MEDIUM_LEG = ["LeatherArmor_Left Leg_Medium"]
RADIO, NO_RADIO = ["BoSReconArmor_Radio_Radio"], ["BoSReconArmor_Radio_None"]
MIXED_METAL = ["MetalArmor_Torso_Heavy", "MetalArmor_Torso_Shadowed", "MetalArmor_Right Arm_Polished"]
MIXED_COMBAT = ["CombatArmor_Left Arm_Heavy", "CombatArmor_Left Arm_Shadowed", "CombatArmor_Torso_Polymer"]
BLUE_COMBAT = [f"CombatArmor_{zone}_Minutemen Blue" for zone in ("Torso", "Left Arm", "Right Arm", "Left Leg", "Right Leg")] + ["CombatArmor_Fatigues_Khaki"]
WOODLAND = ["CombatArmor_Fatigues_Woodland Camo", "CombatArmor_Left Leg_Minutemen Blue"]
SHORT_COAT, OFFICER = ["BoSReconArmor_Coat_Short Coat"], ["BoSReconArmor_Color_Officer"]
OPEN_JACKET = ["IEXExpeditionSuit_Jacket_Open Jacket", "IEXExpeditionSuit_T-Shirt_T-Shirt", "IEXExpeditionSuit_Color_Modern Institute", "IEXExpeditionSuit_Belt_Belt"]
HEAVY_LEATHER_OUTFIT = "IronManOutfits.esp", "00080E"
CROSS = "CROSS_BrotherhoodRecon.esp"
LAMP, MIC, CANISTERS = "0008DF", "0008E7", "000908"      # the mod's own attachments, which fit what a choice opens
LONG_HAIR = [("cait", ("Fallout4.esm", "079249")), ("piper", ("Fallout4.esm", "002F1E"))]
faulty = {"parts": False}


@contextlib.contextmanager
def no_parts(game, kit):
    """Nothing is attached, so the suit stays as it comes."""
    faulty["parts"] = True
    try:
        yield
    finally:
        faulty["parts"] = False


def suit(game, armor, parts=()):
    """The player gets a new one of this suit with these attachments, not worn yet."""
    form = game.form(next(p for o, p in PLUGINS.items() if int(armor, 16) in IDS.get(f"{o} ARMO", {}).values()), armor)
    game.run(f"player.removeitem {form} 99", "!wait 0.5", f"player.additem {form} 1", "!wait 0.7")
    for part in () if faulty["parts"] else parts:
        owner, plugin = next((o, p) for o, p in PLUGINS.items() if part in IDS.get(f"{o} OMOD", {}))
        mod = game.form(plugin, f"{IDS[f'{owner} OMOD'][part]:06X}")
        game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {form} {mod}', "!wait 0.7")
    return form


def shown(game, form):
    """What Suit Parts last logged about this suit: parts shown, parts chosen, parts painted."""
    found = re.findall(rf"{form}: (\d+) of (\d+) parts shown, (\d+) painted", game.log("SuitParts") or "")
    if not found:
        raise CantTell("Suit Parts never logged this suit")
    return tuple(map(int, found[-1]))


@contextlib.contextmanager
def wearer(game, form, base=SHOOTER, distance=130, pitch=8):
    """Someone who stands still, facing the player, and wears the player's own copy of the suit."""
    game.ready(OPEN)
    before = [a["id"] for a in game.actors()]
    game.run("tcai", *(f"{a}.disable" for a in before), f"player.placeatme {game.form(*base)} 1", "!wait 1.5")
    new = [a["id"] for a in game.actors() if a["id"] not in before]
    try:
        if not new:
            raise CantTell("nobody appeared who could wear the suit")
        who = new[0]
        game.run(f"{who}.setav health 5000", f"{who}.removeallitems", "!wait 0.5", f'player.cf "ObjectReference.RemoveItem" {form} 1 1 {who}', "!wait 1", f"{who}.equipitem {form}", "!wait 2")
        if not game.number(f"{who}.getequipped {form}"):
            raise CantTell("the suit wasn't put on")
        x, y = game.state()["place"][:2]
        game.run(f"{who}.tai", f"{who}.setpos x {x + distance}", f"{who}.setpos y {y}", f"{who}.setangle z 250", f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 90", f"player.setangle x {pitch}", "!wait 2")
        yield who
    finally:
        game.run(*(f"{n}.disable" for n in new), *(f"{a}.enable" for a in before), "tcai", "!wait 1.5")


@contextlib.contextmanager
def picture_room(game, form, distance, pitch):
    """The empty room for pictures (GearTestStudio.esp), with one wearer and nobody to clear away.

    Yields the wearer and the player's spot. The player looks north, so "ahead" is +y. Leaves for the test room again.
    """
    game.run("coc IronManPictureRoom", "!wait 12")
    try:
        x, y = PICTURE_SPOT
        game.run(f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 0", f"player.setangle x {pitch}", "!wait 1")
        if any(abs(a - b) > 30 for a, b in zip(game.state()["place"], PICTURE_SPOT)):
            raise CantTell("the player isn't in the picture room; is GearTestStudio.esp on?")
        game.view("First")
        before = {a["id"] for a in game.actors()}
        game.run(f"player.placeatme {game.form(*SHOOTER)} 1", "!wait 1.5")
        new = [a["id"] for a in game.actors() if a["id"] not in before]
        if not new:
            raise CantTell("nobody appeared who could wear the suit")
        who = new[0]
        game.run(f"{who}.setav health 5000", f"{who}.removeallitems", "!wait 0.5", f'player.cf "ObjectReference.RemoveItem" {form} 1 1 {who}', "!wait 1", f"{who}.equipitem {form}", "!wait 2")
        if not game.number(f"{who}.getequipped {form}"):
            raise CantTell("the suit wasn't put on")
        game.run(f"{who}.tai", f"{who}.setpos x {x}", f"{who}.setpos y {y + distance}", f"{who}.setangle z {FACING}", "!wait 2")
        try:
            yield who, x, y
        finally:
            game.run(f"{who}.disable")
    finally:
        game.run(f"coc {ROOM}", "!wait 12")


def lineup(game, cases, row=8, distance=65, pitch=0):
    """Pictures of many looks: cases are (name, armor, parts, {view: degrees the wearer turns}).

    Taken in the empty picture room, with the HUD hidden once. A row of people is dressed out of sight, and each in turn steps in
    front of the camera, so the waits for dressing and loading don't come between the pictures.
    """
    def dress(who, name, armor, parts):
        made = suit(game, armor, parts)      # one armor, or several worn together
        forms = [made] if isinstance(made, str) else made
        game.run(f"{who}.removeallitems", "!wait 0.5")
        for form in forms:
            game.run(f'player.cf "ObjectReference.RemoveItem" {form} 1 1 {who}', "!wait 1", f"{who}.equipitem {form}", "!wait 1.5")
        if not all(game.number(f"{who}.getequipped {form}") for form in forms):
            raise CantTell(f"{name} wasn't put on")

    empty_hands(game)
    game.run("set timescale to 0.1", "set gamehour to 11")
    started, others = time.time(), []
    with picture_room(game, suit(game, cases[0][1], cases[0][2]), distance, pitch) as (lead, x, y):
        frozen = {lead}
        # behind the camera, between the player and the wall
        park = lambda who, i: game.run(f"{who}.setpos x {x - 315 + 90 * i}", f"{who}.setpos y {y - 96}")
        try:
            game.run("tm")
            for start in range(0, len(cases), row):
                batch = cases[start:start + row]
                people = [lead, *others][:len(batch)]
                while len(people) < len(batch):
                    before = {a["id"] for a in game.actors()}
                    game.run(f"player.placeatme {game.form(*SHOOTER)} 1", "!wait 1")
                    new, = [a["id"] for a in game.actors() if a["id"] not in before]
                    game.run(f"{new}.setav health 5000")
                    others.append(new)
                    people.append(new)
                for i, (who, (name, armor, parts, _)) in enumerate(zip(people, batch)):
                    park(who, i)
                    game.slots.renew(game.claim, 20)
                    if start or i:     # someone whose AI is off doesn't put things on, so it is on while they dress
                        if who in frozen:
                            game.run(f"{who}.tai")
                        dress(who, name, armor, parts)
                        game.run(f"{who}.tai")
                        frozen.add(who)
                        park(who, i)
                # A newcomer appears where the player stands and can push them aside.
                game.run(f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 0", f"player.setangle x {pitch}", "!wait 0.5")
                print(f"{len(batch)} dressed, {time.time() - started:.0f} s since the start", flush=True)
                for i, (who, (name, _, _, views)) in enumerate(zip(people, batch)):
                    shot = time.time()
                    game.slots.renew(game.claim, 20)
                    for view, turn in views.items():
                        game.run(f"{who}.setpos x {x}", f"{who}.setpos y {y + distance}", f"{who}.setangle z {(FACING + turn) % 360}", "!wait 0.8")
                        if game.state().get("camera") == "idle":
                            game.view("First")
                        away = [game.number(f"{who}.getpos x") - x, game.number(f"{who}.getpos y") - y - distance,
                                game.state()["place"][0] - x, game.state()["place"][1] - y]
                        if max(map(abs, away)) > 20:      # or the picture is of an empty spot
                            raise CantTell(f"{name}: the wearer or the player isn't where the picture needs them {away}")
                        picture(game, f"{name}-{view}")
                    park(who, i)
                    print(f"{name}: {time.time() - shot:.0f} s for {len(views)} pictures", flush=True)
        finally:
            game.run("tm", *(f"{who}.disable" for who in others))
    print(f"all {len(cases)} done after {time.time() - started:.0f} s", flush=True)


def picture(game, name):
    if (folder := os.environ.get("SUIT_PICTURES")) and not faulty["parts"]:
        import pictures     # only now, or check.py would count its checks as this file's
        slot = str(game.slots.slot(game.claim, game.copy))
        with game.slots.state() as (state, _):
            process = state["games"][slot]["process"][0]
        Path(folder).mkdir(parents=True, exist_ok=True)
        pictures.save(pictures.steady(process, 2)[0], Path(folder) / f"{name}.jpg")


def empty_hands(game):
    """So that neither a gun nor the player's arms are in front of a picture."""
    game.run("player.unequipall", "!wait 1")
    for _ in range(3):
        if not game.state()["drawn"]:
            return
        game.run("!press ReadyWeapon 1.5", "!wait 2")


@check("suit-parts", fault=no_parts, left="Whether the parts look right, on the pictures.")
def parts(game, kit):
    form = suit(game, LEATHER, HEAVY_ARM + WHITE_LEGS)
    game.run("player.unequipall", f"player.equipitem {form}", "!wait 2")
    worn = shown(game, form)
    if worn != (5, 5, 2):
        raise Wrong(f"The leather suit shows {worn[0]} of {worn[1]} chosen parts, {worn[2]} of them painted. It should be 5 of 5 with 2 painted legs.")
    old = len(game.log("SuitParts"))
    game.reload()
    if (again := re.findall(rf"{form}: (\d+) of (\d+) parts shown, (\d+) painted", game.log("SuitParts")[old:])) and tuple(map(int, again[-1])) != worn:
        raise Wrong(f"After a save and a load it shows {' / '.join(again[-1])} instead.")
    if not again:
        raise CantTell("Suit Parts logged nothing after the load")
    return "The leather suit shows all 5 chosen limbs with 2 painted legs, also after a save and a load."


@check("suit-limbs", fault=no_parts)
def limbs(game, kit):
    form = suit(game, LEATHER, HEAVY_ARM + MEDIUM_LEG)
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 300)
    found = {}
    log = game.log_file("DamageThreshold-hits.tsv")
    old = len(log.read_text(encoding="utf-8", errors="replace").splitlines()) if log else 0
    with wearer(game, form) as who:
        for bone in ("LArm_ForeArm1", "RArm_ForeArm1", "LLeg_Calf", "Chest"):
            for _ in range(6):
                game.aim(who, bone)
                game.run(f"!aim {who} {bone}", "!wait 0.3", "!press PrimaryAttack 0.1", "!wait 1.2")
        # A hit's steps come right after its armor line. The game reuses the hit's address, so that doesn't tell hits apart.
        part = None
        for line in game.log_file("DamageThreshold-hits.tsv").read_text(encoding="utf-8", errors="replace").splitlines()[old:]:
            c = line.split("\t")
            if c[0] == "armor":
                part = c[game.HIT.index("part") + 1] if c[game.HIT.index("target") + 1].endswith(who) else None
            elif c[0] == "step" and c[2] == "physical" and part:
                found.setdefault(part, set()).add(float(c[6]))
    if not {"left arm", "right arm", "left leg", "torso"} <= set(found):
        raise CantTell(f"the shots didn't hit enough parts: {found}")
    wanted = {"head": 0, "left arm": 30, "left leg": 20}
    if wrong := {part: values for part, values in found.items() if values != {wanted.get(part, 10)}}:
        raise Wrong(f"With a heavy left arm and a medium left leg on light leather, the armor on each part was {found}. The left arm should have 30, the left leg 20 and the rest 10.")
    return f"With a heavy left arm and a medium left leg on light leather, shots met {', '.join(f'{next(iter(v)):g} on the {p}' for p, v in sorted(found.items()))}."


@check("suit-looks", fault=no_parts, left="Whether they look right, on the pictures.")
def looks(game, kit):
    series = [("leather-1-light", LEATHER, []), ("leather-2-heavy-shoulder", LEATHER, HEAVY_ARM), ("leather-3-heavy-shoulder-white-legs", LEATHER, HEAVY_ARM + WHITE_LEGS),
              ("recon-1-no-radio", RECON, NO_RADIO), ("recon-2-radio", RECON, RADIO), ("recon-3-short-coat-officer", RECON, SHORT_COAT + OFFICER + RADIO),
              ("metal-1-light", METAL, []), ("metal-2-heavy-shadowed-torso-polished-arm", METAL, MIXED_METAL),
              ("combat-1-light", COMBAT, []), ("combat-2-heavy-shadowed-arm-polymer-torso", COMBAT, MIXED_COMBAT),
              ("combat-3-minutemen-blue-khaki", COMBAT, BLUE_COMBAT), ("combat-4-blue-left-leg-woodland", COMBAT, WOODLAND),
              ("iex-1-as-found", IEX, []), ("iex-2-open-jacket-modern", IEX, OPEN_JACKET)]
    if faulty["parts"]:
        series = series[1:3]    # enough to notice it, and each suit takes a minute
    seen = {}
    for name, armor, chosen in series:
        game.slots.renew(game.claim, 20)
        empty_hands(game)
        form = suit(game, armor, chosen)
        old = len(game.log("SuitParts") or "")
        with wearer(game, form):
            new = re.findall(rf"{form}: (\d+) of \d+ parts shown, (\d+) painted", (game.log("SuitParts") or "")[old:])
            seen[name] = tuple(map(int, new[-1])) if new else (0, 0)
            game.run("tm", "!wait 0.5")
            try:
                picture(game, name)
            finally:
                game.run("tm")
    right = {"leather-1-light": (5, 0), "leather-2-heavy-shoulder": (5, 0), "leather-3-heavy-shoulder-white-legs": (5, 2),
             # a coat with sleeves is two models; every paint of the combat armor, the standard one too, is a paint
             "recon-1-no-radio": (3, 0), "recon-2-radio": (4, 0), "recon-3-short-coat-officer": (4, 0), "metal-1-light": (5, 0), "metal-2-heavy-shadowed-torso-polished-arm": (5, 2),
             "combat-1-light": (5, 5), "combat-2-heavy-shadowed-arm-polymer-torso": (5, 5), "combat-3-minutemen-blue-khaki": (5, 5), "combat-4-blue-left-leg-woodland": (5, 5), "iex-1-as-found": (1, 0), "iex-2-open-jacket-modern": (3, 0)}
    if wrong := {name: counts for name, counts in seen.items() if counts != right[name]}:
        raise Wrong(f"Parts shown and painted were {wrong}, but should be {({name: right[name] for name in wrong})}.")
    # The finished outfit shows how the same pieces look in first person without this plugin.
    for name, get in (("first-person-1-leather-suit", lambda: suit(game, LEATHER, HEAVY_ARM)), ("first-person-2-finished-leather-outfit", lambda: game.form(*HEAVY_LEATHER_OUTFIT)),
                      ("first-person-3-metal-suit", lambda: suit(game, METAL, MIXED_METAL)), ("first-person-4-combat-suit", lambda: suit(game, COMBAT, MIXED_COMBAT))):
        game.slots.renew(game.claim, 20)
        form = get()
        if form == game.form(*HEAVY_LEATHER_OUTFIT):
            game.run(f"player.additem {form} 1", "!wait 0.5")
        game.ready(OPEN)
        game.run("player.unequipall", f"player.equipitem {form}", "!wait 1")
        game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 100)
        game.view("First")
        game.run("!wait 1")
        picture(game, name)
        game.run("!press SecondaryAttack 6", "!wait 1.5")
        picture(game, f"{name}-aimed")
        game.run("!wait 5")
    return "On someone else, all five suits show exactly the parts that were chosen."


def helmet(game, choices, theirs=()):
    """A new helmet with these choices, then the mod's own attachments, which need a choice that has a place for them."""
    form = suit(game, HELMET, [f"BoSReconHelmet_{c}" for c in choices])
    for part in () if faulty["parts"] else theirs:
        game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {form} {game.form(CROSS, part)}', "!wait 0.7")
    return form


GOGGLES_UP = "Helmet_Helmet, Goggles Up"
SHADES, MASK = "Eyewear_Shades", "Gas Mask_Gas Mask with Strap"


@check("helmet-looks", fault=no_parts, left="Whether it looks right and how much hair pokes through, on the pictures.")
def helmet_looks(game, kit):
    series = [("helmet-1-as-found", [], [], 1), ("helmet-2-goggles-up-lamp-mic", [GOGGLES_UP], [LAMP, MIC], 1), ("helmet-3-shades", [SHADES], [], 2),
              ("helmet-4-mask-canisters", [GOGGLES_UP, MASK], [CANISTERS], 2), ("helmet-5-plain-mask", ["Helmet_Plain Helmet", MASK], [], 2),
              ("helmet-6-officer", ["Color_Officer", MASK], [], 2)]
    seen = {}
    for name, choices, theirs, _ in series:
        game.slots.renew(game.claim, 20)
        empty_hands(game)
        form = helmet(game, choices, theirs)
        old = len(game.log("SuitParts") or "")
        with wearer(game, form, distance=65, pitch=0):
            new = re.findall(rf"{form}: (\d+) of \d+ parts shown", (game.log("SuitParts") or "")[old:])
            seen[name] = int(new[-1]) if new else 0
            game.run("tm", "!wait 0.5")
            try:
                picture(game, name)
            finally:
                game.run("tm")
    if wrong := {name: seen[name] for name, _, _, count in series if seen[name] != count}:
        raise Wrong(f"The number of models shown was {wrong}.")
    for who, base in LONG_HAIR:
        game.slots.renew(game.claim, 20)
        empty_hands(game)
        for name, choices in (("helmet", []), ("helmet-mask", [MASK])):
            with wearer(game, helmet(game, choices), base=base, distance=65, pitch=0):
                game.run("tm", "!wait 0.5")
                try:
                    picture(game, f"helmet-hair-{who}-{name}")
                finally:
                    game.run("tm")
    return "Every choice of the helmet shows as many models as it should."


@check("helmet-head")
def helmet_head(game, kit):
    log = game.log_file("DamageThreshold-hits.tsv")
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 300)
    for name, choices, wanted in (("with the helmet", [], 10),):
        game.slots.renew(game.claim, 20)
        form = helmet(game, choices)
        game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 100)
        log = game.log_file("DamageThreshold-hits.tsv")
        old = len(log.read_text(encoding="utf-8", errors="replace").splitlines()) if log else 0
        found = {}
        with wearer(game, form) as who:
            for _ in range(6):
                game.aim(who, "Head")
                game.run(f"!aim {who} Head", "!wait 0.3", "!press PrimaryAttack 0.1", "!wait 1.2")
            part = None
            for line in game.log_file("DamageThreshold-hits.tsv").read_text(encoding="utf-8", errors="replace").splitlines()[old:]:
                c = line.split("\t")
                if c[0] == "armor":
                    part = c[game.HIT.index("part") + 1] if c[game.HIT.index("target") + 1].endswith(who) else None
                elif c[0] == "step" and c[2] == "physical" and part:
                    found.setdefault(part, set()).add(float(c[6]))
        if "head" not in found:
            raise CantTell(f"no shot hit the head {name}: {found}")
        if found["head"] != {wanted}:
            raise Wrong(f"The armor on the head {name} was {found['head']}, and should be {wanted}.")
    return "Shots to the head met 10 with the helmet."


RIOT_LIMBS = ("Torso", "Left Arm", "Right Arm", "Left Leg", "Right Leg")
RIOT_GUNNER = [f"RiotArmor_{zone}_Gunner" for zone in RIOT_LIMBS] + ["RiotArmor_Gorget Logo_Gunners", "RiotArmor_Chest Emblem_Gunners"]
RIOT_HEAVY = ["RiotArmor_Torso_Medium"] + [f"RiotArmor_{zone}_Heavy" for zone in RIOT_LIMBS[1:]]
RIOT_HEAD = ["RiotHelmet_Color_Gunner", "RiotHelmet_Symbol_Kill Count", "RiotHelmet_Plating_Tactical Mask with Armor Plating"]
RIOT_MASKED = ["RiotHelmet_Mask_Elite Riot Mask", "RiotHelmet_Eye Mod_Night Vision Goggles", "RiotHelmet_Headlamp_Tactical Red Headlamp"]


@check("riot-looks", fault=no_parts, left="Whether they look right, on the pictures.")
def riot_looks(game, kit):
    series = [("riot-1-light", RIOT, [], (5, 5)), ("riot-2-heavy", RIOT, RIOT_HEAVY, (5, 5)), ("riot-3-gunner", RIOT, RIOT_GUNNER, (5, 5)),
              ("riot-4-helmet", RIOT_HELMET, [], (1, 0)), ("riot-5-helmet-gunner", RIOT_HELMET, RIOT_HEAD, (1, 0)),
              ("riot-6-helmet-mask-goggles-lamp", RIOT_HELMET, RIOT_MASKED, (1, 0))]
    seen = {}
    for name, armor, chosen, _ in series:
        game.slots.renew(game.claim, 20)
        empty_hands(game)
        form = suit(game, armor, chosen)
        old = len(game.log("SuitParts") or "")
        with wearer(game, form, **(dict(distance=65, pitch=0) if armor == RIOT_HELMET else {})):
            new = re.findall(rf"{form}: (\d+) of \d+ parts shown, (\d+) painted", (game.log("SuitParts") or "")[old:])
            seen[name] = tuple(map(int, new[-1])) if new else (0, 0)
            game.run("tm", "!wait 0.5")
            try:
                picture(game, name)
            finally:
                game.run("tm")
    if wrong := {name: seen[name] for name, _, _, counts in series if seen[name] != counts}:
        raise Wrong(f"Parts shown and painted were {wrong}.")
    return "The Riot armor and helmet show as many parts as they should."
