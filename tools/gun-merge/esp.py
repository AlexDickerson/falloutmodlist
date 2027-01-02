"""Read and write Fallout 4 plugins, keeping every record byte for byte."""
import struct, zlib, collections

class Rec:
    __slots__ = ('sig', 'flags', 'fid', 'vc', 'raw', 'path', '_data', 'unpacked')
    def __init__(s, sig, flags, fid, vc, raw, path):
        s.sig, s.flags, s.fid, s.vc, s.raw, s.path, s._data = sig, flags, fid, vc, raw, path, None
    @property
    def data(s):
        """Field bytes, unpacked when the record is compressed."""
        if s._data is None:
            s._data = zlib.decompress(s.raw[4:]) if s.flags & 0x40000 and s.raw else s.raw
        return s._data
    def fields(s):
        return list(fields(s.data))
    def get(s, sig):
        for k, v in fields(s.data):
            if k == sig: return v
    @property
    def edid(s):
        v = s.get(b'EDID')
        return v.rstrip(b'\0').decode('cp1252', 'replace') if v else ''

def fields(d):
    i, n, big = 0, len(d), None
    while i < n:
        k = d[i:i+4]; z = struct.unpack_from('<H', d, i+4)[0]; i += 6
        if k == b'XXXX':
            big = struct.unpack_from('<I', d, i)[0]; i += z; continue
        if big is not None: z, big = big, None
        yield k, d[i:i+z]; i += z

def pack_fields(fs):
    o = bytearray()
    for k, v in fs:
        if len(v) > 0xffff:
            o += b'XXXX\x04\0' + struct.pack('<I', len(v)) + k + b'\0\0' + v
        else:
            o += k + struct.pack('<H', len(v)) + v
    return bytes(o)

class Plugin:
    def __init__(s, path, name=None):
        s.name = name or path.replace('\\', '/').rsplit('/', 1)[-1]
        b = open(path, 'rb').read()
        size, s.flags = struct.unpack_from('<II', b, 4)
        s.tes4 = b[24:24+size]
        s.header = b[:24]
        s.masters = [v.rstrip(b'\0').decode('cp1252') for k, v in fields(s.tes4) if k == b'MAST']
        s.recs = []
        s._walk(b, 24+size, len(b), ())
        s.light = bool(s.flags & 0x200) or s.name.lower().endswith('.esl')
    def _walk(s, b, i, end, path):
        while i < end:
            sig, size, fl, fid, vc = struct.unpack_from('<4sIIIQ', b, i)
            if sig == b'GRUP':
                # size includes the header; fl = label, fid = group type
                s._walk(b, i+24, i+size, path + ((fl, fid),)); i += size
            else:
                s.recs.append(Rec(sig, fl, fid, vc, b[i+24:i+24+size], path)); i += 24+size
    def owner(s, fid):
        """(plugin in lower case, object number) of a raw form number."""
        m = fid >> 24
        return ((s.masters[m] if m < len(s.masters) else s.name).lower(), fid & 0xffffff)
