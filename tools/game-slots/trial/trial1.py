"""Four file systems at once, no game: does each program see its own list, and do its writes stay in its own folder?"""
import json, subprocess, sys, time, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
OWN = HERE.parent; WORK = Path("E:/Games/Mods/Fallout 4/Stream Work/Own Lists")
BASE = Path("E:/Games/Mods/Fallout 4/Fallout Iron Man"); GAME = Path("E:/Games/GOG Galaxy/Games/Fallout 4 GOTY")
out = WORK / "trial" / time.strftime("%H%M%S"); out.mkdir(parents=True)
watch = [BASE/"overwrite/MCM/Settings/WeaponStrength.ini", BASE/"profiles/AI Tests/plugins.txt", BASE/"profiles/AI Tests/fallout4prefs.ini",
         *Path.home().glob("Documents/My Games/Fallout4/*.ini"), Path.home()/"AppData/Local/Fallout4/plugins.txt"]
md = lambda f: hashlib.md5(f.read_bytes()).hexdigest() if f.exists() else None
keep = watch[0].read_bytes()
before = {str(f): md(f) for f in watch}
top = {str(d): sorted(x.name for x in d.iterdir()) for d in (GAME, GAME/"Data", GAME/"Data/F4SE/Plugins", BASE/"overwrite", BASE/"overwrite/F4SE/Plugins")}
probe = out / "probe.cmd"
probe.write_text(r"""@echo off
cd /d "%~1"
if not exist Data\IronManCopy.txt echo NO FILE SYSTEM & exit /b 9
type Data\IronManCopy.txt
echo plugins=
%SystemRoot%\System32\find.exe /c "*" "%LOCALAPPDATA%\Fallout4\plugins.txt"
%SystemRoot%\System32\find.exe "IronManCopy" "%LOCALAPPDATA%\Fallout4\plugins.txt"
dir /b Data\F4SE\Plugins\*.dll | %SystemRoot%\System32\find.exe /c ".dll"
if exist f4se_loader.exe echo loader seen
if exist Data\MCM\Settings\WeaponStrength.ini echo settings seen
if exist Data\IronManLoadouts.esp echo a mod is seen
if exist Data\WeaponStrength.esp echo ws
echo from-%2> Data\IronManWrite.txt
>> Data\MCM\Settings\WeaponStrength.ini echo ; changed by %2
type Data\MCM\Settings\WeaponStrength.ini
ping -n 12 127.0.0.1 >nul
type Data\IronManWrite.txt
type Data\MCM\Settings\WeaponStrength.ini
""", newline="\r\n")
jobs = []
for n in range(1, 5):
    mod = out / f"mod{n}"; mod.mkdir()
    (mod/"IronManCopy.txt").write_text(f"list {n}\n"); (mod/f"IronManCopy{n}.esp").write_bytes(b"")
    spec = out / f"spec{n}.json"
    spec.write_text(json.dumps({"base": str(BASE), "game": str(GAME), "profile": "AI Tests", "usvfs": str(WORK/"usvfs_x64.dll"),
        "changes": {"add": [str(mod)], "without": ["Weapon Strength (dev only)"] if n == 1 else []}}))
    log = open(out / f"out{n}.txt", "w")
    jobs.append(subprocess.Popen([sys.executable, str(OWN/"own_list.py"), str(spec), str(out/f"copy{n}"), "--", "cmd.exe", "/c", "call", str(probe), str(GAME), str(n)],
        stdout=log, stderr=subprocess.STDOUT))
for n, j in enumerate(jobs, 1):
    try: print(n, "exit", j.wait(180))
    except subprocess.TimeoutExpired: print(n, "TIMEOUT"); j.kill()
for n in range(1, 5):
    print(f"--- {n}", (out/f"copy{n}/started.json").read_text() if (out/f"copy{n}/started.json").exists() else "not started")
    print((out/f"out{n}.txt").read_text(errors="replace"))
    print("written:", [str(f.relative_to(out/f"copy{n}/overwrite")) for f in (out/f"copy{n}/overwrite").rglob("IronMan*")])
changed = watch[0].read_bytes() != keep
if changed: watch[0].write_bytes(keep); print("PUT BACK the shared settings file")
print("files changed outside:", [f for f, m in before.items() if md(Path(f)) != m])
print("new files outside:", {d: sorted(set(x.name for x in Path(d).iterdir()) ^ set(v)) for d, v in top.items() if sorted(x.name for x in Path(d).iterdir()) != v})
