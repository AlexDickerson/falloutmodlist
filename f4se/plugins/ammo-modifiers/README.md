# Ammo Modifiers

Lets a type of ammo change how much armor counts, without changing its raw damage. It needs [Damage Threshold](../damage-threshold), which does the subtraction and asks this plugin about each gunshot.

## Values

Ammo is sorted into tiers. A tier has one value, the armor pierce: how much of the target's armor the round ignores. It is a flat amount, not a share.

`damage = shot - max(0, threshold - pierce)`, but at least 5% of the shot.

- The threshold includes the target's own resistance, so piercing also works on creatures and robots.
- The pierce applies to the player and NPCs alike, and to each kind of damage in a shot separately.
- Each pellet of a shotgun meets the armor on its own, so the pierce counts for every pellet.
- Raw damage stays in the ammo record.
- A round keeps its own pierce if the gun switches ammo while it is in flight.
- Ammo that is in no tier behaves as before.

## Edit in xEdit

Open `AmmoModifiers.esp`. Don't rename the file or renumber `IronMan_AmmoTiers` (`800`), because the DLL looks it up.

Each tier is a form list. Its first entry is a global, the armor pierce. Every entry after it is an ammo record. Ammo records themselves aren't changed, so this doesn't conflict with other ammo edits. Put each ammo in one tier only.

To add a tier, create a global and a form list, then add that list to `IronMan_AmmoTiers`.

The ESP now has one tier, `IronMan_TierAP`, with the 5.56 AP test round from `AmmoSwitch.esp`. Its pierce of 25 is a placeholder.

## Tune in the game

`set IronMan_TierAP_ArmorPierce to 40` changes it at once. Loading a save puts the value from the ESP back, so later ESP edits always take effect.

## If something is missing

Without Damage Threshold, or with a version that is too old, no ammo pierces armor and the game runs as before. `AmmoModifiers.log` in the F4SE log folder says so. It also lists each tier with its pierce and number of ammo types.

While `bApplyRule` is 0 in Damage Threshold, the pierce is only logged.

Needs `AmmoSwitch.esp`, which owns the test round.
