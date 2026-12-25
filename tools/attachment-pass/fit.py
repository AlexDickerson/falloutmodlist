from ap import *
# reachable parts per weapon
byap=defaultdict(list)
for k,o in O.items():
    if o['mk']: byap[o['ap']].append(k)
FIT={}
for w,x in W.items():
    if x['anim'] not in(9,): continue
    S_=set(x['slots']);todo=list(S_);got=set();extra=set()
    for ob in x['ob']: extra|=set(ob['inc'])
    def add(k):
        if k in got:return
        got.add(k)
        for s in O[k]['slots']:
            if s not in S_: S_.add(s);todo.append(s)
        for i in O[k]['inc']:
            if i in O: add(i)
    for k in extra:
        if k in O: add(k)
    while todo:
        s=todo.pop()
        for k in byap[s]:
            if any(m in x['kw'] for m in O[k]['mk']): add(k)
    FIT[w]=got
GUNS={w for w in FIT if not any(z in W[w]['ed'] for z in('NonPlayable','VRWork','Turret','Vertibird'))}
FW=defaultdict(set)
for w in GUNS:
    for k in FIT[w]:FW[k].add(w)
