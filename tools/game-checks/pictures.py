"""Pictures of guns, armor and item previews from one copy of the game, for what a person has to judge. See README.md.

python pictures.py --as "<thread title>" --slots "<game-slots folder>" --series series.json --out pictures\\name

It takes the window of the copy that this call started, and nothing else. It never brings it to the front. Needs Windows and Pillow.
"""
import argparse
import contextlib
import ctypes
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent / "extra"), str(Path(__file__).resolve().parents[1] / "game-slots")]
from checks import JUMPSUIT, ROOM, SHOOTER          # noqa: E402
from game import Cut, NotNow, Slots, Trouble, read_changes             # noqa: E402
from parts_and_reloads import fit, in_hand, only_one            # noqa: E402
from session import MENUS, OPEN, CantTell, Game     # noqa: E402

CLEAR = "Fallout4.esm", "02B52A"        # CommonwealthClear
UP = -50                # degrees: only sky behind the gun
POSES = "hip", "ease", "aimed", "reloaded", "emptied", "reload", "reload_empty", "fire", "empty", "side"
SEVERAL = {"reload": 8, "reload_empty": 8, "fire": 6}      # so many pictures in a row, in slow motion
MOST_BYTES = 300_000
ROW = 8             # wearers in one lineup, which is one turn in the picture queue
VIEWS = {"front": 0, "side": -90, "back": 180}      # degrees a wearer turns from facing the player
FRAMES = {"head": (65, 0), "body": (130, 8)}        # how far the wearer stands, and how far down the player looks
STUDIO = 400, 512       # a spot in the picture room with room for a lineup behind it and the wearer in front, toward x
AIM, SETTLE = 1.2, 0.5      # seconds the aim key is held for a hip picture, and then until it is taken
NOT_FOR_SCREENS = {"qqq", "quitgame", "save", "load", "bat", "setini", "saveini", "refreshini", "setgs", "tfc"}    # these end or outlast the game, or stop the console
SWITCHES = "tcl", "tgm", "tm", "tai", "tcai", "tfow"        # loading a save doesn't put these back
SIDE_AWAY, SIDE_BACK = 48, 32       # where the one who shows the gun from the side stands: so far from the player, and so far back that the gun is in the middle


# ---------------------------------------------------------------- the window
def window_of(pid):
    """The one visible game window of this process. Refuses any other program's windows."""
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32")
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = [w.HWND]
    kind, found = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM), []

    def look(handle, _):
        owner, name = w.DWORD(), ctypes.create_unicode_buffer(64)
        user.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        user.GetClassNameW(handle, name, 64)
        if owner.value == pid and name.value == "Fallout4" and user.IsWindowVisible(handle):
            found.append(handle)
        return True
    user.EnumWindows.argtypes = [kind, w.LPARAM]
    user.EnumWindows(kind(look), 0)
    if len(found) != 1:
        raise CantTell(f"process {pid} has {len(found)} game windows")
    if user.IsIconic(found[0]):
        raise CantTell("the game's window is minimized")
    return found[0]


def take(pid):
    """What the game draws in that window, also behind other windows."""
    from ctypes import wintypes as w
    from PIL import Image
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f, result, *arguments in (
            (user.GetDC, w.HDC, w.HWND), (user.ReleaseDC, ctypes.c_int, w.HWND, w.HDC), (user.PrintWindow, w.BOOL, w.HWND, w.HDC, w.UINT),
            (user.GetClientRect, w.BOOL, w.HWND, ctypes.POINTER(w.RECT)), (gdi.CreateCompatibleDC, w.HDC, w.HDC),
            (gdi.CreateCompatibleBitmap, w.HBITMAP, w.HDC, ctypes.c_int, ctypes.c_int), (gdi.SelectObject, w.HGDIOBJ, w.HDC, w.HGDIOBJ),
            (gdi.DeleteObject, w.BOOL, w.HGDIOBJ), (gdi.DeleteDC, w.BOOL, w.HDC),
            (gdi.GetDIBits, ctypes.c_int, w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT)):
        f.restype, f.argtypes = result, arguments
    user.SetProcessDPIAware()
    window, size = window_of(pid), w.RECT()
    user.GetClientRect(window, ctypes.byref(size))
    wide, high = size.right, size.bottom
    screen = user.GetDC(window)
    memory, bitmap = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, wide, high)
    old = gdi.SelectObject(memory, bitmap)
    try:
        if not user.PrintWindow(window, memory, 3):         # 1: without the frame, 2: also what DirectX draws
            raise CantTell("Windows didn't draw the window")
        gdi.SelectObject(memory, old)
        header, bits = (ctypes.c_uint32 * 10)(40, wide, -high & 0xFFFFFFFF, 1 | 32 << 16), ctypes.create_string_buffer(wide * high * 4)
        gdi.GetDIBits(memory, bitmap, 0, high, bits, ctypes.byref(header), 0)
        return Image.frombuffer("RGB", (wide, high), bits, "raw", "BGRX", 0, 1).copy()
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(window, screen)


def press(pid, code):
    """A key for our own panels, which read the window's messages and not what the console's !press gives to the game."""
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32")
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    window = window_of(pid)
    scan = user.MapVirtualKeyW(code, 0) << 16 | (1 << 24 if code in (37, 38, 39, 40) else 0)
    user.PostMessageW(window, 0x100, code, 1 | scan)
    time.sleep(0.1)
    user.PostMessageW(window, 0x101, code, 1 | scan | 0xC0000000)
    time.sleep(0.3)


def steady(pid, seconds=4):
    """Waits until two pictures in a row are nearly the same. Returns the last one and how much it still moved."""
    from PIL import ImageChops, ImageStat
    end, last, moved = time.time() + seconds, take(pid), 0
    while time.time() < end:
        time.sleep(0.3)
        now = take(pid)
        moved, last = ImageStat.Stat(ImageChops.difference(now, last).convert("L")).mean[0], now
        if moved < 0.6:
            break
    return last, moved


def save(image, path):
    for quality in range(92, 40, -6):
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality, subsampling=0)
        if out.tell() <= MOST_BYTES:
            break
    path.write_bytes(out.getvalue())


# ---------------------------------------------------------------- the series
def file_name(entry, pose):
    return "--".join(re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-") for text in (entry["item"], entry["subject"], pose)) + ".jpg"


def check_screen(entry):
    lists = entry["screen"], entry.get("after", [])
    if not all(isinstance(each, list) and all(isinstance(c, str) and c.strip() and "\n" not in c for c in each) for each in lists):
        raise ValueError(f"{entry['subject']}: screen and after are lists of commands")
    commands = [c.strip().lower() for each in lists for c in each]
    if extra := set(entry) & {"parts", "without", "wear", "poses"}:
        raise ValueError(f"{entry['subject']}: {', '.join(sorted(extra))} is for guns; a screen has only commands")
    if refused := {c.split()[0] for c in commands} & NOT_FOR_SCREENS:
        raise ValueError(f"{entry['subject']}: {', '.join(sorted(refused))} isn't allowed in a screen")
    if sum(float(c.split()[1]) for c in commands if c.startswith("!wait ")) > 60:
        raise ValueError(f"{entry['subject']}: it waits for more than a minute")
    if wrong := [c for c in commands if c.startswith("!key") and not re.fullmatch(r"!key \d{1,3}", c)]:
        raise ValueError(f"{entry['subject']}: {wrong[0]} should be !key and the number of a key")
    if left_on := [w for w in SWITCHES if commands.count(w) % 2]:
        raise ValueError(f"{entry['subject']}: {', '.join(left_on)} has to be switched back in after")
    if not re.fullmatch(r"\w+", entry.get("visit", "x")):
        raise ValueError(f"{entry['subject']}: visit is the name of a cell")
    if entry.get("opens", "x") is not True and not re.fullmatch(r"\w+", str(entry.get("opens", "x"))):
        raise ValueError(f"{entry['subject']}: opens is the name of a menu, or true for anything that pauses the game")


def check_lineup(entry):
    subject, members = entry["subject"], entry["lineup"]
    if extra := set(entry) - {"item", "subject", "lineup", "views", "frame"}:
        raise ValueError(f"{subject}: {', '.join(sorted(extra))} doesn't go with a lineup")
    if not isinstance(members, list) or not 1 <= len(members) <= ROW:
        raise ValueError(f"{subject}: a lineup has 1 to {ROW} wearers; make another entry for more")
    for member in members:
        if not isinstance(member, dict) or set(member) - {"subject", "wear", "parts"} or not member.get("subject") or not member.get("wear"):
            raise ValueError(f"{subject}: each wearer has a subject, wear, and maybe parts")
    views = entry.get("views", ["front"])
    if not views or set(views) - set(VIEWS):
        raise ValueError(f"{subject}: views are {', '.join(VIEWS)}")
    if entry.get("frame", "body") not in FRAMES:
        raise ValueError(f"{subject}: frame is {' or '.join(FRAMES)}")


def lineup_names(entry, member):
    return [file_name(entry, f"{member['subject']}-{view}") for view in entry.get("views", ["front"])]


def read_series(series):
    """Refuses what it doesn't know, before a game is started for it."""
    names = []
    for entry in series:
        if "lineup" in entry:
            check_lineup(entry)
            names += [name for member in entry["lineup"] for name in lineup_names(entry, member)]
            continue
        if unknown := set(entry) - {"item", "subject", "gun", "parts", "without", "wear", "poses", "preview", "screen", "after", "visit", "opens"}:
            raise ValueError(f"{entry.get('subject')}: unknown {', '.join(sorted(unknown))}")
        if sum(kind in entry for kind in ("gun", "preview", "screen")) != 1:
            raise ValueError(f"{entry['subject']}: it needs either a gun, a preview, a screen or a lineup")
        if "screen" in entry:
            check_screen(entry)
        if unknown := set(entry.get("poses", ())) - set(POSES):
            raise ValueError(f"{entry['subject']}: unknown pose {', '.join(sorted(unknown))}")
        if "side" in entry.get("poses", ())[:-1]:
            raise ValueError(f"{entry['subject']}: side has to be the last pose, because it gives the gun away")
        for pose in entry.get("poses", ["hip"] if "gun" in entry else ["preview"] if "preview" in entry else ["screen"]):
            names += [file_name(entry, f"{pose}-{n + 1}") for n in range(SEVERAL[pose])] if pose in SEVERAL else [file_name(entry, pose)]
    if double := {n for n in names if names.count(n) > 1}:
        raise ValueError(f"two pictures would be called {', '.join(sorted(double))}")
    return names


class Studio:
    def __init__(self, game, pid, out, say):
        self.game, self.pid, self.out, self.say, self.weather = game, pid, out, say, game.form(*CLEAR)

    def snap(self, entry, pose, about="", seconds=4):
        image, moved = steady(self.pid, seconds)
        save(image, self.out / file_name(entry, pose))
        self.say(f"{file_name(entry, pose)}: {about}{', still moving' if moved >= 0.6 else ''}")

    def take(self, entry):
        """Everything that this entry asks for."""
        (self.gun if "gun" in entry else self.preview if "preview" in entry else self.lineup if "lineup" in entry else self.screen)(entry)

    def lineup(self, entry):
        """Several wearers, dressed behind the camera, who then step in front of it in turn. So the waits for dressing and
        loading don't come between the pictures. The start save is loaded after it."""
        game, (distance, pitch) = self.game, FRAMES[entry.get("frame", "body")]
        game.ready(OPEN)
        self.picture_room()
        x, y = game.state()["place"][:2]
        game.run("player.unequipall", "!wait 1")
        if game.state()["drawn"]:       # or the player's arms and gun are in front
            game.run("!press ReadyWeapon 1.5", "!wait 2")
        game.run(f"fw {self.weather}", "set gamehour to 12", "set timescale to 0.1",
                 *(f"{a['id']}.disable" for a in game.actors()))
        ready, wrong = [], []
        game.run("tcai", "tm")      # switches, so put back below: loading a save doesn't
        try:
            for i, member in enumerate(entry["lineup"]):
                game.slots.renew(game.claim, 20)
                park = f"setpos x {x - 250}", f"setpos y {y - 280 + 80 * i}"
                try:
                    who = self.newcomer()
                    game.run(*(f"{who}.{c}" for c in park))
                    self.dress(who, member)
                    game.run(f"{who}.tai", *(f"{who}.{c}" for c in park))     # only now: with its AI off, nobody puts things on
                    ready.append((who, member))
                except CantTell as error:
                    wrong.append(f"{member['subject']}: {error}")
            for who, member in ready:
                game.slots.renew(game.claim, 20)
                for view, name in zip(entry.get("views", ["front"]), lineup_names(entry, member)):
                    game.run(f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 90", f"player.setangle x {pitch}",
                             f"{who}.setpos x {x + distance}", f"{who}.setpos y {y}", f"{who}.setangle z {(250 + VIEWS[view]) % 360}", "!wait 0.8")
                    if game.state().get("camera") == "idle":
                        game.view("First")
                    image, moved = steady(self.pid, 2)
                    save(image, self.out / name)
                    self.say(f"{name}: {member['subject']}, {view}{', still moving' if moved >= 0.6 else ''}")
                game.run(f"{who}.setpos x {x - 250}")
        finally:
            game.run("tm", "tcai")
            game.back()
        if wrong:
            raise CantTell("; ".join(wrong))

    def picture_room(self):
        """Into the empty room of GearTestStudio.esp, where there is nobody to disable and nothing to stand in.
        In a game without that plugin, the pictures are taken where the player is."""
        try:
            self.game.form("GearTestStudio.esp", "800")
        except CantTell:
            return self.say("no picture room in this game, so the pictures are taken in the test room")
        self.visit("IronManPictureRoom")
        self.game.run(f"player.setpos x {STUDIO[0]}", f"player.setpos y {STUDIO[1]}", "!wait 0.7")

    def newcomer(self):
        before = {a["id"] for a in self.game.actors()}
        self.game.run(f"player.placeatme {self.game.form(*SHOOTER)} 1", "!wait 1.5")
        new = [a["id"] for a in self.game.actors() if a["id"] not in before]
        if len(new) != 1:
            raise CantTell("nobody appeared who could wear it")
        self.game.run(f"{new[0]}.setav health 5000")
        return new[0]

    def dress(self, who, member):
        """Over the jumpsuit. Each item is made on the player, gets the parts if it is the first, and is handed over."""
        game, worn = self.game, []
        game.run(f"{who}.removeallitems", "!wait 0.5")
        for n, item in enumerate([JUMPSUIT, *member["wear"]]):
            form = game.form(*item)
            game.run(f"player.removeitem {form} 99", f"player.additem {form} 1", "!wait 0.5")
            for part in member.get("parts", []) if n == 1 else []:
                game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {form} {game.form(*part)}', "!wait 0.7")
            game.run(f'player.cf "ObjectReference.RemoveItem" {form} 1 1 {who}', "!wait 0.7", f"{who}.equipitem {form}", "!wait 1")
            worn.append(form)
        if not game.number(f"{who}.getequipped {worn[-1]}"):
            raise CantTell("the last item of wear wasn't put on")

    def screen(self, entry):
        """Whatever is on the screen after these commands. The start save is loaded after it, because they can change anything."""
        game = self.game
        self.light()
        game.run("player.setangle x 0")
        # {plugin.esp:000001} stands for a form, because the first digits of its number change with the load order.
        first, after = ([re.sub(r"\{([^{}:]+):([0-9A-Fa-f]+)\}", lambda m: game.form(m[1], m[2]), c) for c in entry.get(key, [])] for key in ("screen", "after"))
        try:
            if "visit" in entry:
                self.visit(entry["visit"])
            for command in first:
                if command.startswith("!key"):
                    press(self.pid, int(command.split()[1]))
                    continue
                for answer in game.run(command):
                    if answer and not command.startswith("!"):
                        self.say(f"{file_name(entry, 'screen')}: {command} answered {answer.strip()[:200]}")
            s = game.state()
            menus, opens = ', '.join(sorted(set(s['menus']) - MENUS)) or 'none', entry.get("opens")
            if opens is True and not s["paused"] or isinstance(opens, str) and opens not in s["menus"]:
                raise CantTell(f"{'no menu or panel' if opens is True else opens} {'opened' if opens is True else 'did not open'}; open menus: {menus}")
            self.snap(entry, "screen", f"{'paused' if s['paused'] else 'running'}, menus {menus}")
        finally:
            for command in after:
                press(self.pid, int(command.split()[1])) if command.startswith("!key") else game.run(command)
            game.run("sgtm 1")
            for menu in set(game.state()["menus"]) - MENUS:
                game.run(f'cgf "UI.CloseMenu" "{menu}"', "!wait 1")
            if game.state()["paused"]:      # our own panels aren't menus of the game
                press(self.pid, 27)
                game.run("!wait 1")
            game.back()

    def visit(self, cell):
        """Goes to another place and waits until it is loaded."""
        game, here = self.game, self.game.state()["cell"]
        game.run(f"coc {cell}")
        for _ in range(45):
            game.slots.sleep(2)
            try:
                s = game.state()
            except (CantTell, ValueError):      # refused while it loads
                continue
            if s["cell"] != here and not s["paused"] and "LoadingMenu" not in s["menus"]:
                game.run("!wait 3")
                return
        raise CantTell(f"the player didn't get to {cell}")

    def light(self):
        """Noon under a clear sky, at the same spot, looking at the sky."""
        self.game.ready(OPEN)
        self.game.run(f"fw {self.weather}", "set gamehour to 12", f"player.setangle x {UP}", "!wait 1.5")

    def wear(self, forms):
        self.game.run("player.unequipall", "!wait 0.5")
        for item in [JUMPSUIT, *forms]:
            form = self.game.form(*item)
            if self.game.number(f"player.getitemcount {form}") < 1:
                self.game.run(f"player.additem {form} 1", "!wait 0.3")
            self.game.run(f"player.equipitem {form}", "!wait 1")
        last = self.game.form(*[JUMPSUIT, *forms][-1])
        if not self.game.number(f"player.getequipped {last}"):
            raise CantTell(f"the player doesn't put on {last}")

    def gun(self, entry):
        game, form = self.game, self.game.form(*entry["gun"])
        game.run("player.removeallitems", "!wait 0.7")     # or a message says that you carry too much
        self.wear(entry.get("wear", []))
        unwanted = {game.form(*part) for part in entry.get("without", [])}
        for _ in range(8):      # each new one has other attachments
            only_one(game, form)
            if not unwanted & set(in_hand(game, form)["parts"]):
                break
        else:
            raise CantTell(f"eight of them in a row had one of {unwanted}")
        for part in entry.get("parts", []):
            fit(game, form, game.form(*part))
        held = in_hand(game, form)
        game.hold(form, held["ammo"], max(100, held["capacity"]))      # hold() wants a full magazine
        parts = f"{held['name']}, parts {' '.join(held['parts'])}"
        for pose in entry.get("poses", ["hip"]):
            self.light()
            if pose == "hip":
                self.hip(entry, parts)
                continue
            if pose in ("reloaded", "emptied"):     # aimed as well, but after a reload with rounds left, or of an empty gun
                self.use_up(entry, all=pose == "emptied")
                self.light()
            elif pose not in ("ease", "aimed"):
                getattr(self, pose)(entry, form, held["ammo"], parts)
                continue
            if pose == "ease":          # a few seconds without a key
                game.run("!wait 6")
            wanted = 2 if pose == "ease" else 6
            for _ in range(4):
                game.view("First")      # the game leaves it by itself now and then
                if pose != "ease":
                    game.run("!press SecondaryAttack 9", "!wait 2.5")
                state = game.state()["gun_state"]
                if state == wanted:
                    break
                game.run("!wait 8")
            else:
                raise CantTell(f"{file_name(entry, pose)}: the gun state was {state} and not {wanted}")
            self.snap(entry, pose, f"gun state {state}, {parts}", 2)
            if wanted == 6:
                if (state := game.state()["gun_state"]) != 6:
                    (self.out / file_name(entry, pose)).unlink()
                    raise CantTell(f"{file_name(entry, pose)} may be too late: right after it the gun state was {state}")
                game.run("!wait 7")

    def hip(self, entry, parts):
        """Half a second after the aim key is let go, when the gun is where it is as you walk and fire. It must not be much later:
        about 3.3 s after the key, the game lowers the gun by itself. So it takes one picture at once and waits for nothing."""
        game = self.game
        for _ in range(4):
            game.view("First")      # the game leaves it by itself now and then
            game.run(f"!press SecondaryAttack {AIM}", f"!wait {AIM + SETTLE}")
            image = take(self.pid)
            # Asked after the picture: the state changes as the lowering starts, so a gun that is still up now was up then.
            state = game.state()["gun_state"]
            if state == 0:
                save(image, self.out / file_name(entry, "hip"))
                self.say(f"{file_name(entry, 'hip')}: gun state 0, {parts}")
                return
            game.run("!wait 8")
        raise CantTell(f"{file_name(entry, 'hip')}: right after the picture the gun state was {state} and not 0")

    def row(self, entry, pose, frames, about):
        """Saves so many of these pictures, evenly spread."""
        count = SEVERAL[pose]
        if len(frames) < count:
            raise CantTell(f"{entry['subject']}, {pose}: only {len(frames)} pictures in that time")
        for n in range(count):
            save(frames[round(n * (len(frames) - 1) / (count - 1))], self.out / file_name(entry, f"{pose}-{n + 1}"))
        self.say(f"{file_name(entry, pose)}: {count} of {len(frames)} pictures, {about}")

    @contextlib.contextmanager
    def slowly(self, speed):
        self.game.run(f"sgtm {speed}")
        try:
            yield
        finally:
            self.game.run("sgtm 1", "!wait 1")
            self.game.settle()

    def reload(self, entry, form, ammo, parts):
        """With rounds left."""
        self.game.view("First")
        if self.game.shots(0.1) < 1:
            raise CantTell(f"{entry['subject']} doesn't fire")
        self.game.settle()
        self.film_reload(entry, "reload", parts)

    def reload_empty(self, entry, form, ammo, parts):
        """After the last round. Many guns have another animation for it."""
        self.game.hold(form, ammo, 100)
        self.shoot_empty(entry)
        self.light()
        self.film_reload(entry, "reload_empty", parts)

    def film_reload(self, entry, pose, parts):
        """From the first moment of the reload to the last."""
        game, frames = self.game, []
        with self.slowly(0.1):
            game.run("!press ReadyWeapon 0.1")
            end = time.time() + 90
            while time.time() < end:
                reloading = game.state()["gun_state"] == 4
                if frames and not reloading:
                    break
                if reloading:
                    frames.append(take(self.pid))
        self.row(entry, pose, frames, parts)

    def fire(self, entry, form, ammo, parts):
        """The first fifth of a second after the trigger."""
        game, frames = self.game, []
        game.hold(form, ammo, 100)
        game.view("First")
        game.settle()
        before = game.state()["gun"]["loaded"]
        with self.slowly(0.05):
            game.run("!press PrimaryAttack 0.1")
            end = time.time() + 4
            while time.time() < end:
                frames.append(take(self.pid))
                time.sleep(0.1)
        if game.state()["gun"]["loaded"] >= before:
            raise CantTell(f"{entry['subject']} didn't fire in slow motion")
        self.row(entry, "fire", frames, parts)

    def empty(self, entry, form, ammo, parts):
        """After the last round, which leaves the slide of many pistols back."""
        game = self.game
        game.hold(form, ammo, 100)
        self.shoot_empty(entry)
        game.run(f"fw {self.weather}", "set gamehour to 12", "!wait 1.5")       # after many shots the picture is pale
        self.snap(entry, "empty", parts, 2)
        game.run("!press ReadyWeapon", "!wait 6")

    def shoot_empty(self, entry):
        game = self.game
        game.view("First")
        for _ in range(120):
            if game.state()["gun"]["loaded"] == 0:
                break
            game.shots(0.1)
        else:
            raise CantTell(f"{entry['subject']} never was empty")
        game.settle()

    def use_up(self, entry, all):
        """Fires one round, or all of them, and reloads."""
        game = self.game
        if all:
            self.shoot_empty(entry)
        elif game.shots(0.1) < 1:
            raise CantTell(f"{entry['subject']} doesn't fire")
        game.run("!wait 6")         # until five seconds after the shot, the reload is another one
        left = game.state()["gun"]["loaded"]
        game.run("!press ReadyWeapon", "!wait 6")
        if (now := game.state()["gun"]["loaded"]) <= left:
            raise CantTell(f"{entry['subject']} didn't reload, and holds {now} rounds")
        game.settle()

    def side(self, entry, form, ammo, parts):
        """Someone else holds this very gun and stands with their side to the player. The free camera is no use here: while it
        is on, the game takes no more commands."""
        game, base = self.game, self.game.form(*SHOOTER)
        game.ready(OPEN)
        before = [a["id"] for a in game.actors()]
        game.run("tcai", *(f"{a}.disable" for a in before), f"player.placeatme {base} 1", "!wait 1", "player.modav health 20000")
        new = [a["id"] for a in game.actors() if a["id"] not in before and a["base"] == base]
        try:
            if not new:
                raise CantTell("nobody appeared who could hold the gun")
            who = new[0]
            game.run(f"{who}.removeallitems", f"{who}.additem {ammo} 100", f'player.cf "ObjectReference.RemoveItem" {form} 1 1 {who}', "!wait 1", f"{who}.equipitem {form}", "!wait 1")
            if game.number(f"{who}.getitemcount {form}") < 1:
                raise CantTell("the gun wasn't handed over")
            x, y = game.state()["place"][:2]
            game.run(f"{who}.setpos x {x + SIDE_AWAY}", f"{who}.setpos y {y}", f"{who}.setangle z 270", "tcai", f"{who}.startcombat player", "!wait 2.5", f"{who}.tai", "tcai",
                     f"{who}.setpos x {x + SIDE_AWAY}", f"{who}.setpos y {y - SIDE_BACK}", f"{who}.setangle z 0", f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 90", "player.setangle x 0", "!wait 1.5")
            self.snap(entry, "side", parts, 2)
        finally:
            game.run(*(f"{n}.disable" for n in new), *(f"{a}.enable" for a in before), "tcai", "player.modav health -20000", "player.resethealth", "!wait 2")

    @contextlib.contextmanager
    def shelf(self):
        """Someone whose pockets serve as the container for previews. Nobody fights meanwhile."""
        game, base = self.game, self.game.form(*SHOOTER)
        game.ready(OPEN)
        before = {a["id"] for a in game.actors()}
        game.run("tcai", f"player.placeatme {base} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in before and a["base"] == base]
        try:
            if not new:
                raise CantTell("nobody appeared who could hold the item")
            game.run(f"{new[0]}.stopcombat")
            yield new[0]
        finally:
            game.run("tcai", *(f"{n}.disable" for n in new))

    def preview(self, entry):
        game = self.game
        with self.shelf() as holder:
            self.light()
            game.run("player.removeallitems", f"{holder}.removeallitems", "!wait 0.7", f"{holder}.additem {game.form(*entry['preview'])} 1", "!wait 0.7", f"{holder}.openactorcontainer 1", "!wait 3")
            try:
                if "ContainerMenu" not in game.state()["menus"]:
                    raise CantTell("the container didn't open")
                # Only now, because the item is selected by itself if the player has nothing. Then until the messages are gone.
                self.wear(entry.get("wear", []))
                game.run("!press 38:Up", "!wait 7")
                self.snap(entry, "preview", "in a container")
            finally:
                game.run('cgf "UI.CloseMenu" "ContainerMenu"', "!wait 1.5")


def play(slots, series, out, who, wait=0, say=print, clock=time.time):
    """Takes the series in one copy. Returns the names of the pictures that are missing."""
    from picture_queue import hand_over     # which imports this file
    names = read_series(series)
    out.mkdir(parents=True)
    notes = []

    def note(text):
        say(text)
        notes.append(text)
        (out / "notes.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
    left = list(series)
    what = f"pictures: {', '.join(e['subject'] for e in series)[:80]}"
    while left:
        done = False
        claim, granted = slots.claim(who, what, minutes=30, wait=wait, steps=True, why_pc="pictures")
        began = clock()
        try:
            note(f"Build {slots.installed()['version']}")
            if problems := slots.start(claim, ROOM):
                raise Trouble("; ".join(problems))
            with slots.state() as (state, _):
                pid = state["games"][str(granted["slots"][0])]["process"][0]       # the copy that this claim started
            game = Game(slots, claim, began)
            game.reload(base=True)
            studio = Studio(game, pid, out, note)
            while left:
                entry = left.pop(0)
                slots.renew(claim, 20)
                try:
                    studio.take(entry)
                except CantTell as error:
                    note(f"{entry['item']}, {entry['subject']}: no picture, {error}")
                except Cut:
                    left.insert(0, entry)       # it is taken again in the next game
                    raise
                if left and (by := slots.pc_wanted(claim)):
                    note(f"{by} waits for the whole PC, so this game is closed. The rest follows after that.")
                    break
            done = not left
        except Cut as error:        # such as a gap before an install that closed: claim again for the rest
            note(f"{error}")
        finally:
            if not (done and hand_over(slots, claim, began, say=say)):
                with contextlib.suppress(Cut):     # an ended claim has nothing left to stop
                    try:
                        slots.stop(claim)
                    finally:
                        slots.release(claim)
    return [n for n in names if not (out / n).exists()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as", dest="who", required=True, help="the thread's title, for the claim")
    ap.add_argument("--slots", required=True, help="the game-slots folder with config.json and the shared state")
    ap.add_argument("--series", required=True, help="a JSON list of what to take, see README.md")
    ap.add_argument("--out", required=True, help="a new folder")
    ap.add_argument("--list", dest="changes", help="a .json file with changes to the mod list, only for this copy; see tools/game-slots/README.md")
    ap.add_argument("--wait", type=float, default=120, help="minutes to queue for a free copy of the game, 120 if left out")
    a = ap.parse_args(argv)
    if Path(a.out).exists():
        ap.error(f"{a.out} already exists")
    series = json.loads(Path(a.series).read_text(encoding="utf-8"))
    try:
        read_series(series)
    except (ValueError, KeyError) as error:
        ap.error(str(error))
    slots = Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
    try:
        slots.changes = read_changes(a.changes)
    except Trouble as error:
        ap.error(str(error))
    missing = play(slots, series, Path(a.out), a.who, a.wait)
    print(f"Missing: {', '.join(missing)}" if missing else "All pictures are there.")
    return 3 if missing else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except NotNow as error:
        print(f"Not now: {error}", file=sys.stderr)
        sys.exit(2)
