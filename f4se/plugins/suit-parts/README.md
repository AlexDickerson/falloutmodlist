# Suit Parts

A suit is one item. Its attachments choose the armor on each limb, the paint of each part, and extras such as a radio.

The game picks an armor's models by one number per item, so five limbs in three weights would need 243 numbers, and a paint covers the whole item. This plugin adds the models that the attachments ask for, and paints only the parts of that zone. Three weights on five limbs are 15 attachments and 15 models.

The suits are in `IronManSuits.esp`, made by [tools/suits](../../../tools/suits). [SuitParts.h](../../shared/SuitParts.h) says how an attachment asks for something. Three plugins read it:

- this one shows the parts on every actor, and in first person
- [damage-threshold](../gunplay/damage-threshold) gives each part of the body its own rating
- [worn-preview](../ui/worn-preview) shows them in item previews

Without this plugin a suit shows only what every version of it has, such as the clothes below the armor.

## How it works

It replaces the four calls to the function that puts an armor's models on a body (ID 724793 in 1.10.163). After the game's own work, it adds each chosen model with the game's function for one model, and then points the painted ones to a copy of the model with that material swap. The game loads the meshes and paints them later, by itself.

If the calls are not as expected, it changes nothing and says so in `SuitParts.log`.
