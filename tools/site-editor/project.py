"""Make (or refresh) the Godot project that edits one site.

    python project.py <project folder> <site folder> <library folder> --godot <godot console .exe>
        --terrain3d <addons/terrain_3d folder>

The project holds game data, so keep it out of the repo. Hand work lives in the site folder.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "sites"))
sys.path.append(HERE)

PROJECT = """config_version=5

[application]
config/name="Site editor"

[editor_plugins]
enabled=PackedStringArray("res://addons/terrain_3d/plugin.cfg", "res://addons/site_editor/plugin.cfg")

[rendering]
textures/vram_compression/import_etc2_astc=false
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("site")
    ap.add_argument("library")
    ap.add_argument("--godot", required=True)
    ap.add_argument("--terrain3d", required=True)
    ap.add_argument("--after", help="JSON list of commands that Export runs to build the plugin")
    a = ap.parse_args()
    os.makedirs(a.project, exist_ok=True)
    copy = lambda src, *to: shutil.copytree(src, os.path.join(a.project, *to), dirs_exist_ok=True)
    copy(os.path.join(HERE, "godot", "addons"), "addons")
    copy(os.path.join(HERE, "godot", "headless"), "headless")
    copy(a.terrain3d, "addons", "terrain_3d")
    copy(os.path.join(a.library, "models"), "library", "models")
    shutil.copy(os.path.join(a.library, "library.json"), os.path.join(a.project, "library"))
    if os.path.exists(os.path.join(a.library, "ground.dds")):
        shutil.copy(os.path.join(a.library, "ground.dds"), os.path.join(a.project, "library"))
    if a.after:
        shutil.copy(a.after, os.path.join(a.project, "after-export.json"))
    with open(os.path.join(a.project, "project.godot"), "w") as f:
        f.write(PROJECT)
    godot = [a.godot, "--headless", "--path", os.path.abspath(a.project)]
    started = time.time()
    subprocess.run(godot + ["--import"], check=True)
    imported = time.time()
    subprocess.run(godot + ["--script", "res://headless/build.gd", "--", os.path.abspath(a.site).replace("\\", "/")],
                   check=True)
    built = time.time()
    # Drawing the palette pictures needs a real window, which closes by itself.
    subprocess.run([godot[0], "--path", godot[3], "--script", "res://headless/thumbs.gd"], check=True)
    print("import %.0f s, build %.0f s, pictures %.0f s" % (imported - started, built - imported, time.time() - built))


if __name__ == "__main__":
    main()
