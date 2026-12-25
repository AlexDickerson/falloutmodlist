"""Sum up the frame rates and load of sessions recorded by copies.ps1.

python frames.py results/1-copy results/2-copies ...
"""
import csv
import statistics
import sys
from pathlib import Path


def frames(trace):
    """Frame rate per second of the runs themselves, and the longest gaps, without loading and waiting."""
    rates, worst, running = [], [], False
    for line in Path(trace).read_text(encoding="utf-8", errors="replace").splitlines():
        kind, *rest = line.split("\t")
        if kind in ("run", "end"):
            running = kind == "run"
        elif kind == "frames" and running and len(rest) == 4:
            rates.append(int(rest[1]) / float(rest[0]))
            worst.append(float(rest[3]))
    return rates, worst


def low(values):
    return statistics.quantiles(values, n=20)[0] if len(values) > 1 else values[0]


def main(folders):
    for folder in map(Path, folders):
        print(folder.name)
        for trace in sorted(folder.glob("copy-*/trace.tsv")):
            rates, worst = frames(trace)
            if rates:
                print(f"  {trace.parent.name}: median {statistics.median(rates):.1f} fps, slowest 5% of seconds {low(rates):.1f}, "
                      f"longest gap {max(worst):.0f} ms, {len(rates)} s")
            else:
                print(f"  {trace.parent.name}: no frames recorded during a run")
        with open(folder / "load.csv", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            continue
        for pid in dict.fromkeys(r["pid"] for r in rows):
            own = [r for r in rows if r["pid"] == pid]
            print(f"  process {pid}: {float(own[-1]['cpu_seconds']):.0f} CPU seconds, at most {max(int(r['private_mb']) for r in own)} MB private, "
                  f"{max(int(r['working_set_mb']) for r in own)} MB in RAM")
        gpu = [int(r["gpu_percent"]) for r in rows if r["gpu_percent"].isdigit()]
        vram = [int(r["vram_mb"]) for r in rows if r["vram_mb"].isdigit()]
        print(f"  PC: least free RAM {min(int(r['free_ram_mb']) for r in rows)} MB" +
              (f", GPU median {statistics.median(gpu):.0f}%, at most {max(vram)} MB of {rows[0]['vram_total_mb']} MB video memory" if gpu and vram else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
