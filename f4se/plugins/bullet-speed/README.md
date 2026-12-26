# Bullet Speed

A bullet flies at the speed of the loaded round, whatever projectile an attachment gives the gun.

Many attachments, mostly suppressors and barrels, replace the gun's projectile to change its flash or tracer. The same projectile then serves everything from .38 to .50, and all of them would fly at one speed. This plugin corrects that when the bullet is fired. Enemies aim for the corrected speed too.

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
- Gravity 1.0 in a projectile record is 686.4 units/s², which is real gravity at 70 units per meter.

`BulletSpeed.log` in the F4SE log folder has a line the first time each projectile is fired or aimed with each round.
