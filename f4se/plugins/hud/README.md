# Field HUD

Our own look for the HUD, drawn inside the game's HUD menu. It replaces no interface file. So far it covers one part, the ammo counter. It ran in test copies of the game with and without FallUI - HUD.

| Part | What it shows |
| --- | --- |
| Ammo counter | Rounds in the gun, a line, the loaded ammo type in white, then spare rounds |

[Magazines](../magazines) and [Select Fire](../select-fire) keep drawing their icons on the counter. Theirs follow the counter's text fields, which this plugin moves to make room.

`Data\F4SE\Plugins\FieldHUD.ini` switches the counter or the ammo type off. It is read when the game starts.

## How it works

- The game still fills in its own text fields. The plugin makes them transparent, reads them on every HUD update and draws again only when something changed.
- The game multiplies each part of the HUD by one color. The counter is drawn in white and gets the HUD's color; black shadows stay black. The ammo type is white, so it is registered with the menu as a part of its own (`BSGFxShaderFXTarget`).
- Letters are shapes. `src/Font.h` holds the outlines of M PLUS 1 Code Bold for ASCII, made by `tools/make_font.py`. Other characters become gaps.

With more than 999 spare rounds it shows 999, like the game's own counter.

If the HUD has no ammo counter where the game's own has one, it keeps its look and `FieldHUD.log` says so.

The font is under the SIL Open Font License 1.1; its text is installed next to the DLL.

Needs Address Library for F4SE Plugins.
