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
COLORS = {name: preset[-1] for name, preset in PRESETS.items()}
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


def edits(row, data, preset, tint_override=None):
    """(path, key, component, time, original, replacement). Never write a time."""
    for tag, path in BLUR.items():
        curve = data[tag]
        for i in range(0, len(curve), 2):
            yield path, i // 2, 'Value', curve[i], curve[i+1], 0
    mode = row['mode']
    if mode in ('black', 'clear'):
        return
    gains, lift, contrast, saturation, color = PRESETS[preset]
    if tint_override is not None:
        color = tint_override
    level = int(row['strength']) - 1
    # Preserve the neutral end of each curve. The intro reaches full tint at .89.
    def active(index):
        return index > 0 if mode in ('in', 'copy-in') else index == 0

    for tag, name, mult, add in (
        ('11', 'Saturation', saturation, 0),
        ('12', 'Brightness', gains[level], lift * (1 + .25 * level)),
        ('13', 'Contrast', contrast, 0),
    ):
        for side, value in enumerate((mult, add)):
            curve = data[f'{int(tag, 16) + side * 64:02X}']
            path = f'Cinematic\\{name}\\[{side}]'
            for i in range(0, len(curve), 2):
                target = value if active(i) else 1 - side
                yield path, i // 2, 'Value', curve[i], curve[i+1], target
    tint = data['TNAM']
    for i in range(0, len(tint), 5):
        if active(i):
            for j, component in enumerate(('Red', 'Green', 'Blue', 'Alpha')):
                yield 'TNAM', i // 5, 'Value\\' + component, tint[i], tint[i+1+j], color[j]


def source(row):
    if row['origin'] == 'Fallout4.esm':
        return 'night-person' if row['editor'].startswith('NightPerson') else 'shared-scope'
    return row['origin'].lower()


def plan(preset, assignments=None):
    values = profiles()
    targets = read('targets.tsv')
    if len({(r['origin'], r['id']) for r in targets}) != 41 or len(targets) != 41:
        raise ValueError('expected 41 distinct inputs')
    assignments = assignments or {}
    if unknown := assignments.keys() - {source(row) for row in targets}:
        raise ValueError(f"unknown night vision source: {', '.join(sorted(unknown))}")
    if unknown := set(assignments.values()) - COLORS.keys():
        raise ValueError(f"unknown night vision color: {', '.join(sorted(unknown))}")
    yield 'preset', preset
    for row in targets:
        copy = COPIES.get(row['id'], '-') if row['origin'] == 'Fallout4.esm' else '-'
        yield 'record', row['origin'], row['id'], row['editor'], row['winner'], copy
        tint = COLORS.get(assignments.get(source(row)))
        for path, i, component, time, before, after in edits(row, values[row['profile']], preset, tint):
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
    parser.add_argument('--color', action='append', default=[], metavar='SOURCE=COLOR',
                        help='override the tint for one source, repeat for additional sources')
    args = parser.parse_args()
    assignments = {}
    for definition in args.color:
        key, separator, color = definition.lower().partition('=')
        if not separator or not key or not color or key in assignments:
            parser.error(f'invalid or duplicate color assignment: {definition}')
        assignments[key] = color
    try:
        lines = ['\t'.join(map(str, fields)) for fields in plan(args.preset, assignments)]
    except ValueError as error:
        parser.error(str(error))
    with (args.destination / 'night-plan.tsv').open('x', encoding='ascii') as f:
        f.write('\n'.join(lines) + '\n')
