"""The picture queue with a made-up game and studio. python -m pytest"""
import contextlib
import json
import time

import pytest

import check
import picture_queue
import session
from game import Trouble
from picture_queue import Queue, Replaced, Server, hand_over
from session import CantTell
from test_checks import FakeSlots, a_check

BUILD = "abcd1234"


def gun(subject, *poses):
    return {"item": "look", "subject": subject, "gun": ["a.esp", "000001"], "poses": list(poses or ["hip"])}


class PictureSlots(FakeSlots):
    """Also keeps claims, as game.py does."""

    def __init__(self, tmp):
        super().__init__(tmp)
        self.claims, self.games, self.started, self.stopped, self.wants_pc, self.now = {}, {}, 0, [], None, None

    clock = staticmethod(time.time)

    def claim(self, who, what, minutes, wait, **_):
        self.sleep(0)
        name = f"c{len(self.released) + 1}"
        self.claims[name] = {"who": who, "what": what, "slots": [1], "waiting": False}
        return name, self.claims[name]

    def start(self, claim, visit):
        self.started += 1
        self.games["1"] = {"process": [77, 1], "claim": claim, "since": 0}
        return []

    @contextlib.contextmanager
    def state(self):
        yield {"claims": self.claims, "games": self.games}, []

    def pc_wanted(self, claim=None): return self.wants_pc
    def stop(self, claim, out=None): self.stopped.append(claim)

    def release(self, claim):
        super().release(claim)
        self.claims.pop(claim, None)

    def collect(self, slots, out, began): self.collected = out


class FakeStudio:
    fails, order, during = {}, [], staticmethod(lambda entry: None)

    def __init__(self, game, pid, out, say):
        assert pid == 77
        self.out, self.say = out, say

    def take(self, entry):
        self.order.append((entry["subject"], entry.get("poses")))
        self.during(entry)
        names = picture_queue.names_of([entry])
        for name in names:
            if error := self.fails.get(name):
                raise error
            (self.out / name).write_bytes(b"jpg")
            self.say(name)


@pytest.fixture
def slots(tmp_path):
    FakeStudio.fails, FakeStudio.order, FakeStudio.during = {}, [], staticmethod(lambda entry: None)
    return PictureSlots(tmp_path)


@pytest.fixture
def queue(slots):
    return picture_queue.queue_of(slots)


def serve(slots, queue, **how):
    assert queue.lead("t")
    Server(slots, queue, "t", say=lambda _: None, studio=FakeStudio).serve(**how)


def states(queue, name):
    return [e["state"] for e in queue.read(name)["entries"]]


def test_a_request_gets_its_pictures_and_the_game_is_closed(slots, queue):
    name = queue.add("Me", [gun("A", "hip", "aimed"), gun("B")])
    serve(slots, queue)
    entries = queue.read(name)["entries"]
    assert [e["state"] for e in entries] == ["taken", "taken"] and entries[0]["builds"] == [BUILD]
    assert entries[0]["files"] == ["look--a--hip.jpg", "look--a--aimed.jpg"]
    assert f"Build {BUILD}. look--a--hip.jpg" in (queue.all / name / "notes.txt").read_text()
    assert slots.started == 1 and slots.stopped == slots.released == ["c1"] and queue.server() is None


def test_requests_take_turns(slots, queue):
    queue.add("Long", [gun("L1"), gun("L2"), gun("L3")])
    queue.add("Short", [gun("S")])
    serve(slots, queue)
    assert [s for s, _ in FakeStudio.order].index("S") <= 1


def test_only_the_build_that_was_asked_for(slots, queue):
    other, later = queue.add("Me", [gun("A")], build="ffff0000"), queue.add("Me", [gun("B")], not_build=BUILD)
    now = queue.add("Me", [gun("C")], build=BUILD)
    serve(slots, queue)
    assert states(queue, now) == ["taken"] and states(queue, other) == states(queue, later) == ["waiting"]
    serve(slots, queue)
    assert slots.started == 1 and not slots.claims and queue.server() is None


def test_a_pose_that_fails_twice_is_given_up_and_the_others_stay(slots, queue):
    FakeStudio.fails = {"look--a--aimed.jpg": CantTell("never up")}
    name = queue.add("Me", [gun("A", "hip", "aimed"), gun("B")])
    serve(slots, queue)
    first = queue.read(name)["entries"][0]
    assert states(queue, name) == ["missing", "taken"] and first["why"] == "never up" and first["files"] == ["look--a--hip.jpg"]
    assert ("A", ["aimed"]) in FakeStudio.order         # the second try leaves out what is there
    assert slots.started == 2 and FakeStudio.order[-1][0] == "A"        # and has another game, after everything else


def test_an_entry_that_crashes_the_game_does_not_do_so_forever(slots, queue):
    FakeStudio.fails = {"look--a--hip.jpg": Trouble("closed")}
    name = queue.add("Me", [gun("A")])
    serve(slots, queue)
    assert states(queue, name) == ["missing"] and slots.started == 2 and not slots.claims


def test_games_that_do_not_start_are_not_tried_forever(slots, queue):
    slots.start = lambda claim, visit: ["hung"]
    name = queue.add("Me", [gun("A")])
    serve(slots, queue)
    assert states(queue, name) == ["waiting"] and len(slots.released) == 2 and queue.server() is None


def test_stopping_all_tests_does_not_count_against_an_entry(slots, queue):
    def stopped(entry):
        slots.claims.clear()
        FakeStudio.during = staticmethod(lambda entry: None)
        raise Trouble("there is no claim")
    FakeStudio.during = staticmethod(stopped)
    name = queue.add("Me", [gun("A")])
    serve(slots, queue)
    assert states(queue, name) == ["taken"] and queue.read(name)["entries"][0]["tries"] == 1


def test_an_install_gets_the_pc_after_the_current_entry(slots, queue):
    queue.add("Me", [gun("A"), gun("B")])
    FakeStudio.during = staticmethod(lambda entry: setattr(slots, "wants_pc", "Installer" if entry["subject"] == "A" else None))
    serve(slots, queue)
    assert slots.started == 2 and slots.released == ["c1", "c2"]


def test_a_request_that_comes_at_the_last_moment_is_not_lost(slots, queue):
    queue.add("Me", [gun("A")])
    release = slots.release

    def late(claim):
        release(claim)
        if len(slots.released) == 1:
            slots.late = queue.add("Late", [gun("B")])
    slots.release = late
    serve(slots, queue)
    assert states(queue, slots.late) == ["taken"]


def test_withdrawn_and_wrong_requests(slots, queue):
    name = queue.add("Me", [gun("A")])
    queue.withdraw(name)
    assert states(queue, name) == ["withdrawn"] and not queue.waiting()
    for wrong in ([], {}, [gun("A", "sideways")], [{"item": "x", "subject": "y", "screen": ["qqq"]}], [{"item": "x", "subject": "y", "screen": ["tm"]}], [{"item": "x", "subject": "y", "screen": ["!key H"]}],
                  [{"item": "x", "subject": "y", "screen": ["!wait 90"]}], [{"item": "x", "subject": "y", "screen": "tm"}]):
        with pytest.raises(ValueError):
            queue.add("Me", wrong)
    assert len(queue.names()) == 1
    queue.add("Me", [{"item": "x", "subject": "y", "visit": "RedRocketExt", "screen": ["tm", "!press Pipboy", "!key 72"], "after": ["tm"], "opens": True}])


def test_one_process_serves_and_a_running_game_goes_first(slots, queue):
    queue.folder.mkdir(parents=True)
    assert queue.lead("waits") and not queue.lead("another")
    assert queue.lead("has a game", "c9") and not queue.lead("another", "c8")
    assert not queue.beat("waits") and queue.beat("has a game")
    queue.clock = lambda: time.time() + picture_queue.GONE + 1       # it died
    assert queue.lead("another")


def test_the_one_that_waits_gives_up_when_a_game_is_handed_over(slots, queue):
    queue.add("Me", [gun("A")])
    slots.while_waiting = lambda: queue.lead("has a game", "c9")
    serve(slots, queue)
    assert slots.started == 0 and not slots.claims and queue.server()["token"] == "has a game"


def test_checks_hand_their_game_over(slots, queue, monkeypatch, tmp_path):
    launched = []
    monkeypatch.setattr(picture_queue.hand_over, "__defaults__", (None, print, lambda *a: launched.append(a)))
    assert check.play(slots, [a_check("mine")], [], tmp_path / "1", False)["results"]["mine"]["state"] == "passed"
    assert not launched and slots.stopped == ["c1"]         # nothing in the queue

    name = queue.add("Me", [gun("A")])
    began = time.time()
    check.play(slots, [a_check("mine")], [], tmp_path / "2", False)
    assert len(launched) == 1 and slots.stopped == ["c1"] and slots.claims["c2"]["who"] == "Picture queue" and slots.collected == tmp_path / "2"
    token = launched[0][3:][1]
    Server(slots, queue, token, say=lambda _: None, studio=FakeStudio).serve("c2", began)
    assert states(queue, name) == ["taken"] and slots.started == 2 and slots.stopped == ["c1", "c2"] and not slots.claims


@pytest.mark.parametrize("ran", [dict(id="after", last=True), dict(id="tina-barrels-2")])
def test_a_game_that_is_no_good_any_more_is_not_handed_over(slots, queue, monkeypatch, tmp_path, ran):
    monkeypatch.setattr(picture_queue.hand_over, "__defaults__", (None, print, lambda *a: pytest.fail("handed over")))
    queue.add("Me", [gun("A")])
    check.play(slots, [a_check(**ran)], [], tmp_path / "1", False)
    assert slots.stopped == ["c1"]


def test_a_queue_that_fails_does_not_spoil_the_checks(slots, queue, monkeypatch, tmp_path):
    def broken(*_):
        raise OSError("no")
    monkeypatch.setattr(picture_queue.hand_over, "__defaults__", (None, print, broken))
    queue.add("Me", [gun("A")])
    assert check.play(slots, [a_check("mine")], [], tmp_path / "1", False)["results"]["mine"]["state"] == "passed"
    assert slots.stopped == ["c1"] and queue.server() is None


def test_the_command_line(slots, queue, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(picture_queue, "launch", lambda *a: None)
    slots.folder.mkdir(parents=True)
    series = tmp_path / "s.json"
    series.write_text(json.dumps([gun("A")]))
    base = ["--slots", str(slots.folder)]
    assert picture_queue.main([*base, "add", "--as", "Me", "--series", str(series)]) == 0
    name = queue.names()[0]
    assert name in capsys.readouterr().out and picture_queue.main([*base, "status", name]) == 2
    serve(slots, queue)
    assert picture_queue.main([*base, "status", name]) == 0 and "look--a--hip.jpg" in capsys.readouterr().out
    assert picture_queue.main([*base, "status", "nothing"]) == 1


def test_a_menu_that_did_not_open_gives_no_picture(slots, tmp_path, monkeypatch):
    import pictures
    from session import Game
    monkeypatch.setattr(pictures, "steady", lambda pid, seconds: (None, 0))
    monkeypatch.setattr(pictures, "save", lambda image, path: path.write_bytes(b"jpg"))
    claim = slots.claim("Me", "", 1, 0)[0]
    slots.sleep = lambda _: None
    game = Game(slots, claim, time.time() - 5)
    game.reload(base=True)
    studio = pictures.Studio(game, 77, tmp_path, lambda _: None)
    panel = {"item": "x", "subject": "y", "screen": ["00000801.activate"]}
    for opens in ("ExamineMenu", True):
        studio.take({**panel, "opens": opens})
    (tmp_path / "x--y--screen.jpg").unlink()
    for screen, opens in ((panel["screen"], "ContainerMenu"), ([], True)):
        with pytest.raises(CantTell):
            studio.take({**panel, "screen": screen, "opens": opens})
    assert not (tmp_path / "x--y--screen.jpg").exists() and slots.menus == ["HUDMenu"]


def test_a_game_with_a_menu_that_stays_is_not_used(slots, queue, monkeypatch, tmp_path, request):
    monkeypatch.setattr(picture_queue.hand_over, "__defaults__", (None, print, lambda *a: pytest.fail("handed over")))
    name = queue.add("Me", [gun("A"), gun("B"), gun("C")])
    suit = a_check("suit")
    session.MENUS.add("PowerArmorHUDMenu")      # as extra/power_armor_guns.py does for its own checks
    request.addfinalizer(lambda: session.MENUS.discard("PowerArmorHUDMenu"))
    suit.run = lambda game, kit: slots.menus.append("PowerArmorHUDMenu") or "ok"
    check.play(slots, [suit], [], tmp_path / "1", False)
    assert slots.stopped == ["c1"] and queue.server() is None

    def new_game(claim, visit, start=slots.start):
        slots.menus = ["HUDMenu"]
        return start(claim, visit)
    slots.start = new_game
    FakeStudio.during = staticmethod(lambda entry: entry["subject"] == "A" and slots.menus.append("PowerArmorHUDMenu"))
    serve(slots, queue)
    assert states(queue, name) == ["taken"] * 3 and [e["tries"] for e in queue.read(name)["entries"]] == [1, 1, 1] and slots.started == 3


def test_the_installed_copy_takes_the_pictures(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(picture_queue.subprocess, "Popen", lambda command, **_: started.append(command[1]))
    picture_queue.launch("slots", tmp_path / "serve.log")
    installed = tmp_path / "tools" / "game-checks" / "picture_queue.py"
    installed.parent.mkdir(parents=True)
    installed.touch()
    picture_queue.launch("slots", tmp_path / "serve.log")
    assert started == [str(picture_queue.HERE / "picture_queue.py"), str(installed)]


@pytest.mark.parametrize("states, saved", [([0], True), ([2, 0], True), ([2, 2, 2, 2], False)])
def test_a_hip_picture_counts_only_if_the_gun_is_still_up_after_it(tmp_path, monkeypatch, states, saved):
    import pictures
    ran, shots = [], []
    monkeypatch.setattr(pictures, "take", lambda pid: shots.append(len(ran)) or "image")
    monkeypatch.setattr(pictures, "save", lambda image, path: path.write_bytes(b"jpg"))

    class Gun:
        def view(self, person): pass
        def run(self, *commands): ran.append(commands)
        def state(self): return {"gun_state": states[len(shots) - 1]}
    studio = pictures.Studio.__new__(pictures.Studio)
    studio.game, studio.pid, studio.out, studio.say = Gun(), 1, tmp_path, lambda _: None
    with pytest.raises(CantTell) if not saved else contextlib.nullcontext():
        studio.hip({"item": "look", "subject": "A"}, "parts")
    assert (tmp_path / "look--a--hip.jpg").exists() == saved and len(shots) == len(states)
    assert ran[0] == ("!press SecondaryAttack 1.2", "!wait 1.7")


def test_a_game_is_not_handed_over_while_an_install_waits_and_it_says_so(slots, queue):
    queue.add("Me", [gun("A")])
    slots.wants_pc, said = "Installer", []
    claim = slots.claim("Me", "", 1, 0)[0]
    slots.start(claim, "")
    assert not hand_over(slots, claim, 0, say=said.append, launch=lambda *a: pytest.fail("handed over"))
    assert said == ["The picture queue doesn't take this game: Installer waits for the whole PC."] and queue.server() is None
    slots.wants_pc, said[:] = None, []
    assert queue.lead("other", "c9") and not hand_over(slots, claim, 0, say=said.append, launch=lambda *a: pytest.fail("handed over"))
    assert said == ["The picture queue doesn't take this game: another one is taking the pictures."]


def test_a_queue_that_cannot_start_games_says_so_to_whoever_asks(slots, queue, monkeypatch):
    name = queue.add("T", [gun("M4A1")])

    def broken(*a, **k):
        raise Trouble("there are 0 slots")
    real, slots.claim = slots.claim, broken
    queue.lead("a")
    Server(slots, queue, "a", say=lambda t: None).serve()
    assert "there are 0 slots" in picture_queue.describe(queue) and "there are 0 slots" in picture_queue.describe(queue, name)
    queue.withdraw(name)
    assert not queue.alarm()        # nothing waits, so nothing to shout about


def test_a_request_that_waits_for_hours_is_shouted_about(queue):
    queue.add("T", [gun("M4A1")])
    assert not queue.alarm()
    now = queue.clock()
    queue.clock = lambda: now + 3 * 3600
    assert "HAS WAITED 3 h" in queue.alarm()


class Room:
    """A made-up game in which whoever is spawned wears what is handed over."""

    def __init__(self, slots, refuses=()):
        self.slots, self.claim, self.sent, self.people, self.refuses, self.loaded = slots, "c", [], [{"id": "raider"}], refuses, 0
        self.cell = "DebugRange"

    def run(self, *commands):
        self.sent += commands
        for c in commands:
            if c.startswith("coc "):
                self.cell, self.slots.sleep = c[4:], lambda _: None
        if any("placeatme" in c for c in commands):
            self.people.append({"id": f"new{len(self.people)}"})

    def ready(self, angle): pass
    def state(self): return {"place": [0, 0, 0], "drawn": False, "cell": self.cell, "paused": False, "menus": []}
    def actors(self): return list(self.people)
    def form(self, plugin, number): return number
    def number(self, command): return 0 if command.split(".")[0] in self.refuses else 1
    def view(self, person): pass
    def back(self): self.loaded += 1


def lineup(*names, **more):
    return {"item": "look", "subject": "row", "lineup": [{"subject": n, "wear": [["a.esp", "000801"]]} for n in names], **more}


def studio(slots, tmp_path, monkeypatch, room):
    import pictures
    monkeypatch.setattr(pictures, "steady", lambda pid, seconds: ("image", 0))
    monkeypatch.setattr(pictures, "save", lambda image, path: path.write_bytes(b"jpg"))
    slots.renew = lambda *a: None
    room.form = lambda plugin, number: number
    said = []
    one = pictures.Studio.__new__(pictures.Studio)
    one.game, one.pid, one.out, one.say, one.weather = room, 77, tmp_path, said.append, "w"
    return one


def test_a_lineup_gives_each_wearer_each_view_and_puts_the_switches_back(slots, tmp_path, monkeypatch):
    room = Room(slots)
    entry = lineup("red", "blue", views=["front", "back"])
    studio(slots, tmp_path, monkeypatch, room).take(entry)
    assert sorted(f.name for f in tmp_path.glob("*.jpg")) == sorted(picture_queue.names_of([entry]))
    assert len(list(tmp_path.glob("*.jpg"))) == 4 and room.loaded == 1
    assert room.sent.count("tm") == 2 and room.sent.count("tcai") == 2 and "raider.disable" in room.sent
    assert "coc IronManPictureRoom" in room.sent


def test_a_wearer_who_is_not_dressed_is_left_out_and_tried_again_alone(slots, tmp_path, monkeypatch):
    room = Room(slots, refuses=("new2",))
    entry = lineup("red", "blue", "green")
    with pytest.raises(CantTell, match="blue"):
        studio(slots, tmp_path, monkeypatch, room).take(entry)
    assert len(list(tmp_path.glob("*.jpg"))) == 2 and room.loaded == 1
    assert [m["subject"] for m in picture_queue.missing_part(entry, tmp_path)["lineup"]] == ["blue"]


@pytest.mark.parametrize("entry", [lineup(), lineup(*"123456789"), lineup("a", "a"), lineup("a", views=["top"]), lineup("a", frame="feet")])
def test_wrong_lineups_are_refused(entry):
    with pytest.raises(ValueError):
        picture_queue.names_of([entry])


def test_a_game_that_is_taken_back_means_a_new_one_for_the_rest(slots, tmp_path, monkeypatch):
    import pictures

    class Ended(FakeStudio):
        def __init__(self, game, pid, out, say):
            self.out, self.say = out, say

        def take(self, entry):
            if not self.order:
                self.order.append(("cut", None))
                raise pictures.Cut("time was up")
            super().take(entry)

    class Steady:
        def __init__(self, *a): pass
        def reload(self, **k): pass

    slots.installed = lambda: {"version": BUILD}
    slots.renew = lambda *a: None
    monkeypatch.setattr(pictures, "Studio", Ended)
    monkeypatch.setattr(pictures, "Game", Steady)
    monkeypatch.setattr(picture_queue, "hand_over", lambda *a, **k: False)
    assert pictures.play(slots, [gun("M4A1")], tmp_path / "out", "T", say=lambda _: None) == []
    assert slots.started == 2
