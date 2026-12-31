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
    assert len(ROWS) == len({tuple(row[1:3]) for row in ROWS}) == 7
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
    assert {r[2] for r in ROWS if r[0] == "ARMO"} == bits.keys()
    for sig, origin, local, _, _, before, after in (r[:7] for r in ROWS[1:5]):
        assert sig == "ARMO"
        assert origin == ("DLCCoast.esm" if local == "04FA89" else "Fallout4.esm")
        mask = sum(1 << b for b in bits[local])
        assert int(after, 16) == int(before, 16) & ~mask != int(before, 16)


def test_only_approved_keyword_and_weapons():
    assert ROWS[0][:5] == ["KYWD", "TacticalReload.esm", "001734",
                           "AnimsReloadReserve", "MWAN94.esp"]
    assert [r[:3] for r in ROWS[5:]] == [
        ["WEAP", "F2000.esp", "000FF1"], ["WEAP", "MP443.esp", "000F9B"]]
    for n, row in enumerate(ROWS[5:], 8):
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
                  "GetLoadOrderFormID(dest) = GetLoadOrderFormID(src)", "DiscardFile(patch)"]:
        assert guard in SCRIPT
    assert SCRIPT.count("wbCopyElementToFile") == 1
    assert f"order.Count = {len(BASE) + ACTIVE}" in SCRIPT
    assert not any(x in SCRIPT for x in ["FLST", "LVLI", "AMDL", "001ED7", "SVD.esp"])


NAMES = [f"Input{i}.esp" for i in range(ACTIVE)]
PLUGINS = ["*" + s for s in NAMES]


def test_audited_positions_and_guards():
    assert ACTIVE == 501 and len(BASE) + ACTIVE == 508
    assert HEADER[7:] == ["origin_position", "winner_position"]
    assert [(int(r[7]), int(r[8])) for r in ROWS] == [
        (31, 305), (1, 447), (1, 447), (1, 8), (4, 447), (277, 429), (279, 429)]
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
    assert result.splitlines() == BASE + NAMES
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
    with pytest.raises(ValueError, match="audited profile|501 enabled"):
        prepare(plugins, order, tmp_path)
    assert not (tmp_path / "robco-order.txt").exists()


def test_production_digest_rejects_synthetic_profile():
    with pytest.raises(ValueError, match="audited profile"):
        expected_order(PLUGINS, BASE + NAMES)
    assert order_digest(["A.esm", "B.esp"]) == order_digest(["a.esm", "b.ESP"])
