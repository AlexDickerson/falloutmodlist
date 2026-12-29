import struct, sys, zlib, os
def entries(p):
    f=open(p,'rb'); magic,ver,typ,n,nt=struct.unpack('<4sI4sIQ',f.read(24))
    assert typ==b'GNRL'
    recs=[struct.unpack('<I4sIIQIII',f.read(36)) for _ in range(n)]
    f.seek(nt); tab=f.read(); o=0
    for r in recs:
        l,=struct.unpack_from('<H',tab,o); name=tab[o+2:o+2+l].decode('latin1'); o+=2+l
        yield name,f,r[4],r[5],r[6]
