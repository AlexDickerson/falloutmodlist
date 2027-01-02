"""Optional private adapter for five guns. Never stage its output."""
import sys
from pathlib import Path
from room import NAME, ROOT, race_id, SETS, LANES, entries, ordered, esp, field, fields, group, record, struct, u

GUNS = [('IronManGuns.esp', 0x001fa5), ('IronManGuns.esp', 0x0bc808), ('IronManGuns.esp', 0x140800),
        ('IronManGuns.esp', 0x010015), ('IronManGuns.esp', 00F001)]


def weapon_grip(src, local_id):
    data = next(src.data(*r[2:]) for r in src.records(['WEAP'])
                if src.key(r[1]) == (src.name, local_id))
    keywords = {k for k, in struct.iter_unpack('<I', dict(esp.subs(data))['KWDA'])}
    # Only fall back to WeaponType when the gun has no vanilla AnimsGrip.
    for key, grip in [(0x1f948, 'pistol'), (0x464ef, 'gripriflestraight'), (0x1f947, 'assault'),
                      (0x4a0a0, 'pistol'), (0x226454, 'gripriflestraight'), (0x226455, 'assault')]:
        if key in keywords:
            print(src.name, hex(key), grip)
            return grip
    raise ValueError(f'No grip match for {src.name}')


def range_weapons(official, own):
    # Preserve vanilla grip/attachment combinations without altering the list's
    # power-armor rules. Only the private adapter contains these test bases.
    base = esp.Plugin(official / 'Fallout4.esm', 'Fallout4.esm')
    targets = {0x1f669: (0x801, 'Minigun'), 0x3f6f8: (0x802, 'Launcher')}
    weapons = []
    for r in base.records(['WEAP']):
        if r[1] not in targets:
            continue
        local, name = targets[r[1]]
        data = fields(EDID='IMRange' + name)
        named = False
        for k, v in esp.subs(base.data(*r[2:])):
            if k in ('EDID', 'VMAD'):
                continue
            if k == 'FULL':
                data += fields(FULL='' if named else 'Range ' + name)
                named = True
            elif k == 'DESC':
                data += fields(DESC='')
            else:
                data += field(k.encode(), v)
        weapons.append(record(b'WEAP', own + local, data))
    assert len(weapons) == 2
    return group(b'WEAP', 0, b''.join(weapons))


def human_voices(base):
    human = next(r for r in base.records(['RACE']) if r[1] == 0x13746)
    pair = dict(esp.subs(base.data(*human[2:])))['VTCK']
    if not all(0 < voice < 0x1000000 for voice in struct.unpack('<II', pair)):
        raise ValueError('Expected two Fallout4.esm voice types on HumanRace')
    return pair


def additions(masters, rows, voices):
    """Target each test graph without changing the shared human graph."""
    owner = len(masters) << 24
    room = masters.index(NAME) << 24
    records = []
    for i, (tag, _) in enumerate(SETS):
        assert rows[i], tag
        target = room | ((race_id(i) + 1) & 0xffffff)
        data = fields(EDID='IMPrivateGuns' + tag, DATA=bytes(200), VTCK=voices)
        data += fields(SADD=target) + b''.join(rows[i])
        records.append(record(b'RACE', owner + 0x810 + LANES[i+1] - 1, data))
    return group(b'RACE', 0, b''.join(records))


def adapter(snapshot, out, official):
    root = out / 'Meshes' / ROOT / 'IMSets'
    folders = {p.name: {str(f.parent.relative_to(p)).replace('.', '') for f in p.rglob('*.hkx')}
               for p in root.iterdir()}
    masters = ['Fallout4.esm'] + [name for name, _ in GUNS] + [NAME]
    rows = [[] for _ in SETS]
    for index, (name, form) in enumerate(GUNS, 1):
        src = esp.Plugin(snapshot / name, name)
        grip = weapon_grip(src, form)
        count = sum(map(len, rows))
        for r in src.records(['RACE']):
            data = src.data(*r[2:])
            if dict(esp.subs(data)).get('SADD') != u(0x166729):
                continue
            for entry, role in entries(data):
                if role != 1:
                    continue
                paths = [v[:-1].decode('latin1') for k, v in entry if k == 'SAPT']
                if any(x in ' '.join(paths).lower() for x in ('player', 'synth', '1stperson')):
                    continue
                prefix = b''
                behavior = b''
                for k, v in entry:
                    if k == 'SGNM':
                        behavior = field(b'SGNM', v)
                        continue
                    if k == 'SAPT':
                        continue
                    if k in ('STKD', 'SAKD'):
                        owner, local = src.key(int.from_bytes(v, 'little'))
                        if owner not in ('fallout4.esm', src.name) or (owner == 'fallout4.esm' and local in (0x6b508, 0x1abc07)):
                            break
                        v = u(local | (index << 24 if owner == src.name else 0))
                    prefix += field(k.encode(), v)
                else:
                    for i, (tag, pack) in enumerate(SETS):
                        search = ordered(paths, tag, pack, folders[pack], grip)
                        rows[i].append(prefix + behavior + b''.join(fields(SAPT=p) for p in search)
                                       + fields(SRAF=1))
        print(name, sum(map(len, rows)) - count)
    head = fields(HEDR=struct.pack('<fII', 1, 4 + len(rows), 0x810 + max(LANES)))
    head += b''.join(fields(MAST=m, DATA=bytes(8)) for m in masters)
    base = esp.Plugin(official / 'Fallout4.esm', 'Fallout4.esm')
    body = additions(masters, rows, human_voices(base))
    body += range_weapons(official, len(masters) << 24)
    (out / 'IronManAnimWeapons.esp').write_bytes(record(b'TES4', 0, head, 0x200) + body)


if __name__ == '__main__':
    adapter(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
