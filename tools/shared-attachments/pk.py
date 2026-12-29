"""Lists the parts of the AK pattern guns and the pistols, and which models have been measured."""
from furn2 import *
import sys
AK=['mw1akilo47.esp','zenit.esp','aks of the wasteland.esp','combinedarmsnv.esp','mwpp19.esp','dlcnukaworld.esm','dakhomemadevityaz.esp','am17.esp']
PI=['45autopistol.esp','colt.esp','eb_1911.esp','sidearms of the wasteland.esp','combinedarmsnv.esp','cwraffica.esp','glock19x.esp','sigsauerp320.esp','mwm19.esp','hkm23.esp','cwmk23.esp','9mmpistol.esp','cw9mmpistol.esp','d50ae.esp','daksw59.esp']
if __name__=='__main__':
    n=0
    for w in sorted(W):
        if w[0] not in AK+PI or '[Unique]' in W[w]['ed'] or 'DEBUG' in W[w]['full']: continue
        if w[0]=='combinedarmsnv.esp' and not re.search('AKM|M9|1911|Tokarev|Deagle',W[w]['full']+W[w]['ed']): continue
        c=defaultdict(list)
        for k in FIT.get(w,[]):
            if k in C and O[k]['model']: c[O[k]['apn']].append(k)
        print('==',w[0],'%X'%w[1],W[w]['full'],'|',base(w) if 1 else '','measured' if mo(base(w)) else 'no model')
        for a,v in c.items():
            print('    ',a,len(v),'measured',sum(bool(mo(mp(O[k]['model']))) for k in v),'|','; '.join(sorted(re.sub(r'^\[.*?\] ','',O[k]['full'])[:26] for k in v))[:230])
