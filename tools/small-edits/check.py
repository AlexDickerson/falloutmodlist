"""Offline preflight and optional audit of the private xEdit override log."""
from collections import Counter
from pathlib import Path
import re
import sys

TABLE = Path(__file__).with_name("edits.tsv")
TARGETS = {
    "berry": {"MGEF": [0x2486F7], "SPEL": [0x2486F8]},
    "molotov": {"EXPL": [0x1D412E]},
    "midnight": {"PACK": [0x7265C]},
    "laser": {"ADDN": [0xA029A, 0x126024]},
    "industrial": {},  # resolved in xEdit by cell and base
    "dogmeat": {"PACK": [0x604C5]},
    "tutorial": {"MESG": [i for i in range(0x523AF, 0x523B8) if i != 0x523B2] + [0x19FFB9]},
    "dialogue": {},
}


def expected(lines):
    header, *rows = lines
    if header != "feature\tenabled\tsettings" or len(rows) != len(TARGETS):
        raise ValueError("wrong table shape")
    result = set()
    for key, line in zip(TARGETS, rows):
        name, flag, value = line.split("\t")
        if name != key or flag not in ("0", "1") or not value:
            raise ValueError(f"invalid row for {key}")
        if flag == "0":
            continue
        if key == "dialogue":
            raise ValueError("dialogue needs a script")
        if key == "industrial":
            cells = [pair.split("=") for pair in value.split(",")]
            if len(cells) != 10 or len({int(k, 16) for k, v in cells}) != 10:
                raise ValueError("expected ten distinct cells")
            counts = [int(v) for k, v in cells]
            if min(counts) < 1 or sum(counts) != 36:
                raise ValueError("unexpected steam counts")
            result.update(("REFR", None, i) for i in range(36))
        if key == "dogmeat":
            d = list(map(int, value.split(",")))
            if len(d) != 6 or any(not b < a < 0 for a, b in zip(d[::2], d[1::2])):
                raise ValueError("expected three negative distance pairs")
        if key == "molotov":
            force, damage = map(int, value.split(","))
            if not (0 < force < 5 and 0 < damage < 50):
                raise ValueError("expected reduced force and damage")
        if key == "tutorial" and not 0 < int(value) <= 10:
            raise ValueError("invalid duration")
        policies = {"berry": "weapon-drawn", "midnight": "protect-unique", "laser": "022B60"}
        if key in policies and value != policies[key]:
            raise ValueError(f"review changed policy for {key}")
        for sig, ids in TARGETS[key].items():
            result.update((sig, fid, 0) for fid in ids)
    if not result:
        raise ValueError("nothing enabled")
    return result


def verify(rows, log):
    targets = expected(rows)
    if log[-2:] != ["RESULT: OK", "DONE"] or any(s.startswith("FAIL") for s in log):
        raise ValueError("unsuccessful run")
    if sorted(s for s in log if "\t" in s) != sorted(rows[1:]):
        raise ValueError("log settings differ")
    actual = [s.split() for s in log if s.startswith("Override ")]
    seen = set()
    for _, sig, fid in actual:
        if not re.fullmatch("00[0-9A-F]{6}", fid):
            raise ValueError("unexpected FormID")
        seen.add((sig, int(fid, 16)))
    fixed = {(sig, fid) for sig, fid, _ in targets if fid is not None}
    if (len(actual) != len(seen) or len(seen) != len(targets)
            or {pair for pair in seen if pair[0] != "REFR"} != fixed):
        raise ValueError("unexpected override inventory")


if __name__ == "__main__":
    table = TABLE.read_text(encoding="ascii").splitlines()
    print(Counter(s for s, _, _ in expected(table)))
    if len(sys.argv) == 2:
        verify(table, Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines())
        print("Log inventory matches. Inspect the plugin in xEdit.")
