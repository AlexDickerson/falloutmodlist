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


# These checks cover the generator source and inventory, not xEdit execution.
SCRIPT = (ROOT / "IronManDLCOff.pas").read_text()


def test_placed_paths_are_still_covered():
    rows = [line.split("\t") for line in plan(TABLE, DEFAULT)]
    placed = [row for row in rows if row[2] == "REFR"]
    assert Counter(row[0] for row in placed) == {
        "dlcrobot.esm": 2, "dlccoast.esm": 9,
        "dlcworkshop03.esm": 5, "dlcnukaworld.esm": 8}
    assert all(row[4] == "disable" for row in placed)
    assert not any(row[2] in {"CELL", "WRLD"} for row in rows)


def test_parent_copy_order_and_scope():
    seed = SCRIPT.split("procedure SeedParents(", 1)[1].split("procedure CompareField", 1)[0]
    assert seed.index("SeedParent(worldRec, 'WRLD')") < seed.index("SeedParent(cellRec, 'CELL')")
    assert "ParentOfKind(src, 6)" in seed and "ParentOfKind(cellRec, 1)" in seed
    assert "src := PriorWinner(parent)" in SCRIPT
    assert "wbCopyElementToFile(src, patch, False, False)" in SCRIPT
    assert "ElementAssign(dest, LowInteger, src, False)" in SCRIPT
    assert "Equals(ElementByIndex(src, ElementCount(rec)), Needed(src, 'OFST'))" in SCRIPT
    assert "Equals(ElementByIndex(src, ElementCount(rec)+1), Needed(src, 'CLSZ'))" in SCRIPT
    row = SCRIPT.split("procedure PatchRow", 1)[1]
    assert row.index("if sig = 'REFR' then SeedParents(src)") < row.index("wbCopyElementToFile")


def test_final_validation_precedes_output():
    build = SCRIPT.split("procedure Build;", 1)[1]
    assert build.index("CleanMasters(patch)") < build.index("CheckParents;") < build.index("TFileStream.Create")
    guard = SCRIPT.split("procedure CheckParents;", 1)[1].split("procedure PatchRow", 1)[0]
    for check in ("RecordCount(patch)", "parents.IndexOf(key)", "src := PriorWinner(rec)",
                  "GetFormVersion", "HeaderFlags", "ElementCount(src) <> ElementCount(rec)",
                  "CompareField(a, b", "checked = parents.Count"):
        assert check in guard
    assert "if not Equals(GetFile(candidate), patch)" in SCRIPT
    assert "GetLoadOrderFormID(leftLink) = GetLoadOrderFormID(rightLink)" in SCRIPT
    assert "SortKey(a, False) = SortKey(b, False)" in SCRIPT
    assert "GetEditValue(a) = GetEditValue(b)" in SCRIPT


def test_reviewed_condition_and_failure_paths():
    event = SCRIPT.split("(op = 'event')", 1)[1].split("(op = 'stages')", 1)[0]
    assert "Block(Needed(dest, 'Story Manager Conditions'))" in event
    assert "Block(dest)" not in event
    assert "Abs(GetElementNativeValues(data, 'Comparison Value') + 9999.0) < 0.01" in SCRIPT
    assert "DiscardFile" not in SCRIPT
    assert "report.Add('FAIL: ' + E.Message)" in SCRIPT
    assert "Require(Assigned(Loaded('prp.esp'))" in SCRIPT
