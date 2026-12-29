import re
s=open('/tmp/bl/w.py').read()
# chamber: ejection port, else front of the cylinder, else the barrel's joint
s=s.replace("cas=p['p-casing'][-1][1] if p['p-casing'] else None","cas=p['p-casing'][-1][1] if p['p-casing'] else chamber(b,p)")
s=s.replace("def length(k,parts):","""def chamber(b,p):
    c=[x.points[:,1].max() for x in b[0] if not x.effect and re.search('cylinder(?!stop|rel)|^CYL|^Chamber',x.name,re.I) and 2<np.ptp(x.points[:,1])<12]
    if c: return np.array([0,min(c),0])
    if any('Cylinder' in x.name for x in b[0]): return np.array([0,4.8,0])   # T6M .357: frame named, cylinder not
    q=[v for l,v in p['p-barrel'] if v[1]>.5]
    return q[-1] if q else None
def length(k,parts):""",1)
open('/tmp/bl/w.py','w').write(s)
