"""Does the game show the names that IronManAttachmentNames.esp gives? attachment_names.json is a sample of its parts and loose
items; tools/attachment-names/sample.py writes it.

python check.py --file extra/attachment_names.py ...

Asks the console by name, so it covers the names themselves, not how the workbench or the item sorter lays them out."""
import contextlib
import json
import re
from pathlib import Path

from checks import CantTell, Wrong, check

NAMES = json.loads((Path(__file__).parent / "attachment_names.json").read_text(encoding="utf-8"))
column = {"name": "name"}


@contextlib.contextmanager
def old_names(game, kit):
    """Expects the names from before the plugin."""
    column["name"] = "old"
    try:
        yield
    finally:
        column["name"] = "name"


@check("attachment-names", fault=old_names)
def names(game, kit):
    wrong, blind = [], True
    for n in NAMES:
        name, form = n[column["name"]], game.form(n["plugin"], n["id"])
        lines = [x for x in '\n'.join(game.run(f'help "{name}" 4 {n["type"]}')).splitlines() if re.search(r"\([0-9A-F]{8}\)", x)]
        blind = blind and not lines
        if not any(form in x and name in x for x in lines):
            wrong.append(f"{n['plugin']} {n['id']} isn't called {name}")
    if blind and column["name"] == "name":
        raise CantTell("the console listed nothing for any name")
    if wrong:
        raise Wrong(f"{len(wrong)} of {len(NAMES)} names are wrong: {'; '.join(wrong[:8])}.")
    return f"All {len(NAMES)} sampled names are shown as planned."
