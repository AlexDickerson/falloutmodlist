from m import *
R=pickle.load(open('R.pkl','rb'))
real={'M4A1':36.8,'Mk 18':26.2,'M16A1':50.8,'M16A2':50.8,'CAR-15':25.4,'Colt Commando':29.2,'Colt 723':36.8,'SR-25':50.8,'Mk 12':45.7,'AKM':41.5,'AK-47':41.5,'AK-74M':41.5,'AK-103':41.5,'AK-12':41.5,'RPK':59,'AS Val':20,'HK MP5':22.5,'HK MP5K':11.5,'HK UMP':20,'HK MP7':18,'HK MP9':13,'HK G36':48,'FAMAS':48.8,'Steyr AUG':50.8,'Steyr AUG A1':50.8,'FN SCAR':36.8,'Beretta M9':12.5,'Glock 19':10.2,'M1911':12.7,'Browning Hi-Power':11.9,'SIG Sauer P320':12,'SPAS-12':54.6,'AA-12':45.7,'FN FAL':53.3,'Mosin-Nagant':73,'M1 Garand':61,'TT-33 Tokarev':11.6,'Desert Eagle':15.2,'MAC-10':14.6,'FN P90':26.4,'Lee-Enfield':64,'AAC Honey Badger':17.8,'SVD':62,'Thompson':26.7,'PP-19 Bizon':23}
e=[]
for k in sorted(R,key=lambda k:G[k][0]):
    p=R[k]; z=p.get('p-muzzle',p.get('p-projectilenode')); 
    if z is None: continue
    n=G[k][0]
    if n in real:
        c=p.get('p-casing'); a=lambda q:round((z-p[q])[1]*1.43,1) if q in p else None
        print('%-20s %-24s real %5.1f casing %s mag %s receiver %s barrel %s proj %s'%(n,k[0][:24],real[n],a('p-casing'),a('p-mag'),a('p-receiver'),a('p-barrel'),round((p.get('p-projectilenode',z)-z)[1]*1.43,1)))
print(len(R),sum(('p-muzzle' in p or 'p-projectilenode' in p) for p in R.values()),sum(('p-muzzle' in p or 'p-projectilenode' in p) and 'p-casing' in p for p in R.values()))
print([ (G[k][0],k[0]) for k,p in R.items() if not('p-muzzle' in p or 'p-projectilenode' in p)][:30])
