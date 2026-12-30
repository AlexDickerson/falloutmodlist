"""The debugger of the server copies: what of it needs no server and no game."""
import io
import json
import struct

import pytest

import game
import server
import server_debug
from server_debug import INT3, Module, Refused, backtrace, parse_spec, unwind

BASE = 0x10000


def test_specs():
    assert parse_spec("0x1234") == ("offset", 0x1234, 64)
    assert parse_spec("0x1234+8:0x10") == ("offset", 0x123C, 16)
    assert parse_spec("@0x7f0000001000:8") == ("address", 0x7F0000001000, 8)
    assert parse_spec("RCX+0x10:4") == ("rcx", 0x10, 4)
    assert parse_spec("rsp-8") == ("rsp", -8, 64)
    for bad in ("", "rcx;x", "eax", "0x10:0", "0x10:5000", "[rcx]"):
        with pytest.raises(Refused):
            parse_spec(bad)
    with pytest.raises(Refused):
        parse_spec("rcx", registers=False)      # `read` has no registers


class Memory:
    def __init__(self):
        self.data = bytearray(0x4000)

    def put(self, at, data):
        self.data[at: at + len(data)] = data

    def read(self, address, size):
        at = address - BASE
        return bytes(self.data[at: at + size]) if 0 <= at < len(self.data) else b""


def module():
    """A tiny Windows program: a function at 0x1000 that pushes rbx and takes 0x20 bytes, and its second part at
    0x1100, chained to it."""
    m = Memory()
    m.put(0, b"MZ")
    m.put(0x3C, struct.pack("<I", 0x80))
    m.put(0x80, b"PE\0\0")
    m.put(0x80 + 24, struct.pack("<H", 0x20B))
    m.put(0x80 + 24 + 56, struct.pack("<I", 0x3000))
    m.put(0x80 + 24 + 112 + 24, struct.pack("<II", 0x2000, 24))
    m.put(0x2000, struct.pack("<IIIIII", 0x1000, 0x1100, 0x2100, 0x1100, 0x1200, 0x2200))
    # version 1, prolog of 5 bytes, 2 codes: at 5 take 0x20 bytes, at 1 push rbx
    m.put(0x2100, bytes([1, 5, 2, 0, 5, 0x32, 1, 0x30]))
    m.put(0x2200, bytes([1 | 4 << 3, 0, 0, 0]) + struct.pack("<III", 0x1000, 0x1100, 0x2100))
    return m, Module("Fallout4.exe", BASE, m.read)


STACK = BASE + 0x3000


@pytest.mark.parametrize("rip, sp", [(0x1050, 0x30), (0x1150, 0x30), (0x1001, 8), (0x1000, 0), (0x1800, 0)])
def test_unwind(rip, sp):
    """In the body, in the chained part, halfway through the prolog, at the first byte, and in a leaf."""
    m, program = module()
    stack = {0x30: [0, 0, 0, 0, 0xB0B, BASE + 0x1800], 8: [0xB0B, BASE + 0x1800], 0: [BASE + 0x1800]}[sp]
    m.put(0x3000, struct.pack(f"<{len(stack)}Q", *stack))
    found = unwind(program, {"rip": BASE + rip, "rsp": STACK, "rbx": 1}, m.read)
    assert (found["rip"], found["rsp"]) == (BASE + 0x1800, STACK + len(stack) * 8)
    assert found["rbx"] == (0xB0B if sp else 1)


def test_backtrace_names_offsets_and_ends_outside_a_module():
    m, program = module()
    m.put(0x3000, struct.pack("<7Q", 0, 0, 0, 0, 0, BASE + 0x1800, 0x999))
    frames = backtrace({"rip": BASE + 0x1050, "rsp": STACK, "rbx": 0},
                       lambda a: program if BASE <= a < BASE + program.size else None, m.read)
    assert frames == ["fallout4+0x1050", "fallout4+0x1800", "0x999 (no Windows module; the trace ends here)"]


def test_the_pc_is_given_up_when_it_is_silent():
    now = [0]
    caller = server_debug.Caller(clock=lambda: now[0])
    assert not caller.lost()
    now[0] = server_debug.SILENCE + 1
    assert "nothing was heard" in caller.lost()
    caller.gone = True
    assert caller.lost() == "the PC's command ended"


class Pipe:
    """The ssh to the debugger."""

    def __init__(self, answers):
        self.sent, self.closed = b"", False
        self.stdin, self.stderr = self, io.BytesIO()
        self.stdout = io.BytesIO(b"".join(json.dumps(a).encode() + b"\n" for a in answers))

    def write(self, data):
        self.sent += data

    def flush(self):
        pass

    def close(self):
        self.closed = True

    def wait(self, seconds):
        return 0


def servers(tmp_path, answers, slots=(3,)):
    pipe = Pipe(answers)
    found = object.__new__(server.ServerSlots)
    found.keep = lambda name: {"slots": list(slots)}
    found.remote = type("Remote", (), {"debugger": lambda self, script: pipe})()
    return found, pipe


def test_the_request_goes_to_the_claims_own_slot(tmp_path):
    found, pipe = servers(tmp_path, [{"armed": {"at": "fallout4+0x10", "threads": 2, "seconds": 5}}, {"done": {"hit": False}}], (2, 3))
    said = []
    assert found.debug("s1", {"op": "break", "offset": 16, "slot": 1}, copy=2, say=said.append) == {"hit": False}
    assert json.loads(pipe.sent.split(b"\n")[0])["slot"] == 3      # whatever the caller put there
    assert pipe.closed and "fallout4+0x10" in said[0]
    with pytest.raises(server.ServerTrouble, match="no copy 3"):
        found.debug("s1", {"op": "detach"}, copy=3)


def test_an_error_or_a_lost_debugger_is_trouble(tmp_path):
    found, pipe = servers(tmp_path, [{"error": "no game runs in this copy"}])
    with pytest.raises(server.ServerTrouble, match="no game runs"):
        found.debug("s1", {"op": "detach"})
    assert pipe.closed
    found, _ = servers(tmp_path, [])
    with pytest.raises(server.ServerTrouble, match="without an answer"):
        found.debug("s1", {"op": "detach"})


def test_a_claim_of_the_pc_is_refused(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"manager": str(tmp_path / "x.exe"), "profile": "p", "logs": str(tmp_path)}))
    with pytest.raises(game.Trouble, match="server claims only"):
        game.main(["--state", str(tmp_path), "debug", "1ab4bd", "detach"])


def test_what_a_hit_looks_like():
    found = {"hit": True, "at": "fallout4+0x10", "thread": "7 Fallout4.exe", "base": BASE, "backtrace": ["fallout4+0x10"],
             "registers": {"rax": 1, "rip": BASE + 16}, "memory": [{"spec": "rcx:4", "address": 5, "hex": "41420000"}],
             "left": {"breakpoint": False, "game_runs": True}}
    text = game.describe_debug("break", found)
    assert "41 42 00 00" in text and "AB.." in text and text.endswith("Breakpoint removed, debugger detached, game runs.")
    assert INT3 == 0xCC
