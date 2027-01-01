"""Apply the project changes to an isolated checkout of Dear-Modding-FO4/Addictol."""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = Path("Addictol/Source/Modules/AdModuleAudioSwitch.cpp")
BLOB = "80a339f2a374a89f92c8229dc531da8ea7141224"


def render(source):
    raw = source.encode()
    if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != BLOB:
        raise ValueError("Wrong Audio Switch source or already patched")

    # One-based half-open line ranges in the pinned blob. Insertions have
    # equal bounds. Keep each replacement readable without shipping context.
    lines = source.splitlines(keepends=True)
    edits = (HERE / "changes.txt").read_text(encoding="utf-8")
    position = 1
    result = []
    for block in edits.split("@@ ")[1:]:
        bounds, replacement = block.split("\n", 1)
        start, end = map(int, bounds.split())
        if not position <= start <= end <= len(lines) + 1:
            raise ValueError(bounds)
        result.extend(lines[position - 1:start - 1])
        result.append(replacement)
        position = end
    result.extend(lines[position - 1:])
    return "".join(result)


def apply(root):
    path = root / MODULE
    changed = render(path.read_text(encoding="utf-8"))
    with path.with_name("OutputChange.h").open("x", encoding="utf-8", newline="\n") as out:
        out.write((HERE / "OutputChange.h").read_text(encoding="utf-8"))
    path.write_text(changed, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
