"""Reads IronManSharedPistols.esp back; puts one part of each kind on every barrel, slide, frame and receiver of each pistol."""
import sys; HS=sys.argv[1].split(',')
from pistsheet import *
import ap,struct
ONE={'s9':'ma_ColtBeretta','sb':'ma_ColtBrowning'}   # as in pistplug
fl_,ms,rs=ap.rd('/tmp/modp/IronManSharedPistols.esp'); LIST,SKIP,AIM=pickle.load(open('/tmp/pistlist.pkl','rb'))
assert fl_==0x200; rec={fid&0xffffff:(t,dd) for t,fid,f,raw,dd in rs}; om=[f&0xffffff for t,f,*_ in rs if t=='OMOD']; made=[struct.unpack('<I',first(dd)['CNAM'])[0]&0xffffff for t,f,_,_,dd in rs if t=='COBJ']; assert sorted(om)==sorted(made) and len(set(om))==len(om)
K_=lambda x:(ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff); names=Counter()
for h,kind,i,full,model,o,dk in LIST:
    f=first(rec[i][1]); assert f['FULL'].rstrip(b'\0').decode()==full; names[h,O[o]['ap'],full]+=1; assert os.path.exists('/tmp/modp/meshes/'+f['MODL'].rstrip(b'\0').decode().replace('\\','/').lower())
    assert K_(struct.unpack_from('<I',f['DATA'],16)[0])==O[o]['ap'] and [K_(x) for x in struct.unpack('<%dI'%(len(f['MNAM'])//4),f['MNAM'])]==([next(k for k in W[WN[h]]['kw'] if kw(k)==ONE[h])] if h in ONE else list(O[o]['mk']))
assert max(names.values())==1,[n for n in names if names[n]>1]
free=[full for t,f,_,_,dd in rs if t=='COBJ' and not len(first(dd).get('FVPA',b''))]; print('free recipes',len(free)) if free else 0
for h in HS:
    w=WN[h]; big=[k for k in FIT[w] if O[k]['model'] and k in C and re.search('(?i)barrel|slide|receiver|frame|grip$',O[k]['apn'])]
    seen=set()
    for kind in('Sight','Supp','Light'):
        o=own(h,kind)
        if not o: continue
        ap_=O[o[0]]['ap']; base_=slotparts(w,ap_); new=next(l[4] for l in LIST if l[0]==h and l[1]==kind)
        out=[]
        for v in [None]+big:
            if v and (kind,mp(O[v]['model'])) in seen: continue
            if v: seen.add((kind,mp(O[v]['model'])))
            L=[x for x in base_ if v is None or O[x[0]]['ap']!=O[v]['ap']]+([(v,mp(O[v]['model']))] if v else [])
            offered=any(ap_ in O[x[0]]['slots'] for x in L) or not any(ap_ in O[k]['slots'] for k in FIT[w])
            if v and not offered: continue
            b=aim.assemble.build(nm,base(w),L+[('X',new)]); lost='X' in b[2]+b[3]
            if lost: out.append((v and O[v]['full'],O[v]['model'].split('\\')[-1] if v else '','NOT PLACED',[O[x]['full'] if x in O else x for x in b[2]+b[3]])); continue
            q=bb(b); 
            if kind=='Supp':
                g=[s.points for s in b[0] if s.part!='X' and not s.effect and len(s.faces)]; g=np.concatenate(g); zc=(q[0][2]+q[1][2])/2; g=g[(abs(g[:,2]-zc)<1.0)&(abs(g[:,0])<1)]; out.append((v and O[v]['full'],'gap',round(float(q[0][1]-g[:,1].max()),2)))
            elif kind=='Sight':
                P,F=merged([s for s in b[0] if s.part!='X']); t=np.nanmax(top(P,F,(q[0][1]+q[1][1])/2,(-.3,.01,.3))); out.append((v and O[v]['full'],'above slide',round(float(q[0][2]-t),2)))
            else: out.append((v and O[v]['full'],'ok'))
        print(h,kind,[x for x in out if x[1]=='' or 1])
