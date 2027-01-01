"""Compile one reviewed preset to an xEdit work list. No game files needed."""
import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Brightness multipliers by strength, lift, contrast, saturation, tint RGBA.
PRESETS = {
    'soft': ((1.50, 1.95, 2.45), 1.25, 1.04, .62, (.36, .90, .46, .48)),
    'contrast': ((1.68, 2.20, 2.85), .55, 1.29, .30, (.17, .99, .32, .72)),
    'dim': ((1.12, 1.36, 1.65), .18, 1.10, .43, (.24, .75, .51, .58)),
    # Tinted after a Modern Warfare reference. Blue also has its darker shadows.
    'mw-blue': ((1.45, 1.90, 2.45), .20, 1.35, .05, (.02, .65, 1.00, .90)),
    'mw-teal': ((1.68, 2.20, 2.85), .55, 1.29, .05, (.05, 1.00, .85, .90)),
}
# Active HDR multiplier/add pairs. Leave all unselected curves as found.
THRESHOLD = {'02': ('Bloom Threshold', .70, 0)}
SCALE = {'03': ('Bloom Scale', 1.5, 5)}
TARGET = {'04': ('Target Lum Min', 1.5, 0), '05': ('Target Lum Max', 1.75, 0)}
HALF = (3.5, 7, 11)
# Brightness adds by strength (None keeps teal), HDR overrides.
TRIALS = {
    'teal-mix': (HALF, THRESHOLD | SCALE | TARGET),
    'teal-half': (HALF, {}),
    'teal-threshold': (None, THRESHOLD),
    'teal-scale': (None, SCALE),
    'teal-target': (None, TARGET),
    'teal-full': ((7, 14, 22), {}),
}
PRESETS.update(dict.fromkeys(TRIALS, PRESETS['mw-teal']))
BLUR = {'BNAM': 'BNAM', 'RNAM': r'Radial Blur\RNAM',
        'WNAM': r'Depth of Field\WNAM', 'NAM5': r'Depth of Field\NAM5',
        'NAM6': r'Depth of Field\NAM6', 'NAM4': 'NAM4'}
COPIES = {'1E5DC3': 'IronManNightPersonFadeOn', '1E5DC2': 'IronManNightPersonFadeOff'}


def read(name):
    with (ROOT / name).open(encoding='ascii') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def profiles():
    result = {}
    for row in read('values.tsv'):
        result.setdefault(row['profile'], {})[row['channel']] = list(map(float, row['values'].split()))
    return result


def edits(row, data, preset):
    """(path, key, component, time, original, replacement). Never write a time."""
    for tag, path in BLUR.items():
        curve = data[tag]
        for i in range(0, len(curve), 2):
            yield path, i // 2, 'Value', curve[i], curve[i+1], 0
    mode = row['mode']
    if mode in ('black', 'clear'):
        return
    gains, lift, contrast, saturation, color = PRESETS[preset]
    level = int(row['strength']) - 1
    adds, hdr = TRIALS.get(preset, (None, {}))
    brightness = adds[level] if adds else lift * (1 + .25 * level)
    # Preserve the neutral end of each curve. The intro reaches full tint at .89.
    def active(index):
        return index > 0 if mode in ('in', 'copy-in') else index == 0

    cinematic = {
        '11': ('Saturation', saturation, 0),
        '12': ('Brightness', gains[level], brightness),
        '13': ('Contrast', contrast, 0),
    }
    for tag, (name, mult, add) in (hdr | cinematic).items():
        group = 'HDR' if tag in hdr else 'Cinematic'
        for side, value in enumerate((mult, add)):
            curve = data[f'{int(tag, 16) + side * 64:02X}']
            path = f'{group}\\{name}\\[{side}]'
            for i in range(0, len(curve), 2):
                if tag in hdr and not active(i):
                    continue
                target = value if active(i) else 1 - side
                yield path, i // 2, 'Value', curve[i], curve[i+1], target
    tint = data['TNAM']
    for i in range(0, len(tint), 5):
        if active(i):
            for j, component in enumerate(('Red', 'Green', 'Blue', 'Alpha')):
                yield 'TNAM', i // 5, 'Value\\' + component, tint[i], tint[i+1+j], color[j]


def plan(preset):
    values = profiles()
    targets = read('targets.tsv')
    if len({(r['origin'], r['id']) for r in targets}) != 41 or len(targets) != 41:
        raise ValueError('expected 41 distinct inputs')
    yield 'preset', preset
    for row in targets:
        copy = COPIES.get(row['id'], '-') if row['origin'] == 'Fallout4.esm' else '-'
        yield 'record', row['origin'], row['id'], row['editor'], row['winner'], copy
        for path, i, component, time, before, after in edits(row, values[row['profile']], preset):
            if path in BLUR.values():
                if i == 0:
                    tag = next(t for t in BLUR if BLUR[t] == path)
                    yield "zero", path, len(values[row["profile"]][tag]) // 2
                continue
            # Integer millionths avoid locale-specific decimal separators in Pascal.
            yield 'set', path, i, component, *(round(x * 1_000_000) for x in (time, before, after))
    yield 'end', len(targets)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preset', choices=PRESETS)
    parser.add_argument('destination', type=Path, help='fresh xEdit Edit Scripts directory')
    args = parser.parse_args()
    lines = ['\t'.join(map(str, fields)) for fields in plan(args.preset)]
    with (args.destination / 'night-plan.tsv').open('x', encoding='ascii') as f:
        f.write('\n'.join(lines) + '\n')
