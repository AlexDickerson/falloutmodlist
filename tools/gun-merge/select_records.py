"""Pick the records a gun needs to load, show, move and sound right. Everything else stays behind."""
import collections, struct
from links import offsets

# Followed when a needed record points at one.
ASSET = set('''KYWD MSWP SNDR SNCT SOPM STAT MSTT PROJ EXPL LIGH IPDS IPCT TXST AMDL ZOOM IMAD IMGS EFSH ADDN TRNS STAG
RACE IDLE DEBR LENS AMMO MISC OMOD KSSM ANIO ARTO DMGT RFCT SPGD CLFM GDRY COLL MATT'''.split())
# Found the other way round: these point at the gun's keywords, or are named inside models and animations.
BY_KEYWORD = ('KSSM', 'RACE', 'IDLE')
BY_NAME = ('SNDR', 'ADDN')

class Select:
    def __init__(s, db, guns):
        """guns: the gun plugins to merge. Records of our own plugins that depend on them can move too."""
        s.db, s.guns = db, set(guns)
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
            for i, f, o, q in s.db.links(n, r):
                if not s.movable(q): continue
                u = s.type(q)
                if u is None: continue
                ours = u == 'INNR' and s.db.win(q)[0] not in s.guns          # our own naming rules stay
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
                    if k in done or not target & kw: continue
                    if not (k in built or loose or any(s.usable(c) for c in s.recipes.get(k, ()))): continue
                    done.add(k); fit.append(k); grown = True
                    m, o = db.win(k)
                    if k[0] in s.guns: s.add(k, key)      # our own extra parts stay in their plugins
                    d = o.get(b'DATA'); c = struct.unpack_from('<I', d, 20)[0]
                    for _, f, at, q in db.links(m, o):
                        if f == 'DATA' and 24 <= at < 24 + 4*c: points.add(q)
        for k in fit:
            for c in s.recipes.get(k, ()):
                if s.usable(c) and c[0] in s.guns: s.recipe(c, k)
        return fit
    def usable(s, c):
        return True     # a removed recipe makes nothing, so it isn't in s.recipes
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
        have = {k[0] for k, (n, r) in s.keep.items() if r.sig == b'WEAP'}
        for k in db.ver:
            if k not in s.keep and k[0] in have and k[0] in s.guns and s.type(k) in BY_NAME: s.add(k, 'by name')
