"""Whether L lights the flashlight on the gun in hand at night and K hides its laser. Takes pictures and compares how bright they are.

python extra/gun_lights.py --as "<thread title>" --slots "<game-slots folder>" --list changes.json --out <new folder>

The list has to add the Gun Lights mod and leave out PrismaUI. Needs Windows and Pillow, like pictures.py."""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1]), str(HERE.parents[2] / "game-slots")]
from checks import ROOM                                             # noqa: E402
from game import NotNow, Slots, Trouble, read_changes               # noqa: E402
from parts_and_reloads import fit, in_hand, only_one                # noqa: E402
from pictures import CLEAR, save, take                              # noqa: E402
from reload_key import nobody_near                                  # noqa: E402
from session import OPEN, WALL, CantTell, Game                      # noqa: E402

LIGHT, LASER = "!press 76 0.1", "!press 75:x 0.1"       # L and K, here without the game's own use of K
SHARED = "IronManSharedFurniture.esp"
# The first light and the first laser that go on are used. A gun may lose the light when the laser takes its place.
GUNS = [
    {"name": "m4a1", "gun": ("mwiim4.esp", "000001"), "light": [(SHARED, "000B2C"), (SHARED, "000B26")], "laser": [("mwiim4.esp", "000183"), ("mwiim4.esp", "00017E")]},
    {"name": "p320", "gun": ("SigSauerP320.esp", "000F9B"), "light": [("SigSauerP320.esp", "00009A"), ("SigSauerP320.esp", "000099")], "laser": [("SigSauerP320.esp", "000098")]},
    {"name": "mk18", "gun": ("MK18.esp", "000F9D"), "light": [("MK18.esp", "0000CD"), ("MK18.esp", "0001BC")], "laser": [("MK18.esp", "0000D0"), ("MK18.esp", "0000CE")]},
]


class Test:
    def __init__(self, game, pid, out):
        self.game, self.pid, self.out, self.bright, self.results = game, pid, out, {}, []
        self.weather = game.form(*CLEAR)

    def say(self, text):
        print(text, flush=True)
        self.results.append(text)
        (self.out / "results.txt").write_text("\n".join(self.results) + "\n", encoding="utf-8")

    def expect(self, ok, what):
        self.say(f"{'ok    ' if ok else 'FAILED'} {what}")

    def probe(self, keys):
        """What the game alone does with these keys. No gun is in hand, so the plugin ignores them."""
        for key in keys:
            self.game.ready()
            before = self.game.state()
            self.game.run(f"!press {ord(key)} 0.1", "!wait 1.5")
            after = self.game.state()
            menus = sorted(set(after["menus"]) - set(before["menus"]))
            changed = [k for k in ("camera", "drawn", "gun_state", "paused") if before.get(k) != after.get(k)]
            self.say(f"       key {key}: {'opens ' + ' '.join(menus) if menus else 'no menu'}{', changes ' + ' '.join(changed) if changed else ''}")
            for menu in menus:
                self.game.run(f'cgf "UI.CloseMenu" "{menu}"', "!wait 3")

    def direction(self, gun):
        """Pictures of the light alone, and where the picture is brighter than without it."""
        name = gun["name"]
        self.take_gun(gun, gun["light"])
        for angle, place in ((WALL, "wall"), (OPEN, "far")):
            self.night(angle)
            self.snap(f"{name}-{place}-off")
            self.press(LIGHT)
            self.snap(f"{name}-{place}-first")
            self.compare(f"{name}-{place}-off", f"{name}-{place}-first")
            self.snap(f"{name}-{place}-third", "Third")
            self.game.view("First")
            self.press(LIGHT)

    def compare(self, off, on):
        from PIL import Image, ImageChops
        a, b = (Image.open(self.out / f"{n}.jpg").convert("L") for n in (off, on))
        more = ImageChops.subtract(b, a).crop((0, 0, a.width, a.height * 2 // 3))      # without the gun, below
        for side, size in (("left to right", (16, 1)), ("top to bottom", (1, 10))):
            self.say(f"       {on}, light added {side}: {' '.join(str(v) for v in more.resize(size, Image.Resampling.BOX).getdata())}")

    def snap(self, name, view="First", up=True):
        """Brightness of the middle of the picture, 0 to 255. The aim key brings the gun up for a moment."""
        from PIL import ImageStat
        self.game.view(view)
        if up:
            self.game.run("!press SecondaryAttack 1.2", "!wait 1.7")
        image = take(self.pid)
        save(image, self.out / f"{name}.jpg")
        w, h = image.size
        self.bright[name] = ImageStat.Stat(image.crop((w // 4, h // 4, w * 3 // 4, h * 3 // 4)).convert("L")).mean[0]
        self.say(f"       {name}: brightness {self.bright[name]:.1f}, camera {self.game.state().get('camera')}")
        return self.bright[name]

    def press(self, key):
        self.game.settle()
        self.game.run(key, "!wait 0.8")

    def night(self, angle=WALL):
        self.game.ready(angle)
        self.game.run(f"fw {self.weather}", "set gamehour to 0", "player.setangle x 0", "!wait 2")

    def fit_first(self, form, parts):
        for part in parts:
            try:
                fit(self.game, form, self.game.form(*part))
                return part
            except CantTell as error:
                self.say(f"       {part}: {error}")
        return None

    def take_gun(self, gun, parts):
        game, form = self.game, self.game.form(*gun["gun"])
        only_one(game, form)
        part = self.fit_first(form, parts)
        if not part:
            raise CantTell(f"{gun['name']}: none of these parts went on")
        held = in_hand(game, form)
        game.hold(form, held["ammo"], max(100, held["capacity"]))
        self.say(f"       {gun['name']}: {held['name']}, parts {' '.join(held['parts'])}")
        return form

    def light(self, gun):
        name, game = gun["name"], self.game
        self.take_gun(gun, gun["light"])
        self.night()
        off = self.snap(f"{name}-1-off")
        self.press(LIGHT)
        on = self.snap(f"{name}-2-on")
        self.expect(on > off * 1.25 + 2, f"{name}: L lights the wall ({off:.1f} to {on:.1f})")
        third = self.snap(f"{name}-3-on-third", "Third")
        game.ready(OPEN)
        self.snap(f"{name}-4-on-far")
        game.ready(WALL)
        game.run("!press ReadyWeapon 1.5", "!wait 3")
        self.say(f"       drawn after putting it away: {game.state()['drawn']}")
        away = self.snap(f"{name}-5-away", up=False)
        self.expect(not game.state()["drawn"] and away < off * 1.15 + 2, f"{name}: dark while put away ({away:.1f})")
        game.run("!press ReadyWeapon 0.1", "!wait 3")
        again = self.snap(f"{name}-6-drawn-again")
        self.expect(again > off * 1.25 + 2, f"{name}: lit again when drawn ({again:.1f})")
        self.press(LIGHT)
        last = self.snap(f"{name}-7-off-again")
        self.expect(last < off * 1.15 + 2, f"{name}: L switches it off, nothing stays behind ({last:.1f})")
        self.bright[f"{name}-off"] = off
        return third

    def laser(self, gun):
        name = gun["name"]
        self.take_gun(gun, gun["laser"])
        self.night()
        self.snap(f"{name}-laser-1-on")
        self.press(LASER)
        self.snap(f"{name}-laser-2-hidden")
        self.game.run("!wait 3")
        self.snap(f"{name}-laser-3-still-hidden")
        self.snap(f"{name}-laser-4-hidden-third", "Third")
        self.game.view("First")
        self.press(LASER)
        self.snap(f"{name}-laser-5-back")

    def swap(self, first, second):
        """From one lit gun to another, to an unlit one, and through a save."""
        game, off = self.game, self.bright[f"{first['name']}-off"]
        other = self.take_gun(second, second["light"])
        form = self.take_gun(first, first["light"])
        self.night()
        self.press(LIGHT)
        self.snap("swap-1-first")
        game.run(f"player.equipitem {other}", "!wait 3")
        if not game.state()["drawn"]:
            game.run("!press ReadyWeapon 0.1", "!wait 3")
        lit = self.snap("swap-2-second")
        self.expect(lit > off * 1.25 + 2, f"the light goes on on the next gun ({lit:.1f})")
        game.reload()
        self.night()
        if not game.state()["drawn"]:
            game.run("!press ReadyWeapon 0.1", "!wait 3")
        lit = self.snap("swap-3-after-a-load")
        self.expect(lit > off * 1.25 + 2, f"still on after loading a save ({lit:.1f})")
        game.run(f"player.unequipitem {other}", "!wait 3")
        dark = self.snap("swap-4-no-gun", up=False)
        self.expect(dark < off * 1.15 + 2, f"dark without a gun, so no light stays behind ({dark:.1f})")
        game.run(f"player.equipitem {form}", "!wait 2")

    def play(self, only):
        self.game.run("player.setav health 5000")
        if only:
            with nobody_near(self.game):
                if "probe" in only:
                    self.probe("OUYZXJHVF")
                for gun in GUNS:
                    if gun["name"] in only:
                        self.direction(gun)
            self.log()
            return
        with nobody_near(self.game):
            for gun in GUNS:
                for part in (self.light, self.laser):
                    try:
                        part(gun)
                    except CantTell as error:
                        self.say(f"UNKNOWN {gun['name']}, {part.__name__}: {error}")
            try:
                self.swap(GUNS[0], GUNS[1])
            except (CantTell, KeyError) as error:
                self.say(f"UNKNOWN swap: {error}")
        self.log()

    def log(self):
        self.say("---- GunLights.log")
        self.say(self.game.log("GunLights") or "no log: the plugin didn't load")
        self.say(f"crash logs: {self.game.crashes() or 'none'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as", dest="who", required=True)
    ap.add_argument("--slots", required=True)
    ap.add_argument("--list", dest="changes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--wait", type=float, default=120)
    ap.add_argument("--only", nargs="*", help="probe, and names of guns: only where their light points")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True)
    slots = Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
    slots.changes = read_changes(a.changes)
    claim, granted = slots.claim(a.who, "Gun flashlights and laser switch at night, on three guns", minutes=30, wait=a.wait)
    began = time.time()
    try:
        if problems := slots.start(claim, ROOM):
            raise Trouble("; ".join(problems))
        with slots.state() as (state, _):
            pid = state["games"][str(granted["slots"][0])]["process"][0]
        game = Game(slots, claim, began)
        Test(game, pid, out).play(a.only)
    finally:
        try:
            slots.stop(claim, out / "logs")
        finally:
            slots.release(claim)


if __name__ == "__main__":
    try:
        main()
    except NotNow as error:
        print(f"Not now: {error}", file=sys.stderr)
        sys.exit(2)
