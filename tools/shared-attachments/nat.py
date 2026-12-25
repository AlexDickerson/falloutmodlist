from bore import *
IRON=re.compile(r'iron|frontsight|rearsight|fsight|rsight|buis|flip|mbus|magpul|backup|bus|blade|post',re.I)
def optic(m):
    a=[s for s in mo(m)[0] if len(s[1]) and not s[3] and not IRON.search(s[0]+' '+s[4])]
    return np.concatenate([s[1] for s in a]) if a else None
if __name__=='__main__':
    done=set()
    for w in AG:
        if w[0] in done or w[0].startswith('f4nv'): continue
        done.add(w[0]); print('==',W[w]['full'],w[0])
        for (t,m),v in P.items():
            if t!='sight': continue
            v=[x for x in v if x[0]==w]
            if not v: continue
            k=v[0][1]; q=optic(m)
            if q is None: continue
            mk=marks_=None
            print('  ',O[k]['full'][:32].ljust(32),'n%d'%len(v),'y %.1f..%.1f  z %.2f..%.1f x %.2f'%(q[:,1].min(),q[:,1].max(),q[:,2].min(),q[:,2].max(),(np.percentile(q[:,0],5)+np.percentile(q[:,0],95))/2),'|',[kw(x) for x in O[k]['mk']][:3],O[k]['apn'])
