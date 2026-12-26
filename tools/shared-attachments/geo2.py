from geo import *
U,D,L_,R_,F_=[np.array(v,float) for v in((0,0,1),(0,0,-1),(-1,0,0),(1,0,0),(0,1,0))]
def cx(w): 
    g=w[0]; return next((r[0] for (p,a),r in RAIL.items() if p==g),THREAD.get(g,(.27,0,0))[0])
if __name__=='__main__':
    for p in HOSTP:
        w=reps(p)[0]; b=built(w,('lower','side','upper')); x=cx(w); print('==',p,'cx',x)
        print('  under rail z',{y:[round(float(-30+t[0]),2) if (t:=line(b,np.array([x,y,-30.]),U)) else None][0] for y in(14,16,18,20,22,24,26,28)})
        print('  top z       ',{y:[round(float(30-t[0]),2) if (t:=line(b,np.array([x,y,30.]),D)) else None][0] for y in(6,10,14,18,20,22,24,26,28)})
        z=THREAD.get(p,(0,0,4.4))[2] or 4.4
        print('  right x     ',{y:[round(float(30-t[0]),2) if (t:=line(b,np.array([30.,y,z]),L_)) else None][0] for y in(14,18,22,24,26,28,30)})
        print('  left x      ',{y:[round(float(-30+t[0]),2) if (t:=line(b,np.array([-30.,y,z]),R_)) else None][0] for y in(14,18,22,24,26,28,30)})
        print('  grip seat z ',{y:[round(float(-30+t[0]),2) if (t:=line(built(w,('pistol',)),np.array([x,y,-30.]),U)) else None][0] for y in(-3,-2,-1,0,1)})
        q=np.concatenate([s.points for s in built(w,('stock',))[0] if not s.effect]); print('  rear of gun without stock y',round(float(q[:,1].min()),2), 'rear at tube', [round(float(-60+t[0]),2) if (t:=line(built(w,('stock',)),np.array([x,-60.,zz]),F_)) else None for zz in(3.5,4,4.4,5)])
