"""Handguards with their barrels, moved so that the top rail and the front of the receiver line up, with the points where the
gun's own muzzle devices, grips, rail devices and front sight go worked out again for the new handguard."""
from furnbuild import *
import cutm
FIDE=re.compile('BarrelFlash|BarrelMuzzle')     # fixed flash hiders of the SR-556
GUARDS=[(MK,'DDM4 9.5 RIS"$','DDM4 9.5'),(MK,'DDM4 12.5 RIS"$','DDM4 12.5'),(MK,'MLOK RAILED 15.0"$','MLOK 15'),(RU,'Noveske','Noveske'),(RU,'SAIGRY$','SAIGRY'),(RU,'Sopmod$','Sopmod'),(RU,'Long$','Long'),(RU,'Light','Light'),
(M1,'KAC RAS','KAC'),(M1,'Skeleton','Skeletonized'),(M1,'14.5','Tac Lite'),(M2,r'\] Standard','MWII'),(M2,'FTAC Recon','FTAC'),(M2,'419MM','EXF')]
# top rail at the front of the receiver: x, y, z and how much the gun is turned to the side
def yaw(p): x0,y0=next((r[0],r[1]) for (g,a),r in RAIL.items() if g==p); t=THREAD[p]; return (t[0]-x0)/(t[1]-y0),x0,y0
START={MK:11.8,RU:11.73,M1:10.5,M2:12.12}
def frame(p):
    k,x0,y0=yaw(p); a=np.arctan(k); c,s=np.cos(a),np.sin(a); y=START[p]
    return np.array([[c,s,0],[-s,c,0],[0,0,1]]),np.array([x0+k*(y-y0),y,TOPR[p]]),1.
TOPR={MK:6.73,RU:6.71,M1:6.29,M2:6.25}
SHORT={MK:'DDM4 9.5 RIS"$',RU:r'\] Standard',M1:r'\] Standard',M2:r'\] Standard'}; LONG={MK:'DDM4 12.5 RIS"$',RU:'Light',M1:r'\] Standard',M2:'FTAC Recon'}
def mesh(m,A=None,skip=None):
    out=[]
    for s in mo(m)[0]:
        if s[3] or not len(s[2]) or(skip and skip.search(s[0])): continue
        v=s[1] if A is None else A[1]+s[1]@A[0].T; out.append(aim.assemble.Shape('g',s[0],v,np.asarray(s[2]),False,''))
    return [out]
from geo2 import line,U,L_,R_,D
def railend(b,z): q=np.concatenate([s.points[np.unique(s.faces)] for s in b[0]]); v=q[abs(q[:,2]-z)<.12]; return float(np.percentile(v[:,1],99.5))
def ridge(b,x,y):
    z=[-30+t[0] for d in np.arange(-1.6,1.7,.2) if (t:=line(b,np.array([x,y+d,-30.]),U))]; return float(min(z)) if z else None
def outer(b,y,z,side):
    x=[(30-t[0] if side>0 else -30+t[0]) for d in np.arange(-3,3.1,1) for h in(-.4,0,.4) if (t:=line(b,np.array([30.*side,y+d,z+h]),L_ if side>0 else R_))]; return (float(max(x)) if side>0 else float(min(x))) if x else None
SEAT=.17      # how deep the M4s' own barrels sit in their muzzle devices
def front(b,p): q=np.concatenate([s.points[np.unique(s.faces)] for s in b[0]]); return float(q[np.hypot(q[:,0]-p[0],q[:,2]-p[2])<.8][:,1].max())
BASEPT={'Thread':'p-muzzle','FgV':'p-modraillower','FgA':'p-modraillower','DevR':None,'DevL':'p-modrailleft','DevU':'p-modrailupper'}
GUARD={}; INFO=[]
# too short for the iron front sight, which is part of the gun's sight models and stays where it is: it would hang in the air
SHORTOFSIGHT={(MK,'Sopmod'),(MK,'Light'),(MK,'KAC'),(M1,'Sopmod'),(M1,'Light'),(M2,'DDM4 9.5'),(M2,'SAIGRY'),(M2,'Sopmod'),(M2,'Light'),(M2,'KAC')}
def host(p):
    k,m,_=part(p,SHORT[p],'barrel'); n=Nif(raw(m)); b=mesh(m); return k,m,n,b
def build_guards():
    for h in(MK,RU,M1,M2):
        hk,hm,hn,hb=host(h); H=frame(h); have={x[1]:x for x in hn.parents()}; end_h=railend(hb,TOPR[h]); th=np.array(THREAD[h]); proj=np.array(have['P-ProjectileNode'][3])
        import collections
        for d,rx,tag in GUARDS:
            if d==h or (h,tag) in SHORTOFSIGHT: continue
            k,m,_=part(d,rx,'barrel'); A=join(H,inv(frame(d))); b=mesh(m,A,FIDE); dn=Nif(open(RAW+m,'rb').read()); dp={x[1]:x for x in dn.parents()}
            end=railend(b,TOPR[h]); dy=end-end_h; bore=THREAD[h][2]
            mz=A[1]+A[0]@(np.array(THREAD[d])+np.array(dp['P-Muzzle'][3])); pt={}
            if h!=RU: mz[1]=min(mz[1],front(b,mz)-SEAT)     # an SR-556 barrel ends under its fixed flash hider, short of the point
            pt['P-Muzzle']=mz-th; pt['P-ProjectileNode']=proj+mz-th
            pt['P-FrontSight']=np.array([0,dy,0.])
            gy=HOSTAT[h,'FgV'][1][1]; r=ridge(b,MID[h],gy); assert r is not None,(h,tag); pt['P-ModRailLower']=np.array([0,0,r-RIDGE[h]])
            sy=HOSTAT[h,'DevR'][1][1] if (h,'DevR') in HOSTAT else 25.; zb=mz[2]
            oR=outer(b,sy+dy,zb,1); oL=outer(b,sy+dy,zb,-1); sd=SIDE.get(h,(2.6,-1.6,zb)); rt=np.array([oR-sd[0],dy,zb-sd[2]]); lf=np.array([oL-(sd[1] or oL),dy,zb-sd[2]])
            pt['P-ModRailRight']=rt; pt['P-ModRailLeft']=lf; pt['P-ModRailUpper']=np.array([0,dy,0.]) if h!=M2 else rt
            n=Nif(open(RAW+m,'rb').read()); assert all(x[0]=='' for x in n.parents()); n.hide(lambda s: bool(FIDE.search(s))); wrap(n,A[1],1.,A[0])
            new=[]; rot=A[0]
            for name,x in have.items():
                if name.startswith('P-IM_'): continue
                assert name in pt,(h,name); new.append(('',name,(1.,0.,0.,0.),tuple(float(v) for v in pt[name]),1.))
            for name,x in have.items():
                if not name.startswith('P-IM_'): continue
                K=name[5:].split('_')[0]; bp=BASEPT[K] or ('p-modrailupper' if h==M2 else 'p-modrailright'); on=next(v for q,v in have.items() if q.lower()==bp); tn=next(v for q,v in pt.items() if q.lower()==bp)
                new.append(('',name,x[2],tuple(float(a-c+e) for a,c,e in zip(x[3],on[3],tn)),x[4]))
            if h==RU:      # its muzzle devices sit over a fixed flash hider, so the new handguard gets one too
                sm=part(RU,'Sopmod$','barrel')[1]; sn=Nif(open(RAW+sm,'rb').read()); ws,ps=places(sn); fi=next(i for i in ps if 'TriShape' in sn.blk[i][0] and 'BarrelFlash' in sn.name(i)); sp=next(x for x in sn.parents() if x[1]=='P-Muzzle')
                grow(n,0,[bring(n,sn,fi,join((np.eye(3),mz-np.array(THREAD[RU])-np.array(sp[3]),1.),ws[fi]))])
            i,=n.find('BSConnectPoint::Parents'); n.blk[i][1]=n.blk[i][1][:4]+struct.pack('<I',0); n.add_parents(new)
            f='meshes/ironman/shared/guards/%s/%s_%s'%(h.replace('.esp',''),d.replace('.esp',''),m.split('/')[-1]); put(f,n,m); long_=mz[1]>th[1]+4; tmpl=part(h,(LONG if long_ else SHORT)[h],'barrel')[0]
            GUARD[h,k]=(f,tmpl); INFO.append((h[:6],O[k]['full'][:28],'long' if long_ else 'short','end %.1f (own %.1f)'%(end,end_h),'muzzle',np.round(mz-th,2).tolist(),'under',round(r,2),'own',RIDGE[h],'R %.2f L %.2f'%(oR,oL),'bore %.2f'%(zb-bore)))
if __name__=='__main__':
    allmodels(); build_guards(); [print(*x) for x in INFO]; print(len(FILES),sum(len(d) for d,_ in FILES.values())/1e6); meshes.write(); pickle.dump((DON,MK12,HOSTAT),open('/tmp/furnmodels.pkl','wb')); pickle.dump(GUARD,open('/tmp/guards.pkl','wb'))
