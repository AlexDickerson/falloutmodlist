"""Read and write version 1 and 2 BGSM material files (layout from ousnius/Material-Editor)."""
import struct
F=[('magic','4s'),('version','I'),('tile','I'),('uo','f'),('vo','f'),('us','f'),('vs','f'),('alpha','f'),('bm0','B'),('bm1','I'),('bm2','I'),('aref','B'),('atest','?'),
('zw','?'),('zt','?'),('ssr','?'),('wssr','?'),('decal','?'),('two','?'),('dnf','?'),('nonocc','?'),('refr','?'),('refrf','?'),('refrp','f'),('env','?'),('envs','f'),('palette','?'),
('diffuse','s'),('normal','s'),('spec_tex','s'),('greyscale','s'),('envmap','s'),('glow','s'),('inner','s'),('wrinkles','s'),('displacement','s'),
('edalpha','?'),('rim','?'),('rimp','f'),('backp','f'),('sss','?'),('sssr','f'),('spec_on','?'),('spec_color','12s'),('spec_mult','f'),('smooth','f'),('fresnel','f'),
('w1','f'),('w2','f'),('w3','f'),('wenv','f'),('wf','f'),('wm','f'),('root','s'),('aniso','?'),('emit','?'),('emit_color','opt'),('emit_mult','f'),('msn','?'),('extem','?'),
('back','?'),('recv','?'),('hide','?'),('cast','?'),('dissolve','?'),('assume','?'),('glowmap','?'),('envwin','?'),('enveye','?'),('hair','?'),('hair_color','12s'),
('tree','?'),('facegen','?'),('skin','?'),('tess','?'),('d1','f'),('d2','f'),('d3','f'),('d4','f'),('d5','f'),('palette_scale','f'),('skew','?')]
def read(b):
    p=0; m={}
    for k,t in F:
        if t=='s':
            n=struct.unpack_from('<I',b,p)[0]; m[k]=b[p+4:p+4+n]; p+=4+n
        elif t=='opt':
            if m['emit']: m[k]=b[p:p+12]; p+=12
        else: m[k]=struct.unpack_from('<'+t,b,p)[0]; p+=struct.calcsize('<'+t)
    assert m['version'] in (1,2) and p==len(b),(p,len(b))
    return m
def write(m):
    out=b''
    for k,t in F:
        if t=='s': out+=struct.pack('<I',len(m[k]))+m[k]
        elif t=='opt':
            if m['emit']: out+=m[k]
        else: out+=struct.pack('<'+t,m[k])
    return out
