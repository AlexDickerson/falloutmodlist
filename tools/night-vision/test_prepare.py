from collections import Counter

import pytest

from prepare import BLUR, COPIES, PRESETS, plan, profiles, read


def test_mixed_colors_only_change_the_selected_tints():
    base = list(plan('mw-teal'))
    mixed = list(plan('mw-teal', {'westtektacticaloptics.esp': 'mw-blue', 'bpdriot.esp': 'contrast'}))
    colors = {}
    origin = None
    for original, assigned in zip(base, mixed, strict=True):
        if assigned[0] == 'record':
            origin = assigned[1]
        if original != assigned:
            assert assigned[:2] == ('set', 'TNAM')
            assert original[:-1] == assigned[:-1]
            if assigned[3].endswith('Red'):
                colors.setdefault(origin, set()).add(assigned[-1])
    assert colors == {'WestTekTacticalOptics.esp': {20_000}, 'BPDRiot.esp': {170_000}}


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
    assert sum(line.startswith('set\t') for line in lines) == 642
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert file.read_text(encoding='ascii').splitlines() == lines
