# Field HUD

Our own look for the HUD, drawn inside the game's HUD menu. It replaces no interface file. So far it covers two parts. The ammo counter ran in test copies of the game with and without FallUI - HUD; health, radiation and action points ran there too, without it only in an earlier build.

| Part | What it shows |
| --- | --- |
| Health, radiation, action points | Two bars at the lower left, radiation in red. Each appears when something is missing and goes 2 seconds after it is full. In VATS the action points always show |
| Ammo counter | Rounds in the gun, a line, the loaded ammo type in white, then spare rounds |
| Messages | A list at the top left, one box for each message, such as a picked up item. A new one shows at once (the game itself drops a repeat that follows within seconds), and the oldest of eight makes room. It works whether or not the interface files are FallUI's |
| Prompt and quick loot | Where the game has them. Names in white, buttons and the list frame in the HUD's color (red on what belongs to somebody). Legendary, favorite, search and better-than-equipped marks follow the name |
| Crosshair | None while a weapon is out, a dot while it is put away. The brackets on something usable, hit markers and the sneak indicator are the game's. MCM has a switch for the game's own crosshair |
| Companions | Up to two followers above the player's health: name, health, AP and the Stimpaks carried (none for robots). Shows in a fight and while one is hurt. Replaces the Companion Status HUD mods once checked. MCM can switch it off |
| Implant | The player starts with prompts, quick loot, health, AP, loaded rounds and messages. Modules (navigation: compass and quest markers; threat: enemy health; stealth; ammunition: ammo type and magazines) are kept in the save; only two run at once (`iSlots` in `FieldHUD.ini`). Found modules are fitted on the inventory panel's rig page, only at a settlement unless MCM says anywhere (`include/ImplantAPI.h`). Nothing in the world gives them yet; for tests, `FieldHUD-dev.ini` does (not shipped). Power armor shows everything. MCM can switch this off |

[Magazines](../../gunplay/magazines) and [Select Fire](../../gunplay/select-fire) keep drawing their icons on the counter. Theirs follow the counter's text fields, which this plugin moves to make room.

`Data\F4SE\Plugins\FieldHUD.ini` switches the counter, the ammo type or the bars off. It is read when the game starts.

## How it works

- The game still fills in its own text fields. The plugin makes them transparent, reads them on every HUD update and draws again only when something changed.
- The game multiplies each part of the HUD by one color. The counter is drawn in white and gets the HUD's color; black shadows stay black. The ammo type is white, so it is registered with the menu as a part of its own (`BSGFxShaderFXTarget`).
- The bars' shares come from the game's own bars, including the part a Stimpak will still heal. The game's bars are transparent. A bar goes when the game has no room for its own one, such as in most menus and in power armor.
- Letters are shapes. `src/Font.h` holds the outlines of M PLUS 1 Code Bold for ASCII, made by `tools/make_font.py`. Other characters become gaps.

With more than 999 spare rounds it shows 999, like the game's own counter.

If the HUD has no ammo counter where the game's own has one, it keeps its look and `FieldHUD.log` says so.

The font is under the SIL Open Font License 1.1; its text is installed next to the DLL.

Needs Address Library for F4SE Plugins.
