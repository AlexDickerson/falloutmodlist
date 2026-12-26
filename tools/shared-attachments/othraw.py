"""Whole model files needed for the shared parts of the other guns"""
from othmuz import *; import othgrip,othanch
from othgrip import OWNG
from othanch import OWNK
RAWD='/tmp/raw/'
SIGHT=['SG552','AA12','BOZAR','M249','SG550','P90','M82','SV98','FACTOR','NV4','ORIGIN','G3','GHB','KREBS','KV','MALYUK','TAQ','XM29','EBR','ROGUE','FAMAS','AER15','M43','AX50','CS5','L96','XM109','R700','SRS','M1A']
MUZ={'556':['SG552','BOZAR','M249','SG550','G36CA','AUGCA','MALYUK','X95','XM29','FAMAS','AUGA1','G36C','KREBS','M43'],'308':['G3','CS5','M1A','R700','SCARH','FAL','EBR'],'12':['AA12','ROGUE','ORIGIN','SPAS','M590','R870'],'9':['HKMP5','HKMP5K','MWMP5','CWMP5','UMP']}
GRP=['SG552','UMP','HKMP5','X95']
OWNM_={g:rx for d in OWNM.values() for g,rx in d.items()}; OWNM_['CS5']='Compensator'; OWNM_['ROGUE']='Choke|Breacher'; OWNM_['AA12']='Breacher|Choke'; OWNM_['SPAS']='Full Choke'
def ownm(g): return [k for k in fits(g,OWNM_[g],'muzz') if where(g,k)][0]
def owng(g): return [k for k in fits(g,*OWNG[g]) if where(g,k)][0]
def owns(g): return OWNK[g]
LONG=[('NXS 5.5-22x56mm','nightforcenxs.nif'),('ATACR','atacr416.nif'),('Mark 4 LR/T','mark5.nif'),('Razor HD','vortexhd.nif'),('Hensoldt','hensoldtff.nif')]
def donors():
    o=[]
    for t,f in LONG: o.append(('long',next(k for k in fits('M200','') if (O[k]['model'] or '').lower().replace('\\','/').endswith('/scopes/'+f))))
    for f in 'muzsilencer01 muzsilencer03 muzsilencer04 muzchoke01 muzchoke03 muzcomp03 muzflash01 muzmelee01'.split(): o.append(('12',next(k for k in fits('KV','','muzz') if mp(O[k]['model']).endswith(f+'.nif'))))
    for g,f in(('HKMP5','suppressor_bss45'),('HKMP5','suppressor_osprey'),('MWMP5','monolithic'),('MWMP5','compensator'),('MWMP5','breacher'),('CWMP5','supp_01'),('CWMP5','mixmuzz_2')): o.append(('9',next(k for k in fits(g,'','muzz') if mp(O[k]['model']).endswith(f+'.nif'))))
    for f in('soundguard','qdc','lantacdragon'): o.append(('308',next(k for k in fits('SCARH','','muzz') if mp(O[k]['model']).endswith('/'+f+'.nif'))))
    return o
def point(k): return 'p-'+(mo(mp(O[k]['model']))[2][0] if isinstance(mo(mp(O[k]['model']))[2][0],str) else mo(mp(O[k]['model']))[2][0][0])[2:].lower()
def carriers(g,pt):
    out=defaultdict(list)
    for m,k in [(b,None) for b in ([base(GUN[g])] if isinstance(base(GUN[g]),str) else [x if isinstance(x,str) else x[1] for x in (base(GUN[g]) or [])]) if b]+[(mp(O[k]['model']),k) for k in FIT[GUN[g]] if O[k]['model']]:
        y=mo(m)
        if y and any(p[1].lower()==pt for p in y[1]): out[m].append(k)
    return out
if __name__=='__main__':
    need=set(); don=donors()
    for t,k in don: need.add(mp(O[k]['model']))
    for lab,gs,f in(('sight',SIGHT,owns),*(('muz',m,ownm) for m in MUZ.values()),('grip',GRP,owng)):
        for g in gs:
            k=f(g); pt=point(k); c=carriers(g,pt); need|=set(c); print(lab,g,O[k]['full'][:28],pt,len(c),'' if c else '!!!!')
    miss=sorted(m for m in need if not os.path.exists(RAWD+m)); print(len(need),'to fetch',len(miss)); open('/tmp/raw8.txt','w').write('\n'.join(miss)+'\n')
