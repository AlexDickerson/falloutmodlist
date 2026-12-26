"""Reads IronManSharedAK.esp back; puts one part of each kind on every receiver, barrel and handguard of each AK."""
import sys; HS=sys.argv[1].split(',')
from aksheet import *
import ap,struct
fl_,ms,rs=ap.rd('/tmp/moda/IronManSharedAK.esp'); LIST,SKIP,AIM=pickle.load(open('/tmp/aklist.pkl','rb'))
assert fl_==0x200; rec={fid&0xffffff:(t,dd) for t,fid,f,raw,dd in rs}; om=[f&0xffffff for t,f,*_ in rs if t=='OMOD']; made=[struct.unpack('<I',first(dd)['CNAM'])[0]&0xffffff for t,f,_,_,dd in rs if t=='COBJ']; assert sorted(om)==sorted(made) and len(set(om))==len(om)
K_=lambda x:(ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff); names=Counter()
for g,kind,i,full,model,o,dk in LIST:
    f=first(rec[i][1]); assert f['FULL'].rstrip(b'\0').decode()==full; names[g,O[o]['ap'],full]+=1; assert os.path.exists('/tmp/moda/meshes/'+f['MODL'].rstrip(b'\0').decode().replace('\\','/').lower())
    assert K_(struct.unpack_from('<I',f['DATA'],16)[0])==O[o]['ap'] and [K_(x) for x in struct.unpack('<%dI'%(len(f['MNAM'])//4),f['MNAM'])]==list(O[o]['mk'])
assert max(names.values())==1,[n for n in names if names[n]>1]
nat={(g,O[k]['ap'],O[k]['full']) for g in AK for k in FIT[AK[g]] if k in C}; print('same name as an own part',[n for n in names if (n[0],n[1],n[2]) in nat])
free=[full for t,f,_,_,dd in rs if t=='COBJ' and not len(first(dd).get('FVPA',b''))]; print('free recipes',free)
F2={'M':('M','MA','M7'),'Z7':('Z7','Z2')}
for g in HS:
  for f in F2.get(g,(g,)):
    w=AK[f]; big=[k for k in FIT[w] if O[k]['model'] and k in C and re.search('(?i)barrel|receiver|handguard|cover|dust',O[k]['apn'])]
    for kind in OWN:
        if g not in OWN[kind] or kind=='Brake' and 'Supp' in OWN: continue
        if kind=='Stock' and f=='Z2': continue
        own=part(g,kind,OWN[kind][g]); new=next(l[4] for l in LIST if l[0]==g and l[1]==kind); out=[]; seen=set(); ap_=O[own]['ap']
        for v in [None]+big:
            if v and mp(O[v]['model']) in seen: continue
            if v: seen.add(mp(O[v]['model']))
            L=[x for x in dfl(w,own) if O[x]['model'] and (v is None or O[x]['ap']!=O[v]['ap'])]+([v] if v else [])
            if v and not any(ap_ in O[x]['slots'] for x in L): continue
            b=aim.assemble.build(nm,base(w),[(x,mp(O[x]['model'])) for x in L]+[('X',new)]); nme=v and O[v]['full']
            if 'X' in b[2]+b[3]: out.append((nme,mp(O[v]['model']).split('/')[-1] if v else '','NOT PLACED')); continue
            q=solid(b); 
            if kind=='Supp':
                r=np.concatenate([s.points for s in b[0] if s.part!='X' and not s.effect and len(s.faces)]); x0,_,z0=bore(q); r=r[(abs(r[:,2]-z0)<.8)&(abs(r[:,0]-x0)<.8)]; e=round(float(q[:,1].min()-r[:,1].max()),2); out.append((nme,e)) if e>.05 or v is None else out.append('ok')
            else: out.append(tuple(np.round(q.min(0),1).tolist()) if v is None else 'ok')
        c=Counter(x for x in out if x=='ok'); print(f,kind,c['ok'],'ok',[x for x in out if x!='ok'])
