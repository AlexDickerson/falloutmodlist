"""Offline regression checks. Pascal checks inspect source, never run xEdit."""
import csv
from pathlib import Path
import re

import pytest

from prepare import ACTIVE, BASE, OUTPUT, expected_order, prepare

HERE = Path(__file__).parent
SCRIPT = (HERE / "IronManRobCo.pas").read_text(encoding="utf-8")
with (HERE / "targets.tsv").open(encoding="utf-8") as f:
    HEADER, *ROWS = list(csv.reader(f, delimiter="\t"))


def test_plan_matches_independent_pascal_guards():
    assert len(HEADER) == 7
    assert len(ROWS) == len({tuple(row[1:3]) for row in ROWS}) == 7
    assert "ReloadFile = 'TacticalReload.esm'" in SCRIPT
    guards = re.findall(r"  ExpectRow\((\d+), (.+)\);", SCRIPT)
    assert len(guards) == len(ROWS)
    for i, (row, (num, args)) in enumerate(zip(ROWS, guards), 1):
        assert int(num) == i
        assert len(row) == 7 and row[3]
        assert args.replace("ReloadFile", "'TacticalReload.esm'") == ", ".join(
            repr(x) for x in row[:3] + row[4:]
        )


def test_only_requested_bits_cleared():
    bits = {"0B2D8F": [2], "0DDB81": [2], "115AEB": [2, 17, 18, 19],
            "04FA89": [2, 17, 18, 19, 20]}
    assert {r[2] for r in ROWS if r[0] == "ARMO"} == bits.keys()
    for sig, origin, local, _, _, before, after in ROWS[1:5]:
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
        assert row[4:] == ["WeaponBalance.esp", str(n), str(n + 1)]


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
def test_reject_bad_inputs(plugins, order):
    with pytest.raises(ValueError):
        expected_order(plugins, order)


def test_fresh_order_only(tmp_path):
    plugins = tmp_path / "plugins.txt"
    order = tmp_path / "loadorder.txt"
    plugins.write_text("\n".join(["# comment", "Disabled.esp"] + PLUGINS), encoding="utf-8-sig")
    order.write_text("\n".join(BASE + ["Disabled.esp"] + NAMES), encoding="utf-8")
    prepare(plugins, order, tmp_path)
    result = (tmp_path / "robco-order.txt").read_text(encoding="utf-8-sig")
    assert result.splitlines() == BASE + NAMES
    with pytest.raises(FileExistsError):
        prepare(plugins, order, tmp_path)
