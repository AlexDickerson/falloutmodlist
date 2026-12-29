"""IronManSharedFurniture.esp: the records for the shared stocks, grips, rail devices and handguards."""
import gone
import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)

from guards import *
from recs import R,REFS,P4,arr,rawtext,sub,cobj,props,pid,key
import json, shareplug as sp
NAME='IronManSharedFurniture.esp'; ME=NAME.lower(); IDF='furniture-ids.json'
IDS=json.load(open(IDF)) if os.path.exists(IDF) else {}
def nid(k):
    if k not in IDS: IDS[k]=max(list(IDS.values())+[0x7FF])+1; assert IDS[k]<=0xFFF
    return IDS[k]
form=lambda q: q[1][0] in(4,6)
BASH,PLUS100=7,1.      # a stock adds the base game's +100% bash damage, as in AttachmentBalance, whatever its own mod gave it
def num(q): return struct.unpack_from('<f',q[1],12)[0]
_RNG={}
def ranges(h,apn):
    """what the gun's own parts of this kind do to each value; a part that leaves it alone counts as 0"""
    if (h,apn) not in _RNG:
        r=defaultdict(list); na=natives(h,apn)
        for k in na:
            for q in props(k):
                if not form(q): r[q[1][0],pid(q[1]),q[1][4]].append(num(q) if q[1][0]==1 else None)
        _RNG[h,apn]={k:(min(v+[0]*(len(v)<len(na))),max(v+[0]*(len(v)<len(na)))) if k[0]==1 else None for k,v in r.items()}
    return _RNG[h,apn]
def mix(donor,own):
    """numbers of the shared part, kept within what the gun's own parts of this kind do. Keywords, sounds and
    material swaps come from the gun's own part, because they carry the hand position"""
    r=ranges(own[0],O[own]['apn']); out=[]
    for q in props(donor):
        k=(q[1][0],pid(q[1]),q[1][4])
        if k[1]==BASH: out.append((q[0],q[1][:12]+struct.pack('<f',PLUS100)+q[1][16:],*q[2:])); assert k==(1,BASH,1); continue
        if form(q) or k[1] in(49,67,70,71,72) or k not in r: continue
        if k[0]==1:
            assert k[2] in(1,2) and not any(q[1][16:20]),(donor,k); v=min(max(num(q),r[k][0]),r[k][1])
            if v==0: continue
            if v!=num(q): q=(q[0],q[1][:12]+struct.pack('<f',v)+q[1][16:],*q[2:])
        out.append(q)
    return out+[q for q in props(own) if form(q)]
def omodf(own,pl,model,full,edid,slots,loose=None):
    """the gun's own part as a base, so slot, keyword and layout are its own. loose: the part whose loose item this one
    uses, so that one item goes from gun to gun. Without it, the gun's own part's item"""
    p,raw,dd,f=db['OMOD'][own][-1]; r=O[own]['r']; assert not r['inc']; out=b''
    for t,x in subs(dd):
        if t==b'EDID': x=edid.encode()+b'\0'
        elif t==b'FULL': x=full.encode()+b'\0'
        elif t==b'DESC': x=b'\0'
        elif t==b'MODL': x=model.replace('meshes/','',1).replace('/','\\').encode()+b'\0'
        elif t in(b'MODS',): continue
        elif t in(b'MNAM',b'FNAM'): x=arr(p,x)
        elif t==b'LNAM':
            item=(O[loose]['lnam'] if loose else None) or (key(p,struct.unpack('<I',x)[0]) if x!=b'\0'*4 else None); x=sp.R(item).to_bytes(4,'little') if item else x
        elif t==b'DATA':
            n=len(r['slots']); i=24+4*n; j=i+4+8*r['k']; sl=[x[24+4*a:28+4*a] for a in range(n)] if slots else []
            y=struct.pack('<II',0,len(pl))+x[8:16]+P4(key(p,struct.unpack_from('<I',x,16)[0]))+struct.pack('<I',len(sl))+b''.join(P4(key(p,struct.unpack('<I',s)[0])) for s in sl)+x[i:j]
            for q in pl: y+=sp._pp(*q)
            x=y
        elif t not in(b'MODT',b'NAM1',b'FLTR',b'MODC',b'MODF'): raise Exception(t)
        if t==b'MODT': continue
        out+=sub(t,x)
    return raw,f,out
TITLE={(CO,'stock',r'\] Standard'):'CAR Stock',(MK,'stock',r'\] Tube$'):'Buffer Tube',(M2,'barrel',r'\] Standard'):'MWII M4 Handguard',(M2,'barrel','419MM'):'419MM EXF Handguard',(M2,'barrel','FTAC Recon'):'FTAC Recon Handguard',
(RU,'barrel','Long$'):'SR-556 Long Handguard',(RU,'barrel','Light'):'SR-556 Light Handguard',(RU,'barrel','Sopmod$'):'SOPMOD Handguard',(RU,'barrel','SAIGRY$'):'SAIGRY Handguard',(RU,'barrel','Noveske'):'Noveske Handguard',(M1,'barrel','Skeleton'):'Skeletonized FORGE TAC Handguard'}
CLEAN=lambda n: re.sub(r'\s+',' ',re.sub(r'(?i)\s*-\s*black$','',re.sub(r'^\[[^\]]*\]\s*','',n)).replace('"','').replace('”','')).strip()
OUT={'OMOD':{},'COBJ':{}}; LIST=[]; SKIPPED=[]
costs=lambda k: 'FVPA' in first(db['COBJ'][sp.CO[k]][-1][2]) and len(first(db['COBJ'][sp.CO[k]][-1][2])['FVPA'])>0
def natives(h,apn): return [k for k in {k for w in reps(h) for k in FIT[w]} if k in C and O[k]['apn']==apn]
def add(h,kind,own,donor,model,pl,title,same,slots=False):
    apn=O[own]['apn']; na=natives(h,apn); assert na,(h,apn)
    if donor[0]==h or gone.skip(donor,own): return
    if same and any(re.search(same,re.sub(r'^\[[^\]]*\] ','',O[k]['full'])) for k in na): SKIPPED.append((h,kind,title)); return
    pre=sp.prefix(sorted(na)); tag='%s_%s_%s'%(re.sub(r'\W','',h.replace('.esp','')).lower(),kind,re.sub(r'\W+','',title)); me=(ME,nid('OMOD '+tag)); assert me not in OUT['OMOD'],tag
    OUT['OMOD'][me]=omodf(own,pl,model,pre+title,'IronMan_Furniture_'+tag,slots,None if kind in('Stock','PGrip','Guard') else donor); OUT['COBJ'][(ME,nid('COBJ '+tag))]=cobj(sp.CO[next((k for k in [donor,own,*sorted(na)] if costs(k)),own)],me,'IronMan_co_Furniture_'+tag); LIST.append((h,kind,me[1],pre+title,model,own,donor))
def ownpart(h,kind):
    if kind=='Stock':
        if h==XP: return part(XP,'Removed','stock')[0]
        return part(h,'SOPMOD$' if h==MK else r'\[S(tock|TOCK)\] Standard','stock')[0]
    if kind=='PGrip': return part(h,{MK:r'\] Standard',RU:r'\] Standard',TA:'Colt A2',M2:r'\] Standard',SR:r'\] Standard',CO:r'\] Standard'}[h],'pistol')[0]
    if kind=='FgV': return part(h,HOSTV[h],'lower')[0]
    if kind=='FgA': return part(h,HOSTA[h],'lower')[0]
    if kind=='DevR': return part(h,HOSTR[h],'upper' if h==M2 else 'side','Right' if h in(MK,RU,HB,TA) else None)[0]
    if kind=='DevL': return part(h,HOSTL[h],'side','Left')[0]
    return part(h,HOSTU[h],'upper')[0]
def build():
    OUT['OMOD'].clear(); OUT['COBJ'].clear(); LIST.clear(); SKIPPED.clear(); L_ST=dict(Stock=STOCKS,PGrip=GRIPS,FgV=VERT,FgA=ANGL,DevR=RIGHT,DevL=LEFT,DevU=UPPER); ty=dict(Stock='stock')
    for (h,kind) in HOSTAT:
        own=ownpart(h,kind)
        for (dk,new,same,o,m),(p,rx,_) in zip(DON[kind],L_ST[kind]):
            t=TITLE.get((p,ty.get(kind,'-'),rx)) or CLEAN(O[dk]['full']); add(h,kind,own,dk,MK12.get(dk) if (h,kind)==(XP,'Stock') else new,mix(dk,own),t,same)
    for (h,dk),(f,tmpl) in GUARD.items():
        rx,same=next((g[1],g[2]) for g in GUARDS if part(g[0],g[1],'barrel')[0]==dk); add(h,'Guard',tmpl,dk,f,props(tmpl),TITLE.get((dk[0],'barrel',rx)) or CLEAN(O[dk]['full']),same,True)
def write_esp(path):
    REFS.clear(); R.ix=None; REFS.add('fallout4.esm'); build(); order=[p for p in res if p in REFS]; assert not REFS-set(order)-{ME},REFS-set(order)
    R.ix={p:i for i,p in enumerate(order)}; R.ix[ME]=len(order); build(); body=b''; n=0
    for t in('OMOD','COBJ'):
        b=b''
        for k in sorted(OUT[t],key=lambda k:k[1]): raw,f,d=OUT[t][k]; b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:20]+raw[20:24]+d; n+=1
        body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b; n+=1
    h=sub('HEDR',struct.pack('<fII',1.0,n,max(IDS.values())+1))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Stocks, grips, rail attachments and handguards shared between the AR-pattern guns. Needs its own models.\0')
    for p in order: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body); return order
if __name__=='__main__':
    sp.solve_all(); sp.magmodels(); allmodels(); build_guards(); meshes.write()
    # the first plugin again, unchanged
    REFS.clear(); REFS.add('fallout4.esm'); sp.build(); sp.write_esp(sp.OUTDIR+sp.NAME); json.dump(sp.IDS,open('shared-ids.json','w'),indent=0)
    o=write_esp(sp.OUTDIR+NAME); json.dump(IDS,open(IDF,'w'),indent=0)
    pickle.dump((DON,MK12,HOSTAT),open('/tmp/furnmodels.pkl','wb')); pickle.dump(GUARD,open('/tmp/guards.pkl','wb')); pickle.dump((LIST,SKIPPED),open('/tmp/furnlist.pkl','wb'))
    print('masters',o); print({t:len(v) for t,v in OUT.items()},os.path.getsize(sp.OUTDIR+NAME),'files',len(FILES),round(sum(len(d) for d,_ in FILES.values())/1e6,1),'MB'); print(Counter((x[0],x[1]) for x in LIST)); print('already there',SKIPPED)
