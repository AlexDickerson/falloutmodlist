"""Move this repository's own lists, checks and scripts to the merged plugin's numbers.

    python repo.py <merge folder> [--write]

<merge folder> holds build.py's ids.tsv and report.json. Without --write it only says what would change.
"""
import re, sys, shutil, tempfile, collections
from pathlib import Path
import lists
ROOT = Path(__file__).resolve().parents[2]
SHIPPED = 'f4se/plugins/**/data/**/F4SE/Plugins/*', 'f4se/plugins/**/data/**/codexdata.js'
OTHER = ('enemy-loadouts/loadouts.json', 'f4se/plugins/gunplay/*/src/main.cpp', 'tools/anim-room/IMAnimSubject.psc', 'tools/anim-room/modded.py',
    'tools/attachment-names/guns.tsv', 'tools/codex/items.*', 'tools/game-checks/*.py', 'tools/game-checks/extra/*', 'tools/legendary/*.txt',
    'tools/power-armor-guns/*.py', 'tools/shared-attachments/*-pictures.json', 'tools/shared-attachments/pictures.json', 'tools/sight-positions/moves.tsv',
    'tools/slide-lock/*.json', 'tools/true-through-scope/*.json')

def name(old): return lists.NAME.lower() if old == old.lower() else lists.NAME

def pairs(text, ids, guns):
    """Every plugin name next to a number, in any order and quoting. Returns the text, a count and the names it left."""
    plug = lists.mention(guns | lists.moved(ids)).pattern; num = r'(0x)?([0-9A-Fa-f]{1,8})(?![0-9A-Za-z_])'; n = [0]; left = []
    def new(p, x, hexed):
        r = ids.get((p.lower(), int(x, 16) & 0xffffff))
        if not r:
            if p.lower() in guns: left.append(f'{p} {x}')
            return None
        n[0] += 1; v = r['new']; v = v.lower() if x != x.upper() or (hexed and x == x.lower()) else v
        return name(p), v if hexed else v.rjust(len(x), '0')
    def ahead(m):
        r = new(m[1], m[4], m[3]); return r[0] + m[2] + (m[3] or '') + r[1] if r else m[0]
    def behind(m):
        r = new(m[4], m[2], m[1]); return (m[1] or '') + r[1] + m[3] + r[0] if r else m[0]
    # A name that a number follows: |F99  :F99  ", "F99"  ', 0xF99  ", "id": "F99"  <tab>F99
    text = re.sub(plug + r'''([|:\t ]|["'],\s*["']?|["'],\s*"(?:id|form)":\s*["'])''' + num, ahead, text, flags=re.I)
    text = re.sub(r'(?<![0-9A-Za-z_])(0x)?([0-9A-Fa-f]{1,8})(["\']?,\s*["\'])' + plug, behind, text, flags=re.I)
    return text, n[0], left

def shipped(merge, write):
    """The lists that go into the game, by the same rules as the installed copies."""
    with tempfile.TemporaryDirectory() as t:
        names = {}
        for g in SHIPPED:
            for f in ROOT.glob(g):
                if f.suffix in lists.TEXT: names[f.name] = f; (Path(t) / 'in').mkdir(exist_ok=True); shutil.copy(f, Path(t) / 'in' / f.name)
        lists.remap(Path(t) / 'in', merge, Path(t) / 'out')
        for n, f in names.items():
            if write and (Path(t) / 'out' / n).read_bytes() != f.read_bytes(): shutil.copyfile(Path(t) / 'out' / n, f)

def main(merge, write):
    shipped(merge, write); ids, guns, rows = lists.load(merge); any_ = lists.mention(guns); both = lists.mention(guns | lists.moved(ids))
    for f in sorted({f for g in OTHER for f in ROOT.glob(g) if f.is_file()}):
        try: old = f.read_bytes().decode('utf-8')
        except UnicodeDecodeError: continue
        if not both.search(old): continue
        new, n, left = pairs(old, ids, guns); rest = collections.Counter(m.lower() for m in any_.findall(new))
        print(f.relative_to(ROOT), n, 'moved |', len(left), 'not in the merge', left[:6], '| names left', sum(rest.values()), list(rest)[:4])
        if write and new != old: f.write_bytes(new.encode('utf-8'))

if __name__ == '__main__': main(sys.argv[1], '--write' in sys.argv)
