"""python -B xcheck.py before|after <work folder> : xEdit's own error check of the plugins, before or after the merge.

Needs a claimed heavy slot. Works in Gun Merge\\xedit with copies; never touches the live folder."""
import os, sys, shutil, subprocess
from pathlib import Path
side, work = sys.argv[1], Path(sys.argv[2]).resolve()
here = Path(__file__).resolve().parent; stream = here.parent; x = here / 'xedit'; data = x / 'Data'; scr = x / 'Edit Scripts'; old = stream / 'Own Ammo/trial/xedit'; live = Path(os.environ.get('SNAP', stream / '_live-plugins'))
for d in (data, x / 'Temp', x / 'Backup'): d.mkdir(parents=True, exist_ok=True)
if not (x / 'xFOEdit.exe').exists(): shutil.copy2(old / 'xFOEdit.exe', x)
for f in data.glob('*.es[lp]'): f.unlink()
for f in live.glob('*.es[plm]'): shutil.copyfile(f, data / f.name)
for f in old.joinpath('Data').iterdir():                      # the game's own files
    if f.name.lower().startswith(('fallout4.', 'dlc')) and not (data / f.name).exists(): shutil.copyfile(f, data / f.name)
if not (data / 'Strings').exists(): shutil.copytree(old / 'Data/Strings', data / 'Strings')
pack = {f.name.lower(): f for f in (work / 'pack').glob('*.es[lp]')}
names = [l[1:].strip() for l in open(live / 'plugins.txt' if side == 'before' else work / 'pack/_plugins.txt', encoding='utf-8-sig') if l[0] == '*']
if side == 'after':
    for f in pack.values(): shutil.copyfile(f, data / f.name)
    want = set(pack)
else:
    import json; rep = json.load(open(work / 'merge/report.json')); want = set(pack) | {g.lower() for g in rep['guns'] + rep['empty']}
(scr / 'targets.txt').write_text('\n'.join(n for n in names if n.lower() in want) + '\n')
(x / 'plugins.txt').write_text(''.join('*' + n + '\n' for n in names), encoding='utf-8')
for f in ('report.txt', 'errors.txt'): (scr / f).unlink(missing_ok=True)
r = subprocess.run(['pwsh', '-NoProfile', '-File', str(stream / '_tools/Run-xEdit.ps1'), '-XEdit', str(x / 'xFOEdit.exe'), '-Script', str(scr / 'CheckErrors.pas'), '-Data', str(data), '-Plugins', str(x / 'plugins.txt'),
    '-Temp', str(x / 'Temp'), '-Backup', str(x / 'Backup'), '-Report', str(scr / 'report.txt'), '-Log', str(x / f'{side}.log'), '-NoBuildRefs', '-TimeoutSec', '2400'])
for f in ('report', 'errors'):
    if (scr / f'{f}.txt').exists(): shutil.copyfile(scr / f'{f}.txt', work / f'xedit-{side}-{f}.txt')
print((work / f'xedit-{side}-report.txt').read_text()); sys.exit(r.returncode)
