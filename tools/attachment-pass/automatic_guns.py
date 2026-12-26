"""Guns that can fire automatically with some part, for Item Card Info's IronMan_AutomaticGuns.txt. Run it after final.py:
python3 automatic_guns.py <that file>. Besides receivers, a barrel, capacitor or muzzle can do it."""
from final import *
SKIP=re.compile(r'NonPlayable|TestGun|TestGammaGun|Bot|Fake|Workshop|Gutsy|AAA_')     # never in the player's hands
if __name__=='__main__':
    rt=build_all();fl,ms,rs=rd('IronManAttachments.esp');mine={}
    for t,fid_,f,raw,dd in rs:
        x=fid_>>24
        if t=='OMOD' and x<len(ms): mine[ms[x],fid_&0xffffff]=dd
    def auto(k):
        return any(q[2]==25 and q[1] in(0,2) and q[3] for q in map(prop,parse(mine.get(k) or db['OMOD'][k][-1][2])['pr']))
    guns={w for w in W if (want(w) or set())&{'auto','burst'} and any(w in FW[k] for k in FW if cat(k)=='receiver')}
    for k in O:
        if auto(k): guns|={w for w in O[k]['ws'] if w in W and (C[k] and k not in rt or w in used[k]) and not SKIP.search(W[w]['ed'])}
    old=[l.rstrip('\n') for l in open(sys.argv[1],encoding='utf-8')] if os.path.exists(sys.argv[1]) else []
    with open(sys.argv[1],'w',encoding='utf-8') as f:
        for l in [l for l in old if l.startswith('#')]+[f"{info[w[0]][0]}|{w[1]:06X}|{W[w]['full']}" for w in sorted(guns)]: f.write(l+'\n')
    print(len(guns),'guns, before',sum(not l.startswith('#') and bool(l) for l in old))
