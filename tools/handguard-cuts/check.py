"""Reads the built plugin back over the profile: every part's slot, slots, mesh and name, and that every reference exists.

    python -B check.py --out <mod folder>"""
import argparse
import os
import struct

import common

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
a = ap.parse_args()
kinds = ("KYWD", "OMOD", "WEAP", "MISC", "COBJ", "CMPO", "PERK")
order = common.Order(kinds)
p = common.Plugin(os.path.join(a.out, common.OWN_PLUGIN), common.OWN_PLUGIN)
missing = [m for m in p.masters if m not in order.by_name]
assert not missing, missing
ours = {p.key(form): (sig, list(common.subs(data))) for sig, form, _, data in p.records(set(kinds))}


every = {q.key(form) for q in order.by_name.values() for _, form, _, _ in q.records(set(q.labels()))}


def name_of(key):
    if key in ours:
        ss = ours[key][1]
    elif key in order.chain:
        ss = order.get(key)[2]
    elif key in every:
        return "%s %06X" % key
    elif key and key[0] == "fallout4.esm":
        return "Fallout4 %06X" % key[1]
    else:
        raise AssertionError(f"reference to a record that is not there: {key}")
    d = dict(ss)
    return (d.get("EDID") or d.get("FULL") or b"?").rstrip(b"\0").decode("cp1252", "replace")


def ref(raw):
    return name_of(p.key(struct.unpack("<I", raw)[0]))


bad = 0
for key, (sig, ss) in ours.items():
    d = dict(ss)
    if sig == "OMOD":
        x = d["DATA"]
        n = struct.unpack_from("<I", x, 20)[0]
        slots = [ref(x[24 + 4 * i:28 + 4 * i]) for i in range(n)]
        props = struct.unpack_from("<I", x, 4)[0]
        at = 28 + 4 * n
        for i in range(props):
            q = x[at + 24 * i:at + 24 * i + 24]
            if q[0] in (4, 6) and struct.unpack_from("<I", q, 12)[0]:
                ref(q[12:16])
        model = d["MODL"].rstrip(b"\0").decode()
        there = os.path.exists(os.path.join(a.out, "meshes", *model.split("\\")))
        bad += not there
        for t in ("MNAM", "FNAM"):
            for i in range(0, len(d.get(t, b"")), 4):
                ref(d[t][i:i + 4])
        item = ref(d["LNAM"]) if "LNAM" in d else "-"
        print("OMOD", d["FULL"].rstrip(b"\0").decode("cp1252"), "| on", ref(x[16:20]), "| offers", [s.replace("ap_MWIIM4_", "").replace("ap_gun_", "") for s in slots],
              "| stats", props, "| mesh", "ok" if there else "MISSING", "| item", item)
    elif sig == "WEAP":
        for t, x in ss:
            if t == "APPR":
                print("WEAP slots", [ref(x[i:i + 4]) for i in range(0, len(x), 4)])
            elif t == "OBTS":
                at = 18 + 4 * x[15]
                print("WEAP comes with", [ref(x[at + 7 * i:at + 7 * i + 4]) for i in range(struct.unpack_from("<I", x, 0)[0])])
            elif t == "FULL":
                print("WEAP name", x.rstrip(b"\0"))
    elif sig == "COBJ":
        made = ref(d["CNAM"])
        parts = d.get("FVPA", b"")
        for i in range(0, len(parts), 8):
            ref(parts[i:i + 4])
        print("COBJ", ref(d["CNAM"]), "costs", len(parts) // 8, "components")
    elif sig == "MISC":
        print("MISC", d["FULL"].rstrip(b"\0").decode("cp1252"))
print("records", len(ours), "missing meshes", bad)

# nothing else on the M4's barrel slot may still carry a handguard of its own
barrel_slot = None
for key, chain in order.chain.items():
    if chain[-1][1] == "KYWD" and name_of(key) == "ap_MWIIM4_Barrel":
        barrel_slot = key
left = []
for key, chain in order.chain.items():
    plugin, sig, _, _, data = chain[-1]
    if sig != "OMOD" or key in ours:
        continue
    x = dict(common.subs(data)).get("DATA")
    if x and len(x) >= 24 and plugin.key(struct.unpack_from("<I", x, 16)[0]) == barrel_slot:
        left.append(name_of(key))
print("other parts still on the barrel slot:", left or "none")
