# Slide Lock

The slide or bolt of an empty gun stays back until the gun is reloaded.

- The last shot throws the slide back and it stays there: at the hip, aimed, walking, and while the gun is put away and drawn again. A gun taken in hand empty has it back at once.
- The empty reload of these guns already shows the slide locked, so holding it back joins the two.
- An open bolt gun (M1944 Hyde, M3 Grease Gun and others) is the other way round: its bolt rests back, and stays forward after the last shot until the reload pulls it back.
- Where the open slide would show a round that is still modelled in the empty magazine, the plugin hides it until the reload.
- Only guns in `Data\F4SE\Plugins\IronMan_SlideLock.txt` do this. It is made by [tools/slide-lock](../../../tools/slide-lock) from each gun's own reload animation. Remove a line, or put `#` in front, to leave a gun alone.
- Only the player's first person view. Third person, NPCs and power armor are unchanged.

For slide and bolt rules it moves the bone of the slide or bolt (`WeaponBolt`), and that of a charging handle that stays back with it (`WeaponExtra1` to `3`), after the game has worked it out. No animation file, gun record or script is changed, and rounds, damage and reload times aren't touched. Without the list, nothing is hooked.

`SlideLock.log` says when a slide locks and when it is released.

## Hammers

The Model 94, Super Redhawk and The Gambler hold WeaponExtra1 forward when empty. Both Model 94 records hand off to the empty reload at 0.15 seconds, before the lever opens. The revolvers hand off at 0.35 seconds, after the blend into the forward pose. The reload then cocks the hammer itself. An interrupted reload that leaves the gun empty returns to the forward hold. Loaded guns follow their animations.

Other guns use the same rule with their own bone and time in the list. The Model 1895 also needs the position of WeaponExtra3. The shotgun revolvers rotate WeaponBolt. The GP100 and Killing Joke require the single-action frame. Only the reload clip takes over at the listed time, so a fading idle clip cannot pull the hammer back.

## Limits

- A gun whose empty reload starts with the slide closed isn't on the list, even if the real one locks (Desert Eagle, FN FAL). The hand would reach for a slide that isn't there.
- The Colt M1928A1 Thompson holds forward only with the 50-round drum and either vertical grip. Its FDrum reload already starts forward and pulls back at 0.83 s. The horizontal grip and builds without a grip use SDrum, which never pulls back. Those builds and both stick magazines keep their original poses.
- The place comes from the gun's standard reload. A larger magazine with a reload of its own that starts with the slide closed would let it jump forward as that reload begins.
