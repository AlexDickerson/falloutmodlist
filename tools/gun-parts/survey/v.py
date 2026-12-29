from m import *
import sys
# every definition of a point, not only the first
def points(k,parts):
    b=gun(k,parts)
    pts=collections.defaultdict(list)
    base=nm(W[k]['first'] or W[k]['world'])
    todo=[('base',base,assemble.EYE)]+[]
    have=b[1]
    J=assemble.join
    def add(lbl,path,at):
        m=models(path)
        for bone,n,own in m[1]: pts[n.lower()].append((lbl,J(at,J(m[3].get(bone,assemble.EYE),own))[1]))
    add('base',base,assemble.EYE)
    for m in parts:
        if not M[m]['model']: continue
        mo=models(nm(M[m]['model']))
        if not mo: continue
        s=next((have['p-'+c.lower()[2:]] for c in mo[2] if 'p-'+c.lower()[2:] in have),None)
        if s is not None: add(m,nm(M[m]['model']),s)
    return b,pts
if __name__=='__main__':
    for n,pl in[('M4A1','mwiim4'),('Mk 18','wzxm4'),('M16A1','wzxm4'),('AKM','zenit'),('Glock 19','glock'),('SVD','svd'),('HK MP5','hk_')]:
        for k in G:
            if G[k][0]==n and k[0].startswith(pl):
                b,p=points(k,default(k)); print('##',n,k)
                for q in('p-casing','p-muzzle','p-projectilenode','p-barrel','p-mag'): print('  ',q,[(l if l=='base' else M[l]['ed'],np.round(v,1).tolist()) for l,v in p[q]])
                S=[s for s in b[0] if not s.effect]
                for s in sorted(S,key=lambda s:-s.points[:,1].max())[:5]: print('     ',s.part if s.part=='base' else M[s.part]['ed'],s.name,np.round(s.points.min(0),1),np.round(s.points.max(0),1))
                print('   lost',[M[x]['ed'] for x in b[2]],'noplace',[M[x]['ed'] for x in b[3]])
