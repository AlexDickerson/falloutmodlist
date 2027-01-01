"""Private direct-play IDLE banks and provenance report. Input is an assembled range."""
import csv
import sys
from collections import defaultdict
from pathlib import Path

from room import ROOT, SETS, OWN, NAME, esp, fields, group, record, struct

BANK = 1800
PAGE = 32


def bank(paths, start=0):
    records = []
    for i, path in enumerate(paths):
        data = fields(EDID=f'IMDirect{start+i}', DNAM=r'Actors\Character\Behaviors\RaiderRootBehavior.hkx',
                      ENAM='dyn_Activation', ANAM=bytes(8), DATA=bytes(6), GNAM=path)
        records.append(record(b'IDLE', OWN + 0x800 + i, data))
    header = fields(HEDR=struct.pack('<fII', 1, len(records)+1, 0x800+len(records)),
                    MAST='Fallout4.esm', DATA=bytes(8))
    return record(b'TES4', 0, header, 0x200) + group(b'IDLE', 0, b''.join(records))


def normalize(path):
    parts = list(path.parts[1:])
    if 'player' in parts:
        parts.remove('player')
    if parts[:2] == ['mt', 'neutral']:
        parts.pop(1)
    return '/'.join(parts)


def routes(out):
    result = set()
    for filename in (NAME, 'IronManAnimWeapons.esp'):
        if not (out / filename).exists():
            continue
        p = esp.Plugin(out / filename, filename)
        for r in p.records(['RACE']):
            for k, v in esp.subs(p.data(*r[2:])):
                if k == 'SAPT':
                    result.add(v[:-1].decode('latin1').lower())
    return result


def catalog(out, probe=False, existing=False):
    dest = out.parent / 'probe' if probe else out
    if probe:
        dest.mkdir(exist_ok=True)
    root = out / 'Meshes' / ROOT / 'IMSets'
    available = routes(out)
    paths, groups = [], defaultdict(dict)
    table = []
    for file in sorted(root.rglob('*.hkx')):
        rel = file.relative_to(root)
        path = str(file.relative_to(out / 'Meshes'))
        if probe and str(rel).lower() != r'adsh\player\wpnfiresingleready.hkx':
            continue
        player = 'player' in rel.parts
        folder = str(file.parent.relative_to(out / 'Meshes')).lower()
        status = 'natural trigger unknown'
        if folder not in available:
            status = 'no generated folder route'
        elif player:
            status = 'player source only, NPC use requires redirection'
        if file.stem.lower().endswith('add'):
            table.append(('', rel, 'additive, list only', ''))
            continue
        key = normalize(rel)
        origin = rel.parts[0], player
        assert origin not in groups[key]
        groups[key][origin] = len(paths)
        table.append((key, rel, status, len(paths)))
        paths.append(path)
    assert 0 < len(paths) <= 2 * BANK
    for i in range(0, len(paths), BANK):
        filename = f'IronManClips{i//BANK}.esp'
        chunk = paths[i:i+BANK]
        if not existing:
            (dest / filename).write_bytes(bank(chunk, i))
        p = esp.Plugin(dest / filename, filename)
        assert [dict(esp.subs(p.data(*r[2:])))['GNAM'][:-1].decode('latin1')
                for r in p.records(['IDLE'])] == chunk
    keys = sorted(groups)
    labels, choices = [], []
    for k in keys:
        row = groups[k]
        label = k[:-4]
        if all(is_player for _, is_player in row):
            label += ' (player path not used by enemies on their own)'
        labels.append(label)
        values = []
        for tag, pack in SETS:
            use_player = tag.endswith('Player') or tag.startswith('ADS')
            values.append(row.get((pack, use_player), row.get((pack, False), -1)))
        assert any(value >= 0 for value in values)
        choices.append(values)
    with (out.parent / (dest.name + '-clips.tsv')).open('w', newline='') as f:
        writer = csv.writer(f, delimiter='\t')
        writer.writerow(['group (0-based)', 'source', 'reachability', 'clip index'])
        for key, rel, status, index in table:
            writer.writerow([keys.index(key) if key else '', rel, status, index])
    print(len(paths), 'direct clips,', len(table)-len(paths), 'additive,', len(keys), 'groups')
    return labels, choices


if __name__ == '__main__':
    catalog(Path(sys.argv[1]), probe='--probe' in sys.argv, existing='--existing' in sys.argv)


def lookup(labels, choices):
    """Emit only private data for the SDK. Split functions to bound jump lengths."""
    source = ['Scriptname IMAnimIndex Hidden', 'int Function Count() Global',
              f'    return {len(labels)}', 'EndFunction']
    for kind, method, fallback in [('string', 'Caption', '""'), ('int[]', 'Clips', 'None')]:
        source.append(f'{kind} Function {method}(int n) Global')
        for start in range(0, len(labels), PAGE):
            source.extend([f'    if n < {start+PAGE}', f'        return {method}{start}(n)', '    endif'])
        source.extend(['    return ' + fallback, 'EndFunction'])
        for start in range(0, len(labels), PAGE):
            source.append(f'{kind} Function {method}{start}(int n) Global')
            if kind == 'int[]':
                source.append(f'    int[] result = new int[{len(SETS)}]')
            for i in range(start, min(len(labels), start+PAGE)):
                source.append(f'    if n == {i}')
                if kind == 'string':
                    source.append(f'        return "{labels[i]}"')
                else:
                    for j, value in enumerate(choices[i]):
                        if value >= 0:
                            source.append(f'        result[{j}] = {value+1}')
                    source.append('        return result')
                source.append('    endif')
            source.extend(['    return ' + fallback, 'EndFunction'])
    return '\n'.join(source) + '\n'
