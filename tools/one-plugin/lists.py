"""Point text lists at the combined plugin: python lists.py <ids.tsv> <file>... (rewrites the files, keeps .bak).

Handles plugin|id, plugin:id, "plugin id", id|plugin, id ranges and the (number, plugin) pairs of compiled .pex
scripts. A ModCredits "plugin|*" line becomes the range
of that plugin's own block. Anything that still names a merged plugin is printed, and the exit code is then 1.
"""
import collections, csv, importlib.util, os, re, shutil, sys

OUT = 'IronMan.esp'

def load(path):
    ids, block = {}, collections.defaultdict(list)
    with open(path, newline='') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            plugin, old, new = row['plugin'].lower(), int(row['old'], 16), int(row['new'], 16)
            ids[plugin, old] = new
            block[plugin].append((old, new))
    return ids, block

def remap(text, ids, block):
    names = '|'.join(re.escape(n) for n in sorted(block, key=len, reverse=True))
    missed = []

    def new_id(plugin, digits):
        value = int(digits, 16) & 0xFFFFFF
        if (plugin, value) in ids:
            return '%0*X' % (len(digits), ids[plugin, value])
        missed.append('%s %s is not a record of that plugin' % (plugin, digits))
        return None

    def forward(m):
        plugin = m['plugin'].lower()
        if m['first'] == '*':
            own = [new for old, new in block[plugin]]
            return '%s%s%06X-%06X' % (OUT, m['sep'], min(own) & ~0xFFF, max(own) | 0xFFF)
        offsets = {new - old for old, new in block[plugin]}
        if m['last'] and len(offsets) == 1:  # a range end need not be a record
            offset = offsets.pop()
            first = '%0*X' % (len(m['first']), int(m['first'], 16) + offset)
        else:
            first = new_id(plugin, m['first'])
        if first is None:
            return m[0]
        last = ''
        if m['last']:  # a range end need not be a record: move it as far as the start moved
            offset = int(first, 16) - int(m['first'], 16)
            last = '-%06X' % (int(m['last'], 16) + offset)
        return OUT + m['sep'] + (m['x'] or '') + first + last

    def backward(m):
        value = new_id(m['plugin'].lower(), m['first'])
        return m[0] if value is None else (m['x'] or '') + value + m['sep'] + OUT

    text = re.sub(r'(?i)(?<!\w)(?P<plugin>%s)(?P<sep>[|:]| +)(?P<x>0x)?(?P<first>\*|[0-9a-f]{1,8}(?![\w.]))(?:-(?P<last>[0-9a-f]{1,8}))?' % names,
                  forward, text)
    # id|plugin only: in "plugin|id|plugin|id" the middle pair is not one
    text = re.sub(r'(?i)(?<![\w.])(?<!\.es[pml][|:])(?<!\.es[pml][|:]0x)(?P<x>0x)?(?P<first>[0-9a-f]{3,8})(?P<sep>[|:])(?P<plugin>%s)(?![|:](?:0x)?[0-9a-f*]+\b)' % names, backward, text)
    # Areas.txt: "scenery <number> <plugin>"
    text = re.sub(r'(?im)^(?P<head>[ \t]*scenery[ \t]+)(?P<x>0x)?(?P<first>[0-9a-f]{1,8})(?P<sep>[ \t]+)(?P<plugin>%s)' % names,
                  lambda m: m[0] if new_id(m['plugin'].lower(), m['first']) is None else
                  m['head'] + (m['x'] or '') + new_id(m['plugin'].lower(), m['first']) + m['sep'] + OUT, text)
    left = sorted(set(m[0] for m in re.finditer(r'(?i)(?<!\w)(?:%s)' % names, text)))
    return text, missed + ['still names ' + name for name in left]

def pex(raw, ids, block):
    """A compiled script's plugin and number pairs, moved with the gun merge's reader."""
    gun = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gun-merge')
    sys.path.insert(0, gun)
    spec = importlib.util.spec_from_file_location('gun_lists', os.path.join(gun, 'lists.py'))
    gm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gm)
    gm.NAME = OUT
    rows = {k: {'old': '%06X' % k[1], 'new': '%06X' % new} for k, new in ids.items()}
    out, done, lost = gm.pex(raw, rows, set(block))
    return out, ['%s %s was left behind' % x for x in lost]

def main(argv):
    ids, block = load(argv[0])
    bad = 0
    for path in argv[1:]:
        with open(path, 'rb') as f:
            raw = f.read()
        if path.lower().endswith('.pex'):
            out, problems = pex(raw, ids, block)
            problems += ['still names ' + n for n in block if n.encode() in out.lower()]
        else:
            text, problems = remap(raw.decode('latin-1'), ids, block)
            out = text.encode('latin-1')
        if out != raw:
            shutil.copy2(path, path + '.bak')
            with open(path, 'wb') as f:
                f.write(out)
        print(path, 'changed' if out != raw else 'unchanged')
        for problem in problems:
            print('  ' + problem)
        bad |= bool(problems)
    return bad

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
