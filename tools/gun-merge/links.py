"""Where each Fallout 4 record keeps its links to other records.

offsets(sig, field, data) lists the byte offsets of every form number in a field. scan.py is the check on this
file: a number that looks like a link and isn't listed here is reported, never skipped silently.
"""
import struct

# The whole field is one form number, or an array of them.
WHOLE = {
 '*': 'KWDA APPR PTRN MODS MO2S MO3S MO4S MO5S ETYP EITM INRD DEST_ EFID CRIF PRPS_ FIMD INAM_ STCP DNAM_ XEZN XLCN BIDS BAMT',
 'ACHR': 'NAME XEZN XLKR_ XLRL', 'REFR': 'NAME XEZN XLRL XEMI XLIB XTNM XMBR', 'ACTI': 'SNAM VNAM WNAM RNAM KNAM NTRM', 'ADDN': 'LNAM SNAM',
 'ARMA': 'RNAM MODL NAM0 NAM1 NAM2 NAM3 SNDD ONAM', 'ARMO': 'YNAM ZNAM MODL RNAM BIDS BAMT TNAM', 'ALCH': 'CUSD YNAM ZNAM', 'AMMO': 'YNAM ZNAM',
 'BOOK': 'INAM YNAM ZNAM', 'CELL': 'LTMP XCLR XCAS XCMO XCIM XCWT XCCM XILL XOWN_ XWEM', 'CMPO': 'CUSD MNAM GNAM', 'COBJ': 'YNAM ZNAM CNAM BNAM FNAM ANAM',
 'CONT': 'SNAM QNAM TNAM ONAM', 'DEBR': '', 'DIAL': 'BNAM QNAM KNAM', 'EFSH': '', 'EXPL': 'EITM MNAM', 'FACT': 'JAIL WAIT STOL PLCN CRGR JOUT VEND VENC',
 'FLST': 'LNAM', 'FSTS': 'DATA', 'FSTP': 'DATA', 'ARTO': '', 'FURN': 'NAM1_ KNAM', 'HAZD': 'MNAM', 'IMAD': 'RDSD_', 'IPCT': 'DNAM ENAM SNAM NAM1 NAM3 NAM2', 'KSSM': 'DNAM ENAM VNAM KNAM',
 'KYWD': '', 'LGTM': '', 'LIGH': 'LNAM WGDR SNAM', 'LVLI': 'LVLG LVSG ONAM_', 'LVLN': 'LVLG', 'LVSP': '', 'MESG': 'INAM QNAM',
 'MGEF': 'MDOB ESCE', 'MISC': 'YNAM ZNAM', 'MSTT': 'SNAM', 'NOTE': 'SNAM INAM', 'NPC_': 'INAM VTCK TPLT RNAM SPLO WNAM ANAM ATKR SPOR OCOR GWOR ECOR FTYP RCLR PKID CNAM PNAM HCLF BCLF ZNAM GNAM DOFT SOFT DPLT CRIF FTST TPTA PFRN CSDI CSCR HNAM_ LTPT LTPC FCPL PRKR_ NAM6_',
 'OMOD': 'MNAM FNAM LNAM', 'OTFT': 'INAM', 'PERK': 'NNAM SNAM', 'PROJ': '', 'QUST': 'ALCO ALFR ALUA ALFA_ ALFC ALEQ ALDN ALSP ALPC VTCK ALFI_ QTGL LNAM GNAM FNAM_ KNAM ECOR SPOR OCOR GWOR',
 'RACE': 'WNAM STKD SAKD SRAC SADD GNAM NAM4 NAM5 NAM7 ONAM LNAM NAM8 RNAM SPLO VTCK HCLF QNAM BMMP_ WKMV RNMV SWMV FLMV SNMV UNES ETYP HEAD DFTM DFTF AHCM AHCF FTSM FTSF UNWP_ RBPC_ MSID_ SNAM_ PHSM_ YNAM_ NAME_',
 'SNCT': 'PNAM ONAM', 'SNDR': 'GNAM SNAM ONAM BNAM DNAM', 'SOPM': 'ENAM', 'SPEL': '', 'STAT': '', 'TERM': 'SNAM PNAM QNAM TNAM FNAM_ NAM1_',
 'TXST': '', 'WEAP': 'BIDS BAMT INRD LNAM WAMD WZMD INAM YNAM ZNAM EAMT_ SNAM UNAM NAM2 STCP NNAM', 'ECZN': '', 'DMGT': '', 'GLOB': '', 'AVIF': '', 'TRNS': '',
 'WRLD': 'XLCN CNAM NAM2 NAM3 ZNAM LTMP XEZN_ WNAM', 'PACK': 'QNAM', 'LCTN': 'PNAM NAM1_ MNAM',
}
# Fixed places inside a field: type+field -> (offsets, step). A step repeats them to the end of the field.
FIXED = {
 'BPTD BPND': ((4, 8, 16, 20, 52, 56, 66, 79, 83, 87, 91), 0),
 'ENCH ENIT': ((28, 32), 0), 'SPEL SPIT': ((32,), 0), 'ALCH ENIT': ((8, 16), 0), 'AMMO DNAM': ((0,), 0), 'DMGT DNAM': ((0, 4), 8), 'ECZN DATA': ((0, 4), 0),
 'EXPL DATA': ((0, 4, 8, 12, 16, 20), 0), 'FACT XNAM': ((0,), 0), 'FACT PLVD': ((4,), 0), 'FACT CRVA': ((), 0), 'HAZD DNAM': ((24, 28, 32, 36), 0), 'IDLE ANAM': ((0, 4), 0), 'IPDS PNAM': ((0, 4), 0),
 'QUST ALLA': ((0,), 0), 'PERK EPFD': ((0,), 0), 'KSSM RNAM': ((4,), 0), 'LVLI LVLO': ((4,), 0), 'LVLN LVLO': ((4,), 0), 'LVLI LLKC': ((0,), 8), 'LVLN LLKC': ((0,), 8),
 'MGEF DATA': ((8, 16, 24, 32, 36, 68, 72, 76, 88, 92, 96, 100, 116, 120, 124, 128, 132, 136), 0), 'MGEF SNDD': ((4,), 8),
 'MISC CVPA': ((0,), 8), 'MISC CDIX': ((), 0), 'COBJ FVPA': ((0,), 8), 'CMPO CUSD': ((0,), 0), 'NPC_ SNAM': ((0,), 0), 'NPC_ PRKR': ((0,), 0),
 'PROJ DNAM': ((16, 20, 32, 36, 52, 56, 60, 80, 84, 89), 0), 'PROJ VNAM': ((), 0), 'STAG TNAM': ((0,), 0),
 'WEAP CRDT': ((8,), 0), 'WEAP DNAM': ((0, 40, 44, 73, 77, 81, 85, 89, 93, 97, 101), 0), 'WEAP FNAM': ((29,), 0), 'ZOOM GNAM': ((8,), 0),
 '* PRPS': ((0,), 8), '* DAMA': ((0,), 8), '* CNTO': ((0,), 0), '* COED': ((0, 4), 0), '* DSTD': ((8, 12), 0), '* XOWN': ((0,), 0), '* XLKR': ((0, 4), 0), '* XCNT': ((), 0),
 'LIGH DATA': ((), 0), 'ACTI RADR': ((0,), 0), 'PERK DATA': ((0,), 0), 'FURN SNAM': ((), 0), 'TRNS DATA': ((), 0), 'IDLM IDLA': ((0,), 4),
 'RACE PRPS': ((0,), 8), 'ARMA SNDD': ((0,), 0), 'TERM SNAM': ((0,), 0), 'FURN FNPR': ((), 0), 'ARMO INDX': ((), 0), 'STAT DNAM': ((4,), 0), 'KYWD DATA': ((), 0),
}
_whole = {k: set(v.split()) for k, v in WHOLE.items()}

def _u32(d, i): return struct.unpack_from('<I', d, i)[0]
def _u16(d, i): return struct.unpack_from('<H', d, i)[0]

def _props(d, i, n):
    """Object mod properties, 24 bytes each: the value is a link for value types 4 and 6."""
    o = []
    for _ in range(n):
        if d[i] in (4, 6): o.append(i + 12)
        i += 24
    if i != len(d): raise ValueError(f'properties end at {i} of {len(d)}')
    return o

def obts(d):
    inc, prop = struct.unpack_from('<II', d, 0)
    i, n = 16, d[15]
    o = [i + 4*k for k in range(n)]; i += 4*n + 2
    o += [i + 7*k for k in range(inc)]; i += 7*inc
    return o + _props(d, i, prop)

def omod(d):
    inc, prop = struct.unpack_from('<II', d, 0)
    o = [16]; n = _u32(d, 20); i = 24
    o += [i + 4*k for k in range(n)]; i += 4*n
    i += 4 + 8*_u32(d, i)
    o += [i + 7*k for k in range(inc)]; i += 7*inc
    return o + _props(d, i, prop)

def vmad(d):
    """Objects in the script list. Script fragments after it are left to fragments()."""
    ver, fmt, n = struct.unpack_from('<hhH', d, 0)
    out, i = [], 6
    def text(i): return i + 2 + _u16(d, i)
    def value(t, i):
        if t == 0: return i
        if t == 1: out.append(i + 4 if fmt == 2 else i); return i + 8
        if t == 2: return text(i)
        if t in (3, 4): return i + 4
        if t == 5: return i + 1
        if t == 7: return struct_(i)
        if 11 <= t <= 17:
            n = _u32(d, i); i += 4
            for _ in range(n): i = value(t - 10, i)
            return i
        raise ValueError(f'script value type {t}')
    def struct_(i):
        n = _u32(d, i); i += 4
        for _ in range(n):
            i = text(i); t = d[i]; i = value(t, i + 2)
        return i
    def script(i):
        i = text(i) + 1; n = _u16(d, i); i += 2
        for _ in range(n):
            i = text(i); t = d[i]; i = value(t, i + 2)
        return i
    for _ in range(n): i = script(i)
    return out, i, script

def vmad_all(sig, d):
    out, i, script = vmad(d)
    if i == len(d): return out
    if sig == 'QUST':
        i += 1; n = _u16(d, i); i += 2
        i = script(i) if _u16(d, i) else i + 2
        for _ in range(n):
            i += 2 + 2 + 4 + 1
            i += 2 + _u16(d, i); i += 2 + _u16(d, i)
        m = _u16(d, i); i += 2
        for _ in range(m):
            out.append(i + 4); i += 8 + 4          # the alias, then version and format
            k = _u16(d, i); i += 2
            for _ in range(k): i = script(i)
    else:                                          # perks, terminals, packages: one fragment script
        i += 1
        if sig == 'PACK': i += 1
        i = script(i) if _u16(d, i) else i + 2
        n = _u16(d, i); i += 2
        for _ in range(n):
            i += 2 + 2 + 1
            i += 2 + _u16(d, i); i += 2 + _u16(d, i)
    if i != len(d): raise ValueError(f'{sig} fragments end at {i} of {len(d)}')
    return out

def offsets(sig, field, d):
    k = f'{sig} {field}'
    if field == 'VMAD': return [] if sig in ('INFO', 'SCEN', 'PACK') else vmad_all(sig, d)     # dialogue never moves
    if field == 'OBTS': return obts(d)
    if k == 'OMOD DATA': return omod(d)
    if field == 'CTDA':
        # Parameters can be numbers too: see MAYBE.
        return ([4] if d[0] & 4 else []) + [12, 16, 24]
    f = FIXED.get(k) or FIXED.get(f'* {field}')
    if k == 'PERK DATA' and len(d) not in (4, 8): return []
    if f:
        o, step = f
        if not step: return [x for x in o if x + 4 <= len(d)]
        return [b + x for b in range(0, len(d) - step + 1, step) for x in o]
    if k == 'SNDR BNAM' and len(d) != 4: return []     # sound values, not a base sound
    if field in _whole.get(sig, ()) or field in _whole['*']:
        if len(d) % 4: raise ValueError(f'{k} is {len(d)} bytes')
        return list(range(0, len(d), 4))
    return []

# Fields that hold a link or a plain number, depending on something else in the record. Only values that match a
# real record count.
MAYBE = {'CTDA', 'EPFD'}
