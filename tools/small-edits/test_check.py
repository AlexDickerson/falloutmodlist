from itertools import product
from pathlib import Path
import re
import unittest

from check import TABLE, TARGETS, expected, verify

ROWS = TABLE.read_text("ascii").splitlines()


class PlanTests(unittest.TestCase):
    def test_dispatch_and_defaults(self):
        pas = Path(__file__).with_name("IronManSmallEdits.pas").read_text("ascii")
        calls = re.findall(r"Setting\((\d), '(\w+)', '([^']+)'", pas)
        assert [(int(n), key) for n, key, _ in sorted(calls)] == list(enumerate(TARGETS, 1))
        assert len({source for _, _, source in calls}) == 8
        assert len(expected(ROWS)) == 16
        assert all(sig != "REFR" for sig, _, _ in expected(ROWS))

    def test_all_switch_combinations(self):
        for bits in product("01", repeat=8):
            rows = [ROWS[0]]
            for line, flag in zip(ROWS[1:], bits):
                key, _, settings = line.split("\t")
                rows.append(f"{key}\t{flag}\t{settings}")
            if bits[-1] == "1" or "1" not in bits:
                with self.assertRaises(ValueError):
                    expected(rows)
                continue
            count = sum(n for bit, n in zip(bits, [2, 1, 1, 2, 36, 1, 9, 0]) if bit == "1")
            assert len(expected(rows)) == count

    def test_reject_bad_plan(self):
        for old, new in [
            ("-448", "-50"), ("2,8", "5,8"), ("berry", "laser"), ("tutorial\t1", "tutorial\t2"),
            ("industrial\t0\tDF23=10", "industrial\t1\tDF23=9"),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                expected([line.replace(old, new) for line in ROWS])

    def test_log(self):
        rows = [s.replace("industrial\t0", "industrial\t1") for s in ROWS]
        overrides = [f"Override {sig} {fid or i + 1:08X}" for sig, fid, i in expected(rows)]
        log = overrides + rows[1:] + ["RESULT: OK", "DONE"]
        verify(rows, log)
        for invalid in [log[:-1], log[1:], [log[1]] + log[1:], ["FAIL"] + log]:
            with self.assertRaises(ValueError):
                verify(rows, invalid)
        with self.assertRaises(ValueError):
            verify(ROWS, log)
