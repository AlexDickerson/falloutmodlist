import struct,zlib,os,sys,pickle
DIR='slim'
def order():
    files={f.lower():DIR+'/'+f for f in os.listdir(DIR) if f.lower().endswith(('.esp','.esm','.esl'))}
    act=[l.strip()[1:] for l in open(DIR+'/plugins.txt',encoding='utf-8-sig') if l.startswith('*')]
    lo=[l.strip() for l in open(DIR+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and not l.startswith('#')]
    a={x.lower() for x in act}
    base=['fallout4.esm','dlcrobot.esm','dlcworkshop01.esm','dlccoast.esm','dlcworkshop02.esm','dlcworkshop03.esm','dlcnukaworld.esm']
    res=[x for x in lo if x.lower() in a or x.lower() in base]
    miss=[x for x in res if x.lower() not in files]
    return [x for x in res if x.lower() in files],files,miss
def subs(d):
    i=0;out=[];big=None
    while i<len(d):
        t=d[i:i+4];n=struct.unpack_from('<H',d,i+4)[0];i+=6
        if t==b'XXXX': big=struct.unpack_from('<I',d,i)[0];i+=n;continue
        if big is not None:n=big;big=None
        out.append((t,d[i:i+n]));i+=n
    return out
def read(path,want):
    recs=[]
    with open(path,'rb') as f:
        h=f.read(24);sz,fl=struct.unpack_from('<II',h,4);hd=subs(f.read(sz))
        masters=[v.rstrip(b'\0').decode('cp1252') for t,v in hd if t==b'MAST']
        end=os.fstat(f.fileno()).st_size
        while f.tell()<end:
            g=f.read(24)
            if len(g)<24:break
            gs=struct.unpack_from('<I',g,4)[0];lab=g[8:12]
            if lab not in want: f.seek(gs-24,1);continue
            b=f.read(gs-24);i=0
            while i<len(b):
                t=b[i:i+4];s,flg,fid=struct.unpack_from('<III',b,i+4)
                assert t==lab,(path,t,lab)
                raw=b[i:i+24];dd=b[i+24:i+24+s];i+=24+s
                if flg&0x40000: dd=zlib.decompress(dd[4:])
                recs.append((t.decode(),fid,flg,raw,dd))
    return fl,masters,recs
