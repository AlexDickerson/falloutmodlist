"""The Codex of the inventory panel: does it count kills and pickups, do they survive a save, and what do its pages look like?

python check.py --file extra/codex.py --only codex-progress,codex-pages --list changes.json ...

changes.json adds the Field Inventory build. Its FieldInventory.ini needs bShowAll=1 for codex-pages. CODEX_PICTURES is the folder for
the pictures, which a person has to look at. The panel is open for them, and it reads the window's keys, not the console's."""
import os
import re
from pathlib import Path

from checks import CantTell, Wrong, check
from pictures import press, save, steady

# An enemy page's name and a list that the game makes it from.
ENEMIES = [("Raider", "fallout4.esm", "02898B"), ("Gunner", "fallout4.esm", "0DE964"), ("Super Mutant", "fallout4.esm", "0D228A"),
           ("Feral Ghoul", "fallout4.esm", "075337"), ("Deathclaw", "fallout4.esm", "075338"), ("Mole Rat", "fallout4.esm", "0342C9"),
           ("Protectron", "fallout4.esm", "106B07")]
ITEMS = [("mwiim4.esp", "000001"), ("fallout4.esm", "01F278"), ("ironmanoutfits.esp", "000836")]     # the M4A1, 5.56, BoS combat armor
LEFT, UP, RIGHT, DOWN, ESCAPE = 37, 38, 39, 40, 27


def lines(game, old):
    return [line for line in (game.log("FieldInventory") or "")[old:].splitlines() if "codex" in line]


def length(game):
    return len(game.log("FieldInventory") or "")


def kill_one(game, form):
    """Makes one, has the player kill it, and takes it away. Returns what the log said."""
    before, old = {a["id"] for a in game.actors()}, length(game)
    game.run("tcai", f"player.placeatme {form} 1", "!wait 2")
    new = [a["id"] for a in game.actors() if a["id"] not in before]
    if not new:
        raise CantTell(f"{form} made nobody")
    try:
        game.run(*(f'{n}.cf "Actor.Kill" 14' for n in new), "!wait 3")
        # The script function does nothing at times, with "No script named Actor is attached" in the log.
        alive = lambda: [a["id"] for a in game.actors() if a["id"] in new and not a.get("dead")]
        if left := alive():
            game.run(*(f"{n}.kill player" for n in left), "!wait 3")
        if left := alive():
            raise CantTell(f"{form}: {len(left)} of {len(new)} didn't die")
    finally:
        game.run(*(f"{n}.disable" for n in new), "tcai", "!wait 0.5")
    return len(new), [m.groups() for line in lines(game, old) if (m := re.search(r"killed ([0-9A-F]{8}), body from ([0-9A-F]{8})", line))]


@check("codex-progress")
def progress(game, kit):
    said, wrong = [], []
    for name, *form in ENEMIES:
        form = game.form(*form)
        made, killed = kill_one(game, form)
        said.append(f"{name} {form}: {killed}")
        if len(killed) != made:
            wrong.append(f"{name}: {made} died, {len(killed)} were counted")
        elif any(base != form for base, _ in killed):
            wrong.append(f"{name}: placed {form}, counted as {killed}")
    game.run(*(f"player.additem {game.form(*i)} 1" for i in ITEMS), "!wait 1")
    old = length(game)
    game.reload()
    loaded = re.findall(r"loaded kills of (\d+) kinds and (\d+) items", "\n".join(lines(game, old)))
    if not loaded:
        raise Wrong(f"After loading, the log says nothing of the codex. {'; '.join(said)}")
    if int(loaded[-1][0]) < len(ENEMIES) - len(wrong) or int(loaded[-1][1]) < len(ITEMS):
        wrong.append(f"the loaded save has {loaded[-1][0]} kinds of kills and {loaded[-1][1]} items")
    if wrong:
        raise Wrong(f"{'; '.join(wrong)}. All: {'; '.join(said)}")
    return f"{len(ENEMIES)} kinds of kills and {loaded[-1][1]} items came back after a save. {'; '.join(said)}"


@check("codex-pages", last=True)
def pages(game, kit):
    """Pictures of the four sections. Nothing here can say whether a model stands the right way round."""
    out = Path(os.environ.get("CODEX_PICTURES", "codex-pictures"))
    out.mkdir(parents=True, exist_ok=True)
    slot = str(game.slots.slot(game.claim, game.copy))  # before state(), which holds the same lock
    with game.slots.state() as (state, _):
        pid = state["games"][slot]["process"][0]
    old, taken = length(game), 0

    def keys(*codes):
        for code in codes:
            press(pid, code)

    def picture(name):
        nonlocal taken
        game.slots.sleep(3)         # a model takes a moment
        save(steady(pid)[0], out / f"{name}.jpg")
        taken += 1

    def find(text):
        keys(ord("F"), *(ord(c) for c in text.upper()), 13)

    game.ready()
    game.run("!press Pipboy", "!wait 3")
    try:
        keys(RIGHT, RIGHT, RIGHT)
        picture("bestiary-raider")
        keys(ord("D"))
        picture("bestiary-raider-2")
        for name in ("SUPER MUTANT", "FERAL", "DEATHCLAW", "RADSCORPION", "MOLE", "PROTECTRON", "SENTRY", "TURRET", "SYNTH"):
            find(name)
            picture(f"bestiary-{name.lower().replace(' ', '-')}")
        keys(ord("Q"))
        for name in ("M4A1", "AKM", "HUNTING", "SHOTGUN", "10MM"):
            find(name)
            picture(f"weapons-{name.lower()}")
        keys(ord("Q"))
        for name in ("BOS COMBAT", "RAIDER", "NCR"):
            find(name)
            picture(f"armor-{name.lower().replace(' ', '-')}")
        keys(ord("Q"))
        for name in ("5.56", "12 G", "FUSION"):
            keys(ord("F"), *(190 if c == "." else ord(c) for c in name), 13)
            picture(f"ammo-{name.lower().replace(' ', '-')}")
    finally:
        keys(ESCAPE)
        game.run("!wait 1")
    if not any("sent the codex" in line for line in lines(game, old)):
        raise Wrong("The panel never asked for the codex, so these pictures show another page.")
    return f"{taken} pictures are in {out}. A person has to look at them."
