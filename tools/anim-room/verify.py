"""Offline consistency and privacy checks for a fresh private build."""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from room import NAME, ROOT, PACKS, SETS, LANES, ROW_STRIDE, esp, entries, struct, u, race_id


def verify(root, inputs):
    meshes = root / 'Meshes'
    assets = {str(p.relative_to(meshes)).lower(): p for p in meshes.rglob('*') if p.is_file()}
    assert all(k.startswith(ROOT.lower() + '\\imsets\\') and k.endswith('.hkx') for k in assets)
    assert all(not any(skip in k for skip in ('1stperson', 'synth', 'powerarmor', 'griprifleheavy',
                                              'griprifleshoulderfired')) for k in assets)
    assert {p.relative_to(meshes / ROOT / 'IMSets').parts[0] for p in assets.values()} == set(PACKS)
    expected = json.loads(inputs.read_text())
    assert Counter(expected.values()) == Counter(hashlib.sha256(p.read_bytes()).hexdigest()
                                                 for p in assets.values())
    counts, direct = {}, set()
    for file in sorted(root.glob('*.esp')):
        p = esp.Plugin(file, file.name)
        assert p.light
        rows = list(p.walk(next(p.groups())[1], len(p.buf)))
        assert len(rows) == struct.unpack_from('<I', p.buf, 34)[0]
        recs = [r for r in rows if r[0] != 'GRUP']
        assert len(recs) == len({r[1] for r in recs})
        assert all((r[1] == 0xff1 and r[0] == 'NAVI') or
                   (r[1] >> 24 == len(p.masters) and 0x800 <= (r[1] & 0xffffff) <= 0xfff) for r in recs)
        counts[file.name] = dict(Counter(r[0] for r in recs))
        assert 'ALCH' not in counts[file.name]
        for r in recs:
            if r[0] == 'IDLE':
                path = dict(esp.subs(p.data(*r[2:])))['GNAM'][:-1].decode().lower()
                assert path in assets and not path.endswith('add.hkx') and path not in direct
                direct.add(path)
            if file.name == NAME and r[0] == 'NPC_':
                data = dict(esp.subs(p.data(*r[2:])))
                i = LANES.index((r[1] - 0x1000840) % ROW_STRIDE)
                assert data['RNAM'] == u(race_id(i - 1) if i else 0x13746)
                assert data.get('KWDA', b'') in (b'', u(0x24593))
            if file.name == NAME and r[0] == 'RACE':
                raw = p.data(*r[2:])
                data = dict(esp.subs(raw))
                if 'SRAC' in data:
                    assert data['RNAM'] == u(0x13746) and data['SRAC'] == u(r[1]+1)
                    continue
                assert 'SADD' not in data
                changed = 0
                for entry, role in entries(raw):
                    paths = [v[:-1].decode('latin1') for k, v in entry if k == 'SAPT']
                    private = [path for path in paths if '\\IMSets\\' in path]
                    if private:
                        assert role in (0, 1)
                        assert all((meshes / path).is_dir() for path in private)
                        assert not any(k == 'SAKD' and v in (u(0x6b508), u(0x1abc07)) for k, v in entry)
                        changed += 1
                assert changed
            elif r[0] == 'RACE':
                index = LANES.index((r[1] & 0xffffff) - 0x810 + 1) - 1
                assert 0 <= index < len(SETS)
                raw = p.data(*r[2:])
                target = (p.masters.index(NAME.lower()) << 24) | ((race_id(index) + 1) & 0xffffff)
                fields = dict(esp.subs(raw))
                assert fields['SADD'] == u(target)
                assert all(0 < v < 0x1000000 for v in struct.unpack('<II', fields['VTCK']))
                for entry, role in entries(raw):
                    assert role == 1
                    actors = [v for k, v in entry if k == 'SAKD']
                    assert not set(actors).intersection([u(0x6b508), u(0x1abc07)])
                    paths = [v[:-1].decode('latin1') for k, v in entry if k == 'SAPT']
                    assert all((meshes / d).is_dir() for d in paths if '\\IMSets\\' in d)
    assert counts['IronManAnimWeapons.esp']['RACE'] == len(SETS)
    assert direct == {p for p in assets if not p.endswith('add.hkx')}
    assert counts[NAME]['RACE'] == 2 * len(SETS)
    assert counts[NAME]['ACHR'] == counts[NAME]['NPC_'] == 4 * (1 + len(SETS))
    with (root.parent / (root.name + '-clips.tsv')).open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    assert len(rows) == len(assets)
    assert sorted(int(r['clip index']) for r in rows if r['clip index']) == list(range(len(direct)))
    identity = {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
                for f in root.rglob('*') if f.is_file() and f.suffix.lower() in ('.esp', '.pex')}
    assert len(identity) == 7
    report = dict(files=identity, records=counts, sources=len(assets), playable=len(direct),
                  categories=dict(Counter(r['reachability'] for r in rows)))
    (root.parent / (root.name + '-build.json')).write_text(json.dumps(report, indent=2))
    print(counts, report['categories'])


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
