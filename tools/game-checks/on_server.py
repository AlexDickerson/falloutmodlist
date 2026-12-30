"""A copy of the game on the Linux server, for check.py --server: the parts of game-slots' Slots that the checks use, on top
of tools/game-slots/server.py. See README.md, "Copies on the server"."""
import contextlib
import shutil
import time
from pathlib import Path

import own_list
import server
from game import NotNow, Trouble
from session import CantTell

GAME_MINUTES = 120      # the longest a check run's copy may live; the server ends it by itself after that


@contextlib.contextmanager
def translated():
    """The server's errors as those that check.py knows. Once a copy is claimed, a server that can't be reached counts as a game
    that stopped."""
    try:
        yield
    except server.ServerTrouble as error:
        raise Trouble(str(error)) from None


@contextlib.contextmanager
def translated_but_not_now():
    """Like translated(), but leaves "not now" to the caller: at a start it means the server's list is behind."""
    try:
        yield
    except server.ServerNotNow:
        raise
    except server.ServerTrouble as error:
        raise Trouble(str(error)) from None


@contextlib.contextmanager
def untold():
    """For what only looks at the copy. If the server refuses that, the game still runs, so a check couldn't measure; it is
    not a game that stopped."""
    try:
        yield
    except server.ServerTrouble as error:
        raise CantTell(str(error)) from None


class ServerCopy:
    server = True

    def __init__(self, slots, spec=None, servers=None, sleep=time.sleep, not_installing=False):
        """slots: the PC's Slots. spec: the changes of --list and --no-ui, which the server's copy gets too.
        not_installing: the caller knows that whoever holds the PC right now installs nothing."""
        self.not_installing = not_installing
        self.pc, self.spec, self.sleep, self.clock, self.folder = slots, spec or {}, sleep, slots.clock, slots.folder
        try:
            self.servers = servers or server.ServerSlots(slots)
        except server.ServerTrouble as error:
            raise Trouble(str(error)) from None
        self.servers.sleep = lambda seconds: self.sleep(seconds)     # check.py swaps self.sleep while it queues
        self.mirror = slots.folder / "server-copies" / "none"
        self.c, self.version = dict(slots.c), None
        self.usual = slots.usual
        self.changes = self.what_the_server_holds()

    def what_the_server_holds(self):
        """The changes that make the installed list into the one a server copy plays, for checks that compare with the files."""
        profile = Path(self.pc.c["manager"]).parent / "profiles" / self.pc.c["profile"]
        on = set(own_list.enabled((profile / "modlist.txt").read_text(encoding="utf-8-sig")))
        left_out = (set(self.servers.leave_out) & on) | {name for name in on if server.PERSONAL in name.lower()}
        return {**self.spec, "without": sorted(set(self.spec.get("without", ())) | left_out)}

    def installing(self):
        """Who has the whole PC for an install, or waits for it, and otherwise a sync that waits for the server's copies.
        A claim for Alex's play (game.py claim --pc --playing) installs nothing."""
        with self.pc.state() as (s, _):
            who = next((c["who"] for c in s["claims"].values() if c["pc"] and not (c.get("in_turn") or c.get("hold") or c.get("playing"))
                        and (c["waiting"] or not self.not_installing)), None)
        return who or ("the server's sync" if self.servers.syncing() else None)

    # ------------------------------------------------------------ claims
    def claim(self, who, what, minutes=30, wait=0, **_):
        deadline = self.clock() + wait * 60
        while busy := self.installing():
            if self.clock() >= deadline:
                raise NotNow(f"{busy} changes the mod list")
            self.sleep(5)
        try:
            name, entry = self.servers.claim(who, what, 1, minutes, max(0, (deadline - self.clock()) / 60), self.spec)
            self.version = self.servers.build()["installed"]["version"]
            self.bring_agent_up_to_date()
        except server.ServerNotNow as error:
            raise NotNow(str(error)) from None
        except server.ServerTrouble as error:
            raise Trouble(str(error)) from None
        self.mirror = self.folder / "server-copies" / f"slot-{entry['slots'][0]}"
        self.c = {**self.pc.c, "logs": str(self.mirror)}
        return name, entry

    def bring_agent_up_to_date(self):
        """A server-sync from an older clone puts its older agent back, which can't say when a save was written. The newer
        one does all that the older one did."""
        try:
            self.servers.remote.call("saved", slot=1, name="none")
        except server.ServerNotNow:
            raise
        except server.ServerTrouble as error:
            if "no such command" not in str(error):
                raise
            server.install_agent(self.servers)

    def renew(self, name, minutes):
        with translated():
            self.servers.renew(name, minutes)

    def release(self, name, **_):
        with translated():
            return self.servers.release(name)

    def pc_wanted(self, name=None):
        return self.installing()

    @contextlib.contextmanager
    def state(self):
        with self.servers.state() as s:
            yield s, []

    def claim_of(self, s, name):
        with translated():
            return self.servers.claim_of(s, name)

    def installed(self, changes=None):
        return {"version": self.version}

    # ------------------------------------------------------------ the copy
    def slot(self, name, copy=1):
        with self.servers.state() as s:
            return self.claim_of(s, name)["slots"][copy - 1]

    def copy(self, slot):
        return self.mirror

    def own_folder(self, slot):
        return self.mirror

    def start(self, name, visit):
        shutil.rmtree(self.mirror, ignore_errors=True)
        self.mirror.mkdir(parents=True)
        try:
            with translated_but_not_now():
                problems = self.servers.start(name, visit, minutes=GAME_MINUTES)
                self.version = self.servers.build()["installed"]["version"]
        except server.ServerNotNow as error:
            raise NotNow(str(error)) from None
        return problems

    def send(self, name, commands, copy=1, seconds=60):
        with translated():
            return self.servers.send(name, commands, copy, seconds)

    def stop(self, name, out=None):
        with translated():
            self.servers.stop(name, out)

    def fetch_logs(self, name, copy=1):
        """Brings the copy's logs here, where the checks read them."""
        with untold():
            self.servers.remote.collect(self.slot(name, copy), self.mirror)

    def save_written(self, name, copy, save):
        """(a mark that changes with each save, when it was written by this PC's clock), or None."""
        with untold():
            found = self.servers.remote.call("saved", slot=self.slot(name, copy), name=save)
        return (found["mtime"], self.clock() - found["age"]) if found.get("mtime") else None
