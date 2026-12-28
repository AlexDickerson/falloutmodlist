"""Guns and mods Alex cut (removal.json, written by the duplicate gun removal): a shared part is left out when the mod it
comes from goes whole, or when no gun that would take it stays."""
import json,os
def _offs():
    import offs; return offs
R=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'removal.json')))
WHOLE={p.lower() for p in R['whole_mods']}
GUNS={(g['plugin'].lower(),int(g['form'],16)) for g in R['removed_guns']}
# their mods stay for the parts, but every gun in them comes out, uniques included
GUNSOUT={'mk18.esp','tactical acr.esp'}
def dead(w): return w[0] in WHOLE or w[0] in GUNSOUT or w in GUNS
def takers(part): o=_offs(); return [w for w in o.FIT if w in o.W and part in o.FIT[w]]
def skip(donor,own=None,hosts=None):
    hosts=takers(own) if hosts is None else hosts
    assert hosts,(donor,own)
    return donor[0] in WHOLE or all(map(dead,hosts))
if os.environ.get('GONE')=='off': WHOLE,GUNSOUT,GUNS=set(),set(),set()   # the build before the cut, for counting
