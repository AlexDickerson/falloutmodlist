from ps1 import *
from nifio import Nif
RAW='/tmp/raw/'
def tree(m):
    n=Nif(open(RAW+m,'rb').read()); par={}
    for i,b in enumerate(n.blk):
        if b[0] in('NiNode','BSFadeNode'):
            try:
                for c in n.kids(i): par[c]=i
            except Exception as e: pass
    out=Counter()
    for i,b in enumerate(n.blk):
        if 'TriShape' in b[0]:
            p=[];j=i
            while j in par: j=par[j]; p.append(n.name(j))
            out['/'.join(p[::-1][1:])]+=1
    return dict(out)
if __name__=='__main__':
  for w in PG:
    d=[x for x in default(w) if O[x]['model']]; print('==',W[w]['full'],w)
    for m in [base(w)]+[mp(O[x]['model']) for x in d]:
        y=mo(m)
        if not y: print('  missing',m); continue
        P=[(p[1],p[0]) for p in y[1] if re.search('(?i)scope|sight|muz|brake|thread|rail|acc|laser|under|barrel|tac',p[1])]
        print('  ',m.split('/')[-1],P,tree(m) if os.path.exists(RAW+m) else 'noraw')
    s=[k for k in sorted(FIT[w]) if k in C and O[k]['model'] and re.search('Scope|Sight',O[k]['apn'])][:40:9]
    for k in s: print('    sight',O[k]['full'],tree(mp(O[k]['model'])) if os.path.exists(RAW+mp(O[k]['model'])) else 'noraw', [p[1] for p in mo(mp(O[k]['model']))[2]] if len(mo(mp(O[k]['model'])))>2 and isinstance(mo(mp(O[k]['model']))[2],list) else '')
