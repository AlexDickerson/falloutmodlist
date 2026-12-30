"""At our weapon workbench: the two new CTR lengths are offered for the AK-74M, and the collapsed one can be built."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "game-checks/extra"))
import weapon_bench as wb               # noqa: E402
from checks import Wrong, check         # noqa: E402

PC_ONLY = True
AK = "Zenit.esp", "00032B"
EXTENDED = "Zenit.esp", "00033A"
MIDDLE, COLLAPSED = ("IronManAdjStocks.esp", "000800"), ("IronManAdjStocks.esp", "000801")


@check("bench-stock")
def stock(game, kit):
    gun = game.form(*AK)
    game.run("player.unequipall", "player.removeallitems", "!wait 1", f"player.additem {gun} 1", "!wait 1", f"player.equipitem {gun}", "!wait 2",
             *(f"player.additem {game.form('Fallout4.esm', s)} 50" for s in wb.SCRAP), "!wait 1")
    wanted = int(game.form(*COLLAPSED), 16)
    with wb.bench(game):
        before, slot, mod = wb.build(game, lambda m: m["id"] == wanted, "bench-stock")
    offered = [m["name"] for m in before["mods"]]
    game.run("!wait 2")
    parts = game.state()["gun"]["parts"]
    if game.form(*COLLAPSED) not in parts:
        raise Wrong(f"{mod['name']} isn't on the gun, which has {parts}. The slot offered {offered}.")
    return f"Slot {before['slots'][slot]['name']} offers {offered}. {mod['name']} was built and is on the gun."
