"""Writes the list of guns, modes and offered receivers that tools/game-checks/extra/attachments.py goes through.
Run it in the work folder after final.py: python3 checklist.py <path to attachments.json>"""
import contextlib
import io
import json
import sys

with contextlib.redirect_stdout(io.StringIO()):
    from verify import *

guns = []
for w in GUNS:
    if uniq(w) or not want(w):
        continue
    parts = sorted((modeof[live(k)[0]], k[0], f"{k[1]:06X}") for k in set(FIT[w]) | newfit[w] if crec[k] and live(k)[0] in modeof)
    guns.append(dict(name=W[w]["full"].strip(), plugin=w[0], id=f"{w[1]:06X}", modes=sorted(want(w)), rounds=ROUNDS.get(w, 3),
                     receivers=[dict(mode=m, plugin=p, id=i) for m, p, i in parts]))
guns.sort(key=lambda g: (g["name"].lower(), g["plugin"]))
with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(map(json.dumps, guns)) + "\n]\n")
print(len(guns), "guns,", sum(len(g["receivers"]) for g in guns), "receivers")
