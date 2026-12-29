"""Do the shared sights, muzzle devices and magazines of IronManSharedParts.esp and the stocks, grips, rail attachments and
handguards of IronManSharedFurniture.esp go on their guns, and do the shared magazines reload? The same for the pistol and AK
parts of IronManSharedPistols.esp and IronManSharedAK.esp. shared_parts.json, shared_furniture.json, shared_pistols.json and
shared_ak.json list every gun with the new parts of its slots; checklist.py, furnchecklist.py and pairchecklist.py in
tools/shared-attachments write them.

python check.py --file extra/shared_parts.py ...

SHARED_GUNS="MK18.esp" looks only at guns of that plugin, SHARED_LIST="parts", "furniture", "pistols", "ak" or
"others" at one of the lists. Attaching goes through the game's own script function, so what the workbench lists isn't covered. Whether a
part looks right on the gun is for pictures.py."""
import contextlib
import json
import os
from pathlib import Path

from checks import CantTell, Wrong, check
from session import MENUS

LISTS = {n: json.loads((Path(__file__).parent / f"shared_{n}.json").read_text(encoding="utf-8")) for n in ("parts", "furniture", "pistols", "ak", "others")}
ALL = LISTS["parts"]
only = os.environ.get("SHARED_GUNS")
GUNS = [g for n, guns in LISTS.items() if os.environ.get("SHARED_LIST") in (None, n) for g in guns if only in (None, g["plugin"])]
OURS = "IronManSharedParts.esp"
broken = {"on": False}


# The same as in attachments.py. Importing that file would add its checks to this run.
def attach(game, gun, part):
    game.run(f"player.cf \"ObjectReference.AttachModToInventoryItem\" {gun} {game.form(*part)}", "!wait 1")


def take(game, gun):
    """A new one of this gun, in hand. The one before goes, so that a part can't end up on another copy."""
    form = game.form(gun["plugin"], gun["id"])
    game.run(f"player.removeitem {form} 99", f"player.additem {form} 1", "!wait 0.7")
    if "ExamineMenu" in game.state()["menus"]:
        game.run('cgf "UI.CloseMenu" "ExamineMenu"', "!wait 2")
    return form, in_hand(game, form)


def in_hand(game, form):
    for _ in range(8):       # some guns, such as the Mk 12, take long to draw
        s = game.state()
        if s["paused"] or set(s["menus"]) - MENUS:
            raise CantTell(f"menus are open: {s['menus']}")
        if not s["gun"] or s["gun"]["id"] != form:
            game.run(f"player.equipitem {form}", "!wait 1.5")
        elif not s["drawn"]:
            game.run("!press ReadyWeapon", "!wait 1.5")
        elif s["gun_state"] in game.BUSY:
            game.run("!wait 1")
        else:
            return s["gun"]
    raise CantTell("it never was in hand and drawn")


@contextlib.contextmanager
def another_guns_part(game, kit):
    """Every part is a muzzle device made for another gun."""
    broken["on"] = True
    try:
        yield
    finally:
        broken["on"] = False


def which(gun, part):
    if not broken["on"]:
        return part.get("plugin", OURS), part["id"]
    other = next(g for g in ALL if g["plugin"] != gun["plugin"] and g["plugin"] in ("BO24coslo.esp", "MK18.esp"))
    return OURS, next(p for p in other["parts"] if p["kind"] == "muzzle")["id"]


def new_one(game, gun):
    """One in hand with the receiver, guard or barrel that offers the slots: new copies come with random parts."""
    form, _ = take(game, gun)
    for part in gun["first"]:
        attach(game, form, part)
    return form


def every_part(gun):
    @check(f"shared-{gun['key']}", fault=another_guns_part)
    def run(game, kit):
        form = new_one(game, gun)
        wrong, parts = [], gun["parts"][:3] if broken["on"] else gun["parts"]
        for part in parts:
            attach(game, form, which(gun, part))
            held = in_hand(game, form)
            if game.form(part.get("plugin", OURS), part["id"]) not in held["parts"]:
                wrong.append(f"{part['name']} didn't go on")
            elif held["ammo"] == "00000000" or held["capacity"] < 1:
                wrong.append(f"with {part['name']} it has ammo {held['ammo']} and room for {held['capacity']}")
            game.slots.renew(game.claim, 20)
        game.run(f"player.removeitem {form} 99")
        if wrong:
            raise Wrong(f"{gun['name']}: {len(wrong)} of {len(parts)} shared parts are wrong: {'; '.join(wrong[:6])}.")
        return f"All {len(parts)} shared parts go on the {gun['name']}."


def magazines(gun):
    parts = [p for p in gun["parts"] if p["kind"] == "magazine"]

    @contextlib.contextmanager
    def no_ammo(game, kit):
        broken["on"] = "empty"
        try:
            yield
        finally:
            broken["on"] = False

    @check(f"shared-mags-{gun['key']}", fault=no_ammo)
    def run(game, kit):
        form = new_one(game, gun)
        told, wrong = [], []
        # Someone who hears the shots starts a fight, and in a fight the spare magazines aren't filled up. So everyone else leaves.
        others = [a["id"] for a in game.actors() if not a["dead"]]
        game.run(*(f"{a}.disable" for a in others), "!wait 8")
        try:
            for part in parts[:1] if broken["on"] else parts:
                attach(game, form, (part.get("plugin", OURS), part["id"]))
                held = in_hand(game, form)
                if game.form(part.get("plugin", OURS), part["id"]) not in held["parts"]:
                    raise CantTell(f"{part['name']} didn't go on")
                room = held["capacity"]
                game.hold(form, held["ammo"], room if broken["on"] else 400)
                for _ in range(3):
                    game.settle()
                    game.view("First")   # the game goes to third person by itself, and there a short press only raises a lowered gun
                    if game.shots(0.1) > 0:
                        break
                    game.run("!press ReadyWeapon", "!wait 2")
                else:
                    raise CantTell(f"the gun didn't fire with {part['name']}")
                before = game.state()["gun"]["loaded"]
                if broken["on"]:
                    game.run(f"player.removeitem {held['ammo']} 9999")
                game.run("!press ReadyWeapon", "!wait 6")
                after = game.state()["gun"]["loaded"]
                game.run("!wait 8")       # the Magazines plugin fills the spares up after 5 seconds without a fight or a shot
                told.append(f"{part['name']} {before} to {after} of {room}")
                if after < room or before >= room:
                    wrong.append(told[-1])
        finally:
            game.run(*(f"{a}.enable" for a in others), "!wait 1")
        if wrong:
            raise Wrong(f"{gun['name']}, reloads that didn't fill the magazine: {'; '.join(wrong)}.")
        return f"The {gun['name']} reloads with every shared magazine: {'; '.join(told)}."


for g in GUNS:
    every_part(g)
    if any(p["kind"] == "magazine" for p in g["parts"]):
        magazines(g)
