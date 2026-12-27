import json
from pathlib import Path

import pytest

import ask
from game import NotNow, Slots, Trouble


class Game:
    """A copy that answers in the middle of a sleep, as the real one does between two looks."""

    def __init__(self, slots, slot, own=False, alive=True, crashes=False):
        self.slots, self.slot, self.alive, self.crashes, self.asked = slots, slot, alive, crashes, []
        self.box = ask.box(slots, slot)
        for folder in ("inbox", "running", "outbox", "pictures"):
            (self.box / folder).mkdir(parents=True)
        (self.box / "ready.json").write_text("{}")
        self.note({"own": True} if own else {})

    def note(self, game):
        file = self.slots.folder / "state.json"
        state = json.loads(file.read_text()) if file.exists() else {"games": {}}
        state["games"][self.slot] = game
        file.write_text(json.dumps(state))

    def close(self):
        file = self.slots.folder / "state.json"
        state = json.loads(file.read_text())
        del state["games"][self.slot]
        file.write_text(json.dumps(state))

    def work(self):
        for f in self.box.glob("inbox/*.txt") if self.alive else ():
            lines = f.read_text().splitlines()
            f.rename(self.box / "running" / f.name)
            if self.crashes:
                self.close()
                return
            self.asked += lines
            results = []
            for line in lines:
                out = "0A000001"
                if line.startswith("!render"):
                    picture = self.box / "pictures" / (line.split("as=")[1] + ".png")
                    picture.write_bytes(b"png")
                    out = json.dumps({"picture": str(picture)})
                results.append({"command": line, "error": "", "output": out})
            (self.box / "outbox" / f"{f.stem}.json").write_text(json.dumps({"id": f.stem, "error": "", "results": results}))


@pytest.fixture
def pc(tmp_path):
    now, games = [0.0], []

    def sleep(seconds):
        now[0] += seconds
        for g in games:
            g.work()
    slots = Slots(tmp_path / "slots", {"logs": str(tmp_path / "logs")}, pc=object(), clock=lambda: now[0], sleep=sleep)
    slots.folder.mkdir()
    slots.add = lambda *a, **k: games.append(Game(slots, *a, **k)) or games[-1]
    slots.now = now
    return slots


def test_a_picture_gets_the_name_asked_for_and_none_stays_behind(pc, tmp_path):
    game = pc.add("2")
    slot, (number, picture) = ask.ask(pc, ["!id a.esp 1", "!render a.esp 1 | as=m4 | bare"], tmp_path / "out")
    assert slot == "2" and number["output"] == "0A000001"
    assert Path(picture["output"]["picture"]) == (tmp_path / "out" / "m4.png").resolve() and (tmp_path / "out" / "m4.png").read_bytes() == b"png"
    assert picture["command"] == "!render a.esp 1 | as=m4 | bare" and not list(game.box.glob("pictures/*"))
    assert game.asked[1].startswith("!render a.esp 1 | bare | as=ask-")


def test_a_copy_that_does_not_take_it_is_passed_over(pc):
    stuck, _ = pc.add("1", alive=False), pc.add("3")
    assert ask.ask(pc, ["!id a.esp 1"])[0] == "3"
    assert not list(stuck.box.glob("inbox/*"))


def test_copies_with_another_mod_list_are_left_out(pc):
    pc.add("1", own=True)
    with pytest.raises(NotNow):
        ask.ask(pc, ["!id a.esp 1"])


def test_it_waits_for_a_copy(pc):
    with pytest.raises(NotNow):
        ask.ask(pc, ["!id a.esp 1"], wait=2)
    assert pc.now[0] >= 120


def test_a_crash_is_not_tried_on_the_next_copy(pc):
    pc.add("1", crashes=True)
    other = pc.add("2")
    with pytest.raises(Trouble, match="crashed"):
        ask.ask(pc, ["!render a.esp 1"])
    assert not other.asked


@pytest.mark.parametrize("questions", [["player.kill"], ["!press Forward"], ["!render a.esp 1 | as=../x"], ["!render a.esp 1 | as=m", "!render b.esp 1 | as=m"], ["!id a\nquit"]])
def test_what_it_refuses(pc, questions):
    game = pc.add("1")
    with pytest.raises(Trouble):
        ask.ask(pc, questions)
    assert not game.asked
