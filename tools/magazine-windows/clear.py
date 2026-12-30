"""A see-through magazine made from a solid one: patch.py's "clear" type.

The body is drawn through a fine screen of dots (alpha test), which shows as smoked plastic and leaves no trails. Inside it go
a shape for each round, along the curve of the body, a follower, and a spring for each number of rounds. All of them are
made from the model's own round, or here.
"""
import math
import struct

SHADER_AT = 4 + 52 + 4 + 16 + 4         # past the name and flags of a shape: its shader reference; the alpha one follows
TEST_FLAGS = 0x12EC                     # NiAlphaProperty: alpha test, keep what is above the threshold


def dds(width, pixels):
    """An uncompressed BGRA texture with one level only, so that the game can't average the dots away."""
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x100F, width, width, width * 4, 0, 0)
    head += struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    return head + struct.pack("<5I", 87, 3, 0, 1, 0) + pixels


def dots(colour, cover, cell=2, width=1024):
    """This share of the dots is solid, the rest are holes."""
    red, green, blue = colour
    solid, hole = bytes((blue, green, red, 255)), bytes((blue, green, red, 0))
    order = ((0, 2), (3, 1))
    lines = []
    for y in range(2):
        line = b"".join((solid if order[y][x] < cover * 4 else hole) * cell for x in range(2))
        lines.append(line * (width // (2 * cell)))
    return dds(width, b"".join(lines[y] * cell for y in range(2)) * (width // (2 * cell)))


def flat(colour, width=16):
    red, green, blue = colour
    return dds(width, bytes((blue, green, red, 255)) * width * width)


def material(source, diffuse, test):
    """A copy of a material file with another diffuse texture, and with or without the alpha test."""
    first = source.index(b".dds\0") if b".dds\0" in source else source.lower().index(b".dds\0")
    start = first
    while start > 0 and 32 <= source[start - 1] < 127:
        start -= 1
    # the four bytes before the text are its length
    length = struct.unpack_from("<I", source, start - 4)[0]
    out = bytearray(source[:start - 4] + struct.pack("<I", len(diffuse) + 1) + diffuse.encode() + b"\0" + source[start + length:])
    out[32] = 0                                                                 # no blending
    out[41], out[42] = 128, 1 if test else 0                                    # the threshold, and the test
    out[43], out[44] = 1, 1                                                     # writes and tests depth
    return bytes(out)


def polyfit(points, degree=2):
    n = degree + 1
    rows = [[sum(z ** (i + j) for z, _ in points) for j in range(n)] + [sum(y * z ** i for z, y in points)] for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            f = rows[j][i] / rows[i][i]
            rows[j] = [a - f * b for a, b in zip(rows[j], rows[i])]
    k = [0.0] * n
    for i in reversed(range(n)):
        k[i] = (rows[i][n] - sum(rows[i][j] * k[j] for j in range(i + 1, n))) / rows[i][i]
    return (lambda z: sum(c * z ** i for i, c in enumerate(k))), (lambda z: sum(i * c * z ** (i - 1) for i, c in enumerate(k) if i))


def back_wall(points):
    """The line of the body's back, from the hindmost point in slices of its height."""
    low, high = min(p[2] for p in points), max(p[2] for p in points)
    slices = []
    for i in range(12):
        z = low + (high - low) * (i + 0.5) / 12
        near = [p[1] for p in points if abs(p[2] - z) < (high - low) / 20]
        if near:
            slices.append((z, min(near)))
    return polyfit(slices)


def place_of(nif, index):
    """A node or shape's own (rotation rows, translation, scale)."""
    block, at = nif.blk[index][1], nif.av(index)
    t = struct.unpack_from("<3f", block, at + 4)
    r = struct.unpack_from("<9f", block, at + 16)
    return [r[0:3], r[3:6], r[6:9]], t, struct.unpack_from("<f", block, at + 52)[0]


def apply(rows, point):
    return tuple(sum(rows[i][j] * point[j] for j in range(3)) for i in range(3))


def placed(nif, index):
    """(rotation rows, translation, scale) of a node or shape in the model as a whole."""
    parents = {k: i for i, (kind, _) in enumerate(nif.blk) if kind.endswith("Node") for k in nif.kids(i) if k >= 0}
    rows, at, scale = place_of(nif, index)
    while index in parents:
        index = parents[index]
        up, moved, size = place_of(nif, index)
        at = tuple(a * size + b for a, b in zip(apply(up, at), moved))
        rows = [[sum(up[i][k] * rows[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        scale *= size
    return rows, at, scale


def move_record(record, turn, spot):
    """A vertex record with half precision points, its place set to `spot` and its normal and tangent turned by `turn`."""
    out = bytearray(record)
    of = lambda b: b / 127.5 - 1
    byte = lambda f: max(0, min(255, round((f + 1) * 127.5)))
    bitangent_x = struct.unpack_from("<e", record, 6)[0]
    normal = turn(tuple(of(b) for b in record[12:15]))
    tangent = turn(tuple(of(b) for b in record[16:19]))
    bitangent = turn((bitangent_x, of(record[15]), of(record[19])))
    struct.pack_into("<4e", out, 0, *spot, bitangent[0])
    out[12:20] = bytes((*map(byte, normal), byte(bitangent[1]), *map(byte, tangent), byte(bitangent[2])))
    return bytes(out)


def turn_x(point, angle):
    x, y, z = point
    c, s = math.cos(angle), math.sin(angle)
    return (x, c * y - s * z, s * y + c * z)


class Builder:
    """Shapes of one vertex layout: halves for the place, then whatever a vertex of the template holds."""

    def __init__(self, nif, shape):
        self.nif, self.shape = nif, shape
        block = bytes(nif.blk[shape.index][1])
        if struct.unpack_from("<Q", block, shape.at)[0] >> 54 & 1:
            raise ValueError(f"{shape.name}: full precision points aren't handled")
        self.head = block[:shape.at + 18]
        start = shape.at + 18
        self.records = [block[start + v * shape.step:start + (v + 1) * shape.step] for v in range(shape.vertices)]

    def block(self, name, records, faces):
        """A new shape block with these vertex records and triangles, and a shader of its own."""
        places = [struct.unpack_from("<3e", r, 0) for r in records]
        ends = [(min(p[i] for p in places), max(p[i] for p in places)) for i in range(3)]
        centre = [(a + b) / 2 for a, b in ends]
        radius = max(math.dist(p, centre) for p in places)
        data = b"".join(records) + b"".join(struct.pack("<3H", *f) for f in faces)
        head = bytearray(self.head)
        # the points are given in the parent node's space, so the shape has no place of its own
        struct.pack_into("<13f", head, self.nif.av(self.shape.index) + 4, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1)
        struct.pack_into("<I", head, 0, self.nif.sid(name))
        struct.pack_into("<IHI", head, self.shape.at + 8, len(faces), len(records), len(data))
        struct.pack_into("<4f", head, self.nif.av(self.shape.index) + 4 + 52 + 4, *centre, radius)
        at = self.nif.av(self.shape.index) + SHADER_AT
        kind, shader = self.nif.blk[struct.unpack_from("<i", head, at)[0]]
        self.nif.blk.append([kind, bytearray(shader)])
        struct.pack_into("<i", head, at, len(self.nif.blk) - 1)
        return ["BSTriShape", head + data]

    def boxes(self, name, boxes):
        """A shape of thin boxes. Each is (centre, half sizes, lean about x)."""
        template = self.records[0]
        records, faces = [], []
        sides = (((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
                 ((0, -1, 0), (1, 0, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0)))
        for centre, half, lean in boxes:
            for normal, u, v in sides:
                first = len(records)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    local = tuple((normal[i] + a * u[i] + b * v[i]) * half[i] for i in range(3))
                    place = tuple(c + d for c, d in zip(centre, turn_x(local, lean)))
                    record = bytearray(template)
                    n, t = turn_x(normal, lean), turn_x(u, lean)
                    bi = turn_x(v, lean)
                    byte = lambda f: max(0, min(255, round((f + 1) * 127.5)))
                    struct.pack_into("<4e", record, 0, *place, bi[0])
                    record[12:20] = bytes((byte(n[0]), byte(n[1]), byte(n[2]), byte(bi[1]), byte(t[0]), byte(t[1]), byte(t[2]), byte(bi[2])))
                    records.append(bytes(record))
                faces += [(first, first + 1, first + 2), (first, first + 2, first + 3)]
        return self.block(name, records, faces)


def stack(at, magazine, back, slope):
    """Where the round of this number sits, from 0 at the top: (x, y, z, lean)."""
    top, step = magazine["top"], magazine["step"]
    z = top - step * at
    lean = math.atan(slope(top)) - math.atan(slope(z))                      # from straight, as the back bends away below
    return (magazine["x"][at % 2], back(z) + magazine["from_back"], z, lean)
