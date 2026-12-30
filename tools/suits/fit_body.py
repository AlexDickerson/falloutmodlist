"""Build outfit meshes to the body the list uses, as BodySlide would, without BodySlide.

Many outfit mods ship a BodySlide project but their ready-made meshes are built with every slider at zero,
which is CBBE's slimmest shape. This takes the mesh the game loads and adds each slider's offsets times the
preset's value. It writes loose meshes to a new folder, to be added as a mod that overrides the outfit's.
The meshes are their authors' work: they are for this computer only and never go into the repository.

python fit_body.py --mo2 "<Mod Organizer folder>" --profile "New Features" --preset "CBBE Vanilla"
    --out "<new folder>" "CROSS_Courser Strigidae" [more mod folders]
"""
import argparse
import pathlib
import struct
import sys
import xml.etree.ElementTree as ET
import zlib

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(1, str(pathlib.Path(__file__).resolve().parent.parent / "handguard-cuts"))
from nifio import Nif  # noqa: E402

CBBE = "Caliente's Beautiful Bodies Enhancer -CBBE-"


def archive_index(path):
    """{name: (offset, packed size, size)} of a general BA2."""
    out = {}
    with open(path, "rb") as f:
        _, _, kind, count, names = struct.unpack("<4sI4sIQ", f.read(24))
        if kind == b"GNRL":
            records = [struct.unpack("<I4sIIQIII", f.read(36)) for _ in range(count)]
            f.seek(names)
            for r in records:
                name = f.read(struct.unpack("<H", f.read(2))[0]).decode("latin1").lower().replace("/", "\\")
                out[name] = (r[4], r[5], r[6])
    return out


class List:
    """Files as the profile loads them: loose files first, then archives, the higher mod winning."""

    def __init__(self, mo2, profile):
        self.mods = mo2 / "mods"
        lines = (mo2 / "profiles" / profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
        self.folders = [mo2 / "overwrite"] + [self.mods / line[1:] for line in lines if line.startswith("+")]
        self.indexes = {}

    def read(self, name):
        name = name.lower().replace("/", "\\")
        for folder in self.folders:
            if (path := folder / name.replace("\\", "/")).is_file():
                return path.read_bytes()
        for folder in self.folders:
            for archive in sorted(folder.glob("*.ba2")):
                if archive not in self.indexes:
                    self.indexes[archive] = archive_index(archive)
                if entry := self.indexes[archive].get(name):
                    with open(archive, "rb") as f:
                        f.seek(entry[0])
                        data = f.read(entry[1] or entry[2])
                    return zlib.decompress(data) if entry[1] else data
        return None


def shapes(nif):
    """Every mesh shape of a nif, with where its vertices are so that they can be written back."""
    for i, (kind, block) in enumerate(nif.blk):
        if "TriShape" not in kind:
            continue
        sphere = nif.av(i) + 4 + 52 + 4
        for head in (sphere + 16 + 12, sphere + 16 + 24 + 12):       # some carry a min/max box after the sphere
            desc, ntri, count, size = struct.unpack_from("<QIHI", block, head)
            step = (desc & 0xF) * 4
            if step and size == count * step + ntri * 6:
                break
        else:
            continue
        at = head + 18
        raw = np.frombuffer(bytes(block[at:at + count * step]), np.uint8).reshape(count, step).copy()
        kind = "<f4" if (desc >> 54) & 1 else "<f2"
        width = 12 if kind == "<f4" else 6
        yield dict(i=i, name=nif.name(i), raw=raw, at=at, sphere=sphere, box=head - sphere > 28, kind=kind,
                   width=width, v=raw[:, :width].copy().view(kind).astype(float))


def write(nif, shape, moved):
    block, raw = nif.blk[shape["i"]][1], shape["raw"]
    raw[:, :shape["width"]] = moved.astype(shape["kind"]).view(np.uint8).reshape(len(moved), shape["width"])
    block[shape["at"]:shape["at"] + raw.size] = raw.tobytes()
    low, high = moved.min(0), moved.max(0)
    centre = (low + high) / 2
    radius = np.linalg.norm(moved - centre, axis=1).max()
    struct.pack_into("<4f", block, shape["sphere"], *centre, radius)
    if shape["box"]:
        struct.pack_into("<6f", block, shape["sphere"] + 16, *centre, *((high - low) / 2))


def offsets(path, cache={}):
    """{name: (vertex numbers, offsets)} of a BodySlide .osd file."""
    if path not in cache:
        data = path.read_bytes()
        assert data[:4] in (b"\0DSO", b"OSD\0"), f"{path} is not slider data"
        _, count = struct.unpack_from("<II", data, 4)
        at, out = 12, {}
        for _ in range(count):
            length = data[at]
            name = data[at + 1:at + 1 + length].decode("latin1")
            at += 1 + length
            points, = struct.unpack_from("<H", data, at)
            at += 2
            table = np.frombuffer(data, dtype=[("i", "<u2"), ("v", "<f4", 3)], count=points, offset=at)
            at += 14 * points
            out[name] = (table["i"].astype(int), table["v"].astype(float))
        cache[path] = out
    return cache[path]


def preset_values(cbbe_tool, name):
    for preset in ET.parse(cbbe_tool / "SliderPresets" / "CBBE.xml").getroot().iter("Preset"):
        if preset.get("name") == name:
            return {s.get("name"): float(s.get("value")) / 100 for s in preset.iter("SetSlider") if s.get("size") == "big"}
    raise SystemExit(f"no preset named {name}")


def slider_deltas(tool, cbbe_tool, sliders, values):
    """{nif shape: (project vertices, how far each moves)} for one slider set."""
    folder = tool / "ShapeData" / sliders.findtext("DataFolder")
    source = folder / sliders.findtext("SourceFile")
    if not source.is_file():
        return {}
    project = {s["name"]: s["v"] for s in shapes(Nif(source.read_bytes()))}
    names = {e.get("target"): e.text for e in sliders.findall("Shape")}
    moved = {name: np.zeros_like(project[name]) for name in names.values() if name in project}
    references = [e.get("DataFolder") for e in sliders.findall("Shape") if e.get("DataFolder")]
    for slider in sliders.findall("Slider"):
        value = values.get(slider.get("name"), float(slider.get("default") or 0) / 100)
        if slider.get("invert") == "true":
            value = 1 - value
        if not value or slider.get("zap") == "true" or slider.get("uv") == "true":
            continue
        for entry in slider.findall("Data"):
            shape = names.get(entry.get("target"))
            if shape not in moved:
                continue
            file, _, name = entry.text.partition("\\")
            places = [folder / file]
            if entry.get("local") != "true":
                places += [t / "ShapeData" / r / file for t in (tool, cbbe_tool) for r in references]
            path = next((p for p in places if p.is_file()), None)
            if path is None or name not in offsets(path):
                raise SystemExit(f"{sliders.get('name')}: slider data {entry.text} not found")
            index, offset = offsets(path)[name]
            inside = index < len(moved[shape])      # BodySlide skips numbers past the last vertex
            moved[shape][index[inside]] += value * offset[inside]
    return {name: (project[name], moved[name]) for name in moved}


def fit(data, deltas):
    """The game's mesh built to the preset, and what was done to each shape. Some mods ship meshes that are already
    built to it, and moving those again would blow them up, so each shape is first compared with both."""
    nif = Nif(data)
    report = []
    for shape in shapes(nif):
        if shape["name"] not in deltas:
            report.append((shape["name"], "no slider data, left as it is"))
            continue
        vertices, delta = deltas[shape["name"]]
        v = shape["v"]
        if not np.abs(delta).max() > 0.01:
            continue
        sliding = np.linalg.norm(delta, axis=1) > 0.3       # only these tell the two shapes apart
        if len(vertices) == len(v) and np.linalg.norm(v - vertices, axis=1).mean() < 1.5:        # the same vertex order
            zero = np.linalg.norm(v - vertices, axis=1)
            built = np.linalg.norm(v - vertices - delta, axis=1)
            moved, how = vertices + delta, "built to another shape, rebuilt"
            if not sliding.any() or zero[sliding].mean() < 0.05:
                moved, how = v + delta, "built to no sliders, moved"
            elif built[sliding].mean() < 0.15:
                report.append((shape["name"], "already built to the preset"))
                continue
        else:       # the game's copy was culled or reordered: take the nearest project vertex
            zero, nearest = cKDTree(vertices).query(v)
            built, _ = cKDTree(vertices + delta).query(v)
            if np.percentile(built, 90) < np.percentile(zero, 90):
                report.append((shape["name"], "already nearer the preset, left as it is"))
                continue
            if (far := float(np.percentile(zero, 99))) > 1.5:
                report.append((shape["name"], f"does not match the project ({far:.1f} away), left as it is"))
                continue
            moved, how = v + delta[nearest], "matched by place, moved"
        write(nif, shape, moved)
        report.append((shape["name"], f"{how} up to {np.linalg.norm(moved - v, axis=1).max():.2f}"))
    return nif.out(), report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mods", nargs="+")
    p.add_argument("--mo2", required=True, type=pathlib.Path)
    p.add_argument("--profile", default="New Features")
    p.add_argument("--preset", default="CBBE Vanilla")
    p.add_argument("--out", required=True, type=pathlib.Path)
    a = p.parse_args()
    loaded = List(a.mo2, a.profile)
    cbbe_tool = loaded.mods / CBBE / "Tools" / "BodySlide"
    values = preset_values(cbbe_tool, a.preset)
    a.out.mkdir(parents=True)       # a new folder each time
    for mod in a.mods:
        tool = loaded.mods / mod / "Tools" / "BodySlide"
        for project in sorted((tool / "SliderSets").glob("*.osp")):
            for sliders in ET.parse(project).getroot().iter("SliderSet"):
                out = sliders.find("OutputFile")
                both = out.get("GenWeights") == "true"
                folder = sliders.findtext("OutputPath")
                for end in ("_0", "_1") if both else ("",):
                    name = f"{folder}\\{out.text}{end}.nif"
                    data = loaded.read(name)
                    if data is None:
                        print(f"{sliders.get('name')}: the list has no {name}")
                        continue
                    deltas = slider_deltas(tool, cbbe_tool, sliders, values)
                    if not any(np.abs(d).max() > 0.01 for _, d in deltas.values()):
                        continue
                    made, report = fit(data, deltas)
                    if made == data:
                        print(f"{sliders.get('name')}: unchanged: " + "; ".join(f"{s} {r}" for s, r in report))
                        continue
                    target = a.out / name.replace("\\", "/")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(made)
                    print(f"{sliders.get('name')}: " + "; ".join(f"{s} {r}" for s, r in report))


if __name__ == "__main__":
    main()
