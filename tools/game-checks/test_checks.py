"""The checks against a made-up game that follows the same rules. python -m pytest"""
import contextlib
import copy
import json
import os
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import check
import checks
import session

SETTINGS = {"fSprintActionPointsDrainMult": 1.0, "fAVDHealthStartEndMult": 0.0, "fHealthEnduranceMult": 0.0, "fHealthEnduranceOffset": 0.0}
WORN = {"00000944": 30.0, "00000826": 50.0}
KIT = [{"plugin": "mwiim4.esp", "id": "000001", "label": "M4A1"}, {"plugin": "Fallout4.esm", "id": "01F278", "count": 600, "label": "5.56"}]


class FakeSlots:
    """Plays the part of game-slots and of the game behind it."""

    changes = usual = None
    IN_SAVES = "av", "items", "gun", "loaded", "mode", "level", "worn"

    def __init__(self, tmp):
        self.c = {"logs": tmp, "manager": tmp / "MO" / "ModOrganizer.exe", "profile": "AI Tests"}
        self.folder = tmp / "slots" / "game"
        self.tmp, self.time, self.released, self.profile = tmp, 0.0, [], tmp / "MO" / "profiles" / "AI Tests"
        (self.profile / "saves").mkdir(parents=True)
        (self.profile / "settings.ini").write_text("[General]\nLocalSaves=true\n")
        self.place, self.menus, self.saved, self.loads = [-496, -424, 0], ["HUDMenu"], None, True
        self.av = dict(health=500.0, actionpoints=0.0, carryweight=0.0, strength=5.0, endurance=5.0, agility=5.0, perception=1.0, charisma=1.0, intelligence=1.0, luck=1.0)
        self.gs, self.items, self.cell, self.level = dict(SETTINGS), {}, "0009BD2A", 1
        self.ap, self.sprint, self.gun, self.loaded, self.mode = 100.0, 0.0, None, 30, 2
        self.kit_gives, self.burst, self.first_person = KIT, 3, False
        self.av["damageresist"], self.worn, self.shooter, self.health_of, self.aimed = 0.0, 0.0, None, {"00000B7E": 180.0, "00000B78": 380.0}, None
        self.gs["fDamageWeaponMult"] = 1.0
        for name in checks.OURS:
            self.write(name, "ready")

    def write(self, plugin, text, level="I"):
        with open(self.tmp / f"{plugin}.log", "a", encoding="utf-8") as f:
            f.write(f"[00:00:00.000] [1] [{level}] {text}\n")

    def installed(self): return {"version": "abcd1234", "files": {}}
    def claim(self, who, what, minutes, wait, **_): return "c1", {}
    def start(self, claim, visit): return []
    def renew(self, claim, minutes): pass
    def pc_wanted(self, claim=None): return None
    @contextlib.contextmanager
    def state(self): yield {}, []
    def claim_of(self, s, claim):
        if claim in self.released:
            raise check.Trouble("there is no claim")
    def sleep(self, seconds): self.while_waiting()
    def while_waiting(self): pass
    def stop(self, claim, out): pass
    def release(self, claim): self.released.append(claim)
    def slot(self, claim, copy): return copy
    def own_folder(self, slot): return self.folder / "own" / f"slot-{slot}"
    def copy(self, slot): return self.tmp / "copy-1"
    def send(self, claim, lines, copy, seconds):
        return {"error": "", "results": [{"error": "", "output": str(self.answer(line))} for line in lines]}

    def loaded_save(self): pass
    def ap_max(self): return 50 + 10 * self.av["endurance"] + self.av["actionpoints"]

    def wait(self, seconds):
        self.time += seconds
        running = min(self.sprint, seconds)
        self.sprint -= running
        self.ap -= running * 10 * self.gs["fSprintActionPointsDrainMult"]
        self.ap = min(self.ap_max(), self.ap + (seconds - running) * (1 + self.av["agility"]))

    def health(self):
        more = self.av["endurance"] * (self.gs["fAVDHealthStartEndMult"] + self.level * self.gs["fHealthEnduranceMult"])
        return self.av["health"] + more

    def game_state(self):
        gun = self.gun and {"id": self.gun, "loaded": self.loaded, "capacity": 30, "carried": self.items.get(self.ammo(), 0)}
        return json.dumps({"time": self.time, "paused": bool(set(self.menus) - {"HUDMenu", "PowerArmorHUDMenu"}), "menus": self.menus, "cell": self.cell, "health": self.health(), "health_max": self.health(), "ap": self.ap, "ap_max": self.ap_max(),
                           "carry_weight": 100 + 30 * self.av["strength"] + self.av["carryweight"], "drawn": True, "gun_state": 0, "place": self.place, "gun": self.gun and gun})

    # In this game, a gun is known by the last six digits of its number.
    def ammo(self): return "00000FAF" if self.gun == "00000F99" else "0001F278"

    def next_mode(self):
        self.mode = (self.mode + (2 if self.gun == "00000001" and self.mode == 0 else 1)) % 3      # the M4A1 has no burst
        self.write("SelectFire", f"weapon {self.gun} is now in {['Semi-auto', '3-round burst', 'Full auto'][self.mode]}")

    def fire(self, seconds):
        shots = min(self.loaded, [1, self.burst, max(1, round(seconds * 12))][self.mode])
        self.loaded -= shots
        self.items[self.ammo()] -= shots
        self.loaded = self.loaded or min(30, self.items[self.ammo()])

    def hit(self, target, weapon, damage, pellets=1):
        fields = ["1", "gun", "a", target, f"gun [{weapon}]", "1", "ammo", "0", f"{pellets}", "torso", "0", "0", "1", "0", "0", "0", "0", f"{damage}", f"{self.time}"]
        with open(self.tmp / "DamageThreshold-hits.tsv", "a", encoding="utf-8") as f:
            f.write(("armor\t" + "\t".join(fields) + "\n") * pellets)

    def distance(self): return abs(700 - round(self.place[1]))

    def actors(self):
        near = [dict(id=i, health=h, dead=h <= 0, loaded=True, distance=self.distance()) for i, h in self.health_of.items()]
        return json.dumps(near + ([dict(id="FF000001", dead=False, loaded=True)] if self.shooter is not None else []))

    def shoot(self):
        damage = max(1, 20 if self.aimed == "00000B78" else 200 * self.gs["fDamageWeaponMult"])
        self.health_of[self.aimed] -= damage
        self.hit(f"x ref {self.aimed}", self.gun, damage, 1 if self.aimed == "00000B78" else 8)

    def enemy(self, verb, rest):
        if verb == "equipitem": self.shooter = rest[0]
        elif verb == "startcombat":
            armor = self.worn + self.av["damageresist"]
            for _ in range(8):
                self.time += 1
                pellets, each = (8, 25) if self.shooter == "00000015" else (1, 65)  # Remington 870
                self.hit("Player ref 00000014", self.shooter, pellets * max(each * 0.05, each - armor))
        elif verb == "disable": self.shooter = None
        return ""

    def answer(self, line):
        verb, *rest = line.split()
        if verb == "!actors": return self.actors()
        if verb.endswith(".getpos"): return f"GetPos: {rest[0]} >> {0 if rest[0] == 'x' else 700}.00"
        if verb == "!aim": self.aimed = rest[0]; return f"Chest at {self.distance() + (0 if self.first_person else 250)}"
        if verb.startswith("FF000001."): return self.enemy(verb[9:], rest)
        if verb == "!state": return self.game_state()
        if verb == "!wait": return self.wait(float(rest[0]))
        if verb == "!id": return f"00{rest[-1]}"
        if verb == "!press":
            if rest[0] == "78": self.next_mode()
            elif rest[0] == "ReadyWeapon": self.loaded = 30
            elif rest[0] == "PrimaryAttack" and self.aimed: self.shoot()
            elif rest[0] == "PrimaryAttack": self.fire(float(rest[1]))
            elif rest[0] == "Forward+Sprint": self.sprint = float(rest[1])
        elif verb == "save":
            self.saved = list(self.place)
            self.kept = getattr(self, "kept", {}) | {rest[0]: {k: copy.deepcopy(getattr(self, k)) for k in self.IN_SAVES}}
            file = self.profile / "saves" / f"{rest[0]}.fos"
            file.write_text("x")
            os.utime(file, (time.time() + self.time, time.time() + self.time))
        elif verb == "load" and self.loads:
            self.place = list(self.saved)
            for k, v in self.kept[rest[0]].items(): setattr(self, k, copy.deepcopy(v))
            self.loaded_save()
        elif verb == "coc": self.cell = "0009BD2A" if rest[0] == "DebugRange" else "00000001"
        elif verb == "getgs": return f"{rest[0]} >> {self.gs[rest[0]]}"
        elif verb == "setgs": self.gs[rest[0]] = float(rest[1])
        elif verb == "cgf" and "Person" in line: self.first_person = "First" in line
        elif verb == "cgf": self.menus = ["HUDMenu"]
        elif verb == "00000801.activate":
            self.menus = ["HUDMenu", "ExamineMenu"]
            self.av["carryweight"] = 5000
            for e in self.kit_gives: self.items[f"00{e['id']}"] = max(self.items.get(f"00{e['id']}", 0), e.get("count", 1))
        elif verb.startswith("player."):
            return self.player(verb[7:], rest)
        return ""

    def player(self, verb, rest):
        if verb == "setpos": self.place[" xy".index(rest[0]) - 1] = float(rest[1])
        if verb == "getangle": return "GetAngle: Z >> 0.00"
        if verb == "getav": return f"GetActorValue: x >> {self.av[rest[0]]}"
        if verb == "setav": self.av[rest[0]] = float(rest[1])
        elif verb == "modav": self.av[rest[0]] += float(rest[1])
        elif verb == "damageav": self.ap -= float(rest[1])
        elif verb == "setlevel": self.level = int(rest[0])
        elif verb == "getitemcount": return f"GetItemCount: a (1) >> {self.items.get(rest[0], 0)}.00"
        elif verb in ("additem", "removeitem"):
            self.items[rest[0]] = self.items.get(rest[0], 0) + int(rest[1]) * (1 if verb == "additem" else -1)
            if verb == "additem" and rest[0] == "00000001": self.items["0001F278"] = self.items.get("0001F278", 0) + 4      # a gun brings rounds
        elif verb == "unequipitem": self.gun = None
        elif verb == "unequipall": self.gun, self.worn = None, 0.0
        elif verb == "placeatme": self.shooter = ""
        elif verb == "equipitem" and rest[0] in (*WORN, "0001EED7"): self.worn = WORN.get(rest[0], 0.0)
        elif verb == "moveto":
            self.place = [0, 700, 0]
            self.health_of.update({"00000B7E": 180.0, "00000B78": 380.0})
        elif verb == "equipitem" and self.gun != rest[0]:
            self.gun, self.loaded, self.mode = rest[0], 30, 2
            carried = self.items.get("0001F278", 0)
            self.write("Magazines", f"in hand: gun 1, ammo 2, {carried} carried, {min(4, -(-(carried - 30) // 30))} magazines shown")
        return ""


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(session.Game.reload, "__defaults__", (lambda _: None, False))      # no real waiting
    return FakeSlots(tmp_path)


def play(fake, only=None, prove=False):
    chosen = [c for c in checks.CHECKS if not only or c.id in only]
    return check.play(fake, chosen, [dict(e) for e in KIT], fake.tmp / "out", prove, say=lambda _: None, clock=lambda: 0)["results"]


def test_all_pass_and_every_check_notices_its_fault(fake):
    results = play(fake, prove=True)
    assert {k: r["note"] for k, r in results.items() if r["state"] not in ("passed", "partly")} == {}
    assert {k: r["with_fault"] for k, r in results.items() if not r["notices_fault"]} == {}
    assert len(results) == len(checks.CHECKS)
    assert fake.released == ["c1"]


@pytest.mark.parametrize("break_it, id, says", [
    (lambda f: f.av.update(health=100), "health-500", "is 100, but should be 500"),
    (lambda f: f.write("DerivedStats", "function not as expected", "E"), "plugins", "DerivedStats: function not as expected"),
    (lambda f: (f.tmp / "Magazines.log").unlink(), "plugins", "Magazines didn't load"),
    (lambda f: (f.tmp / "crash-2026.log").write_text("x"), "util-load", "crash log"),
    (lambda f: setattr(f, "burst", 4), "burst-three", "a tap fired 4"),
    (lambda f: setattr(f, "kit_gives", KIT[:1]), "test-kit", "1 of 2 items: 5.56"),
])
def test_faults_in_the_list(fake, break_it, id, says):
    break_it(fake)
    result = play(fake, [id])[id]
    assert result["state"] == "failed" and says in result["note"]


def test_a_game_that_does_not_start(fake):
    fake.start = lambda claim, visit: ["copy 1: the game closed or crashed before the end"]
    assert play(fake)["util-load"]["state"] == "failed"
    assert fake.released == ["c1"]


def test_a_game_that_stops_answering(fake):
    def send(*_):
        raise check.Trouble("copy 1 of this claim isn't running")
    fake.send = send
    results = play(fake)
    assert list(results) == ["util-load"] and results["util-load"]["state"] == "failed"


def test_an_open_menu_is_not_a_failure_of_the_list(fake):
    fake.menus.append("PauseMenu")
    result = play(fake, ["burst-three"])["burst-three"]
    assert result["state"] == "unknown" and "PauseMenu" in result["note"]


def test_nothing_is_saved_in_a_profile_without_its_own_saves(fake):
    (fake.profile / "settings.ini").write_text("[General]\nLocalSaves=false\n")
    assert play(fake, ["stats-save"])["stats-save"]["state"] == "unknown"
    assert fake.saved is None


def test_a_copy_with_its_own_list_has_its_own_saves(fake):
    fake.changes = {}
    fake.profile = fake.folder / "own" / "slot-1" / "files" / "profile"
    (fake.profile / "saves").mkdir(parents=True)
    session.Game(fake, "c1", 0).reload(sleep=lambda _: None)
    assert fake.saved


def test_without_the_ui_only_its_absence_is_forgiven(fake):
    fake.c["ui_mods"] = ["PrismaUI F4"]
    fake.write(checks.OURS[0], "PrismaUI is missing or older than this needs, so the rig screen is off", "E")
    game, plain = session.Game(fake, "c1", 0), next(c for c in checks.CHECKS if c.id == "plugins")
    with pytest.raises(checks.Wrong):
        plain.run(game, KIT)
    fake.changes = {"without": ["PrismaUI F4"]}
    plain.run(game, KIT)
    fake.write(checks.OURS[0], "something else", "E")
    with pytest.raises(checks.Wrong):
        plain.run(game, KIT)


def test_a_load_that_does_nothing_is_noticed(fake):
    fake.loads = False
    game = session.Game(fake, "c1", 0)
    with pytest.raises(session.CantTell):
        game.reload(sleep=lambda _: None)


def test_the_right_number_of_rounds_although_the_game_removes_too_few(fake):
    answer, short = fake.answer, []

    def stingy(line):
        verb, *rest = line.split()
        if verb == "player.removeitem" and not short:
            short.append(line)
            line = f"{verb} {rest[0]} 6"
        return answer(line)
    fake.answer = stingy
    fake.items["0001F278"] = 600
    session.Game(fake, "c1", 0).carry("0001F278", 75)
    assert short and fake.items["0001F278"] == 75


def test_an_error_of_the_check_is_not_a_failure_of_the_list(fake):
    fake.answer = lambda line: "not in this game"
    assert play(fake, ["burst-three"])["burst-three"]["state"] == "unknown"


MY_FILE = """from checks import Wrong, check, stat


@check("my-luck", fault=stat("luck", 1))
def luck(game, kit):
    if (found := game.number("player.getav luck")) != 1:
        raise Wrong(f"Luck is {found:g}, but should be 1.")
    return "Luck is 1."
"""


@pytest.fixture
def my_file(tmp_path):
    before = list(checks.CHECKS)
    (tmp_path / "my_checks.py").write_text(MY_FILE)
    yield tmp_path / "my_checks.py"
    checks.CHECKS[:] = before


def test_checks_from_a_file_of_their_own(fake, my_file):
    fake.av["luck"] = 1.0
    names = check.load_file(my_file)
    assert names == ["my-luck"]
    result = play(fake, names, prove=True)["my-luck"]
    assert result["state"] == "passed" and result["notices_fault"]
    with pytest.raises(ValueError):
        check.load_file(my_file)


def test_the_extra_files_load(my_file):
    before = list(checks.CHECKS)
    for file in (check.Path(check.__file__).parent / "extra").glob("*.py"):
        source = file.read_text(encoding="utf-8")
        if "@check(" not in source and "def main(" in source:        # a script of its own, like gun_lights.py
            continue
        assert check.load_file(file)
        checks.CHECKS[:] = before


def test_a_file_that_borrows_from_another(my_file):
    extra = check.Path(check.__file__).parent / "extra"
    assert check.load_file(extra / "power_armor_reloads.py") == ["tac-reload-pa-big"]
    assert "small-guns-in-power-armor" in check.load_file(extra / "power_armor_guns.py")
    assert "tac-reload-mp5" in check.load_file(extra / "parts_and_reloads.py")


def test_the_series_of_pictures(my_file):
    import pictures
    gun = {"item": "pos-forward", "subject": "M1 Garand (.30-06)", "gun": ["M1Garand.esp", "000F99"], "poses": ["hip", "aimed"]}
    helmet = {"item": "preview-face-2", "subject": "Helmet", "preview": ["f3metalarmor.esp", "000F9A"]}
    assert pictures.read_series([gun, helmet]) == ["pos-forward--m1-garand-.30-06--hip.jpg", "pos-forward--m1-garand-.30-06--aimed.jpg", "preview-face-2--helmet--preview.jpg"]
    for wrong in ([gun, gun], [{**gun, "poses": ["sideways"]}], [{**gun, "scope": 1}], [{"item": "x", "subject": "nothing"}]):
        with pytest.raises(ValueError):
            pictures.read_series(wrong)


def test_pictures_from_a_list_of_your_own(tmp_path, monkeypatch):
    import pictures
    seen = []
    monkeypatch.setattr(pictures, "Slots", lambda folder, config: SimpleNamespace(changes=None))
    monkeypatch.setattr(pictures, "play", lambda slots, *_: seen.append(slots.changes) or [])
    for name, text in (("config.json", "{}"), ("list.json", '{"add": ["ready"]}'), ("series.json", '[{"item": "x", "subject": "y", "preview": ["a.esp", "1"]}]')):
        (tmp_path / name).write_text(text)
    call = ["--as", "me", "--slots", str(tmp_path), "--series", str(tmp_path / "series.json"), "--out", str(tmp_path / "out")]
    assert pictures.main(call) == pictures.main([*call, "--list", str(tmp_path / "list.json")]) == 0
    assert seen == [None, {"add": [str(tmp_path / "ready")]}]


def test_the_claim_says_who(fake):
    said = []
    fake.claim = lambda who, what, minutes, wait, **_: said.append((who, what)) or ("c1", {})
    check.play(fake, [c for c in checks.CHECKS if c.id == "health-500"], [], fake.tmp / "out", False, say=lambda _: None, clock=lambda: 0, who="My thread")
    assert said == [("My thread", "1 game check: health")]


@pytest.mark.parametrize("states, code", [
    ([("passed", True), ("partly", True)], 0),
    ([("passed", None)], 0),
    ([("passed", True), ("failed", None), ("unknown", None)], 1),
    ([("passed", True), ("unknown", None)], 3),
    ([("passed", False)], 3),
])
def test_exit_codes(states, code):
    assert check.exit_code([{"state": s} | ({} if n is None else {"notices_fault": n}) for s, n in states]) == code


def test_slope_leaves_out_the_waiting():
    states = [{"time": t, "ap": max(0, t - 2) * 6} for t in range(10)]
    assert session.slope(states, "ap", True) == 6
    with pytest.raises(session.CantTell):
        session.slope(states[:4], "ap", True)


def test_kit_takes_the_larger_count():
    a, b = {"plugin": "A.esp", "id": "1", "count": 5}, {"plugin": "a.esp", "id": "000001", "count": 9}
    kit = check.read_kit({"sections": [{"kit": [a], "items": [{"id": "x", "kit": [b]}]}]})
    assert [e["count"] for e in kit] == [9]


# ---------------------------------------------------------------- several copies
def a_check(id, note="ok", **how):
    return checks.Check(id, lambda game, kit: note, None, **how)


def on_board(fake, chosen, folder, copy, seconds=None, say=lambda _: None):
    return check.play(fake, chosen, [dict(e) for e in KIT], fake.tmp / f"copy-{copy}", False, say=say, clock=lambda: 0, board=check.Board(chosen, folder, copy, seconds))


def test_two_copies_share_the_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(session.Game.reload, "__defaults__", (lambda _: None, False))
    (tmp_path / "board").mkdir()
    fakes = [FakeSlots(tmp_path / str(n)) for n in (1, 2) if not (tmp_path / str(n)).mkdir()]
    # The second one plays a part whenever the first has finished a check.
    both, second = {}, []

    def meanwhile(_):
        if not second:
            second.append(True)
            both[2] = on_board(fakes[1], checks.CHECKS, tmp_path / "board", 2)
    both[1] = on_board(fakes[0], checks.CHECKS, tmp_path / "board", 1, say=meanwhile)
    done = [set(r["results"]) for r in both.values()]
    assert done[0] & done[1] == set(check.EVERYWHERE)
    assert done[0] | done[1] == {c.id for c in checks.CHECKS}
    report = check.together(both, checks.CHECKS)
    assert report["copies"] == 2 and check.exit_code(report["results"].values()) == 0


def test_the_order_of_the_checks(tmp_path):
    chosen = [a_check("plugins"), a_check("kit-1", group="kit", last=True), a_check("kit-2", group="kit", last=True), a_check("shared", alone=True),
              a_check("short"), a_check("long"), a_check("new"), a_check("fresh", fresh=True)]
    board = check.Board(chosen, tmp_path, 1, {"short": 5, "long": 50})
    assert [c.id for c in board.next(fresh=True)] == ["fresh"] and board.next(fresh=True) is None
    assert [[c.id for c in g] for g in board.rest()] == [["new"], ["long"], ["short"], ["shared"], ["kit-1", "kit-2"]]
    assert check.Board(chosen, tmp_path, 2).next() is None


def test_a_run_without_its_own_list_leaves_out_what_needs_one():
    check.load_file(check.Path(check.__file__).parent / "extra" / "installed.py")
    added = [c for c in checks.CHECKS if c.id in ("survival-needs", "game-settings")]
    try:
        kept, left_out = check.without_own_list(added)
        assert [c.id for c in kept] == ["game-settings"] and left_out == ["survival-needs"]
    finally:
        del checks.CHECKS[-17:]


def test_what_spoils_the_game_runs_after_everything_else():
    chosen = [a_check("tina-barrels-2"), a_check("shot"), a_check("kit-1", group="kit", last=True)]
    assert list(check.Board(chosen).groups) == ["shot", "kit", "tina-barrels-2"]


def test_a_key_is_pressed_now_and_then_and_its_answer_is_left_out(monkeypatch):
    sent, now = [], [100.0]
    slots = SimpleNamespace(send=lambda claim, lines, *_: sent.append(lines) or {"error": "", "results": [{"error": "", "output": line} for line in lines]})
    monkeypatch.setattr(session.time, "monotonic", lambda: now[0])
    game = session.Game(slots, "c1", 0)
    assert game.run("a", "b") == ["a", "b"] and game.run("c") == ["c"]
    now[0] += 20
    assert game.run("!press Back 1") == ["!press Back 1"] and game.run("d") == ["d"]
    assert sent == [[session.AWAKE, "a", "b"], ["c"], ["!press Back 1"], ["d"]]


def test_a_check_that_changes_what_all_share_waits_until_no_other_copy_plays(fake, tmp_path):
    folder = tmp_path / "board"
    folder.mkdir()
    other, seen = folder / "playing-2", []
    other.touch()
    fake.while_waiting = lambda: other.unlink()
    alone = checks.Check("alone", lambda game, kit: seen.append(other.exists()) or "ok", None, alone=True)
    report = on_board(fake, [alone, a_check("after", last=True)], folder, 1)
    assert seen == [False] and list(report["results"]) == ["alone", "after"]
    assert not (folder / "playing-1").exists()


def test_a_copy_that_waited_until_nothing_was_left_starts_no_game(fake, tmp_path):
    chosen = [a_check("one")]
    fake.start = None
    fake.claim = lambda who, what, minutes, wait, **_: check.Board(chosen, tmp_path).next() and fake.sleep(5)
    assert on_board(fake, chosen, tmp_path, 1) is None
    fake.sleep(5)       # as before


def report_of(start, end, **states):
    return {"at": "t", "build": "b", "minutes": 1, "from": start, "to": end, "results": {k.replace("_", "-"): {"state": s, "note": s} for k, s in states.items()}}


class Call:
    def __init__(self, code): self.code = code
    def poll(self): return self.code


def test_the_results_of_the_copies_come_together(tmp_path):
    parts = {1: report_of(0, 60, util_load="passed", one="passed"), 2: report_of(30, 180, util_load="failed", two="partly")}
    parts[1]["results"]["util-load"] |= {"notices_fault": True, "with_fault": "x"}

    def launch(n):
        if n in parts:
            (tmp_path / "out" / f"copy-{n}").mkdir()
            (tmp_path / "out" / f"copy-{n}" / "results.json").write_text(json.dumps(parts[n]))
        return Call(0 if n in parts else 2)
    report = check.share(launch, 3, [a_check(i) for i in ("util-load", "one", "two", "three")], tmp_path / "out", sleep=lambda _: None)
    results = report["results"]
    assert {k: r["state"] for k, r in results.items()} == {"util-load": "failed", "one": "passed", "two": "partly", "three": "unknown"}
    assert results["util-load"]["copy"] == 2 and results["util-load"]["notices_fault"]
    assert (report["minutes"], report["copies"]) == (3, 2)
    with pytest.raises(check.NotNow):
        check.share(lambda n: Call(2), 2, [a_check("one")], tmp_path / "busy", sleep=lambda _: None)


def test_a_game_that_closes_in_the_middle(fake, tmp_path):
    def closes(game, kit):
        raise check.Trouble("the game closed")
    results = on_board(fake, [a_check("first"), checks.Check("second", closes, None)], tmp_path, 1)["results"]
    assert {k: r["state"] for k, r in results.items()} == {"first": "passed", "second": "unknown", "util-load": "failed"}


def test_the_rest_runs_in_a_new_game_after_one_stops(fake, tmp_path):
    tries = []

    def closes_once(game, kit):
        tries.append(len(fake.released))
        if len(tries) == 1:
            raise check.Trouble("the game closed")
        return "fine"
    results = on_board(fake, [a_check("first"), checks.Check("second", closes_once, None), a_check("third")], tmp_path, 1)["results"]
    assert {k: r["state"] for k, r in results.items()} == {"first": "passed", "second": "passed", "third": "passed", "util-load": "failed"}
    assert "during second" in results["util-load"]["note"]      # the crash still counts
    assert tries == [0, 0]                                      # the copy wasn't given back in between


def test_the_rest_runs_in_a_new_game_after_a_menu_stays_open(fake, tmp_path, monkeypatch):
    open_menus = iter([False, True])
    monkeypatch.setattr(session.Game, "unstick", lambda game: next(open_menus, True))
    results = on_board(fake, [a_check("first"), a_check("second")], tmp_path, 1)["results"]
    assert {k: r["state"] for k, r in results.items()} == {"first": "passed", "second": "passed"} and len(fake.released) == 1


def test_no_new_game_for_a_copy_that_was_taken(fake, tmp_path):
    def stopped(game, kit):
        fake.released.append("c1")      # as stop-all does
        raise check.Trouble("there is no claim")
    results = on_board(fake, [checks.Check("first", stopped, None), a_check("second")], tmp_path, 1)["results"]
    assert results["first"]["state"] == "unknown" and "second" not in results


def test_a_run_starts_two_new_games_at_most(fake, tmp_path):
    starts = []
    fake.start = lambda claim, visit: starts.append(1) or []

    def closes(game, kit):
        raise check.Trouble("the game closed")
    on_board(fake, [checks.Check(n, closes, None) for n in ("a", "b", "c", "d")], tmp_path, 1)
    assert len(starts) == 1 + check.RESTARTS


def test_it_gives_the_pc_back_when_someone_waits_for_it(fake, tmp_path):
    builds, waiting, said = iter(["old", "new"]), iter(["The installer"]), []
    fake.installed = lambda: {"version": next(builds)}
    fake.pc_wanted = lambda claim=None: next(waiting, None)
    chosen = [a_check("util-load"), a_check("one", group="a"), a_check("two", group="a"), a_check("three")]
    report = check.play(fake, chosen, [], tmp_path / "out", False, say=said.append, clock=lambda: 0)
    assert {k: (r["state"], r["build"]) for k, r in report["results"].items()} == {k: ("passed", b) for k, b in
                                                                               {"util-load": "old", "one": "old", "two": "old", "three": "new"}.items()}
    assert report["build"] == "new" and fake.released == ["c1", "c1"]
    assert "three" not in json.loads((tmp_path / "out" / "so-far.json").read_text())["results"]
    assert any("The installer waits" in line for line in said)


def test_a_check_that_was_cut_for_an_install_runs_again(fake, tmp_path):
    tries = []

    def cut_once(game, kit):
        tries.append(1)
        if len(tries) == 1:
            raise check.Cut("time was up")
        return "fine"
    chosen = [a_check("first"), checks.Check("long", cut_once, None), a_check("last")]
    report = check.play(fake, chosen, [], tmp_path / "out", False, say=lambda _: None, clock=lambda: 0)
    assert {k: r["state"] for k, r in report["results"].items()} == {"first": "passed", "long": "passed", "last": "passed"}
    assert len(tries) == 2 and len(fake.released) == 2


def test_what_ran_is_kept_if_the_pc_is_never_free_again(fake, tmp_path):
    claims = iter([("c1", {})])

    def claim(*_, **__):
        for c in claims:
            return c
        raise check.NotNow("the installer has the whole PC")
    fake.claim, fake.pc_wanted = claim, lambda claim=None: "The installer"
    report = check.play(fake, [a_check("one"), a_check("two")], [], tmp_path / "out", False, say=lambda _: None, clock=lambda: 0)
    assert list(report["results"]) == ["one"]


def test_checks_that_need_to_be_alone_give_way_too(fake, tmp_path):
    waiting = iter(["The installer"])
    fake.pc_wanted = lambda claim=None: next(waiting, None)
    report = on_board(fake, [a_check("alone", alone=True), a_check("after", last=True)], tmp_path, 1)
    assert list(report["results"]) == ["alone", "after"] and len(fake.released) == 2


def test_several_files_at_once(my_file):
    extra = check.Path(check.__file__).parent / "extra"
    for name in ("parts_and_reloads", "auto_reload", "burst", "switch_after_shot", "gear_range", "reload_key"):
        assert check.load_file(extra / f"{name}.py")


def test_tells_the_view_what_a_claim_is_doing(tmp_path):
    slots = FakeSlots(tmp_path)
    file = slots.folder / "steps" / "c1.json"
    check.tell(slots, "c1", "health-500", {"util-load": {"state": "passed"}}, 5, False, "abcd1234")
    assert json.loads(file.read_text()) == {"doing": "health-500", "counts": {"passed": 1, "partly": 0, "failed": 0, "unknown": 0}, "of": 5, "shared": False, "build": "abcd1234"}
    slots.folder = tmp_path / "logs.txt"
    slots.folder.write_text("not a folder")
    check.tell(slots, "c1", "", {}, 5, False, "abcd1234")      # a check goes on without it


def test_purpose_is_readable():
    ids = [c.id for c in check.CHECKS]
    named = lambda *names: [c for c in check.CHECKS if c.id in names]
    assert check.purpose(check.CHECKS, True) == f"Full check of the mod list ({len(ids)} game checks)"
    assert check.purpose(named("util-load", "plugins"), False) == "2 game checks: whether the game loads"
    assert check.purpose(named("util-load", "health-500"), False) == "2 game checks: health"


@pytest.mark.parametrize("states, asked", [([{}], 1), ([{"camera": "first_person"}], 1), ([{"camera": "idle"}, {"camera": "first_person"}], 2)])
def test_view_leaves_the_idle_camera(states, asked):
    game, forced = session.Game(None, "c", 0), []
    game.run = lambda *commands: forced.append(commands)
    game.state = lambda: states[len(forced) - 1]
    game.view("First")
    assert len(forced) == asked


def test_view_cannot_tell_while_the_idle_camera_stays_on():
    game = session.Game(None, "c", 0)
    game.run, game.state = lambda *commands: None, lambda: {"camera": "idle"}
    with pytest.raises(session.CantTell):
        game.view("First")


# ---------------------------------------------------------------- one game for several runs
class KeepsOpen(FakeSlots):
    """Leaves a game open for the next claim, as game.py does."""

    def __init__(self, tmp):
        super().__init__(tmp)
        self.parked, self.starts, self.stopped, self.build, self.changes = None, 0, 0, "abcd1234", {}

    def installed(self): return {"version": self.build, "files": {}}

    def claim(self, who, what, minutes, wait, reuse=None, **_):
        found, self.parked = self.parked if reuse and self.parked and self.parked["version"] == reuse() else None, None
        return "c1", {"reused": found} if found else {}

    def start(self, claim, visit):
        self.starts += 1
        self.__init_game__()
        return []

    def __init_game__(self):
        fresh = FakeSlots(self.tmp / f"game-{self.starts}")
        self.av, self.items, self.gun, self.gs = fresh.av, {}, None, fresh.gs
        for name in checks.OURS:
            (self.tmp / f"{name}.log").unlink(missing_ok=True)
            self.write(name, "ready")

    def loaded_save(self): self.write("Magazines", "tracking starts")
    def own_folder(self, slot): return self.tmp / "own"
    def stop(self, claim, out=None): self.stopped += 1

    def park(self, claim, version, info):
        self.parked = json.loads(json.dumps(info))
        return True

    @contextlib.contextmanager
    def state(self):
        yield {"claims": {"c1": {"slots": [1]}}, "games": {"1": {"since": 0}}}, []

    def collect(self, slots, out, began): pass


@pytest.fixture
def open_game(tmp_path, monkeypatch):
    monkeypatch.setattr(session.Game.reload, "__defaults__", (lambda _: None, False))
    monkeypatch.setattr(session.Game.back, "__defaults__", (lambda _: None,))
    monkeypatch.setattr(session.Game, "saves", lambda self: self.slots.profile / "saves")
    monkeypatch.setattr(check, "hand_over", lambda *_: False)
    return KeepsOpen(tmp_path)


def go(fake, run, reuse=True):
    chosen = [c for c in checks.CHECKS if c.id in check.EVERYWHERE] + [checks.Check("mine", run, None, again=True)]
    return check.play(fake, chosen, [], fake.tmp / "out", False, say=lambda _: None, clock=lambda: 0, reuse=reuse and check.reusable(chosen, False))["results"]


def add_five(game, kit):
    before = int(game.number("player.getitemcount 0001F278"))
    game.run("player.additem 0001F278 5")
    lines = game.log("Magazines").count("tracking starts")
    game.slots.write("Magazines", "said by a check")
    return f"{before} rounds, {lines} starts, {game.log('Magazines').count('said by a check')} lines"


def test_the_next_run_goes_on_in_the_same_game_as_if_it_were_new(open_game):
    first, second, third = (go(open_game, add_five) for _ in range(3))
    assert first["mine"]["note"] == second["mine"]["note"] == third["mine"]["note"] == "0 rounds, 1 starts, 1 lines"
    assert open_game.starts == 1 and open_game.stopped == 0
    assert "reused" not in first["mine"] and second["mine"]["reused"]
    assert second["plugins"]["state"] == "passed" and second["plugins"]["note"].startswith("When this game started")


def test_what_fails_in_a_used_game_runs_again_in_a_new_one(open_game):
    go(open_game, add_five)

    def only_in_a_new_game(game, kit):
        if game.cut:
            raise checks.Wrong("off")
        return "fine"
    found = go(open_game, only_in_a_new_game)["mine"]
    assert (found["state"], found["in_a_used_game"]["note"]) == ("passed", "off")
    assert open_game.starts == 2 and open_game.parked is None


def test_a_game_that_changed_or_another_build_means_a_new_game(open_game):
    go(open_game, add_five)
    open_game.parked["looks"]["health"] = 400
    assert "reused" not in go(open_game, add_five)["mine"]
    assert open_game.starts == 2
    open_game.build = "ffff0000"
    assert "reused" not in go(open_game, add_five)["mine"]
    assert open_game.starts == 3


def test_a_failure_leaves_no_game_open(open_game):
    def wrong(game, kit):
        raise checks.Wrong("off")
    assert go(open_game, wrong)["mine"]["state"] == "failed"
    assert open_game.parked is None and open_game.stopped == 1


def test_only_checks_that_say_so_share_a_game():
    safe, plain = checks.Check("a", None, None, again=True), checks.Check("b", None, None)
    assert check.reusable([safe], False) and not check.reusable([safe], True)
    assert not check.reusable([safe, plain], False) and check.reusable([safe, plain], False, anyway=True)
    for what in ("fresh", "last", "alone"):
        assert not check.reusable([checks.Check("c", None, None, again=True, **{what: True})], False, anyway=True)


def test_ak_check_skips_guns_that_are_not_in_the_list():
    sys.path.insert(0, str(Path(check.__file__).parent / "extra"))
    import ak_magazines

    def form(plugin, id):
        if plugin == "Aks of the wasteland.esp":
            raise session.CantTell("not in this game")

    here, gone = ak_magazines.installed(SimpleNamespace(form=form), ak_magazines.GUNS)
    assert gone == ["Type 56"] and len(here) == len(ak_magazines.GUNS) - 1

    def form_without_part(plugin, id):
        if id == "0009B6":
            raise session.CantTell("not in this game")

    here, gone = ak_magazines.installed(SimpleNamespace(form=form_without_part), ak_magazines.GUNS)
    assert gone == ["AKM (Combined Arms)"] and len(here) == len(ak_magazines.GUNS) - 1


def test_a_server_copy_takes_only_what_does_not_need_the_pc(tmp_path):
    mine = [checks.Check("a", None, None), checks.Check("b", None, None, pc=True),
            checks.Check("c", None, None, group="g"), checks.Check("d", None, None, group="g", pc=True)]
    assert set(check.Board(mine).groups) == {"a", "b", "g"}
    on_server = check.Board(mine, tmp_path, 2, server=True)
    assert set(on_server.groups) == {"a"}
    on_server.playing(True)
    assert not list(tmp_path.iterdir())


def test_a_whole_file_can_need_the_pc(my_file):
    my_file.write_text("PC_ONLY = True\nfrom checks import check\n@check('only-here')\ndef a(game, kit): return 'ok'\n")
    name = check.load_file(my_file)
    assert name == ["only-here"] and checks.CHECKS[-1].pc


def test_what_fails_on_the_server_is_decided_on_the_pc():
    mine = [checks.Check(i, None, None) for i in ("util-load", "a", "b", "c")]
    server = lambda state: {"state": state, "on": "server"}
    report = {"results": {"util-load": {"state": "passed"}, "a": server("failed"), "b": server("passed"), "c": server("unknown")}}
    ran = []

    def on_pc(chosen):
        ran.extend(c.id for c in chosen)
        return {"results": {"a": {"state": "passed"}, "c": {"state": "failed"}, "util-load": {"state": "passed"}}}
    assert check.again_on_pc(report, mine, on_pc) == ["a"]
    assert ran == ["util-load", "a", "c"]
    assert report["results"]["a"] == {"state": "passed", "on_server": server("failed")}
    assert report["results"]["c"]["state"] == "failed" and report["results"]["b"] == server("passed")
    # if the PC isn't free, the server's results stay
    report = {"results": {"a": server("failed")}}
    assert check.again_on_pc(report, mine, lambda chosen: None) == [] and report["results"]["a"] == server("failed")


def test_a_group_runs_again_on_the_pc_as_a_whole():
    mine = [checks.Check("a", None, None, group="g"), checks.Check("b", None, None, group="g")]
    report = {"results": {"a": {"state": "passed", "on": "server"}, "b": {"state": "failed", "on": "server"}}}
    ran = []

    def on_pc(chosen):
        ran.extend(c.id for c in chosen)
        return {"results": {"a": {"state": "passed"}, "b": {"state": "passed"}}}
    assert check.again_on_pc(report, mine, on_pc) == ["b"]
    assert ran == ["a", "b"] and report["results"]["a"]["on_server"]["state"] == "passed"


@pytest.mark.parametrize("args, calls", [(["--copies", "0", "--server", "3"], 1), (["--copies", "1", "--server", "3"], 0)])
def test_server_only_stays_on_the_server_with_nothing_but_the_start_checks(tmp_path, monkeypatch, args, calls):
    (tmp_path / "config.json").write_text(json.dumps({"server": {"slots": 3}, "manager": str(tmp_path / "MO.exe"), "logs": str(tmp_path)}))
    seen = []

    def share(launch, copies, chosen, out):
        seen.append(copies)
        raise check.NotNow("enough")

    def play(*a, **k):
        raise check.NotNow("on the PC")
    monkeypatch.setattr(check, "share", share)
    monkeypatch.setattr(check, "play", play)
    with pytest.raises(check.NotNow):
        check.main(["--slots", str(tmp_path), "--as", "t", "--out", str(tmp_path / "o"), "--only", "util-load,plugins", *args])
    assert seen == ([calls] if calls else [])


def test_a_round_is_never_checked_on_the_server_alone(tmp_path, capsys):
    (tmp_path / "config.json").write_text(json.dumps({"server": {"slots": 3}, "manager": str(tmp_path / "MO.exe"), "logs": str(tmp_path)}))
    (tmp_path / "round.json").write_text("{}")
    with pytest.raises(SystemExit):
        check.main(["--slots", str(tmp_path), "--as", "t", "--out", str(tmp_path / "o"), "--round", str(tmp_path / "round.json"), "--copies", "0", "--server", "3"])
    assert "--round needs --copies" in capsys.readouterr().err


def test_a_server_result_says_so_in_its_note():
    results = {"a": {"state": "passed", "note": "Health is 500."}}
    check.mark_server(results)
    assert results["a"] == {"state": "passed", "on": "server", "note": "Health is 500. (server copy, without PrismaUI)"}


def test_a_claim_that_is_removed_mid_run_still_leaves_results(fake, tmp_path):
    def stop(claim, out=None):
        raise check.Trouble("there is no claim c1")
    fake.stop, fake.released = stop, []
    fake.collect = lambda *a: None
    chosen = [checks.Check("a", lambda game, kit: (fake.released.append("c1"), (_ for _ in ()).throw(check.Trouble("the claim is gone")))[1], None, controls=False)]
    report = check.play(fake, chosen, [], tmp_path / "out", False, lambda text: None)
    assert report["results"]["a"]["state"] == "unknown"


def test_a_start_that_cannot_happen_yet_does_not_fail_the_list(fake, tmp_path):
    def start(claim, visit):
        raise check.NotNow("the server holds version 1 and the PC 2")
    fake.start, fake.stop = start, lambda claim, out=None: None
    said = []
    report = check.play(fake, [c for c in checks.CHECKS if c.id == "util-load"], [], tmp_path / "out", False, said.append)
    assert report["results"] == {} and any("not run" in line for line in said)


def test_a_menu_that_a_check_left_open_is_closed(monkeypatch):
    seen = iter([{"menus": ["PipboyMenu"], "paused": False}, {"menus": [], "paused": False}])
    game, sent = session.Game.__new__(session.Game), []
    game.state, game.run = lambda: next(seen), lambda *c: sent.extend(c)
    assert game.unstick() and sent == ['cgf "UI.CloseMenu" "PipboyMenu"', "!wait 2"]


def test_a_menu_that_does_not_close_is_said():
    game = session.Game.__new__(session.Game)
    game.state, game.run = lambda: {"menus": ["PipboyMenu"], "paused": True}, lambda *c: None
    assert not game.unstick()


def test_a_player_left_in_power_armor_gets_a_new_game(fake, tmp_path, monkeypatch):
    worn = iter([True])
    monkeypatch.setattr(session.Game, "unstick", lambda game: True)
    monkeypatch.setattr(session.Game, "in_a_suit", lambda game: next(worn, False))
    def lost(game, kit):
        raise checks.Wrong("the player didn't get out")
    chosen = [checks.Check("a", lost, None), checks.Check("b", lambda game, kit: "fine", None)]
    said = []
    report = check.play(fake, chosen, [], tmp_path / "out", False, said.append)
    assert "a left the player in power armor" in said and "a new game is started for the rest" in said
    assert report["results"]["b"]["state"] == "passed"


def test_a_fight_that_a_check_left_is_ended():
    game, sent = session.Game.__new__(session.Game), []
    game.actors = lambda: [{"id": "0001A4D7", "combat": True, "dead": False}, {"id": "FF000123", "combat": True, "dead": False},
                           {"id": "0002C1F0", "combat": False, "dead": False}]
    game.run = lambda *c: sent.extend(c)
    assert game.calm()
    assert sent == ["0001A4D7.disable", "FF000123.disable", "player.stopcombat", "!wait 6", "0001A4D7.enable", "!wait 1"]


def test_no_fight_means_nothing_is_touched():
    game = session.Game.__new__(session.Game)
    game.actors, game.run = lambda: [{"id": "0001A4D7", "combat": False, "dead": False}], None
    assert not game.calm()


def test_rig_chamber(monkeypatch):
    monkeypatch.setattr(checks, "CHECKS", [])
    from extra import rig

    class Rifle:
        loaded, carried, log_text = 30, 600, ""

        def state(self):
            return {"gun": {"loaded": self.loaded}}

        def shots(self):
            self.loaded -= 1
            self.carried -= 1

        def run(self, *commands):
            if "!press ReadyWeapon" in commands and self.loaded < 31:
                self.log_text += f"reloaded: 31, spares {self.loaded - 1} of ammo, 29 of ammo\n"
                self.loaded = 31

        def log(self, plugin):
            return self.log_text

        def number(self, command):
            return self.carried

        form = lambda self, *args: "ammo"
        settle = reload = lambda self: None

    monkeypatch.setattr(rig, "outfit", lambda game: None)
    monkeypatch.setattr(rig, "in_mode", lambda *args: None)
    monkeypatch.setattr(rig, "fight", lambda game, held: contextlib.nullcontext())
    monkeypatch.setattr(rig, "film", lambda *args: contextlib.nullcontext())
    run = rig.chamber.__wrapped__
    run(Rifle(), None)
    with rig.spend_chamber(None, None), pytest.raises(checks.Wrong, match="31 loaded"):
        run(Rifle(), None)
