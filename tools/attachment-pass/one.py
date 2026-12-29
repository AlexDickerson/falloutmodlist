"""Every receiver a gun can carry gives exactly the modes of guns-modes.tsv; none is built or comes as a loose item."""
import sys,io,contextlib,csv,struct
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
# builds that were given a receiver, or whose variant part sets the modes
given={**g['GIVEN']}
for w,s in table.items():
    for o in W.get(w,{}).get('ob',[]):
        for i in o['inc']:
            if i in g['PMODE'] and i not in g['SINGLE']: given[w]=i
for w,k in given.items():
    e=effective(w,k)
    print('  given',W[w]['ed'],O[k]['ed'],'wants',sorted(table.get(w,set(g['want'](w)))),'gets',sorted(e))
    if w in g['GIVEN']:
        fl,ms,rs=rd('IronManAttachments.esp');old=db['WEAP'][w][-1]
        dd=next(d for t,fid,f,raw,d in rs if t=='WEAP' and ((ms+['SELF'])[fid>>24],fid&0xffffff)==w)
        def norm_(dd,ms):
            out=[];r=lambda v:((ms[v>>24] if v>>24<len(ms) else ms[-1]).lower(),v&0xffffff) if v else 0
            for t,x in subs(dd):
                if t in(b'PTRN',b'ETYP',b'BIDS',b'BAMT',b'YNAM',b'ZNAM',b'INRD',b'INAM',b'LNAM',b'WAMD',b'WZMD',b'KWDA',b'APPR'): x=[r(v) for v in struct.unpack('<%dI'%(len(x)//4),x)]
                elif t==b'OBTS':
                    at=16+4*x[15]+2;inc=struct.unpack_from('<I',x)[0]
                    x=(x[4:16],[r(struct.unpack_from('<I',x,16+4*i)[0]) for i in range(x[15])],[(r(struct.unpack_from('<I',x,at+7*i)[0]),x[at+7*i+4:at+7*i+7]) for i in range(inc)])
                elif t==b'DNAM': x=(r(struct.unpack_from('<I',x)[0]),x[4:40],x[48:73])
                elif t in(b'FNAM',b'CRDT'):
                    o={b'FNAM':29,b'CRDT':8}[t];x=(x[:o],r(struct.unpack_from('<I',x,o)[0]),x[o+4:])
                out.append((t,x))
            return out
        A=norm_(old[2],info[old[0]][2]+[old[0]]);B=norm_(dd,ms+['SELF'])
        d=[(t,x,y) for (t,x),(_,y) in zip(A,B) if x!=y]
        assert len(A)==len(B) and [t for t,x,y in d]==[b'OBTS'],(w,[t for t,x,y in d])
        assert d[0][2][:2]==d[0][1][:2] and d[0][2][2][:-1]==d[0][1][2] and d[0][2][2][-1][0]==g['GIVEN'][w],(w,d[0][2][2][-1])
k=next(k for k in O if O[k]['ed']=='00CWmod_Auto9_Firemode_Burst');w=next(w for w in W if W[w]['ed']=='[Unique]00CWB93RUniqueRobocop')
print('Robocop',k in new,sorted(effective(w,k)))
