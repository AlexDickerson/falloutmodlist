"""Pick the records a gun needs to load, show, move and sound right. Everything else stays behind."""
import collections, struct
from links import offsets
import names
from kind import ARMOR, ROOT, FUNCTIONS, FUNCTION_TYPES, GAME_GEAR, OVERRIDES

# Followed when a needed record points at one.
ASSET = set('''KYWD MSWP SNDR SNCT SOPM STAT MSTT PROJ EXPL LIGH IPDS IPCT TXST AMDL ZOOM IMAD IMGS EFSH ADDN TRNS STAG
RACE IDLE DEBR LENS AMMO MISC OMOD KSSM ANIO ARTO DMGT RFCT SPGD CLFM GDRY COLL MATT'''.split())
if ARMOR: ASSET |= {'ARMO', 'ARMA', 'FSTS', 'FSTP'}
# Found the other way round: these point at the gun's keywords, or are named inside models and animations.
BY_KEYWORD = ('KSSM', 'RACE', 'IDLE')
BY_NAME = ('SNDR', 'ADDN')
# The game's own animation graphs. A gun mod that ships its own graph also brings a full set of IDLE records for it
# (draw, aim, lower, reload), tied to the graph by file name only. Without them the gun can't be drawn.
GAME_GRAPHS = {'gunbehavior.hkx', 'weaponbehavior.hkx'}

def path(b): return b.rstrip(b'\0').decode('cp1252').replace('/', '\\').lower()
def graphs(r):
    """Animation graphs a RACE record names."""
    return {path(v) for f, v in r.fields() if f == b'SGNM'} if r.sig == b'RACE' else set()
def own_graph(r):
    """The graph an IDLE record belongs to, unless it is one of the game's."""
    g = path(r.get(b'DNAM') or b'') if r.sig == b'IDLE' else ''
    return g if g and g.rsplit('\\', 1)[-1] not in GAME_GRAPHS else None

class Select:
    def __init__(s, db, guns):
        """guns: the gun plugins to merge. Records of our own plugins that depend on them can move too."""
        s.db, s.guns = db, set(guns)
        s.whole = set()                             # records whose scripts and effects come along
        s.keep, s.why, s.cut = {}, {}, collections.defaultdict(list)   # cut: (type of the record, field, type it points at)
        dep = {}
        def depends(n, seen=()):
            if n in s.guns: return True
            if n not in db.p or n in seen: return False
            if n not in dep: dep[n] = any(depends(m.lower(), seen + (n,)) for m in db.p[n].masters)
            return dep[n]
        s.depends = depends
        s.parts = collections.defaultdict(list)     # attach point -> [(key, target keywords)]
        s.recipes = collections.defaultdict(list)   # what a recipe makes -> [recipe]
        for k in db.ver:
            w = db.win(k)
            if not w: continue
            n, r = w; t = r.sig
            if t == b'OMOD' and not r.flags & 0x20:
                L = db.links(n, r)
                ap = [q for _, f, o, q in L if f == 'DATA' and o == 16]
                mn = {q for _, f, o, q in L if f == 'MNAM'}
                s.parts[ap[0] if ap else None].append((k, mn, any(f == 'LNAM' for _, f, o, q in L)))
            elif t == b'COBJ' and not r.flags & 0x20:
                for _, f, o, q in db.links(n, r):
                    if f == 'CNAM': s.recipes[q].append(k)
    def movable(s, key): return s.depends(key[0]) and key in s.db.ver
    def type(s, key):
        w = s.db.win(key); return w[1].sig.decode() if w else None
    def add(s, key, why):
        todo = [(key, why)]
        while todo:
            k, y = todo.pop()
            if k in s.keep or not s.movable(k): continue
            w = s.db.win(k)
            if not w: continue
            s.keep[k] = w; s.why[k] = y
            n, r = w; t = r.sig.decode()
            if (k[0], s.db.edid(k)) in FUNCTIONS: s.whole.add(k)
            for i, f, o, q in s.db.links(n, r):
                if not s.movable(q): continue
                u = s.type(q)
                if u is None: continue
                if k in s.whole and u in FUNCTION_TYPES or u == 'ENCH' and (q[0], s.db.edid(q)) in FUNCTIONS:
                    s.whole.add(q); todo.append((q, k)); continue
                if k in s.whole and f == 'VMAD' and u in ASSET: todo.append((q, k)); continue
                if ARMOR and t == 'INNR' and (k[0], s.db.edid(k)) in names.RULES: continue     # rewritten in build.py
                ours = u == 'INNR' and (s.db.win(q)[0] not in s.guns or ARMOR and (q[0], s.db.edid(q)) in names.RULES)          # our own naming rules stay
                if f == 'CTDA' and u == 'KYWD' and t in ('SNDR', 'IDLE') or u == 'LVLI' and t in ('WEAP', 'LVLI') and q[0] not in s.guns:
                    todo.append((q, k)); continue                                # our own ammo lists for robot guns
                if f == 'VMAD' or f == 'CTDA' or u not in ASSET and not ours and (t, u) != ('PROJ', 'WEAP'):
                    s.cut[(t, f, u)].append((k, q)); continue
                todo.append((q, k))
    def gun(s, key):
        """A gun, every part that fits it and can be had, then the sound and animation records for its keywords."""
        db = s.db; s.add(key, 'gun')
        n, r = db.win(key); L = db.links(n, r)
        kw = {q for _, f, o, q in L if f == 'KWDA'}
        points = {q for _, f, o, q in L if f == 'APPR'}
        built = {q for _, f, o, q in L if f == 'OBTS'}
        done = set(); grown = True; fit = []
        while grown:
            grown = False
            for p in list(points):
                for k, target, loose in s.parts.get(p, ()):
                    if k in done or not (target & kw or ARMOR and not target): continue      # an armor part without a target fits all
                    if not (k in built or loose or any(s.usable(c) for c in s.recipes.get(k, ()))): continue
                    done.add(k); fit.append(k); grown = True
                    m, o = db.win(k)
                    if k[0] in s.guns: s.add(k, key)      # our own extra parts stay in their plugins
                    d = o.get(b'DATA'); c = struct.unpack_from('<I', d, 20)[0]
                    for _, f, at, q in db.links(m, o):
                        if f == 'DATA' and 24 <= at < 24 + 4*c: points.add(q)
        s.part_recipes(fit)
        return fit
    def part_recipes(s, fit):
        db = s.db
        for k in fit:
            cs = s.recipes.get(k, ()); alive = [c for c in cs if not s.dead(c)]
            # a part that only a switch or a found magazine unlocked keeps one recipe, without that condition
            for c in alive or sorted(cs, key=lambda c: ('debug' in db.edid(c).lower(), c))[:1]:
                if c[0] in s.guns: s.recipe(c, k)
    def game_gear(s):
        """Parts for the game's own gear, and the changes to that gear they need."""
        fit = [k for p in s.parts.values() for k, target, loose in p if k[0] in GAME_GEAR and (loose or s.recipes.get(k))]
        for k in fit: s.add(k, 'game gear')
        s.part_recipes(fit)
        s.over = {}
        for m, owner, i in OVERRIDES:
            k = owner, i
            if m not in s.guns or s.db.win(k)[0] != m: continue           # one of our plugins has the last word
            s.over[k] = s.db.win(k)
            for _, f, o, q in s.db.links(*s.over[k]):
                if s.movable(q): s.add(q, k)
    def roots(s):
        """The guns or armor to start from. Armor the player can't have counts only if something that stays uses it."""
        db = s.db; mine = [k for k in db.ver if k[0] in s.guns and s.type(k) in ROOT]
        if not ARMOR: return mine
        used = set()
        for n in db.order:
            if n in s.guns or n in db.dev: continue
            for r in db.p[n].recs:
                k = db.p[n].owner(r.fid)
                if k[0] not in s.guns and db.win(k)[1] is r: used |= {q for _, f, o, q in db.links(n, r) if q[0] in s.guns}
        s.used = {q for q in used if s.type(q) in ASSET}
        return [k for k in mine if not db.win(k)[1].flags & 4 or k in used]
    def usable(s, c):
        return True     # a removed recipe makes nothing, so it isn't in s.recipes
    def fate(s, p, v):
        """What a condition on a record that is left behind comes to now that no script changes it: True, False, or None if unknown."""
        fn = struct.unpack_from('<H', v, 8)[0]; val = struct.unpack_from('<f', v, 4)[0]
        q = p.owner(struct.unpack_from('<I', v, 12)[0])
        if v[0] & 4 or q[0] not in s.guns: return None
        if fn == 74: x = struct.unpack('<f', s.db.win(q)[1].get(b'FLTV'))[0]      # GetGlobalValue
        elif fn == 448: x = 0                                                    # HasPerk, and nothing gives the perk any more
        else: return None
        return [x == val, x != val, x > val, x >= val, x < val, x <= val][v[0] >> 5]
    def dead(s, c):
        n, r = s.db.win(c); C = [v for f, v in r.fields() if f == b'CTDA']; F = [s.fate(s.db.p[n], v) for v in C]
        if any(x is not None and (v[0] & 1 or i and C[i-1][0] & 1) for i, (x, v) in enumerate(zip(F, C))): raise ValueError(f'{c}: a switch in an "or" condition')
        return False in F
    def recipe(s, c, k):
        if c in s.keep: return
        s.keep[c] = s.db.win(c); s.why[c] = k
        n, r = s.keep[c]
        for i, f, o, q in s.db.links(n, r):
            if not s.movable(q): continue
            u = s.type(q)
            if u == 'KYWD' and f != 'CTDA': s.add(q, c)
            elif q not in s.keep: s.cut[('COBJ', f, u)].append((c, q))
    def surroundings(s):
        """Sound and animation records that point at a kept keyword, then sounds and nodes known by name."""
        db = s.db; grown = True
        while grown:
            grown = False
            for k in db.ver:
                if k in s.keep or k[0] not in s.guns: continue
                w = db.win(k)
                if not w or w[1].sig.decode() not in BY_KEYWORD: continue
                if any(q in s.keep and s.type(q) in ('KYWD', 'WEAP') for _, f, o, q in db.links(*w)):
                    s.add(k, 'keyword'); grown = True
        used = set().union(*(graphs(r) for n, r in s.keep.values()))
        for k in db.ver:
            if k not in s.keep and k[0] in s.guns and db.win(k) and own_graph(db.win(k)[1]) in used: s.add(k, 'graph')
        have = {k[0] for k, (n, r) in s.keep.items() if r.sig.decode() in ROOT}
        for k in db.ver:
            if k not in s.keep and k[0] in have and k[0] in s.guns and s.type(k) in BY_NAME: s.add(k, 'by name')
