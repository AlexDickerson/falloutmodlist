"""The guns outside the AR, pistol and AK sets that take shared parts, and where their rails and barrels are"""
import ps8,re,pickle
from offs import *
import railfind
nm=None
P=lambda rx: next(k[0] for k in sorted(W) if re.search(rx,k[0]))
def H_(rx,i): return (P(rx),i)
# code: weapon, slot of its sights, a small optic of its own (regex)
GUN={'SG552':(H_(r'sig-family',0x1f7),),'AA12':(H_('aalpha12',0x800),),'BOZAR':(H_('bullpupbozar',0x847),),'M249':(H_('combinedarmsnv',0x178d6),),'SG550':(H_('combinedarmsnv',0x474d7),),'P90':(H_('combinedarmsexpack',0x7557),),
'G36CA':(H_('combinedarmsnv',0x818c),),'M82':(H_('combinedarmsnv',0x123a3),),'AUGCA':(H_('combinedarmsnv',0xfbf),),'SV98':(H_('combinedarmsnv',0x4760d),),'M244':(H_('cw-nvlmg',0x73),),'FACTOR':(H_('factor',0x81b),),'NV4':(H_('iw_nv4',0xf99),),
'ORIGIN':(H_('forigin12',0xf9f),),'G3':(H_('g3family',0xb7),),'GHB':(H_('ghbadger',0xf99),),'KREBS':(H_('krebs',0xfa4),),'KV':(H_('kvbroadside',0x800),),'MALYUK':(H_('malyuk',0x3b),),'TAQ':(H_('schotel22',0x83f),),'CWMP5':(H_('cwmp5',0xf99),),
'HKMP5':(H_('hk_mp5',0xf99),),'MWMP5':(H_('mwmpapa5',1),),'X95':(H_('tavorx95',0xf9c),),'XM29':(H_('oicw',2),),'EBR':(H_('mike14',0x800),),'ROGUE':(H_('mike26',0x800),),'FAMAS':(H_('giat_famas',0xff1),),'LS6':(H_('infiltrator',0xf9a),),
'AUGA1':(H_('aug-a1',0xfad),),'MP9':(H_('f4cw10mm',0xf9a),),'AER15':(H_('aer15',0x172),),'UMP':(H_('hk_ump',0xfce),),'M43':(H_('dakm43',4),),
'AX50':(H_('ax50',0xf99),),'CS5':(H_('mcmillancs5',0xfa8),),'L96':(H_('l96a1',0x6e),),'HECATE':(H_('spadia',2),),'XM109':(H_('rytec',0x800),),'R700':(H_('remington700',0xf99),),'SRS':(H_('boston - srs',0xf9a),),'M200':(H_('boston - m200|boston - m20',0xb7),),
'G36C':(H_('g36complex',0xf9e),),'M1A':(H_('m1a',0xf9a),)}
GUN={g:v[0] for g,v in GUN.items()}
MOD=re.compile(r'T-?1\b|T-?2\b|EOTech|XPS|Holo|Aimpoint|Romeo|Kobra|MRO|Micro|Reflex|Dot|DF105|Cronen|Razor|Delta',re.I)
def fits(g,rx,apn=None): return sorted(k for k in FIT[GUN[g]] if k in C and O[k]['model'] and re.search(rx,O[k]['full'],re.I) and (not apn or re.search(apn,O[k]['apn'],re.I)))
RAILPART={'EBR':r'^Rail$','FAMAS':None,'ROGUE':'Upper Rail','R700':None}
def dfl(g,k):
    """default parts without a sight, with whatever offers the slot of part k first in"""
    w=GUN[g]; d=[x for x in default(w) if O[x]['ap']!=O[k]['ap'] and not (re.search('scope|sight|optic',O[x]['apn'],re.I) and not O[x]['slots'])]; need=[O[k]['ap']]; seen=set()
    while need:
        ap=need.pop()
        if ap in seen or any(ap in O[x]['slots'] for x in d): continue
        seen.add(ap); z=[x for x in sorted(FIT[w]) if x in C and ap in O[x]['slots'] and O[x]['model']]
        if RAILPART.get(g): z=[x for x in z if re.search(RAILPART[g],O[x]['full'])] or z
        if z: d=[x for x in d if O[x]['ap']!=O[z[0]]['ap']]+[z[0]]; need.append(O[z[0]]['ap'])
    return d
def bld(g,k,extra=(),models=None): return aim.assemble.build(models or mo,base(GUN[g]),[(x,mp(O[x]['model'])) for x in dfl(g,k) if O[x]['model']]+list(extra))
def where(g,k):
    b=bld(g,k,[('X',mp(O[k]['model']))])
    if 'X' in b[2]+b[3]: return None
    v=[s.points for s in b[0] if s.part=='X' and not s.effect and len(s.faces)]
    if not v: return None
    v=np.concatenate(v); return v,b
if __name__=='__main__':
    for g,w in GUN.items():
        z=[k for k in fits(g,MOD.pattern,'scope|sight|optic')]; out=[]
        for k in z:
            r=where(g,k); f=round(zoom(w,dfl(g,k)+[k])[0],2)
            if not r: out.append((O[k]['full'][:22],'LOST',O[k]['apn'][3:])); continue
            v,b=r; lo=np.percentile(v[:,2],.5); q=v[v[:,2]<lo+.5]; x=(q[:,0].min()+q[:,0].max())/2; y=(q[:,1].min()+q[:,1].max())/2
            t=railfind.top([s for s in b[0] if not s.effect and s.part!='X'],round(float(x),2),pitch=(.6,.9)); out.append((O[k]['full'][:24],hex(k[1]),O[k]['apn'][3:],mo(mp(O[k]['model']))[2][0][0] if isinstance(mo(mp(O[k]['model']))[2][0],tuple) else mo(mp(O[k]['model']))[2][:1],f,round(float(x),2),round(float(y),1),round(float(lo),2),[(round(float(a[0]),1),round(float(a[1]),1),round(float(a[2]),2)) for a in t][:2]))
        print('##',g,w[0][:26],W[w]['full'],'| n',len(z)); [print('   ',*o) for o in out[:4]]
