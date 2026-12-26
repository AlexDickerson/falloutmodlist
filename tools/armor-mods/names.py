"""Clean names for armor parts. clean(name) -> name. Rules, in order: spelling, "Slot: Choice" turned into words,
no setup words, no doubled spaces. Names that need a picture (Skin 07, shade .40) come from looks.tsv when it exists."""
import re, os, csv
HERE = os.path.dirname(os.path.abspath(__file__))
SPELL = [(re.compile(a), b) for a, b in [
    (r'\bMeduim\b', 'Medium'), (r'\bInsitute\b|\bInititute\b', 'Institute'), (r'\bEquipement\b', 'Gear'), (r'\bDisbled\b', 'Disabled'), (r'Highight', 'Highlight'),
    (r'Sleves', 'Sleeves'), (r'Survior', 'Survivor'), (r'\bLite\b', 'Light'), (r'KneePads', 'Knee Pads'), (r'Head Phones', 'Headphones'), (r'AtomCats', 'Atom Cats'), (r'Nuka Cola', 'Nuka-Cola'), (r'\b[Ss]traps\b', 'Straps'), (r'\bAlt\b|\bALT\b', 'Alternate'), (r'\bNV\b', 'Night Vision'), (r'Alternative', 'Alternate'), (r'\bAUTO\b', 'Auto'), (r'\bUndershit\b', 'Undershirt'), (r'Undeground', 'Underground'), (r'Wastlander', 'Wastelander'), (r'Supplimental', 'Supplemental'),
    (r'Cannister', 'Canister'), (r'Enhancments', 'Enhancements'), (r'\bCaped\b(?=$)', 'Capped'), (r'CADPAD|CAD PAT', 'CADPAT'), (r'Surveyur', 'Surveyor'), (r'\bBOS\b', 'BoS'), (r'Minute ?[Mm][ae]n\b', 'Minutemen'),
    (r'\bMat\b', 'Matte'), (r'\bMk\.? ?(?=[IVX\d])', 'Mk. '), (r'B[eé]ret', 'Beret'), (r'\bGray\b', 'Grey'), (r'Absorbant', 'Absorbent'), (r'Rail Road', 'Railroad'), (r'\bw/ ?', 'with '), (r'\bEx-Small\b', 'Extra Small'), (r'Vaulttec|Vault Tec\b', 'Vault-Tec')]]
OFF = r'(Disabled|None|Empty|OFF|Off|No)'
ON = r'(Enabled|ON|On)'
# slot word -> what follows the choice ("Tan Visor"). '' = the choice says it all.
SLOT = {'color': '', 'skin': '', 'type': '', 'variant': '', 'outfit': '', 'loadout': 'Loadout', 'kit': 'Kit', 'camo': '', 'paint': 'Paint', 'material': '', 'lining': '', 'weave': '', 'module': '', 'gadget': '', 'arms': 'Arms',
        'addon': '', 'headgear': '', 'face': '', 'helmet': 'Helmet', 'gasmask': 'Gas Mask', 'attachment 1': '', 'attachment 2': '', 'logo': 'Logo', 'decal': 'Decal', 'patch': 'Patch', 'patches': 'Patch', 'arm patch': 'Arm Patch',
        'glow color': 'Glow', 'glow': 'Glow', 'goggle color': 'Goggles', 'glass': 'Glass', 'glass color': 'Glass', 'mask glass': 'Mask Glass', 'visor': 'Visor', 'hazmat visor': 'Visor', 'master skin': 'Master Skin', 'color variation': '',
        'load out': 'Loadout', 'kit loadout': 'Belt Kit', 'padding': '', 'hud overlay': 'HUD Tint', 'legging': 'Leggings', 'tc helmet': '', 'crewman': '', 'size': '', 'body armor color': 'Body Armor', 'gasmask color': 'Gas Mask',
        'bsaa helmet': '', 'bsaa infantry outfit': '', 'bsaa operator outfit': '', 'bsaa loadout': 'Loadout', 'shirt color': 'Shirt', 'pants color': 'Pants', 'gloves color': 'Gloves', 'gloves': 'Gloves', 'gear': 'Gear', 'beret': 'Beret', 'holo mask': 'Holo Mask',
        'footwear': '', 'lower': '', 'lowerbody': '', 'legs': '', 'armguards': '', 'coat length': '', 'overcoat': '', 'harness': 'Harness', 'pouch': 'Pouches', 'pouches': '', 'shirt camo': 'Shirt', 'outfit camo': 'Outfit', 'vest camo': 'Vest', 'vest camouflage': 'Vest', 'visor effect': 'Visor Light', 'palette index': '',  'pants camo': 'Pants', 'lamp paint': 'Lamp',
        'headlamp': 'Headlamp', 'boots': '', 'eyepiece': 'Eyepiece', 'glove style': 'Gloves', 'neck cover': 'Neck Cover', 'armor style': 'Armor', 'style': '', 'canister': 'Canister', 'kneepads': 'Knee Pads', 'filter': 'Filter', 'lamp': 'Lamp', 'headset': 'Headset'}
EMPTY = {'skin': 'Default', 'module': 'No Module', 'addon': 'No Add-On', 'gadget': 'No Gadget', 'face': 'No Face Cover', 'attachment 1': 'No Headset', 'attachment 2': 'No Visor or NVG', 'headgear': 'No Headgear', 'padding': 'No Pads', 'weave': 'No Weave', 'lining': 'No Lining'}

# names the rules get wrong: original (spaces collapsed) -> clean
HAND = {'T-Shirt Only H&K': 'H&K T-Shirt', 'Shirt Color : BH Blue': 'Slate Blue Shirt', 'Pants Color : BH Blue': 'Slate Blue Pants', 'Gloves Color : BH Gray': 'Blue-Grey Gloves', 'Arm Color: Bounty Hunter': 'Mustard Arm',
 'Helmet Color: Bounty Hunter': 'Dark Green Helmet', 'Knee Pad Color : Bounty Hunter': 'Dark Brown Knee Pad', 'Undershirt: Disabled (Female Physics)': 'No Undershirt (Female Physics)', 'Undershirt: Standard T-shirt': 'T-Shirt', 'Undershirt: Standard T-shirt (Female Physics)': 'T-Shirt (Female Physics)', 'Boots: Loose pants': 'Loose Pants', 'Boots: Pants tucked in': 'Tucked-In Pants', 'Armguards: Arms Only': 'Armguards without Gloves', 'Armguards: Gloves Only': 'Gloves', 'Arms - None': 'No Arm Mod', 'Legs - None': 'No Leg Mod',
 'Eyepiece - Down': 'Eyepiece, Down', 'Eyepiece - Up': 'Eyepiece, Up', 'Filter: Both': 'Both Filters', 'Filter: Left Only': 'Left Filter', 'Filter: Right Only': 'Right Filter', 'Cannister: Single (left)': 'Left Canister', 'Cannister: Single (right)': 'Right Canister',
 'Gasmask : GP5 Bag': 'GP5 Gas Mask with Bag', 'Gasmask : GP5 Hose': 'GP5 Gas Mask with Hose', 'Gasmask : Helmet': 'Gas Mask and Helmet', 'Gasmask : Helmet / Goggles': 'Gas Mask, Helmet and Goggles', 'Headgear : Cap / Headset / Balaclava': 'Cap, Headset and Balaclava',
 'Headgear : Balaclava + Beret + Goggles': 'Balaclava, Beret and Goggles', 'Headgear : Balaclava + Beret': 'Balaclava and Beret', 'Headphones : Off HUD : OFF': 'No Headphones', 'Headphones : Off HUD : ON': 'No Headphones, HUD', 'Headphones : On HUD : OFF': 'Headphones', 'Headphones : On HUD : ON': 'Headphones, HUD',
 'Microphone : On HUD : OFF': 'Microphone', 'Microphone : On HUD : ON': 'Microphone, HUD', 'Headset: No Mic': 'Headset without Microphone', 'Headset: With Mic': 'Headset with Microphone', 'Helmet : FAST-MT w/ Straps': 'FAST-MT Helmet with Straps', 'Harness : Holster + Pistol Mags': 'Harness with Holster and Pistol Mags',
 'Harness : Pistol Mags': 'Harness with Pistol Mags', 'Belt: Default (Female)': 'Default Belt (Female)', 'Belt: Default (Male)': 'Default Belt (Male)', 'Belt: Kellogg (Female)': "Kellogg's Belt (Female)", 'Belt: Kellogg (Male)': "Kellogg's Belt (Male)", 'Belt: Kellogg (Mask) [NonPlayable]': "Kellogg's Belt with Mask",
 'Belt: Mask On Belt (Female)': 'Belt with Mask (Female)', 'Belt: Mask On Belt (Male)': 'Belt with Mask (Male)', 'Mask On Belt: Automated': 'Mask On Belt When Unworn', 'Glow Color:': 'Default Glow', 'Goggles: On helmet': 'Goggles, Up', 'Goggles Up': 'Goggles, Up', 'Goggles Down': 'Goggles, Down',
 'Load Out : None Large': 'No Loadout, Large', 'Kit Loadout : Full Kit': 'Full Belt Kit', "Kit Loadout : SHU's Belt": "SHU's Belt", 'Kit Loadout : Med Pouch': 'Belt with Medical Pouch', 'Kit Loadout : Webbing': 'Webbing Belt', 'Kit Loadout : Enclave Loadout': 'Enclave Belt Kit', 'Kit Loadout : Front Kit 5 MagsPocketed': 'Belt Kit, Front Pocketed Mags',
 'KneePads Color:Base': 'Default Knee Pads', 'KneePads Color:Olive': 'Olive Knee Pads', 'KneePads Color:Sand': 'Sand Knee Pads', 'Mask : Heavy Mask': 'Heavy Mask', 'Mask : Lite Mask': 'Light Mask', 'Mask : No Mask': 'No Mask', 'Mask : Gas Mask': 'Gas Mask', 'NV Off : Monocular': 'Night Vision Monocular, Off', 'NV On : Monocular': 'Night Vision Monocular, On',
 'NVG Off : Goggles': 'Night Vision Goggles, Off', 'NVG On : Goggles': 'Night Vision Goggles, On', 'Lower: Pants': 'Pants', 'Load Out : Pockets + Sleeping Bag': 'Pockets and Sleeping Bag Loadout', 'Master Skin: Disabled': 'Separate Colors', 'Master Skin: Enabled': 'One Color for All', 'Module: Heartbeat Visualizer (Disabled)': 'Heartbeat Visualizer, Off',
 'Outfit : F Combat Shirt / M Combat Shirt Geared': 'Combat Shirt (Female), Geared Combat Shirt (Male)', 'Outfit : F Combat Shirt Rolled / M Combat Shirt Geared Rolled': 'Rolled Combat Shirt (Female), Geared Rolled Combat Shirt (Male)', 'Outfit : F Tank Top / M Combat Shirt': 'Tank Top (Female), Combat Shirt (Male)',
 'Outfit : F Tank Top Geared / M Combat Shirt Rolled': 'Geared Tank Top (Female), Rolled Combat Shirt (Male)', 'Outfit : F Tank Top Sleeves / M Combat Shirt Rolled': 'Tank Top with Sleeves (Female), Rolled Combat Shirt (Male)', 'Pants Color : Blue Jeans': 'Blue Jeans', 'Patches :': 'No Patch', 'Patches : I need a Nuka Cola!': 'Nuka-Cola Patch', 'Patches : USA (Fo4)': 'Pre-War Flag Patch',
 'Patch : Blank': 'No Patch', 'Decal - Blank': 'No Decal', 'Plate Color: Echo Plates': 'Echo Plate', 'Plate Color: Spectra Plates': 'Spectra Plate', 'Silvershroud Toggle: Disabled': 'Silver Shroud Look, Off', 'Silvershroud Toggle: Enable': 'Silver Shroud Look, On', 'Size: Spectra_alt': 'Spectra Alternate', 'Color: BlackGreen': 'Black-Green',
 'Skin: MM': 'Minutemen', 'Outfit : Without Vest': 'No Vest', 'Outfit : Vest (variant)': 'Vest (Type 2)', 'Outfit : Vest (variant) / Suit': 'Vest (Type 2) and Suit', 'HUD: OFF': 'No HUD', 'Default headlamp.': 'Default Headlamp', 'Mask Glass: Red (Solid)': 'Solid Red Mask Glass', 'Color: Old Good Denim': 'Denim', 'No Goggles / Visor': 'No Goggles or Visor'}
HAND = {'T-Shirt Only H&K': 'H&K T-Shirt', ' '.join(k.split()): v for k, v in HAND.items()}

def looks():
    p = os.path.join(HERE, 'looks.tsv')
    return {(r['plugin'].lower(), int(r['form'], 16)): r['name'] for r in csv.DictReader(open(p, encoding='utf-8'), delimiter='\t')} if os.path.exists(p) else {}
LOOKS = looks()

def clean(n):
    n = re.sub(r'\s+', ' ', n).strip()
    n = re.sub(r':  ?', ': ', n)
    if n in HAND: return HAND[n]
    for p, r in SPELL: n = p.sub(r, n)
    n = re.sub(r'\((Color)\)\s*', '', n, flags=re.I)
    n = re.sub(r'\s*\[NonPlayable\]', '', n)
    m = re.match(r'^([A-Z][\w /-]*?(?:\s?\d)?(?:\s?\((?:[Ff]emale|[Mm]ale)\))?)\s*(?::| - )\s*(.+)$', n)
    if m and not re.match(r'(Outfit|Militia|Splinter|Tiger|Splinter) - |^(Lynx|Vault)', n):
        slot, val = m.group(1).strip(), m.group(2).strip(' :'); sex = ''
        s = re.search(r'\s?\((female|male)( only)?\)', slot + ' ' + val, re.I)
        if s:
            sex = ' (%s%s)' % (s.group(1).capitalize(), ' only' if s.group(2) else '')
            slot, val = [re.sub(r'\s?\((female|male)( only)?\)', '', x, flags=re.I).strip() for x in (slot, val)]
        key = slot.lower(); word = SLOT.get(key)
        if key in ('neck cover', 'lowerbody', 'kneepads', 'armguards') and re.fullmatch(OFF, val): out = {'lowerbody': 'No Lower Body', 'kneepads': 'No Knee Pads'}.get(key, 'No ' + slot)
        elif re.fullmatch(OFF, val): out = EMPTY.get(key) or 'No ' + re.sub(r' [Cc]olor$', '', word or slot)
        elif re.fullmatch(ON, val): out = slot
        elif re.fullmatch(r'(Base|Default|Standard)', val, re.I): out = 'Default' + (' ' + word if word else '')
        elif re.match(ON + r'\s*(,|with)', val): out = slot + ' ' + re.sub(r'^' + ON + r'\s*,?\s*', '', val)
        elif word is None:
            c = re.sub(r' [Cc]olor$', '', slot)
            out = '%s %s' % (val, c) if c != slot else '%s, %s' % (slot, val)
        elif not word or word.lower() in val.lower(): out = val
        elif key == 'headlamp' or len(val.split()) <= 3 and '(' not in val: out = val + ' ' + word
        else: q = re.match(r'(.*?)\s*(\(.*\))$', val); out = '%s %s %s' % (q.group(1), word, q.group(2)) if q else '%s, %s' % (word, val)
        n = out + sex
    n = re.sub(r'\s+/\s+', ' and ', n)
    n = re.sub(r'\s*\+\s*(?=[A-Z\d]+x? ?[A-Z])', ' and ', n)
    n = re.sub(r'\((.+), (.+)\) \1$', r'(\1, \2)', n)
    n = re.sub(r'^(.+) (Mask Glass|Goggles) \((Solid|solid|light|Light|Enclave)\)$', r'\3 \1 \2', n)
    n = re.sub(r'^(Carry Capacity), \+ ', r'\1 +', n)
    n = re.sub(r'(?<=[a-z,)] )(?!(?:and|with|in|on|or|of|de|the|without|for|a|an)\b)([a-z])(?=[a-z]{2})', lambda m: m.group(1).upper(), n)
    n = re.sub(r'\s+', ' ', n).strip().rstrip('.:').strip()
    return n[:1].upper() + n[1:]

if __name__ == '__main__':
    import sys
    seen = set()
    for r in csv.DictReader(open(sys.argv[1], encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
        if r['verdict'] == 'keep' and r['name'] not in seen and clean(r['name']) != r['name']:
            seen.add(r['name']); print(r['family'], '|', r['name'], '->', clean(r['name']))
