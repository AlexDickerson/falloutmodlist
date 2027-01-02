"""Find every place a link into a set of plugins could sit, without knowing the layouts.
Used to check the layouts in links.py, never to change a file."""
import re, struct, collections
TEXT = {b'EDID', b'FULL', b'DESC', b'MODL', b'MOD2', b'MOD3', b'MOD4', b'MOD5', b'ANAM_', b'ICON', b'MICO'}
def candidates(p, known, moved):
    """Yield (record, field, field number, offset, value, field length). known: plugin -> set of object numbers."""
    idx = {i: m.lower() for i, m in enumerate(p.masters) if m.lower() in moved}
    if p.name.lower() in moved: idx[len(p.masters)] = p.name.lower()
    if not idx: return
    pat = re.compile(b'(?=(...[' + b''.join(re.escape(bytes([i])) for i in idx) + b']))', re.S)
    for r in p.recs:
        for n, (k, v) in enumerate(r.fields()):
            for m in pat.finditer(v):
                x = struct.unpack('<I', m.group(1))[0]
                if (x & 0xffffff) in known.get(idx[x >> 24], ()):
                    yield r, k, n, m.start(), x, len(v)
