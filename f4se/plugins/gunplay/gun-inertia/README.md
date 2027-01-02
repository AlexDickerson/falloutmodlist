# Gun Inertia

The gun in hand lags behind the player's movements and settles again. It is meant to replace the inertia of [Uneducated Shooter](https://www.nexusmods.com/fallout4/mods/56789); don't use both.

- **Turning** leaves the muzzle behind, up to 6 degrees for a rifle, and tips the gun a little.
- **Strafing** shifts and tips it, **starting to run, sprinting and stopping** push it back or forward for a moment, and **jumping, landing and drawing** give it a kick. Stairs do nothing.
- **Crawling** (with [Prone](../../prone)): while you move on your belly with a gun up, the arms bend with the elbows out and pull in turn, and the right hand carries the gun level on its side, ejection port up, muzzle 45 degrees to the left. The left hand is a fist, palm down. The view rolls and shifts over to the pulling elbow (its own slider). Aiming, firing, reloading or stopping brings the gun back. Its own slider; it also works with the inertia switched off.
- **Aiming** leaves 20% of all that. The gun then turns around the place the player looks from, which the game sets for each gun and sight, so the front and rear sight stay in line.
- **Heavy guns** lag more and settle later.
- Only the player's first person view, on foot and in power armor. Nothing happens in VATS, with the Pip-Boy up, or without a gun in hand. A gun that nobody moves is exactly where its animation, or the list below, has it.

It also takes the place of [Gun Mover](https://www.nexusmods.com/fallout4/mods/92454): `F4SE/Plugins/IronMan_HipPlaces.txt` moves and turns chosen guns at the hip, by gun or by attachment. Aimed, they are where their animation has them. This also works with the inertia switched off. Today only the Mossberg 590 is in it, held lower while it has a sight on it. The log names the place of the gun in hand.

No leaning, sprinting, sliding or reload features. Aim, spread, recoil and the camera aren't touched.

The sliders are in MCM under Gun Inertia. Changes apply when the pause menu closes, and `GunInertia.log` then lists them. The numbers behind the 100% are first guesses.

`fHold` under `[Test]` holds the gun that many degrees to the left. Only the game checks use it, to see whether shots still go to the middle of the screen.

## How it works

The player's update measures turning and movement and feeds springs (`Motion.h`), which give the same motion at any frame rate. `Hip.h` adds the place at the hip. After the game has made the pose of an animation, the chest is moved by what the springs say (`Body.h`). Both arms and the gun hang on the chest; the camera hangs on the root and stays. Every animation is moved around the same point, so blending between them isn't disturbed. If a skeleton isn't built that way, the log says so and its gun is left alone.

The idea came up in a review of FP Gunplay Overhaul (Nexus 105089). The code and the numbers here are our own.
