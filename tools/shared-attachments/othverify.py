"""Reads IronManSharedOthers.esp back; puts one part of each kind on every receiver and barrel of each gun. othverify.py I OF"""
import sys; I,NN=int(sys.argv[1]),int(sys.argv[2])
from othplug import *
import ap
F=OUTO+'IronManSharedOthers.esp'; fl_,ms,rs=ap.rd(F); LIST,SKIP,AIM=pickle.load(open('/tmp/othlist.pkl','rb'))
if I==0:
    assert fl_==0x200; rec={fid&0xffffff:(t,dd) for t,fid,f,raw,dd in rs}; om=[f&0xffffff for t,f,*_ in rs if t=='OMOD']; made=[struct.unpack('<I',first(dd)['CNAM'])[0]&0xffffff for t,f,_,_,dd in rs if t=='COBJ']; assert sorted(om)==sorted(made) and len(set(om))==len(om)
    K_=lambda x:(ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff); names=Counter(); dirs=[OUTO+'meshes/','/tmp/mod/meshes/','/tmp/moda/meshes/']
    for g,kind,i,full,model,o,dk in LIST:
        f=first(rec[i][1]); assert f['FULL'].rstrip(b'\0').decode()==full; names[g,O[o]['ap'],full]+=1; assert sum(os.path.exists(d+f['MODL'].rstrip(b'\0').decode().replace('\\','/').lower()) for d in dirs)==1,model
        assert K_(struct.unpack_from('<I',f['DATA'],16)[0])==O[o]['ap'] and [K_(x) for x in struct.unpack('<%dI'%(len(f['MNAM'])//4),f['MNAM'])]==list(O[o]['mk'])
    assert max(names.values())==1; nat={(g,O[k]['ap'],O[k]['full']) for g in GUN for k in FIT[GUN[g]] if k in C}; print('same name as an own part',[n for n in names if n in nat]); print('free recipes',[f for t,f,_,_,dd in rs if t=='COBJ' and not len(first(dd).get('FVPA',b''))],'records',len(rs))
for g in sorted({l[0] for l in LIST})[I::NN]:
    w=GUN[g]; big=[k for k in FIT[w] if O[k]['model'] and k in C and re.search('(?i)barrel|receiver|handguard|cover|dust|stock|rail',O[k]['apn'])]
    for kind in('Sight','Muzzle','Foregrip'):
        l=[x for x in LIST if x[0]==g and x[1]==kind]
        if not l: continue
        new,own=l[0][4],l[0][5]; out=[]; seen=set(); ap_=O[own]['ap']; base_=dfl(g,own); p=point(own); inh=0
        for v in [None]+big:
            if v and mp(O[v]['model']) in seen: continue
            if v: seen.add(mp(O[v]['model']))
            L=[x for x in base_ if O[x]['model'] and (v is None or O[x]['ap']!=O[v]['ap'])]+([v] if v else [])
            nme=v and O[v]['full']; b0=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in L]+[('X',mp(O[own]['model']))])
            if 'X' in b0[2]+b0[3]: continue     # the gun's own part doesn't go on with it either
            b=aim.assemble.build(nm,base(w),[(x,mp(O[x]['model'])) for x in L]+[('X',new)])
            if 'X' in b[2]+b[3]: out.append((nme,mp(O[v]['model']).split('/')[-1] if v else '','NOT PLACED')); continue
            q=np.concatenate([s.points for s in b[0] if s.part=='X' and not s.effect and len(s.faces)])
            if kind=='Muzzle':
                r=np.concatenate([s.points for s in b[0] if s.part!='X' and not s.effect and len(s.faces)]); x0,_,z0=bore(q); r=r[(abs(r[:,2]-z0)<.8)&(abs(r[:,0]-x0)<.8)]; e=round(float(q[:,1].min()-r[:,1].max()),2); out.append((nme,e)) if e>.05 else out.append('ok')
            else:
                q0=np.concatenate([s.points for s in b0[0] if s.part=='X' and not s.effect and len(s.faces)]); d=np.round(q.min(0)-q0.min(0),1).tolist()
                if v is None: ref=d
                out.append('ok') if max(abs(a-c_) for a,c_ in zip(d,ref))<.3 else out.append((nme,d,ref))
        print(g,kind,out.count('ok'),'ok',[x for x in out if x!='ok'])
