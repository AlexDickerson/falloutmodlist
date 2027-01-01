import json
import os
import sys
import threading
from pathlib import Path

import pytest

import game
from game import Cut, NotNow, Slots, Trouble, patiently
from pc import Process

sys.path.insert(0, str(Path(__file__).parents[1] / "ai-tests"))
from scenarios import STARTERS  # noqa: E402


class FakePC:
    """A PC on which Mod Organizer runs the host, and each game plays what `plays` says."""

    def __init__(self, tmp):
        self.all, self.next, self.ended, self.hangs, self.manager_crashes = {}, 100, [], 0, 0
        self.memory, self.launches, self.tmp = 20000, 0, tmp
        self.plays = lambda copy: "suite\tfinished\t12:00\n"

    def add(self, name, parent=1):
        self.next += 1
        self.all[self.next] = Process(self.next, parent, name, self.next * 10)
        return self.next

    def processes(self, names):
        return [p for p in list(self.all.values()) if p.name in names]

    def cpu(self, pid):
        return 0.1 if self.all.get(pid) and pid in self.hung else 9

    hung = ()

    def free_memory(self):
        return self.memory

    def graphics(self):
        return "50,8000,16000"

    def end(self, process):
        if self.all.pop(process.pid, None):
            self.ended.append(process.pid)

    closed_job = False

    def start_apart(self, command, folder, by_service=False):
        assert "ModOrganizer.exe" in command[0]
        if self.closed_job and not by_service:
            raise PermissionError
        self.launches += 1
        pid = self.add("modorganizer")
        if self.manager_crashes:
            self.manager_crashes -= 1
            del self.all[pid]
        return pid

    own_error = None

    def start(self, command, folder, env=None):
        self.env = env
        if "own" in command:        # the process that keeps a copy's own files
            own = Path(command[command.index("--state") + 1]) / "own" / f"slot-{command[-1]}"
            if self.own_error:
                (own / "error.txt").write_text(self.own_error)
                return self.add("pythonw")
            self.specs.append(json.loads((own / "spec.json").read_text()))
            (own / "started.json").write_text(json.dumps({"pid": self.start(["loader"], folder, env)}))
            return self.add("pythonw")
        loader = self.add("f4se_loader")
        pid = self.add("fallout4", loader)
        if self.hangs:
            self.hangs -= 1
            self.hung = (*self.hung, pid)
        else:
            self.copies.append((pid, int(env["IRONMAN_COPY"])))
        return loader


@pytest.fixture
def pc(tmp_path):
    for profile in ("AI Tests", "New Features"):
        folder = tmp_path / "mo2" / "profiles" / profile
        folder.mkdir(parents=True)
        for name in game.LISTS:
            (folder / name).write_text("+Mine\n-Off\n")
    plugins = tmp_path / "mo2" / "mods" / "Mine" / "F4SE" / "Plugins"
    plugins.mkdir(parents=True)
    (plugins / "Mine.dll").write_bytes(b"1")
    (tmp_path / "mo2" / "ModOrganizer.ini").write_bytes(b"[General]\r\nselected_profile=@ByteArray(New Features)\r\nx=1\r\n")
    fake = FakePC(tmp_path)
    fake.copies, fake.specs = [], []
    return fake


class World:
    """Time only passes when somebody sleeps, and then the host and the games go on."""

    def __init__(self, tmp, pc):
        self.now, self.pc, self.host = 1e9, pc, None
        config = {"manager": str(tmp / "mo2/ModOrganizer.exe"), "loader": str(tmp / "game/f4se_loader.exe"), "logs": str(tmp / "logs"), "python": "pythonw.exe"}
        self.slots = Slots(tmp / "state", config, pc, lambda: self.now, self.sleep)
        self.tmp, self.born = tmp, {}

    def sleep(self, seconds):
        self.now += seconds
        self.games()

    def games(self):
        for pid, copy in list(self.pc.copies):
            if pid not in self.pc.all:
                self.pc.copies.remove((pid, copy))
                continue
            if self.now - self.born.setdefault(pid, self.now) < 10:
                continue
            folder = self.slots.copy(copy)
            what = self.pc.plays(copy)
            if (folder / "stop.txt").exists():
                what = "suite\tfinished\t12:00\n"
            (folder / "trace.tsv").write_text(what)
            if "finished" in what or "crash" in what:
                del self.pc.all[pid]


@pytest.fixture
def world(tmp_path, pc, monkeypatch):
    w = World(tmp_path, pc)

    # The host is a loop of its own, so here it runs one round each time somebody else sleeps.
    def round_of_host():
        with w.slots.state() as (s, _):
            if not s["manager"]:
                return
            if s["host"] and not s["host"][0]:
                pid = pc.add("pythonw", s["manager"][0])
                s["host"] = [pid, pid * 10, w.now]
            elif not s["host"]:
                pc.all.pop(s["manager"][0], None)       # it closes after the host
                return
            due = next(iter(s["requests"].items()), None)
            if not s["games"] and not any(c["slots"] for c in s["claims"].values()):
                pc.all.pop(s["host"][0])
        if due:
            w.slots.start_copy(*due)

    busy = []
    plain = w.sleep

    def sleep(seconds):
        plain(seconds)
        if not busy and not getattr(game.held, "here", False):       # nobody gets a turn while the state is locked
            busy.append(1)
            try:
                round_of_host()
            finally:
                busy.pop()

    w.slots.sleep = sleep
    return w


def test_slots_run_out(world):
    a, first = world.slots.claim("A", "x", 3)
    assert first["slots"] == [1, 2, 3]
    with pytest.raises(NotNow, match="only 1 of 4"):
        world.slots.claim("B", "x", 2)
    assert world.slots.claim("B", "x")[1]["slots"] == [4]
    assert world.slots.release(a)[0]
    assert world.slots.claim("C", "x", 2)[1]["slots"] == [1, 2]


def test_codex_claims_like_a_thread(world):
    assert world.slots.claim("Codex ALE-1", "a test", 4, minutes=45)[1]["slots"] == [1, 2, 3, 4]


def test_codex_may_measure_with_the_whole_pc(world):
    world.slots.claim("Codex ALE-1", "a test", pc=True, in_turn=True)


@pytest.mark.parametrize("claim", [{}, {"playing": True}, {"in_turn": True, "playing": True}])
def test_codex_gets_no_claim_for_an_install(world, claim):
    with pytest.raises(game.Trouble, match="not switched on"):
        world.slots.claim("Codex ALE-1", "a test", pc=True, **claim)


def test_codex_installs_once_switched_on(world):
    world.slots.c["codex_installs"] = True
    world.slots.claim("Codex ALE-1", "an install", pc=True)


def test_a_slot_lapses(world):
    world.slots.claim("A", "x", 4, minutes=45)
    world.now += 46 * 60
    world.slots.claim("B", "x", 4)
    with pytest.raises(Trouble):
        world.slots.claim("B", "x", minutes=46)


def test_the_whole_pc_does_not_lapse(world):
    name, _ = world.slots.claim("Installer", "round", pc=True, minutes=60)
    world.now += 61 * 60
    for pc in (True, False):
        with pytest.raises(NotNow, match="needs a check"):
            world.slots.claim("B", "x", pc=pc)
    assert "OVERDUE" in game.describe(world.slots.status())
    world.slots.release(name)
    world.slots.claim("B", "x")


def test_waiting_for_the_whole_pc_goes_first(world):
    world.slots.claim("A", "x", minutes=2)
    seen = []

    def sleep(seconds):
        world.now += seconds
        if world.now - 1e9 < 100:
            with pytest.raises(NotNow, match="waits for"):
                world.slots.claim("B", "x")
            seen.append(1)

    world.slots.sleep = sleep
    assert world.slots.claim("Installer", "round", pc=True, wait=5)[1]["pc"]
    assert seen


def test_a_run_can_see_that_someone_waits_for_the_whole_pc(world):
    name, _ = world.slots.claim("A", "x")
    assert world.slots.pc_wanted() is None

    def sleep(seconds):
        world.now += seconds
        assert world.slots.pc_wanted() == "Installer"
        world.slots.release(name)
    world.slots.sleep = sleep
    world.slots.claim("Installer", "round", pc=True, wait=5)
    assert world.slots.pc_wanted() is None


@pytest.fixture
def gap(world):
    """An install waits for a test that has slot 1 for 20 minutes."""
    world.first, _ = world.slots.claim("Long", "fights", minutes=20)
    installer(world)
    return world


def installer(world):
    with world.slots.state() as (s, _):
        s["claims"]["install"] = {"who": "Installer", "what": "round", "slots": [], "pc": True, "waiting": True, "since": world.now, "until": world.now + 7200}


def names(world):
    with world.slots.state() as (s, _):
        return set(s["claims"])


def test_a_short_test_fills_the_gap_before_an_install(gap):
    with pytest.raises(NotNow, match=r"held for Installer \(round\).*slot 1 booked until \d+:\d\d [AP]M"):
        gap.slots.claim("B", "x", minutes=5)        # its minutes are only a booking
    with pytest.raises(NotNow, match="held for Installer"):
        gap.slots.claim("B", "x", within=21)
    name, claim = gap.slots.claim("B", "x", within=8)
    assert claim["slots"] == [2] and "in the gap" in game.describe(gap.slots.status())
    gap.slots.renew(name, 20)
    gap.now += 7.9 * 60
    assert name in names(gap)
    gap.now += 12
    assert name not in names(gap) and gap.first in names(gap)
    with pytest.raises(game.Cut):
        gap.slots.send(name, ["x"])


def test_a_run_in_the_gap_is_ended_when_its_time_is_up(gap, tmp_path):
    gap.pc.plays = lambda copy: "run\t1\tshout\n"      # never finishes
    name, _ = gap.slots.claim("B", "x", within=5)
    (tmp_path / "plan.txt").write_text("run shout 1\n")
    began = gap.now
    with pytest.raises(game.Cut):
        gap.slots.run(name, tmp_path / "plan.txt", tmp_path / "out")
    assert gap.now - began < 5.5 * 60 and (tmp_path / "out" / "copy-1" / "trace.tsv").exists()
    assert not any(p.name == "fallout4" for p in gap.pc.all.values())


def test_the_install_waits_three_minutes_at_most_for_the_gap(gap):
    short, _ = gap.slots.claim("B", "x", within=15)
    steps, _ = gap.slots.claim("Checks", "x", steps=True)
    assert gap.slots.pc_wanted(steps) is None and gap.slots.pc_wanted() == "Installer"
    gap.slots.sleep = lambda seconds: setattr(gap, "now", gap.now + seconds)
    gap.slots.release(gap.first)
    assert gap.slots.pc_wanted(steps) == "Installer"
    with pytest.raises(NotNow, match="held for Installer.*slots 2, 3 should be free"):
        gap.slots.claim("C", "x", within=1)
    gap.slots.renew(steps, 20)
    gap.now += 2 * 60
    assert {short, steps} <= names(gap)
    gap.now += 61
    assert names(gap) == {"install"}


def test_checks_go_on_while_an_install_waits_for_others(world):
    steps, claim = world.slots.claim("Checks", "x", steps=True)
    installer(world)
    assert world.slots.pc_wanted(steps) == "Installer"
    with pytest.raises(NotNow):         # nobody to wait for but tests that stop by themselves
        world.slots.claim("B", "x", within=1)


def test_an_install_that_is_called_off_leaves_the_gap_tests_alone(gap):
    name, _ = gap.slots.claim("B", "x", within=8)
    gap.slots.release("install")
    gap.slots.renew(name, 30)
    gap.now += 25 * 60
    assert name in names(gap)


def test_the_queue_keeps_its_order_in_the_gap(gap):
    def waits(name, since, **more):
        with gap.slots.state() as (s, _):
            s["claims"][name] = {"who": name, "what": "x", "slots": [], "pc": False, "waiting": True, "since": gap.now + since, "until": gap.now + 60, **more}
    waits("old version", 1)                         # these can't start before the install
    waits("too long", 2, needs=30, wants=1)
    waits("too many", 3, needs=5, wants=4)
    name, _ = gap.slots.claim("B", "x", within=5)
    gap.slots.release(name)
    waits("first", -1, needs=5, wants=2)
    gap.now += 1
    with pytest.raises(NotNow, match="first is ahead"):
        gap.slots.claim("B", "x", within=5)


def lingers(world, pc):
    """Windows still lists a game for a while after it was told to end. Returns those in that state."""
    pc.hangs, lingering = 1, []
    pc.plays = lambda copy: "suite\tready\t12:00\n"
    pc.end = lambda process: lingering.append(process.pid) if process.name == "fallout4" else pc.all.pop(process.pid, None)
    return lingering


def test_a_hung_game_is_gone_before_anyone_else_may_look(world, pc):
    name, _ = world.slots.claim("A", "x")
    lingering, waited, plain = lingers(world, pc), [], world.slots.sleep

    def sleep(seconds):
        if lingering and pc.all.keys() & set(lingering):
            assert game.held.here       # so that not even an older version of this tool gets a look
            waited.append(seconds)
            if len(waited) == 4:
                del pc.all[lingering[0]]
        plain(seconds)

    world.slots.sleep = sleep
    assert world.slots.start(name, "DebugRange") == []
    assert len(waited) == 4


def test_a_hung_game_that_will_not_go_stops_nobody(world, pc):
    name, _ = world.slots.claim("A", "x")
    lingering, plain, seen = lingers(world, pc), world.slots.sleep, []

    def sleep(seconds):
        if seconds == 5 and lingering and not seen:
            p = pc.all[lingering[0]]
            pc.all[p.pid] = Process(p.pid, p.parent, p.name, 0)        # Windows no longer says when it started
            seen.append(world.slots.status()["open_by_someone_else"])
            del pc.all[p.pid]
        plain(seconds)

    world.slots.sleep = sleep
    assert world.slots.start(name, "DebugRange") == []
    assert seen == [[]]


def test_the_entry_that_shuts_out_old_versions_is_ignored(world):
    world.slots.c |= {"slots": 0}
    assert world.slots.claim("A", "x", 4)[1]["slots"] == [1, 2, 3, 4]


def test_a_waiting_claim_can_be_withdrawn(world):
    world.slots.claim("A", "x")

    def sleep(seconds):
        world.now += seconds
        with world.slots.state() as (s, _):
            waiting = next(n for n, c in s["claims"].items() if c["waiting"])
        world.slots.release(waiting)
    world.slots.sleep = sleep
    with pytest.raises(NotNow, match="withdrawn"):
        world.slots.claim("Installer", "round", pc=True, wait=5)
    with world.slots.state() as (s, _):
        assert len(s["claims"]) == 1


def test_slots_go_to_the_oldest_waiting_claim(world):
    held = [world.slots.claim(str(n), "x", minutes=45)[0] for n in range(4)]
    later = {"what": "x", "slots": [], "pc": False, "waiting": True, "since": world.now + 1, "until": world.now + 600}
    with world.slots.state() as (s, _):
        s["claims"]["later"] = {"who": "Later", **later}
    refused = []

    def sleep(seconds):
        world.now += seconds
        if held:
            world.slots.release(held.pop())
            if held:
                with pytest.raises(NotNow, match="is ahead in the queue"):
                    world.slots.claim("Small", "x")
                refused.append(1)

    world.slots.sleep = sleep
    assert world.slots.claim("Four", "x", slots=4, wait=5)[1]["slots"] == [1, 2, 3, 4]
    assert len(refused) == 3


def waiting_for(world, slots, **more):
    with world.slots.state() as (s, _):
        s["claims"]["big"] = {"who": "Big", "what": "x", "slots": [], "pc": False, "waiting": True, "wants": slots,
                              "since": world.now - 1, "until": world.now + 100000, **more}


def test_small_claims_use_the_slots_a_bigger_one_cannot(world):
    for n in range(2):
        world.slots.claim(str(n), "x", minutes=45)
    waiting_for(world, 3)
    name, got = world.slots.claim("Small", "x")
    assert got["slots"] == [3] and got["passed"] == ["big"]
    assert world.slots.claim("Small too", "x")[1]["slots"] == [4]


def test_nobody_goes_ahead_of_a_claim_that_could_start(world):
    world.slots.claim("A", "x")
    waiting_for(world, 3)
    with pytest.raises(NotNow, match="Big is ahead in the queue"):
        world.slots.claim("Small", "x")


def test_a_passed_claim_is_saved_its_slots_after_a_while(world):
    held = [world.slots.claim(str(n), "x", minutes=45)[0] for n in range(2)]
    waiting_for(world, 3)
    passer = world.slots.claim("First", "x", minutes=40)[0]
    for minutes in (8, 3):                  # commands now and then, or an idle copy would be taken back
        world.now += minutes * 60
        for name in [*held, passer]:
            world.slots.renew(name, 30)
    with pytest.raises(NotNow, match="Big is ahead in the queue"):
        world.slots.claim("Long", "x", minutes=35)
    assert world.slots.claim("Short", "x", minutes=20)[1]["slots"] == [4]    # over before a third slot could be free
    with world.slots.state() as (s, _):
        booked = s["claims"][passer]["until"]
    world.slots.renew(passer, 45)
    with world.slots.state() as (s, _):
        assert s["claims"][passer]["until"] == booked
    while world.now <= booked:
        world.now += 8 * 60
        for name in held:
            world.slots.renew(name, 30)
        if world.now <= booked:
            world.slots.renew(passer, 30)
    with pytest.raises(Cut, match="went ahead"):
        world.slots.renew(passer, 10)


def test_status_says_what_a_waiting_claim_wants(world):
    for n in range(2):
        world.slots.claim(str(n), "x")
    waiting_for(world, 3, why="only 2 of 4 slots are free")
    assert "3 slots (waiting: only 2 of 4 slots are free)" in game.describe(world.slots.status())


def test_two_waiting_for_the_whole_pc(world):
    with world.slots.state() as (s, _):
        s["claims"]["later"] = {"who": "L", "what": "x", "slots": [], "pc": True, "waiting": True, "since": world.now + 1, "until": world.now + 30}
    world.slots.claim("Earlier", "x", pc=True)


@pytest.mark.parametrize("name", ["fallout4", "modorganizer", "wabbajack"])
def test_opened_by_hand(world, pc, name):
    claim, _ = world.slots.claim("A", "x")
    pid = pc.add(name)
    with pytest.raises(NotNow, match="is open"):
        world.slots.claim("B", "x")
    with pytest.raises(NotNow, match="is open"):
        world.slots.play(claim, ["p"])
    world.slots.stop_all("Alex")
    assert pid in pc.all


def run(world, slots=1, **more):
    plans = world.tmp / "plans"
    plans.mkdir(exist_ok=True)
    for i in range(1, slots + 1):
        (plans / f"plan-{i}.txt").write_text(f"plan {i}\n")
    claim, _ = world.slots.claim("A", "x", slots)
    return claim, world.slots.run(claim, plans, world.tmp / "out", **more)


def test_run(world, pc):
    claim, (problems, version) = run(world, 3)
    assert problems == [] and len(version) == 8 and pc.launches == 1
    for i in (1, 2, 3):
        assert (world.tmp / f"out/copy-{i}/plan.txt").read_text() == f"plan {i}\n"
        assert not (world.slots.copy(i) / "plan.txt").exists()
    assert "Mine/F4SE/Plugins/Mine.dll" in json.loads((world.tmp / "out/installed.json").read_text())["files"]
    ini = world.slots.ini()
    ini.write_bytes(ini.read_bytes().replace(b"New Features", b"AI Tests"))       # as Mod Organizer does
    world.slots.release(claim)
    assert ini.read_bytes() == b"[General]\r\nselected_profile=@ByteArray(New Features)\r\nx=1\r\n"
    assert not pc.processes({"modorganizer", "fallout4"})


def test_hanging_start_is_tried_again(world, pc):
    pc.hangs = 2
    assert run(world)[1][0] == []
    assert len(pc.ended) >= 2


def test_three_hanging_starts(world, pc):
    pc.hangs = 3
    assert "hung at the start" in run(world)[1][0][0]


def test_manager_that_crashes(world, pc):
    pc.manager_crashes = 1
    assert run(world)[1][0] == [] and pc.launches == 2


def test_manager_that_keeps_crashing(world, pc):
    pc.manager_crashes = 9
    with pytest.raises(Trouble, match="closed twice"):
        run(world)
    assert pc.launches == 2


def test_terminal_in_a_closed_job(world, pc):
    pc.closed_job = True
    with pytest.raises(Trouble, match="closed job"):
        run(world)
    assert pc.launches == 0
    with world.slots.state() as (s, _):
        assert not s["requests"] and not s["restore"]


def test_manager_that_shows_an_error(world, pc, monkeypatch):
    log = world.tmp / "mo2/logs/mo_interface.log"
    log.parent.mkdir()
    log.write_text("[2026-12-25 06:50:10.036 I] fine\n[2026-12-25 06:50:10.297 E] Error 5 ERROR_ACCESS_DENIED: Access is denied. (0x5)\n")
    world.slots.sleep = world.sleep         # the host never starts
    with pytest.raises(Trouble, match="ERROR_ACCESS_DENIED"):
        run(world)
    assert pc.launches == 1 and not pc.processes({"modorganizer"})


def test_crash_and_stop_are_reported(world, pc):
    pc.plays = lambda copy: "suite\tstarted\ncrash" if copy == 1 else "suite\tstopped: no menu\ncrash"
    problems = run(world, 2)[1][0]
    assert "copy 1: the game closed or crashed" in problems[0] and problems[1] == "copy 2: stopped: no menu"


def test_stop_all_ends_a_run(world, pc):
    pc.plays = lambda copy: "suite\tstarted\n"
    claim, _ = world.slots.claim("A", "x")
    normal, rounds = world.slots.sleep, []

    def sleep(seconds):
        normal(seconds)
        with world.slots.state() as (s, _):
            playing = bool(s["games"])
        if playing and not rounds and (world.slots.copy(1) / "trace.tsv").exists():
            rounds.append(1)
            assert world.slots.stop_all("Alex")
            assert not pc.processes({"fallout4", "modorganizer"})

    world.slots.sleep = sleep
    with pytest.raises(Trouble, match="stopped all tests"):
        plan = world.tmp / "plan.txt"
        plan.write_text("p")
        world.slots.run(claim, plan, world.tmp / "out")
    assert (world.tmp / "out/copy-1/trace.tsv").exists()
    with pytest.raises(NotNow, match="Alex has the whole PC"):
        world.slots.claim("B", "x")
    world.now += 11 * 60
    world.slots.claim("B", "x")


def test_stop_all_leaves_an_install_alone(world):
    name, _ = world.slots.claim("Installer", "round", pc=True)
    world.slots.stop_all("Alex")
    world.now += 11 * 60
    with pytest.raises(NotNow, match="Installer"):
        world.slots.claim("B", "x")


def test_lapsed_claim_ends_its_game_only(world, pc):
    pc.plays = lambda copy: "suite\tready\n"
    a, _ = world.slots.claim("A", "x", minutes=5)
    b, _ = world.slots.claim("B", "x", minutes=40)
    assert world.slots.start(a, "DebugRange") == [] and world.slots.start(b, "DebugRange") == []
    assert pc.launches == 1         # the second joined the first
    world.now += 6 * 60
    assert world.slots.status()["copies_running"] == [1, 2]
    assert world.slots.status()["copies_running"] == [2]


def test_console(world, pc):
    pc.plays = lambda copy: "suite\tready\n"
    claim, _ = world.slots.claim("A", "x")
    world.slots.start(claim, "DebugRange")
    with pytest.raises(Trouble, match="no console"):
        world.slots.send(claim, ["x"])
    box = world.slots.copy(1) / "ConsoleBridge"
    for name in ("inbox", "outbox"):
        (box / name).mkdir(parents=True)
    (box / "ready.json").touch()
    normal = world.slots.sleep

    def sleep(seconds):
        normal(seconds)
        for request in (box / "inbox").glob("*.txt"):
            (box / "outbox" / f"{request.stem}.json").write_text(json.dumps({"error": "", "results": [{"output": request.read_text()}]}))

    world.slots.sleep = sleep
    assert world.slots.send(claim, ["player.getav health"])["results"][0]["output"] == "player.getav health\n"
    world.slots.stop(claim)
    assert world.slots.status()["copies_running"] == []


def test_install_that_forgot_the_test_profile(world):
    played = world.tmp / "mo2/profiles/New Features/plugins.txt"
    test = world.tmp / "mo2/profiles/AI Tests/plugins.txt"

    def install(*files, **more):
        name, _ = world.slots.claim("Installer", "round", pc=True)
        for file in files:
            file.write_text(file.read_text() + "+New\n")
        return world.slots.release(name, **more)[1]

    assert not install()
    assert install(played)
    claim, _ = world.slots.claim("A", "x")
    with pytest.raises(NotNow, match="old list"):
        world.slots.play(claim, ["p"])
    world.slots.release(claim)
    assert install() and not install(test)
    assert not install(played, test) and not install(played, synced=True)


def test_version_follows_the_files(world):
    before = world.slots.installed()["version"]
    assert world.slots.installed()["version"] == before
    (world.tmp / "mo2/mods/Mine/F4SE/Plugins/Mine.dll").write_bytes(b"22")
    assert world.slots.installed()["version"] != before


def test_claims_at_the_same_moment(tmp_path, pc, world):
    got, slots = [], world.slots

    def take():
        try:
            got.append(slots.claim("A", "x")[1]["slots"][0])
        except NotNow:
            got.append(None)

    threads = [threading.Thread(target=take) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(n for n in got if n) == [1, 2, 3, 4]


def test_quests_to_keep_quiet():
    assert [(p, int(q, 16)) for p, q in game.DEFAULTS["quiet"]] == STARTERS


def test_a_file_that_windows_holds_for_a_moment():
    left, waited = [PermissionError(), PermissionError()], []

    def read():
        if left:
            raise left.pop()
        return "text"
    assert patiently(read, waited.append) == "text" and len(waited) == 2

    def never():
        raise PermissionError
    with pytest.raises(PermissionError):
        patiently(never, lambda _: None)


def test_waiting_for_oneself_is_refused_at_once(world):
    name, _ = world.slots.claim("A", "x")
    with pytest.raises(Trouble, match="wait for itself"):
        with world.slots.state():
            world.slots.renew(name, 5)
    world.slots.renew(name, 5)


# ---------------------------------------------------------------- copies with their own list
@pytest.fixture
def draft(tmp_path):
    folder = tmp_path / "draft"
    folder.mkdir()
    (folder / "New.esp").write_text("1")
    (tmp_path / "list.json").write_text(json.dumps({"add": ["draft"]}))
    return game.read_changes(tmp_path / "list.json")


def test_copies_with_their_own_list_need_no_mod_organizer(world, draft):
    world.slots.changes = draft
    claim, _ = world.slots.claim("A", "x", 2)
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    assert world.slots.start(claim, "DebugRange") == []
    assert world.pc.launches == 0
    assert [s["changes"]["add"] for s in world.pc.specs[:2]] == [draft["add"]] * 2


def test_a_run_with_its_own_list_says_what_it_ran_on(world, draft, tmp_path):
    (tmp_path / "plan.txt").write_text("x")
    plain = world.slots.installed()["version"]
    world.slots.changes = draft
    claim, _ = world.slots.claim("A", "x")
    problems, version = world.slots.run(claim, tmp_path / "plan.txt", tmp_path / "out", env={"IRONMAN_FIXED_STEP": "60"})
    assert problems == [] and version != plain
    assert json.loads((tmp_path / "out" / "installed.json").read_text())["installed"] == plain
    assert world.pc.env["IRONMAN_FIXED_STEP"] == "60" and world.pc.env["IRONMAN_COPY"] == "1"
    (tmp_path / "draft" / "New.esp").write_text("2")
    assert world.slots.installed()["version"] not in (plain, version)


def test_both_kinds_run_side_by_side(world, draft):
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    a, _ = world.slots.claim("A", "x")
    assert world.slots.start(a, "DebugRange") == []
    world.slots.changes = draft
    b, _ = world.slots.claim("B", "x")
    assert world.slots.start(b, "DebugRange") == []
    status = world.slots.status()
    assert status["copies_running"] == [1, 2] and status["open_by_someone_else"] == [] and world.pc.launches == 1
    assert "its own list" in game.describe(status)
    world.slots.release(b)
    assert world.slots.status()["copies_running"] == [1]


def test_a_copy_with_its_own_list_that_hangs_is_started_again(world, draft, tmp_path):
    (tmp_path / "plan.txt").write_text("x")
    world.pc.hangs, world.slots.changes = 1, draft
    claim, _ = world.slots.claim("A", "x")
    assert world.slots.run(claim, tmp_path / "plan.txt", tmp_path / "out")[0] == []
    assert len(world.pc.ended) == 2         # the game and its loader


def test_a_list_that_fails_is_reported(world, draft):
    world.pc.own_error, world.slots.changes = "OSError: no", draft
    claim, _ = world.slots.claim("A", "x")
    assert "OSError: no" in world.slots.start(claim, "DebugRange")[0]


def test_a_list_that_cannot_work_is_refused_at_the_claim(world):
    world.slots.changes = {"without": ["Off"]}
    with pytest.raises(Trouble, match="Off"):
        world.slots.claim("A", "x")
    world.slots.changes = {}
    with pytest.raises(Trouble, match="whole PC"):
        world.slots.claim("A", "x", pc=True)


def test_a_game_opened_by_hand_ends_copies_with_their_own_list(world, draft):
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    world.slots.changes = draft
    claim, _ = world.slots.claim("A", "x")
    assert world.slots.start(claim, "DebugRange") == []
    alex = world.pc.add("fallout4")
    world.slots.watch_own()
    assert [p.pid for p in world.pc.processes({"fallout4"})] == [alex]


def test_mods_can_be_left_out_on_top_of_a_list(draft, tmp_path):
    assert game.read_changes(None) is None and game.read_changes(None, ["UI"]) == {"without": ["UI"]}
    assert game.read_changes(tmp_path / "list.json", ["UI"]) == {**draft, "without": ["UI"]}


def test_only_one_copy_starts_at_a_time(world, draft):
    world.slots.changes = draft
    claim, _ = world.slots.claim("A", "x")
    with world.slots.state() as (s, _):
        s["own_requests"]["1"] = {"claim": claim, "draw_every": 1, "changes": draft}
        s["loader"], s["started"] = 77, world.now - 30
    world.slots.start_own("1")
    assert world.pc.specs == []
    world.now += 31         # whoever wrote the loader down is gone
    world.slots.start_own("1")
    assert len(world.pc.specs) == 1 and world.slots.status()["copies_running"] == [1]


def test_a_copy_waits_for_the_host_of_an_older_version(world, draft):
    """That one writes its loader down, but not when it started."""
    world.slots.changes = draft
    claim, _ = world.slots.claim("A", "x")
    loader = world.pc.add("f4se_loader")
    with world.slots.state() as (s, _):
        s["own_requests"]["1"], s["loader"] = {"claim": claim, "draw_every": 1, "changes": draft}, loader
    world.slots.start_own("1")
    assert world.pc.specs == []
    del world.pc.all[loader]
    world.slots.start_own("1")
    assert len(world.pc.specs) == 1


def test_a_folder_with_dots_is_cleaned_up(tmp_path):
    """A copy with its own mod list closes at once when it gets such a path."""
    assert Slots(tmp_path / "a" / ".." / "b", {"logs": str(tmp_path)}).folder == tmp_path / "b"


# ---------------------------------------------------------------- games that stay open
@pytest.fixture
def parked(world):
    """A slot whose game was left open for the next check of build v1."""
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    world.slots.changes = {}
    claim, _ = world.slots.claim("A", "x")
    assert world.slots.start(claim, "DebugRange") == []
    assert world.slots.park(claim, "v1", {"looks": 1})
    return next(p.pid for p in world.pc.all.values() if p.name == "fallout4")


def games(world):
    return [p.pid for p in world.pc.all.values() if p.name == "fallout4"]


def test_a_parked_game_goes_to_the_next_claim_of_that_build(world, parked):
    assert world.slots.status()["free_slots"] == 4 and world.slots.status()["copies_kept_open"] == [1]
    claim, granted = world.slots.claim("B", "y", reuse=lambda: "v1")
    assert (granted["slots"], granted["reused"], games(world)) == ([1], {"looks": 1}, [parked])
    assert world.slots.slot(claim, 1) == 1
    world.now += 3600       # and it goes with its claim, as usual
    world.slots.status()
    assert games(world) == []


def test_a_parked_game_of_no_use_is_closed_when_its_slot_is_needed(world, parked):
    _, other = world.slots.claim("B", "y", reuse=lambda: "v2")
    assert other["slots"] == [2] and games(world) == [parked]
    _, rest = world.slots.claim("C", "z", slots=3)
    assert rest["slots"] == [3, 4, 1] and games(world) == []


def test_a_parked_game_closes_after_a_while(world, parked):
    world.now += world.slots.c["keep_minutes"] * 60 + 1
    world.slots.status()
    assert games(world) == []


def test_a_parked_game_makes_way_for_the_whole_pc(world, parked):
    world.slots.changes = None
    assert world.slots.claim("B", "install", pc=True, wait=5)[1]["pc"]
    assert games(world) == []


def test_a_parked_game_closes_when_someone_opens_the_game(world, parked):
    by_hand = world.pc.add("fallout4")
    world.slots.watch_own()
    assert games(world) == [by_hand]


def test_nothing_is_parked_while_someone_waits_for_the_whole_pc(world):
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    world.slots.changes = {}
    claim, _ = world.slots.claim("A", "x")
    world.slots.start(claim, "DebugRange")
    with world.slots.state() as (s, _):
        s["claims"]["w"] = {"who": "B", "what": "install", "slots": [], "pc": True, "waiting": True, "since": 0, "until": world.now + 30}
    assert not world.slots.park(claim, "v1", {})


def test_a_copy_inside_mod_organizer_is_not_parked(world):
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    claim, _ = world.slots.claim("A", "x")
    world.slots.start(claim, "DebugRange")
    assert not world.slots.park(claim, "v1", {})


def test_without_mod_organizer_every_copy_starts_by_itself(world):
    slots = Slots(world.slots.folder, {**world.slots.c, "without_manager": True}, world.pc, lambda: world.now, world.sleep)
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    claim, _ = slots.claim("A", "x")
    assert slots.start(claim, "DebugRange") == [] and world.pc.launches == 0
    slots.release(claim)
    assert slots.claim("B", "install", pc=True, wait=5)[1]["pc"]


# ---------------------------------------------------------------- idle copies, claims.log, measurements
def happened(world, event):
    lines = (world.slots.folder / "claims.log").read_text().splitlines()
    return [line for line in map(json.loads, lines) if line["event"] == event]


def test_an_idle_copy_is_taken_back_only_while_someone_waits(world):
    idle = world.slots.claim("A", "x", 4, minutes=45)[0]
    world.sleep(11 * 60)
    with world.slots.state() as (s, _):
        assert idle in s["claims"]
    got = world.slots.claim("B", "y", wait=1)[1]
    assert got["slots"] and happened(world, "idle")[0]["quiet"] >= 600
    assert happened(world, "waits")[0]["who"] == "B" and happened(world, "got")[-1]["waited"] == 5
    with pytest.raises(game.Cut, match="taken back"):
        world.slots.renew(idle, 20)


def test_a_copy_in_use_is_not_taken_back(world):
    busy = world.slots.claim("A", "x", 4, minutes=45)[0]
    for _ in range(3):
        world.sleep(5 * 60)
        world.slots.renew(busy, 45)
    with pytest.raises(NotNow):
        world.slots.claim("B", "y", wait=1)


def test_an_answer_of_the_console_counts_as_use(world):
    busy = world.slots.claim("A", "x", 4, minutes=45)[0]
    world.sleep(11 * 60)
    for n in range(1, 5):
        outbox = world.slots.copy(n) / "ConsoleBridge" / "outbox"
        outbox.mkdir(parents=True)
        os.utime(outbox, (world.now, world.now))
    with pytest.raises(NotNow):
        world.slots.claim("B", "y", wait=1)
    with world.slots.state() as (s, _):
        assert busy in s["claims"]


def test_a_measurement_waits_its_turn(world):
    first = world.slots.claim("A", "x", 4, minutes=45)[0]
    steps, order = [], []

    def act():
        # While the measurement waits, an earlier test is ahead of it and a later one behind it.
        if len(steps) == 0:
            with world.slots.state() as (s, _):
                s["claims"]["early"] = {"who": "B", "what": "y", "slots": [], "pc": False, "waiting": True, "since": world.now - 100, "until": world.now + 30}
                free = dict(s, claims={k: c for k, c in s["claims"].items() if k != first})
                order.append(world.slots.obstacle(free, [], 4, True, world.now, in_turn=True)[0])
                order.append(world.slots.obstacle(free, [], 1, False, world.now - 100)[0])
        steps.append(1)
    original = world.slots.sleep
    world.slots.sleep = lambda seconds: (act(), original(seconds))
    with pytest.raises(NotNow):
        world.slots.claim("C", "speed trial", pc=True, wait=0.5, in_turn=True)
    assert "B is ahead in the queue" in order[0] and order[1] is None


def test_the_command_line_wants_to_know_why_the_whole_pc(world, tmp_path):
    (world.slots.folder).mkdir(parents=True, exist_ok=True)
    (world.slots.folder / "config.json").write_text(json.dumps(world.slots.c))
    with pytest.raises(Trouble, match="--install"):
        game.main(["--state", str(world.slots.folder), "claim", "--as", "A", "--for", "x", "--pc"])


@pytest.mark.parametrize("kind, flags, synced", [("--install", [], True), ("--install", ["--no-sync"], False), ("--playing", [], False)])
def test_releasing_an_install_brings_the_server_up_to_date(world, monkeypatch, kind, flags, synced):
    started = []
    monkeypatch.setattr(game.server, "sync_in_background", started.append)
    monkeypatch.setattr(game.server.ServerSlots, "stop_sync", lambda self: True)
    monkeypatch.setattr(game, "Slots", lambda folder, config: world.slots)
    world.slots.c["server"] = {"ssh": "x", "folder": "y"}
    name, _ = world.slots.claim("Installer", "install", pc=True, playing=kind == "--playing")
    (world.slots.folder / "config.json").write_text("{}")
    game.main(["--state", str(world.slots.folder), "release", name, *flags])
    assert bool(started) == synced


def test_private_measurement_reserves_the_pc_and_starts_one_copy(world, draft):
    world.slots.changes = draft
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    other, _ = world.slots.claim("A", "test")
    with pytest.raises(NotNow, match="slots are taken"):
        world.slots.claim("Codex ALE-1", "timing", pc=True, in_turn=True)
    world.slots.release(other)
    name, claim = world.slots.claim("Codex ALE-1", "timing", pc=True, in_turn=True, why_pc="frame-rate")
    assert claim["slots"] == [1] and claim["why_pc"] == "frame-rate"
    world.slots.changes = None  # start is a separate invocation
    with pytest.raises(NotNow, match="whole PC"):
        world.slots.claim("B", "test")
    assert world.slots.start(name, "DebugRange") == []
    assert world.pc.launches == 0 and world.pc.specs[0]["changes"] == draft
    world.slots.stop(name)
    assert world.slots.release(name) == (True, False)
    assert world.slots.status()["claims"] == []


@pytest.mark.parametrize("interrupt", ["fallout4", "modorganizer", "expiry", "stop"])
def test_private_measurement_yields_to_owner_or_expiry(world, draft, interrupt):
    world.slots.changes = draft
    world.pc.plays = lambda copy: "suite\tready\t12:00\n"
    name, _ = world.slots.claim("A", "timing", pc=True, in_turn=True)
    assert world.slots.start(name, "DebugRange") == []
    if interrupt == "expiry":
        world.now += 1300
        # Tidy terminates the process after taking its snapshot. The next poll drops the record.
        assert name not in [c["claim"] for c in world.slots.status()["claims"]]
        assert not world.pc.processes({"fallout4"})
    elif interrupt == "stop":
        assert world.slots.stop_all("owner")
    else:
        owner = world.pc.add(interrupt)
        world.slots.watch_own()
        assert owner in world.pc.all
    assert not world.slots.status()["copies_running"]
    assert not world.slots.release(name)[0]


@pytest.mark.parametrize("playing", [False, True])
def test_private_measurement_cannot_take_an_install_or_play_lock(world, draft, playing):
    lock, _ = world.slots.claim("owner", "busy", pc=True, playing=playing)
    world.slots.changes = draft
    with pytest.raises(NotNow, match="whole PC"):
        world.slots.claim("Codex ALE-1", "timing", pc=True, in_turn=True)
    world.slots.release(lock)
    with pytest.raises(Trouble, match="requires --in-turn"):
        world.slots.claim("owner", "busy", pc=True, playing=playing)
