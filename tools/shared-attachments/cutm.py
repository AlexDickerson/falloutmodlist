from geo import *
import pickle
def cut(m,y):
    """bounding box of the model's section at y"""
    q=[]
    for s in mo(m)[0]:
        if s[3] or not len(s[2]): continue
        t=s[1][np.asarray(s[2])]
        for a,b in((0,1),(1,2),(2,0)):
            A,B=t[:,a],t[:,b]; k=(A[:,1]-y)*(B[:,1]-y)<0; f=((y-A[k,1])/(B[k,1]-A[k,1]))[:,None]; q.append(A[k]+f*(B[k]-A[k]))
    q=np.concatenate(q) if q else np.zeros((0,3)); return q if len(q) else None
if __name__=='__main__':
    T=pickle.load(open('/tmp/furn.pkl','rb')); seen=set()
    for (w,k),v in T.items():
        if v[0]!='stock' or v[1] in seen or v[2]!=['C-Grip']: continue
        seen.add(v[1]); r=[]
        for y in(0,-2,-4,-5.5,-7,-9):
            q=cut(v[1],y); r.append('%4s: %s'%(y,'-' if q is None else 'x%.2f z%.2f..%.2f w%.1f'%((q[:,0].min()+q[:,0].max())/2,q[:,2].min(),q[:,2].max(),np.ptp(q[:,0]))))
        print(w[0][:7],v[1].split('/')[-1][:26].ljust(26),' | '.join(r))
