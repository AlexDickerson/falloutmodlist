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
    ap.add_argument("--rebuild", action="store_true",
                    help="remake site.tscn from the site folder, dropping what was not exported")
    a = ap.parse_args()
    os.makedirs(a.project, exist_ok=True)
    copy = lambda src, *to: shutil.copytree(src, os.path.join(a.project, *to), dirs_exist_ok=True)
    copy(os.path.join(HERE, "godot", "addons"), "addons")
    copy(os.path.join(HERE, "godot", "headless"), "headless")
    copy(a.terrain3d, "addons", "terrain_3d")
    # Only what is new: a model an open scene uses is not replaced.
    for top, _, files in os.walk(os.path.join(a.library, "models")):
        to = os.path.join(a.project, "library", "models", os.path.relpath(top, os.path.join(a.library, "models")))
        os.makedirs(to, exist_ok=True)
        for name in files:
            if ".making" not in name and not name.endswith(".part") and not os.path.exists(os.path.join(to, name)):
                shutil.copy2(os.path.join(top, name), os.path.join(to, name))
    shutil.copy(os.path.join(a.library, "library.json"), os.path.join(a.project, "library"))
    if os.path.exists(os.path.join(a.library, "ground.dds")):
        shutil.copy(os.path.join(a.library, "ground.dds"), os.path.join(a.project, "library"))
    if a.after:
        shutil.copy(a.after, os.path.join(a.project, "after-export.json"))
    if not os.path.exists(os.path.join(a.project, "project.godot")):
        with open(os.path.join(a.project, "project.godot"), "w") as f:
            f.write(PROJECT)
    godot = [a.godot, "--headless", "--path", os.path.abspath(a.project)]
    started = time.time()
    subprocess.run(godot + ["--import"], check=True)
    imported = time.time()
    # A scene already there may hold work that was saved and never exported: leave it alone.
    if a.rebuild or not os.path.exists(os.path.join(a.project, "site.tscn")):
        subprocess.run(godot + ["--script", "res://headless/build.gd", "--",
                                os.path.abspath(a.site).replace("\\", "/")], check=True)
    built = time.time()
    # Drawing the palette pictures needs a real window, which closes by itself.
    subprocess.run([godot[0], "--position", "20000,20000", "--path", godot[3], "--script", "res://headless/thumbs.gd"], check=True)
    print("import %.0f s, build %.0f s, pictures %.0f s" % (imported - started, built - imported, time.time() - built))


if __name__ == "__main__":
    main()
