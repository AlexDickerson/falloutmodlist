"""Prepare a private ordered input list for the isolated xEdit run."""
from pathlib import Path
import argparse

BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm",
        "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
ACTIVE = 503
OUTPUT = "IronManRobCo.esp"


def unique(names):
    folded = [name.casefold() for name in names]
    if len(folded) != len(set(folded)):
        raise ValueError("duplicate plugin")
    if OUTPUT.casefold() in folded:
        raise ValueError("remove the old output from both lists")
    for name in names:
        if (not name.lower().endswith((".esp", ".esm", ".esl"))
                or any(c in name for c in "/\\:*\t")):
            raise ValueError(f"invalid plugin name {name!r}")
    return folded


def expected_order(plugins, order):
    enabled = [s[1:] for s in plugins if s.startswith("*")]
    keys = unique(enabled)
    all_keys = unique(order)
    if order[:len(BASE)] != BASE or len(keys) != ACTIVE:
        raise ValueError("expected seven official masters and 503 enabled plugins")
    wanted = set(keys)
    if [k for k in all_keys[len(BASE):] if k in wanted] != keys:
        raise ValueError("enabled plugins missing or out of order")
    return BASE + enabled


def lines(path):
    return [s.strip() for s in path.read_text(encoding="utf-8-sig").splitlines()
            if s.strip() and not s.lstrip().startswith("#")]


def prepare(plugins, order, scripts):
    names = expected_order(lines(plugins), lines(order))
    with (scripts / "robco-order.txt").open("x", encoding="utf-8-sig") as out:
        out.write("\n".join(names) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("plugins", "loadorder", "scripts"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    prepare(args.plugins, args.loadorder, args.scripts)
