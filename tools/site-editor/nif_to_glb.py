"""Runs inside headless Blender: turn each [nif, glb] pair of a job list into a glTF file, in metres.

Textures are written once each into a textures folder beside the glTF files and shared by name, so a
texture that a hundred models use is stored and imported once.
"""
import hashlib
import json
import os
import struct
import sys
import traceback

import bpy

UNITS_PER_METRE = 70.0


def share_textures(made, out):
    """Move the images of a .glb into files named after their content, and write the rest as `out`."""
    with open(made, "rb") as f:
        data = f.read()
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + length])
    blob = data[28 + length:]
    views = doc.get("bufferViews", [])
    folder = os.path.join(os.path.dirname(out), "textures")
    os.makedirs(folder, exist_ok=True)
    gone = set()
    for image in doc.get("images", []):
        if "bufferView" not in image:
            continue
        view = views[image["bufferView"]]
        raw = blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
        name = hashlib.sha1(raw).hexdigest()[:20] + (".jpg" if image.get("mimeType") == "image/jpeg" else ".png")
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            part = "%s.%d" % (path, os.getpid())
            with open(part, "wb") as f:
                f.write(raw)
            os.replace(part, path)
        gone.add(image.pop("bufferView"))
        image.pop("mimeType", None)
        image["uri"] = "textures/" + name
    kept, renumber, packed = [], {}, bytearray()
    for i, view in enumerate(views):
        if i in gone:
            continue
        renumber[i] = len(kept)
        raw = blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
        packed += b"\0" * (-len(packed) % 4)
        kept.append(dict(view, byteOffset=len(packed)))
        packed += raw
    for accessor in doc.get("accessors", []):
        for holder in (accessor, accessor.get("sparse", {}).get("indices", {}),
                       accessor.get("sparse", {}).get("values", {})):
            if "bufferView" in holder:
                holder["bufferView"] = renumber[holder["bufferView"]]
    doc["bufferViews"] = kept
    doc["buffers"] = [{"byteLength": len(packed)}]
    head = json.dumps(doc, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    packed += b"\0" * (-len(packed) % 4)
    with open(out + ".part", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(packed)))
        f.write(struct.pack("<I4s", len(head), b"JSON") + head)
        f.write(struct.pack("<I4s", len(packed), b"BIN\0") + packed)
    os.replace(out + ".part", out)
    os.remove(made)


def one(nif, glb):
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.preferences.addon_enable(module="io_scene_nifly")
    bpy.ops.import_scene.pynifly(filepath=nif, blender_xf=False, import_collisions=False,
                                 import_animations=False, import_tris=False)
    # Keep what is drawn: collision shapes, markers and empties stay behind.
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and ("EditorMarker" in obj.name or obj.name.startswith(("bhk", "Collision"))):
            bpy.data.objects.remove(obj)
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data.polygons]
    if not meshes:
        return "nothing to draw in it"
    root = bpy.data.objects.new("root", None)
    bpy.context.scene.collection.objects.link(root)
    for obj in meshes:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_world = world
    for obj in list(bpy.data.objects):
        if obj not in meshes and obj is not root:
            bpy.data.objects.remove(obj)
    root.scale = (1 / UNITS_PER_METRE,) * 3
    made = glb[:-4] + ".making.glb"
    bpy.ops.export_scene.gltf(filepath=made, export_format="GLB", export_yup=True, export_apply=False,
                              export_animations=False, export_skins=False, export_image_format="AUTO")
    share_textures(made, glb)
    return None


def main():
    bpy.ops.preferences.addon_enable(module="io_scene_nifly")
    jobs = json.load(open(sys.argv[sys.argv.index("--") + 1]))
    for nif, glb in jobs:
        print("START", nif, flush=True)
        try:
            why = one(nif, glb)
            if why:
                print("NOTHING %s :: %s" % (nif, why), flush=True)
        except Exception as error:
            traceback.print_exc()
            print("\nFAILED %s :: %s: %s" % (nif, type(error).__name__, str(error).strip().split("\n")[-1][:150]),
                  flush=True)
        print("\nDONE", nif, flush=True)


main()
