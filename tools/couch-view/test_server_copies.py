"""python -m pytest. Runs without Windows, the server or the game."""
import io
import json
import struct
import sys
from pathlib import Path

import couch_view as cv
import server_copies as sc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "game-slots"))
import server_grab as grab       # noqa: E402

NOW = 1_000_000


def world(tmp_path, claims, config=True):
    (tmp_path / "config.json").write_text(json.dumps({"server": {"ssh": ["ssh", "somewhere"], "folder": "/games"}} if config else {}))
    (tmp_path / "server-state.json").write_text(json.dumps({"claims": claims}))


def claim(slots, waiting=False, until=NOW + 60):
    return {"who": "Thread", "what": "a test", "slots": slots, "waiting": waiting, "until": until}


class Ssh:
    def __init__(self, output=b""):
        self.stdin, self.stdout, self.calls, self.killed = io.BytesIO(), io.BytesIO(output), [], False

    def __call__(self, command, **options):
        self.calls.append(command)
        return self

    def wait(self, seconds=None):
        return 0

    def kill(self):
        self.killed = True


def test_claimed_slots_are_copies_with_numbers_below_zero(tmp_path):
    world(tmp_path, {"s1": claim([1, 3]), "s2": claim([], waiting=True), "s3": claim([2], until=NOW - 1)})
    servers = sc.Servers(tmp_path, clock=lambda: NOW)
    assert [(c["pid"], c["slot"], c["who"]) for c in servers.copies()] == [(-1, -1, "Thread"), (-3, -3, "Thread")]


def test_a_server_copy_says_what_it_is_doing(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "game-slots"))
    world(tmp_path, {"s1": claim([1]) | {"since": NOW - 30, "changes": {"without": ["PrismaUI F4"]}}, "s2": claim([2])})
    (tmp_path / "steps").mkdir()
    (tmp_path / "steps" / "s1.json").write_text(json.dumps({"doing": "reload", "counts": {"passed": 3}, "of": 51, "shared": True, "build": "abcd"}))
    first, second = sc.Servers(tmp_path, clock=lambda: NOW).copies()
    assert first["step"] == "checking reload, 3 passed so far, 51 in all shared between the copies"
    assert (first["began"], first["until"], first["mods"]) == (NOW - 30, NOW + 60, "its own list: without PrismaUI F4")
    assert second["step"] == "In use" and second["mods"] is None


def test_no_server_no_copies(tmp_path):
    world(tmp_path, {"s1": claim([1])}, config=False)
    assert sc.Servers(tmp_path).copies() == [] and sc.Servers(None).copies() == []


def test_a_strange_file_gives_no_copies(tmp_path):
    world(tmp_path, {"s1": {"slots": [1], "until": NOW + 60}})
    assert sc.Servers(tmp_path, clock=lambda: NOW).copies() == []


def test_pictures_over_ssh_only_for_a_claimed_slot(tmp_path):
    world(tmp_path, {"s1": claim([2])})
    ssh = Ssh(struct.pack("<I", 3) + b"one")
    servers = sc.Servers(tmp_path, popen=ssh, clock=lambda: NOW)
    assert servers.source(-1) is None and not ssh.calls
    pictures, stop = servers.source(-2)
    assert list(pictures) == [b"one"] and ssh.calls[0][-1] == "exec python3 '/games/server_grab.py' '/games' 2 10 70"
    stop()
    assert ssh.stdin.closed and not ssh.killed


def test_a_slot_without_pictures_is_left_alone_for_a_while(tmp_path):
    world(tmp_path, {"s1": claim([1], until=NOW + 600)})
    now, ssh = [NOW], Ssh()
    servers = sc.Servers(tmp_path, popen=ssh, clock=lambda: now[0])
    assert list(servers.source(-1)[0]) == []
    assert servers.source(-1) is None and len(ssh.calls) == 1
    now[0] += sc.RETRY
    assert servers.source(-1) is not None


def test_the_pcs_copies_still_come_from_the_pc(tmp_path):
    asked = []
    source = sc.Servers(None).or_else(lambda pid, limit: asked.append((pid, limit)))
    source(7, 960)
    assert asked == [(7, 960)] and source(-1, 960) is None and len(asked) == 1


def test_a_silent_server_copy_holds_no_request_for_long():
    pictures = cv.Pictures(lambda pid, limit: (iter(lambda: __import__("time").sleep(5), None), lambda: None), wait=3)
    began = __import__("time").monotonic()
    assert pictures.get(-1, 960) is None and __import__("time").monotonic() - began < 1
    assert list(pictures.streams) == [(-1, 0)]


def test_a_window_belongs_to_the_slot_whose_prefix_its_process_names():
    environ = {10: b"A=1\0WINEPREFIX=/games/slots/slot-2/prefix/pfx/\0", 11: b"WINEPREFIX=/games/slots/slot-1/prefix\0", 12: b""}
    windows = [(1, 10, 300, 200), (2, 10, 1280, 720), (3, 11, 1280, 720), (4, 12, 1280, 720), (5, None, 9999, 9999)]
    assert grab.pick(windows, "/games/", 2, environ.get) == (2, 10, 1280, 720)
    assert grab.pick(windows, "/games", 3, environ.get) is None


def test_pictures_are_framed_until_the_window_goes():
    out, left = io.BytesIO(), [b"one", b"three"]
    grab.follow(lambda: left.pop(0) if left else None, out, 10, clock=lambda: 0, sleep=lambda s: None)
    assert list(sc.frames(io.BytesIO(out.getvalue()))) == [b"one", b"three"]


def test_a_reader_that_goes_ends_it():
    class Broken:
        def write(self, data):
            raise BrokenPipeError

    grab.follow(lambda: b"x", Broken(), 10)
