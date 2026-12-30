"""Game checks of IronManNewGuns.esp, for game-checks:

python check.py --file <this file> --list <a list with the two gun mods and the patch> ...

Set RIG_PICTURES to a folder to keep pictures of the bench."""
import json
import pathlib
import sys

from checks import M4, RIFLE_AMMO, Wrong, check, stat
from session import OPEN, CantTell

HERE = pathlib.Path(__file__).resolve().parents[1] / "game-checks" / "extra"
sys.path.append(str(HERE))
import rig  # noqa: E402
import weapon_bench as wb  # noqa: E402

MUNITIONS = "Munitions - An Ammo Expansion.esl"
FIVE, FIVE_AMMO = ("FN57.esp", "000F9B"), (MUNITIONS, "000717")
AN, AN_AMMO = ("MWAN94.esp", "006304"), (MUNITIONS, "0007A2")
AK, AK_AMMO = ("Zenit.esp", "00032B"), (MUNITIONS, "0007A2")


def take(game, gun, ammo):
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    return game.hold(game.form(*gun), game.form(*ammo), 400)


def gun(game):
    return game.state()["gun"]


def said(game):
    log = game.log("SelectFire") or ""
    form = gun(game)["id"]
    return [line.split("is now in ")[1].strip() for line in log.splitlines() if f"weapon {form} is now in " in line]


def reloads(game, emptied_by):
    """One shot and a reload, then the whole magazine and a reload."""
    notes = []
    game.settle()
    full = gun(game)["capacity"]
    game.shots(0.1)
    game.settle()
    before = gun(game)["loaded"]
    game.run("!press ReadyWeapon", "!wait 7")
    notes.append(f"tactical reload {before} -> {gun(game)['loaded']} of {full}")
    for _ in range(emptied_by):
        if gun(game)["loaded"] == 0:
            break
        game.run("!press PrimaryAttack 3", "!wait 3.5")
    empty = gun(game)["loaded"]
    game.run("!wait 4")
    if gun(game)["loaded"] == 0:
        game.run("!press ReadyWeapon", "!wait 8")
    notes.append(f"empty reload {empty} -> {gun(game)['loaded']} of {full}")
    if gun(game)["loaded"] < full:
        raise Wrong("; ".join(notes))
    return notes


@check("newguns-five", fault=stat("actionpoints", 0))
def five(game, kit):
    held = take(game, FIVE, FIVE_AMMO)
    notes = [f"gun {json.dumps(held)}"]
    notes.append(f"item {game.run('!item FN57.esp 000F9B')[0].strip()}")
    game.settle()
    notes.append(f"trigger held 1.5 s fired {game.shots(1.5)}")
    for _ in range(3):
        game.settle()
        game.run("!press 78", "!wait 1")
    notes.append(f"modes said after N: {said(game)}")
    notes += reloads(game, 30)
    return " | ".join(notes)


@check("newguns-an", fault=stat("actionpoints", 0))
def an(game, kit):
    held = take(game, AN, AN_AMMO)
    notes = [f"gun {json.dumps(held)}", f"item {game.run('!item MWAN94.esp 006304')[0].strip()}"]
    seen = {}
    for _ in range(4):
        game.settle()
        game.run("!press 78", "!wait 1")
        mode = (said(game) or ["?"])[-1]
        if mode in seen:
            continue
        game.settle()
        tap = game.shots(0.1)
        game.settle()
        seen[mode] = tap, game.shots(1.0)
        if gun(game)["loaded"] < 15:
            game.run("!press ReadyWeapon", "!wait 7")
    notes.append(f"modes and rounds for a tap, held 1 s: {seen}")
    for _ in range(3):
        if (said(game) or [""])[-1] == "Full auto":
            break
        game.settle()
        game.run("!press 78", "!wait 1")
    try:
        notes += reloads(game, 8)
    except Wrong as wrong:
        raise Wrong(" | ".join(notes) + " | " + str(wrong))
    return " | ".join(notes)


@check("newguns-rate", fault=stat("actionpoints", 0))
def rate(game, kit):
    """Rounds in one second of full auto, beside the AK-74M's."""
    found = []
    for name, weapon, ammo in (("AN-94", AN, AN_AMMO), ("AK-74M", AK, AK_AMMO)):
        held = take(game, weapon, ammo)
        for _ in range(3):
            if (said(game) or ["Full auto"])[-1] == "Full auto":
                break
            game.settle()
            game.run("!press 78", "!wait 1")
        game.settle()
        found.append(f"{name}: {game.shots(1.0)} rounds in 1 s, mode {(said(game) or ['as built'])[-1]}, damage {held.get('damage')}, gun {json.dumps(held)}")
    return " | ".join(found)


@check("newguns-bench", fault=stat("actionpoints", 0))
def bench(game, kit):
    """The bench with an installed gun first, then with each new one, all the same way."""
    found = []
    for name, weapon, ammo in (("m4", M4, RIFLE_AMMO), ("five", FIVE, FIVE_AMMO), ("an94", AN, AN_AMMO)):
        take(game, weapon, ammo)
        try:
            with wb.bench(game):
                rows = wb.page(game)
                for slot in range(len(rows["slots"])):
                    now = wb.page(game)
                    if now["slot"] != slot:
                        wb.step(game, now["slot"], slot)
                        now = wb.page(game)
                    found.append(f"{name} [{now['slots'][slot]['name']}]: " + ", ".join(m["name"] for m in now["mods"]))
                    rig.picture(game, f"{name}-bench-{slot:02d}")
                    if name == "m4":
                        break
        except (CantTell, Wrong) as why:
            found.append(f"{name}: DID NOT WORK: {why}; menus {game.state()['menus']}")
    return " | ".join(found)


@check("newguns-pictures", fault=stat("actionpoints", 0))
def pictures_of_guns(game, kit):
    """Each gun of PICTURE_SERIES from the hip and down the sights, at noon under a clear sky. Saved as RIG_PICTURES does."""
    import os
    from parts_and_reloads import fit
    from session import OPEN
    done = []
    for entry in json.loads(pathlib.Path(os.environ["PICTURE_SERIES"]).read_text(encoding="utf-8")):
        name = entry["item"]
        game.ready(OPEN)
        ammo = GUNS[entry["tag"]][1] if "tag" in entry else AN_AMMO if entry["gun"][0] == AN[0] else FIVE_AMMO
        held = take(game, entry["gun"], ammo)
        form = game.form(*entry["gun"])
        for part in entry.get("parts", []):
            fit(game, form, game.form(*part))
        game.view("First")
        game.run(f"fw {game.form('Fallout4.esm', '02B52A')}", "set gamehour to 12", "player.setangle x -20", "!wait 2")
        state = gun(game)
        done.append(f"{name}: parts {state.get('parts')}")
        if "hip" in entry["poses"]:
            game.run("!press SecondaryAttack 0.3", "!wait 0.8")     # raises the gun
            rig.picture(game, f"{name}-hip")
        if "aimed" in entry["poses"]:
            game.run("!press SecondaryAttack 6", "!wait 2")
            rig.picture(game, f"{name}-aimed")
            game.run("!wait 5")
    return " | ".join(done)


@check("newguns-activate", fault=stat("actionpoints", 0))
def activate(game, kit):
    """Does the weapon bench, and the armor bench, open with this gun in hand? Says what the player was doing if not."""
    import os
    plain = os.environ.get("NEWGUNS_NO_PATCH")      # without the patch each gun still takes the round its mod gave it
    guns = (("P320 (installed)", ("SigSauerP320.esp", "000F9B"), (MUNITIONS, "000FAF")),
            ("Five-seveN", FIVE, ("Fallout4.esm", "01F276") if plain else FIVE_AMMO),
            ("AN-94", AN, ("MWAN94.esp", "006455") if plain else AN_AMMO))
    found = []

    def now():
        s = game.state()
        return f"drawn {s['drawn']}, gun state {s['gun_state']}, menus {[m for m in s['menus'] if 'Menu' in m and m not in ('HUDMenu', 'ButtonBarMenu')]}"

    def attempt(label, bench, x, y):
        game.run(f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 0", "player.setangle x 25", "!wait 2")
        before = now()
        game.run(f"{game.form('Fallout4.esm', bench)}.activate player", "!wait 8")
        after = now()
        opened = "ExamineMenu" in game.state()["menus"]
        found.append(f"{label}: {'OPENED' if opened else 'did not open'} (before: {before}; after: {after})")
        if opened:
            game.run('cgf "UI.CloseMenu" "ExamineMenu"', "!wait 4")
        return opened

    for name, weapon, ammo in guns:
        take(game, weapon, ammo)
        if not attempt(f"{name}, gun out", "1AB704", -752, -254):
            game.run("!press ReadyWeapon 1.5", "!wait 4")
            attempt(f"{name}, holstered", "1AB704", -752, -254)
    return " | ".join(found)


# ---------- the further guns ----------
F4 = "Fallout4.esm"
ADVANCED = "Munitions - Advanced Calibers.esp"
A45, A9, A22 = (F4, "01F66A"), (MUNITIONS, "000FAF"), (MUNITIONS, "000FB1")
A556, A762, A12G, A50 = (F4, "01F278"), ("DLCNukaWorld.esm", "037897"), (F4, "01F673"), (F4, "01F279")
A4G, A939, A338, A408 = (MUNITIONS, "000005"), (MUNITIONS, "000030"), (ADVANCED, "0000AE"), (ADVANCED, "000019")
# tag: gun, ammo, has a second fire mode
GUNS = {
    "p220": (("SigSauerP220.esp", "0179A8"), A45, False),
    "p226": (("SigSauerP226.esp", "015298"), A9, False),
    "p322": (("SigSauerP322.esp", "014A09"), A22, False),
    "p365": (("SigSauerP365.esp", "015202"), A9, False),
    "hk45": (("HK45.esp", "00001E"), A45, False),
    "m2": (("M2Agency.esp", "000800"), A12G, False),
    "groza": (("Groza.esp", "000FF1"), A939, True),
    "ks23": (("PigAAMKS23.esp", "01277C"), A4G, False),
    "om50": (("Winters_Katt-AMR.esp", "000001"), A50, False),
    "l115": (("L118A2.esp", "000002"), A338, False),
    "c14": (("L118A2.esp", "00206C"), A338, False),
    "m200": (("[COD]BO6Hugo.esp", "006304"), A408, False),
    "hk433": (("[COD]BO6Kent.esp", "000F99"), A556, True),
    "ace": (("[COD]BO6Gilroy.esp", "000F99"), A762, True),
}


def fired_all(game, auto):
    """Fires the magazine empty, one press at a time. Says whether the gun reloaded by itself on the way."""
    last = gun(game)["loaded"]
    for _ in range(last + 4):
        if last == 0:
            return ""
        game.run(f"!press PrimaryAttack {3 if auto else 0.1}", f"!wait {3.5 if auto else 2.2}")
        now = gun(game)["loaded"]
        if now > last:
            return ", which it did by itself"
        last = now
    raise Wrong(f"{last} rounds would not fire")


def both_reloads(game, auto):
    game.settle(20)
    full = gun(game)["capacity"]
    game.run("!press PrimaryAttack 0.1", "!wait 2.5")
    game.settle(20)
    before = gun(game)["loaded"]
    game.run("!press ReadyWeapon", "!wait 9")
    game.settle(30)
    tactical = gun(game)["loaded"]
    itself = fired_all(game, auto)
    if not itself:
        game.run("!wait 5")
        if gun(game)["loaded"] == 0:
            game.run("!press ReadyWeapon", "!wait 9")
        game.settle(30)
    empty = gun(game)["loaded"]
    text = f"tactical reload {before} -> {tactical} of {full}, empty reload -> {empty}{itself}"
    if tactical < full or (empty < full and not itself):
        raise Wrong(text)
    return text


def bench_rows(game, name):
    found = []
    with wb.bench(game):
        for slot in range(len(wb.page(game)["slots"])):
            now = wb.page(game)
            if now["slot"] != slot:
                wb.step(game, now["slot"], slot)
                now = wb.page(game)
            found.append(f"[{now['slots'][slot]['name']}] " + ", ".join(m["name"] for m in now["mods"]))
            rig.picture(game, f"{name}-bench-{slot:02d}")
    return "; ".join(found)


def one_gun(tag):
    weapon, ammo, selects = GUNS[tag]

    def run(game, kit):
        notes, wrong = [], []
        held = take(game, weapon, ammo)
        notes.append(f"gun {json.dumps(held)}")
        notes.append(f"item {game.run(f'!item {weapon[0]} {weapon[1]}')[0].strip()}")
        for what, step in (
                ("fire", lambda: f"tap {game.shots(0.1)}, held 1 s {(game.settle(20), game.shots(1.0))[1]}"),
                ("other mode", lambda: other_mode(game) if selects else "none"),
                ("reloads", lambda: both_reloads(game, False)),
                ("bench", lambda: bench_rows(game, tag))):
            try:
                game.settle(20)
                if what == "bench":
                    take(game, weapon, ammo)
                notes.append(f"{what}: {step()}")
            except (CantTell, Wrong) as why:
                wrong.append(f"{what}: {why}; menus {game.state()['menus']}")
        if wrong:
            raise Wrong(" | ".join(wrong + notes))
        return " | ".join(notes)

    check(f"newguns-{tag}", fault=stat("actionpoints", 0))(run)


def other_mode(game):
    game.settle(20)
    game.run("!press 78", "!wait 1.5")
    mode = (said(game) or ["?"])[-1]
    game.settle(20)
    text = f"{mode}: tap {game.shots(0.1)}, held 1 s {(game.settle(20), game.shots(1.0))[1]}"
    game.settle(20)
    game.run("!press 78", "!wait 1.5")
    return f"{text}, then {(said(game) or ['?'])[-1]}"


for tag in GUNS:
    one_gun(tag)


GRENADES = "BH_GrenadePack_Russian.esp"
THROWN = {"000001": "RGD-5", "000005": "RG-42", "000007": "RGN", "000009": "RGO", "00000D": "F-1", "000010": "RPG-43",
          "000013": "Molotov", "00001E": "RGD-33", "000020": "RGD-33 AT", "000022": "VOG-17", "000025": "VOG-25"}
MINES = {"000019": "PFM-1", "000028": "PMN-4", "00002B": "TM-72", "00002E": "OZM-72"}
RAIDER = F4, "0758AF"


@check("newguns-grenades", fault=stat("actionpoints", 0))
def grenades(game, kit):
    """Each is thrown at the player's own feet, with health to spare. The health lost shows the blast."""
    others = [a["id"] for a in game.actors()]
    found, wrong = [], []
    take(game, ("SigSauerP320.esp", "000F9B"), (MUNITIONS, "000FAF"))       # the throw key needs a drawn gun
    game.run(*(f"{a}.disable" for a in others), "player.modav health 20000", "!wait 1")
    try:
        for number, name in THROWN.items():
            item = game.form(GRENADES, number)
            game.ready(OPEN)
            game.run(f"player.additem {item} 2", f"player.equipitem {item}", "!wait 1.5")
            if not game.state()["drawn"]:
                game.run("!press ReadyWeapon", "!wait 4")
            have = game.number(f"player.getitemcount {item}")
            game.run("player.resethealth", "player.setangle x 80", "!wait 1")
            health = game.number("player.getav health")
            game.run("!press Melee 1.2", "!wait 7")
            used = have - game.number(f"player.getitemcount {item}")
            lost = health - game.number("player.getav health")
            note = f"{name}: used {used:g}, player lost {lost:g}"
            found.append(note)
            if used != 1 or lost <= 0:
                wrong.append(note)
            game.run(f"player.removeitem {item} 5", "player.resethealth", "!wait 2")
    finally:
        game.run("player.modav health -20000", "player.resethealth", *(f"{a}.enable" for a in others), "!wait 1")
    if wrong:
        raise Wrong(f"not thrown or no blast seen: {wrong} | all: {found}")
    return " | ".join(found)


@check("newguns-mines", fault=stat("actionpoints", 0))
def mines(game, kit):
    """Each mine is put down, then an enemy without weapons is put where it lies. The base game's frag mine goes first."""
    others = [a["id"] for a in game.actors()]
    found, wrong = [], []
    take(game, ("SigSauerP320.esp", "000F9B"), (MUNITIONS, "000FAF"))
    game.run(*(f"{a}.disable" for a in others), "player.modav health 20000", "!wait 1")
    try:
        for plugin, number, name in [(F4, "0E56C2", "base game frag mine"), *((GRENADES, n, x) for n, x in MINES.items())]:
            item = game.form(plugin, number)
            game.ready(OPEN)
            game.run(f"player.additem {item} 2", f"player.equipitem {item}", "!wait 1.5")
            if not game.state()["drawn"]:
                game.run("!press ReadyWeapon", "!wait 4")
            have = game.number(f"player.getitemcount {item}")
            game.run("player.resethealth", "player.setangle x 80", "!wait 1")
            health = game.number("player.getav health")
            game.run("!press Melee 1.2", "!wait 4")
            used = have - game.number(f"player.getitemcount {item}")
            before = [a["id"] for a in game.actors()]
            game.run(f"player.placeatme {game.form(*RAIDER)} 1", "!wait 0.3")
            new = [a["id"] for a in game.actors() if a["id"] not in before]
            his = []
            if new:
                game.run(f"{new[0]}.removeallitems")
                for _ in range(4):
                    game.run("!wait 2")
                    his.append(game.number(f"{new[0]}.getav health"))
                game.run(f"{new[0]}.disable")
            note = f"{name}: used {used:g}, enemy health {his}, player lost {health - game.number('player.getav health'):g}"
            found.append(note)
            if used != 1 or not his or min(his) >= 100:
                wrong.append(note)
            game.run(f"player.removeitem {item} 5", "player.resethealth", "!wait 2")
    finally:
        game.run("player.modav health -20000", "player.resethealth", *(f"{a}.enable" for a in others), "!wait 1")
    if wrong:
        raise Wrong(f"no blast seen: {wrong} | all: {found}")
    return " | ".join(found)
