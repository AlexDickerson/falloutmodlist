"""Offline checks for the installer, its reruns and standalone diagnostics."""
import contextlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import check
import checks
import session


@pytest.fixture
def extra(monkeypatch):
    # Use the runner's loader, including its handling of imported decorators.
    registry = list(check.CHECKS)
    monkeypatch.setattr(check, "CHECKS", registry)
    monkeypatch.setattr(checks, "CHECKS", registry)

    def load(name):
        path = Path(__file__).parent / "extra" / f"{name}.py"
        ids = check.load_file(path)
        return {c.id: c for c in registry if c.id in ids}
    return load


@pytest.mark.parametrize("level, expected", [("routine", [2, 2, 2]), ("release", [30, 30, 24])])
def test_reload_matrix(extra, level, expected):
    loaded = extra("reload_key")
    assert "reload-key-again" in loaded
    for weapon, count in zip(("m4", "mp5", "laser"), expected):
        spec = loaded["reload-key-" + weapon]
        trials = spec.run.__globals__["trials"](weapon != "laser", level)
        assert len(trials) == len(set(trials)) == count
        assert {(a, aim) for a, aim, empty, d in trials} >= {(1, False), (10, True)}
        assert sum(empty for _, _, empty, _ in trials) == (6 if count == 30 else 0)


@pytest.mark.parametrize("outcomes, state", [
    ([(True, 0.5), (True, 1)], "passed"),
    ([(False, None), (True, 0.5)], "unknown"),
    ([(True, None), (False, None)], "failed"),
    ([(True, 0.5), (True, 1.1)], "failed"),
    ([(True, None), (False, "interrupted")], "failed"),
])
def test_both_presses_count(extra, outcomes, state):
    spec = extra("reload_key")["reload-key-m4"]
    calls = []

    def trial(*args):
        calls.append(args)
        fired, began = outcomes[len(calls) - 1]
        if began == "interrupted":
            raise session.CantTell("no reading")
        return fired, 5, began

    spec.run.__globals__.update(one_try=trial, in_mode=lambda *a: None, nobody_near=lambda g: contextlib.nullcontext())
    noop = lambda *a, **kw: None
    game = SimpleNamespace(check_level="routine", form=noop, hold=noop, carry=noop, ready=noop,
                           set=noop, stats=lambda *a: contextlib.nullcontext())
    result, message = check.attempt(spec, game, [])
    assert result == state and len(calls) == 2
    assert [args[3:] for args in calls] == [(0.1, False, False), (6, True, False)]
    assert ("2/2" in message) == all(fired for fired, _ in outcomes)
    assert ("started each" in message) == (state == "passed")


@pytest.mark.parametrize("args, level, timing, full", [
    (["--full"], "routine", False, True),
    (["--full", "--level", "release"], "release", True, True),
    (["--only", "reload-key-m4", "--fresh"], "routine", False, False),
    (["--only", "area-cells-time"], "routine", True, False),
    (["--only", "reload-key-mp5", "--level", "routine"], "routine", False, False),
    ([], "routine", False, False),
])
def test_installer_and_standalone(tmp_path, monkeypatch, extra, args, level, timing, full):
    for name in ("config.json", "round.json", "list.json"):
        (tmp_path / name).write_text("{}")
    (tmp_path / "config.json").write_text(json.dumps(dict(logs=str(tmp_path), manager=str(tmp_path / "MO.exe"))))
    args_base = ["--as", "test", "--slots", str(tmp_path), "--out", str(tmp_path / "out"),
                 "--list", str(tmp_path / "list.json")]
    if args:
        args_base += ["--round", str(tmp_path / "round.json")]
    for name in ("area_cells", "reload_key", "interactions", "five_fixes"):
        args_base += ["--file", str(Path(__file__).parent / "extra" / f"{name}.py")]

    def play(slots, chosen, *a, **kw):
        ids = {c.id for c in chosen}
        assert ("test-kit-again" in ids) == full
        assert ("area-cells-time" in ids) == timing
        if "--only" in args:
            assert ids == {args[1]}
        else:
            assert {"area-cells-list", "area-cells-standard", "area-cells-save", "animation-sets", "reload-key-again"} <= ids
        assert not ids.intersection(check.ISOLATED)
        assert session.Game(slots, "a", 0).check_level == level
        return dict(build="a", at="", minutes=1, results={k: dict(state="passed", build="a") for k in ids})

    monkeypatch.setattr(check, "play", play)
    assert check.main(args_base + args) == 0
    result = json.loads((tmp_path / "out/results.json").read_text())
    assert result["level"] == level
    skipped = {k for k, r in result["results"].items() if r["state"] == "skipped"}
    assert skipped == (set() if "--only" in args else set(check.ISOLATED))


def test_isolated_setup_and_focus(extra, tmp_path):
    spec = extra("five_fixes")["bullet-time-toggle"]
    assert spec.pc and spec.alone
    assert check.selection([spec.id], "routine", True) == ([spec.id], {})
    setup = spec.run.__globals__["toggle_setup"]
    changes = {"add": [tmp_path]}
    with pytest.raises(session.CantTell):
        setup(changes)
    ini = tmp_path / "MCM/Settings/BulletTime.ini"
    ini.parent.mkdir(parents=True)
    ini.write_text("[Controls]\nbToggle=0\niKey=3")
    with pytest.raises(session.CantTell):
        setup(changes)
    ini.write_text("[Controls]\nbToggle=1\niKey=3")
    setup(changes)
    with pytest.raises(session.CantTell, match="no G"):
        spec.run.__globals__["tap"](SimpleNamespace(GetForegroundWindow=lambda: 42), 43)


def test_return_from_world_before_ready():
    game = session.Game(None, "a", 0)
    game.return_room = checks.ROOM, checks.ROOM_ID
    calls = []
    game.run = lambda *args: calls.append(args)
    game.form = lambda *args: "room"
    game.state = lambda: {"cell": "outdoors"}
    with pytest.raises(session.CantTell, match="return"):
        game.ready()
    assert calls == [("coc DebugRange", "!wait 6")]
    game.state = lambda: dict(cell="room", menus=[], paused=False, place=session.HOME)
    game.view = lambda *_: None
    game.ready()
    assert game.return_room is None


def test_eight_workers_share_once(tmp_path):
    work = [checks.Check(str(n), None, None, pc=n % 5 == 0) for n in range(200)]
    boards = [check.Board(work, tmp_path, n, server=n > 4, mixed=True) for n in range(1, 9)]
    seen = set()
    for _ in range(25):
        for board in boards:
            [c] = board.next()
            assert not (board.server and c.pc)
            assert c.id not in seen
            seen.add(c.id)
    assert len(seen) == 200 and not any(b.left() for b in boards)


def test_private_round_routing(extra):
    for name in ("slot_refusals", "reload_key", "area_cells", "radial_menu"):
        extra(name)
    board = check.Board(check.base_workers(check.CHECKS), server=True)
    remote = {c.id for group in board.groups.values() for c in group}
    assert "reload-key-m4" in remote
    assert not remote.intersection({"slots-from-pipboy", "radial-menu", "test-kit", "test-kit-again", "area-cells-list"})


def test_base_server_finishes_last():
    pc = {"from": 1, "to": 10, "build": "pc", "results": {}}
    server = {"from": 2, "to": 22, "build": "base", "server_base": True,
              "results": {"a": dict(state="passed", build="base", on="server")}}
    report = check.together({1: pc, 2: server}, [])
    assert report["build"] == "pc" and report["to"] == 22
    assert report["server_base"] and report["results"]["a"]["build"] == "base"
    with pytest.raises(check.Trouble):
        check.together({2: server}, [])


def test_installer_mixed_children(tmp_path, monkeypatch):
    config = dict(logs=str(tmp_path), manager=str(tmp_path / "MO.exe"), server={"slots": 4}, copies=4)
    (tmp_path / "config.json").write_text(json.dumps(config))
    (tmp_path / "round.json").write_text("{}")
    (tmp_path / "list.json").write_text('{"add":["local-only"]}')
    args = ["--as", "test", "--slots", str(tmp_path), "--out", str(tmp_path / "out"),
            "--list", str(tmp_path / "list.json"), "--round", str(tmp_path / "round.json"),
            "--copies", "4", "--server", "4", "--server-base"]
    sent = []

    def server(pc, spec, **kw):
        sent.append(spec)
        return SimpleNamespace(changes={}, server=True)

    def play(slots, chosen, *a, board, **kw):
        assert slots.check_level == "routine"
        if board.server:
            assert not slots.changes
        else:
            assert slots.changes["add"]
        return None

    def share(launch, copies, chosen, out):
        assert copies == 8
        for i in range(1, copies + 1):
            check.main(args + ["--copy", str(i)])
        raise check.NotNow("end simulation")

    monkeypatch.setattr(check, "share", share)
    monkeypatch.setattr(check, "play", play)
    monkeypatch.setattr(check, "ServerCopy", server)
    with pytest.raises(check.NotNow, match="end simulation"):
        check.main(args)
    assert sent == [None] * 4


def test_pc_rerun_keeps_startup_failures():
    chosen = [checks.Check(name, None, None) for name in ("util-load", "plugins", "a")]
    report = dict(results={"util-load": dict(state="failed", on="server"), "plugins": dict(state="passed"),
                           "a": dict(state="failed", on="server")})
    second = dict(results={"util-load": dict(state="passed"), "plugins": dict(state="failed"), "a": dict(state="passed")})
    check.again_on_pc(report, chosen, lambda _: second)
    assert report["results"]["a"]["on_server"]["state"] == "failed"
    assert all(report["results"][key]["state"] == "failed" for key in check.EVERYWHERE)


def test_real_reload_input_and_refusal(extra):
    spec = extra("reload_key")["reload-key-m4"]
    trial = spec.run.__globals__["one_try"]
    logs = iter(["", "", "reload refused"])

    def watch(*a, first, **kw):
        assert first[-2:] == ("!state", "!press ReadyWeapon 0.1")
        assert first.count("!press ReadyWeapon 0.1") == 1
        assert first[0].startswith("!press SecondaryAttack ")
        return [dict(time=1, gun_state=5, gun=dict(id="gun", loaded=9)),
                dict(time=1.1, gun_state=4, gun=dict(id="gun", loaded=9))]

    game = SimpleNamespace(hold=lambda *a: dict(loaded=10), settle=lambda: None, carry=lambda *a: None,
                           run=lambda *a: None, watch=watch, log=lambda *a: next(logs))
    with pytest.raises(checks.Wrong, match="refused"):
        trial(game, "gun", "ammo", 6, True, False)


def test_targeted_quick_start_missing_is_unknown(extra):
    spec = extra("interactions")["interactions-sexchange"]

    def missing(*a):
        raise session.CantTell("quest missing")
    assert check.attempt(spec, SimpleNamespace(ready=lambda: None, form=missing), []) == ("unknown", "quest missing")

@pytest.mark.parametrize("flags, message", [
    (["--level", "deep"], "--level deep is retired"),
    (["--level", "release"], "--level release requires --full"),
    (["--full", "--only", "reload-key-m4", "--level", "release"], "--level release requires --full"),
])
def test_rejects_unsafe_level_combinations(tmp_path, capsys, flags, message):
    with pytest.raises(SystemExit) as error:
        check.main(["--slots", str(tmp_path), "--as", "test", "--out", str(tmp_path / "out"), *flags])
    assert error.value.code == 2
    assert message in capsys.readouterr().err
