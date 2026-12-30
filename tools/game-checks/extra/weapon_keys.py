"""The keys of the weapon slots (Field Inventory, 0.9.1 or newer): 1 sidearm, 2 and 3 primaries, 4 melee.

python check.py --file extra/weapon_keys.py ..."""
import contextlib
import re

from checks import M4, MP5, Wrong, check
from session import CantTell

# The M9: a 10mm can get an automatic receiver, and then it is a primary.
PISTOL, KNIFE = ("combinedarmsnv.esp", "00A94A"), ("Fallout4.esm", "0913CA")
SLOTS = {1: ("sidearm", PISTOL), 2: ("first primary", M4), 3: ("second primary", MP5), 4: ("melee weapon", KNIFE)}
mixed_up = {"on": False}


@contextlib.contextmanager
def other_keys(game, kit):
    """Presses the key next to the one that is meant."""
    mixed_up["on"] = True
    try:
        yield
    finally:
        mixed_up["on"] = False


def press(game, key):
    game.run(f"!press {48 + (key % 4 + 1 if mixed_up['on'] else key)}", "!wait 2.5")


def in_hand(game, item):
    return game.number(f"player.getequipped {game.form(*item)}") == 1


def fill_slots(game):
    """The console equips without asking for a slot. A weapon in hand gets a free one when a save loads."""
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    game.reload()
    for key in 2, 3, 1, 4:
        name, item = SLOTS[key]
        # The game gives a new gun random parts, and a pistol with an automatic receiver or a stock is a primary,
        # which gets no slot when both are taken. Then another one is made.
        for _ in range(8):
            form = game.form(*item)
            since = len(game.log("FieldInventory") or "")
            game.run(f"player.additem {form} 1", "!wait 0.5", f"player.equipitem {form}", "!wait 1.5")
            if not in_hand(game, item):
                raise CantTell(f"the {name} never was in hand")
            game.reload()
            if re.search(rf"{form} is now equipped, from slot", game.log("FieldInventory")[since:]):
                break
            game.run(f"player.unequipitem {form}", f"player.removeitem {form} 1", "!wait 1")
        else:
            raise CantTell(f"the {name} got no slot in 8 tries")


@check("weapon-keys", fault=other_keys)
def weapon_keys(game, kit):
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    try:
        fill_slots(game)
        since = len(game.log("FieldInventory") or "")
        for key in 1, 2, 3, 4, 2:
            name, item = SLOTS[key]
            press(game, key)
            if not in_hand(game, item):
                raise Wrong(f"Key {key} doesn't bring up the {name}. The log says: {re.findall(r'weapon key: .*', game.log('FieldInventory')[since:])[-1:]}")
            if not game.state()["drawn"]:
                raise Wrong(f"Key {key} equips the {name}, but it stays down.")
        press(game, 2)
        if game.state()["drawn"] or not in_hand(game, M4):
            raise Wrong("Pressing the same key again doesn't put the gun away, or takes it out of its slot.")
        press(game, 2)
        if not game.state()["drawn"]:
            raise Wrong("After a gun was put away, its key doesn't raise it again.")
        press(game, 2)
        press(game, 3)
        if not in_hand(game, MP5) or not game.state()["drawn"]:
            raise Wrong("With the hands empty, a key doesn't bring up another gun.")
        gun = game.form(*M4)
        game.run(f"player.removeitem {gun} 1", "!wait 1")
        press(game, 2)
        if not in_hand(game, MP5):
            raise Wrong("The key of an empty slot changes what is in hand.")
        if not re.search(r"weapon key: slot 0 is empty", game.log("FieldInventory")[since:]):
            raise Wrong("The key of an empty slot says nothing.")
    finally:
        game.run(*(f"{p}.enable" for p in people), "!wait 1")
    return "Keys 1 to 4 bring up the sidearm, both primaries and the melee weapon. The same key again puts a gun away and raises it, and an empty slot changes nothing."
