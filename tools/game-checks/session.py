"""One running copy of the game, for checks: sends it commands through tools/game-slots and reads what it answers."""
import contextlib
import json
import math
import re
import statistics
import time
from pathlib import Path

HOME, WALL, OPEN = (-496, -424), 180, 90      # a clear spot in the test room; facing a wall three meters away, or 25 m of open floor
AWAKE = "!press 255:x"      # a key that nothing uses, by its number alone. See run()
MENUS = {"HUDMenu", "ButtonBarMenu", "DearModdingUI_Frame", "PromptMenu"}       # always open, or a hint that takes no keys
SAVE, BASE = "GameCheck", "GameBase"        # and the number of the slot, so that two sessions don't share a save. BASE is the one to go back to


class CantTell(Exception):
    """The check couldn't measure what it wanted. That says nothing about the mod list."""


class Game:
    def __init__(self, slots, claim, began, copy=1):
        self.slots, self.claim, self.began, self.copy = slots, claim, began, copy
        self.check_level = getattr(slots, "check_level", "deep")       # standalone diagnostics unless the runner selects a routine round
        self.return_room = None
        self.ids = {}
        self.pressed = 0        # when the last key went to the game
        self.cut = None         # {log: [from, to]}: what earlier users of this game made the plugins write, which log() leaves out

    # ------------------------------------------------------------ commands
    def run(self, *commands):
        """After about a minute without a key, the game's idle camera takes over. In it the player only jogs when
        told to sprint, and uses no AP. So a key is pressed now and then."""
        now = time.monotonic()
        extra = now - self.pressed > 15 and not any(c.startswith("!press ") for c in commands)
        if extra:
            commands = AWAKE, *commands
        if any(c.startswith("!press ") for c in commands):
            self.pressed = now
        waits = sum(float(c.split()[1]) for c in commands if c.startswith("!wait "))
        answer = self.slots.send(self.claim, list(commands), self.copy, (waits + 60 + 4 * len(commands)) / len(commands))      # seconds for each
        errors = [answer["error"], *(r["error"] for r in answer["results"])]
        if any(errors):
            raise CantTell(f"the game didn't run a command: {next(filter(None, errors))}")
        return [r["output"] for r in answer["results"]][extra:]

    def state(self):
        return json.loads(self.run("!state")[0])

    def actors(self):
        return json.loads(self.run("!actors")[0])

    def watch(self, seconds, every=0.25, first=()):
        """The player's state several times over, in one request so that nothing waits in between."""
        steps = ["!state", f"!wait {every}"] * round(seconds / every)
        return [json.loads(o) for c, o in zip([*first, *steps], self.run(*first, *steps)) if c == "!state"]

    def ready(self, angle=WALL):
        """Brings the player to the clear spot, in first person. Next to a workbench or a door, the key that draws a gun uses that instead."""
        if self.return_room:
            # Moving to HOME changes coordinates only. After a world trip that can be outdoors.
            name, ref = self.return_room
            self.run(f"coc {name}", "!wait 6")
            if self.state()["cell"] != self.form("Fallout4.esm", ref):
                raise CantTell(f"didn't return to {name} after the area check")
            self.return_room = None
        self.run(f"player.setpos x {HOME[0]}", f"player.setpos y {HOME[1]}", f"player.setangle z {angle}", "!wait 0.7")
        s = self.state()
        if "ExamineMenu" in s["menus"]:     # the game shows some items on the whole screen when you get them, such as the HK G11
            self.run('cgf "UI.CloseMenu" "ExamineMenu"', "!wait 2")
            s = self.state()
        extra = ", ".join(sorted(set(s["menus"]) - MENUS))
        if s["paused"] or extra:
            raise CantTell(f"the game is {'paused' if s['paused'] else 'running'}, with these menus open: {extra or 'none'}")
        self.view("First")      # the game goes to third person by itself now and then
        if any(abs(a - b) > 30 for a, b in zip(s["place"], HOME)):
            raise CantTell(f"the player didn't get to the clear spot, but is at {s['place']}")

    def unstick(self):
        """Closes menus that a check left open. False if one is still there, so this game is of no more use."""
        for attempt in range(2):
            s = self.state()
            extra = sorted(set(s["menus"]) - MENUS)
            if not extra and not s["paused"]:
                return True
            if not attempt:
                self.run(*(f'cgf "UI.CloseMenu" "{menu}"' for menu in extra), "!wait 2")
        return False

    def in_a_suit(self):
        """Whether the player wears power armor. False if the game can't say."""
        try:
            return self.number(f"player.wornhaskeyword {self.form('Fallout4.esm', '04D8A1')}") > 0      # ArmorTypePower
        except (CantTell, ValueError, KeyError):
            return False

    def calm(self):
        """Ends a fight that a check left behind, which would keep the guns unfilled and the stations shut for the checks
        after it. Whoever a check put there stays away. The room's own people come back."""
        fighting = [a["id"] for a in self.actors() if a.get("combat") and not a.get("dead")]
        if not fighting:
            return False
        self.run(*(f"{a}.disable" for a in fighting), "player.stopcombat", "!wait 6")
        if room := [a for a in fighting if not a.startswith("FF")]:
            self.run(*(f"{a}.enable" for a in room), "!wait 1")
        return True

    def view(self, person):
        """First or Third. After about a minute without a key the game's idle camera takes over, so make sure it isn't on."""
        for _ in range(2):
            self.run(f'cgf "Game.Force{person}Person"', "!wait 1")
            if self.state().get("camera") != "idle":      # Console Bridge before 0.6.3 doesn't say
                return
        raise CantTell("the game's idle camera stayed on")

    def saves(self):
        """Where this copy saves. One with its own mod list has its own folder."""
        if self.slots.changes is not None:
            return self.slots.own_folder(self.slots.slot(self.claim, self.copy)) / "files" / "profile" / "saves"
        return Path(self.slots.c["manager"]).parent / "profiles" / self.slots.c["profile"] / "saves"

    def reload(self, sleep=None, base=False):
        """Saves and loads once. Only in a profile with its own saves, and it loads nothing but the file it just wrote.
        With base, that is the save that back() loads."""
        profile = Path(self.slots.c["manager"]).parent / "profiles" / self.slots.c["profile"]
        elsewhere = hasattr(self.slots, "save_written")        # a server copy saves in a folder of its own that nobody plays with
        if not elsewhere and not re.search(r"(?mi)^LocalSaves\s*=\s*true\s*$", (profile / "settings.ini").read_text(encoding="utf-8-sig")):
            raise CantTell("the test profile doesn't keep its own saves, so nothing was saved")
        self.ready()
        sleep = sleep or self.slots.sleep
        name = f"{BASE if base else SAVE}{self.slots.slot(self.claim, self.copy)}"
        old = self.saved(name)
        self.run(f"save {name}", "!wait 3")
        for _ in range(15):
            if (new := self.saved(name)) and (not old or new[0] != old[0]):
                break
            sleep(1)
        else:
            where = "the server copy's saves" if hasattr(self.slots, "save_written") else self.saves() / f"{name}.fos"
            raise CantTell(f"the save didn't get to {where}, so nothing was loaded")
        self.load(name, sleep)

    def back(self, sleep=None):
        """Loads the save that reload(base=True) wrote in this game again, which undoes what happened since."""
        self.load(f"{BASE}{self.slots.slot(self.claim, self.copy)}", sleep or self.slots.sleep)

    def saved(self, name):
        """(a mark that changes with each save, when it was written), or None if there is no such save."""
        if hasattr(self.slots, "save_written"):
            return self.slots.save_written(self.claim, self.copy, name)
        file = self.saves() / f"{name}.fos"
        if not file.exists():
            return None
        stat = file.stat()
        return stat.st_mtime_ns, stat.st_mtime

    def load(self, name, sleep):
        found = self.saved(name)
        if not found or found[1] < self.began - (2 if hasattr(self.slots, "save_written") else 0):
            raise CantTell("this game has no save of its own to go back to")
        self.run(f"player.setpos x {HOME[0] + 200}", "!wait 0.5")      # back at the old place: the save is loaded
        if abs(self.state()["place"][0] - HOME[0]) < 100:
            raise CantTell("the player didn't move, so a load couldn't be told from no load")
        self.run(f"load {name}")
        for _ in range(45):
            sleep(2)
            try:
                s = self.state()
            except (CantTell, ValueError):      # refused while it loads
                continue
            if abs(s["place"][0] - HOME[0]) < 30 and not s["paused"] and "LoadingMenu" not in s["menus"]:
                self.run("!wait 3")
                return
        raise CantTell("the save wasn't loaded after 90 seconds")

    # ------------------------------------------------------------ games that go on for someone else
    def looks(self):
        """What has to be the same each time the base save was loaded. What moves by itself isn't in it."""
        s = self.state()
        people = [a for a in self.actors() if not a["id"].startswith("FF")]
        return {**{k: s[k] for k in ("cell", "paused", "health", "health_max", "ap_max", "carry_weight")}, "gun": s["gun"] and s["gun"]["id"],
                "menus": sorted(set(s["menus"]) - MENUS), "dead": sorted(a["id"] for a in people if a["dead"]),
                "stats": [self.number(f"player.getav {n}") for n in ("strength", "perception", "endurance", "charisma", "intelligence", "agility", "luck")]}

    def sizes(self):
        folders = Path(self.slots.c["logs"]), self.slots.copy(self.slots.slot(self.claim, self.copy))
        return {str(f): f.stat().st_size for folder in folders for kind in ("*.log", "*.tsv") for f in folder.glob(kind)}

    def base(self):
        """Makes the save to go back to. Returns what the next user of this game needs, see again()."""
        self.reload(base=True)
        return {"began": self.began, "logs": self.sizes(), "looks": self.looks()}

    def again(self, info):
        """Goes on in a game that somebody else used: loads its base save. Raises CantTell if it isn't as it was then."""
        self.began = info["began"]
        self.pressed = time.monotonic()     # its idle camera may be on, and a key doesn't end that properly, but this does
        self.view("First")
        self.back()
        now = self.sizes()
        self.cut = {f: [info["logs"].get(f, 0), size] for f, size in now.items()}
        found = self.looks()
        if wrong := [f"{k} is {found[k]} and was {v}" for k, v in info["looks"].items() if found[k] != v]:
            raise CantTell(f"the running game isn't as it was at its start: {'; '.join(wrong)}")

    def text(self, file):
        """What a log says about this session: from the start of the game to its base save, and since this session began."""
        raw = file.read_bytes()
        start, end = (self.cut or {}).get(str(file), (0, 0))
        return (raw[:start] + raw[end:]).decode("utf-8", errors="replace").replace("\r\n", "\n")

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
        if self.number(f"player.getitemcount {gun}") < 1:
            self.run(f"player.additem {gun} 1", "!wait 0.5")       # before the ammo, because a gun brings a few rounds
        if ammo:
            self.carry(ammo, rounds)
        self.run(f"player.equipitem {gun}", "!wait 1.5")
        for _ in range(4):
            s = self.state()
            if not s["gun"] or s["gun"]["id"] != gun:
                self.run(f"player.equipitem {gun}", "!wait 1.5")
            elif not s["drawn"] or s["gun"]["loaded"] < s["gun"]["capacity"]:
                self.run("!press ReadyWeapon", "!wait 4")
            else:
                return s["gun"]
        raise CantTell(f"{gun} never was in hand, drawn and loaded: {json.dumps(s['gun'])}, drawn {s['drawn']}")

    BUSY = 4, 5, 7, 8       # gun states: reloading, 5 (seen for about five seconds after some shots), firing, firing while aiming

    def settle(self, seconds=10):
        """Waits until the gun is neither firing nor reloading, because plugins ignore their keys during that."""
        for _ in range(round(seconds / 0.5)):
            if self.state()["gun_state"] not in self.BUSY:
                return
            self.run("!wait 0.5")
        raise CantTell(f"the gun was still busy after {seconds} seconds, in state {self.state()['gun_state']}")

    def carry(self, item, count):
        for _ in range(4):      # the game sometimes removes fewer than it was asked to
            have = int(self.number(f"player.getitemcount {item}"))
            if have == count:
                return
            self.run(f"player.additem {item} {count - have}" if have < count else f"player.removeitem {item} {have - count}", "!wait 0.5")
        raise CantTell(f"the player should carry {count} of {item}, but had {have} at the last try")

    def shots(self, seconds=0.1):
        """Rounds that leave the magazine when the trigger is held for so long."""
        before, after = (json.loads(o)["gun"] for o in self.run("!state", f"!press PrimaryAttack {seconds}", f"!wait {seconds + 1}", "!state")[::3])
        if not before or not after:
            raise CantTell("the gun was put away")
        return before["loaded"] - after["loaded"]

    # ------------------------------------------------------------ hits
    HIT = "hit source attacker target weapon weapon_damage ammo ammo_damage pellets part limb flags rule before typed resisted physical damage time".split()

    def hits(self):
        """What Damage Threshold logged at the armor step of every hit since the start. A shotgun has one line for each pellet
        that hit, and its damage is what the whole blast would do there. So a pellet does damage / pellets."""
        file = self.log_file("DamageThreshold-hits.tsv")
        lines = self.text(file).splitlines() if file else []
        return [dict(zip(self.HIT, line.split("\t")[1:])) for line in lines if line.startswith("armor\t") and line.count("\t") == len(self.HIT)]

    def aim(self, target, part="Chest"):
        """Looks at a target nearby, in first person: from behind the player's back, shots go past it."""
        away = next((a["distance"] for a in self.actors() if a["id"] == target), None)
        if away is None:
            raise CantTell(f"{target} isn't there to aim at")
        for _ in range(4):
            self.view("First")
            said, _, angle = self.run(f"!aim {target} {part}", "!wait 0.5", f"!aim {target} {part}", "!wait 0.3", "player.getangle z")[2:]
            seen, off = re.search(r" at (\d+)", said), self.off(angle, target)
            if seen and abs(int(seen[1]) - away) < 60 and abs(off) < 15:
                return
        raise CantTell(f"the player couldn't aim at {target}, {away} away: {said}, {off} degrees off")

    def off(self, angle, target):
        """How many degrees the player looks past a target, from the answer to getangle z."""
        found = re.findall(r">>\s*(-?[\d.]+)", angle)
        if not found:
            raise CantTell(f"no angle in {angle!r}")
        return round((float(found[-1]) - self.heading_to(target) + 180) % 360 - 180)

    def heading_to(self, target):
        """Where the player has to look to see it: 0 is +y, 90 is +x."""
        x, y = (self.number(f"{target}.getpos {axis}") for axis in "xy")
        place = self.state()["place"]
        return math.degrees(math.atan2(x - place[0], y - place[1])) % 360

    def shoot(self, target, most, part="Chest"):
        """Fires single shots at a target until it is dead. Returns the hits, and whether it died. self.aimed says for each shot
        how many degrees it was off: outside first person, a shot goes somewhere else although the target seemed in sight."""
        self.aimed = []
        old = len(self.hits())
        on_target = lambda: [h for h in self.hits()[old:] if h["target"].endswith(target)]      # not those who stand behind it
        for _ in range(most):
            if self.state()["gun"]["loaded"] == 0:
                self.run("!press ReadyWeapon", "!wait 6")
            self.aim(target, part)      # each time, because the game leaves first person by itself now and then
            said = self.run(f"!aim {target} {part}", "!wait 0.3", "player.getangle z", "!press PrimaryAttack 0.1", "!wait 1.2")[2]
            self.aimed.append(self.off(said, target))
            if next((a["dead"] for a in self.actors() if a["id"] == target), True):
                return on_target(), True
        return on_target(), False

    # ------------------------------------------------------------ logs
    def log_file(self, name):
        """A log written since this copy started. Plugins built before PR 39 still write to the shared folder."""
        self.fetch()
        folders = self.slots.copy(self.slots.slot(self.claim, self.copy)), Path(self.slots.c["logs"])
        return next((f / name for f in folders if (f / name).exists() and (f / name).stat().st_mtime >= self.began), None)

    def log(self, plugin):
        file = self.log_file(f"{plugin}.log")
        return self.text(file) if file else None

    def fetch(self):
        """A server copy's logs are on the server, so the newest ones come here first."""
        if hasattr(self.slots, "fetch_logs"):
            self.slots.fetch_logs(self.claim, self.copy)

    def crashes(self):
        self.fetch()
        return [f.name for f in Path(self.slots.c["logs"]).glob("crash-*.log") if f.stat().st_mtime >= self.began]


def slope(states, value, rising):
    """How fast a value rises or falls per second, from the samples in which it does. Leaves out the wait before a
    refill starts and the time after it is full."""
    rates = [(b[value] - a[value]) / (b["time"] - a["time"]) for a, b in zip(states, states[1:]) if b["time"] > a["time"]]
    rates = [r for r in rates if (r > 0.2 if rising else r < -0.2)]
    if len(rates) < 4:
        raise CantTell(f"{value} hardly {'rose' if rising else 'fell'} while it was measured")
    return statistics.median(rates)
