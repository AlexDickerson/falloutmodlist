# Bullet Speed

A bullet flies at the speed of the loaded round, whatever projectile an attachment gives the gun.

Many attachments, mostly suppressors and barrels, replace the gun's projectile to change its flash or tracer. The same projectile then serves everything from .38 to .50, and all of them would fly at one speed. This plugin corrects that when the bullet is fired. Enemies aim for the corrected speed too.

It also corrects the damage of every flying projectile over range. The game counts a hit as up to one frame of flight farther away than it was: at 60 fps up to 15 m for 5.56, which at 20 m could cost a third of the damage, and nearly all of it for flying buckshot. A round that passes through something and flies on keeps the game's distance for that first hit.

It also gives a bullet going past you the sound of the loaded round, a supersonic crack or a plain pass-by, when the projectile has the other one. Rockets, silent projectiles and other sounds are left alone.

## Data

It needs `IronManBallistics.esp`, which isn't in this repository because it holds records of other mods:

- Each ammo record's own projectile has the right speed for that round. That's where the DLL reads it.
- The form list `IronMan_SharedBullets` (`F00`) names the projectiles to correct. Everything else keeps its own speed, so a gauss barrel, plasma or a rocket on an ordinary gun is left alone. Don't rename the file or renumber the list, because the DLL looks it up.

A new gun mod works by itself if its attachments use a listed projectile. If it brings its own shared projectile, add that to the list.

Nothing changes if either projectile is a beam, which hits at once, or if the loaded round is slower than any bullet (13,000 units/s), such as a missile in an underbarrel launcher.

## How it works

Checked in a disassembly of 1.10.163.

- A missile's speed is `record speed * GetWeaponSpeedMult() * speedMult`. `GetWeaponSpeedMult` is virtual (slot `D4`) and returns 1, so the plugin replaces it for missiles. The bullet already carries the loaded round, also after a switch with [ammo-switch](../ammo-switch), and so does each pellet.
- An NPC's aim controller reads the speed from the record instead (ID 410093 + `244`), so that call is corrected as well.
- The step function (ID 627398) adds the whole step to the distance flown before it looks for hits. The plugin wraps the call for a normal flight step (ID 374891 + `C8`) and, if the projectile was stopped, counts only the way to the impact. Damage is worked out later in the same frame.
- Gravity 1.0 in a projectile record is 686.4 units/s², which is real gravity at 70 units per meter.

- The fly-by sound is the record's `activeSoundLoop`, started by a call to ID 713629 from ID 1336114 + `CB3` when a bullet passes within 400 units. The plugin swaps the descriptor in that call. The sound each round should have is read from the round's own projectile, for any projectile, not only the listed ones.

`BulletSpeed.log` in the F4SE log folder has a line the first time each projectile is fired or aimed with each round.
