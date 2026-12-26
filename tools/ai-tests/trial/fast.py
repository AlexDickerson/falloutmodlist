"""Trial: how fast do the AI tests run with a fixed step per frame, and with how many copies? Removed once game.py can do it.

python fast.py <claim id of a --pc claim> <settings.json> <empty results folder> <mode> [<mode> ...]

A mode is copies, then letters: f fixed step and no frame cap, u world not drawn, p each copy pinned to its own cores,
l lowest graphics (low_ini in settings.json: {file: {section: {key: value}}}), s4 at most 4 times real time,
k1 one path per frame, tied to the frames. For example 4fuls4k1.
So 1 is what tests do today, 4fu is four fast copies. settings.json: own_lists (a clone's tools/game-slots with own_list.py),
slots (the live slot tool), python, usvfs, base, game, plan, add_fast and add_normal (folders laid over the
installed mods in the modes with and without f). No live file is changed: each copy gets its own list.
"""
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
S = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
sys.path[:0] = [S["slots"], S["own_lists"]]
import game as g            # noqa: E402
from pc import PC           # noqa: E402

CORES = 8


def powershell(text):
    return subprocess.run(["powershell", "-NoProfile", "-Command", text], capture_output=True, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout


def option(mode, letter):
    found = re.search(letter + r"(\d+)", mode)
    return found[1] if found else "0"


class OwnPC(PC):
    def start(self, command, folder, env=None):
        n = int(env["IRONMAN_COPY"])
        env = {**os.environ, **env, "IRONMAN_FIXED_STEP": "60" if "f" in self.mode else "0",
               "IRONMAN_SPEED": option(self.mode, "s"), "IRONMAN_PATHS": option(self.mode, "k")}
        to = self.out / f"own-{n}" / f"files-{time.strftime('%H%M%S')}"
        to.parent.mkdir(parents=True, exist_ok=True)
        with open(to.parent / "own_list.txt", "a") as log:
            own = subprocess.Popen([S["python"], str(Path(S["own_lists"]) / "own_list.py"), str(self.out / "spec.json"), str(to), "--", *command],
                                   env=env, cwd=S["own_lists"], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(240):
            if (to / "started.json").exists():
                return json.loads((to / "started.json").read_text())["pid"]
            if own.poll() is not None:
                break
            time.sleep(0.5)
        raise g.Trouble(f"own_list for copy {n} ended: " + (to.parent / "own_list.txt").read_text()[-1500:])

    quietly = PC.start


class Own(g.Slots):
    def ensure_host(self, s, processes):
        if s["host"]:
            return False
        pid = self.pc.quietly([str(Path(S["python"]).with_name("pythonw.exe")), str(HERE), "host", sys.argv[2], str(self.pc.out), self.pc.mode], str(HERE.parent))
        time.sleep(1)
        me = next((p for p in self.pc.processes({"python", "pythonw"}) if p.pid == pid), None)
        if me:
            s["host"] = [me.pid, me.started, self.clock()]
        return True


def slots(out, mode):
    pc = OwnPC()
    pc.out, pc.mode = Path(out), mode
    state = pc.out / "state"
    state.mkdir(parents=True, exist_ok=True)
    config = json.loads((Path(S["slots"]) / "config.json").read_text())
    return Own(state, {**config, "pause": 0, "slots": 8}, pc)


def watch(tool, out, mode, over):
    """Pins the copies if asked, and notes the processor time of every thread of every copy each 5 seconds."""
    pinned = set()
    with open(out / "threads.csv", "w") as f:
        f.write("time,pid,copy,thread,started,cpu_seconds\n")
        while not over.wait(5):
            with tool.state() as (s, _):
                games = {int(n): v["process"][0] for n, v in s["games"].items()}
            for n, pid in games.items():
                if "p" in mode and pid not in pinned:
                    share = 2 * max(1, CORES // int(re.match(r"\d+", mode)[0]))     # whole cores: core n is processors 2n and 2n + 1
                    powershell(f"(Get-Process -Id {pid}).ProcessorAffinity = {((1 << share) - 1) << share * (n - 1)}")
                    pinned.add(pid)
                now = time.time()
                for line in powershell(f"(Get-Process -Id {pid}).Threads | % {{ try {{ \"$($_.Id),$($_.StartTime.Ticks),$($_.TotalProcessorTime.TotalSeconds)\" }} catch {{}} }}").splitlines():
                    f.write(f"{now:.2f},{pid},{n},{line}\n")
            f.flush()


def report(out, mode):
    print(f"== {mode}")
    ends, starts, count = [], [], 0
    for trace in sorted(out.glob("results/copy-*/trace.tsv")):
        game, real, fps, worst, resets, now, wall, ended = 0.0, 0.0, [], [], [], False, None, None
        clock, paths = [], []
        for line in trace.read_text(encoding="utf-8", errors="replace").splitlines():
            kind, *r = line.split("\t")
            if kind == "run":
                now, wall, clock = True, datetime.fromisoformat(r[2]), []
                starts.append(wall)
            elif kind == "clock":
                clock.append((float(r[0]), datetime.fromisoformat(r[1])))
            elif kind == "end":
                now, count = False, count + (r[1] == "done")
                if clock:
                    game += clock[-1][0] - clock[0][0]
                    real += (clock[-1][1] - clock[0][1]).total_seconds()
                    ends.append(clock[-1][1])
            elif kind == "paths" and now:
                paths.append([float(x) for x in r])
            elif kind == "frames" and now:
                fps.append(int(r[1]) / float(r[0]))
                worst.append(float(r[3]))
            elif kind == "suite" and r[0].startswith(("stopped", "finished", "every frame", "real time")):
                print("  ", trace.parent.name, *r)
        if fps:
            print(f"   {trace.parent.name}: median {statistics.median(fps):.0f} fps, slowest {min(fps):.0f}, longest frame {max(worst):.0f} ms" +
                  (f", {game:.0f} game s in {real:.0f} real s = {game / real:.2f}x" if real else ""))
        if paths:
            print(f"      paths: at most {max(p[2] for p in paths):.0f} waiting (median {statistics.median(p[2] for p in paths):.0f}), "
                  f"{sum(p[3] for p in paths) / sum(p[1] for p in paths):.2f} pauses a frame of {statistics.median(p[4] for p in paths):.2f} ms, "
                  f"frames held {statistics.mean(p[5] for p in paths):.2f} ms")
    print(f"   {count} runs done")
    rows = [line.split(",") for line in (out / "threads.csv").read_text().splitlines()[1:]]
    for pid in dict.fromkeys(r[1] for r in rows):
        own = [r for r in rows if r[1] == pid and len(r) == 6 and r[5]]
        times = sorted({float(r[0]) for r in own})
        times = [t for t in times if t > times[0] + 60] or times      # after loading
        first, last = ({r[3]: float(r[5]) for r in own if float(r[0]) == t} for t in (times[0], times[-1]))
        oldest = min((r for r in own if r[4]), key=lambda r: int(r[4]))[3]
        span = times[-1] - times[0]
        if span:
            use = sorted(((last[t] - first.get(t, 0)) / span, t) for t in last)[::-1]
            print(f"   copy {own[0][2]}: {sum(u for u, _ in use):.2f} cores in all; busiest threads " +
                  ", ".join(f"{u:.0%}{' (first thread)' if t == oldest else ''}" for u, t in use[:6]))
    load = [line.split(",") for line in (out / "results" / "load.csv").read_text().splitlines()[1:]]
    if load:
        print(f"   least free memory {min(int(r[5]) for r in load)} MB; graphics load, video memory: {load[len(load) // 2][6:]}")


def main():
    if sys.argv[1] == "host":
        tool = slots(sys.argv[3], sys.argv[4])
        try:
            tool.host()
        except Exception as e:
            tool.log(f"host failed: {e!r}")
            raise
        return
    claim = json.loads((Path(S["slots"]) / "state.json").read_text())["claims"].get(sys.argv[1])
    if not claim or not claim["pc"] or claim["waiting"]:
        sys.exit("no --pc claim with this id")
    for mode in sys.argv[4:]:
        if busy := PC().processes({"fallout4", "modorganizer", "f4se_loader"}):
            sys.exit(f"still open: {busy}")
        copies = int(re.match(r"\d+", mode)[0])
        out = Path(sys.argv[3]) / mode
        out.mkdir(parents=True)
        (out / "spec.json").write_text(json.dumps({"base": S["base"], "game": S["game"], "profile": "AI Tests", "usvfs": S["usvfs"],
                                                  "changes": {"add": S["add_fast" if "f" in mode else "add_normal"], **({"without": S.get("without_fast", [])} if "f" in mode else {}), **({"ini": S["low_ini"]} if "l" in mode else {})}}))
        plans = out / "plans"
        plans.mkdir()
        for n in range(1, copies + 1):
            (plans / f"plan-{n}.txt").write_text(Path(S["plan"]).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        tool, over, began = slots(out, mode), threading.Event(), time.time()
        name, _ = tool.claim("Fast tests", mode, slots=copies, minutes=45)
        watcher = threading.Thread(target=watch, args=(tool, out, mode, over))
        watcher.start()
        problems = None
        try:
            problems, _ = tool.run(name, plans, out / "results", draw_every=0 if "u" in mode else 1, max_minutes=15)
        finally:
            over.set()
            watcher.join()
            tool.release(name)
            print(f"{mode}: {time.time() - began:.0f} s with the start, problems: {problems}")
        report(out, mode)
        if problems:
            sys.exit("stopped after a problem")
        time.sleep(10)


if __name__ == "__main__":
    main()
