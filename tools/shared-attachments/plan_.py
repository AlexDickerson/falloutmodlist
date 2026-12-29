from dn import *
HOSTP=['mk18.esp','ru556.esp','mw1mike4.esp','mwiim4.esp','mwr_m4a1.esp','wzxm4.esp','aac_honeybadger.esp','combinedarmsexpack.esp','bo24coslo.esp','mwiistango25.esp','tactical acr.esp','mwiiiacharlie.esp']
HOSTS=[w for w in AG if w[0] in HOSTP]
EXTRA=set(open('/mnt/project-files/shared-attachments/raw2.txt').read().split())-{'meshes/warfightersworkshop/mwiistango25/v10/body.nif'}  # unique receivers and barrels
def modelsof(w,pt):  # models of parts that provide connect point pt, on kept or default parts
    out=defaultdict(list)
    for k in FIT[w]:
        if O[k]['model'] and (k in C or mp(O[k]['model']) in EXTRA or any(k in b['inc'] for x in W if W[x]['kw']&set(O[k]['mk']) for b in W[x]['ob'])):
            y=mo(mp(O[k]['model']))
            if y and any(p[1].lower()==pt for p in y[1]): out[mp(O[k]['model'])].append(k)
    return out
SD=[]
for p,ns in D.items():
    for n in ns:
        for (t,m),v in P.items():
            if t=='sight' and v[0][0][0]==p and n in O[v[0][1]]['full']: SD.append((v[0][1],m))
MZ=[('tactical acr.esp',n) for n in('AAC 762 SDN-6','Saker 556','SOCOM-556 RC2','51T','Fortis RED MOD 2','SF3P')]+[('mk18.esp',n) for n in('Suppressor AAC 5.56 w/ Cover Digital','Suppressor KAC')]+[('escape from boston - msbs grot b.esp',n) for n in('NT-4','M4SD-K','Hybrid 46','Ultra 5','KX3','VP-09','Warden','QDC 3-Prong')]
MG=[('tactical acr.esp',n) for n in('PMAG - Black (ER)','EMAG - Black (ER)','L5 30rnd Magazine - Black (ER)','STANAG 30rnd Magazine (ER)')]+[('escape from boston - msbs grot b.esp',n) for n in('PMAG 20','Surefire 60','Daniel Defense 32','HK Gen II','HK STANAG','Battlemag')]
def pick(t,L): return [(v[0][1],m) for p,n in L for (tt,m),v in P.items() if tt==t and v[0][0][0]==p and n in O[v[0][1]]['full'] and 'Adapter' not in O[v[0][1]]['full']]
ZD,GD=pick('muzzle',MZ),pick('mag',MG)
if __name__=='__main__':
    print(len(HOSTS),len(SD),len(ZD),len(GD)); need=set(m for _,m in SD+ZD+GD); 
    for w in HOSTS:
        a,b,c=modelsof(w,'p-scope'),modelsof(w,'p-muzzle'),modelsof(w,'p-brake')
        mags={mp(O[k]['model']) for k in FIT[w] if k in C and cat(O[k]['apn'])=='mag' and O[k]['model']}
        print(W[w]['full'],w[0],'scope models',len(a),'muzzle models',len(b),len(c),'mags',len(mags)); need|=set(a)|set(b)|set(c)|mags
    print(len(need)); open('/mnt/project-files/shared-attachments/raw.txt','w',newline='\n').write('\n'.join(sorted(need)))
