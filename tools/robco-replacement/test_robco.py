"""Offline regression checks. Pascal checks inspect source, never run xEdit."""
import csv
from pathlib import Path
import re

import pytest

import prepare as planner
from prepare import ACTIVE, BASE, OUTPUT, expected_order, order_digest, prepare

HERE = Path(__file__).parent
SCRIPT = (HERE / "IronManRobCo.pas").read_text(encoding="utf-8")
with (HERE / "targets.tsv").open(encoding="utf-8") as f:
    HEADER, *ROWS = list(csv.reader(f, delimiter="\t"))


def test_plan_matches_independent_pascal_guards():
    assert len(HEADER) == 9
    assert len(ROWS) == len({tuple(row[1:3]) for row in ROWS}) == 15
    assert "ReloadFile = 'TacticalReload.esm'" in SCRIPT
    guards = re.findall(r"  ExpectRow\((\d+), (.+)\);", SCRIPT)
    assert len(guards) == len(ROWS)
    for i, (row, (num, args)) in enumerate(zip(ROWS, guards), 1):
        assert int(num) == i
        assert len(row) == 9 and row[3]
        assert args.replace("ReloadFile", "'TacticalReload.esm'") == ", ".join(
            repr(x) for x in row[:3] + row[4:7]
        )


def test_only_requested_bits_cleared():
    bits = {"0B2D8F": [2], "0DDB81": [2], "115AEB": [2, 17, 18, 19],
            "04FA89": [2, 17, 18, 19, 20]}
    assert {r[2] for r in ROWS if r[0] == "ARMO" and r[5] != "link"} == bits.keys()
    for sig, origin, local, _, _, before, after in (r[:7] for r in ROWS[1:5]):
        assert sig == "ARMO"
        assert origin == ("DLCCoast.esm" if local == "04FA89" else "Fallout4.esm")
        mask = sum(1 << b for b in bits[local])
        assert int(after, 16) == int(before, 16) & ~mask != int(before, 16)


def test_only_approved_keyword_and_weapons():
    assert ROWS[0][:5] == ["KYWD", "TacticalReload.esm", "001734",
                           "AnimsReloadReserve", "MWAN94.esp"]
    assert [r[:3] for r in ROWS[5:7]] == [
        ["WEAP", "F2000.esp", "000FF1"], ["WEAP", "MP443.esp", "000F9B"]]
    for n, row in enumerate(ROWS[5:7], 8):
        assert row[4:7] == ["WeaponBalance.esp", str(n), str(n + 1)]


def test_script_gates_creation_and_serialization():
    build = SCRIPT.split("procedure Build;", 1)[1]
    steps = ["Preflight;", "AddNewFileName(OutputName, True)",
             "AddMasterIfMissing(patch, ReloadFile)", "for i := 2 to 7 do OverrideOne",
             "CheckMasters(patch)", "CleanMasters(patch)", "TFileStream.Create",
             "FileWriteToStream", "RESULT: OK"]
    offsets = [build.index(s) for s in steps]
    assert offsets == sorted(offsets)
    for guard in ["CheckOrder;", "GetIsDeleted(Result)", "EditorID(Result) = Field",
                  "GetFileName(GetFile(Result)), Field", "old mask changed",
                  "keys.IndexOf(KeyID(reloadKey)) < 0", "ElementCount(kw) = count",
                  "expected[i] = actual[i]", "wbCopyElementToFile(src, patch, False, True)",
                  "GetLoadOrderFormID(dest) = GetLoadOrderFormID(src)"]:
        assert guard in SCRIPT
    assert SCRIPT.count("wbCopyElementToFile") == 1
    assert "StrToInt(order[0]) = order.Count - 1" in SCRIPT
    assert "DiscardFile" not in SCRIPT
    assert not any(x in SCRIPT for x in ["AMDL", "001ED7", "SVD.esp"])


NAMES = [f"Input{i}.esp" for i in range(ACTIVE)]
PLUGINS = ["*" + s for s in NAMES]


def test_audited_positions_and_guards():
    assert ACTIVE > 0 and len(planner.SNAPSHOT["manifest"]) == 64
    assert HEADER[7:] == ["origin_position", "winner_position"]
    positions = {}
    for row in ROWS:
        for name, idx in [(row[1], row[7]), (row[4], row[8])]:
            assert 1 <= int(idx) <= ACTIVE + len(BASE)
            assert positions.setdefault(name, idx) == idx
    assert len(positions) == len(set(positions.values()))
    assert "CheckPosition(line, 1, 7);" in SCRIPT
    assert "CheckPosition(line, 4, 8);" in SCRIPT
    assert "SameText(order[posn - 1], Field(line, nameCol))" in SCRIPT
    assert "SameText(filename, order[n])" in SCRIPT
    assert "Require(n = order.Count" in SCRIPT


@pytest.fixture
def synthetic_order(monkeypatch):
    monkeypatch.setattr(planner, "ORDER_SHA256", order_digest(BASE + NAMES))


@pytest.mark.parametrize("plugins,order", [
    (PLUGINS[:-1], BASE + NAMES),
    (PLUGINS, BASE[1:] + NAMES),
    (PLUGINS, BASE + NAMES[::-1]),
    (PLUGINS, BASE + NAMES[:-1]),
    (PLUGINS, BASE + NAMES + [NAMES[0].upper()]),
    (PLUGINS[:-1] + [PLUGINS[0]], BASE + NAMES),
    (PLUGINS, BASE + NAMES + [OUTPUT.upper()]),
    (PLUGINS + ["*" + OUTPUT], BASE + NAMES),
])
def test_reject_bad_inputs(plugins, order, synthetic_order):
    with pytest.raises(ValueError):
        expected_order(plugins, order)


def test_fresh_order_only(tmp_path, synthetic_order):
    plugins = tmp_path / "plugins.txt"
    order = tmp_path / "loadorder.txt"
    plugins.write_text("\n".join(["# comment", "Disabled.esp"] + PLUGINS), encoding="utf-8-sig")
    order.write_text("\n".join(BASE + ["Disabled.esp"] + NAMES), encoding="utf-8")
    prepare(plugins, order, tmp_path)
    result = (tmp_path / "robco-order.txt").read_text(encoding="utf-8-sig")
    assert result.splitlines() == [str(len(BASE + NAMES))] + BASE + NAMES
    with pytest.raises(FileExistsError):
        prepare(plugins, order, tmp_path)

@pytest.mark.parametrize("names", [
    NAMES[::-1],
    NAMES[:-1] + ["Substitute.esp"],
    NAMES + ["OldA.esp", "OldB.esp"],
])
def test_consistent_but_unaudited_lists_fail(tmp_path, synthetic_order, names):
    plugins = tmp_path / "plugins.txt"
    order = tmp_path / "loadorder.txt"
    plugins.write_text("\n".join("*" + n for n in names), encoding="utf-8")
    order.write_text("\n".join(BASE + names), encoding="utf-8")
    with pytest.raises(ValueError, match="audited profile|unexpected enabled count"):
        prepare(plugins, order, tmp_path)
    assert not (tmp_path / "robco-order.txt").exists()


def test_production_digest_rejects_synthetic_profile():
    with pytest.raises(ValueError, match="audited profile"):
        expected_order(PLUGINS, BASE + NAMES)
    assert order_digest(["A.esm", "B.esp"]) == order_digest(["a.esm", "b.ESP"])

def test_light_glasses_and_list_scope():
    assert ROWS[7][:4] == ["ARMO", "Enhanced Vanilla Armor and Clothing.esp",
                            "000001", "ClothesHornRimmedGlasses"]
    assert int("046001", 16) & 0xFFF == int(ROWS[7][2], 16)
    assert [r[2] for r in ROWS[8:14]] == [
        "067390", "11A36E", "11A36F", "075931", "0D6E6A", "19DE9D"]
    for r in ROWS[8:14]:
        assert r[:2] == ["LVLI", "Fallout4.esm"]
        assert r[4:7] == ["Fallout4.esm", "absent", "1x1x0"]
    for check in ["VerifyList(src, 0)", "VerifyList(dest, 1)", "hits = expected",
                  "n < 255 + expected", "GetLoadOrderFormID(glasses)",
                  "AddMasterIfMissing(patch, Field(rows[8], 1))"]:
        assert check in SCRIPT


def test_refresh_validates_before_writing(tmp_path):
    names = list(dict.fromkeys(n for row in ROWS for n in (row[1], row[4]) if n not in BASE))
    table = tmp_path / "targets.tsv"
    table.write_bytes((HERE / "targets.tsv").read_bytes())
    (tmp_path / "plugins.txt").write_text("\n".join("*" + n for n in names))
    (tmp_path / "loadorder.txt").write_text("\n".join(BASE + names))
    manifest = tmp_path / "manifest.tsv"
    manifest.write_text("plugin\n" + "\n".join(names[:-1]))
    with pytest.raises(ValueError, match="manifest"):
        planner.refresh(tmp_path, tmp_path)
    assert not (tmp_path / "inputs.json").exists()
    planner_names = BASE + names
    manifest.write_text("plugin\n" + "\n".join(names))
    planner.refresh(tmp_path, tmp_path)
    for line in planner.lines(table)[1:]:
        row = line.split("\t")
        assert planner_names[int(row[7]) - 1] == row[1]
        assert planner_names[int(row[8]) - 1] == row[4]


def test_scrap_and_glasses_are_distinct_from_armor_edits():
    assert ROWS[14][:3] == ["FLST", "Fallout4.esm", "1F613D"]
    assert ROWS[14][4:7] == ["Unofficial Fallout 4 Patch.esp", "9", "10"]
    assert "for i := 9 to 15 do OverrideOne(rows[i]);" in SCRIPT
    assert "for i := 2 to 7 do OverrideOne(rows[i]);" in SCRIPT
    assert "n = 9 + expected" in SCRIPT
    for field, value in [("Level", 1), ("Count", 1), ("Chance None", 0)]:
        assert f"SetElementNativeValues(entry, 'LVLO\\{field}', {value})" in SCRIPT
