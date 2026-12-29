"""What the player sees along the shared sights, with the numbers read back from the finished plugin. Also the leftover error."""
import sys; PART=int(sys.argv[1]); OF=int(sys.argv[2])
from aksheet import *
import ap,struct,offs
from offs import zoom,stand,center
from sheet import eyepic
fl_,ms,rs=ap.rd('/tmp/moda/IronManSharedAK.esp'); LIST,SKIP,AIM=pickle.load(open('/tmp/aklist.pkl','rb')); rec={fid&0xffffff:dd for t,fid,f,raw,dd in rs if t=='OMOD'}
def middle(sh):
    g=[q for q in sh if q.part=='X' and q.name.startswith('MP9_red_dot_Glass')]; return (g[0].points.min(0)+g[0].points.max(0))/2 if g else center(sh,'X')[0]
L=[l for l in LIST if l[1] in('Side','Top')]; W_=[l for l in L][PART::OF]; pics=[]
for g,kind,i,full,model,own,dk in W_:
    w=AK[g]; D=first(rec[i])['DATA']; n,=struct.unpack_from('<I',D,4); pr=[struct.unpack_from('<B3xB3xH2xff',D,len(D)-24*n+24*j) for j in range(n)]
    ps=dfl(w,own); fov,off,at,nz=zoom(w,ps); off=np.array(off)
    for t,fn,p,a,b_ in pr:
        if p in(70,71,72): off[p-70]=a if fn==0 else off[p-70]+a
        if p==49: fov=a if fn==0 else fov+fov*a if fn==1 else fov+a
    s=stand(w,[x for x in ps+[own] if O[x]['model']],'sighted'); b=bld(w,own,[('X',model)],nm); c=middle(b[0]); v=s[0]@c+s[1]-off; print(g,full,'eye to mark',np.round(v,2).tolist(),'zoom',round(fov,2),'OFF' if abs(v[0])>.06 or abs(v[2]-.03)>.06 else '')
    pics.append((g+' '+full,eyepic(b[0],s,off,max(fov,1.),300,170)))
im=Image.new('RGB',(5*304,-(-len(pics)//5)*174)); d=ImageDraw.Draw(im)
for j,(t,p) in enumerate(pics): im.paste(Image.fromarray(p),(j%5*304,j//5*174)); d.text((j%5*304+3,j//5*174+2),t,fill='yellow')
im.save('/tmp/ae_%d.png'%PART)
