"""The part of the server slots that runs on the Linux server. server.py on the PC calls it over SSH; see SERVER.md.

python3 server_agent.py <folder> <command>          arguments as JSON on stdin, the answer as JSON on stdout

The folder holds: base/ (the game with the installed mod list), game/ (the plain game), prefix/ (a Wine prefix to copy),
proton/<one build>/, umu/umu/umu-run, slots/slot-N/ (made here) and build.json (what base/ holds).
Standard library only.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

DOCUMENTS = "drive_c/users/steamuser/Documents/My Games/Fallout4"
APPDATA = "drive_c/users/steamuser/AppData/Local/Fallout4"
# What the game or a mod writes to. Each copy gets a real file there instead of a link to the shared one.
WRITTEN = re.compile(r"(?i)^data/((f4se|mcm)/.*\.(ini|mem|toml|json)|celloffsetcache/.*)$")
PART = ".slots-part"       # a file that is still arriving; one stays behind when a sync is stopped
HEARTBEAT = 180             # seconds without a poll from the PC, after which a copy is ended
START_SECONDS = 300
MIN_FREE_MB, START_FREE_MB = 4000, 6000


def patch_case(spelled, target):
    """Linux keeps Textures and textures apart, so every folder takes the spelling that came first."""
    parts, out = target.split("/"), []
    for i, part in enumerate(parts):
        out.append(spelled.setdefault("/".join(parts[: i + 1]).lower(), part))
    return "/".join(out)


def free_mb():
    found = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())
    return int(found[1]) // 1024


def graphics():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return out.strip().replace(" ", "")
    except (OSError, subprocess.TimeoutExpired):
        return "0,0,0"


class Processes:
    """The processes of one copy are those whose environment names its Wine prefix."""

    def of(self, prefix):
        found, marks = [], {f"WINEPREFIX={prefix}", f"WINEPREFIX={prefix}/", f"WINEPREFIX={prefix}/pfx", f"WINEPREFIX={prefix}/pfx/"}
        for entry in os.listdir("/proc"):
            if not entry.isdigit() or int(entry) == os.getpid():
                continue
            try:
                env = Path(f"/proc/{entry}/environ").read_bytes().decode(errors="replace").split("\0")
                if marks.intersection(env):
                    words = Path(f"/proc/{entry}/cmdline").read_bytes().decode(errors="replace").split("\0")
                    status = Path(f"/proc/{entry}/status").read_text()
                    rss = re.search(r"VmRSS:\s+(\d+)", status)
                    found.append({"pid": int(entry), "game": words[0].lower().endswith("fallout4.exe"), "rss_mb": int(rss[1]) // 1024 if rss else 0})
            except OSError:
                pass            # gone meanwhile, or another user's
        return found

    def end(self, prefix, sleep=time.sleep):
        for sign in (signal.SIGTERM, signal.SIGKILL):
            for p in self.of(prefix):
                try:
                    os.kill(p["pid"], sign)
                except OSError:
                    pass
            for _ in range(16):
                if not self.of(prefix):
                    return True
                sleep(0.5)
        return not self.of(prefix)


class Agent:
    def __init__(self, root, processes=None, clock=time.time, sleep=time.sleep):
        self.root, self.processes, self.clock, self.sleep = Path(root), processes or Processes(), clock, sleep

    def slot(self, n):
        return self.root / "slots" / f"slot-{int(n)}"

    def prefix(self, n):
        return self.slot(n) / "prefix"

    def copy_folder(self, n):
        return self.prefix(n) / DOCUMENTS / "F4SE" / "AITests" / f"copy-{int(n)}"

    def read(self, file, otherwise=None):
        try:
            return json.loads(Path(file).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return otherwise

    def write(self, file, value):
        temp = Path(f"{file}.tmp")
        temp.write_text(json.dumps(value), encoding="utf-8")
        os.replace(temp, file)

    def running(self):
        slots = self.root / "slots"
        return sorted(int(f.name[5:]) for f in slots.glob("slot-*") if self.processes.of(str(self.prefix(f.name[5:])))) if slots.is_dir() else []

    # ------------------------------------------------------------ what the server holds
    def info(self, _=None):
        return {"build": self.read(self.root / "build.json"), "written": self.read(self.root / "written.json", []), "running": self.running(), "free_mb": free_mb(), "graphics": graphics(),
                "disk_free_mb": shutil.disk_usage(self.root).free // 1048576}

    def listing(self, _=None):
        """Every file and folder of base/, to compare the PC's list with and to keep its spelling."""
        base, files, folders = self.root / "base", {}, []
        for folder, inner, names in os.walk(base):
            for name in inner:
                folders.append((Path(folder) / name).relative_to(base).as_posix())
            for name in names:
                path = Path(folder) / name
                stat = path.stat()
                files[path.relative_to(base).as_posix()] = [stat.st_size, int(stat.st_mtime)]
        return {"files": files, "folders": folders}

    def inside(self, tree, name):
        path = Path(os.path.normpath(tree / name))
        if tree not in path.parents:
            raise ValueError(f"outside the tree: {name}")
        return path

    def remove(self, tree, names):
        """Takes files out of a tree. Where one covered a file of the plain game, that one comes back."""
        for name in names:
            path, plain = self.inside(tree, name), self.inside(self.root / "game", name)
            path.unlink(missing_ok=True)
            if plain.is_file():
                os.link(plain, path)

    def sync_begin(self, args):
        """From here until sync_commit the server holds no build, so no test starts on a half copied one."""
        if running := self.running():
            raise RuntimeError(f"copies {running} are running")
        (self.root / "build.json").unlink(missing_ok=True)
        # Everything that syncs may have put there, also one that is cut off: the next one removes what the list no longer has.
        self.write(self.root / "written.json", sorted(set(self.read(self.root / "written.json", [])) | set(args.get("adding", []))))
        shutil.rmtree(self.root / "slots", ignore_errors=True)     # their links would keep old files alive
        self.remove(self.root / "base", args.get("remove", []))
        for left in (self.root / "base").rglob(f"*{PART}"):
            left.unlink()
        return {}

    def sync_commit(self, args):
        self.write(self.root / "written.json", args["written"])
        self.write(self.root / "build.json", args["build"])
        return {}

    def receive(self, tree, stream):
        """Unpacks a tar stream into base/ or a slot's tree. A file is replaced, never written into: it may be a link."""
        to = self.root / "base" if tree == "base" else self.slot(tree) / "game"
        count = 0
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                path = self.inside(to, member.name)
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_name(path.name + PART)
                with tar.extractfile(member) as source, open(temp, "wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
                os.utime(temp, (member.mtime, member.mtime))
                os.replace(temp, path)
                count += 1
        return {"files": count}

    # ------------------------------------------------------------ one copy
    def link_tree(self, source, target):
        for folder, _, names in os.walk(source):
            to = target / Path(folder).relative_to(source)
            to.mkdir(parents=True, exist_ok=True)
            for name in names:
                path, rel = Path(folder) / name, (Path(folder) / name).relative_to(source).as_posix()
                (shutil.copy2 if WRITTEN.match(rel) else os.link)(path, to / name)

    def prepare(self, args):
        """A new tree for a slot: links to base/, without the files that this claim's list lacks."""
        n = args["slot"]
        if self.processes.of(str(self.prefix(n))):
            raise RuntimeError(f"a copy still runs in slot {n}")
        game = self.slot(n) / "game"
        shutil.rmtree(game, ignore_errors=True)
        self.link_tree(self.root / "base", game)
        self.remove(game, args.get("remove", []))
        if not self.prefix(n).is_dir():
            shutil.copytree(self.root / "prefix", self.prefix(n), symlinks=True)
            if (self.prefix(n) / "pfx").is_symlink():
                (self.prefix(n) / "pfx").unlink()
                (self.prefix(n) / "pfx").symlink_to(self.prefix(n))
        return {}

    def start(self, args):
        """Writes the copy's settings and plan, and leaves a keeper behind that runs it."""
        n = args["slot"]
        if free_mb() < START_FREE_MB:
            raise RuntimeError("the server has too little free memory for another copy")
        documents, appdata = self.prefix(n) / DOCUMENTS, self.prefix(n) / APPDATA
        shutil.rmtree(documents / "F4SE", ignore_errors=True)
        self.copy_folder(n).mkdir(parents=True)
        appdata.mkdir(parents=True, exist_ok=True)
        for name, text in args["ini"].items():
            (documents / Path(name).name).write_bytes(text.encode("cp1252", "replace"))
        (appdata / "plugins.txt").write_bytes(args["plugins"].encode("utf-8"))
        (self.copy_folder(n) / "plan.txt").write_text(args["plan"], encoding="utf-8", newline="\n")
        for old in ("keeper.json", "beat"):
            (self.slot(n) / old).unlink(missing_ok=True)
        (self.slot(n) / "beat").touch()
        self.write(self.slot(n) / "job.json", {k: args[k] for k in ("slot", "env", "draw_every", "minutes")} | {"token": secrets.token_hex(4)})
        with open(self.slot(n) / "keeper.log", "wb") as log:
            subprocess.Popen([sys.executable, __file__, str(self.root), "keep", str(int(n))],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        return {}

    def game_command(self, job):
        proton = sorted((self.root / "proton").iterdir())[-1]
        env = {**os.environ, "DISPLAY": ":1", "XAUTHORITY": "/run/claude-x/auth", "WINEPREFIX": str(self.prefix(job["slot"])),
               "PROTONPATH": str(proton), "GAMEID": "umu-default", "STORE": "gog", "PROTONFIXES_DISABLE": "1", "DXVK_FILTER_DEVICE_NAME": "NVIDIA",
               # Wine lacks the time zone calls that AITestRunner makes, so the PC's library sits next to the game.
               "WINEDLLOVERRIDES": "msvcp140_atomic_wait=n,b",
               "IRONMAN_COPY": str(job["slot"]), "IRONMAN_DRAW_EVERY": str(job["draw_every"]), **job["env"]}
        return ["python3", str(self.root / "umu" / "umu" / "umu-run"), "./f4se_loader.exe", "-forcesteamloader"], env, self.slot(job["slot"]) / "game"

    def launch(self, job):
        command, env, folder = self.game_command(job)
        with open(self.slot(job["slot"]) / "umu.log", "wb") as log:
            return subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)

    def keep(self, n):
        """Runs as long as the copy. Keeps its plan fresh, and ends it when the PC stops asking about it or memory runs short."""
        job, state = self.read(self.slot(n) / "job.json"), {"started": self.clock(), "seen": False, "why": ""}
        self.launch(job)
        while True:
            self.sleep(3)
            if (self.read(self.slot(n) / "job.json") or {}).get("token") != job["token"]:
                return                  # a later start took the slot over
            game = any(p["game"] for p in self.processes.of(str(self.prefix(n))))
            now = self.clock()
            state["seen"] |= game
            if state["seen"] and not game:
                break
            if not state["seen"] and now - state["started"] > START_SECONDS:
                state["why"] = f"the game did not start within {START_SECONDS // 60} minutes"
            elif now - (self.slot(n) / "beat").stat().st_mtime > HEARTBEAT:
                state["why"] = "the PC stopped asking about it"
            elif now - state["started"] > job["minutes"] * 60:
                state["why"] = f"not finished after {job['minutes']:g} minutes"
            elif free_mb() < MIN_FREE_MB:
                state["why"] = "the server ran short of memory"
            if state["why"]:
                break
            for plan in [self.copy_folder(n) / "plan.txt"]:
                if plan.exists():
                    os.utime(plan)
        (self.copy_folder(n) / "plan.txt").unlink(missing_ok=True)
        self.processes.end(str(self.prefix(n)))
        self.write(self.slot(n) / "keeper.json", state | {"token": job["token"]})

    def poll(self, args):
        """Also the heartbeat: a copy that isn't polled is ended."""
        found = {}
        for n in args["slots"]:
            if (beat := self.slot(n) / "beat").exists():
                os.utime(beat)
            job, done = self.read(self.slot(n) / "job.json"), self.read(self.slot(n) / "keeper.json")
            processes = self.processes.of(str(self.prefix(n)))
            trace = self.copy_folder(n) / "trace.tsv"
            text = trace.read_text(encoding="utf-8", errors="replace") if trace.exists() else ""
            found[str(n)] = {"states": re.findall(r"(?m)^suite\t(finished|ready|stopped.*)", text),
                             "quiet": self.clock() - trace.stat().st_mtime if trace.exists() else None,
                             "over": bool(job and done and done.get("token") == job["token"]), "why": (done or {}).get("why", ""),
                             "rss_mb": sum(p["rss_mb"] for p in processes), "pid": next((p["pid"] for p in processes if p["game"]), 0)}
        return {"slots": found, "free_mb": free_mb(), "graphics": graphics()}

    def stop(self, args):
        """Lets the game close by itself, so that it puts its settings back, and ends it if it doesn't."""
        for n in args["slots"]:
            if self.copy_folder(n).is_dir() and args.get("wait", True):
                (self.copy_folder(n) / "stop.txt").touch()
        for _ in range(30 if args.get("wait", True) else 0):
            if not any(p["game"] for n in args["slots"] for p in self.processes.of(str(self.prefix(n)))):
                break
            self.sleep(1)
        left = []
        for n in args["slots"]:
            (self.slot(n) / "job.json").unlink(missing_ok=True)        # its keeper leaves
            if self.slot(n).is_dir() and not self.processes.end(str(self.prefix(n))):
                left.append(n)
        return {"left": left}

    def send(self, args):
        box = self.copy_folder(args["slot"]) / "ConsoleBridge"
        if not (box / "ready.json").exists():
            raise RuntimeError("this copy has no console; it isn't running, or Console Bridge is off")
        request = f"slots-{secrets.token_hex(4)}"
        temp = box / "inbox" / f"{request}.tmp"
        temp.write_text("\n".join(args["commands"]) + "\n", encoding="utf-8")
        os.replace(temp, temp.with_suffix(".txt"))
        answer, deadline = box / "outbox" / f"{request}.json", self.clock() + args["seconds"]
        while not answer.exists():
            if self.clock() > deadline:
                raise RuntimeError(f"no answer within {args['seconds']:g} s")
            os.utime(self.slot(args["slot"]) / "beat")
            self.sleep(0.5)
        return json.loads(answer.read_text(encoding="utf-8"))

    def saved(self, args):
        """When the newest save of this name was written, for check.py, which loads only what it has just saved."""
        found = [f.stat().st_mtime for f in (self.prefix(args["slot"]) / DOCUMENTS).rglob(f"{Path(args['name']).name}.fos")]
        return {"mtime": max(found), "age": max(0, self.clock() - max(found))} if found else {}

    def collect(self, args, stream):
        """A tar stream of the copy's recording and logs. A plugin's own copy log wins over the shared one."""
        n = args["slot"]
        found = {}
        for folder in (self.prefix(n) / DOCUMENTS / "F4SE", self.copy_folder(n)):
            for file in [*folder.glob("*.log"), *folder.glob("trace.tsv")]:
                if not re.search(r"\.\d+\.log$", file.name):
                    found[file.name] = file
        with tarfile.open(fileobj=stream, mode="w|") as tar:
            for name, file in sorted(found.items()):
                tar.add(file, arcname=name)


def main(argv):
    root, command = argv[0], argv[1]
    agent = Agent(root)
    if command == "keep":
        agent.keep(int(argv[2]))
        return
    try:
        if command == "receive":
            answer = agent.receive(argv[2], sys.stdin.buffer)
        else:
            args = json.loads(sys.stdin.buffer.read() or b"{}")
            if command == "collect":
                agent.collect(args, sys.stdout.buffer)
                return
            if command not in ("info", "listing", "sync_begin", "sync_commit", "prepare", "start", "poll", "stop", "send", "saved"):
                raise ValueError(f"no such command: {command}")
            answer = getattr(agent, command)(args)
    except (OSError, RuntimeError, ValueError, KeyError, tarfile.TarError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(answer))


if __name__ == "__main__":
    main(sys.argv[1:])
