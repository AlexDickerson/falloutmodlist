"""Finds Picatinny rails on a gun from its shape: top teeth 0.70 units (10 mm) apart. rail.top(shapes) -> [(x, y0, y1, z)]"""
import numpy as np
def profile(tris,x,ys,sign=1):
    """highest point of the triangles on the line at this x, for every y"""
    a,b,c=tris[:,0],tris[:,1],tris[:,2]; keep=(tris[:,:,0].min(1)<=x)&(tris[:,:,0].max(1)>=x); t=tris[keep]; out=np.full(len(ys),-99.)
    if not len(t): return out
    a,b,c=t[:,0],t[:,1],t[:,2]; d=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1]); ok=abs(d)>1e-7; a,b,c,d=a[ok],b[ok],c[ok],d[ok]
    y0=np.minimum(np.minimum(a[:,1],b[:,1]),c[:,1]); y1=np.maximum(np.maximum(a[:,1],b[:,1]),c[:,1])
    for i in range(len(a)):
        j=np.searchsorted(ys,y0[i]); k=np.searchsorted(ys,y1[i],'right')
        if k<=j: continue
        y=ys[j:k]; u=((x-a[i,0])*(c[i,1]-a[i,1])-(c[i,0]-a[i,0])*(y-a[i,1]))/d[i]; v=((b[i,0]-a[i,0])*(y-a[i,1])-(x-a[i,0])*(b[i,1]-a[i,1]))/d[i]
        m=(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6); z=a[i,2]+u*(b[i,2]-a[i,2])+v*(c[i,2]-a[i,2]); out[j:k][m]=np.maximum(out[j:k][m],z[m])
    return out
def top(shapes,x,step=.05,pitch=(.62,.86)):
    tris=np.concatenate([s.points[s.faces] for s in shapes if not s.effect and len(s.faces)]); ys=np.arange(tris[:,:,1].min(),tris[:,:,1].max(),step); best=[]
    for dx in(-.35,.35): 
        z=profile(tris,x+dx,ys); w=int(3.5/step); good=np.zeros(len(ys),bool); lev=np.zeros(len(ys)); per=np.zeros(len(ys))
        for i in range(0,len(ys)-w,4):
            q=z[i:i+w]
            if q.min()<-50: continue
            r=q-np.median(q); p=np.ptp(q)
            if not .08<p<.6: continue
            q=q-q.mean(); f=abs(np.fft.rfft(q*np.hanning(w),1024)); fr=np.fft.rfftfreq(1024,step); j=f[(fr>.5)].argmax()+np.searchsorted(fr,.5,'right'); P=1/fr[j]
            if pitch[0]<P<pitch[1] and f[j]>.12*w*p*.5: good[i:i+w]=True; lev[i:i+w]=np.percentile(z[i:i+w],85); per[i:i+w]=P
        best.append((good,lev,per))
    g=best[0][0]&best[1][0]; out=[]; i=0
    while i<len(g):
        if g[i]:
            j=i
            while j<len(g) and g[j] and abs(best[0][1][j]-best[0][1][i])<.15: j+=1
            if (j-i)*step>2.5: out.append((round(float(ys[i]),1),round(float(ys[j-1]),1),round(float(np.median(best[0][1][i:j])),2),round(float(np.median(best[0][2][i:j])),2)))
            i=j
        else: i+=1
    return out
