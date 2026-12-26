"""Four copies of the game, each with its own list, without Mod Organizer. Run only under `game.py claim --pc`, with the claim's id."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
OWN = HERE.parent; WORK = Path("E:/Games/Mods/Fallout 4/Stream Work/Own Lists")
sys.path.insert(0, str(OWN))
LIVE = Path("E:/Games/Mods/Fallout 4/Stream Work/_slots/game")
sys.path.insert(0, str(LIVE))
import game as g
from own_list import version
from pc import PC
PY = Path("C:/Users/alex/AppData/Local/Python/pythoncore-3.14-64/python.exe")
BASE = Path("E:/Games/Mods/Fallout 4/Fallout Iron Man"); GAME = Path("E:/Games/GOG Galaxy/Games/Fallout 4 GOTY")

class OwnPC(PC):
    def start(self, command, folder, env=None):
        n = env["IRONMAN_COPY"]
        to = self.out / f"copy-{n}" / f"files-{time.strftime('%H%M%S')}"
        to.parent.mkdir(parents=True, exist_ok=True)
        log = open(to.parent / "own_list.txt", "a")
        own = subprocess.Popen([str(PY), str(OWN/"own_list.py"), str(self.out/f"spec{n}.json"), str(to), "--", *command], env={**os.environ, **env},
                               cwd=str(HERE), stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(240):
            if (to/"started.json").exists():
                return json.loads((to/"started.json").read_text())["pid"]
            if own.poll() is not None: break
            time.sleep(0.5)
        raise g.Trouble(f"own_list for copy {n} ended: " + (to.parent/"own_list.txt").read_text()[-1500:])

    quietly = PC.start

class Own(g.Slots):
    def ensure_host(self, s, processes):
        if s["host"]: return False
        pid = self.pc.quietly([str(PY.with_name("pythonw.exe")), str(HERE/"trial2.py"), "host", str(self.pc.out)], str(HERE))
        time.sleep(1)
        me = next((p for p in self.pc.processes({"python", "pythonw"}) if p.pid == pid), None)
        if not me: return True
        s["host"] = [me.pid, me.started, self.clock()]
        return True

def slots(out):
    pc = OwnPC(); pc.out = Path(out)
    config = json.loads((LIVE/"config.json").read_text())
    state = Path(out)/"state"; state.mkdir(parents=True, exist_ok=True)
    return Own(state, {**config, "pause": 0}, pc)

def marks():
    """Size and time of every loose file that a test could change in the shared folders: mods, overwrite, profiles, settings."""
    found = {}
    docs = Path.home()/"Documents/My Games/Fallout4"
    for root in (BASE/"mods", BASE/"overwrite", BASE/"profiles", GAME):
        for d, _, files in os.walk(root):
            for f in files:
                p = os.path.join(d, f); st = os.stat(p); found[p] = (st.st_size, st.st_mtime_ns)
    for p in [*docs.glob("*.ini"), *docs.glob("*.txt"), Path.home()/"AppData/Local/Fallout4/plugins.txt"]:
        if p.exists(): st = p.stat(); found[str(p)] = (st.st_size, st.st_mtime_ns)
    return found

def main():
    if sys.argv[1] == "host":
        s = slots(sys.argv[2])
        try: s.host()
        except Exception as e: s.log(f"host failed: {e!r}"); raise
        return
    claim_pc, count = sys.argv[1], int(sys.argv[2])
    live = json.loads((LIVE/"state.json").read_text())["claims"].get(claim_pc)
    if not live or not live["pc"] or live["waiting"]: sys.exit("no --pc claim with this id")
    busy = PC().processes({"fallout4", "modorganizer", "f4se_loader"})
    if busy: sys.exit(f"still open: {busy}")
    print("f4se_loader in the game folder with Mod Organizer closed:", (GAME/"f4se_loader.exe").exists())
    out = WORK/"trial"/("game-"+time.strftime("%H%M%S")); out.mkdir(parents=True)
    # What differs: 1 nothing, 2 without Weapon Strength, 3 another first MCM value and a new plugin, 4 without Item Card Info
    mod3 = out/"mod3"; mod3.mkdir(); (mod3/"IronManCopyTest.esp").write_bytes(esp())
    changes = {1: {}, 2: {"without": ["Weapon Strength (dev only)"]}, 3: {"add": [str(mod3)]}, 4: {"without": ["Gun Noise (dev only)"]}}
    s = slots(out)
    base = s.installed()["version"]
    for n, c in changes.items():
        (out/f"spec{n}.json").write_text(json.dumps({"base": str(BASE), "game": str(GAME), "profile": "AI Tests", "usvfs": str(WORK/"usvfs_x64.dll"), "changes": c}))
        print("list", n, c, "build", version(base, c))
    t = time.time(); before = marks(); print(f"{len(before)} shared files noted in {time.time()-t:.0f} s")
    name, _ = s.claim("Own lists", "trial", slots=count, minutes=45)
    began = time.time()
    try:
        problems = s.start(name, "DebugRange")
        print(f"start took {time.time()-began:.0f} s, problems: {problems}")
        if not problems:
            for n in range(1, count+1):
                for plugin in ("WeaponStrength.esp", "GunNoise.esp", "IronManCopyTest.esp", "IronManRig.esp"):
                    a = s.send(name, [f'cgf "Game.IsPluginInstalled" "{plugin}"'], n)
                    print(n, plugin, [r["output"].strip() or r["error"] for r in a["results"]])
                a = s.send(name, ["player.getav health", "!state"], n); print(n, [str(r["output"])[:300] or r["error"] for r in a["results"]])
            free, gr = s.pc.free_memory(), s.pc.graphics(); print("free memory MB", free, "graphics", gr)
            time.sleep(60)
            print("after a minute, copies running:", s.status()["copies_running"], s.pc.graphics())
    finally:
        try: s.stop(name, out/"logs")
        finally: s.release(name)
    time.sleep(5)
    for n in range(1, count+1):
        for f in (out/f"copy-{n}").glob("files-*/started.json"): print(n, f.read_text())
        print(n, "written in its own folder:", sorted({str(x.relative_to(out/f'copy-{n}')) for x in (out/f'copy-{n}').rglob('*') if x.is_file() and x.stat().st_mtime > began})[:60])
    after = marks()
    print("SHARED FILES CHANGED:", sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))[:80])
    print("left running:", PC().processes({"fallout4", "f4se_loader", "modorganizer"}))
    print("host log:\n" + (out/"state/host.log").read_text() if (out/"state/host.log").exists() else "no host log")

def esp():
    """An empty light plugin."""
    import struct
    hedr = b"HEDR" + struct.pack("<HfiI", 12, 1.0, 0, 0x800); cnam = b"CNAM" + struct.pack("<H", 8) + b"IronMan\0"
    data = hedr + cnam
    return b"TES4" + struct.pack("<IIIIHH", len(data), 0x200, 0, 0, 131, 0) + data

if __name__ == "__main__":
    main()
