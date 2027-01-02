"""What is being merged: guns, or armor with MERGE=armor in the environment."""
import os
KIND = os.environ.get('MERGE', 'guns')
assert KIND in ('guns', 'armor'), KIND
ARMOR = KIND == 'armor'
NAME = {'guns': 'IronManGuns.esp', 'armor': 'IronManArmor.esp'}[KIND]
ROOT = {'guns': 'WEAP', 'armor': 'ARMO'}[KIND]
# Every merged plugin numbers its records in a range of its own, so that they can later become one plugin: guns 001000 up, armor 200000 to 3FFFFF, visuals 400000 up.
FIRST_BLOCK = {'guns': 0x001, 'armor': 0x200}[KIND]
# Armor effects that come along whole, scripts and all: gear you see through. Everything else an author's
# enchantment did is ours to design. Editor IDs, in the plugin named first.
FUNCTIONS = {
 # Its hunter and thermal lenses wait for a perk that nothing in the list gives, so they never worked and stay behind.
 'bpdriot.esp': 'ench_RiotNightVision ench_RiotNightVisionEnhanced',
} if ARMOR else {}
FUNCTIONS = {(p, e) for p, v in FUNCTIONS.items() for e in v.split()}
FUNCTION_TYPES = {'ENCH', 'MGEF', 'SPEL', 'IMAD', 'SNDR', 'EFSH', 'KYWD', 'GLOB', 'AVIF', 'ARTO', 'SOPM', 'SNCT'}
