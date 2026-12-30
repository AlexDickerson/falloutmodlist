"""python -m pytest test_watch.py"""
import json
import os
import subprocess

import pytest

import watch
from pc import Process

T0 = 1_798_270_000


class World:
    def __init__(self, tmp):
        self.now, self.running = T0, []
        self.folder, self.tests = tmp / "_slots" / "game", tmp / "AITests"
        self.folder.mkdir(parents=True)
        self.watch = watch.Watch(self.folder, self.tests, self, lambda: self.now)
        self.state = {"claims": {}, "games": {}, "requests": {}, "unsynced": False}

    def processes(self, names):
        return [Process(pid, 1, "fallout4", pid * 10) for pid in self.running]

    def claim(self, name, who="A", what="x", slots=(), pc=False, waiting=False, **more):
        self.state["claims"][name] = {"who": who, "what": what, "slots": list(slots), "pc": pc, "waiting": waiting, "since": self.now, "until": self.now + 1200, **more}

    def game(self, slot, claim, pid):
        self.running.append(pid)
        self.state["games"][str(slot)] = {"process": [pid, pid * 10], "claim": claim, "since": self.now}

    def record(self, copy, text, plan="run shout 1\nrun hole-up 1\nrun hole-up 1\n"):
        folder = self.tests / f"copy-{copy}"
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in (("trace.tsv", text), ("plan-taken.txt", plan)):
            (folder / name).write_text(content)
            os.utime(folder / name, (self.now, self.now))

    def checks(self, claim, doing, **counts):
        (self.folder / "steps").mkdir(exist_ok=True)
        (self.folder / "steps" / f"{claim}.json").write_text(json.dumps({"doing": doing, "counts": counts, "of": 36, "shared": False, "build": "abcd1234"}))

    def look(self, after=10):
        self.now += after
        (self.folder / "state.json").write_text(json.dumps(self.state))
        return self.watch.look()

    def page(self, after=10):
        return watch.page(self.look(after))


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_nothing_going_on(world):
    text = world.page()
    assert "Nothing is being tested" in text and "Free: copies 1, 2, 3, 4" in text and "Waiting" not in text


def test_a_plan_shows_its_run_and_then_its_end(world):
    world.look()
    world.claim("c1", "Fix the reload", "shout test", [2])
    assert "Copy 2: no game running" in world.page()
    world.state["requests"]["2"] = {"claim": "c1"}
    assert "Copy 2: the game is starting" in world.page()
    world.state["requests"].clear()
    world.game(2, "c1", 50)
    assert "Copy 2: the game is running" in world.page()
    world.record(2, "suite\tstarted\nrun\t1\tshout\tx\nend\t9\tdone\nrun\t2\thole-up\tx\n")
    assert "Copy 2: run 2 of 3: hole-up" in world.page()
    world.record(2, "run\t1\tshout\tx\nend\t9\tdone\nrun\t2\thole-up\tx\nend\t9\nrun\t3\thole-up\tx\nend\t9\nsuite\tfinished\tx\n")
    assert "Copy 2: played all 3 runs, ended" in world.page()
    world.state["claims"].clear()
    text = world.page()
    assert "played all 3 runs" in text.split("## Finished")[1] and "Nothing is being tested" in text


def test_a_recording_from_before_the_claim_is_not_its_own(world):
    world.record(1, "run\t1\told\tx\nsuite\tfinished\tx\n")
    world.look()
    world.claim("c1", slots=[1])
    assert "Copy 1: no game running" in world.page()


def test_checks_show_the_one_at_work_and_the_result(world):
    world.look()
    world.claim("c1", "Me", "game checks: a, b", [1])
    world.checks("c1", "health-500", passed=4, failed=1)
    assert "Copy 1: checking health-500, 1 failed, 4 passed so far, 36 in all" in world.page()
    world.checks("c1", "", passed=30, failed=2)
    world.state["claims"].clear()
    assert "2 failed, 30 passed" in world.page().split("## Finished")[1]


def test_a_test_that_broke_off_is_not_shown_as_done(world):
    world.look()
    world.claim("c1", slots=[1])
    world.record(1, "run\t1\tshout\tx\nend\t9\tdone\nrun\t2\thole-up\tx\n")
    world.look()
    world.state["claims"].clear()
    assert "stopped after 1 of 3 runs" in world.page()


def test_games_that_the_holder_of_the_pc_started_past_the_tool(world):
    world.look()
    world.claim("c1", "Faster", "trial", pc=True)
    world.running = [7]
    world.now += 5
    world.record(6, "run\t1\tshout\tx\n")
    text = world.page()
    assert "Faster has the whole PC" in text and "Copy 6: run 1 of 3: shout" in text and "Free" not in text and "no test started it" not in text


def test_a_game_that_no_test_started(world):
    world.running = [7]
    assert "no test started it" in world.page()


def server_world(world, **claims):
    (world.folder / "config.json").write_text(json.dumps({"server": {"slots": 3}}))
    (world.folder / "server-state.json").write_text(json.dumps({"claims": claims, "stop": []}))


def on_server(world, who, slots=(), waiting=False, what="y"):
    return {"who": who, "what": what, "slots": list(slots), "waiting": waiting, "since": world.now, "until": world.now + 1200, "changes": {}}


def test_server_claims_show_with_their_progress_and_end(world):
    world.look()
    server_world(world, s1=on_server(world, "Armor", [1, 2]), s2=on_server(world, "Guns", waiting=True))
    text = world.page()
    assert "Nothing is being tested on the PC. 2 of 3 server slots in use." in text
    part = text.split("## On the server")[1]
    assert "Has server slots 1, 2" in part and "Free: server slot 3" in part and "**Guns**" in part
    assert "Free: copies 1, 2, 3, 4" in text      # the PC's copies are its own
    world.checks("s1", "reload", passed=3)
    assert "Now: checking reload, 3 passed so far" in world.page()
    world.record(1, "run\t1\tshout\tx\nsuite\tfinished\tx\n")      # the PC's copy 1, not the server's slot 1
    server_world(world)
    finished = world.page().split("## Finished")[1]
    assert "Ran on the server" in finished and "played" not in finished


def test_no_server_part_without_a_server(world):
    assert "server" not in world.page().lower()


def test_the_queue_is_in_the_order_the_tool_serves(world):
    for name, who in (("a", "First"), ("b", "Second"), ("c", "Second")):
        world.claim(name, who, "x", waiting=True)
        world.now += 1
    world.claim("d", "Installer", "round", pc=True, waiting=True)
    assert [(w["who"], w["copies"]) for w in world.look(1)["waiting"]] == [("Installer", 1), ("First", 1), ("Second", 2)]


def test_a_claim_that_ran_out_is_gone_before_the_tool_tidies_up(world):
    world.claim("s", "Slot", slots=[1])
    world.claim("w", "Waits", waiting=True)
    world.look()
    view = world.look(1300)
    assert not view["held"] and not view["waiting"]
    world.claim("p", "Installer", pc=True)
    assert world.look(1300)["held"][0]["overdue"]


def test_the_time_in_the_queue_is_not_part_of_the_test(world):
    world.look()
    world.claim("c1", slots=[], waiting=True)
    world.look()
    world.now += 600
    world.state["claims"]["c1"] |= {"waiting": False, "slots": [1], "until": world.now + 1200}
    world.look(100)     # a pause of more than two minutes would make it unsure
    assert world.look()["held"][0]["unsure"]
    world.claim("c2", slots=[2], waiting=True)
    world.look()
    world.state["claims"]["c2"]["waiting"] = False
    held = next(h for h in world.look()["held"] if h["slots"] == [2])
    assert held["began"] == world.now and not held["unsure"]


def test_what_ended_while_the_view_was_off_has_no_time(world):
    world.look()
    world.claim("c1", slots=[1])
    world.look()
    world.state["claims"].clear()
    assert "ended while this view was off" in world.page(5000)


def test_copies_of_one_call_are_one_finished_test(world):
    world.look()
    for n in (1, 2):
        world.claim(f"c{n}", "Installer", "full", [n])
        world.checks(f"c{n}", "", passed=n)
    world.look()
    del world.state["claims"]["c1"]
    world.look()
    world.state["claims"].clear()
    assert [f["results"] for f in world.look()["finished"]] == [["2 passed", "1 passed"]]


def test_own_lists_in_words(world):
    assert watch.own_list(None) is None and watch.own_list({}) == "the installed list"
    assert watch.own_list({"without": ["PrismaUI F4"], "add": ["E:\\x\\My Mod"], "ini": {"a": 1}}) == "its own list: without PrismaUI F4; plus My Mod; changed ini"


def test_the_build_number_is_the_one_of_the_slot_tool(world, tmp_path):
    from game import LISTS, Slots
    config = {"manager": str(tmp_path / "mo2" / "ModOrganizer.exe"), "logs": str(tmp_path)}
    profile, mod = tmp_path / "mo2" / "profiles" / "AI Tests", tmp_path / "mo2" / "mods" / "Mine" / "F4SE" / "Plugins"
    profile.mkdir(parents=True), mod.mkdir(parents=True)
    for name in LISTS:
        (profile / name).write_text("+Mine\n")
    (mod / "Mine.dll").write_bytes(b"1")
    (world.folder / "config.json").write_text(json.dumps(config))
    assert world.look()["build"] is None
    wanted = Slots(world.folder, config, world).installed()["version"]
    assert world.look()["build"] == wanted


def test_text_of_threads_does_nothing_on_github():
    assert watch.safe("@human see #12 <b>*x*\n# y") == "@\u200bhuman see #\u200b12 \\<b\\>\\*x\\* # y"


def test_sends_changes_and_a_sign_of_life_but_not_every_look(world):
    sent = []
    (world.folder / "state.json").write_text(json.dumps(world.state))

    def sleep(seconds):
        world.now += seconds
    follow = lambda rounds, send: watch.follow(world.watch, send, sleep, lambda: world.now, lambda text: sent.append("error"), rounds)
    follow(70, sent.append)         # 700 seconds
    assert len(sent) == 3
    sent.clear()

    def broken(text):
        raise subprocess.TimeoutExpired("gh", 60)
    follow(70, broken)
    assert sent == ["error"] * 4    # after 0, 60, 180 and 420 seconds
