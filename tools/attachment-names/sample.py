"""attachment_names.json for tools/game-checks/extra: a spread of parts and loose items to look up in the game."""
import json
import random

import build as b

random.seed(5)
out = []
for kind, table in (("OMOD", b.part), ("MISC", b.item)):
    usable = [k for k in sorted(table) if '"' not in table[k] + b.cur(kind, k) and b.cur(kind, k).lower() not in table[k].lower()]
    for k in random.sample(usable, 25):
        out.append(dict(type=kind, plugin=b.info[k[0]][0], id="%06X" % k[1], name=table[k], old=b.cur(kind, k)))
json.dump(out, open(b.WORK + "/names/attachment_names.json", "w"), indent=1)
