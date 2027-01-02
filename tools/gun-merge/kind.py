"""What is being merged: guns, or armor with MERGE=armor in the environment."""
import os
KIND = os.environ.get('MERGE', 'guns')
assert KIND in ('guns', 'armor'), KIND
ARMOR = KIND == 'armor'
NAME = {'guns': 'IronManGuns.esp', 'armor': 'IronManArmor.esp'}[KIND]
ROOT = {'guns': {'WEAP'}, 'armor': {'ARMO', 'WEAP'}}[KIND]       # one armor mod brings guns of its own
# Every merged plugin numbers its records in a range of its own, so that they can later become one plugin: guns 001000 up, armor 200000 to 3FFFFF, visuals 400000 up.
FIRST_BLOCK = {'guns': 0x001, 'armor': 0x200}[KIND]
# Armor effects that come along whole, scripts and all: gear you see through. Everything else an author's
# enchantment did is ours to design. Editor IDs, in the plugin named first.
FUNCTIONS = {
 # Its hunter and thermal lenses wait for a perk that nothing in the list gives, so they never worked and stay behind.
 'bpdriot.esp': 'ench_RiotNightVision ench_RiotNightVisionEnhanced',
 'bos_overhaul.esp': 'Ench_nvg', 'galac-tactredux.esp': 'NVG',
 'fs_sunglasseswarbygriffin.esp': 'FS_ench_SunglassesDarken01_Warby01 FS_ench_SunglassesDarken02_Warby01 FS_ench_SunglassesDarken03_Warby01',
 # The goggles switch their vision by script, with a hidden quest that only holds that script. The enchantment does the same for power armor helmets.
 'westtektacticaloptics.esp': '''WestTek_EnchPA_VisionModePROXY WestTek_TacticalGoggles WestTek_TacticalGogglesCraftBase WestTek_TacticalEyepiece01 WestTek_TacticalEyepiece01CraftBase
  WestTek_ChineseOptics WestTek_ChineseOpticsCraftBase WestTek_Eyewear_HackedGoggles01 WestTek_Eyewear_HackedGoggles01_CraftBase WestTek_Eyewear_HackedVisor01 WestTek_Eyewear_HackedVisor01_CraftBase''',
} if ARMOR else {}
FUNCTIONS = {(p, e) for p, v in FUNCTIONS.items() for e in v.split()}
FUNCTION_TYPES = {'ENCH', 'MGEF', 'SPEL', 'IMAD', 'SNDR', 'EFSH', 'KYWD', 'GLOB', 'AVIF', 'ARTO', 'SOPM', 'SNCT', 'QUST'}
# Mods with parts for the game's own gear. That gear isn't in the merge, so every part that can be had comes along.
GAME_GEAR = {'more_clothes_textures.esp', 'westtektacticaloptics.esp'} if ARMOR else set()
# Changes to the game's own records that come along, because parts need the attachment slot they add.
OVERRIDES = {('more_clothes_textures.esp', 'fallout4.esm', 0x14BF50)} if ARMOR else set()
