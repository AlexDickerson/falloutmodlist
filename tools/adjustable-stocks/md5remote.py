import hashlib,json,shlex,subprocess
from pathlib import Path
HERE=Path.cwd()
ssh=json.loads((HERE.parent/'_slots/game/config.json').read_text())['server']
names=['IronManSharedFurniture.esp','IronManSharedAK.esp','IronManSharedPistols.esp','IronManSharedOthers.esp','IronManSharedParts.esp','IronManNewGuns.esp','IronManAttachmentNames.esp','Zenit.esp','MK18.esp']
cmd=f"cd {shlex.quote(ssh['folder'])}/base && for n in {' '.join(names)}; do f=$(find -L . -maxdepth 2 -name $n | head -1); [ -n \"$f\" ] && md5sum \"$f\"; done"
out=subprocess.run([*ssh['ssh'],cmd],capture_output=True,text=True,timeout=300).stdout
for l in out.split('\n'):
    if l:
        h,p=l.split(maxsplit=1); n=Path(p).name; mine=HERE.parent/'_live-plugins'/n
        print(n,'same' if mine.exists() and hashlib.md5(mine.read_bytes()).hexdigest()==h else 'DIFFERENT')
