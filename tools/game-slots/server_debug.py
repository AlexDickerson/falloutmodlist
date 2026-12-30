"""The debugger of one server copy, on the Linux server. server.py puts it there and calls it over SSH; see SERVER.md.

python3 server_debug.py <folder>     one request as a line of JSON on stdin, then an empty line every few seconds while the
                                     PC still waits; the answers as lines of JSON on stdout

It finds the game by the slot alone. A breakpoint is one int3 byte, taken out again at the first hit, after the given
seconds, when the PC goes silent or away, and on SIGTERM. A second process (the guard) takes it out if this one dies.
Standard library only. ptrace is used directly, because winedbg kills the game if it is killed while it waits.
"""
import contextlib
import ctypes
import json
import os
import re
import select
import signal
import struct
import sys
import time
from pathlib import Path

from server_agent import Agent, Processes

SILENCE = 15                # seconds without a sign of the PC, after which the breakpoint is taken out
MOST_SECONDS = 600
MOST_BYTES = 4096
INT3 = 0xCC

CONT, GETREGS, SETREGS, DETACH = 7, 12, 13, 17
GETEVENTMSG, GETSIGINFO, SEIZE, INTERRUPT, LISTEN = 0x4201, 0x4202, 0x4206, 0x4207, 0x4208
TRACECLONE, EVENT_CLONE, EVENT_STOP = 0x8, 3, 128
WALL = 0x40000000           # waitpid: threads too

# struct user_regs_struct of x86-64
REGS = ("r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base "
        "ds es fs gs").split()
# the numbering of Windows' unwind codes
NUMBERED = "rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split()
SPEC = re.compile(r"^(?P<from>@?0x[0-9a-f]+|@?\d+|r[a-z0-9]+)(?P<add>[+-](?:0x[0-9a-f]+|\d+))?(?::(?P<size>0x[0-9a-f]+|\d+))?$", re.I)


class Refused(Exception):
    pass


def parse_spec(text, registers=True):
    """(kind, value, size): kind is a register's name, "address" (@0x...) or "offset" from the start of Fallout4.exe."""
    found = SPEC.match(text.strip())
    if not found:
        raise Refused(f"can't read {text!r}; write an offset (0x1234), an address (@0x7f0012345678) or a register, "
                      "with +n and :bytes if wanted")
    start, add = found["from"].lower(), int(found["add"] or "0", 0)
    size = int(found["size"] or "64", 0)
    if not 0 < size <= MOST_BYTES:
        raise Refused(f"between 1 and {MOST_BYTES} bytes at a time")
    if start.startswith("r"):
        if not registers or start not in [*NUMBERED, "rip"]:
            raise Refused(f"there is no register {start} to read from here")
        return start, add, size
    if start.startswith("@"):
        return "address", int(start[1:], 0) + add, size
    return "offset", int(start, 0) + add, size


# ---------------------------------------------------------------- the game's modules, and its stack
class Module:
    """A Windows program or library in the game's memory. read(address, size) -> bytes, short or empty where it can't."""

    def __init__(self, name, base, read):
        self.name, self.base, self.read = name, base, read
        head = read(base, 0x1000)
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        if head[:2] != b"MZ" or head[pe:pe + 4] != b"PE\0\0" or struct.unpack_from("<H", head, pe + 24)[0] != 0x20B:
            raise ValueError(f"{name} is no 64-bit Windows module")
        self.size = struct.unpack_from("<I", head, pe + 24 + 56)[0]
        table, length = struct.unpack_from("<II", head, pe + 24 + 112 + 3 * 8)     # the exception directory, .pdata
        self.table = list(struct.iter_unpack("<III", read(base + table, length - length % 12))) if table else []

    def function(self, rva):
        """(begin, end, unwind info) of the function around rva; None for a leaf or for padding."""
        low, high = 0, len(self.table)
        while low < high:
            middle = (low + high) // 2
            if self.table[middle][0] <= rva:
                low = middle + 1
            else:
                high = middle
        return self.table[low - 1] if low and rva < self.table[low - 1][1] else None

    def label(self, address):
        name = "fallout4" if self.name.lower() == "fallout4.exe" else self.name
        return f"{name}+{address - self.base:#x}"


def unwind(module, regs, read):
    """The caller's registers, by Windows' own unwind data. regs has the numbered registers and rip."""
    def word(address):
        found = read(address, 8)
        if len(found) != 8:
            raise ValueError("the stack can't be read")
        return struct.unpack("<Q", found)[0]

    regs = dict(regs)
    rva = regs["rip"] - module.base
    function = module.function(rva)
    offset = rva - function[0] if function else 0
    first = True
    while function:
        info = module.base + (function[2] & ~1)
        head = read(info, 4)
        flags, prolog, count, frame = head[0] >> 3, head[1], head[2], head[3]
        codes = read(info + 4, (count + (count & 1)) * 2)
        inside = first and offset < prolog          # only what the prolog has done by now
        slot, ops = 0, []
        while slot < count:
            at, op, extra = codes[slot * 2], codes[slot * 2 + 1] & 15, codes[slot * 2 + 1] >> 4
            used = {1: 2 if extra == 0 else 3, 4: 2, 5: 3, 8: 2, 9: 3, 7: 3}.get(op, 1)
            raw = codes[slot * 2 + 2: (slot + used) * 2]
            if not inside or at <= offset:
                ops.append((op, extra, raw))
            slot += used
        register = frame & 15
        framed = register and (not inside or any(op == 3 for op, _, _ in ops))
        base = regs[NUMBERED[register]] - (frame >> 4) * 16 if framed else regs["rsp"]
        for op, extra, raw in ops:
            if op == 0:
                regs[NUMBERED[extra]] = word(regs["rsp"])
                regs["rsp"] += 8
            elif op == 1:
                regs["rsp"] += struct.unpack("<H", raw)[0] * 8 if extra == 0 else struct.unpack("<I", raw)[0]
            elif op == 2:
                regs["rsp"] += extra * 8 + 8
            elif op == 3:
                regs["rsp"] = base
            elif op in (4, 5):
                where = struct.unpack("<H", raw)[0] * 8 if op == 4 else struct.unpack("<I", raw)[0]
                regs[NUMBERED[extra]] = word(base + where)
            elif op == 10:                          # an interrupt's frame holds rip and rsp itself
                at = regs["rsp"] + (8 if extra else 0)
                regs["rip"], regs["rsp"] = word(at), word(at + 24)
                return regs
        if not flags & 4:                           # not chained to an earlier part of the function
            break
        function, first = struct.unpack("<III", read(info + 4 + len(codes), 12)), False
    regs["rip"] = word(regs["rsp"])
    regs["rsp"] += 8
    return regs


def backtrace(regs, module_of, read, most=40):
    frames, regs = [], dict(regs)
    while len(frames) < most and regs["rip"]:
        module = module_of(regs["rip"])
        if not module:
            frames.append(f"{regs['rip']:#x} (no Windows module; the trace ends here)")
            break
        frames.append(module.label(regs["rip"]))
        try:
            caller = unwind(module, regs, read)
        except (ValueError, IndexError, struct.error, KeyError):
            break
        if caller["rsp"] <= regs["rsp"]:
            break
        regs = caller
    return frames


class Game:
    def __init__(self, pid):
        self.pid = pid
        self.mem = os.open(f"/proc/{pid}/mem", os.O_RDWR)
        self.modules = {}
        exe = [start for start, name in self.images() if name.lower() == "fallout4.exe"]
        if not exe:
            raise Refused("Fallout4.exe isn't in the memory of this copy's game yet")
        self.exe = self.module(exe[0], "Fallout4.exe")          # the start moves with every run

    def read(self, address, size):
        try:
            return os.pread(self.mem, size, address)
        except (OSError, OverflowError):
            return b""

    def mappings(self):
        for line in Path(f"/proc/{self.pid}/maps").read_text(errors="replace").splitlines():
            words = line.split(None, 5)
            start, end = (int(x, 16) for x in words[0].split("-"))
            yield start, end, words[1], int(words[2], 16), words[5] if len(words) > 5 else ""

    def images(self):
        return [(start, path.rsplit("/", 1)[-1]) for start, _, _, offset, path in self.mappings()
                if offset == 0 and path.lower().endswith((".exe", ".dll"))]

    def module(self, base, name):
        if base not in self.modules:
            self.modules[base] = Module(name, base, self.read)
        return self.modules[base]

    def module_of(self, address):
        for base, name in self.images():
            if base <= address:
                try:
                    module = self.module(base, name)
                except (ValueError, IndexError, struct.error):
                    continue
                if address < base + module.size:
                    return module
        return None

    def can_break(self, offset, inside):
        address = self.exe.base + offset
        if not 0 < offset < self.exe.size:
            raise Refused(f"{offset:#x} is outside Fallout4.exe, which is {self.exe.size:#x} bytes")
        if not any(start <= address < end and "x" in rights for start, end, rights, _, _ in self.mappings()):
            raise Refused(f"fallout4+{offset:#x} is no code")
        function = self.exe.function(offset)
        if function and function[0] != offset and not inside:
            raise Refused(f"fallout4+{offset:#x} is inside the function at {function[0]:#x}. A breakpoint that isn't on the "
                          "first byte of an instruction crashes the game. Add --inside if you know that it is one")
        if self.read(address, 1) in (b"", bytes([INT3])):
            raise Refused(f"fallout4+{offset:#x} can't be read, or holds a breakpoint already")
        return address

    def memory(self, specs, regs=None):
        found = []
        for text in specs:
            kind, value, size = parse_spec(text, registers=regs is not None)
            address = value if kind == "address" else self.exe.base + value if kind == "offset" else regs[kind] + value
            found.append({"spec": text, "address": address, "hex": self.read(address, size).hex()})
        return found


# ---------------------------------------------------------------- ptrace
class Tracer:
    """Holds every thread of the game. Signals pass through to it as they came."""

    def __init__(self, game):
        self.game, self.pid = game, game.pid
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.libc.ptrace.restype = ctypes.c_long
        self.libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
        self.live, self.stopped = set(), {}     # stopped: {thread: the signal that it is still owed}
        self.trap, self.hit = None, None        # the breakpoint's address, and the first thread that reached it

    def ptrace(self, what, tid, addr=0, data=0, gone_is_fine=True):
        ctypes.set_errno(0)
        if self.libc.ptrace(what, tid, addr, data) == -1 and (error := ctypes.get_errno()):
            if error == 3 and gone_is_fine:     # ESRCH
                return False
            raise OSError(error, f"ptrace {what:#x} of thread {tid}: {os.strerror(error)}")
        return True

    def regs(self, tid):
        values = (ctypes.c_ulonglong * len(REGS))()
        self.ptrace(GETREGS, tid, 0, ctypes.addressof(values), gone_is_fine=False)
        return dict(zip(REGS, values))

    def set_regs(self, tid, regs):
        values = (ctypes.c_ulonglong * len(REGS))(*[regs[name] for name in REGS])
        self.ptrace(SETREGS, tid, 0, ctypes.addressof(values))

    def tracer_of(self, tid):
        found = re.search(r"TracerPid:\s+(\d+)", Path(f"/proc/{self.pid}/task/{tid}/status").read_text())
        return int(found[1])

    def attach(self):
        while new := {int(t) for t in os.listdir(f"/proc/{self.pid}/task")} - self.live:
            for tid in new:
                try:
                    self.ptrace(SEIZE, tid, 0, TRACECLONE, gone_is_fine=False)
                except OSError as error:
                    try:
                        ours = self.tracer_of(tid) == os.getpid()      # a new thread of a held one is held already
                    except OSError:
                        continue
                    if not ours:
                        if error.errno == 3:
                            continue
                        raise Refused(f"can't attach to the game: {error.strerror}") from None
                self.live.add(tid)

    def stop_event(self, tid, status):
        """Takes in what waitpid said. True if the thread is now stopped and waits to be resumed."""
        if not os.WIFSTOPPED(status):
            self.live.discard(tid)
            self.stopped.pop(tid, None)
            return False
        self.live.add(tid)
        number, event = os.WSTOPSIG(status), status >> 16
        owed = 0
        if event == EVENT_CLONE:
            new = ctypes.c_ulong()
            self.ptrace(GETEVENTMSG, tid, 0, ctypes.addressof(new))
            if new.value:
                self.live.add(new.value)
        elif event == EVENT_STOP:
            if number in (signal.SIGSTOP, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU):
                owed = -1                       # the whole process is stopped, and has to stay so
        elif event == 0:
            owed = number
            if number == signal.SIGTRAP and self.trap:
                info = ctypes.create_string_buffer(128)
                self.ptrace(GETSIGINFO, tid, 0, ctypes.addressof(info))
                regs = self.regs(tid)
                if struct.unpack_from("<i", info.raw, 8)[0] in (0x80, 1) and regs["rip"] == self.trap + 1:
                    regs["rip"] = self.trap     # our own breakpoint: the game must never see it
                    self.set_regs(tid, regs)
                    self.hit = self.hit or tid
                    owed = 0
        self.stopped[tid] = owed
        return True

    def resume(self, tid):
        owed = self.stopped.pop(tid, 0)
        if owed == -1:
            self.ptrace(LISTEN, tid)
        else:
            self.ptrace(CONT, tid, 0, owed)

    def wait(self, flags=0):
        try:
            return os.waitpid(-1, WALL | os.WNOHANG | flags)
        except ChildProcessError:
            return 0, 0

    def halt(self, seconds=10):
        """Every thread stopped."""
        deadline, asked = time.monotonic() + seconds, set()
        while waiting := self.live - set(self.stopped):
            for tid in waiting - asked:
                self.ptrace(INTERRUPT, tid)
                asked.add(tid)
            tid, status = self.wait()
            if tid:
                self.stop_event(tid, status)
                continue
            if time.monotonic() > deadline:
                raise OSError(f"threads {sorted(waiting)} did not stop")
            for tid in waiting:
                if not Path(f"/proc/{self.pid}/task/{tid}").exists():
                    self.live.discard(tid)
            time.sleep(0.001)

    def trap_pending(self, tid):
        try:
            status = Path(f"/proc/{self.pid}/task/{tid}/status").read_text()
        except OSError:
            return False
        return bool(int(re.search(r"SigPnd:\s+([0-9a-f]+)", status)[1], 16) & 1 << (signal.SIGTRAP - 1))

    def drain(self):
        """A thread may have run into the breakpoint without having reported it yet. It has to, before we let go."""
        for tid in list(self.stopped):
            for _ in range(20):
                if tid not in self.stopped or not self.trap_pending(tid):
                    break
                self.resume(tid)
                deadline = time.monotonic() + 2
                while tid in self.live and tid not in self.stopped and time.monotonic() < deadline:
                    other, status = self.wait()
                    if other:
                        self.stop_event(other, status)
                    else:
                        time.sleep(0.001)

    def detach(self):
        for tid, owed in list(self.stopped.items()):
            self.ptrace(DETACH, tid, 0, max(owed, 0))
        self.stopped, self.live = {}, set()


# ---------------------------------------------------------------- one request
def started(pid):
    """When a process began, so that a number that was given out again isn't taken for it."""
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return None


class Slot:
    def __init__(self, root, n, processes=None):
        agent = Agent(root, processes or Processes())
        self.folder, self.prefix, self.processes, self.n = agent.slot(n), str(agent.prefix(n)), agent.processes, int(n)
        self.journal = self.folder / "debug.json"

    def game_pid(self):
        pid = next((p["pid"] for p in self.processes.of(self.prefix) if p["game"]), 0)
        if not pid:
            raise Refused("no game runs in this copy; start it first")
        return pid

    def note(self):
        try:
            return json.loads(self.journal.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def lock(self):
        import fcntl
        handle = open(self.folder / "debug.lock", "a")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return None
        return handle

    def tidy(self):
        """With the lock held: takes out a breakpoint that a debugger which was ended left behind."""
        note = self.note()
        restored = False
        if note and note.get("address") and started(note["game"]) == note["game_started"]:
            with open(f"/proc/{note['game']}/mem", "r+b", buffering=0) as mem:
                if os.pread(mem.fileno(), 1, note["address"]) == bytes([INT3]):
                    os.pwrite(mem.fileno(), bytes([note["byte"]]), note["address"])
                    restored = True
        self.journal.unlink(missing_ok=True)
        return restored

    def detach(self):
        """Ends a running debugger of this copy, which takes its breakpoint out itself."""
        if held := self.lock():
            return {"ran": False, "restored": self.tidy()}
        note = self.note() or {}
        if note.get("tracer") and started(note["tracer"]) == note["tracer_started"]:
            os.kill(note["tracer"], signal.SIGTERM)
        deadline = time.monotonic() + 20
        while not (held := self.lock()):
            if time.monotonic() > deadline:
                raise Refused("the running debugger didn't end within 20 s")
            time.sleep(0.2)
        return {"ran": True, "restored": self.tidy()}


def guard(mem, address, byte, inherited):
    """A process of its own that puts the byte back if the debugger dies without saying that it has done so."""
    read, write = os.pipe()
    if pid := os.fork():
        os.close(read)
        return pid, write
    try:
        os.setsid()
        for handle in (write, 0, 1, 2, *inherited):
            os.close(handle)
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        if os.read(read, 2) != b"ok":
            os.pwrite(mem, bytes([byte]), address)
    finally:
        os._exit(0)


class Caller:
    """The PC: an empty line now and then while it waits, the end of the input when it goes away."""

    def __init__(self, fd=0, clock=time.monotonic):
        self.fd, self.clock, self.heard, self.gone = fd, clock, clock(), False

    def listen(self):
        while not self.gone and select.select([self.fd], [], [], 0)[0]:
            if os.read(self.fd, 4096):
                self.heard = self.clock()
            else:
                self.gone = True

    def lost(self):
        if self.gone:
            return "the PC's command ended"
        if self.clock() - self.heard > SILENCE:
            return f"nothing was heard from the PC for {SILENCE} s"
        return ""


def watch(slot, request, say, caller):
    """One breakpoint: waits for the first hit, takes it out, reports, lets go."""
    seconds = float(request.get("seconds", 30))
    if not 0 < seconds <= MOST_SECONDS:
        raise Refused(f"wait between 1 and {MOST_SECONDS} seconds")
    for text in request.get("mem", []):
        parse_spec(text)
    lock = slot.lock()
    if not lock:
        raise Refused("another debugger is at work in this copy; end it with `debug <claim> detach`")
    slot.tidy()
    game = Game(slot.game_pid())
    offset = int(request["offset"])
    address = game.can_break(offset, request.get("inside", False))
    original = game.read(address, 1)[0]
    ended = []
    wake, poke = os.pipe()
    os.set_blocking(poke, False)
    signal.set_wakeup_fd(poke, warn_on_full_buffer=False)
    signal.signal(signal.SIGCHLD, lambda *_: None)
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: ended.append("detach was asked for"))
    signal.signal(signal.SIGHUP, signal.SIG_IGN)

    slot.journal.write_text(json.dumps({"tracer": os.getpid(), "tracer_started": started(os.getpid()), "game": game.pid,
                                        "game_started": started(game.pid), "address": address, "byte": original}), encoding="utf-8")
    keeper, told = guard(game.mem, address, original, [lock.fileno(), wake, poke])
    tracer, armed, result, clean = Tracer(game), False, None, False
    try:
        tracer.attach()
        tracer.halt()
        tracer.trap = address
        armed = True
        os.pwrite(game.mem, bytes([INT3]), address)
        for tid in list(tracer.stopped):
            tracer.resume(tid)
        say({"armed": {"at": f"fallout4+{offset:#x}", "address": address, "base": game.exe.base, "seconds": seconds,
                       "threads": len(tracer.live)}})
        deadline, beat = time.monotonic() + seconds, 0
        why = ""
        while not why:
            select.select([wake, *([] if caller.gone else [caller.fd])], [], [], 0.5)
            while select.select([wake], [], [], 0)[0]:
                os.read(wake, 4096)
            while True:
                tid, status = tracer.wait()
                if not tid:
                    break
                if tid == keeper:
                    why = "the guard process ended"
                elif tracer.stop_event(tid, status):
                    if tracer.hit:
                        why = "hit"
                        break
                    tracer.resume(tid)
            caller.listen()
            if not why and not tracer.live:
                why = "the game ended"
            why = why or caller.lost() or (ended[0] if ended else "")
            if not why and time.monotonic() > deadline:
                why = "not hit"
            if not why and time.monotonic() - beat > 1:        # a copy that nobody asks about is ended
                (slot.folder / "beat").touch()
                beat = time.monotonic()
        tracer.halt()
        os.pwrite(game.mem, bytes([original]), address)
        tracer.drain()
        if tracer.hit:
            result = report(game, tracer, request, offset)
        else:
            result = {"hit": False, "why": why, "seconds": seconds}
    finally:
        try:
            if armed and tracer.live:
                tracer.halt()
                os.pwrite(game.mem, bytes([original]), address)
                tracer.drain()
            elif armed:
                os.pwrite(game.mem, bytes([original]), address)
            clean = not armed or not tracer.live or game.read(address, 1) == bytes([original])
            tracer.detach()
        finally:
            if clean:
                os.write(told, b"ok")
                slot.journal.unlink(missing_ok=True)
            os.close(told)          # without "ok", the guard puts the byte back
            with contextlib.suppress(ChildProcessError):
                os.waitpid(keeper, 0)
    result["left"] = {"breakpoint": game.read(address, 1) == bytes([INT3]), "game_runs": started(game.pid) is not None}
    return result


def report(game, tracer, request, offset):
    tid = tracer.hit
    regs = tracer.regs(tid)
    try:
        name = Path(f"/proc/{game.pid}/task/{tid}/comm").read_text().strip()
    except OSError:
        name = ""
    return {"hit": True, "at": f"fallout4+{offset:#x}", "thread": f"{tid} {name}".strip(), "base": game.exe.base,
            "registers": {n: regs[n] for n in [*NUMBERED, "rip"]},
            "backtrace": backtrace({n: regs[n] for n in [*NUMBERED, "rip"]}, game.module_of, game.read),
            "memory": game.memory(request.get("mem", []), regs)}


def handle(root, request, say, caller):
    slot = Slot(root, request["slot"])
    if request["op"] == "read":
        game = Game(slot.game_pid())
        (slot.folder / "beat").touch()      # as `send` does: a copy that somebody looks into isn't idle
        return {"base": game.exe.base, "memory": game.memory(request["mem"])}
    if request["op"] == "detach":
        return slot.detach()
    if request["op"] == "break":
        return watch(slot, request, say, caller)
    raise Refused(f"no such command: {request['op']}")


def main(argv):
    def say(value):
        try:
            sys.stdout.write(json.dumps(value) + "\n")
            sys.stdout.flush()
        except OSError:
            pass            # the PC is gone; what matters here goes on

    first = b""
    while not first.endswith(b"\n"):        # byte by byte, so that no sign of life is swallowed
        if not (byte := os.read(0, 1)):
            return
        first += byte
    try:
        say({"done": handle(argv[0], json.loads(first), say, Caller())})
    except (Refused, OSError, ValueError, KeyError) as error:
        say({"error": str(error) if isinstance(error, Refused) else f"{type(error).__name__}: {error}"})


if __name__ == "__main__":
    main(sys.argv[1:])
