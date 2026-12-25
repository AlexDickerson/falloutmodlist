"""Copy a model with the point it plugs into renamed, for a part that asks for a name no gun part offers.

    python -B rename_point.py <model.nif> <C-Old> <C-New> <out.nif>
"""
import struct
import sys

import files


def rename(b, old, new):
    types, idx, starts, _ = files.nif_blocks(b)
    hits = [i for i, at in enumerate(starts) if types[idx[i] & 0x7FFF] == "BSConnectPoint::Children"]
    if files.connect_points(b)[1] != [old] or len(hits) != 1:
        raise SystemExit(f"expected one point named {old}, found {files.connect_points(b)[1]}")
    at = starts[hits[0]] + 9
    length = struct.unpack_from("<I", b, at)[0]
    text = new.encode("latin1") + b[at + 4:at + 4 + length][len(old):]
    sizes = files.nif_types(b)[2] + 4 * hits[0]
    size = struct.unpack_from("<I", b, sizes)[0] + len(text) - length
    out = b[:sizes] + struct.pack("<I", size) + b[sizes + 4:at] + struct.pack("<I", len(text)) + text + b[at + 4 + length:]
    if files.connect_points(out)[1] != [new] or files.nif_refs(out) != files.nif_refs(b):
        raise SystemExit("the changed model doesn't read back the same")
    return out


if __name__ == "__main__":
    source, old, new, target = sys.argv[1:]
    with open(source, "rb") as f:
        data = rename(f.read(), old, new)
    with open(target, "wb") as f:
        f.write(data)
    print(target, len(data), "bytes")
