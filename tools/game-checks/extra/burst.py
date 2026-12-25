"""Burst fire on the MP5, beyond what checks.py looks at: keys pressed in the middle of a burst, pulls in quick succession,
one round left, aiming, third person, and a second gun.

python check.py --file extra/burst.py ..."""
import contextlib
import json

from checks import MODES, MP5, SMG_AMMO, Wrong, check, in_mode, modes_said, mp5, wrong_mode
from session import CantTell

MP5_MW = "mwmpapa5.esp", "000001"       # another gun with the same name, and animations of its own
DELAYS = (0.05, 0.07, 0.09, 0.11, 0.13, 0.15) * 2      # from pulling the trigger to the key: when the shots come isn't known exactly
extra = {"commands": []}       # a fault adds commands here


def adding(*commands):
    @contextlib.contextmanager
    def fault(game, kit):
        extra["commands"] = commands
        try:
            yield
        finally:
            extra["commands"] = []
    return fault


def loaded(answer):
    return json.loads(answer)["gun"]["loaded"]


def enough(game, rounds):
    """Settles the gun, and reloads it if fewer rounds than this are left. The spare magazines run out if the player is in
    combat, which someone in the room can start: they are filled up only after 5 seconds without combat or a shot. So
    everyone else leaves for that long."""
    def reload():
        game.settle()
        if game.state()["gun"]["loaded"] < rounds:
            game.run("!press ReadyWeapon", "!wait 5")
            game.settle()
        return game.state()["gun"]["loaded"] >= rounds

    if reload():
        return
    others = [a["id"] for a in game.actors() if not a["dead"]]
    game.run(*(f"{a}.disable" for a in others), "!wait 8")
    try:
        if not reload():
            raise CantTell(f"the gun has only {game.state()['gun']['loaded']} rounds after a reload, but the check needs {rounds}")
    finally:
        game.run(*(f"{a}.enable" for a in others), "!wait 1")


def during_bursts(game, press, mode="burst", rounds=3, delays=DELAYS):
    """Presses something in the middle of bursts, at different moments. Returns, for each time that came between the first
    and the last shot, the rounds that were fired in all, whether the mode changed, and what was seen around the press.
    A press can change the mode, also a late one that is allowed to, so every burst starts with the gun back in burst."""
    found, all_seen = [], []
    for delay in delays:
        in_mode(game, mode)
        enough(game, 6)
        modes = len(modes_said(game))
        said = game.run("!state", "!press PrimaryAttack 0.05", f"!wait {delay}", "!state", press, "!state", "!wait 1.5", *extra["commands"], "!state")
        start, first, second, end = loaded(said[0]), loaded(said[3]), loaded(said[5]), loaded(said[-1])
        before, after = json.loads(said[3]), json.loads(said[5])
        seen = (f"{before['time'] - json.loads(said[0])['time']:.2f} s: {start - first} fired in state {before['gun_state']}, "
                f"then {start - second} in state {after['gun_state']}, {start - end} in all")
        all_seen.append(seen)
        if start - first >= 1 and start - second < rounds:
            found.append((start - end, len(modes_said(game)) > modes, seen))
    if len(found) < 3:
        raise CantTell(f"only {len(found)} of {len(delays)} presses came in the middle of a burst: {'; '.join(all_seen)}")
    return found


@check("burst-key-during", fault=adding("!press 78", "!wait 0.5"))
def key(game, kit):
    mp5(game)
    in_mode(game, "burst")
    found = during_bursts(game, "!press 78")
    if any(rounds != 3 or changed for rounds, changed, _ in found):
        raise Wrong(f"N in the middle of a burst: rounds fired {[r for r, _, _ in found]}, mode changed {[int(c) for _, c, _ in found]}. It should be 3 each time, with no change. "
                    f"Around each press: {'; '.join(seen for _, _, seen in found)}.")
    return f"N in the middle of a burst did nothing {len(found)} of {len(found)} times, and each burst fired 3."


@check("burst-pull-during", fault=adding("!press PrimaryAttack 0.05", "!wait 1.5"))
def pull(game, kit):
    mp5(game)
    in_mode(game, "burst")
    found = [rounds for rounds, *_ in during_bursts(game, "!press PrimaryAttack 0.05")]
    if set(found) != {3}:
        raise Wrong(f"With a second pull in the middle of a burst, these numbers of rounds were fired: {found}. It should be 3 each time.")
    enough(game, 3)
    if (after := game.shots()) != 3:
        raise Wrong(f"The burst after that fired {after} instead of 3.")
    return f"A second pull in the middle of a burst added nothing {len(found)} of {len(found)} times, and the next burst fired 3."


@check("burst-quick-pulls", fault=wrong_mode("burst", "Full auto"))
def quick(game, kit):
    mp5(game)
    in_mode(game, "burst")
    enough(game, 18)
    said = game.run("!state", *["!press PrimaryAttack 0.1", "!wait 0.6", "!state"] * 5, "!wait 1", "!state")
    left = [loaded(o) for o in (said[0], *said[3:-2:3], said[-1])]
    if left[0] - left[-1] != 15:
        raise Wrong(f"Five pulls, 0.6 s apart, fired {left[0] - left[-1]} rounds instead of 15. Rounds left after each: {left}.")
    return "Five pulls, 0.6 s apart, fired 15 rounds."


@check("burst-one-left", fault=wrong_mode("burst", "Full auto"))
def one(game, kit):
    gun = mp5(game)
    in_mode(game, "semi")
    while (rounds := game.state()["gun"]["loaded"]) % 3 != 1:
        if game.shots() != 1:
            raise CantTell("a single shot didn't take one round")
    in_mode(game, "burst")
    for _ in range(rounds // 3):
        game.shots()
    before = game.state()["gun"]
    if before["loaded"] != 1:
        raise Wrong(f"Bursts from {rounds} rounds should leave 1, but left {before['loaded']}.")
    game.run("!press PrimaryAttack 0.1", "!wait 2")
    game.settle()
    used = before["carried"] - game.state()["gun"]["carried"]
    game.run("!press ReadyWeapon", "!wait 6")
    full, then = game.state()["gun"]["loaded"], game.shots()
    if (used, full, then) != (1, gun["capacity"], 3):
        raise Wrong(f"With 1 round left, a burst used {used}. After R the gun held {full} of {gun['capacity']}, and the next burst fired {then} instead of 3.")
    return "With 1 round left, a burst fires 1. After a reload, the next burst fires 3 again."


@check("burst-aiming", fault=wrong_mode("burst", "Full auto"))
def aiming(game, kit):
    mp5(game)
    in_mode(game, "burst")
    fired = []
    for hold in (0.1, 1.5):
        enough(game, 6)
        said = game.run(f"!press SecondaryAttack {hold + 4}", "!wait 1.5", "!state", f"!press PrimaryAttack {hold}", f"!wait {hold + 1}", "!state", "!wait 2.5")
        before, after = json.loads(said[2]), json.loads(said[5])
        if before["gun_state"] != 6:
            raise CantTell(f"the player wasn't aiming, the gun was in state {before['gun_state']}")
        fired.append(before["gun"]["loaded"] - after["gun"]["loaded"])
    if fired != [3, 3]:
        raise Wrong(f"While aiming, a tap fired {fired[0]} rounds and holding the trigger fired {fired[1]}. Both should be 3.")
    return "While aiming, a tap fires 3 rounds, and so does holding the trigger."


def tap_and_hold(game, where):
    fired = []
    for hold in (0.1, 1.5):
        enough(game, 6)
        fired.append(game.shots(hold))
    if fired != [3, 3]:
        raise Wrong(f"{where}, a tap fired {fired[0]} rounds and holding the trigger fired {fired[1]}. Both should be 3.")
    return f"{where}, a tap fires 3 rounds, and so does holding the trigger."


@check("burst-third-person", fault=wrong_mode("burst", "Full auto"))
def third(game, kit):
    mp5(game)
    in_mode(game, "burst")
    game.view("Third")
    return tap_and_hold(game, "In third person")


@check("burst-other-mp5", fault=wrong_mode("burst", "Full auto"))
def other(game, kit):
    game.hold(game.form(*MP5_MW), game.form(*SMG_AMMO), 600)
    in_mode(game, "burst")
    return tap_and_hold(game, "With the other MP5")


@check("burst-kept", fault=adding("!press 78", "!wait 1"))
def kept(game, kit):
    """The mode belongs to the gun, so it should still be there after another gun was in hand."""
    mp5(game)
    in_mode(game, "burst")
    game.run(*extra["commands"], "!wait 0.1")
    game.hold(game.form(*MP5_MW), game.form(*SMG_AMMO), 600)
    game.hold(game.form(*MP5), game.form(*SMG_AMMO), 600)
    return tap_and_hold(game, "With another gun taken in hand in between")


@check("semi-after-quick-switch", fault=adding("!press 78", "!wait 1"))
def quick_switch(game, kit):
    """N soon after a full auto tap, at different moments. If it switches to semi, each pull after that should fire 1 round."""
    mp5(game)
    wrong, seen, tried = [], [], 0
    for delay in (0.06, 0.09, 0.12, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.7) * 2:
        in_mode(game, "full auto")
        enough(game, 12)
        modes = len(modes_said(game))
        said = game.run("!press PrimaryAttack 0.05", f"!wait {delay}", "!state", "!press 78", "!wait 1.2", *extra["commands"], "!state",
                        *["!press PrimaryAttack 0.05", "!wait 1.2", "!state"] * 3)
        if len(modes_said(game)) == modes:      # it came while the gun fired, so nothing was switched
            continue
        tried += 1
        at, *after = (json.loads(o) for o in said if o.startswith("{"))
        left = [s["gun"]["loaded"] for s in after]
        fired = [a - b for a, b in zip(left, left[1:])]
        seen.append(f"{delay} s, state {at['gun_state']}, {left[0]} loaded: {fired}, automatic {int(after[0]['gun']['automatic'])} then {int(after[-1]['gun']['automatic'])}")
        if fired != [1, 1, 1]:
            wrong.append(delay)
    if tried < 5:
        raise CantTell(f"N switched only {tried} times")
    if wrong:
        raise Wrong(f"After N soon after a full auto tap, single pulls in semi didn't fire 1 round each in {len(wrong)} of {tried} tries. Rounds per pull: {'; '.join(seen)}.")
    return f"After N soon after a full auto tap, every pull in semi fired 1 round, {tried} of {tried} times."


@check("n-soon-after-every-pull", fault=wrong_mode("burst", "Full auto"))       # a tap in full auto fires 1 round, as in semi
def n_every_pull(game, kit):
    """N soon after every pull, going through the modes without putting any of them back. What counts is the mode at the pull."""
    names = {MODES[mode]: rounds for mode, rounds in (("semi", 1), ("burst", 3))}
    mp5(game)
    in_mode(game, "burst")
    already = (game.log("SelectFire") or "").count("held back a second round")
    wrong, seen, counted = 0, [], {rounds: 0 for rounds in names.values()}
    for delay in (0.07, 0.1, 0.13, 0.16, 0.19, 0.22) * 6:
        enough(game, 6)
        mode = modes_said(game)[-1]
        said = game.run("!state", "!press PrimaryAttack 0.05", f"!wait {delay}", "!state", "!press 78", "!state", "!wait 1.5", "!state")
        start, first, _, end = (json.loads(o) for o in said if o.startswith("{"))
        fired = start["gun"]["loaded"] - end["gun"]["loaded"]
        bad = mode in names and fired != names[mode]
        if mode in names:
            counted[names[mode]] += 1
        wrong += bad
        seen.append(f"{'WRONG ' if bad else ''}{mode}, automatic {int(start['gun']['automatic'])}, N after {delay} s in state {first['gun_state']}: {fired}")
    if wrong:
        raise Wrong(f"With N soon after every pull, {wrong} of {sum(counted.values())} pulls in semi or burst fired a wrong number of rounds. In order: {'; '.join(seen)}.")
    held_back = (game.log("SelectFire") or "").count("held back a second round") - already
    if min(counted.values()) < 5:
        raise CantTell(f"too few pulls in semi or burst. In order: {'; '.join(seen)}")
    return (f"With N soon after every pull, {counted[1]} pulls in semi fired 1 round each and {counted[3]} in burst fired 3. "
            f"Select Fire held back a second round {held_back} times.")


@check("semi-quick-pulls", fault=wrong_mode("semi", "3-round burst"))
def semi_quick(game, kit):
    """Every pull counts, also one that comes soon after the one before. At 0.12 s apart, 2 of 40 fired nothing in Select Fire 0.7.0,
    and it hadn't held back anything. So the game itself loses some pulls at that speed, and 0.2 s is the shortest gap here."""
    mp5(game)
    in_mode(game, "semi")
    fired = []
    for gap in (0.2, 0.25, 0.3):
        enough(game, 10)
        said = game.run("!state", *["!press PrimaryAttack 0.05", f"!wait {gap}"] * 8, "!wait 1.5", "!state")
        fired.append(loaded(said[0]) - loaded(said[-1]))
    if fired != [8, 8, 8]:
        raise Wrong(f"Eight pulls in semi, 0.2, 0.25 and 0.3 s apart, fired {fired} rounds instead of 8 each time.")
    return "Eight pulls in semi, 0.2, 0.25 and 0.3 s apart, fired 8 rounds each time."


MODES["burst of 2"] = "2-round burst"
UMP, UMP_AMMO = ("HK_UMP.esp", "000FCE"), ("Fallout4.esm", "01F66A")
UMP_DELAYS = (0.01, 0.02, 0.03, 0.04, 0.05, 0.06) * 2      # the key has to come before its second shot, about 0.1 s after the pull
UMP_BOTH = "HK_UMP.esp", "000FA3"       # its receiver with semi, a burst of 2 and full auto


def ump_with_burst(game):
    ump = game.form(*UMP)
    game.hold(ump, game.form(*UMP_AMMO), 400)
    game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {ump} {game.form(*UMP_BOTH)}', "!wait 1")
    if game.form(*UMP_BOTH) not in game.hold(ump)["parts"]:
        raise CantTell("the receiver didn't go on the UMP")


@check("burst-two", fault=wrong_mode("burst of 2", "Full auto"))
def two(game, kit):
    """A receiver can give the burst another length. The UMP's fires 2."""
    ump_with_burst(game)
    in_mode(game, "burst of 2")
    enough(game, 16)
    tap, held = game.shots(0.1), game.shots(1.5)
    said = game.run("!state", *["!press PrimaryAttack 0.1", "!wait 0.6"] * 5, "!wait 1", "!state")
    quick = loaded(said[0]) - loaded(said[-1])
    if (tap, held, quick) != (2, 2, 10):
        raise Wrong(f"With the UMP in 2-round burst, a tap fired {tap}, holding the trigger {held}, and five quick pulls {quick}. It should be 2, 2 and 10.")
    if game.state()["gun"]["loaded"] % 2 == 0:
        in_mode(game, "semi")
        game.shots()
        in_mode(game, "burst of 2")
    for _ in range(game.state()["gun"]["loaded"] // 2):
        game.shots()
    before = game.state()["gun"]
    if before["loaded"] != 1:
        raise Wrong(f"Bursts of 2 should leave 1 round, but left {before['loaded']}.")
    game.run("!press PrimaryAttack 0.1", "!wait 2")
    game.settle()
    used = before["carried"] - game.state()["gun"]["carried"]
    game.run("!press ReadyWeapon", "!wait 6")
    then = game.shots()
    if (used, then) != (1, 2):
        raise Wrong(f"With 1 round left, a burst of 2 used {used}. After a reload, the next one fired {then}.")
    return "With the UMP in 2-round burst, a tap fires 2, so does holding the trigger, and five quick pulls fire 10. With 1 round left it fires 1, and after a reload 2 again."


@check("burst-two-key-during", fault=adding("!press 78", "!wait 0.5"))
def two_key(game, kit):
    """The UMP fires slower than the MP5, so there is more time between two shots for N to slip in."""
    ump_with_burst(game)
    found = during_bursts(game, "!press 78", "burst of 2", 2, UMP_DELAYS)
    if any(rounds != 2 or changed for rounds, changed, _ in found):
        raise Wrong(f"N in the middle of the UMP's burst: rounds fired {[r for r, _, _ in found]}, mode changed {[int(c) for _, c, _ in found]}. "
                    f"It should be 2 each time, with no change. Around each press: {'; '.join(seen for _, _, seen in found)}.")
    return f"N in the middle of the UMP's burst did nothing {len(found)} of {len(found)} times, and each burst fired 2."
