from plan_ import *
def top(shapes,per=20,y0=-6,y1=16):
    t,ids,k=draw.soup(shapes); w,h=int((y1-y0)*per),8*per
    p=np.stack([(t[...,1]-y0)*per,(t[...,0]+4)*per,-t[...,2]],-1)
    a,n,z=draw.raster(p,ids,w,h,np.ones(len(t))); return -z,per,y0
def rail(shapes,**k):
    z,per,y0=top(shapes,**k); band=z.copy(); band[band<-100]=np.nan
    r=np.nanmax(np.where(np.isnan(band),-99,band)[3*per:6*per+per//2],0)   # x -1..2.5
    h=Counter(np.round(r[r>-50]*20)/20).most_common(4)
    zt=max(a for a,b in h if b>25) if any(b>25 for a,b in h) else h[0][0]
    m=np.abs(z-zt)<.06; xs=np.nonzero(m)[0]; ys=np.nonzero(m)[1]
    return zt,(xs.min()+xs.max()+1)/2/per-4,(ys.min()/per+y0,ys.max()/per+y0),h
if __name__=='__main__':
    for w in HOSTS+[x for x in AG if x[0].startswith('escape')]:
        d=default(w); s=[x for x in asm(w,d)[0] if x.part!='base' and not x.effect and cat(O[x.part]['apn']) is None and not re.search('Grip|Stock|Rail|Irons|FrontSight',O[x.part]['apn'])]
        only=[x for x in s if 'eceiver' in O[x.part]['apn'] or 'Upper' in O[x.part]['apn'] or 'StockAtt' in O[x.part]['apn']]
        try: r=rail(only)
        except Exception as e: print(w,'fail',e); continue
        print(W[w]['full'].ljust(16),w[0][:24].ljust(24),'rail z %.2f x %.2f y %.1f..%.1f'%(r[0],r[1],*r[2]),[(float(a),b) for a,b in r[3]])
