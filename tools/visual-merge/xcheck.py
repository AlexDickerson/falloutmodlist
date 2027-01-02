"""python -B xcheck.py before|after [storms] : xEdit's own error check of the merged mods' plugins, and of the merged one.

Needs a claimed heavy slot. Works on copies in the folder "xedit" beside the work folder; never touches the live folder."""
import shutil, subprocess, sys
from pathlib import Path
side = sys.argv[1]
storms = "storms" in sys.argv[2:]          # the second step: storms.txt, built by storms.py
top = Path(__file__).resolve().parents[1]; stream = top.parent; x = top / "xedit"; data = x / "Data"; scr = x / "Edit Scripts"
old = stream / "Gun Merge/xedit"
for d in (data, scr, x / "Temp", x / "Backup"): d.mkdir(parents=True, exist_ok=True)
if not (x / "xFOEdit.exe").exists(): shutil.copy2(old / "xFOEdit.exe", x)
shutil.copyfile(old / "Edit Scripts/CheckErrors.pas", scr / "CheckErrors.pas")
for f in (stream / "_tools/ClaudeMasters.pas", old / "Edit Scripts/ClaudeMasters.pas"):
    if f.exists(): shutil.copyfile(f, scr / f.name)
for f in data.glob("*.es[lp]"): f.unlink()
for f in (old / "Data").iterdir():                            # the game's own files
    if f.name.lower().startswith(("fallout4.", "dlc")) and not (data / f.name).exists(): shutil.copyfile(f, data / f.name)
if not (data / "Strings").exists(): shutil.copytree(old / "Data/Strings", data / "Strings")
for f in (stream / "_live-plugins").glob("*.es[plm]"): shutil.copyfile(f, data / f.name)
lst = top / "ready/profile/plugins.txt" if side == "after" and not storms else stream / "_live-plugins/plugins.txt"
if side == "before" and not lst.exists(): sys.exit("no plugins.txt in the snapshot")
sources = {l.strip().lower() for l in open(Path(__file__).with_name("storms.txt" if storms else "visuals.txt"), encoding="utf-8") if l.strip()}
if side == "after":
    for f in [top / ("storms/build" if storms else "build") / "IronManVisuals.esp", *((top / "storms/build/relinked").glob("*.es[plm]") if storms else ())]:
        shutil.copyfile(f, data / f.name)
names = [l[1:].strip() for l in open(lst, encoding="utf-8-sig") if l[0] == "*"]
names = [n for n in names if (data / n).exists() and not (storms and side == "after" and n.lower() in sources - {"ironmanvisuals.esp"})]
want = {"ironmanvisuals.esp"} if side == "after" else sources
if storms: want |= {"ironmandarkness.esp", "ironmanenemystats.esp"}
side = "storms-" + side if storms else side
(scr / "targets.txt").write_text("\n".join(n for n in names if n.lower() in want) + "\n")
(x / "plugins.txt").write_text("".join("*" + n + "\n" for n in names), encoding="utf-8")
for f in ("report.txt", "errors.txt"): (scr / f).unlink(missing_ok=True)
r = subprocess.run(["pwsh", "-NoProfile", "-File", str(stream / "_tools/Run-xEdit.ps1"), "-XEdit", str(x / "xFOEdit.exe"), "-Script", str(scr / "CheckErrors.pas"), "-Data", str(data), "-Plugins", str(x / "plugins.txt"),
    "-Temp", str(x / "Temp"), "-Backup", str(x / "Backup"), "-Report", str(scr / "report.txt"), "-Log", str(x / f"{side}.log"), "-NoBuildRefs", "-TimeoutSec", "1200"])
for f in ("report", "errors"):
    if (scr / f"{f}.txt").exists(): shutil.copyfile(scr / f"{f}.txt", top / f"work/xedit-{side}-{f}.txt")
print((top / f"work/xedit-{side}-report.txt").read_text())
sys.exit(r.returncode)
