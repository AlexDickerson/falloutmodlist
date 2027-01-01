"""Prepare a private ordered input list for the isolated xEdit run."""
from pathlib import Path
import argparse
import csv
import json
import hashlib

BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm",
        "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
HERE = Path(__file__).resolve().parent
SNAPSHOT = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
ACTIVE = SNAPSHOT["active"]
ORDER_SHA256 = SNAPSHOT["sha256"]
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


def checked_names(plugins, order):
    enabled = [s[1:] for s in plugins if s.startswith("*")]
    keys = unique(enabled)
    all_keys = unique(order)
    if order[:len(BASE)] != BASE or not keys:
        raise ValueError("expected seven official masters and enabled plugins")
    wanted = set(keys)
    if [k for k in all_keys[len(BASE):] if k in wanted] != keys:
        raise ValueError("enabled plugins missing or out of order")
    return BASE + enabled


def expected_order(plugins, order):
    names = checked_names(plugins, order)
    if len(names) != len(BASE) + ACTIVE:
        raise ValueError("unexpected enabled count")
    if order_digest(names) != ORDER_SHA256:
        raise ValueError("ordered plugin names differ from the audited profile")
    return names


def order_digest(names):
    return hashlib.sha256("\n".join(names).casefold().encode("utf-8")).hexdigest()


def lines(path):
    return [s.strip() for s in path.read_text(encoding="utf-8-sig").splitlines()
            if s.strip() and not s.lstrip().startswith("#")]


def prepare(plugins, order, scripts):
    names = expected_order(lines(plugins), lines(order))
    with (scripts / "robco-order.txt").open("x", encoding="utf-8-sig") as out:
        out.write(str(len(names)) + "\n" + "\n".join(names) + "\n")


def refresh(folder, tool=HERE):
    names = checked_names(lines(folder / "plugins.txt"), lines(folder / "loadorder.txt"))
    folded = unique(names)
    manifest = folder / "manifest.tsv"
    with manifest.open(encoding="utf-8-sig") as f:
        files = [r["plugin"] for r in csv.DictReader(f, delimiter="\t")]
    if set(unique(files)) != set(folded[len(BASE):]):
        raise ValueError("manifest disagrees with enabled files")
    table = tool / "targets.tsv"
    rows = [s.split("\t") for s in lines(table)]
    for row in rows[1:]:
        if len(row) != 9:
            raise ValueError("invalid table")
        row[7:] = [str(folded.index(row[i].casefold()) + 1) for i in (1, 4)]
    snapshot = dict(active=len(files), sha256=order_digest(names),
                    manifest=hashlib.sha256(manifest.read_bytes()).hexdigest())
    table.write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
    (tool / "inputs.json").write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", type=Path)
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    if args.refresh and not args.paths:
        refresh(args.refresh)
    elif not args.refresh and len(args.paths) == 3:
        prepare(*args.paths)
    else:
        parser.error("supply plugins.txt loadorder.txt scripts OR --refresh snapshot_folder")
