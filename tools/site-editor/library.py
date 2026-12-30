"""Build the editor's asset library: one .glb per model, shared texture files, and library.json.

    python library.py <Data folder> <library folder> --blender <blender.exe> --addons <Blender user scripts>
        [--workers 6] [--count] [--retry]

Every placeable scenery base with a model in the game and its DLC, plus the hostile leveled actors.
It can be stopped and run again: what is already converted is kept, and what failed is remembered in
failed.json (--retry tries those again). The library holds game data, so keep it out of the repo.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import re
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "sites"))
sys.path.append(HERE)

from archives import Archives, key  # noqa: E402
from esm import MASTERS, Esm, fields, text  # noqa: E402

TYPES = (b"STAT", b"SCOL", b"MSTT", b"TREE", b"FLOR", b"FURN", b"CONT", b"DOOR", b"LIGH", b"ACTI", b"TERM")
DELETED = 0x20
# Markers, effects, stand-ins for distant drawing and the like: nothing anyone would place.
SKIP_MODEL = re.compile(r"(^|\\)(effects|markers|magic|lod|precombined|interface|sky)\\|editormarker|marker_|"
                        r"marker\w*\.nif$|1stperson|_lod(_\d)?\.nif$")
SKIP_NAME = re.compile(r"(?i)marker\d*$|delete|^zz|^test|^(dlc\d+)?fx")
ENEMIES = re.compile(r"(?i)^(DLC\d+_?)?(Lvl|Enc)?Lvl(Raider|Gunner|SuperMutant|FeralGhoul|Synth|Deathclaw|Mirelurk|"
                     r"Radscorpion|Bloatfly|Bloodbug|MoleRat|Mongrel|ViciousDog|YaoGuai|Radroach|RadStag|Stingwing|"
                     r"Bloodworm|Protectron|Assaultron|SentryBot|MrGutsy|Turret|Trapper|Gunner|Scavenger|"
                     r"Angler|GulperS?|FogCrawler|Cazador|Gatorclaw|Ant|Brahmin|Hound)(?!\w*(Corpse|Dead|Test))\w*$")


def under(top, path):
    """A path as the archives name it."""
    p = key(path)
    at = p.find(top + "\\")
    return p[at:] if at >= 0 else top + "\\" + p


def records(data):
    """Every base and actor of the game and its DLC: {form in the fixed order: (type, fields)}."""
    out = {}
    for index, name in enumerate(MASTERS):
        path = os.path.join(data, name)
        if not os.path.exists(path):
            continue
        esm = Esm(path)
        head = esm.data(0, 24, struct.unpack_from("<I", esm.b, 4)[0])
        masters = [text(v) for k, v in fields(head) if k == b"MAST"]
        files = [m.lower() for m in masters] + [name.lower()]
        order = [m.lower() for m in MASTERS]

        def canonical(form):
            owner = files[min(form >> 24, len(files) - 1)]
            return order.index(owner) << 24 | form & 0xFFFFFF if owner in order else None

        for sig, a, z in esm.top_groups():
            if sig not in TYPES and sig != b"NPC_":
                continue
            for s, form, flags, at, size, _ in esm.records(a, z):
                own = canonical(form)
                # A DLC's changes to another file's record are left alone: that file's version is used.
                if own is None or own >> 24 != index or flags & DELETED:
                    continue
                d = dict(fields(esm.data(flags, at, size)))
                if s == b"SCOL" and b"ONAM" in d:
                    d[b"ONAM"] = struct.pack("<I", canonical(struct.unpack_from("<I", d[b"ONAM"])[0]) or 0)
                out[own] = s.decode(), {k: d[k] for k in (b"EDID", b"MODL", b"OBND", b"ONAM") if k in d}
    return out


def folder_of(mesh):
    """The model's folder, as the palette's folders."""
    return "/".join(mesh.split("\\")[1:-1]) or "other"


def catalogue(found):
    """(scenery entries, enemy entries, {reason: how many were left out})."""
    scenery, enemies, left = [], [], collections.Counter()
    model = {f: under("meshes", text(d[b"MODL"])) for f, (_, d) in found.items() if d.get(b"MODL", b"\0") != b"\0"}
    for form, (sig, d) in sorted(found.items()):
        edid = text(d.get(b"EDID", b""))
        item = {"edid": edid, "form": "%08X" % form, "type": sig, "dlc": MASTERS[form >> 24][:-4] if form >> 24 else ""}
        if sig == "NPC_":
            if ENEMIES.match(edid):
                enemies.append(dict(item, tab="enemies", folder="Enemies", model="",
                                    bounds=[-20, -14, 0, 20, 14, 128]))
            continue
        if form not in model:
            left["no model"] += 1
        elif not edid or SKIP_NAME.search(edid):
            left["marker, test or effect by name"] += 1
        elif SKIP_MODEL.search(model[form]):
            left["marker, effect or distant stand-in by model"] += 1
        else:
            shown = folder_of(model[form])
            if sig == "SCOL":           # a built set sits with the pieces it is made of
                part = model.get(struct.unpack_from("<I", d[b"ONAM"])[0]) if b"ONAM" in d else None
                shown = folder_of(part) + "/Sets" if part else "Sets"
            bounds = list(struct.unpack("<6h", d[b"OBND"])) if b"OBND" in d else [0] * 6
            scenery.append(dict(item, tab="scenery", folder=shown, mesh=model[form], bounds=bounds))
    return scenery, enemies, left


def name_models(scenery, before):
    """Give every mesh one glb name. Names already in use stay, so open scenes keep working."""
    kept = {}
    for item in before:
        if item.get("model"):
            kept[item["form"]] = item["model"]
    named = {item["mesh"]: kept[item["form"]] for item in scenery if item["form"] in kept}
    taken = {m.lower() for m in named.values()}
    for item in scenery:
        if item["mesh"] not in named:
            name = "models/%s.glb" % re.sub(r"[^\w\-]", "_", item["edid"])
            if name.lower() in taken:
                name = name[:-4] + "_%s.glb" % item["form"]
            named[item["mesh"]] = name
            taken.add(name.lower())
        item["model"] = named[item["mesh"]]


def materials_of(nif):
    """Material paths named in a mesh."""
    return {m.decode("cp1252") for m in re.findall(rb"(?i)[\w\\/ .\-]+\.bg[se]m", nif)}


def textures_of(data):
    return {t.decode("cp1252") for t in re.findall(rb"(?i)[\w\\/ .\-]+\.dds", data)}


class Extractor:
    def __init__(self, archives, out, size):
        self.archives, self.out, self.size, self.done, self.bad = archives, out, size, {}, collections.Counter()

    def get(self, name, max_size=None):
        """The file's bytes, also written under the data folder; None when the archives lack it."""
        path = os.path.join(self.out, *name.split("\\"))
        if not os.path.exists(path):
            if name not in self.archives:
                return None
            data = self.archives.read(name, max_size)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".part", "wb") as f:
                f.write(data)
            os.replace(path + ".part", path)
        with open(path, "rb") as f:
            return f.read()

    def texture(self, name):
        name = under("textures", name)
        if name not in self.done:
            try:
                self.done[name] = self.get(name, self.size) is not None
            except Exception as error:          # one unreadable texture does not stop the run
                self.done[name] = False
                self.bad[str(error)] += 1

    def mesh(self, mesh):
        """Take out a mesh with its materials and textures. Returns why not, or None."""
        try:
            nif = self.get(mesh)
        except Exception as error:
            return "cannot read from the archive: %s" % error
        if nif is None:
            return "mesh not in the archives"
        for material in materials_of(nif):
            material = under("materials", material)
            try:
                found = self.get(material)
            except Exception:
                found = None
            for texture in textures_of(found or b""):
                self.texture(texture)
        for texture in textures_of(nif):
            self.texture(texture)
        return None


def convert(jobs, a, failed, save_failed):
    """Run the Blender conversions in batches, several at once, at low priority."""
    env = dict(os.environ, BLENDER_USER_SCRIPTS=os.path.abspath(a.addons),
               BLENDER_USER_CONFIG=os.path.join(os.path.abspath(a.library), "blender-config"))
    low = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    lock, count, started = threading.Lock(), [0], time.time()

    def batch(number, some):
        listed = os.path.join(a.library, "jobs-%d.json" % number)
        log = os.path.join(a.library, "convert-%d.log" % number)
        while some:
            with open(listed, "w") as f:
                json.dump([j[:2] for j in some], f)
            with open(log, "w") as out:
                subprocess.run([a.blender, "--background", "--factory-startup", "--python",
                                os.path.join(HERE, "nif_to_glb.py"), "--", listed], env=env, stdout=out,
                               stderr=subprocess.STDOUT, creationflags=low)
            said = open(log, errors="replace").read()
            tried = dict(re.findall(r"^(?:FAILED|NOTHING) (.*?) :: (.*)$", said, re.M))
            running = re.findall(r"^START (.*)$", said, re.M)
            over = set(re.findall(r"^DONE (.*)$", said, re.M))
            left = []
            with lock:
                for nif, glb, mesh in some:
                    if nif in tried:
                        failed[mesh] = tried[nif]
                    elif nif in over:
                        continue
                    elif running and nif == running[-1]:
                        failed[mesh] = "Blender stopped while converting it"
                    elif running:
                        left.append((nif, glb, mesh))
                    else:
                        raise SystemExit("Blender did not start, see " + log)
                count[0] += len(some) - len(left)
                save_failed()
                print("%d of %d, %d failed, %.0f s" % (count[0], len(jobs), len(failed), time.time() - started),
                      flush=True)
            some = left
        os.remove(listed)
        os.remove(log)

    batches = [jobs[i:i + 100] for i in range(0, len(jobs), 100)]
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        for done in [pool.submit(batch, i, b) for i, b in enumerate(batches)]:
            done.result()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data")
    ap.add_argument("library")
    ap.add_argument("--blender")
    ap.add_argument("--addons")
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--count", action="store_true", help="only say what the palette would hold")
    ap.add_argument("--retry", action="store_true")
    a = ap.parse_args()
    if not a.count and not (a.blender and a.addons):
        ap.error("--blender and --addons are needed to convert")
    started = time.time()
    scenery, enemies, left = catalogue(records(a.data))
    listed = os.path.join(a.library, "library.json")
    before = json.load(open(listed))["items"] if os.path.exists(listed) else []
    name_models(scenery, before)
    meshes = {item["mesh"]: item["model"] for item in scenery}
    print("%d scenery entries on %d models, %d enemies; left out: %s"
          % (len(scenery), len(meshes), len(enemies), dict(left)))
    for name, n in sorted(collections.Counter(i["folder"].split("/")[0].lower() for i in scenery).items()):
        print("  %6d  %s" % (n, name))
    if a.count:
        return

    record = os.path.join(a.library, "failed.json")
    failed = {} if a.retry or not os.path.exists(record) else json.load(open(record))

    def save_failed():
        with open(record, "w") as f:
            json.dump(failed, f, indent=1)

    extractor = Extractor(Archives(a.data), os.path.join(a.library, "data"), a.size)
    os.makedirs(os.path.join(a.library, "models", "textures"), exist_ok=True)
    jobs = []
    for n, (mesh, model) in enumerate(sorted(meshes.items())):
        out = os.path.join(a.library, *model.split("/"))
        if os.path.exists(out) or mesh in failed:
            continue
        why = extractor.mesh(mesh)
        if why:
            failed[mesh] = why
        else:
            jobs.append((os.path.join(a.library, "data", *mesh.split("\\")), out, mesh))
        if n % 1000 == 0:
            print("read", n, "of", len(meshes), flush=True)
    save_failed()
    read = time.time()
    print("to convert: %d; textures not readable: %s" % (len(jobs), dict(extractor.bad)), flush=True)
    convert(jobs, a, failed, save_failed)

    ready = [i for i in scenery if os.path.exists(os.path.join(a.library, *i["model"].split("/")))]
    for item in ready:
        del item["mesh"]
    with open(listed + ".part", "w") as f:
        json.dump({"units_per_metre": 70, "items": ready + enemies}, f, indent=1)
    os.replace(listed + ".part", listed)
    used = sum(os.path.getsize(os.path.join(top, f)) for top, _, files in os.walk(a.library) for f in files)
    print("%d entries (%d left out for a model that failed); read %.0f s, convert %.0f s, library %.1f GB"
          % (len(ready) + len(enemies), len(scenery) - len(ready), read - started, time.time() - read, used / 1e9))
    print("failures:", dict(collections.Counter(failed.values())))


if __name__ == "__main__":
    main()
