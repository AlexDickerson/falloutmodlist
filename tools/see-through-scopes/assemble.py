"""Puts a gun together from its parts, as the game does: each part's C- point goes on the P- point of the same name."""
import collections
import functools
import pickle
import struct
import zipfile

import numpy as np

EYE = (np.eye(3), np.zeros(3), 1.0)
Shape = collections.namedtuple("Shape", "part name points faces effect path")


def join(a, b):
    """Place b (rotation, move, scale) inside a."""
    return a[0] @ b[0], a[1] + a[2] * (a[0] @ b[1]), a[2] * b[2]


def turn(w, x, y, z):
    n = (w * w + x * x + y * y + z * z) ** .5 or 1
    w, x, y, z = w / n, x / n, y / n, z / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def head(d, words):
    """Name, flags, place and the position after a node's common part."""
    name, extra = struct.unpack_from("<iI", d, 0)
    p = 8 + 4 * extra + 4
    flags = struct.unpack_from("<I", d, p)[0]
    v = struct.unpack_from("<13f", d, p + 4)
    return (words[name] if name >= 0 else ""), flags, (np.array(v[3:12]).reshape(3, 3), np.array(v[:3]), v[12]), p + 60


class Models:
    def __init__(self, *paths):
        self.paths = paths
        self.reopen()

    def reopen(self):
        paths = self.paths
        self.zips = [zipfile.ZipFile(p) for p in paths]
        self.where = {n.replace("meshes/meshes/", "meshes/"): (z, n) for z in self.zips for n in z.namelist()}

    def read(self, name):
        z, n = self.where[name]
        return z.read(n)

    @functools.lru_cache(None)
    def __call__(self, path):
        """(shapes, parent points, child points, nodes) of one model, in the model's own space."""
        if path + ".pickle" not in self.where:
            return None
        blks, words = pickle.loads(self.read(path + ".pickle"))
        shapes, parents, children, nodes = [], [], [], {}

        def walk(i, at, hidden):
            b = blks[i]
            if "TriShape" in b[0]:
                name, flags, own, _ = head(b[1], words)
                if hidden or flags & 1 or not b[5]:
                    return
                world = join(at, own)
                v = np.frombuffer(b[5], "<f4" if b[3] else "<f2").reshape(-1, 3).astype(float)
                f = np.frombuffer(b[7], "<u2").reshape(-1, 3)
                shader = blks[b[2][1]] if b[2][1] >= 0 else ("", b"")
                if b[6]:
                    v, world = self.skin(b, v, blks, words), EYE
                path = ""
                if shader[0] and len(shader[1]) >= 4:
                    n = struct.unpack_from("<i", shader[1], 0)[0]
                    path = words[n] if 0 <= n < len(words) else ""
                shapes.append((name, world[1] + world[2] * v @ world[0].T, f, "Effect" in shader[0], path))
                return
            if not b[1] or not (b[0].endswith("Node") or b[0].startswith(("BSFade", "BSLeaf", "BSOrdered", "NiSwitch"))):
                return
            name, flags, own, p = head(b[1], words)
            here = join(at, own) if i else at  # the game drops the first node's own place
            nodes.setdefault(name, here)
            count = struct.unpack_from("<I", b[1], p)[0]
            for c in struct.unpack_from("<%di" % count, b[1], p + 4):
                if c >= 0:
                    walk(c, here, hidden or bool(flags & 1))
        self.nodes = nodes
        # bones first, because a skinned shape can come before them
        self.place(blks, words, 0, EYE, nodes)
        walk(0, EYE, False)
        for b in blks:
            if b[0] == "BSConnectPoint::Parents":
                d, p = b[1], 4
                count = struct.unpack_from("<I", d, p)[0]; p += 4
                for _ in range(count):
                    text = []
                    for _ in range(2):
                        n = struct.unpack_from("<I", d, p)[0]
                        text.append(d[p + 4:p + 4 + n].decode("latin1")); p += 4 + n
                    v = struct.unpack_from("<8f", d, p); p += 32
                    parents.append((text[0], text[1], (turn(*v[:4]), np.array(v[4:7]), v[7])))
            elif b[0] == "BSConnectPoint::Children":
                d, p = b[1], 5
                count = struct.unpack_from("<I", d, p)[0]; p += 4
                for _ in range(count):
                    n = struct.unpack_from("<I", d, p)[0]
                    children.append(d[p + 4:p + 4 + n].decode("latin1")); p += 4 + n
        return shapes, parents, children, nodes

    def place(self, blks, words, i, at, nodes):
        b = blks[i]
        if "TriShape" in b[0] or not b[1] or not (b[0].endswith("Node") or b[0].startswith(("BSFade", "BSLeaf", "BSOrdered", "NiSwitch"))):
            return
        name, _, own, p = head(b[1], words)
        here = join(at, own) if i else at
        nodes.setdefault(name, here)
        count = struct.unpack_from("<I", b[1], p)[0]
        for c in struct.unpack_from("<%di" % count, b[1], p + 4):
            if c >= 0:
                self.place(blks, words, c, here, nodes)

    def skin(self, b, v, blks, words):
        """A shape hung on bones, placed by the model's own bones."""
        _, data, count = struct.unpack_from("<iiI", blks[b[2][0]][1])
        links = struct.unpack_from("<%di" % count, blks[b[2][0]][1], 12)
        bind = np.frombuffer(blks[data][1], "<f4", offset=4).reshape(count, 17)
        raw = np.frombuffer(b[6], np.uint8).reshape(-1, 12)
        weight, bone = np.frombuffer(raw[:, :8].tobytes(), "<f2").reshape(-1, 4).astype(float), raw[:, 8:]
        out = np.zeros_like(v)
        for k in range(count):
            name = head(blks[links[k]][1], words)[0] if links[k] >= 0 else ""
            R, T, S = self.nodes.get(name, EYE)
            own = (v @ bind[k, 4:13].reshape(3, 3).T) * bind[k, 16] + bind[k, 13:16]
            out += (T + S * own @ R.T) * ((bone == k) * weight).sum(1)[:, None]
        return out


def build(models, base, parts):
    """[Shape] of the whole gun in the space of its base model, the points seen, and the parts that found no place.

    parts: [(label, model path)] in build order.
    """
    out, points, waiting = [], {}, []
    first = models(base)
    if first is None:
        return None

    def put(label, path, model, at):
        shapes, parents, _, nodes = model
        for name, v, f, effect, material in shapes:
            out.append(Shape(label, name, at[1] + at[2] * v @ at[0].T, f, effect, material))
        for bone, name, own in parents:
            points.setdefault(name.lower(), join(at, join(nodes.get(bone, EYE), own)))
    put("base", base, first, EYE)
    waiting = [(label, path, models(path)) for label, path in parts]
    lost = [x[0] for x in waiting if x[2] is None]
    waiting = [x for x in waiting if x[2] is not None]
    while waiting:
        rest = []
        for label, path, model in waiting:
            spot = next((points["p-" + c.lower()[2:]] for c in model[2] if "p-" + c.lower()[2:] in points), None)
            if spot is None:
                rest.append((label, path, model))
            else:
                put(label, path, model, spot)
        if len(rest) == len(waiting):
            break
        waiting = rest
    return out, points, lost, [x[0] for x in waiting]
