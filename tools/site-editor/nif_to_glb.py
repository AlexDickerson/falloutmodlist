"""Runs inside headless Blender: turn each [nif, glb] pair of a job list into a glTF file, in metres."""
import json
import sys
import traceback

import bpy

UNITS_PER_METRE = 70.0

bpy.ops.preferences.addon_enable(module="io_scene_nifly")
jobs = json.load(open(sys.argv[sys.argv.index("--") + 1]))
done = 0
for nif, glb in jobs:
    try:
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.ops.preferences.addon_enable(module="io_scene_nifly")
        bpy.ops.import_scene.pynifly(filepath=nif, blender_xf=False, import_collisions=False,
                                     import_animations=False, import_tris=False)
        # Keep what is drawn: collision shapes, markers and empties stay behind.
        for obj in list(bpy.data.objects):
            if obj.type != "MESH" or obj.name.startswith(("bhk", "EditorMarker", "Collision")):
                if obj.type == "MESH":
                    bpy.data.objects.remove(obj)
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        if not meshes:
            print("NOTHING", nif)
            continue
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
        bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_yup=True, export_apply=False,
                                  export_animations=False, export_skins=False, export_image_format="AUTO")
        done += 1
        print("OK", glb, flush=True)
    except Exception:
        print("FAILED", nif)
        traceback.print_exc()
print("converted", done, "of", len(jobs))
