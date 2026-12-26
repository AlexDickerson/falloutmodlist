"""python -m pytest test_ai_tests.py : checks the scenarios and the report without the game."""
import math
import os
import re
import sys

import pytest

import report
import scenarios
from scenarios import IN_HOUSE, M, SCENARIOS, SPOTS

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "killhouse"))
import build  # noqa: E402

FIRST = 0x805
HALF_BODY = 20


# ---------------------------------------------------------------- scenarios
def solid():
    return build.plan()[1]


def test_ids_match_the_killhouse():
    ids = build.Ids().known
    assert scenarios.GROUPS["raiders"] == (ids["button 0"], ids["raider 0"])
    assert scenarios.GROUPS["gunners"] == (ids["button 1"], ids["gunner 0"])
    for group in ("raider", "gunner"):
        assert [ids[f"{group} {i}"] - ids[f"{group} 0"] for i in range(len(SPOTS))] == list(range(len(SPOTS)))


@pytest.mark.parametrize("name", SCENARIOS)
def test_player_never_goes_through_anything(name):
    x, y = (v * M for v in scenarios.ARRIVAL[:2])
    for line in scenarios.plan([name], 1).splitlines():
        word, *rest = line.split()
        if word not in ("place", "move"):
            continue
        to = float(rest[0]), float(rest[1])
        path = [to]
        if word == "move":
            n = int(math.dist((x, y), to) // 8) + 1
            path = [(x + (to[0] - x) * i / n, y + (to[1] - y) * i / n) for i in range(n + 1)]
        for px, py in path:
            hit = [b for b in solid() if b[0] - HALF_BODY < px < b[2] + HALF_BODY and b[1] - HALF_BODY < py < b[3] + HALF_BODY]
            assert not hit, (line, px / M, py / M, hit)
        x, y = to


@pytest.mark.parametrize("copies", [2, 3, 4])
def test_runs_are_shared_out(copies):
    shares = scenarios.share_out(copies)
    everything = [run for share in shares for run in share]
    assert sorted(everything) == sorted(n for n in scenarios.USUAL for _ in range(SCENARIOS[n].repeat))
    long = [sum(map(scenarios.seconds, share)) for share in shares]
    assert max(long) - min(long) <= max(map(scenarios.seconds, SCENARIOS))
    for name in SCENARIOS:
        assert max(s.count(name) for s in shares) - min(s.count(name) for s in shares) <= 2


def test_more_copies_than_runs():
    assert scenarios.share_out(5, ["quiet"], 2) == [["quiet"], ["quiet"]]


def test_plan_for_gunners():
    text = scenarios.plan(["silenced"], 2, "gunners")
    assert text.count("run silenced 824 80F 818") == 2
    assert "console {80F}.kill" in text and "until 80F 10" in text
    assert not re.search(r"\{\d\}", text)


# ---------------------------------------------------------------- the report, on made-up recordings
class Recording:
    """Writes the files a session would leave. Enemies stand still and calm unless told otherwise."""

    def __init__(self, folder):
        self.folder, self.trace, self.log = folder, ["suite\tstarted\t2026-01-01 12:00:00.000"], ["[12:00:00.000] [ 1] [I] EnemyAwareness v0.3.0"]
        self.runs = 0

    def run(self, name, seconds, steps=(), at=None, flags=None, log=(), end="done", clock="12:10:00.000", player=lambda t: (0, 0)):
        self.runs += 1
        self.trace.append(f"run\t{self.runs}\t{name}\t2026-01-01 {clock}")
        self.trace += [f"step\t{t:.2f}\t{s}" for t, s in steps]
        for i in range(int(seconds * 10)):
            t = i / 10
            self.trace.append("player\t%.2f\t%.0f\t%.0f\t0\t90" % (t, *(v * M for v in player(t))))
            for e, spot in enumerate(SPOTS):
                x, y = at(e, t) if at and at(e, t) else spot[1:3]
                self.trace.append(f"enemy\t{t:.2f}\t{FIRST + e:X}\t{x * M:.0f}\t{y * M:.0f}\t0\t{(flags(e, t) if flags else '') or '-'}\t90")
        self.trace.append(f"end\t{seconds:.2f}\t{end}")
        h, m, s = clock.split(":")
        for t, e, text in log:
            total = (int(h) * 3600 + int(m) * 60 + float(s) + t) % 86400
            stamp = f"{int(total // 3600):02}:{int(total // 60 % 60):02}:{total % 60:06.3f}"
            self.log.append(f"[{stamp}] [ 1234] [I] FE012{FIRST + e:03X} {text}")
        return self

    def judge(self, finished=True):
        with open(self.folder / "trace.tsv", "w") as f:
            f.write("\n".join(self.trace + (["suite\tfinished\t2026-01-01 13:00:00.000"] if finished else [])) + "\n")
        with open(self.folder / "EnemyAwareness.log", "w") as f:
            f.write("\n".join(self.log) + "\n")
        self.session = report.evaluate(str(self.folder))
        report.show(self.session, self.session)
        verdicts = [c["verdict"] for s in self.session["scenarios"].values() for c in s["checks"]]
        goals = [c.goal for name in self.session["scenarios"] for c in SCENARIOS[name].checks]
        self.goals = [v for v, goal in zip(verdicts, goals) if goal]
        return [v for v, goal in zip(verdicts, goals) if not goal]


@pytest.fixture
def rec(tmp_path):
    return Recording(tmp_path)


def fights(**since):
    """fights(e0=2, e3=5): these enemies are in combat from then on."""
    start = {int(k[1:]): v for k, v in since.items()}
    return lambda e, t: "C" if e in start and t >= start[e] else ""


SHOUT = "shouts (taunt), 0 learn where the player is"


def test_quiet(rec):
    assert rec.run("quiet", 20).judge() == ["PASS"]
    assert rec.run("quiet", 20, flags=fights(e6=3)).judge() == ["FAIL"]


def test_gunshot(rec):
    assert rec.run("gunshot", 20, [(0, "noise 100")], flags=fights(e6=3)).judge() == ["PASS"]


def test_gunshot_ignored(rec):
    assert rec.run("gunshot", 20, [(0, "noise 100")]).judge() == ["FAIL"]


def test_shout_joined(rec):
    assert rec.run("shout", 18, flags=fights(e0=1.5, e2=5), log=[(3, 0, SHOUT)]).judge() == ["PASS", "PASS"]


@pytest.mark.parametrize("flags, log, why", [
    (fights(e0=1.5), [(3, 0, SHOUT)], "nobody else joined"),
    (fights(e0=1.5, e2=15), [(3, 0, SHOUT)], "nobody else joined"),
    (fights(e0=1.5, e2=2), [(3, 0, SHOUT)], "before the shout"),
    (fights(e0=1.5, e2=5), [], "never shouted"),
    (lambda e, t: "CF" if e == 0 and t == 4 else fights(e0=1.5, e2=5)(e, t), [(3, 0, SHOUT)], "after a shot"),
])
def test_shout_failures(rec, flags, log, why):
    assert rec.run("shout", 18, flags=flags, log=log).judge()[0] == "FAIL"
    assert why in rec.session["scenarios"]["shout"]["checks"][0]["seen"][0]["what"]


def test_outpost(rec):
    assert rec.run("shout", 18, flags=fights(e0=1.5, e2=5, e8=6), log=[(3, 0, SHOUT)]).judge() == ["PASS", "FAIL"]


def dead_at(time, also=None):
    return lambda e, t: "D" if e == 0 and t >= time else "C" if (e == 0 and t >= 1.5) or (also is not None and e == also and t > 6) else ""


def test_silenced(rec):
    assert rec.run("silenced", 18, flags=dead_at(2)).judge() == ["PASS"]


def test_silenced_others_know(rec):
    assert rec.run("silenced", 18, flags=dead_at(2, also=3)).judge() == ["FAIL"]


def test_silenced_others_hear_the_fall(rec):
    assert rec.run("silenced", 18, flags=dead_at(2, also=3), log=[(4.5, 0, "fell, and friends in the next room can hear it")]).judge() == ["PASS"]
    assert rec.run("silenced", 18, flags=dead_at(2, also=3), log=[(8, 0, "fell, and friends in the next room can hear it")], clock="12:20:00.000").judge() == ["FAIL"]


def test_silenced_too_late_does_not_count(rec):
    assert rec.run("silenced", 18, flags=dead_at(4), log=[(3, 0, SHOUT)]).judge() == ["NO RESULT"]


def walk(*legs):
    """Through (time, x, y), standing before and after."""
    def at(t):
        if t <= legs[0][0]:
            return legs[0][1:]
        for (t0, x0, y0), (t1, x1, y1) in zip(legs, legs[1:]):
            if t <= t1:
                s = (t - t0) / (t1 - t0)
                return x0 + (x1 - x0) * s, y0 + (y1 - y0) * s
        return legs[-1][1:]
    return at


NORTH = walk((5, 29, 10.4), (20, 5, 14.5), (22, 2, 14.5), (24, 2, 11), (60, 3, 8), (80, 3, 12), (110, 3, 8))
SOUTH = walk((5, 28.4, 15.6), (20, 5, 5.5), (22, 2, 5.5), (24, 2, 9))


def search(rec, ways, until):
    return rec.run("search", 116, [(4, "place"), (16, "vanish")], at=lambda e, t: ways[e](t) if e in ways else None,
                   flags=lambda e, t: "C" if e in ways and 3 < t < until else "").judge()


def test_search(rec):
    assert search(rec, {6: NORTH, 5: SOUTH}, 200) == ["PASS", "PASS", "PASS"]


def test_search_through_one_door(rec):
    assert search(rec, {6: NORTH}, 200) == ["PASS", "FAIL", "PASS"]


def test_leaving_through_the_other_door_is_not_coming_in(rec):
    out_and_back = walk((5, 29, 10.4), (20, 5, 14.5), (22, 2, 14.5), (24, 2, 11), (40, 2, 5.5), (45, 2, 9), (80, 3, 12), (110, 3, 8))
    assert search(rec, {6: out_and_back}, 200) == ["PASS", "FAIL", "PASS"]


def test_search_given_up(rec):
    assert search(rec, {6: NORTH, 5: SOUTH}, 60) == ["PASS", "PASS", "FAIL"]


def test_search_standing_still(rec):
    assert search(rec, {5: SOUTH}, 200) == ["PASS", "FAIL", "FAIL"]


@pytest.mark.parametrize("until, verdict", [(200, "PASS"), (30, "FAIL")])
def test_glimpse(rec, until, verdict):
    steps = [(0, "place"), (2, "vanish")]
    assert rec.run("glimpse", 112, steps, at=lambda e, t: NORTH(t) if e == 6 else None, flags=lambda e, t: "C" if e == 6 and 1 < t < until else "").judge() == [verdict]


@pytest.mark.parametrize("until, verdict", [(20, "PASS"), (45, "FAIL"), (200, "FAIL")])
def test_noise_alone(rec, until, verdict):
    assert rec.run("noise", 52, [(1, "noise")], flags=lambda e, t: "C" if e == 1 and 3 < t < until else "").judge() == [verdict]


def test_noise_nobody_heard_is_no_result(rec):
    assert rec.run("noise", 52, [(1, "noise")]).judge() == ["NO RESULT"]


def copies(folder, *ends):
    """A session of several copies: the shout works in the first only. Copies share the clock and the enemy IDs."""
    for i, end in enumerate(ends, 1):
        (folder / f"copy-{i}").mkdir()
        if end is not None:
            rec = Recording(folder / f"copy-{i}")
            rec.run("shout", 18, flags=fights(e0=1.5, e2=5) if i == 1 else fights(e0=1.5), log=[(3, 0, SHOUT)]).judge(finished=end)
    return report.evaluate(str(folder))


def test_copies_are_added_up(tmp_path):
    session = copies(tmp_path, True, True)
    check = session["scenarios"]["shout"]["checks"][0]
    assert (check["passed"], check["runs"], check["verdict"]) == (1, 2, "FAIL")
    assert [s["run"] for s in check["seen"]] == ["1 of copy 1", "1 of copy 2"]
    assert session["end"] == "finished" and session["shouts"]["all"] == 2 and len(session["awareness"]) == 1
    assert "2 copies" in report.show(session, session)


def test_a_failed_copy_makes_the_session_incomplete(tmp_path):
    assert copies(tmp_path, True, False, None)["end"] == "copy 2: the game closed or crashed before the end; copy 3: recorded nothing"


# ---------------------------------------------------------------- goals
def test_reacting_one_by_one(rec):
    assert rec.run("shout", 18, flags=fights(e0=1.5, e2=3.5, e3=5), log=[(3, 0, SHOUT)]).judge() and rec.goals == ["REACHED"]


def test_reacting_all_at_once(rec):
    assert rec.run("shout", 18, flags=fights(e0=1.5, e2=3.1, e3=3.2), log=[(3, 0, SHOUT)]).judge() and rec.goals == ["NOT YET"]


def play(rec, name, ways, seconds=95, steps=(), flags=None, log=()):
    rec.run(name, seconds, steps, at=lambda e, t: ways[e](t) if e in ways else None,
            flags=flags or (lambda e, t: "C" if e < 7 and t > 3 else ""), log=log).judge()
    assert report.show(rec.session)
    return rec.goals


def by_the(side, wait, enter):
    """Up to a doorway of the control room, and in at that moment."""
    out, inside = (6, 8) if side == "south" else (14, 12)
    return walk((5, 8, out), (wait, 5, out), (enter - 1, 2, out), (enter + 1, 2, inside))


def test_both_doorways_together(rec):
    assert play(rec, "hole-up", {1: by_the("south", 8, 18), 2: by_the("north", 8, 19)}) == ["REACHED", "REACHED"]


def test_one_doorway_after_the_other(rec):
    assert play(rec, "hole-up", {1: by_the("south", 20, 45), 2: by_the("north", 20, 30)}) == ["NOT YET", "NOT YET"]


def test_a_late_pair_is_not_together(rec):
    ways = {1: by_the("north", 8, 18), 2: by_the("north", 8, 30), 3: by_the("south", 8, 31)}
    assert play(rec, "hole-up", ways)[0] == "NOT YET"


def test_everyone_through_one_doorway(rec):
    assert play(rec, "hole-up", {1: by_the("north", 20, 31), 2: by_the("north", 20, 31)}) == ["NOT YET", "NOT YET"]


GUNSHOTS = [(1, "noise 100"), (2, "noise 100")]
SOUTH_WAY = walk((5, 12, 5), (9, 12, 1))
FRONT_WAY = walk((5, 12, 10), (9, 8, 10))


def firing(who):
    return lambda e, t: "CF" if e == who and 8 < t < 12 else "C" if e < 7 and t > 1 else ""


def test_pin_and_flank(rec):
    assert play(rec, "shoot-and-hide", {1: SOUTH_WAY, 2: SOUTH_WAY}, 50, GUNSHOTS, firing(6)) == ["REACHED"]


@pytest.mark.parametrize("ways, who", [({1: FRONT_WAY, 2: FRONT_WAY}, 6), ({1: SOUTH_WAY, 2: SOUTH_WAY}, 1), ({1: SOUTH_WAY}, 6)])
def test_no_pin_and_flank(rec, ways, who):
    assert play(rec, "shoot-and-hide", ways, 50, GUNSHOTS, firing(who)) == ["NOT YET"]


@pytest.mark.parametrize("found, goal", [(8, "NOT YET"), (16, "REACHED")])
def test_going_around_counts_until_soon_after_the_player_is_found(rec, found, goal):
    late = walk((19, 12, 5), (23, 12, 1))
    rec.run("shoot-and-hide", 50, GUNSHOTS, at=lambda e, t: late(t) if e in (1, 2) else None, flags=firing(6),
            log=[(found, 3, "detects the player")]).judge()
    assert rec.goals == [goal]


def test_chase(rec):
    assert play(rec, "chase", {6: walk((5, 29, 10.4), (20, 47, 14))}) == ["REACHED"]


def test_chase_that_stops(rec):
    assert play(rec, "chase", {6: walk((5, 29, 10.4), (20, 42, 14))}) == ["NOT YET"]


RUSH = walk((2, 7.6, 10), (4, 12, 10.3), (5, 12, 12.6))


def rush(rec, ways):
    rec.run("rush", 45, [(0, "place")], at=lambda e, t: ways[e](t) if e in ways else None, flags=fights(e3=3, e1=3), player=RUSH).judge()
    return rec.goals


def test_rush(rec):
    leaves = walk((6, 13, 15), (9, 18, 15))
    covers = walk((6, 17, 10), (9, 14, 10))
    assert rush(rec, {3: leaves, 1: covers}) == ["REACHED"] * 3
    assert rush(rec, {})[:2] == ["NOT YET"] * 2


def test_last_two(rec):
    kills = [(0, "place"), (0.3, "until reached"), *[(5, f"console {{{e:X}}}.kill") for e in range(0x805, 0x80A)]]
    to = {5: walk((6, 24, 10), (16, 47, 8)), 6: walk((16, 28, 10), (26, 47, 12))}

    def flags(e, t):
        return "CF" if (e == 6 and 5 < t <= 16) or (e == 5 and 16 < t < 27) else "C" if e < 7 and t > 1 else ""

    sight = [(3, 5, "detects the player"), (3, 6, "detects the player")]
    assert play(rec, "last-two", to, 75, kills, flags, sight) == ["REACHED"] * 3


def test_vanish(rec):
    hides = walk((3, 19, 4.2), (10, 38.8, 5.1))
    ways = {1: walk((12, 14, 4.5), (15, 16, 4.5)), 6: walk((12, 28, 10), (16, 28, 7))}

    def goals(ways, log=(), clock="12:10:00.000"):
        rec.run("vanish", 105, [(0, "place")], at=lambda e, t: ways[e](t) if e in ways else None, flags=fights(e2=2), log=log, clock=clock, player=hides).judge()
        return rec.goals
    assert goals(ways) == ["REACHED", "NOT YET"]
    assert goals({1: ways[1]}, clock="12:20:00.000") == ["NOT YET"] * 2


def test_two_groups(rec):
    steps = [(0, "place"), (2, "until reached"), (2.6, "noise 100")]

    rec.run("two-groups", 84, steps, log=[(1.8, 7, "detects the player")],
            flags=lambda e, t: "C" if (e in (1, 3) and 3 < t < 20) or (e >= 7 and t > 1.8) else "")
    assert rec.judge() == ["PASS"] * 2


def test_two_groups_the_hearers_search_on(rec):
    rec.run("two-groups", 84, [(0, "place"), (2.6, "noise 100")], log=[(1.8, 7, "detects the player")],
            flags=lambda e, t: "C" if (e == 1 and t > 3) or (e >= 7 and 1.8 < t < 40) else "")
    assert rec.judge() == ["FAIL"] * 2


def test_two_groups_found_again_does_not_count(rec):
    rec.run("two-groups", 84, [(0, "place"), (2.6, "noise 100")], log=[(1.8, 7, "detects the player"), (30, 3, "detects the player")],
            flags=lambda e, t: "C" if e in (1, 7) and t > 3 else "")
    assert rec.judge() == ["NO RESULT"] * 2


@pytest.mark.parametrize("others, verdict", [({}, "NOT YET"), ({3: walk((22, 14, 4.5), (25, 16, 4.5))}, "REACHED")])
def test_vanish_one_comes_in_twice(rec, others, verdict):
    ways = {1: walk((12, 14, 4.5), (15, 16, 4.5), (18, 20, 10), (21, 20, 7)), **others}
    rec.run("vanish", 105, [(0, "place")], at=lambda e, t: ways[e](t) if e in ways else None, flags=fights(e2=2),
            player=walk((3, 19, 4.2), (10, 38.8, 5.1))).judge()
    assert rec.goals[0] == verdict


def test_quiet_kill(rec):
    doors = {0: (24, 5.5), 2: (15.5, 4.5), 3: (12, 11.5), 4: (18, 11.5), 5: (27, 11.5), 6: (28, 10)}
    ways = {e: walk((14, *SPOTS[e][1:3]), (20, *at)) for e, at in doors.items()}
    steps = [(0, "place"), (0.1, "console {806}.kill"), (0.1, "noise 75")]

    def goals(ways, log, clock="12:10:00.000"):
        rec.run("quiet-kill", 65, steps, at=lambda e, t: ways[e](t) if e in ways else None,
                flags=lambda e, t: "D" if e == 1 and t > 0.1 else "C" if e < 7 and t > 14 else "", log=log, clock=clock, player=lambda t: (25.4, 1.8)).judge()
        return rec.goals
    assert goals(ways, [(12, 2, "finds the body of FE012806 and raises the alarm")]) == ["REACHED"] * 3
    assert goals({2: walk((5, 17, 8.2), (12, 25, 2.5))}, [], "12:20:00.000") == ["NOT YET"] * 3


def test_quiet_kill_out_of_earshot(rec):
    away = {e: (lambda t: (28, 14)) for e in (0, 2, 3, 4, 5, 6)}
    rec.run("quiet-kill", 65, [(0, "place"), (0.1, "console {806}.kill"), (0.1, "noise 75")], at=lambda e, t: away[e](t) if e in away else None,
            flags=lambda e, t: "D" if e == 1 and t > 0.1 else "", player=lambda t: (25.4, 1.8)).judge()
    assert rec.goals == ["NO RESULT", "NO RESULT", "REACHED"]


def test_quiet_kill_measures_when_the_body_falls(rec):
    leaves = walk((0, 17, 8.2), (0.5, 17, 8.2), (2.5, 28, 14))          # in earshot at the kill, but not when it can be heard
    away = {2: leaves, **{e: (lambda t: (28, 14)) for e in (0, 3, 4, 5, 6)}}
    rec.run("quiet-kill", 65, [(0, "place"), (0.1, "console {806}.kill"), (0.1, "noise 75")], at=lambda e, t: away[e](t) if e in away else None,
            flags=lambda e, t: "D" if e == 1 and t > 0.1 else "", log=[(2.6, 1, "fell, and friends in the next room can hear it")],
            player=lambda t: (25.4, 1.8)).judge()
    assert rec.goals == ["NO RESULT", "NO RESULT", "REACHED"]


def test_a_goal_not_reached_is_no_failure(rec, monkeypatch, capsys):
    rec.run("shout", 18, flags=fights(e0=1.5, e2=3.1, e3=3.2), log=[(3, 0, SHOUT)]).judge()
    monkeypatch.setattr(sys, "argv", ["report.py", str(rec.folder)])
    with pytest.raises(SystemExit) as end:
        report.main()
    assert not end.value.code and "NOT YET" in capsys.readouterr().out


def test_needed_share(rec):
    for i in range(5):
        joins = fights(e0=1.5, e2=5) if i else fights(e0=1.5)
        rec.run("shout", 18, flags=joins, log=[(3, 0, SHOUT)], clock=f"12:1{i}:00.000")
    assert rec.judge()[0] == "PASS"                 # 4 of 5, and 80% are needed


def test_mostly_unusable_runs_are_no_result(rec):
    rec.run("shout", 18, flags=fights(e0=1.5, e2=5), log=[(3, 0, SHOUT)])
    for i in range(2):
        rec.run("shout", 12, end="invalid", clock=f"12:2{i}:00.000")
    assert rec.judge() == ["NO RESULT", "NO RESULT"]


def test_run_over_midnight(rec):
    assert rec.run("shout", 18, flags=fights(e0=1.5, e2=5), log=[(3, 0, SHOUT)], clock="23:59:59.000").judge()[0] == "PASS"


def test_crash(rec):
    rec.run("quiet", 20)
    rec.trace += ["run\t2\tshout\t2026-01-01 12:12:00.000", "player\t0.00\t0\t0\t0", "enemy\t0.0"]
    with open(rec.folder / "trace.tsv", "w") as f:
        f.write("\n".join(rec.trace))               # the last line was cut off
    session = report.evaluate(str(rec.folder))
    assert "crashed" in session["end"]
    assert session["scenarios"]["quiet"]["checks"][0]["verdict"] == "PASS"
    assert session["scenarios"]["shout"]["checks"][0]["verdict"] == "NO RESULT"


def test_shout_counts(rec):
    rec.run("shout", 18, flags=fights(e0=1.5, e2=5), log=[
        (3, 0, SHOUT), (8, 0, "shouts (no voice line), 1 learn where the player is")])
    rec.log.append("[12:10:03.000] [ 1234] [I]   FE012806, 21.3 m from FE012805, hears it and joins the fight")
    rec.judge()
    assert rec.session["shouts"] == {"all": 2, "no voice line": 1, "hears it and joins the fight": 1}


def test_a_fast_run_places_the_log_by_its_clock_lines(tmp_path):
    """Ten game seconds in four real ones, first at double speed and then at triple."""
    (tmp_path / "trace.tsv").write_text(
        f"run\t1\tshout\t2026-01-01 12:00:00.000\nenemy\t0.00\t{FIRST:X}\t0\t0\t0\t-\t0\n"
        "clock\t0.00\t2026-01-01 12:00:00.000\nclock\t4.00\t2026-01-01 12:00:02.000\nclock\t10.00\t2026-01-01 12:00:04.000\n"
        "end\t10.00\tdone\n")
    line = f"[12:00:{{}}] [ 1] [I] {FIRST:08X} detects the player\n"
    (tmp_path / "EnemyAwareness.log").write_text("".join(line.format(t) for t in ("01.000", "03.000", "05.000")))
    _, runs = report.read_trace(tmp_path / "trace.tsv")
    report.add_log(tmp_path / "EnemyAwareness.log", runs)
    assert [e.time for e in runs[0].log] == [2.0, 7.0]      # the last one is from after the run


def test_cover_without_a_view_says_nothing(rec):
    kills = [(0, "place"), (0.3, "until reached"), *[(5, f"console {{{e:X}}}.kill") for e in range(0x805, 0x80A)]]
    goals = play(rec, "last-two", {}, 75, kills, lambda e, t: "C" if e < 7 and t > 1 else "")
    assert goals[:2] == ["NOT YET", "NO RESULT"]
