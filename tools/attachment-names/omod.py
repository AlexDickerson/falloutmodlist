from lib import *
def parse(dd):
    s=subs(dd); d=[v for t,v in s if t==b'DATA'][0]
    ic,pc=struct.unpack_from('<II',d,0);b1,b2=d[8],d[9];ft=d[10:14];mr,lo=d[14],d[15]
    ap,=struct.unpack_from('<I',d,16);n,=struct.unpack_from('<I',d,20);i=24
    slots=struct.unpack_from('<%dI'%n,d,i);i+=4*n
    k,=struct.unpack_from('<I',d,i);i+=4;items=d[i:i+8*k];i+=8*k
    inc=[struct.unpack_from('<IBBB',d,i+7*j) for j in range(ic)];i+=7*ic
    pr=[d[i+24*j:i+24*j+24] for j in range(pc)];po=i;i+=24*pc
    return dict(s=s,d=d,ft=ft,ap=ap,slots=slots,inc=inc,pr=pr,po=po,ok=(i==len(d)),pc=pc,k=k)
def prop(p):
    vt=p[0];fn=p[4];pid,=struct.unpack_from('<H',p,8)
    v1i,v2i=struct.unpack_from('<II',p,12);v1f,v2f=struct.unpack_from('<ff',p,12);st,=struct.unpack_from('<f',p,20)
    return vt,fn,pid,v1i,v2i,v1f,v2f,st
