"""Prepares a magazine model for the Magazine Windows plugin, and writes the plugin's data file.

python patch.py --models <folder that holds meshes/...> --out <mod folder to write>

For each magazine in magazines.json: the one shape of the rounds is split into a shape for each round that the window or the
top of the magazine can show, so that the plugin can hide them one by one. The rounds between those are one shape, and the
ones past what the magazine holds are left out. No vertex moves.

The models belong to their authors. Keep them and the output out of the repository.
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared-attachments"))
from nifio import Nif  # noqa: E402

DATA = "F4SE/Plugins/IronMan_MagazineWindows.txt"


class Shape:
    """The geometry of a BSTriShape or BSSubIndexTriShape block."""

    def __init__(self, nif, index):
        self.nif, self.index = nif, index
        data = bytes(nif.blk[index][1])
        self.at = nif.av(index) + 4 + 52 + 4 + 16 + 12      # flags, place, collision, bounds, links
        desc, self.triangles, self.vertices, size = struct.unpack_from("<QIHI", data, self.at)
        self.step = (desc & 0xF) * 4
        if desc >> 50 & 1:
            raise ValueError(f"{self.name}: skinned shapes aren't handled")
        if not size or size != self.step * self.vertices + 6 * self.triangles:
            raise ValueError(f"{self.name}: unexpected size of its data")
        start = self.at + 18
        full = desc >> 54 & 1
        self.points = [struct.unpack_from("<3f" if full else "<3e", data, start + v * self.step) for v in range(self.vertices)]
        self.faces_at = start + self.step * self.vertices
        self.faces = [struct.unpack_from("<3H", data, self.faces_at + 6 * t) for t in range(self.triangles)]

    @property
    def name(self):
        return self.nif.name(self.index)


def pieces(shape):
    """Its connected pieces as lists of triangle numbers. Vertices at the same place count as one."""
    ids = {}
    of = [ids.setdefault(tuple(round(c, 3) for c in p), len(ids)) for p in shape.points]
    parent = list(range(len(ids)))

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b, c in shape.faces:
        parent[root(of[b])] = root(of[a])
        parent[root(of[c])] = root(of[a])
    found = {}
    for t, face in enumerate(shape.faces):
        found.setdefault(root(of[face[0]]), []).append(t)
    return list(found.values())


def middle(shape, triangles):
    used = {v for t in triangles for v in shape.faces[t]}
    return [(min(shape.points[v][i] for v in used) + max(shape.points[v][i] for v in used)) / 2 for i in range(3)]


def rounds(shape):
    """[(triangles of one round, where its case is)] from the top of the stack down. A round is a case and a bullet."""
    found = sorted(((middle(shape, p), p) for p in pieces(shape)), key=lambda x: -x[0][2])
    cases = [(m, p) for m, p in found if len(p) == max(len(q) for _, q in found)]
    bullets = [(m, p) for m, p in found if len(p) != len(cases[0][1])]
    if len(cases) != len(bullets):
        raise ValueError(f"{len(cases)} cases and {len(bullets)} bullets")
    out = []
    for (at, case), (tip, bullet) in zip(cases, bullets):
        if abs(at[2] - tip[2]) > 0.6 or abs(at[0] - tip[0]) > 0.1:      # the bullet points forward, a little up or down
            raise ValueError(f"a case at {at} has no bullet next to it")
        out.append((case + bullet, at))
    if len({len(t) for t, _ in out}) != 1:
        raise ValueError("the rounds don't all have the same number of triangles")
    return out


def fit(z, y, at, degree=3):
    """A polynomial y(z) through the stack, its value and slope at `at`."""
    n = degree + 1
    rows = [[sum(a ** (i + j) for a in z) for j in range(n)] + [sum(b * a ** i for a, b in zip(z, y))] for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            f = rows[j][i] / rows[i][i]
            rows[j] = [a - f * b for a, b in zip(rows[j], rows[i])]
    k = [0.0] * n
    for i in reversed(range(n)):
        k[i] = (rows[i][n] - sum(rows[i][j] * k[j] for j in range(i + 1, n))) / rows[i][i]
    return sum(c * at ** i for i, c in enumerate(k)), sum(i * c * at ** (i - 1) for i, c in enumerate(k) if i)


def travel(centres, full):
    """For each number of rounds shown, how the follower moves from its place under a full magazine: (y, z, degrees).
    The follower of the model sits where the round after the last of a full magazine would be. It goes to where the first
    round that isn't shown was, turned as the stack bends there."""
    ys, zs = [c[1] for c in centres], [c[2] for c in centres]
    slots = list(zs)
    slots.append(2 * slots[-1] - slots[-3] - (slots[-1] - slots[-2]))      # one more below the last, for a model without spare ones
    place = lambda k: (fit(zs, ys, slots[k])[0], slots[k])
    lean = lambda k: math.atan(fit(zs, ys, slots[k])[1])                    # from straight down towards the back
    y0, z0 = place(full)
    out = []
    for shown in range(len(centres) + 1):
        y, z = place(shown)
        turn = lean(full) - lean(shown)
        c, s = math.cos(turn), math.sin(turn)
        out.append((y - (c * y0 - s * z0), z - (s * y0 + c * z0), math.degrees(turn)))
    return out


def backing(nif, index, stack):
    """A dark strip in the middle of the magazine, along the stack, added to the body. A window shows it where there are no
    rounds, in place of a view through the magazine. It copies a vertex of the body near the stack for its look."""
    shape = Shape(nif, index)
    block = nif.blk[index][1]
    if struct.unpack_from("<Q", block, shape.at)[0] >> 54 & 1:
        raise ValueError(f"{shape.name}: full precision points aren't handled")
    xs = [x for _, _, _, x in stack]
    mid = (min(xs) + max(xs)) / 2
    rows = [(at_z, low, high) for at_z, low, high, _ in stack]
    wall = min(range(shape.vertices), key=lambda v: math.dist(shape.points[v], (mid, stack[len(stack) // 2][1], stack[len(stack) // 2][0])))
    start = shape.at + 18
    record = bytes(block[start + wall * shape.step:start + (wall + 1) * shape.step])
    vertices, faces = [], []
    for side, facing in ((0.02, 255), (-0.02, 0)):                             # one face for each side, a normal along x
        first = shape.vertices + len(vertices)
        for z, low, high in rows:
            for y in (low, high):
                v = bytearray(record)
                struct.pack_into("<4e", v, 0, mid + side, y, z, 0.0)            # the fourth is the bitangent's x
                v[12:20] = bytes((facing, 127, 127, 127, 127, 255, 127, 255))   # normal, bitangent y, tangent, bitangent z
                vertices.append(bytes(v))
        for r in range(len(rows) - 1):
            a, b, c, d = (first + 2 * r + i for i in range(4))
            quad = [(a, c, b), (b, c, d)]                                       # rows go down, y goes forward
            faces += quad if side > 0 else [(f[0], f[2], f[1]) for f in quad]
    count = shape.vertices + len(vertices)
    if count > 0xFFFF:
        raise ValueError(f"{shape.name}: too many vertices")
    points = bytes(block[start:shape.faces_at]) + b"".join(vertices)
    triangles = bytes(block[shape.faces_at:shape.faces_at + 6 * shape.triangles]) + b"".join(struct.pack("<3H", *f) for f in faces)
    total = shape.triangles + len(faces)
    head = bytearray(block[:start])
    struct.pack_into("<IHI", head, shape.at + 8, total, count, len(points) + len(triangles))
    nif.blk[index] = ["BSTriShape", head + points + triangles]


def rows_of(shape, stack):
    """For each round: (height of its case, back and front of the case, x of the case)"""
    out = []
    for triangles, at in stack:
        case = max(pieces(shape), key=lambda p: -math.dist(middle(shape, p), at))
        ys = [shape.points[v][1] for t in case for v in shape.faces[t]]
        out.append((at[2], min(ys) + 0.2, max(ys) - 0.2, at[0]))
    return out


def parent_of(nif, index):
    found = [i for i, (kind, _) in enumerate(nif.blk) if kind.endswith("Node") and index in nif.kids(i)]
    if len(found) != 1:
        raise ValueError(f"{nif.name(index)}: {len(found)} parents")
    return found[0]


def adopt(nif, node, child):
    block = nif.blk[node][1]
    at = nif.av(node) + 4 + 52 + 4
    count = struct.unpack_from("<I", block, at)[0]
    struct.pack_into("<I", block, at, count + 1)
    block[at + 4 + 4 * count:at + 4 + 4 * count] = struct.pack("<i", child)


def part(nif, shape, triangles, name):
    """A BSTriShape block with these triangles of a shape, only the points they use, and a shader of its own."""
    block = nif.blk[shape.index][1]
    start = shape.at + 18
    used = sorted({v for t in triangles for v in shape.faces[t]})
    number = {v: n for n, v in enumerate(used)}
    points = b"".join(bytes(block[start + v * shape.step:start + (v + 1) * shape.step]) for v in used)
    faces = b"".join(struct.pack("<3H", *(number[v] for v in shape.faces[t])) for t in triangles)
    head = bytearray(block[:start])
    struct.pack_into("<I", head, 0, nif.sid(name))
    struct.pack_into("<IHI", head, shape.at + 8, len(triangles), len(used), len(points) + len(faces))
    bounds = nif.av(shape.index) + 4 + 52 + 4
    ends = [(min(shape.points[v][i] for v in used), max(shape.points[v][i] for v in used)) for i in range(3)]
    centre = [(low + high) / 2 for low, high in ends]
    radius = max(math.dist(shape.points[v], centre) for v in used)
    struct.pack_into("<4f", head, bounds, *centre, radius)
    shader_at = bounds + 16 + 4                                                 # after the skin
    shader = struct.unpack_from("<i", head, shader_at)[0]
    if shader >= 0:
        kind, data = nif.blk[shader]
        nif.blk.append([kind, bytearray(data)])
        struct.pack_into("<i", head, shader_at, len(nif.blk) - 1)
    return ["BSTriShape", head + points + faces]


def groups(full, window):
    """The rounds of each shape, as (first, last) counted from 1 at the top. `window` is the first round that the window
    shows: from there each round has its own shape, as have the two at the top, which show in the open magazine."""
    single = [(1, 1), (2, 2)]
    between = [(3, window - 1)] if window > 3 else []
    return single + between + [(k, k) for k in range(max(window, 3), full + 1)]


def split(nif, index, stack, name, full, window):
    """Puts the shapes of the rounds in the place of the one shape. Returns [(shape name, first round)]."""
    shape = Shape(nif, index)
    node = parent_of(nif, index)
    out = []
    blocks = []
    for first, last in groups(full, window):
        label = f"IM_{name}_R{first:02d}"
        triangles = [t for found, _ in stack[first - 1:last] for t in found]
        blocks.append(part(nif, shape, triangles, label))
        out.append((label, first))
    nif.blk[index] = blocks[0]                                                  # the first takes the old shape's place
    for block in blocks[1:]:
        nif.blk.append(block)
        adopt(nif, node, len(nif.blk) - 1)
    return out


def rename(nif, index, name):
    struct.pack_into("<I", nif.blk[index][1], 0, nif.sid(name))


def patch(data, magazine):
    """(the model for the plugin, its lines of the data file)"""
    nif = Nif(data)
    shapes = [i for i, (kind, _) in enumerate(nif.blk) if kind.endswith("TriShape")]
    stacks = [i for i in shapes if nif.name(i) == magazine["rounds"]]
    followers = [i for i in shapes if nif.name(i) == magazine["follower"]]
    if not stacks or len(followers) != len(stacks):
        raise ValueError(f"{len(stacks)} shapes of rounds and {len(followers)} followers")
    follow = "IM_Follower_" + magazine["name"]
    name, full = magazine["name"], magazine["full"]
    centres = rows = shapes_of = None
    for index in stacks:
        shape = Shape(nif, index)
        stack = rounds(shape)
        here = [at for _, at in stack]
        if centres and len(centres) != len(here):
            raise ValueError("the two magazines differ")
        centres = here
        rows = rows_of(shape, stack)
        shapes_of = split(nif, index, stack, name, full, magazine["window"])
    for index in followers:
        rename(nif, index, follow)
    for index in [i for i in shapes if nif.name(i) == magazine["body"]]:
        backing(nif, index, rows[:full + 2])
    lines = ["magazine|%s|%s|%d|%d|%s|%s" % (name, follow, len(centres), full, magazine["spare"], magazine["model"])]
    lines += ["round|%s|%s|%d" % (name, label, first) for label, first in shapes_of]
    lines += ["follower|%s|%d|%.4f|%.4f|%.3f" % (name, shown, y, z, turn) for shown, (y, z, turn) in enumerate(travel(centres, full))]
    if magazine.get("even"):
        lines.append("even|%s|%d" % (name, magazine["even_from"]))
    return nif.out(), lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True, help="folder that holds the original meshes/...")
    ap.add_argument("--out", required=True, help="mod folder to write")
    a = ap.parse_args()
    out, lines = Path(a.out), ["# written by tools/magazine-windows/patch.py; see its README"]
    for magazine in json.loads((HERE / "magazines.json").read_text(encoding="utf-8")):
        source = Path(a.models) / magazine["model"]
        model, more = patch(source.read_bytes(), magazine)
        target = out / magazine["model"]
        if target.resolve() == source.resolve():
            raise SystemExit("--out may not be the folder of the originals")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(model)
        lines += [f"# {magazine['comment']}", *more]
        print(magazine["name"], "done:", target)
    (out / DATA).parent.mkdir(parents=True, exist_ok=True)
    (out / DATA).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
