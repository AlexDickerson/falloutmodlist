"""Unpacks only the meshes and mesh archives of the wanted downloads, each into its own new folder."""
import json, subprocess, os
from pathlib import Path
here = Path(os.environ.get("SLEEVES_WORK", ".")).resolve()
downloads = Path(os.environ["SLEEVES_DOWNLOADS"])
out = here / "downloaded"
found = json.load(open(here / "archives.json"))
for n, name in enumerate(sorted({x["archive"] for v in found.values() for x in v})):
    target = out / f"{n:03d}"
    if target.exists():
        continue
    target.mkdir(parents=True)
    (out / f"{n:03d}.txt").write_text(name, encoding="utf-8")
    r = subprocess.run(["7z", "x", "-y", f"-o{target}", str(downloads / name), "*.nif", "*.ba2", "-r", "-xr!*Textures*.ba2"], capture_output=True)
    print(n, r.returncode, name, flush=True)
