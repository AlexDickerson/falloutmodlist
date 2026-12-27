"""Turns the compiler's swf into one the game reads: adds the fonts, and packs it with zlib as the game's own files are.

python swf.py <file.swf> <name=font.ttf>...      changes the file in place

The fonts go in as DefineFont3 tags, which a text field finds by name with embedFonts. Needs fontTools and skia-pathops.
"""
import lzma
import struct
import sys
import zlib
from pathlib import Path

EM = 1024 * 20      # units of a DefineFont3


class Bits:
    def __init__(self):
        self.text = []

    def u(self, value, count):
        self.text.append(format(value, f"0{count}b") if count else "")

    def s(self, value, count):
        self.u(value & (1 << count) - 1, count)

    def bytes(self):
        text = "".join(self.text)
        text += "0" * (-len(text) % 8)
        return int(text, 2).to_bytes(len(text) // 8, "big") if text else b""


def width(*values):
    """Bits that a signed field needs for these."""
    return max((v if v >= 0 else ~v).bit_length() for v in values) + 1


def outline(glyphs, name, scale):
    """The glyph as swf edges: ("move", x, y), ("line", dx, dy) or ("curve", cx, cy, ax, ay), without overlaps, which would show as holes."""
    import pathops
    from fontTools.pens.basePen import BasePen
    edges = []

    class Pen(BasePen):
        at = start = 0, 0

        def spot(self, p):
            return round(p[0] * scale), round(-p[1] * scale)

        def _moveTo(self, p):
            self.at = self.start = self.spot(p)
            edges.append(("move", *self.at))

        def to(self, p):
            if p != self.at:
                edges.append(("line", p[0] - self.at[0], p[1] - self.at[1]))
                self.at = p

        def _lineTo(self, p):
            self.to(self.spot(p))

        def _qCurveToOne(self, control, end):
            c, e = self.spot(control), self.spot(end)
            edges.append(("curve", c[0] - self.at[0], c[1] - self.at[1], e[0] - c[0], e[1] - c[1]))
            self.at = e

        def _closePath(self):
            self.to(self.start)

    path = pathops.Path()
    glyphs[name].draw(path.getPen(glyphSet=glyphs))
    path.simplify(fix_winding=True, keep_starting_points=False)
    path.draw(Pen(None))
    return edges


def shape(edges):
    out, first = Bits(), True
    out.u(1, 4)     # bits for a fill
    out.u(0, 4)     # and for a line
    for kind, *v in edges:
        if kind == "move":
            out.u(0b000101 if first else 0b000001, 6)       # the first one also picks the fill
            n = width(*v)
            out.u(n, 5)
            for x in v:
                out.s(x, n)
            if first:
                out.u(1, 1)
            first = False
        else:
            n = max(width(*v), 2)
            out.u(0b11 if kind == "line" else 0b10, 2)
            out.u(n - 2, 4)
            if kind == "line":
                out.u(1, 1)
            for x in v:
                out.s(x, n)
    out.u(0, 6)
    return out.bytes()


def tag(code, body):
    return struct.pack("<HI", code << 6 | 63, len(body)) + body


def font(id, name, path):
    from fontTools.ttLib import TTFont
    ttf = TTFont(path)
    scale, glyphs, cmap = EM / ttf["head"].unitsPerEm, ttf.getGlyphSet(), sorted(ttf.getBestCmap().items())
    shapes = [shape(outline(glyphs, glyph, scale)) for _, glyph in cmap]
    table = 4 * (len(shapes) + 1)
    offsets = [table]
    for s in shapes:
        offsets.append(offsets[-1] + len(s))
    label = name.encode("ascii")
    empty = b"\x00"         # a RECT of zero size; players work out the bounds themselves
    body = struct.pack("<HBBB", id, 0b10001100, 0, len(label)) + label      # with layout, wide offsets and wide codes
    body += struct.pack("<H", len(shapes)) + struct.pack(f"<{len(offsets)}I", *offsets) + b"".join(shapes)
    body += struct.pack(f"<{len(cmap)}H", *(code for code, _ in cmap))
    body += struct.pack("<HHh", round(ttf["hhea"].ascent * scale), round(-ttf["hhea"].descent * scale), 0)
    body += struct.pack(f"<{len(cmap)}h", *(round(glyphs[g].width * scale) for _, g in cmap)) + empty * len(cmap) + struct.pack("<H", 0)
    return tag(75, body)


def unpack(data):
    """The version, and everything after the eight bytes of the header."""
    size, kind = struct.unpack("<I", data[4:8])[0], data[:3]
    if kind == b"ZWS":
        body = lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(data[12:17] + b"\xff" * 8 + data[17:], size - 8)
    else:
        body = zlib.decompress(data[8:]) if kind == b"CWS" else data[8:]
    if len(body) != size - 8:
        raise ValueError(f"{len(body)} bytes instead of {size - 8}")
    return data[3], body


def tags(body):
    """(code, start, end) of every tag. The frame's size, rate and count come before them."""
    at = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4
    while at < len(body):
        head = struct.unpack("<H", body[at:at + 2])[0]
        size, start = head & 63, at
        at += 2
        if size == 63:
            size = struct.unpack("<I", body[at:at + 4])[0]
            at += 4
        at += size
        yield head >> 6, start, at


def main(file, *fonts):
    path = Path(file)
    version, body = unpack(path.read_bytes())
    if any(code == 75 for code, *_ in tags(body)):
        raise SystemExit(f"{file} already has fonts")
    code = next(start for kind, start, _ in tags(body) if kind in (72, 82))      # before the program, which uses them at once
    extra = b"".join(font(1000 + i, *f.split("=", 1)) for i, f in enumerate(fonts))
    body = body[:code] + extra + body[code:]
    path.write_bytes(b"CWS" + bytes([version]) + struct.pack("<I", len(body) + 8) + zlib.compress(body, 9))


if __name__ == "__main__":
    main(*sys.argv[1:])
