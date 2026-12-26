import os,sys
WORK=os.environ.get('ATTACHMENT_WORK','/root/w')
sys.argv=sys.argv if len(sys.argv)>2 else [sys.argv[0],"1","0"];sys.path.insert(0,WORK+'/pass');sys.path.insert(0,WORK+'/names')
from cat import *
from norm import clean
def hints(k): return [kw(key(O[k]['p'],q[3])) for q in O[k]['pr'] if q[2]==31 and q[0]==4]
import norm
_w=Counter(w for k in O for w in set(re.findall(r"[A-Z][a-z]{2,}|(?<![A-Za-z])[a-z]{3,}",O[k]['full'])))
norm.TITLE|={w.lower() for w,n in _w.items() if n>=3}
OVER={tuple(l.rstrip('\n').split('\t')[:2]):l.rstrip('\n').split('\t')[2] for l in open(WORK+'/names/overrides.tsv') if l.strip() and l[0]!='#'}
VAN=lambda k:k[0].startswith(('fallout4.esm','dlc'))
def point(k): return '' if 'T6M' in O[k]['apn'] and not re.search('scope|grip|stock|muzzle',O[k]['apn'],re.I) else O[k]['apn']
N={k:clean(O[k]['full'],point(k),hints(k),vanilla=VAN(k),desc=O[k]['desc'],over=OVER) for k in FW if O[k]['full'].strip()}
pickle.dump(N,open(WORK+'/names/N.pkl','wb'))
if __name__=='__main__':
    vis=[k for k in FW if C[k]];c={k:cat(k) for k in vis}
    import random
    U={}
    for k in vis:
        if k in N and c[k]=='part': U.setdefault((O[k]['full'],N[k]['new'],N[k]['kind']),0)
    U=[u for u in sorted(U) if re.sub(r'^\s*\[.*?\] *','',u[0]).strip()!=u[1]];random.seed(int(sys.argv[1]));print(len(U),Counter(N[k]['kind'] for k in vis if k in N))
    for f,n,kd in sorted(random.sample(U,int(sys.argv[2])),key=lambda z:z[2]): print(kd[:6],'|',f,'=>',n)
