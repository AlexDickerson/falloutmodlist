"""The server copy of the installed list against the plugins the build read: fetches those that differ or are new."""
import hashlib,json,shlex,subprocess,sys
from pathlib import Path
HERE=Path.cwd(); MINE=HERE.parent/'_live-plugins'
ssh=json.loads((HERE.parent/'_slots/game/config.json').read_text())['server']
run=lambda c: subprocess.run([*ssh['ssh'],c],capture_output=True,timeout=600).stdout
base=shlex.quote(ssh['folder'])+'/base'
theirs={}
for l in run(f"cd {base} && find -L . -maxdepth 2 \\( -iname '*.esp' -o -iname '*.esm' -o -iname '*.esl' \\) -exec md5sum {{}} +").decode().split('\n'):
    if l:
        h,p=l.split(maxsplit=1); theirs[Path(p).name.lower()]=(h,p)
mine={f.name.lower():hashlib.md5(f.read_bytes()).hexdigest() for f in MINE.iterdir() if f.suffix.lower() in('.esp','.esm','.esl')}
differ=sorted(n for n in theirs if n in mine and theirs[n][0]!=mine[n]); new=sorted(n for n in theirs if n not in mine and not n.startswith(('fallout4','dlc','cc')))
gone=sorted(n for n in mine if n not in theirs)
print('server plugins',len(theirs),'differ',differ,'\nnew',new,'\nnot on the server',gone)
out=HERE/'work/server-plugins'; out.mkdir(exist_ok=True)
for n in differ+new:
    (out/Path(theirs[n][1]).name).write_bytes(run(f"cat {base}/{shlex.quote(theirs[n][1])}"))
