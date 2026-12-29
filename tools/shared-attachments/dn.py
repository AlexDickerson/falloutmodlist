from li import *
PN={}
D={'escape from boston - kac sr-25.esp':['Holosun AEMS','EXPS3-0 - B','XPS3-2 - B','Romeo 8T','UH-1','ELCAN SpecterDR','HAMR','BRAVO4'],
'mk18.esp':['ACOG','SpecterDR','CQBSS','CompM4S','T-1 M2','C-More','Delta Point','EOTech 552','Romeo 3XL'],
'aac_honeybadger.esp':['"MRO" w/ Riser','ACRO','"SRO" w/ Riser','OKP-7'],
'mwiistango25.esp':['HoloTherm','Thermo-Optic X9','Hybrid Firepoint','Schlager 4x','Kazan-Holo'],
'escape from boston - msbs grot b.esp':['Kobra','SRS-02','HE510C']}
def show(k):
    o=O[k]; p=o['p']; r=o['r']; out=[]
    for x,q in zip(o['pr'],r['pr']):
        vt,fn,pid,i1,i2,f1,f2,st=x
        if vt in(4,6):
            t=key(p,i1); nm=next((ed(T,t) for T in db if t in db[T]),str(t)); out.append(f'{pid}/{fn}:{nm}'+(f'={f2:g}' if vt==6 else f'={i2}'))
        else: out.append(f'{pid}/{fn}:'+(f'{f1:g}' if vt==1 else f'{i1}'))
    return ' '.join(out)
if __name__=='__main__':
    for p,ns in D.items():
        for n in ns:
            for (t,m),v in P.items():
                if t=='sight' and v[0][0][0]==p and n in O[v[0][1]]['full']:
                    k=v[0][1]; print(p[:12],O[k]['full'],O[k]['ed'],'| slots',[kw(s) for s in O[k]['slots']],'|',show(k),'| misc',O[k]['lnam'] and ed('MISC',O[k]['lnam']))
    for (t,m),v in P.items():
        if t in('muzzle','mag') and v[0][0][0] in('escape from boston - msbs grot b.esp','tactical acr.esp','mk18.esp','escape from boston - kac sr-25.esp'): k=v[0][1]; print(t,v[0][0][0][:22],O[k]['full'],'|',show(k)[:330])
    print(Counter((tuple(kw(key(p_,s)) if 0 else 0 for p_ in ()),) for s in ()))
