"""python -m pytest test_overlay.py"""
import json
import os

import pytest

import overlay
from report import Run
from scenarios import M

with open(os.path.join(overlay.PLAYS, "plays.json"), encoding="utf-8") as f:
    PLAYS = json.load(f)
HOLE_UP = next(p for p in PLAYS if p["id"] == "hole-up")


def recording(tracks, seconds=30, dead=None):
    """Enemies follow (second, x, y) in modules; the player stands in the control room from second 0."""
    run = Run(1, "hole-up", None, 0)
    for e, track in tracks.items():
        run.rows[e] = [(i / 10, *(v * M for v in overlay.place(track, i / 10)), "D" if dead == e and i > 50 else "C") for i in range(seconds * 10)]
    run.length, run.player = float(seconds), [(i / 10, 3.1 * M, 10 * M) for i in range(seconds * 10)]
    return run


def planned():
    """What the game would record if everyone did as planned."""
    def real(t):
        for beat in HOLE_UP["beats"]:
            (a, b), (c, d) = beat["real"], beat["t"]
            if t <= d:
                return a + (b - a) * (t - c) / (d - c)
    names = overlay.LETTERS
    return recording({names.index(n): [(real(t), x, y) for t, x, y in track] for n, track in HOLE_UP["who"].items() if n != "you"})


def test_the_plan_itself_has_no_gap():
    result = overlay.compare(HOLE_UP, [planned()])[0]
    assert max(result["gaps"]) < 1
    for mark, time in zip(HOLE_UP["marks"], result["marks"]):
        assert time is not None and time <= mark["by"] + 3, mark["text"]


def test_enemies_that_stay_put_reach_nothing():
    result = overlay.compare(HOLE_UP, [recording({e: [(0, 20, 14)] for e in range(7)})])[0]
    assert result["marks"] == [None] * len(HOLE_UP["marks"])
    assert min(result["gaps"]) > 10


def test_leaving_through_a_doorway_is_not_coming_in():
    tracks = {e: [(0, 20, 14)] for e in range(7)} | {0: [(0, 2, 9), (3, 2, 5)]}
    marks = dict(zip((m["text"] for m in HOLE_UP["marks"]), overlay.compare(HOLE_UP, [recording(tracks)])[0]["marks"]))
    assert marks["First one in through the south doorway"] is None
    assert marks["Someone outside the south doorway"] is not None


def test_the_dead_cover_no_doorway():
    tracks = {e: [(0, 20, 14)] for e in range(7)} | {0: [(0, 20, 14), (6, 20, 14), (8, 4, 4)]}
    assert overlay.compare(HOLE_UP, [recording(tracks, dead=0)])[0]["marks"][0] is None


def test_closest_does_not_care_who_does_the_job():
    assert overlay.closest([(0, 0), (5, 5)], [(5, 5), (0, 0)]) == 0
    assert overlay.closest([(0, 0)], [(3, 4), (30, 40)]) == pytest.approx(5 * overlay.METERS)


@pytest.mark.parametrize("play", PLAYS, ids=lambda p: p["id"])
def test_real_seconds_map_onto_the_drawing(play):
    assert overlay.played(play, 0) == 0
    for beat in play["beats"]:
        assert overlay.played(play, beat["real"][1]) == pytest.approx(beat["t"][1])
