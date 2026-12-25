"""Builds the simulator and checks the plan's basic promises on the killhouse floor plan."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
PLUGIN = HERE.parents[1] / "f4se" / "plugins" / "enemy-awareness" / "src"


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sim")
    world = folder / "killhouse.txt"
    world.write_text(subprocess.run([sys.executable, HERE / "world.py"], check=True, capture_output=True, text=True).stdout)
    subprocess.run(["g++", "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror", "-I", PLUGIN, HERE / "Sim.cpp", "-o", folder / "sim"], check=True)

    def run(*options):
        return subprocess.run([folder / "sim", world, HERE / "axioms.tsv", *options], check=True, capture_output=True, text=True).stdout

    return run


def percent(text, name):
    return int(re.search(rf"{name} (\d+)%", text).group(1))


def test_same_seed_same_result(sim):
    assert sim("runs=20", "seed=3", "start=1") == sim("runs=20", "seed=3", "start=1")


def test_obedient_enemies_go_in_together(sim):
    assert percent(sim("runs=200", "start=1", "obey=1"), "together") >= 70


def test_disobedience_makes_it_worse(sim):
    assert percent(sim("runs=200", "start=1", "obey=0.4"), "together") < percent(sim("runs=200", "start=1", "obey=1"), "together")


def test_sitting_still_is_deadly(sim):
    assert percent(sim("runs=200", "start=1"), "player dead") >= 90


def test_trace_can_be_laid_over_the_play(sim, tmp_path):
    sim("runs=1", "start=1", f"trace={tmp_path / 'trace.tsv'}")
    out = tmp_path / "page.html"
    report = subprocess.run([sys.executable, HERE.parent / "ai-tests" / "overlay.py", "--out", out, "--sim", f"hole-up={tmp_path}"],
        check=True, capture_output=True, text=True).stdout
    assert "simulator" in report
    assert "Simulated 1" in out.read_text(encoding="utf-8")


def test_plugin_finds_the_doorways_in_the_navmesh(tmp_path):
    sys.path.insert(0, str(HERE.parent / "killhouse"))
    import build
    mesh = build.make_navmesh(build.plan()[1])
    (tmp_path / "mesh.txt").write_text("\n".join(" ".join(str(c / 70) for v in t[:3] for c in mesh["vertices"][v]) for t in mesh["triangles"]))
    subprocess.run(["g++", "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror", "-I", PLUGIN, HERE / "Doorways.cpp", "-o", tmp_path / "doorways"], check=True)

    # Seen last in the west yard, or in the corridor on the way out to it: the control room, with its two doorways.
    for x, y, east, north in (5, 13.2, 0, 1), (5, 11.3, 0, 1), (11.3, 10.3, -1, 0):
        out = subprocess.run([tmp_path / "doorways", tmp_path / "mesh.txt", *(str(v) for v in (x * 128 / 70, y * 128 / 70, east, north))],
            check=True, capture_output=True, text=True).stdout
        doors = sorted((float(a) * 70 / 128, float(b) * 70 / 128) for a, b in re.findall(r"doorway (\S+) (\S+)", out))
        assert len(doors) == 2, out
        assert all(1 < a < 3 for a, _ in doors) and 7 < min(b for _, b in doors) < 9 and 11 < max(b for _, b in doors) < 13, out
