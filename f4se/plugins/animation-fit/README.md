# Animation Fit

Test plugin. Lets a gun use the first person animations of another gun of its family, although the two have their magazine, bolt and other parts in different places.

The animations themselves come from a plugin (ESP) that points the gun's race entry at the other gun's animation folder. Guns with the same layout need nothing more. For the others, this plugin moves the parts by a fixed amount in every pose, and bends the left arm so that the hand stays on the part it holds. No animation file is changed or copied.

`Data\F4SE\Plugins\IronMan_AnimationFit.txt` says which gun needs which move:

```
[mk18.esp|000F99]
part WeaponMagazine 0 -0.2 1.5
hold 1 -2 -11 2 5
pivot WeaponBolt -1.4 3.5 -0.6
gun 0 0 0
turn 0 0 0
arm 0 0 0
skip WPNReloadReserve
```

- `part`: how far this gun's part is from where the animations expect it: right, forward, up, in game units (1.43 cm).
- `hold`: where the left wrist is while the hand holds the part above, in the part's own space. The hand goes along when it's closer than 2 units to that place, partly up to 5, and not at all beyond. Animations that hold the part differently need a line each.
- `pivot`: the same for a part that sits in the same place on both guns, but whose bone doesn't. The move is in the part's own space, so it stays right while the part turns, and the hand doesn't follow it. This is the usual case within a family.
- `gun`: moves the gun in the right hand, for a pistol grip in another place. Left hand and parts need no change for it.
- `turn`: turns the gun in the right hand, in degrees around right, forward and up. For an aimed pose that points a little to the side, which would put the front sight beside the middle of the rear one.
- `arm`: the left hand's move the rest of the time, for a thicker or shorter handguard.
- `skip`: an animation that is the gun's own.

Without the file, or without a gun from it in the game, nothing is hooked. Third person and power armor are left alone.

The log says how the pose is laid out in memory, which animations were fitted, and where the arm was too short.
