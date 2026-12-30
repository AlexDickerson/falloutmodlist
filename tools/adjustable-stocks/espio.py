import os,struct,sys,zlib,glob
P=os.environ.get('ADJ_PLUGINS','../_live-plugins')   # a copy of the installed list's plugins and load order
def records(path,want):
    d=open(path,'rb').read()
    def walk(p,e):
        while p<e:
            t=d[p:p+4]; n=struct.unpack_from('<I',d,p+4)[0]
            if t==b'GRUP':
                lab=d[p+8:p+12]; typ=struct.unpack_from('<I',d,p+12)[0]
                if typ!=0 or lab.decode('latin1') in want: yield from walk(p+24,p+n)
                p+=n; continue
            fl,fid=struct.unpack_from('<II',d,p+8); body=d[p+24:p+24+n]
            if fl&0x40000: body=zlib.decompress(body[4:])
            if t.decode('latin1') in want: yield t.decode(),fid,fl,body
            p+=24+n
    hl=struct.unpack_from('<I',d,4)[0]
    yield from walk(24+hl,len(d))
def header(path):
    d=open(path,'rb').read(65536); n=struct.unpack_from('<I',d,4)[0]; fl=struct.unpack_from('<I',d,8)[0]
    return fl,[v.rstrip(b'\0').decode('latin1') for t,v in subs(d[24:24+n]) if t=='MAST']
def subs(b):
    p=0; big=None
    while p<len(b):
        t=b[p:p+4].decode('latin1'); n=struct.unpack_from('<H',b,p+4)[0]
        if big is not None: n=big; big=None
        v=b[p+6:p+6+n]; p+=6+n
        if t=='XXXX': big=struct.unpack('<I',v)[0]; continue
        yield t,v
