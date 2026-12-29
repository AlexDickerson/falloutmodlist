"""Which magazine of each gun lends its skeleton, by the rounds of its reload."""
from recs import *
from shared import *
HOSTMAG={('aac_honeybadger.esp',30):179,('aac_honeybadger.esp',40):131,('aac_honeybadger.esp',20):4003,('bo24coslo.esp',30):2057,
('combinedarmsexpack.esp',30):7960,('combinedarmsexpack.esp',20):7959,('mw1mike4.esp',30):448,('mwiiiacharlie.esp',30):13,('mwiiiacharlie.esp',40):250,('mwiiiacharlie.esp',20):252,
('mwiim4.esp',30):13,('ru556.esp',30):2073,('ru556.esp',40):2223,('ru556.esp',20):2218,('wzxm4.esp',30):13,('wzxm4.esp',40):371,('wzxm4.esp',20):412}
for (g,n),i in list(HOSTMAG.items()):
    if i is None: HOSTMAG[g,n]=next(k for k in FIT[reps(g)[0]] if cat(O[k]['apn'])=='mag' and O[k]['full'].endswith('Standard') and O[k]['model'])
    else: HOSTMAG[g,n]=(g,i)
if __name__=='__main__':
    l=sorted({mp(O[k]['model']) for k in HOSTMAG.values()}); print(len(l)); open('/mnt/project-files/shared-attachments/raw3.txt','w',newline='\n').write('\n'.join(l)); print([m for m in l if os.path.exists('/tmp/raw/'+m)] if 'os' in globals() else '')
    for h,k in HOSTMAG.items():
        m=mp(O[k]['model']); y=mo(m); print('==',h,O[k]['full'],m.split('/')[-1],k in C,None if y is None else '')
        if y is None: continue
        for s in y[0]:
            p=s[1]; print('    ',s[0],len(p),'x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f'%(p[:,0].min(),p[:,0].max(),p[:,1].min(),p[:,1].max(),p[:,2].min(),p[:,2].max()),'EFFECT' if s[3] else '')
