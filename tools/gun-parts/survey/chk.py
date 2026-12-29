from w import *
DF,A,B,J=pickle.load(open('Z.pkl','rb'))
r=[]
for (k,m),v in B.items():
    if v in(None,'nomodel') or v[0] is None: continue
    t=(M[m]['full'] or '')
    q=re.search(r'(\d+(?:\.\d+)?)\s*(?:"|”|\'\'|in\b|inch)',t)
    if q and 2<float(q[1])<32: r.append((float(q[1])*2.54,v[0],t,DF[k][0]['n'],k[0],DF[k][0]['f']))
x=np.array([a[0] for a in r]);y=np.array([a[1] for a in r]);print(len(r),np.corrcoef(x,y)[0,1],np.polyfit(x,y,1))
res=y-x;print(np.percentile(res,[5,10,25,50,75,90,95]).round(1),(abs(res-np.median(res))<8).mean())
for a in sorted(r,key=lambda a:a[1]-a[0])[:12]+sorted(r,key=lambda a:a[1]-a[0])[-12:]: print([a[0].__round__(1),round(float(a[1]),1)]+list(a[2:]))
# spread within caliber
c=collections.defaultdict(list)
for k,v in A.items():
    if v and v[0] and v[0]>5:c[DF[k][0]['a']].append(v[0])
for a,v in sorted(c.items(),key=lambda t:-len(t[1]))[:12]: print(a,len(v),np.percentile(v,[0,25,50,75,100]).round())
un=set();ok=set()
for (k,m),v in B.items(): (ok if v not in(None,'nomodel') and v[0] and v[0]>5 else un).add(m)
print('parts measured',len(ok),'only unmeasured',len(un-ok)); 
g=[k for k in DF if A[k] and A[k][0] and A[k][0]>5]; print('guns measured',len(g),'of',len(DF))
print(collections.Counter(DF[k][0]['f'] for k in DF if k not in g), [DF[k][0]['n'] for k in DF if k not in g][:60])
