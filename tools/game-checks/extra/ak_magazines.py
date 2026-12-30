"""The shared US Palm AK magazine of IronManSharedAK.esp on each of its guns. Three of its models had a broken text number and
could crash the game when the gun was drawn (builds ec45ac37 to cfc2a8a4). A crash ends the copy, and check.py reports that.

python check.py --file extra/ak_magazines.py ..."""
import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from attachments import attach, take        # noqa: E402
from checks import Wrong, check             # noqa: E402
from reload_key import nobody_near, spares_filled       # noqa: E402
from session import CantTell                # noqa: E402

AK = "IronManSharedAK.esp"
# Gun, the receiver or guard that offers its slots, and the magazine part for its mod.
GUNS = [("AK-47", "MW1Akilo47.esp", "000001", ["00000A", "000037"], "0009B2"), ("AKM", "MW1Akilo47.esp", "000234", ["00026D"], "0009B2"),
        ("AK-74", "MW1Akilo47.esp", "000235", ["000174"], "0009B2"), ("Type 56", "Aks of the wasteland.esp", "000001", ["00001C"], "0009B4"),
        ("AKM (Combined Arms)", "CombinedArmsNV.esp", "047465", ["000F99", "000F9E"], "0009B6")]
spares = {"some": True}


@contextlib.contextmanager
def nothing_to_load(game, kit):
    spares["some"] = False
    try:
        yield
    finally:
        spares["some"] = True


def installed(game, guns):
    """The guns that this mod list has with their magazine part, and the names of the others. A gun's mod, or its part, can be gone
    since this list was written."""
    here, gone = [], []
    for gun in guns:
        try:
            game.form(gun[1], gun[2])
            game.form(AK, gun[4])
            here.append(gun)
        except CantTell:
            gone.append(gun[0])
    if not here:
        raise CantTell(f"none of these guns is in the game: {', '.join(gone)}")
    return here, gone


@check("us-palm-magazine", fault=nothing_to_load, left="Whether the magazine looks right in the hand.")
def palm(game, kit):
    wrong, told = [], []
    guns, gone = installed(game, GUNS)
    with nobody_near(game):
        for name, plugin, id, first, magazine in guns if spares["some"] else guns[:1]:
            form, _ = take(game, {"plugin": plugin, "id": id})
            for part in first:
                attach(game, form, (plugin, part))
            attach(game, form, (AK, magazine))
            held = game.state()["gun"]
            if not held or game.form(AK, magazine) not in held["parts"]:
                raise CantTell(f"the magazine didn't go on the {name}")
            ammo, room = held["ammo"], held["capacity"]
            for person in ("Third", "First"):       # the model is loaded for each view, and again each time the gun is drawn
                game.view(person)
                game.run("player.unequipitem " + form, "!wait 1")
                held = game.hold(form, ammo, 300 if spares["some"] else room)
                game.settle()
                # In third person the gun is lowered between shots, and a shorter press ends before it is up.
                if game.shots(0.3 if person == "Third" else 0.1) < 1:
                    raise CantTell(f"the {name} didn't fire in {person.lower()} person")
                before = game.state()["gun"]["loaded"]
                if spares["some"]:
                    spares_filled(game)     # without a full spare magazine the reload is slow or refused
                else:
                    game.run(f"player.removeitem {ammo} 9999")
                game.run("!press ReadyWeapon", "!wait 6")
                after = game.state()["gun"]["loaded"]
                game.run("!wait 6")     # the Magazines plugin fills the spares up after 5 seconds of peace
                told.append(f"{name} {before} to {after} of {room}")
                if after < room:
                    wrong.append(told[-1])
            game.run(f"player.removeitem {form} 99")
            game.slots.renew(game.claim, 20)
    if wrong:
        raise Wrong(f"With the US Palm magazine a reload didn't fill the gun: {'; '.join(wrong)}.")
    return f"The US Palm magazine is drawn, fired and reloaded in both views without a crash: {'; '.join(told)}." + (f" Not in this list: {', '.join(gone)}." if gone else "")
