import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import build


class GeneratorTests(unittest.TestCase):
    def test_filtered_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            check_filtered_reload(Path(folder))


def check_filtered_reload(tmp_path):
    key = "M1928A1.esp:000F99"
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps([{"k": key.lower(), "name": "Default", "r": {"clip": "base"}},
                                {"k": "Other.esp:1", "name": "Other", "r": {"clip": "base"}}]))
    removal = tmp_path / "removal.json"
    out = tmp_path / "list.txt"
    folder = "m1928a1/m1928a1f/fdrum"
    assert folder in Path(build.__file__).with_name("folders.txt").read_text().splitlines()
    for clip in ("base", folder):
        path = tmp_path / "_1stPerson/Animations" / clip / "WPNReload.hkx"
        path.parent.mkdir(parents=True)
        path.touch()

    class Reload:
        bones = [29]
        dur = 2.0

        def __init__(self, path):
            self.filtered = path.parent.name == "fdrum"

        def at(self, track, time):
            if self.filtered:
                return ((0.0251, 5.6217 if time < 0.84 else 0.1086, 6.1344), None)
            return ((0, -3 if time < 1 else 0, 0), None)

    shipped = Path(build.__file__).resolve().parents[2] / "f4se/plugins/slide-lock/data/SlideLock/F4SE/Plugins/IronMan_SlideLock.txt"
    expected = [s for s in shipped.read_text(encoding="utf-8").splitlines() if s.startswith("M1928A1.esp|")]
    assert len(expected) == 1
    assert expected[0].endswith("|mag|M1928A1.esp|000FAE|with|M1928A1.esp|000FAD|with|M1928A1.esp|0018D8")
    hammers = [s for s in shipped.read_text(encoding="utf-8").splitlines() if not s.startswith("#") and "|hammer|" in s]
    assert "DLCCoast.esm|02C8B0|hammer|WeaponExtra1|0|0.15|Winchester Model 94" in hammers
    assert "10mmRevolver.esp|000F9A|hammer|WeaponExtra1|0|0.35|Ruger Super Redhawk" in hammers
    survey = json.loads(rows.read_text())
    survey.append({"k": "dlccoast.esm:02c8b0", "name": "Default", "r": {"clip": "base"}})
    rows.write_text(json.dumps(survey))
    for gone in ([], ["m1928a1.esp", "dlccoast.esm"]):
        removal.write_text(json.dumps({"whole_mods": gone, "removed_guns": []}))
        with patch.object(build, "Anim", Reload), patch("builtins.print"):
            build.main(rows, removal, out, tmp_path)
        actual = [s for s in out.read_text().splitlines() if not s.startswith("#")]
        assert [s for s in actual if "|hammer|" in s] == [s for s in hammers if s.split("|")[0].lower() not in gone]
        assert [s for s in actual if "|hammer|" not in s] == ([] if gone else expected) + ["Other.esp|1|0.00 0.00 0.00|0.00 -3.00 0.00|0.00|Other"]
