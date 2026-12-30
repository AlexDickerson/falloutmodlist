#!/usr/bin/env python3
"""python leftovers.py IN_DIR OUT_DIR WeaponBalance.esp [other plugins...]
Two small fixes from the 2026-12-30 audit of WeaponBalance.esp.
  1. Winchester 1895 (WPNBO6_BO6Erie) range 500/500 -> 600/1000, in every plugin given that carries it.
  2. 00DakHydeCarbine out of CLL_LOREFRIENDLY_OTHER_UNCOMMON (stays in RIFLE_COMMON).
     Wattz laser rifle out of CLL_LOREFRIENDLY_LASERRIFLE_UNCOMMON (stays in LASERRIFLE_COMMON).
     List edits apply to WeaponBalance.esp only.
Name WeaponBalance.esp first. Stops if an old value differs."""
import sys, os, struct, hashlib
u = lambda b, o=0: struct.unpack_from('<I', b, o)[0]
DROP = {'CLL_LOREFRIENDLY_OTHER_UNCOMMON': '00DakHydeCarbine',
        'CLL_LOREFRIENDLY_LASERRIFLE_UNCOMMON': 'WattzLaserGun'}

def subs(b):
    i = 0
    while i < len(b):
        n = struct.unpack_from('<H', b, i + 4)[0]
        yield b[i:i+4], b[i+6:i+6+n]
        i += 6 + n

def pack(s):
    return b''.join(t + struct.pack('<H', len(x)) + x for t, x in s)

def edid(b):
    return next((x[:-1].decode('cp1252') for t, x in subs(b) if t == b'EDID'), '')

def records(d):
    i = 24 + u(d, 4)
    while i < len(d):
        e, j = i + u(d, i+4), i + 24
        while j < e:
            z = u(d, j+4)
            yield d[j:j+4], u(d, j+8), u(d, j+12), d[j+24:j+24+z]
            j += 24 + z
        i = e

def patch(d, lists):
    weap = {f: edid(b) for t, fl, f, b in records(d) if t == b'WEAP' and not fl & 0x40000}
    done, i = [], 24 + u(d, 4)
    out = d[:i]
    while i < len(d):
        e, j, R = i + u(d, i+4), i + 24, b''
        while j < e:
            z = u(d, j+4)
            h, b = d[j:j+24], d[j+24:j+24+z]
            j += 24 + z
            t, plain = h[:4], not u(h, 8) & 0x40000
            name = edid(b) if plain and t in (b'WEAP', b'LVLI') else ''
            if t == b'WEAP' and name == 'WPNBO6_BO6Erie':
                S = list(subs(b)); assert pack(S) == b
                k = next(n for n, (s, _) in enumerate(S) if s == b'DNAM')
                x = bytearray(S[k][1])
                old = struct.unpack_from('<ff', x, 16)
                assert old == (500.0, 500.0), (name, 'range is', old)
                struct.pack_into('<ff', x, 16, 600.0, 1000.0)
                S[k] = (b'DNAM', bytes(x)); b = pack(S); done.append(name + ' range')
            elif lists and t == b'LVLI' and name in DROP:
                S = list(subs(b)); assert pack(S) == b
                keep = [(s, x) for s, x in S
                        if not (s == b'LVLO' and weap.get(u(x, 4), '').split(']')[-1] == DROP[name])]
                gone = len(S) - len(keep)
                if gone:
                    assert gone == 1, (name, gone)
                    count = sum(s == b'LVLO' for s, _ in keep)
                    keep = [(s, bytes([count]) if s == b'LLCT' else x) for s, x in keep]
                    b = pack(keep); done.append(f'{name} -{DROP[name]} ({u(h, 12):08X})')
            R += h[:4] + struct.pack('<I', len(b)) + h[8:] + b
        out += d[i:i+4] + struct.pack('<I', len(R) + 24) + d[i+8:i+24] + R
        i = e
    return out, done

if __name__ == '__main__':
    src, dst, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    assert names and names[0].lower() == 'weaponbalance.esp' and os.path.abspath(src) != os.path.abspath(dst)
    results = []
    for n, name in enumerate(names):
        d = open(os.path.join(src, name), 'rb').read()
        out, done = patch(d, n == 0)
        if n == 0:
            assert sum(' -' in x for x in done) == 3, ('list removals', done)
        results.append((name, d, out, done))
    os.makedirs(dst, exist_ok=True)
    for name, d, out, done in results:
        if done:
            open(os.path.join(dst, name), 'wb').write(out)
        print(name, hashlib.md5(d).hexdigest()[:8], '->', hashlib.md5(out).hexdigest()[:8], done or 'unchanged, not written')
