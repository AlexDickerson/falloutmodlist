"""Build a private animation range with Killhouse and Gear Test primitives."""
import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('killhouse', 'gear-test-cell')]
import esp
import navmesh
from build import Ref, field, group, record, scripts, zstring
from longrange import FLOOR, LIGHT, CEILING, HALL_WALL, MARKER

NAME = 'IronManAnimRoom.esp'
OWN = 0x1000000
ROOT = 'Actors\\Character\\Animations'
PACKS = {'June': '61136-240031', 'Better': '41614-191783', 'MLVic': '57642-409874',
         'MGS': '65562-315026', 'ADSF': '57123-261002', 'ADSH': '57123-261001',
         'Hit': '70684-277646', 'MTHit': '70684-277647'}
SETS = [(name, name) for name in PACKS]
SETS += [(name + 'Player', name) for name in list(PACKS)[:4]]
BUTTONS = ['Idle', 'Walk', 'Aim', 'Fire', 'Next set (respawn)', 'Reset', 'Live swap',
           'Raider / Gunner', 'Man / Woman', 'Next weapon', 'Next action', 'Play',
           'Repeat on / off', 'Previous action', 'Previous weapon', 'Get comparison hotkeys',
           'Direct play', 'Next clip', 'Previous clip', 'Skip 25', 'Back 25', 'Direct repeat']


def u(n):
    return struct.pack('<I', n)


def fields(**kw):
    return b''.join(field(k.encode(), zstring(v) if isinstance(v, str) else
                          u(v) if isinstance(v, int) else v) for k, v in kw.items())


def copy_sets(root, out):
    manifest, folders = {}, {}
    for tag, pack in PACKS.items():
        folders[tag] = set()
        for src in sorted((root / pack).rglob('*.hkx')):
            path = [s.lower() for s in src.relative_to(root / pack).parts]
            if 'character' not in path or path[path.index('character') + 1] != 'animations':
                continue
            sub = path[path.index('character') + 2:]
            if 'synth' in sub:
                continue
            sub = [{'griprifleheavy': 'gripheavy', 'griprifleshoulderfired': 'gripshoulderfired'}.get(s, s)
                   for s in sub]
            dest = out / 'Meshes' / Path(ROOT) / 'IMSets' / tag / Path(*sub)
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = src.read_bytes()
            dest.write_bytes(data)
            manifest[str(src.relative_to(root))] = hashlib.sha256(data).hexdigest()
            folders[tag].add('\\'.join(sub[:-1]))
        assert folders[tag]
    (out.parent / (out.name + '-inputs.json')).write_text(json.dumps(manifest, indent=2))
    print(len(manifest), 'private clips')
    return folders


def entries(data):
    entry = []
    for k, v in esp.subs(data):
        if k in ('SAKD', 'STKD', 'SGNM', 'SAPT'):
            entry.append((k, v))
        elif k == 'SRAF':
            yield entry, int.from_bytes(v, 'little')
            entry = []


def candidates(paths, tag, pack, available):
    shared = [p[len(ROOT):].strip('\\').lower() for p in paths if p.lower().startswith(ROOT.lower())]
    choices = []
    if tag.endswith('Player') or pack.startswith('ADS'):
        for sub in shared:
            if sub.startswith('mt\\'):
                choices.append('mt\\player')
            else:
                choices.append((sub + '\\player').strip('\\'))
                if sub.count('\\') >= 2 and sub.startswith('weapon\\'):
                    head, suffix = sub.rsplit('\\', 1)
                    choices.append(head + '\\player\\' + suffix)
    choices.extend(shared)
    return [(ROOT + '\\IMSets\\' + pack + '\\' + sub).rstrip('\\')
            for sub in dict.fromkeys(choices) if sub in available]


def ordered(paths, tag, pack, available, grip=None):
    """Keep every original path directly after its own replacements."""
    result = []
    if grip:
        first = ROOT if grip == 'assault' else ROOT + '\\weapon\\' + grip
        result.extend(candidates([first], tag, pack, available))
        if not any(p.lower() == ROOT.lower() for p in paths):
            paths = paths + [ROOT]
    if any(p.lower().startswith(ROOT.lower() + '\\mt\\') for p in paths):
        neutral = [p for p in paths if '\\mt\\neutral' in p.lower()]
        result.extend(candidates(neutral or [ROOT + '\\mt\\neutral'], tag, pack, available))
    for path in paths:
        result.extend(candidates([path], tag, pack, available))
        result.append(path)
    return list(dict.fromkeys(result))


def race_id(index):
    return OWN + 0x8a0 + 2 * index


def search_order(entry, role, tag, pack, available):
    paths = [v[:-1].decode('latin1') for k, v in entry if k == 'SAPT']
    actors = [v for k, v in entry if k == 'SAKD']
    if role not in (0, 1) or any(x in actors for x in (u(0x6b508), u(0x1abc07))):
        return paths
    if not paths or any(x in ' '.join(paths).lower() for x in ('1stperson', 'player', 'synth', 'powerarmor')):
        return paths
    # Promote only the matching grip. The root contains assault poses.
    targets = [v for k, v in entry if k == 'STKD']
    grip = None
    if role == 1:
        for key, folder in ((0x1f948, 'pistol'), (0x464ef, 'gripriflestraight'), (0x1f947, 'assault')):
            if u(key) in targets:
                grip = folder
                break
    return ordered(paths, tag, pack, available, grip)


def race_copy(raw, source, fid, tag, pack, available):
    result = []
    entry = []
    for k, v in esp.subs(raw):
        if k in ('SAKD', 'STKD', 'SGNM', 'SAPT'):
            entry.append((k, v))
            continue
        if k == 'SRAF':
            paths = search_order(entry, int.from_bytes(v, 'little'), tag, pack, available)
            result.extend(field(q.encode(), x) for q, x in entry if q != 'SAPT')
            result.extend(fields(SAPT=path) for path in paths)
            entry.clear()
        elif k == 'EDID':
            v = zstring(f'IM{tag}{source}')
        elif k == 'FULL':
            v = zstring('Test ' + tag)
        elif k == 'DESC':
            v = zstring('')
        elif k == 'SRAC':
            assert source == 0x13746 and v == u(0x166729)
            result.append(fields(RNAM=0x13746))
            v = u(fid + 1)
        result.append(field(k.encode(), v))
    assert not entry
    return record(b'RACE', fid, b''.join(result))


def graphs(base, folders):
    sources = (0x13746, 0x166729)
    raw = {r[1]: base.data(*r[2:]) for r in base.records(['RACE']) if r[1] in sources}
    return b''.join(race_copy(raw[src], src, race_id(i) + j, tag, pack, folders[pack])
                    for i, (tag, pack) in enumerate(SETS) for j, src in enumerate(sources))


def npc(i, label, team=0):
    gunner, female = team % 2, team // 2
    index = i + team * (len(SETS) + 1)
    keys = (b'' if gunner else u(0x24593))
    data = fields(EDID=f'IMSubject{index}') + scripts('IMAnimSubject', [])
    data += fields(OBND=struct.pack('<6h', -22, -14, 0, 22, 14, 128),
                   ACBS=struct.pack('<I8H', 8 + female, 30, 10, 0, 0, 30, 0, 0, 0),
                   VTCK=0x83c7a if gunner else 0x1f5ca, RNAM=race_id(i - 1) if i else 0x13746, WNAM=0xada90, ATKR=0x13746, COCT=2)
    data += fields(CNTO=u(0x463f) + u(1)) + fields(CNTO=u(0x1f278) + u(300))
    data += fields(AIDT=bytes(2) + b'\x32' + bytes(21), **({'KSIZ': len(keys)//4, 'KWDA': keys} if keys else {}),
                   CNAM=0x5f970, FULL=('Gunner / ' if gunner else 'Raider / ') + label, DATA=b'', DNAM=struct.pack('<4H', 100, 50, 0, 1),
                   NAM5=b'\xff\0', NAM6=struct.pack('<f', 1), NAM4=struct.pack('<f', 1),
                   MWGT=struct.pack('<3f', .3, .4, .3), NAM8=1, DOFT=0xfd39d if gunner else 0x1d984)
    return record(b'NPC_', OWN + 0x840 + index, data)


def plugin(base, folders):
    n = len(SETS) + 1
    w, h = max(1536, math.ceil((n * 160 + 200) / 512) * 512), 2048
    row = [OWN + 0x900 + i for i in range(n * 4)]
    starts = [OWN + 0x940 + i for i in range(n)]
    keys = [OWN + 0x810 + i for i in range(n - 1)]
    cell = OWN + 0x800
    kept, loose = [], []

    def place(obj, x, y, z=0, angle=0, fid=None, extra=b'', sig=b'REFR', flags=0):
        dest = kept if fid else loose
        dest.append(record(sig, fid or OWN + 0xa00 + len(loose), fields(NAME=obj) + extra +
                           fields(DATA=struct.pack('<6f', x, y, z, 0, 0, math.radians(angle))),
                           flags | (0x400 if fid else 0)))

    place(MARKER, w/2, 256, fid=cell + 1)
    desk = fields(EDID='IMAnimController') + scripts('IMAnimDesk', [('Row', row), ('Sets', keys), ('Starts', starts),
            ('Ends', [OWN + 0x960 + i for i in range(n)])])
    acti = record(b'ACTI', cell + 4, desk + fields(OBND=bytes(12), MODL='SetDressing\\Consoles\\ConButtonStand01.nif', FNAM=bytes(2)))
    place(cell + 4, 50, 50, -200, fid=cell + 5)
    for i, label in enumerate(BUTTONS):
        data = fields(EDID=f'IMControl{i}') + scripts('IMAnimButton', [('Desk', Ref(cell + 5)), ('Choice', i)])
        data += fields(OBND=struct.pack('<6h', -24, -22, 0, 24, 23, 87), FULL=label,
                       MODL='SetDressing\\Consoles\\ConButtonStand01.nif', PNAM=0x334ccc, FNAM=bytes(2))
        acti += record(b'ACTI', OWN + 0x820 + i, data)
        if i not in (6, 15):  # No live keyword buttons in the race room.
            place(OWN + 0x820 + i, w/2 + (i-(len(BUTTONS)-1)/2)*60, 390, angle=90, fid=OWN + 0x980 + i)
    npcs = b''
    for i, label in enumerate(['Reference'] + [x[0] for x in SETS]):
        x = w/2 + (i-(n-1)/2)*160
        for team in range(4):
            npcs += npc(i, label, team)
        place(0x3b, x, 1400, angle=180, fid=starts[i])
        place(0x3b, x, 640, angle=180, fid=OWN + 0x960 + i)
        for team in range(4):
            index = i + team * n
            place(OWN + 0x840 + index, x, 1400, angle=180, fid=row[index], sig=b'ACHR',
                  flags=0x800 if team else 0, extra=fields(XLKR=u(0) + u(OWN + 0x960 + i)))
    for x in range(256, w, 512):
        for y in range(256, h, 512):
            place(FLOOR, x, y)
            place(LIGHT, x, y, 430, extra=fields(XRDS=struct.pack('<f', 800)))
    for x in range(128, w, 256):
        for y in range(128, h, 256):
            place(CEILING, x, y, 288)
        place(HALL_WALL, x, 112, 0, 270)
        place(HALL_WALL, x, h-112, 0, 90)
    for y in range(128, h, 256):
        place(HALL_WALL, 112, y)
        place(HALL_WALL, w-112, y, 0, 180)
    mesh = navmesh.build((16, 16, w-16, h-16), [])
    loose.append(record(b'NAVM', cell+2, fields(NVNM=navmesh.write(mesh, cell), MNAM=b'')))
    info = struct.pack('<II3ffIIIBIII', cell+2, 0, w/2, h/2, 0, 0, 0, 0, 0, 0, navmesh.CRC_NAVMESH, 0, cell)
    navi = record(b'NAVI', 0xff1, fields(NVER=15, NVMI=info))
    kids = group(cell, 6, group(cell, 8, b''.join(kept)) + group(cell, 9, b''.join(loose)))
    data = fields(EDID='IronManAnimRoom', FULL='Animation comparison', DATA=b'\1\0', LTMP=0x47e10)
    cells = group(8, 2, group(4, 3, record(b'CELL', cell, data) + kids))
    keywords = b''.join(record(b'KYWD', key, fields(EDID='IMSet'+tag, TNAM=0)) for key, (tag, _) in zip(keys, SETS))
    hotkeys = b''
    for i, title in enumerate(['Cycle nearby', 'Spread nearby']):
        data = fields(EDID=f'IMHotkey{i}') + scripts('IMAnimKey', [('Desk', Ref(cell+5)), ('Mode', i)])
        data += fields(OBND=bytes(12), FULL='Animation / ' + title, MODL='Props\\Stimpack01.nif',
                       DATA=bytes(4), ENIT=u(0) + u(1) + bytes(12), DNAM=0)
        hotkeys += record(b'ALCH', OWN + 0x880 + i, data)
    counters = b''.join(record(b'GLOB', OWN + 0x890 + i,
                               fields(EDID='IMAnim' + key, FNAM=b'f', FLTV=bytes(4)))
                        for i, key in enumerate(['Accepted', 'FireEvents', 'Actions', 'Keys']))
    parts = [(b'KYWD', keywords), (b'GLOB', counters), (b'RACE', graphs(base, folders)), (b'ACTI', acti),
             (b'NPC_', npcs), (b'ALCH', hotkeys), (b'CELL', cells), (b'NAVI', navi)]
    blob = b''.join(group(k, 0, v) for k, v in parts)
    count = 6 + len(parts) + len(keys) + 2 * len(SETS) + len(BUTTONS)+1 + len(row) + 6 + len(loose) + len(kept) + 1
    head = fields(HEDR=struct.pack('<fII', 1, count, 0x1000), MAST='Fallout4.esm', DATA=bytes(8))
    return record(b'TES4', 0, head, 0x200) + blob


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('official', type=Path)
    parser.add_argument('extracted', type=Path)
    parser.add_argument('out', type=Path)
    a = parser.parse_args()
    assert HERE.parents[1] not in a.out.resolve().parents
    base = esp.Plugin(a.official / 'Fallout4.esm', 'Fallout4.esm')
    out = a.out / NAME
    out.write_bytes(plugin(base, copy_sets(a.extracted, a.out)))
    p = esp.Plugin(out, NAME)
    rows = list(p.walk(next(p.groups())[1], len(p.buf)))
    assert len(rows) == struct.unpack_from('<I', p.buf, 34)[0]
    ids = [r[1] for r in rows if r[0] != 'GRUP']
    assert len(set(ids)) == len(ids) and max(ids) <= OWN + 0xfff
    changes = dict(add=[a.out.name], ini={'fallout4.ini': {'Papyrus': {'bEnableLogging': 1, 'bEnableTrace': 1}}})
    (a.out.parent / (a.out.name + '.json')).write_text(json.dumps(changes))
    print(NAME, len(rows), hashlib.sha256(p.buf).hexdigest())


if __name__ == '__main__':
    main()
