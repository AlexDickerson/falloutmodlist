"""One running copy of the game, for checks: sends it commands through tools/game-slots and reads what it answers."""
import contextlib
import json
import re
import statistics
from pathlib import Path


class CantTell(Exception):
    """The check couldn't measure what it wanted. That says nothing about the mod list."""


class Game:
    def __init__(self, slots, claim, began, copy=1):
        self.slots, self.claim, self.began, self.copy = slots, claim, began, copy
        self.ids = {}

    # ------------------------------------------------------------ commands
    def run(self, *commands):
        waits = sum(float(c.split()[1]) for c in commands if c.startswith("!wait "))
        answer = self.slots.send(self.claim, list(commands), self.copy, (waits + 60 + 4 * len(commands)) / len(commands))      # seconds for each
        errors = [answer["error"], *(r["error"] for r in answer["results"])]
        if any(errors):
            raise CantTell(f"the game didn't run a command: {next(filter(None, errors))}")
        return [r["output"] for r in answer["results"]]

    def state(self):
        return json.loads(self.run("!state")[0])

    def actors(self):
        return json.loads(self.run("!actors")[0])

    def watch(self, seconds, every=0.25, first=()):
        """The player's state several times over, in one request so that nothing waits in between."""
        steps = ["!state", f"!wait {every}"] * round(seconds / every)
        return [json.loads(o) for c, o in zip([*first, *steps], self.run(*first, *steps)) if c == "!state"]

    def form(self, plugin, number):
        key = plugin.lower(), int(str(number), 16)
        if key not in self.ids:
            found = self.run(f"!id {plugin} {key[1]:06X}")[0].strip()
            if not re.fullmatch(r"[0-9A-F]{8}", found):
                raise CantTell(f"{plugin} {key[1]:06X} is not in this game")
            self.ids[key] = found
        return self.ids[key]

    def number(self, command):
        """What a command such as player.getitemcount prints after its last >>."""
        found = re.findall(r">>\s*(-?[\d.]+)", self.run(command)[0])
        if not found:
            raise CantTell(f"no number in the answer to {command}")
        return float(found[-1])

    def set(self, **stats):
        self.run(*(f"player.setav {name} {value}" for name, value in stats.items()), "!wait 0.5")

    @contextlib.contextmanager
    def stats(self, *names):
        """Puts these stats back afterwards."""
        old = {n: self.number(f"player.getav {n}") for n in names}
        try:
            yield
        finally:
            self.set(**{n: f"{v:g}" for n, v in old.items()})

    # ------------------------------------------------------------ guns
    def hold(self, gun, ammo=None, rounds=0):
        """Takes a gun in hand, with this much of its ammo, loaded and drawn."""
        commands = [f"player.additem {gun} 1"] if self.number(f"player.getitemcount {gun}") < 1 else []
        if ammo:
            self.carry(ammo, rounds)
        self.run(*commands, f"player.equipitem {gun}", "!wait 1.5")
        for _ in range(4):
            s = self.state()
            if not s["gun"] or s["gun"]["id"] != gun:
                self.run(f"player.equipitem {gun}", "!wait 1.5")
            elif not s["drawn"] or s["gun"]["loaded"] < s["gun"]["capacity"]:
                self.run("!press ReadyWeapon", "!wait 4")
            else:
                return s["gun"]
        raise CantTell(f"{gun} never was in hand, drawn and loaded: {json.dumps(s['gun'])}, drawn {s['drawn']}")

    def carry(self, item, count):
        have = int(self.number(f"player.getitemcount {item}"))
        if have != count:
            self.run(f"player.additem {item} {count - have}" if have < count else f"player.removeitem {item} {have - count}", "!wait 0.5")

    def shots(self, seconds=0.1):
        """Rounds that leave the magazine when the trigger is held for so long."""
        before, after = (json.loads(o)["gun"] for o in self.run("!state", f"!press PrimaryAttack {seconds}", f"!wait {seconds + 1}", "!state")[::3])
        if not before or not after:
            raise CantTell("the gun was put away")
        return before["loaded"] - after["loaded"]

    # ------------------------------------------------------------ hits
    HIT = "hit source attacker target weapon weapon_damage ammo ammo_damage pellets part limb flags rule before typed resisted physical damage time".split()

    def hits(self):
        """What Damage Threshold logged at the armor step of every hit since the start."""
        file = self.log_file("DamageThreshold-hits.tsv")
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines() if file else []
        return [dict(zip(self.HIT, line.split("\t")[1:])) for line in lines if line.startswith("armor\t") and line.count("\t") == len(self.HIT)]

    def shoot(self, target, most):
        """Fires single shots at a target's chest until it is dead. Returns the hits, and whether it died."""
        old = len(self.hits())
        for _ in range(most):
            if self.state()["gun"]["loaded"] == 0:
                self.run("!press ReadyWeapon", "!wait 6")
            self.run(f"!aim {target} Chest", "!wait 0.3", "!press PrimaryAttack 0.1", "!wait 1.2")
            if next((a["dead"] for a in self.actors() if a["id"] == target), True):
                return self.hits()[old:], True
        return self.hits()[old:], False

    # ------------------------------------------------------------ logs
    def log_file(self, name):
        """A log written since this copy started. Plugins built before PR 39 still write to the shared folder."""
        folders = self.slots.copy(self.slots.slot(self.claim, self.copy)), Path(self.slots.c["logs"])
        return next((f / name for f in folders if (f / name).exists() and (f / name).stat().st_mtime >= self.began), None)

    def log(self, plugin):
        file = self.log_file(f"{plugin}.log")
        return file.read_text(encoding="utf-8", errors="replace") if file else None

    def crashes(self):
        return [f.name for f in Path(self.slots.c["logs"]).glob("crash-*.log") if f.stat().st_mtime >= self.began]


def slope(states, value, rising):
    """How fast a value rises or falls per second, from the samples in which it does. Leaves out the wait before a
    refill starts and the time after it is full."""
    rates = [(b[value] - a[value]) / (b["time"] - a["time"]) for a, b in zip(states, states[1:]) if b["time"] > a["time"]]
    rates = [r for r in rates if (r > 0.2 if rising else r < -0.2)]
    if len(rates) < 4:
        raise CantTell(f"{value} hardly {'rose' if rising else 'fell'} while it was measured")
    return statistics.median(rates)
