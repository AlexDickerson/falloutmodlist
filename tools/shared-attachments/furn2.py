from furn import *
from offs import *
import pickle
RX=dict(stock='Grip$|_StockAttachment',pistol='PistolGrip',lower='Lower|BottomRail|GripRail',side='Left$|Right$|LeftRail|RightRail|TacRail',upper='RailUpper|TopRail',barrel='Barrel$')
def kind(a):
    for t in('pistol','lower','side','upper','barrel','stock'):
        if re.search(RX[t],a): return t
def place(w,k):
    """the part on its gun, with the default parts: bbox in the gun's space"""
    ap=O[k]['ap']; parts=[p for p in default(w) if O[p]['ap']!=ap and O[p]['model']]
    b=aim.assemble.build(mo,base(w),[(p,mp(O[p]['model'])) for p in parts]+[('X',mp(O[k]['model']))]); q=[s.points for s in b[0] if s.part=='X' and not s.effect]
    return np.concatenate(q) if q else None
if __name__=='__main__':
    T={}
    for w in HOSTS:
        if w[0]=='wzxm4.esp' and w[1] not in(1,): continue
        for k in FIT[w]:
            t=kind(O[k]['apn']) if O[k]['model'] else None
            if not t or k not in C: continue
            m=mp(O[k]['model']); y=mo(m); q=place(w,k) if y else None
            T[w,k]=(t,m,y and y[2],None if q is None else (q.min(0),q.max(0)),anims(k),[p[:2] for p in y[1]] if y else None)
    pickle.dump(T,open('/tmp/furn.pkl','wb'))
    for t in('stock','pistol'):
        print('#####',t)
        for (w,k),v in T.items():
            if v[0]==t: print(w[0][:10],W[w]['full'][:8],'|',O[k]['full'][:38],'|',v[1].split('/')[-1],v[2] if v[2] is not None else 'NOT MEASURED',None if v[3] is None else ' '.join('%.1f..%.1f'%(a,b) for a,b in zip(*v[3])),v[4][:3],len(v[4]))
