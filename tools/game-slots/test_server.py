"""The server slots, with the agent working on temporary folders instead of a server."""
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import game
import server
from server import ServerNotNow, ServerSlots, ServerTrouble, SyncStopped, difference, if_free, layout
from server_agent import Agent, patch_case


def put(path, text="x", mtime=1_700_000_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.utime(path, (mtime, mtime))
    return path


class FakeProcesses:
    def __init__(self):
        self.games, self.ended = {}, []     # prefix -> list of process dicts

    def of(self, prefix):
        return self.games.get(prefix, [])

    def end(self, prefix, sleep=None):
        self.ended.append(prefix)
        self.games.pop(prefix, None)
        return True


class Local:
    """server.Remote without SSH."""

    def __init__(self, agent):
        self.agent, self.started, self.uploaded, self.down = agent, [], [], False
        self.trace = "suite\tfinished\t12:00\n"

    def call(self, what, **args):
        if self.down:
            raise ServerNotNow("the server can't be reached")
        args = json.loads(json.dumps(args))
        if what == "start":             # the game is the fake's own: it has played its plan by the next look
            n = args["slot"]
            self.started.append(args)
            self.agent.copy_folder(n).mkdir(parents=True, exist_ok=True)
            (self.agent.copy_folder(n) / "trace.tsv").write_text(self.trace)
            (self.agent.slot(n) / "job.json").write_text(json.dumps({"token": "t"}))
            (self.agent.slot(n) / "keeper.json").write_text(json.dumps({"token": "t", "why": ""}))
            return {}
        if what == "info":
            return {"build": self.agent.read(self.agent.root / "build.json"), "written": self.agent.read(self.agent.root / "written.json", []),
                    "running": self.agent.running(), "free_mb": 20000, "graphics": "1,2,3", "disk_free_mb": 100000}
        if what == "poll":
            found = {}
            for n in args["slots"]:
                found[str(n)] = {"states": ["finished"], "quiet": 1, "over": True, "why": "", "rss_mb": 1, "pid": 0}
            return {"slots": found, "free_mb": 20000, "graphics": "1,2,3"}
        return getattr(self.agent, what)(args)

    def upload(self, tree, files, check=lambda: None):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w|") as tar:
            for target, source, _, mtime in files:
                check()
                info = tarfile.TarInfo(target)
                info.size, info.mtime = os.path.getsize(source), mtime
                with open(source, "rb") as f:
                    tar.addfile(info, f)
        data.seek(0)
        self.uploaded.append((tree, sorted(f[0] for f in files)))
        self.agent.receive(tree, data)

    def collect(self, slot, to):
        (Path(to) / "trace.tsv").write_text(self.trace)


class Pc:
    """What ServerSlots needs of the PC's Slots."""

    def __init__(self, tmp):
        self.folder = tmp / "state"
        self.folder.mkdir()
        self.c = {"manager": str(tmp / "mo2" / "ModOrganizer.exe"), "profile": "AI Tests", "ui_mods": ["Panels"], "quiet": [],
                  "quiet_minutes": 7, "ready_minutes": 6, "server": {"slots": 3}}
        self.version = "v1"
        self.log = []

    def note(self, event, name, claim, **more):
        self.log.append((event, claim["who"], claim["pc"], more.get("server")))

    def installed(self, changes=None):
        return {"version": self.version, "files": {}}


@pytest.fixture
def mods(tmp_path, monkeypatch):
    base = tmp_path / "mo2"
    profile = base / "profiles" / "AI Tests"
    put(profile / "modlist.txt", "+Panels\n+Suit (personal)\n+Top\n+Low\n-Off\n")
    put(profile / "plugins.txt", "*Low.esp\n*Top.esp\n")
    put(profile / "fallout4prefs.ini", "[Display]\niSize W=1280\n")
    put(base / "mods" / "Low" / "Low.esp", "low")
    put(base / "mods" / "Low" / "Textures" / "gun.dds", "under")
    put(base / "mods" / "Low" / "meta.ini")
    put(base / "mods" / "Top" / "textures" / "gun.dds", "over!!")
    put(base / "mods" / "Top" / "Top.esp", "top")
    put(base / "mods" / "Top" / "F4SE" / "Plugins" / "top.ini", "a=1")
    put(base / "mods" / "Top" / "Root" / "loader.exe", "exe")
    put(base / "mods" / "Panels" / "panel.swf")
    put(base / "mods" / "Suit (personal)" / "suit.nif")
    put(base / "mods" / "Off" / "off.esp")
    put(base / "overwrite" / "F4SE" / "a.log")
    monkeypatch.setattr(ServerSlots, "library", lambda self: tmp_path / "none.dll")
    return base


@pytest.fixture
def servers(tmp_path, mods):
    root = tmp_path / "server"
    put(root / "base" / "Fallout4.exe", "game")
    put(root / "game" / "Fallout4.exe", "game")
    put(root / "prefix" / "drive_c" / "a.txt")
    pc = Pc(tmp_path)
    found = ServerSlots(pc, remote=Local(Agent(root, FakeProcesses())))
    found.sleep = lambda seconds: None
    return found


def test_layout_is_what_mod_organizer_shows(mods):
    found, plugins = layout(mods, mods / "profiles" / "AI Tests", {}, ["Panels"])
    assert set(found) == {"data/low.esp", "data/textures/gun.dds", "data/top.esp", "data/f4se/plugins/top.ini", "loader.exe"}
    assert Path(found["data/textures/gun.dds"][1]).read_text() == "over!!"       # the higher mod wins, whatever the case
    assert "Top.esp" in plugins


def test_personal_and_left_out_mods_never_go(mods, tmp_path):
    profile = mods / "profiles" / "AI Tests"
    put(tmp_path / "Suit (Personal)" / "suit.nif")
    with pytest.raises(ServerTrouble):
        layout(mods, profile, {"add": [str(tmp_path / "Suit (Personal)")]}, [])
    assert not any("suit" in low or "panel" in low for low in layout(mods, profile, {}, ["Panels"])[0])


def test_difference_and_case():
    wanted = {"a": ("A", "s", 1, 5), "b": ("b", "s", 2, 5), "c": ("c", "s", 3, 5)}
    send, remove = difference(wanted, {"a": ["A", 1, 5], "b": ["b", 9, 5], "d": ["D", 1, 1]})
    assert [w[0] for w in send] == ["b", "c"] and remove == ["D"]
    spelled = {"data": "Data", "data/textures": "Textures"}
    assert patch_case(spelled, "data/textures/New/a.dds") == "Data/Textures/New/a.dds"


def test_sync_sends_only_what_changed_and_removes_what_is_gone(servers, mods):
    servers.sync(say=lambda text: None)
    base = servers.remote.agent.root / "base"
    assert (base / "Data" / "Top.esp").read_text() == "top" and (base / "loader.exe").is_file()
    assert not list(base.rglob("suit.nif")) and not list(base.rglob("panel.swf"))
    servers.remote.uploaded.clear()
    put(mods / "mods" / "Top" / "Top.esp", "newer", mtime=1_700_000_100)
    (mods / "mods" / "Low" / "Low.esp").unlink()
    servers.sync(say=lambda text: None)
    assert servers.remote.uploaded == [("base", ["Data/Top.esp"])]
    assert not (base / "Data" / "Low.esp").exists() and (base / "Fallout4.exe").is_file()


def test_a_removed_mod_file_gives_the_games_own_back(servers, mods):
    put(mods / "mods" / "Top" / "Root" / "Fallout4.exe", "patched", mtime=1_700_000_200)
    servers.sync(say=lambda text: None)
    base = servers.remote.agent.root / "base"
    assert (base / "Fallout4.exe").read_text() == "patched"
    (mods / "mods" / "Top" / "Root" / "Fallout4.exe").unlink()
    servers.sync(say=lambda text: None)
    assert (base / "Fallout4.exe").read_text() == "game"


def test_a_stopped_sync_leaves_no_build_and_the_next_one_cleans_up(servers, mods):
    servers.sync(say=lambda text: None)
    put(mods / "mods" / "Top" / "new.esp", "n")
    upload = servers.remote.upload

    def stopped(tree, files, check):
        (servers.folder / "server-sync.stop").touch()
        upload(tree, files, check)

    servers.remote.upload = stopped
    with pytest.raises(SyncStopped):
        servers.sync(say=lambda text: None)
    with pytest.raises(ServerNotNow):
        servers.claim("a", "b")
    servers.remote.upload = upload
    put(servers.remote.agent.root / "base" / "Data" / "half.ba2.slots-part")     # what a cut upload leaves
    (mods / "mods" / "Top" / "new.esp").unlink()
    servers.sync(say=lambda text: None)
    assert not (servers.remote.agent.root / "base" / "Data" / "new.esp").exists()
    assert not list((servers.remote.agent.root / "base").rglob("*.slots-part"))


def test_one_sync_at_a_time_and_claims_wait_for_it(servers):
    servers.sync(say=lambda text: None)
    with if_free(servers.folder / "server-sync-lock") as free:
        assert free
        with pytest.raises(ServerNotNow):
            servers.sync(say=lambda text: None)
        with pytest.raises(ServerNotNow):
            servers.claim("a", "b")


def test_claims_share_three_slots_and_leave_the_pcs_state_alone(servers):
    servers.sync(say=lambda text: None)
    first, claim = servers.claim("one", "x", slots=2)
    assert claim["slots"] == [1, 2] and first.startswith("s")
    with pytest.raises(ServerNotNow):
        servers.claim("two", "y", slots=2)
    assert servers.release(first) and servers.claim("two", "y", slots=2)
    assert not (servers.folder / "state.json").exists()


def test_a_claim_is_refused_while_the_server_is_behind_or_away(servers):
    servers.sync(say=lambda text: None)
    servers.pc.version = "v2"
    with pytest.raises(ServerNotNow, match="server-sync"):
        servers.claim("a", "b")
    servers.remote.down = True
    with pytest.raises(ServerNotNow):
        servers.claim("a", "b")


def test_run_with_a_list_of_its_own(servers, mods, tmp_path):
    servers.sync(say=lambda text: None)
    put(tmp_path / "build" / "Top.esp", "mine", mtime=1_700_000_300)
    name, _ = servers.claim("a", "b", changes={"add": [str(tmp_path / "build")], "ini": {"fallout4prefs.ini": {"Display": {"iSize W": 640}}}})
    plan = put(tmp_path / "plan.txt", "run x\n")
    problems, version = servers.run(name, plan, tmp_path / "out")
    assert not problems and version != "v1"
    assert (tmp_path / "out" / "copy-1" / "trace.tsv").is_file() and (tmp_path / "out" / "installed.json").is_file()
    root = servers.remote.agent.root
    assert (root / "slots" / "slot-1" / "game" / "Data" / "Top.esp").read_text() == "mine"
    assert (root / "base" / "Data" / "Top.esp").read_text() == "top"          # the shared copy is untouched
    assert "iSize W=640" in servers.remote.started[0]["ini"]["Fallout4Prefs.ini"]


def test_an_expired_claim_frees_its_slots(servers):
    servers.sync(say=lambda text: None)
    now = [1000.0]
    servers.clock = lambda: now[0]
    servers.claim("a", "b", slots=3, minutes=1)
    now[0] += 61
    assert servers.claim("c", "d", slots=3)[1]["slots"] == [1, 2, 3]


def test_the_agent_stays_inside_its_folder(tmp_path):
    with pytest.raises(ValueError):
        Agent(tmp_path, FakeProcesses()).remove(tmp_path / "base", ["../../outside"])


def test_the_keeper_ends_a_copy_that_nobody_asks_about(tmp_path):
    processes, now = FakeProcesses(), [0.0]
    agent = Agent(tmp_path, processes, clock=lambda: now[0])
    agent.copy_folder(1).mkdir(parents=True)
    put(agent.copy_folder(1) / "plan.txt")
    put(agent.slot(1) / "job.json", json.dumps({"slot": 1, "token": "t", "minutes": 30, "env": {}, "draw_every": 1}))
    put(agent.slot(1) / "beat", mtime=0)
    agent.launch = lambda job: processes.games.update({str(agent.prefix(1)): [{"pid": 1, "game": True, "rss_mb": 1}]})
    agent.sleep = lambda seconds: now.__setitem__(0, now[0] + 100)
    import server_agent
    server_agent.free_mb, old = (lambda: 20000), server_agent.free_mb
    try:
        agent.keep(1)
    finally:
        server_agent.free_mb = old
    assert processes.ended and "stopped asking" in agent.read(agent.slot(1) / "keeper.json")["why"]
    assert not (agent.copy_folder(1) / "plan.txt").exists()


def test_the_agent_says_when_a_save_was_written(tmp_path):
    agent = Agent(tmp_path, FakeProcesses(), clock=lambda: 1_700_000_100)
    assert agent.saved({"slot": 1, "name": "GameCheck1"}) == {}
    put(agent.prefix(1) / "drive_c/users/steamuser/Documents/My Games/Fallout4/Saves/GameCheck1.fos")
    assert agent.saved({"slot": 1, "name": "GameCheck1"}) == {"mtime": 1_700_000_000, "age": 100}


def test_checks_run_in_a_server_copy(servers, monkeypatch):
    """game-checks' adapter and Game on the real server slots and agent, with the SSH and the game played by fakes."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "game-checks"))
    import contextlib
    import on_server
    import session

    pc = servers.pc
    pc.usual, pc.clock, pc.state = None, servers.clock, lambda: contextlib.nullcontext(({"claims": {}}, []))
    servers.sync(say=lambda text: None)
    copy = on_server.ServerCopy(pc, servers=servers, sleep=lambda s: None)
    assert copy.changes == {"without": ["Panels", "Suit (personal)"]}
    name, _ = copy.claim("Thread", "checks")
    assert copy.installed() == {"version": "v1"} and copy.c["logs"] == str(copy.mirror)
    plain = servers.remote.call
    ready = {"states": ["ready"], "quiet": 1, "over": False, "why": "", "rss_mb": 1, "pid": 0}
    servers.remote.call = lambda what, **args: {"slots": {str(n): ready for n in args["slots"]}, "free_mb": 1, "graphics": "1,2,3"} \
        if what == "poll" else plain(what, **args)
    assert copy.start(name, "DebugRange") == []
    agent = servers.remote.agent
    folder = agent.prefix(copy.slot(name)) / "drive_c/users/steamuser/Documents/My Games/Fallout4"
    game = session.Game(copy, name, 0)
    assert game.saved("GameCheck1") is None
    put(folder / "Saves" / "GameCheck1.fos")
    assert game.saved("GameCheck1")[0] == 1_700_000_000
    servers.remote.collect = lambda slot, to: server.unpack(tar_of(agent, slot), to)
    put(folder / "F4SE" / "SelectFire.log", "weapon 1 is now in semi\n")
    assert "now in semi" in game.log("SelectFire") and game.crashes() == []
    put(folder / "F4SE" / "DamageThreshold-hits.tsv", "armor\t1\n")
    assert game.log_file("DamageThreshold-hits.tsv").read_text() == "armor\t1\n"
    put(folder / "F4SE" / "crash-2026-12-30.log")
    assert game.crashes() == ["crash-2026-12-30.log"]
    assert copy.release(name)


def tar_of(agent, slot):
    data = io.BytesIO()
    agent.collect({"slot": slot}, data)
    return data.getvalue()


@pytest.mark.parametrize("claim, sure, busy", [({"waiting": False}, False, True), ({"waiting": False, "playing": True}, False, False),
                                              ({"waiting": False}, True, False), ({"waiting": True}, True, True)])
def test_server_copies_only_wait_for_those_who_change_the_mods(servers, monkeypatch, claim, sure, busy):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "game-checks"))
    import contextlib
    import on_server

    pc = servers.pc
    pc.usual, pc.clock = None, servers.clock
    pc.state = lambda: contextlib.nullcontext(({"claims": {"c": {"pc": True, "who": "Modlist Manager", **claim}}}, []))
    copy = on_server.ServerCopy(pc, servers=servers, not_installing=sure)
    assert copy.installing() == ("Modlist Manager" if busy else None)


def test_an_older_agent_is_replaced_and_a_refused_look_is_not_a_stopped_game(servers, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "game-checks"))
    import on_server
    import session

    servers.pc.usual, servers.pc.clock = None, servers.clock
    copy = on_server.ServerCopy(servers.pc, servers=servers)
    put_there = []
    monkeypatch.setattr(server, "install_agent", put_there.append)
    plain = servers.remote.call

    def old(what, **args):
        if what == "saved":
            raise ServerTrouble("server: ValueError: no such command: saved")
        return plain(what, **args)
    servers.remote.call = old
    copy.bring_agent_up_to_date()
    assert put_there == [servers]
    monkeypatch.setattr(copy, "slot", lambda name, c=1: 1)
    with pytest.raises(session.CantTell):
        copy.save_written("s1", 1, "GameCheck1")
    servers.remote.call = plain
    copy.bring_agent_up_to_date()
    assert put_there == [servers]      # a current one stays


def test_a_small_server_claim_goes_ahead_of_one_that_cannot_start(servers):
    servers.sync(say=lambda text: None)
    servers.claim("A", "x", slots=1, minutes=45)
    with servers.state() as s:
        s["claims"]["big"] = {"who": "Big", "what": "x", "slots": [], "waiting": True, "wants": 3,
                              "since": servers.clock() - 1, "until": servers.clock() + 100000, "changes": {}}
    name, entry = servers.claim("Small", "x", minutes=20)
    assert entry["slots"] == [2] and entry["passed"] == ["big"]
    servers.renew(name, 45)
    with servers.state() as s:
        assert s["claims"][name]["until"] == entry["until"]


def test_server_claims_go_into_the_claim_log(servers):
    servers.sync(say=lambda text: None)
    name, _ = servers.claim("A", "x")
    servers.release(name)
    assert servers.pc.log == [("got", "A", False, True), ("released", "A", False, True)]


def test_a_plugin_that_needs_a_personal_one_keeps_the_sync_from_running(servers, mods):
    put(mods / "mods" / "Suit (personal)" / "suit.esp")
    name = b"suit.esp\0"
    data = b"MAST" + len(name).to_bytes(2, "little") + name
    (mods / "mods" / "Top" / "Top.esp").write_bytes(b"TES4" + len(data).to_bytes(4, "little") + bytes(16) + data)
    with pytest.raises(server.ServerTrouble, match="needs suit.esp"):
        servers.sync(say=lambda text: None)
    assert "needs suit.esp" in servers.status()["sync_failed"]


def grabber(code):
    """A Remote whose server_grab.py is a local script."""
    remote = server.Remote(["ssh"], "folder", 50)
    remote.watcher = lambda slot, fps, quality, seconds: subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE,
                                                                         stdout=subprocess.PIPE)
    return remote


def test_a_picture_is_not_one_of_the_grabbers_first_frames():
    code = ("import struct,sys,time\n"
            "for n in range(40):\n"
            "    f=b'frame%d'%n; sys.stdout.buffer.write(struct.pack('<I',len(f))+f); sys.stdout.flush(); time.sleep(0.02)\n"
            "sys.stdin.read()")
    assert int(grabber(code).picture(1, 0.2)[5:]) >= server.PICTURE_FRAMES - 1


def test_no_frames_is_an_error_not_an_empty_picture():
    with pytest.raises(ServerTrouble):
        grabber("pass").picture(1, 0.1)


@pytest.fixture
def shooting(servers, tmp_path, monkeypatch):
    servers.sync(say=lambda *_: None)
    name, _ = servers.claim("Gun thread", "sights on the M4")
    servers.remote.picture = lambda slot, settle: b"jpeg"
    review = tmp_path / "screenshots.py"
    review.write_text("import sys, pathlib; pathlib.Path(__file__).with_suffix('.args').write_text(repr(sys.argv[1:])); print('Added 1')")
    servers.pc.c["review"] = str(review)
    return name, review.with_suffix(".args")


def shoot(servers, *words):
    game.on_server(servers, game.parser().parse_args(["picture", *words]))


def test_a_picture_goes_to_the_review_marked_as_the_servers(servers, shooting, tmp_path):
    name, seen = shooting
    out = tmp_path / "pics" / "side.jpg"
    shoot(servers, name, "--out", str(out), "--note", "the front sight")
    assert out.read_bytes() == b"jpeg"
    assert seen.read_text() == repr(["--as", "Gun thread", "--for", "From the server (slot 1): the front sight", str(out)])
    with pytest.raises(game.Trouble):
        shoot(servers, name, "--out", str(out))      # never over an earlier one


def test_a_picture_can_stay_out_of_the_review(servers, shooting, tmp_path):
    name, seen = shooting
    shoot(servers, name, "--out", str(tmp_path / "a.jpg"), "--no-review")
    assert not seen.exists()


def test_a_missing_review_is_said_before_the_picture(servers, shooting, tmp_path):
    name, _ = shooting
    servers.pc.c["review"] = str(tmp_path / "none.py")
    with pytest.raises(game.Trouble):
        shoot(servers, name, "--out", str(tmp_path / "a.jpg"))
    assert not (tmp_path / "a.jpg").exists()
    with pytest.raises(ServerTrouble):
        shoot(servers, name, "--out", str(tmp_path / "a.jpg"), "--copy", "2", "--no-review")
