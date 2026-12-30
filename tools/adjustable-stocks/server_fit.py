"""On a server copy: puts every new length on a gun that takes it, checks the game lists it on the gun, and takes side pictures."""
import json,re,subprocess,sys,time
from pathlib import Path
HERE=Path.cwd(); TOOLS=Path(__file__).resolve().parents[1]/'game-slots'; SLOTS=HERE.parent/'_slots/game'
OUT=HERE/(sys.argv[1] if len(sys.argv)>1 else 'fit'); OUT.mkdir(exist_ok=True)
def game(*a):
    return subprocess.run([sys.executable,'-B',str(TOOLS/'game.py'),'--state',str(SLOTS),*a],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=900)
def objects(text):
    dec=json.JSONDecoder(); i=0; out=[]
    while (i:=text.find('{"',i))>=0:
        try: o,n=dec.raw_decode(text[i:]); out.append(o); i+=n
        except ValueError: i+=1
    return out
def send(*cmds):
    r=game('send',claim,*cmds)
    if r.returncode: raise RuntimeError(f'send failed {r.returncode}: {r.stdout[-500:]} {r.stderr[-300:]}')
    return r.stdout
r=game('claim','--server','--as','Dynamic stock collapsing','--for','fit all new stock lengths on guns, side pictures','--list',str(HERE/'ready/changes-batch.json'),'--no-ui','--minutes','30','--wait','60')
print(r.returncode,r.stdout[-300:],r.stderr[-300:],flush=True)
if r.returncode: sys.exit(r.returncode)
claim=re.search(r'\bs[0-9a-f]{6}\b',r.stdout).group(0)
ssh=json.loads((SLOTS/'config.json').read_text())['server']
def remote(cmd): return subprocess.run([*ssh['ssh'],cmd],capture_output=True,timeout=120).stdout
result=[]
try:
    r=game('start',claim,'--visit','DebugRange'); print('start',r.returncode,flush=True)
    if r.returncode: sys.exit(1)
    pictures=None
    for gi,g in enumerate(json.load(open(HERE/'work/guns.json'))):
        gun=None; tried=[]
        ext=[m for m in g['mods'] if m['label']=='Extended'][0]
        for plugin,num,edid in g['guns']:
            o=objects(send(f'!render {plugin} {num} | {ext["mod"].replace("|"," ")} | views=side | scale=10 | as=g{gi}_Extended'))
            if o and not o[-1].get('refused') and 'picture' in o[-1]: gun=(plugin,num,edid); first=o[-1]; break
            tried.append((edid,o[-1].get('refused') if o else 'no answer'))
        entry={'stock':g['name'],'ext':ext['mod'],'gun':gun,'tried':tried,'lengths':{}}; result.append(entry)
        if not gun: print(gi,g['name'],'NO GUN',tried,flush=True); continue
        entry['lengths']['Extended']={'refused':first.get('refused'),'missing':first.get('missing_models'),'textures':first.get('missing_textures')}
        pictures=pictures or first['picture'].replace('\\','/')
        for m in g['mods']:
            if m['label']=='Extended': continue
            plugin,num=m['mod'].split('|')
            o=objects(send(f'!render {gun[0]} {gun[1]} | {plugin} {num} | views=side | scale=10 | as=g{gi}_{m["label"]}'))[-1]
            e={'refused':o.get('refused'),'missing':o.get('missing_models'),'textures':o.get('missing_textures')}
            # fit it for real: a new gun, the part on it, and what the game then lists
            ids=send(f'!id {plugin} {int(num,16):06X}',f'!id {gun[0]} {int(gun[1],16):06X}')
            part,form=re.findall(r'(?m)\b([0-9A-F]{8})\b',ids)[-2:]
            t=send('player.removeallitems','!wait 0.7',f'player.additem {form} 1','!wait 0.7',f'player.equipitem {form}','!wait 1.5',f'player.unequipitem {form}','!wait 0.7',
                   f'player.cf "ObjectReference.AttachModToInventoryItem" {form} {part}','!wait 0.7',f'player.equipitem {form}','!wait 1.5','!state')
            state=[x for x in objects(t) if 'gun' in x]
            held=state[-1]['gun'] if state else None
            e['fitted']=bool(held) and held.get('id')==form and part in held.get('parts',[])
            if not e['fitted']: e['held']=held and {k:held.get(k) for k in('id','parts')}
            entry['lengths'][m['label']]=e
        print(gi,g['name'],gun[2],{k:(v.get('fitted'),v['refused'],v['missing']) for k,v in entry['lengths'].items()},flush=True)
        (OUT/'result.json').write_text(json.dumps(result,indent=1))
    # the pictures, in one go
    folder=remote(f"find '{ssh['folder']}' -path '*ConsoleBridge/pictures' -type d").decode().split('\n')
    for d in filter(None,folder):
        for name in remote(f"ls '{d}'").decode().split():
            if re.fullmatch(r'g\d+_\w+\.png',name): (OUT/name).write_bytes(remote(f"cat '{d}/{name}'"))
finally:
    (OUT/'result.json').write_text(json.dumps(result,indent=1))
    print('stop',game('stop',claim,'--out',str(OUT/'logs')).returncode); print('release',game('release',claim).returncode,flush=True)
