"""Optional private adapter for five guns. Never stage its output."""
import sys
from pathlib import Path
from room import NAME, ROOT, SETS, entries, ordered, esp, field, fields, group, record, struct, u

GUNS = [('CW9mmPistol.esp', 0xfa5), ('Eb_1911.esp', 0x808), ('PPSh-41.esp', 0x800),
        ('Remington870.esp', 0x15), ('MWIIM4.esp', 1)]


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


def adapter(snapshot, out, official):
    root = out / 'Meshes' / ROOT / 'IMSets'
    folders = {p.name: {str(f.parent.relative_to(p)).replace('.', '') for f in p.rglob('*.hkx')}
               for p in root.iterdir()}
    masters = ['Fallout4.esm'] + [name for name, _ in GUNS] + [NAME]
    rows = []
    for index, (name, form) in enumerate(GUNS, 1):
        src = esp.Plugin(snapshot / name, name)
        grip = weapon_grip(src, form)
        count = len(rows)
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
                        if any('\\IMSets\\' in p for p in search):
                            rows.append(fields(SAKD=((len(masters)-1) << 24) + 0x810 + i) + prefix + behavior
                                        + b''.join(fields(SAPT=p) for p in search) + fields(SRAF=1))
        print(name, len(rows) - count)
    assert rows
    head = fields(HEDR=struct.pack('<fII', 1, 5, 0x803))
    head += b''.join(fields(MAST=m, DATA=bytes(8)) for m in masters)
    race = fields(EDID='IMPrivateGuns', DATA=bytes(200)) + b''.join(rows) + fields(SADD=0x166729)
    body = group(b'RACE', 0, record(b'RACE', (len(masters) << 24) + 0x800, race))
    body += range_weapons(official, len(masters) << 24)
    (out / 'IronManAnimWeapons.esp').write_bytes(record(b'TES4', 0, head, 0x200) + body)


if __name__ == '__main__':
    adapter(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
