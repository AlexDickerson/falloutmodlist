"""Offline checks of the Pascal edit contract. No game files or script host."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parent
SCRIPT = (ROOT / "IronManDarkness.pas").read_text(encoding="utf-8-sig")


class DarknessTests(unittest.TestCase):
    def test_table_and_byte_rounding(self):
        rows = (ROOT / "strength.ini").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(rows), 4)
        self.assertIn(rows[3], ("localSky=0", "localSky=1"))
        self.assertIn("SetElementNativeValues(rec, 'DATA', flags - $100)", SCRIPT)
        for flags in range(65536):
            if flags & 0x100:
                self.assertEqual(flags - 0x100, flags & ~0x100)
        for i, key in enumerate(("night", "interior", "adaptation")):
            self.assertIn(f"{key} := Percent({i}, '{key}')", SCRIPT)
            self.assertRegex(rows[i], rf"^{key}=([1-9][0-9]?|100)$")
        self.assertIn("(GetNativeValue(e) * pct + 50) div 100", SCRIPT)
        for pct in range(1, 101):
            for value in range(256):
                result = (value * pct + 50) // 100
                self.assertLessEqual(result, value)
                self.assertLessEqual(abs(result * 100 - value * pct), 50)

    def test_inheritance(self):
        self.assertIn("Need(data, 'Inherits')) and 7", SCRIPT)
        self.assertIn("AmbientBlock), 7 - mask", SCRIPT)
        for flags in range(2048):
            inherited = flags & 7
            local = 7 - inherited
            for bit in (1, 2, 4):
                self.assertEqual(bool(local & bit), not bool(flags & bit))

    def test_weather_and_links(self):
        weather = SCRIPT.split("procedure Weather(")[1].split("procedure Room(")[0]
        excluded = set(map(int, re.findall(r"i <> (\d+)", weather)))
        self.assertEqual(excluded, {2, 6, 14, 15, 16})
        self.assertIn("Axes(ElementByIndex(block, 3), night)", weather)
        self.assertEqual(re.findall(r"RGB\(Need\(.+?, '(\w+)'\), night", weather),
                         ["Night", "Night"])
        self.assertEqual(re.findall(r"Redirect\(rec, '([^']+)', '(\w+)'\)", SCRIPT),
                         [("IMSP\\Night", "IMGS"), ("LTMP", "LGTM"), ("XCIM", "IMGS")])
        self.assertIn("wbCopyElementToFile(src, patch, fresh, False)", SCRIPT)
        self.assertEqual(re.findall(r"Visit\(GroupBySignature\(f, '(\w+)'", SCRIPT),
                         ["WTHR", "CELL"])


if __name__ == "__main__":
    unittest.main()
