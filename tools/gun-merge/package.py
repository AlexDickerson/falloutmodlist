"""Everything the list needs in place of the gun mods' plugins.

    python package.py <plugin snapshot> <profile> <survey.json> <ids.json> <build folder> <out> <archives.txt> <guns.txt>

Writes the merged and changed plugins, empty plugins that only load the archives of the same name, and the plugin lists. <out> must not exist yet.
"""
import sys, os, json, struct, shutil, collections
from db import DB
from build import Build, NAME, gun_list
from esp import fields, pack_fields

def main():
    snap, prof, survey, idfile, built, out, archives, *guns = sys.argv[1:]; guns = gun_list(guns)
    d = DB(snap, prof, survey); b = Build(d, [g.lower() for g in guns], json.load(open(idfile))); rep = json.load(open(f'{built}/report.json'))
    b.merged(); os.makedirs(out)
    for f in os.listdir(built):
        if f.lower().endswith('.esp'): shutil.copyfile(f'{built}/{f}', f'{out}/{f}')
    stubs = [l.strip().lower() for l in open(archives, encoding='utf-8') if l.strip()]
    for s in stubs: open(f'{out}/{d.p[s.lower()].name}', 'wb').write(b.header(['Fallout4.esm'], 0, 0x800, 0x200))
    off = {g.lower() for g in guns} - {s.lower() for s in stubs} | set(rep['empty']) - {x.lower() for x in stubs}
    for name in ('plugins.txt', 'loadorder.txt'):
        t = open(f'{prof}/{name}', encoding='utf-8-sig').read().splitlines(); star = name == 'plugins.txt'
        key = lambda l: l.lstrip('*').strip().lower()
        up = [l for l in t if key(l) in rep['move_up']]; t = [l for l in t if key(l) not in rep['move_up'] and key(l) not in off]
        at = [key(l) for l in t].index(rep['before']); pre = '*' if star else ''
        t[at:at] = up + [pre + NAME]
        open(f'{out}/_{name}', 'w', encoding='utf-8', newline='\r\n').write('\n'.join(t) + '\n')
    print('off', len(off), sorted(off), '| archive loaders', len(stubs), stubs)
if __name__ == '__main__': main()
