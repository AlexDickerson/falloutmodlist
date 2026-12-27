"""Every receiver a gun can carry gives exactly the modes of guns-modes.tsv; none is built or comes as a loose item."""
import sys,io,contextlib,csv
with contextlib.redirect_stdout(io.StringIO()):
    g={'__name__':'f'};exec(open('final.py').read(),g);retire=g['build_all']()
W,O,FIT,GUNS,pid,key,cat=[g[x] for x in('W','O','FIT','GUNS','pid','key','cat')]
exec(open('chk7.py').read().split("new,nm_")[0].split('"""',2)[2])
new,_=load_out('IronManAttachments.esp')
table={(r[0],int(r[1],16)):set(r[4].split('/')) for r in csv.reader(open('guns-modes.tsv'),delimiter='\t') if len(r)==5 and r[0]!='plugin'}
def effective(w,k):
    if k in new: dd,ms=new[k]
    else: v=db['OMOD'][k][-1];dd,ms=v[2],info[v[0]][2]+[v[0]]
    auto=bool(W[w]['flags']&0x8000);burst=sel=False
    for q in parse(dd)['pr']:
        p_=pid(q);x=struct.unpack_from('<I',q,12)[0]
        if p_==25: auto=bool(x) 
        if p_==31 and q[0]==4:
            i=x>>24;f=((ms[i] if i<len(ms) else ms[-1]).lower(),x&0xffffff)
            if f==('selectfire.esp',0x802): sel=True
            if f==('selectfire.esp',0x803): burst=True
    s=set()
    if not auto: return {'semi'}
    if burst: s|={'semi','burst'}
    if sel: s|={'semi','auto'}
    return s or {'auto'}
bad={};n=0
for w,s in table.items():
    if w not in GUNS or 'TestGun' in W[w]['ed']: continue
    for o in W[w]['ob']:
        for i in o['inc']:
            if i in g['SINGLE']:
                n+=1;e=effective(w,i)
                if e!=s: bad[(W[w]['ed'],O[i]['ed'])]=(sorted(s),sorted(e))
print('receiver uses in builds',n,'wrong',len(bad))
for k,v in list(bad.items())[:40]: print(' ',*k,'wants',v[0],'gets',v[1])
rec=('fallout4.esm',0x24004)
no=[W[w]['ed'] for w in table if w in GUNS and not any(i in g['SINGLE'] for o in W[w]['ob'] for i in o['inc'])]
print('guns whose builds carry none of these parts',len(no),no[:30])
diff={w for w,s in table.items() if w in GUNS and s!={'semi'} and w in [x for x in table]}
print('loose items left on receivers',sum(1 for k in g['SINGLE'] if k in new and canon(*new[k]).get('LNAM')))
miss=[]
for w,s in table.items():
    if w not in GUNS or 'TestGun' in W[w]['ed'] or any(i in g['SINGLE'] for o in W[w]['ob'] for i in o['inc']): continue
    base={'auto'} if W[w]['flags']&0x8000 else {'semi'}
    if base!=s:
        other=[O[i]['ed'] for o in W[w]['ob'] for i in o['inc'] if i in O and cat(i)=='receiver']
        miss.append((W[w]['ed'],sorted(s),'base',sorted(base),other[:2],len(W[w]['ob'])))
print('no receiver in the build and base differs',len(miss));[print(' ',*m) for m in miss]
