"""Offline consistency and privacy checks for a fresh private build."""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from room import NAME, ROOT, SETS, esp, entries, struct, u


def verify(root, inputs):
    meshes = root / 'Meshes'
    assets = {str(p.relative_to(meshes)).lower(): p for p in meshes.rglob('*') if p.is_file()}
    assert all(k.startswith(ROOT.lower() + '\\imsets\\') and k.endswith('.hkx') for k in assets)
    assert all(not any(skip in k for skip in ('1stperson', 'synth', 'powerarmor', 'griprifleheavy',
                                              'griprifleshoulderfired')) for k in assets)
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
        for r in recs:
            if r[0] == 'IDLE':
                path = dict(esp.subs(p.data(*r[2:])))['GNAM'][:-1].decode().lower()
                assert path in assets and not path.endswith('add.hkx') and path not in direct
                direct.add(path)
            if r[0] == 'RACE':
                sets = set()
                for entry, role in entries(p.data(*r[2:])):
                    assert role in (0, 1)
                    actors = [v for k, v in entry if k == 'SAKD']
                    assert not set(actors).intersection([u(0x6b508), u(0x1abc07)])
                    assert entry[0][0] == 'SAKD'
                    key = int.from_bytes(actors[0], 'little')
                    assert key >> 24 == (1 if file.name == NAME else p.masters.index(NAME.lower()))
                    sets.add(key & 0xffffff)
                    paths = [v[:-1].decode('latin1') for k, v in entry if k == 'SAPT']
                    assert any('\\IMSets\\' in path for path in paths) and '\\IMSets\\' not in paths[-1]
                    assert all((meshes / d).is_dir() for d in paths if '\\IMSets\\' in d)
                assert sets == set(range(0x810, 0x810 + len(SETS)))
    assert direct == {p for p in assets if not p.endswith('add.hkx')}
    assert counts[NAME]['ACHR'] == counts[NAME]['NPC_'] == 4 * (1 + len(SETS))
    with (root.parent / (root.name + '-clips.tsv')).open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    assert len(rows) == len(assets)
    assert sorted(int(r['clip index']) for r in rows if r['clip index']) == list(range(len(direct)))
    identity = {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
                for f in root.rglob('*') if f.is_file() and f.suffix.lower() in ('.esp', '.pex')}
    assert len(identity) == 9
    report = dict(files=identity, records=counts, sources=len(assets), playable=len(direct),
                  categories=dict(Counter(r['reachability'] for r in rows)))
    (root.parent / (root.name + '-build.json')).write_text(json.dumps(report, indent=2))
    print(counts, report['categories'])


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
