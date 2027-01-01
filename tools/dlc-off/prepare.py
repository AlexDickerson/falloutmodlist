"""Validate the reviewed inventory and stage only requested overrides."""
import csv
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
OWNERS = dict(zip("robot cages coast machines vault park".split(),
                  "dlcrobot dlcworkshop01 dlccoast dlcworkshop02 dlcworkshop03 dlcnukaworld".split()))
ACTIONS = {"startup": "QUST", "event": "QUST", "stages": "QUST",
           "node": "SMQN", "disable": "REFR"}


def plan(table, switches):
    settings = {}
    for line in switches.splitlines():
        key, _, value = line.partition("=")
        if key in settings or key not in OWNERS or value not in ("on", "off"):
            raise ValueError(line)
        settings[key] = value
    if settings.keys() != OWNERS.keys():
        raise ValueError("missing switch")
    rows = list(csv.reader(table.splitlines(), delimiter="\t"))
    if rows.pop(0) != "dlc owner local signature editorID action current withoutTiming reason".split():
        raise ValueError("wrong columns")
    seen, selected = set(), []
    if len(rows) != 358:
        raise ValueError("inventory changed")
    for key, owner, local, sig, edid, action, current, winner, reason in rows:
        owners = {OWNERS[key] + ".esm"}
        if key == "park":
            owners.update(["tmr_glitchfinderaio.esm", "reframework.esm"])
        if (owner not in owners or not re.fullmatch("[0-9A-F]{6}", local)
                or not edid or not reason or (owner, local) in seen
                or winner == "dlc timing.esp" or current not in (winner, "dlc timing.esp")):
            raise ValueError((owner, local))
        seen.add((owner, local))
        if action == "keep":
            continue
        if ACTIONS.get(action) != sig:
            raise ValueError((action, sig))
        if settings[key] == "off":
            selected.append("\t".join((owner, local, sig, edid, action, winner)))
    return selected


if __name__ == "__main__":
    selected = plan((ROOT / "triggers.tsv").read_text(), (ROOT / "switches.ini").read_text())
    if not selected:
        sys.exit("All DLC on. Omit the patch.")
    with (Path(sys.argv[1]) / "dlc-plan.tsv").open("x", encoding="ascii") as out:
        print(*selected, "end\t" + str(len(selected)), sep="\n", file=out)
    print(len(selected), "overrides planned")
