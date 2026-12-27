"""What a scene could leave behind in the player's game, for the checks about memories."""
from checks import M4, RIFLE_AMMO

FALLOUT = "Fallout4.esm"
CASTLE_QUEST, CASTLE_PLACE = (FALLOUT, "03A457"), (FALLOUT, "0AE9A7")       # Min02 and DN133
FAT_MAN, CAPS, HOUR = (FALLOUT, "0BD56F"), (FALLOUT, "00000F"), (FALLOUT, "000038")
STATS = "strength", "health", "experience", "rads"


def snapshot(game):
    """What a scene could leave behind in the player's game."""
    s = game.state()
    gun = s["gun"] or {}
    found = {f"stat {name}": round(game.number(f"player.getav {name}"), 1) for name in STATS}
    found |= {f"count of {name}": game.number(f"player.getitemcount {game.form(*item)}")
              for name, item in {"M4A1": M4, "rifle rounds": RIFLE_AMMO, "Fat Man": FAT_MAN, "caps": CAPS}.items()}
    found |= {"gun in hand": (gun.get("id"), gun.get("loaded"), sorted(gun.get("parts", [])))}
    found |= {f"stage of {name}": game.number(f"getstage {game.form(*quest)}") for name, quest in {"Min02": CASTLE_QUEST, "DN133": CASTLE_PLACE}.items()}
    return found
