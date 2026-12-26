"""Do the receivers of IronManAttachments.esp give each gun exactly the fire modes in their name? attachments.json lists every
common gun with the receivers its workbench offers; tools/attachment-pass/checklist.py writes it.

python check.py --file extra/attachments.py ...

Set ATTACHMENTS_PART=2/3 to go through only the second third of the guns, so that several sessions can share the work. The checks
of single guns run in part 1 only. ATTACHMENTS_GUNS=AKM looks only at the guns with that name. Attaching goes through the game's own script function, so what the workbench lists isn't covered."""
import contextlib
import json
import os
import re
from pathlib import Path

from checks import CantTell, Wrong, check
from session import MENUS

GUNS = json.loads((Path(__file__).parent / "attachments.json").read_text(encoding="utf-8"))
PART, PARTS = map(int, os.environ.get("ATTACHMENTS_PART", "1/1").split("/"))
if only := os.environ.get("ATTACHMENTS_GUNS"):
    LOOK_AT = [g for g in GUNS if g["name"].lower() == only.lower()]
else:
    LOOK_AT = GUNS[PART - 1::PARTS]
SEMI, AUTO = "Semi-auto", "Full auto"       # as Select Fire logs them
AUTOMATIC = {"semi": False, "autoonly": True}       # receivers that leave no choice
MK12 = "combinedarmsexpack.esp", "001F1B"
MP5 = "hk_mp5.esp", "000F99"
UMP = "hk_ump.esp", "000FCE"
M4A1 = "mwiim4.esp", "000001"
G3 = "g3family.esp", "000F99"
AUG = "aug-a1.esp", "000FAD"
B93R = "cwraffica.esp", "000F99"
# Uniques are not in attachments.json.
AUTO9 = dict(name="Auto-9", plugin="cwraffica.esp", id="000743", modes=["burst", "semi"], rounds=3,
             receivers=[dict(mode="burst", plugin="cwraffica.esp", id="000EE2")])
FAMAS = "giat_famas.esp", "000FF1"
FELIN = {"stock semi": "000001", "semi": "000028", "full auto and burst": "000004"}
# Barrels and capacitors make these automatic, and some copies come with one.
BY_OTHER_PARTS = {"mica-t6m_emd.esp": ["0001C3"], "t6m_lasercannon.esp": ["000172"], "fallout4.esm": ["0FF995"], "dlcrobot.esm": ["003E07"]}
faulty = {"guns": None}


def gun_of(plugin, id):
    return next(g for g in GUNS if (g["plugin"], g["id"]) == (plugin, id))


def burst(gun):
    return f"{gun['rounds']}-round burst"


def gives(gun, mode):
    """The modes that N goes through on this gun with this receiver."""
    return {"auto": {SEMI, AUTO}, "burst": {SEMI, burst(gun)}, "both": {SEMI, burst(gun), AUTO}}.get(mode, set())


def receiver(gun, mode):
    return next((r["plugin"], r["id"]) for r in gun["receivers"] if r["mode"] == mode)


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


def modes(game, form):
    """The modes that N goes through, from Select Fire's log. Empty if the gun has only one."""
    old = len(game.log("SelectFire") or "")
    game.run(*["!press 78", "!wait 0.6"] * 4)
    said = (game.log("SelectFire") or "")[old:]
    found = re.findall(rf"weapon {form} is now in (.+)", said)
    if not found and f"weapon {form} has no select fire receiver" not in said:
        raise CantTell("Select Fire didn't answer to N")
    return {m.strip() for m in found}


def words(found):
    return ", ".join(sorted(found)) or "one mode"


@contextlib.contextmanager
def wrong_receivers(game, kit):
    """Every part that is attached is the M4A1's instead, which fits no other gun, on the first few guns."""
    right, globals()["attach"] = attach, lambda game, gun, part: right(game, gun, ("mwiim4.esp", "000210"))
    faulty["guns"] = 8
    try:
        yield
    finally:
        globals()["attach"], faulty["guns"] = right, None


def look_at(game, gun):
    """What is wrong with this gun, as it comes and with each receiver."""
    form, held = take(game, gun)
    wrong = []
    if held["ammo"] == "00000000" or held["capacity"] < 1:
        wrong.append(f"as it comes it has ammo {held['ammo']} and room for {held['capacity']}")
    found = modes(game, form)
    offered = [gives(gun, r["mode"]) for r in gun["receivers"]]
    allowed = offered or [{{"semi": SEMI, "burst": burst(gun), "auto": AUTO}[m] for m in gun["modes"]}]      # no receivers: the modes it should have
    if found and found not in allowed:
        wrong.append(f"as it comes N gives {words(found)}")
    if not offered and len(gun["modes"]) == 1 and gun["id"] not in BY_OTHER_PARTS.get(gun["plugin"], ()) and held["automatic"] != (gun["modes"] == ["auto"]):
        wrong.append(f"as it comes it is {'automatic' if held['automatic'] else 'semi'}, but should be {gun['modes'][0]}")
    for r in gun["receivers"]:
        attach(game, form, (r["plugin"], r["id"]))
        held = in_hand(game, form)
        found = modes(game, form)
        if game.form(r["plugin"], r["id"]) not in held["parts"]:
            wrong.append(f"receiver {r['mode']} ({r['plugin']} {r['id']}) didn't go on the gun")
        elif found != gives(gun, r["mode"]):
            wrong.append(f"receiver {r['mode']} ({r['plugin']} {r['id']}) gives {words(found)}")
        elif held["automatic"] != AUTOMATIC.get(r["mode"], held["automatic"]):
            wrong.append(f"receiver {r['mode']} ({r['plugin']} {r['id']}) leaves it {'automatic' if held['automatic'] else 'semi'}")
        if held["ammo"] == "00000000" or held["capacity"] < 1:
            wrong.append(f"with receiver {r['mode']} it has ammo {held['ammo']} and room for {held['capacity']}")
    game.run(f"player.removeitem {form} 99")
    return wrong


@check(f"receivers-{PART}-of-{PARTS}", fault=wrong_receivers)
def receivers(game, kit):
    guns = LOOK_AT
    guns = [g for g in guns if g["receivers"]][:faulty["guns"]] if faulty["guns"] else guns
    bad, unclear = [], []
    for gun in guns:
        name = f"{gun['name']} ({gun['plugin']})"
        try:
            wrong = look_at(game, gun)
        except CantTell as error:
            unclear.append(name)
            wrong = [f"couldn't tell: {error}"]
        else:
            bad += [f"{name}: {w}" for w in wrong]
        print(f"{name}: {'; '.join(wrong) or 'right'}", flush=True)
        game.slots.renew(game.claim, 20)
    if bad:
        raise Wrong(f"{len(bad)} faults: {'; '.join(bad)}.")
    if len(unclear) > len(guns) / 10:
        raise CantTell(f"{len(unclear)} of {len(guns)} guns couldn't be looked at: {', '.join(unclear)}")
    count = sum(len(g["receivers"]) for g in guns)
    return f"{len(guns) - len(unclear)} guns have the right fire modes, as they come and with each of their {count} receivers." + (
        f" Not looked at: {', '.join(unclear)}." if unclear else "")


def switch_to(game, gun, wanted):
    """Presses N until Select Fire says that the gun is in this mode."""
    for _ in range(4):
        said = re.findall(r"is now in (.+)", game.log("SelectFire") or "")
        if said and said[-1].strip() == wanted:
            return
        game.settle()
        game.run("!press 78", "!wait 0.7")
    raise Wrong(f"N never gets the {gun['name']} to {wanted}.")


def fired(game, gun, mode, wanted):
    """Rounds from a tap and from holding the trigger for a second, in this mode."""
    switch_to(game, gun, wanted)
    game.settle()
    return game.shots(0.1), game.shots(1)


@contextlib.contextmanager
def wrong_burst(game, kit):
    """The 93R gets its burst receiver, in burst, where it should have the Semi one."""
    faulty["guns"] = 1
    try:
        yield
    finally:
        faulty["guns"] = None


def one_pull(game, kit, view="First"):
    """The Beretta 93R's own single-shot animation fires three times. Its Semi receiver must still fire one round."""
    gun = gun_of(*B93R)
    form, held = take(game, gun)
    game.carry(held["ammo"], 200)
    attach(game, form, receiver(gun, "burst" if faulty["guns"] else "semi"))
    game.hold(form)
    if faulty["guns"]:
        fired(game, gun, "burst", burst(gun))
    game.view(view)
    game.settle()
    pulls = [game.shots(0.1) for _ in range(5)]
    if pulls != [1] * 5:
        raise Wrong(f"Five pulls with the 93R's Semi receiver fired {pulls}.")
    return "Five pulls with the 93R's Semi receiver fired one round each."


def quick_pulls(game, kit, which, mode):
    """Eight pulls that come soon after another all fire. The 93R's own wait between shots, 0.55 s, was meant for a burst per pull.
    mode is the receiver; one that can burst is switched to semi."""
    gun = which if isinstance(which, dict) else gun_of(*which)
    form, held = take(game, gun)
    game.carry(held["ammo"], 200)
    attach(game, form, receiver(gun, "burst" if faulty["guns"] else mode))
    counts = []
    for gap in (0.25, 0.3, 0.4):
        game.hold(form)
        if mode == "burst" or faulty["guns"]:
            switch_to(game, gun, burst(gun) if faulty["guns"] else SEMI)
        game.settle()
        before = game.state()["gun"]["loaded"]
        if before < 8:
            raise CantTell(f"only {before} rounds are loaded")
        game.run(*["!press PrimaryAttack 0.05", f"!wait {gap}"] * 8, "!wait 1.5")
        counts.append(before - game.state()["gun"]["loaded"])
    if counts != [8] * 3:
        raise Wrong(f"Eight pulls of the {gun['name']} in semi, 0.25, 0.3 and 0.4 s apart, fired {counts} rounds instead of 8 each time.")
    return f"Eight pulls of the {gun['name']} in semi, 0.25, 0.3 and 0.4 s apart, fired 8 rounds each time."


@contextlib.contextmanager
def plain_auto9(game, kit):
    """The Auto-9 gets its own full auto part, which carries no mode for N."""
    right, AUTO9["receivers"][0]["id"] = AUTO9["receivers"][0]["id"], "00067D"
    try:
        yield
    finally:
        AUTO9["receivers"][0]["id"] = right


@contextlib.contextmanager
def semi_instead(game, kit):
    """The gun gets its Semi receiver, because many guns come with the one for every mode already on them."""
    right, globals()["receiver"] = receiver, lambda gun, mode: right(gun, "semi")
    try:
        yield
    finally:
        globals()["receiver"] = right


def shooting(id, which, mode, view="First", fault=semi_instead):
    @check(id, fault=fault)
    def run(game, kit):
        gun = which if isinstance(which, dict) else gun_of(*which)
        form, held = take(game, gun)
        game.carry(held["ammo"], 400)
        attach(game, form, receiver(gun, mode))
        game.hold(form)
        game.view(view)
        told = []
        for wanted in sorted(gives(gun, mode), reverse=True):
            tap, held = fired(game, gun, mode, wanted)
            right = {SEMI: (tap, held) == (1, 1), burst(gun): (tap, held) == (gun["rounds"],) * 2, AUTO: held >= 5}[wanted]
            told.append(f"{wanted}: {tap} and {held}")
            if not right:
                raise Wrong(f"The {gun['name']} with receiver {mode} fired this for a tap and for a second: {'; '.join(told)}.")
            game.hold(form)
        return f"The {gun['name']} with receiver {mode} fires this for a tap and for a second: {'; '.join(told)}."


def sight_place(game, form):
    """Where the gun is as seen from the eye, while aiming."""
    in_hand(game, form)
    game.view("First")
    said = game.run("!press SecondaryAttack 2.5", "!wait 1.8", "!state", "!wait 1.5")[2]
    place = json.loads(said)["gun"]["place"]
    if not place:
        raise CantTell("the game didn't say where the gun is")
    return place


@contextlib.contextmanager
def ordinary_famas(game, kit):
    """The FELIN's own semi receiver swapped for the ordinary FAMAS's, whose sights sit elsewhere."""
    right, FELIN["semi"] = FELIN["semi"], receiver(gun_of(*FAMAS), "semi")[1]
    try:
        yield
    finally:
        FELIN["semi"] = right


def felin(game, kit):
    form, _ = take(game, gun_of(*FAMAS))
    places = {}
    for name, id in FELIN.items():
        attach(game, form, (FAMAS[0], id))
        places[name] = sight_place(game, form)
    stock = places["stock semi"]
    off = {n: max(abs(a - b) for a, b in zip(p, stock)) for n, p in places.items()}
    attach(game, form, (FAMAS[0], FELIN["stock semi"]))
    again = sight_place(game, form)
    if max(abs(a - b) for a, b in zip(again, stock)) > 0.1:
        raise CantTell(f"the place isn't steady: with the same untouched receiver it was {stock} and then {again}")
    if max(off.values()) > 0.1:
        raise Wrong(f"Aiming, the FAMAS FELIN isn't where it is with its own untouched receiver: {places}.")
    return f"Aiming, the FAMAS FELIN sits in the same place with our receivers as with its own untouched one: {places}."


# Parts that take most of the magazine away: the gun, the parts, and the rounds it should hold, or None for at least one.
SMALL = {
    "musket-sniper-barrel": (("fallout4.esm", "01DACF"), [("attachpack.esp", "0FC851")], None),
    "musket-sniper-barrel-bracket": (("fallout4.esm", "01DACF"), [("attachpack.esp", "0FC852")], None),
    "plasma-launcher-barrel": (("fallout4.esm", "100AE9"), [("attachpack.esp", "09A46E")], None),
    "eg7p-blue-shotgun": (("eg7.esp", "000915"), [("eg7.esp", "000877"), ("eg7.esp", "000883")], 40),
    "eg7p-blue-sniper": (("eg7.esp", "000915"), [("eg7.esp", "000877"), ("eg7.esp", "000888")], 20),
}
CRANKS = {2: "02C0D3", 3: "04455F", 4: "044560", 5: "0A0667", 6: "0A0668"}       # the Laser Musket's capacitors
for n, capacitor in CRANKS.items():
    SMALL[f"musket-{n}-cranks"] = ("fallout4.esm", "01DACF"), [("fallout4.esm", capacitor)], n
    # The sniper barrel takes one crank off.
    SMALL[f"musket-{n}-cranks-sniper-barrel"] = ("fallout4.esm", "01DACF"), [("fallout4.esm", capacitor), ("attachpack.esp", "0FC851")], None


def magazine(id, which, parts, wanted):
    @contextlib.contextmanager
    def other_size(game, kit):
        nonlocal wanted
        right, wanted = wanted, 9999
        try:
            yield
        finally:
            wanted = right

    @check(id, fault=other_size)
    def run(game, kit):
        form, before = take(game, dict(plugin=which[0], id=which[1]))
        for part in parts:
            attach(game, form, part)
        held = in_hand(game, form)
        if missing := [p for p in parts if game.form(*p) not in held["parts"]]:
            raise CantTell(f"these parts didn't go on the gun: {missing}")
        room = held["capacity"]
        if not 0 < room < 10000 or wanted not in (None, room):
            raise Wrong(f"The {held['name']} has room for {room}, but should have {wanted or 'at least 1'}. It came with room for {before['capacity']}.")
        return f"The {held['name']} has room for {room}. It came with room for {before['capacity']}."


FRESH = [20, 100]       # the smallest and largest magazine that a new EG-7P may come with


@contextlib.contextmanager
def other_sizes(game, kit):
    right, FRESH[:] = FRESH[:], [9999, 9999]
    try:
        yield
    finally:
        FRESH[:] = right


def fresh(game, kit):
    """New copies come with random parts. Some had room for 65516 rounds."""
    low, high = FRESH
    rooms = [take(game, gun_of("eg7.esp", "000915"))[1]["capacity"] for _ in range(12)]
    if not all(low <= r <= high for r in rooms):
        raise Wrong(f"12 new EG-7Ps have room for {rooms}, but it should be {low} to {high}.")
    return f"12 new EG-7Ps have room for {rooms}."


if PART == 1:
    check("eg7p-fresh", fault=other_sizes)(fresh)
    for id, (which, parts, wanted) in SMALL.items():
        magazine(id, which, parts, wanted)
    shooting("mk12-full-auto", MK12, "auto")
    shooting("mp5-burst", MP5, "burst")
    shooting("mp5-both", MP5, "both")
    shooting("ump-burst", UMP, "burst")
    shooting("ump-both", UMP, "both")
    shooting("m4a1-both", M4A1, "both")
    shooting("m4a1-burst", M4A1, "burst")
    shooting("g3-both", G3, "both")
    shooting("aug-both", AUG, "both")
    shooting("93r-burst", B93R, "burst")
    check("93r-semi", fault=wrong_burst)(one_pull)
    check("93r-semi-third-person", fault=wrong_burst)(lambda game, kit: one_pull(game, kit, "Third"))
    check("93r-semi-quick-pulls", fault=wrong_burst)(lambda game, kit: quick_pulls(game, kit, B93R, "semi"))
    check("93r-burst-quick-semi", fault=wrong_burst)(lambda game, kit: quick_pulls(game, kit, B93R, "burst"))
    check("auto9-quick-semi", fault=wrong_burst)(lambda game, kit: quick_pulls(game, kit, AUTO9, "burst"))
    shooting("93r-burst-third-person", B93R, "burst", "Third")
    shooting("auto9-burst", AUTO9, "burst", fault=plain_auto9)
    check("felin-sights", fault=ordinary_famas)(felin)
