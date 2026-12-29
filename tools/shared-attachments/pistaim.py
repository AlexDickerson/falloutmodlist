"""Where each shared sight's reticle ends up, and the shift that puts it on the line of sight."""
from pistsheet import *
def solve(h,i,verbose=False):
    w=WN[h]; o=own(h,'Sight')[0]; ps=[x for x,_ in slotparts(w,O[o]['ap'])]; nomodel=[x for x in dflt(w) if not O[x]['model'] and O[x]['ap']!=O[o]['ap']]
    parts=ps+nomodel+[o]; s=stand(w,parts,'sighted')
    if not s: return None
    fov,off,at,nz=zoom(w,parts)
    m=mp(O[o]['model']) if i is None else DON['Sight'][i][2]
    b=aim.assemble.build(nm,base(w),slotparts(w,O[o]['ap'])+[('X',m)]); 
    try: c,n=center(b[0],'X')
    except Exception: return ('no reticle',s[2],off,fov)
    return s[0]@c+s[1]-off,s[2],off,fov,n
if __name__=='__main__':
    for h in H:
        z=solve(h,None); print(h,W[WN[h]]['full'],O[own(h,'Sight')[0]]['full'],'own',np.round(z[0],2) if z and not isinstance(z[0],str) else z and z[0],'fov',z and z[3],'off',z and np.round(z[2],2),z and z[1][-40:],z and z[4:])
        print('      ',[np.round(solve(h,i)[0],2).tolist() if z else None for i in(0,6,12)])
