"""Builds the simulator and checks the plan's basic promises on the killhouse floor plan."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sim")
    world = folder / "killhouse.txt"
    world.write_text(subprocess.run([sys.executable, HERE / "world.py"], check=True, capture_output=True, text=True).stdout)
    subprocess.run(["g++", "-std=c++23", "-O2", "-Wall", "-Wextra", "-Werror", HERE / "Sim.cpp", "-o", folder / "sim"], check=True)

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
