"""Optional private adapter for five guns. Never stage its output."""
import sys
from pathlib import Path
from room import NAME, ROOT, SETS, entries, candidates, esp, field, fields, group, record, struct, u

GUNS = [('CW9mmPistol.esp', 'pistol'), ('Eb_1911.esp', 'pistol'),
        ('PPSh-41.esp', 'gripriflestraight'), ('Remington870.esp', 'gripriflestraight'),
        ('MWIIM4.esp', 'gripriflestraight')]


def adapter(snapshot, out):
    root = out / 'Meshes' / ROOT / 'IMSets'
    folders = {p.name: {str(f.parent.relative_to(p)).replace('.', '') for f in p.rglob('*.hkx')}
               for p in root.iterdir()}
    masters = ['Fallout4.esm'] + [name for name, _ in GUNS] + [NAME]
    rows = []
    for index, (name, grip) in enumerate(GUNS, 1):
        src = esp.Plugin(snapshot / name, name)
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
                        add = candidates([ROOT + '\\weapon\\' + grip] + paths + [ROOT], tag, pack, folders[pack])
                        if add:
                            rows.append(fields(SAKD=((len(masters)-1) << 24) + 0x810 + i) + prefix + behavior
                                        + b''.join(fields(SAPT=p) for p in add + paths) + fields(SRAF=1))
        print(name, len(rows) - count)
    assert rows
    head = fields(HEDR=struct.pack('<fII', 1, 2, 0x801))
    head += b''.join(fields(MAST=m, DATA=bytes(8)) for m in masters)
    race = fields(EDID='IMPrivateGuns', DATA=bytes(200)) + b''.join(rows) + fields(SADD=0x166729)
    body = group(b'RACE', 0, record(b'RACE', (len(masters) << 24) + 0x800, race))
    (out / 'IronManAnimWeapons.esp').write_bytes(record(b'TES4', 0, head, 0x200) + body)


if __name__ == '__main__':
    adapter(Path(sys.argv[1]), Path(sys.argv[2]))
