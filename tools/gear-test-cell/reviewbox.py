"""Build a separate dev-only locker from a private test kit in load order."""
import argparse
import json
import struct
from pathlib import Path

import esp
from ownbox import container
from suitbox import room_record, template
from testkit import read_kit

NAME = "GearTestGunReview.esp"
SPOT = (234.0, -320.0)


def contents(sections, order):
    kit, errors = read_kit(sections)
    if errors or not kit:
        raise ValueError(errors or "Empty review kit")
    needed = {row[0].lower() for row in kit} | {"fallout4.esm"}
    masters = [name for name in order if name.lower() in needed]
    indices = {name.lower(): i for i, name in enumerate(masters)}
    if missing := needed - indices.keys():
        raise ValueError(f"Missing masters {sorted(missing)}")
    if len(indices) != len(masters) or len(masters) > 253 or indices["fallout4.esm"] != 0:
        raise ValueError("Invalid master order or count")
    entries = [(indices[name.lower()] << 24 | form, count, label)
               for name, form, count, label in kit]
    return masters, entries


def build(room, box, sections, order, output):
    masters, entries = contents(sections, order)
    data = container(room_record(room), template(box), masters, "Gun review", SPOT, entries, NAME)
    output.mkdir(parents=True, exist_ok=True)
    path = output / NAME
    path.write_bytes(data)
    plugin = esp.Plugin(path, NAME)
    assert plugin.light and plugin.master_names == masters
    [(sig, form, flags, offset, size)] = plugin.records(["CONT"])
    actual = [struct.unpack("<Ii", v) for k, v in esp.subs(plugin.data(flags, offset, size)) if k == "CNTO"]
    assert actual == [(item, count) for item, count, _ in entries]
    print(f"{path.name} holds {len(entries)} entries from {len(masters)} masters")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("room", "box", "kit", "order", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    build(args.room, args.box, json.loads(args.kit.read_text(encoding="utf-8")),
          esp.lines(args.order), args.out)
