import os, struct, zlib
import conflicts


def ba2(path, files):
    body, entries, at = b"", b"", 24 + 36 * len(files)
    for data in files.values():
        packed = zlib.compress(data)
        entries += struct.pack("<I4sIIQIII", 0, b"nif\0", 0, 0, at + len(body), len(packed), len(data), 0xBAADF00D)
        body += packed
    names = b"".join(struct.pack("<H", len(n)) + n.encode() for n in files)
    path.write_bytes(struct.pack("<4sI4sIQ", b"BTDX", 1, b"GNRL", len(files), at + len(body)) + entries + body + names)


def texture_ba2(path, name, parts):
    at, chunks, body = 24 + 24 + 24 * len(parts), b"", b""
    for p in parts:
        packed = zlib.compress(p)
        chunks += struct.pack("<QIIHHI", at + len(body), len(packed), len(p), 0, 0, 0xBAADF00D)
        body += packed
    head = struct.pack("<I4sIBBHHHBBH", 0, b"dds\0", 0, 0, len(parts), 24, 4, 4, 1, 71, 2048)
    path.write_bytes(struct.pack("<4sI4sIQ", b"BTDX", 1, b"DX10", 1, at + len(body)) + head + chunks + body + struct.pack("<H", len(name)) + name.encode())


def run(tmp_path, monkeypatch, *more):
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path), str(tmp_path / "p"), str(tmp_path / "data"), str(tmp_path / "out"), *more])
    conflicts.main()
    return {l.split("\t")[0]: l.split("\t")[1:] for l in (tmp_path / "out" / "conflicts.tsv").read_text().splitlines()[1:]}


def setup(tmp_path):
    for d in ("p", "data", "overwrite", "mods/A/meshes", "mods/B/Textures", "mods/Off"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "p/modlist.txt").write_text("+B\n+A\n-Off\n")
    (tmp_path / "p/plugins.txt").write_text("*A.esp\n*B.esl\n")
    (tmp_path / "p/fallout4.ini").write_text("[Archive]\nsResourceArchiveList=Fallout4 - Meshes.ba2\n")
    ba2(tmp_path / "data/Fallout4 - Meshes.ba2", {"Meshes\\v.nif": b"v"})
    ba2(tmp_path / "mods/A/A - Main.ba2", {"Meshes\\x.nif": b"one", "Meshes\\y.nif": b"y", "Meshes\\v.nif": b"w", "Meshes\\z.nif": b"z"})
    ba2(tmp_path / "mods/B/B - Main.ba2", {"meshes\\X.nif": b"two", "meshes\\y.nif": b"y"})
    (tmp_path / "mods/A/meshes/z.nif").write_bytes(b"z2")
    (tmp_path / "mods/B/meshes.mohidden").mkdir()
    (tmp_path / "mods/B/meshes.mohidden/z.nif").write_bytes(b"hidden")
    texture_ba2(tmp_path / "mods/A/A - Textures.ba2", "textures\\t.dds", [b"aa", b"b"])
    (tmp_path / "mods/B/Textures/T.dds").write_bytes(b"DDS " + b"\0" * 124 + b"aab")


def test_kinds_and_winners(tmp_path, monkeypatch):
    setup(tmp_path)
    found = run(tmp_path, monkeypatch)
    assert "meshes.mohidden/z.nif" not in "".join((tmp_path / "out/order.txt").read_text()) and not any("mohidden" in p for p in found)
    assert found["meshes/x.nif"] == ["different", "B [B - Main.ba2]", "A [A - Main.ba2]"]
    assert found["meshes/y.nif"][0] == "same" and found["meshes/v.nif"][0] == "vanilla" and found["meshes/z.nif"][:2] == ["own", "A"]
    assert found["textures/t.dds"][:2] == ["same", "B"]


def test_another_profile(tmp_path, monkeypatch):
    setup(tmp_path)
    (tmp_path / "q").mkdir()
    (tmp_path / "more/Guns/textures").mkdir(parents=True)
    os.link(tmp_path / "mods/B/B - Main.ba2", tmp_path / "more/Guns/short.ba2")                # B's archive under another name, from the INI
    (tmp_path / "more/Guns/textures/new.dds").write_bytes(b"n")
    (tmp_path / "q/modlist.txt").write_text("+Guns\n+A\n")
    (tmp_path / "q/plugins.txt").write_text("*A.esp\n")
    (tmp_path / "q/fallout4.ini").write_text("[Archive]\nsResourceArchiveList=Fallout4 - Meshes.ba2,short.ba2\n")
    run(tmp_path, monkeypatch, "--then", str(tmp_path / "q"), "--more", str(tmp_path / "more"))
    assert (tmp_path / "out/changes.tsv").read_text().splitlines()[1:] == ["meshes/x.nif\tdifferent\tB [B - Main.ba2]\tA [A - Main.ba2]",
                                                                           "textures/new.dds\tnew\t\tGuns"]
