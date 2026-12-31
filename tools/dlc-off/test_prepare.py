import itertools
from collections import Counter

import pytest

from prepare import ROOT, OWNERS, plan


TABLE = (ROOT / "triggers.tsv").read_text()
DEFAULT = (ROOT / "switches.ini").read_text()


def test_all_subsets():
    full = plan(TABLE, DEFAULT)
    assert Counter(line.split("\t")[4] for line in full) == {
        "startup": 59, "node": 95, "event": 8, "stages": 2, "disable": 24}
    assert len({tuple(line.split("\t")[:2]) for line in full}) == 188
    for states in itertools.product(("on", "off"), repeat=6):
        settings = dict(zip(OWNERS, states))
        subset = plan(TABLE, "\n".join(f"{k}={v}" for k, v in settings.items()))
        wanted = [line for line in full if settings[next(
            (key for key, name in OWNERS.items() if line.startswith(name + ".")), "park")] == "off"]
        assert subset == wanted


def test_routes_and_exclusions():
    records = {ed: (op, winner) for _, _, _, ed, op, winner in
               (row.split("\t") for row in plan(TABLE, DEFAULT))}
    for ed in ("DLC01MQ00", "DLC03MQ00", "DLC03MQ01", "DLC04MQ00", "DLC06MQ01",
               "NukaWorldRadioFix_RadioManager", "DLC06MQ01RadioBeacon"):
        assert records[ed][0] == "startup"
    assert records["DLC03EnterDiamondCityNode"] == ("node", "dlccoast.esm")
    assert records["DLC04MQ00"][1] == "unofficial fallout 4 patch.esp"
    assert records["DLC01REAssaultSC01"][0] == "event"
    assert records["DLC04RETravelQuestsCommonwealthUrban"] == ("node", "reframework.esm")
    assert records["DLC03MQ01ApproachTrigger"][0] == "disable"
    for ed in ("DLC02WorkshopAttackStarter", "DLC05Init"):
        assert records[ed][0] == "stages"
    for ed in ("WorkshopAttackNode", "REAssaultQuestsUrban", "DLC03RESceneQuests",
               "DLC04NukaSodas", "DLC06WorkshopParent", "DLC01MasterQuest"):
        assert ed not in records


@pytest.mark.parametrize("bad", ["", DEFAULT + "robot=off", DEFAULT.replace("off", "false"),
                                 DEFAULT.replace("park", "typo")])
def test_reject_settings(bad):
    with pytest.raises(ValueError):
        plan(TABLE, bad)


@pytest.mark.parametrize("bad", [TABLE[:-200], TABLE.replace("QUST", "LVLI"),
                                 TABLE.replace("startup", "delete"),
                                 TABLE.replace("dlcrobot.esm", "fallout4.esm"),
                                 TABLE.replace("010038", "000897")])
def test_reject_inventory(bad):
    with pytest.raises(ValueError):
        plan(bad, DEFAULT)
