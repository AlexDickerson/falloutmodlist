from collections import Counter

import pytest

from prepare import BLUR, COPIES, PRESETS, plan, profiles, read


def laser(name):
    name = name.lower()
    return not any(x in name for x in ('off', 'thermal')) and any(
        x in name for x in ('nightvision', 'nvg', '_nv', 'scopetargetingir'))


def test_inventory():
    targets = read('targets.tsv')
    inputs = {(r['origin'], r['id']) for r in targets}
    assert len(inputs) == len(targets) == 41
    assert all(r['winner'] == r['origin'] for r in targets)
    assert not any('thermal' in r['editor'].lower() or r['origin'] == 'SR2.esp' for r in targets)
    assert {i for p, i in inputs if p == 'CombinedArmsNV.esp'} == {'0035F4', '0475A8'}
    src = read('sources.tsv')
    assert inputs - {(r['origin'], r['id']) for r in src} == {
        ('WestTekTacticalOptics.esp', '00080F'), ('WestTekTacticalOptics.esp', '000810'),
        ('McMillanCS5.esp', '000846')}
    assert sum(r['id'] == '094636' and r['field'] == 'GNAM' for r in src) == 36
    assert {r['id'] for r in src if 'RiotThermal' in r['source']} == set(COPIES)
    assert len(profiles()) == 26
    assert all(len(p) == 58 for p in profiles().values())


@pytest.mark.parametrize('preset', PRESETS)
def test_compiled_operations(preset):
    rows = iter(read('targets.tsv'))
    values = profiles()
    copies, gains, zeros = {}, {}, Counter()
    curves = {f'Cinematic\\{name}\\[{side}]': f'{17 + j + side*64:02X}'
              for j, name in enumerate(('Saturation', 'Brightness', 'Contrast')) for side in range(2)}
    curves.update({f'HDR\\{name}\\[{side}]': f'{j + side*64:02X}'
                   for j, name in enumerate(('Bloom Threshold', 'Bloom Scale',
                                             'Target Lum Min', 'Target Lum Max'), 2)
                   for side in range(2)})
    ops = list(plan(preset))
    assert ops[0] == ('preset', preset) and ops[-1] == ('end', 41)
    for op, *args in ops[1:-1]:
        if op == 'record':
            row = next(rows)
            plugin, fid, editor, winner, dest = args
            assert args[:4] == [row[x] for x in ('origin', 'id', 'editor', 'winner')]
            if dest != '-':
                assert plugin == 'Fallout4.esm' and laser(editor) == laser(dest) is False
                copies[fid] = dest
            data = values[row['profile']]
            key = (plugin, fid)
        elif op == 'zero':
            path, count = args
            tag = next(t for t in BLUR if BLUR[t] == path)
            assert count == len(data[tag]) // 2 > 0
            zeros[key, path] += 1
        else:
            assert op == 'set' and row['mode'] not in ('black', 'clear')
            path, index, component, time, before, after = args
            if path == 'TNAM':
                tag, width = path, 5
                j = ('Red', 'Green', 'Blue', 'Alpha').index(component.split('\\')[1]) + 1
                assert 0 <= after <= 1000000
                assert data[tag][index * width + 4] > 0
            else:
                tag, width, j = curves[path], 2, 1
                assert component == 'Value'
                if index == 0 and tag == '12' and plugin == 'WestTekTacticalOptics.esp':
                    gains[fid] = after
                if (index == 0) == (row['mode'] in ('in', 'copy-in')):
                    assert after == (1000000 if int(tag, 16) < 64 else 0)
            assert time == round(data[tag][index * width] * 1e6)
            assert before == round(data[tag][index * width + j] * 1e6)
    assert copies == COPIES
    assert len(zeros) == 41 * 6 and set(zeros.values()) == {1}
    assert gains['00080E'] < gains['000840'] < gains['000841']


def test_comparison():
    assert len({tuple(plan(p)) for p in PRESETS}) == len(PRESETS)
    assert PRESETS['dim'][0][0] < PRESETS['soft'][0][0] < PRESETS['contrast'][0][0]
    assert PRESETS['contrast'][2] > PRESETS['soft'][2] + .2

@pytest.mark.parametrize('preset', PRESETS)
def test_runner_input(tmp_path, preset):
    import subprocess
    import sys
    from prepare import ROOT

    command = [sys.executable, str(ROOT / 'prepare.py'), preset, str(tmp_path)]
    subprocess.run(command, check=True)
    file = tmp_path / 'night-plan.tsv'
    lines = file.read_text(encoding='ascii').splitlines()
    assert lines == ['\t'.join(map(str, op)) for op in plan(preset)]
    assert sum(line.startswith(('set\tCinematic', 'set\tTNAM')) for line in lines) == 642
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert file.read_text(encoding='ascii').splitlines() == lines


@pytest.mark.parametrize('preset,adds,channels', [
    ('teal-mix', (3.5, 7, 11), (2, 3, 4, 5)),
    ('teal-half', (3.5, 7, 11), ()),
    ('teal-threshold', None, (2,)),
    ('teal-scale', None, (3,)),
    ('teal-target', None, (4, 5)),
    ('teal-full', (7, 14, 22), ()),
])
def test_trial_delta(preset, adds, channels):
    # Reconstruct the allowed differences from teal independently of edits().
    expected = {2: ('Bloom Threshold', .7, 0), 3: ('Bloom Scale', 1.5, 5),
                4: ('Target Lum Min', 1.5, 0), 5: ('Target Lum Max', 1.75, 0)}
    base = iter(plan('mw-teal'))
    next(base)
    rows = iter(read('targets.tsv'))
    values = profiles()
    for op in list(plan(preset))[1:]:
        if op[0] == 'record':
            row = next(rows)
            data = values[row['profile']]
            intro = row['mode'] in ('in', 'copy-in')
            pending = {}
            if row['mode'] not in ('black', 'clear'):
                for channel in channels:
                    name, *pair = expected[channel]
                    for side, value in enumerate(pair):
                        curve = data[f'{channel + 64 * side:02X}']
                        for index in range(len(curve) // 2):
                            if (index > 0) == intro:
                                pending[f'HDR\\{name}\\[{side}]', index] = round(value * 1e6)
        if op[0] == 'set':
            _, path, index, _, *numbers = op
            assert all(-2**31 <= n < 2**31 for n in numbers)
            if path.startswith('HDR\\'):
                assert 0 <= op[-1] == pending.pop((path, index)) <= 5_000_000
                continue
            assert not pending
            if adds and path == r'Cinematic\Brightness\[1]' and (index > 0) == intro:
                original = next(base)
                assert op[:-1] == original[:-1]
                assert 0 < op[-1] == adds[int(row['strength']) - 1] * 1e6 <= 22_000_000
                continue
        assert op == next(base)
    assert next(base, None) is None
