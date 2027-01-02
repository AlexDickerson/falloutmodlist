"""Our own item names for armor: short color and version suffixes, and names for different pieces that shared one.

An author's naming rules (INNR) come over rewritten: only the entries for parts that exist, in one form, such as
"Strigidae Suit (Brown)". Prefixes for legendaries, linings and effects stay behind.
"""
import re, struct

# (plugin, naming rule): texts to change
RULES = {
    ('cross_brotherhoodrecon.esp', 'CROSSdn_Bos_recon'): {}, ('cross_coa.esl', 'CROSSdn_CoA_Skin_Mod_Legendary'): {
        'Kamo': 'Kommando Camo', 'Urban': 'Urban Camo', 'ClassicInst': 'Classic Institute', 'Inst': 'Modern Institute', 'ArmyCamo': 'Army Camo', 'RedCamo': 'Outcast',
        'Bush': 'Bush Camo', 'Black': 'Railroad', 'Blue': 'Minutemen', 'Vault': 'Vault-Tec', 'CoA': "Atom's Chosen", 'NoSkin': ''},
    ('cross_courserstrigidae.esp', 'CROSSdn_CE'): {'Black': 'Black-Green'}, ('cross_instituteexpeditionarysuit.esp', 'CROSSdn_retDUPLICATE000'): {},
    ('cross_mojavemanhunter.esp', 'CROSSdn_MojaveManhunter'): {}, ('cross_vertibirdflightsuit.esl', 'CROSSdn_bsj_Skin_Mod_Legendary'): {'Default': '', 'GreyRed': 'Grey-Red', 'MM': 'Minutemen'},
    ('thekite_railroad_handmaiden.esp', 'CROSSdn_hm'): {'Brown': 'Tan'}, ('cwoutfitpackpart2.esl', '00DC_dn_CommonArmor'): {}, ('k9tacticalharness.esp', 'dn_DogmeatK9Vest'): {},
    ('mercenaryoutfits.esp', 'dn_Duster'): {}, ('miscoutfitpackv2.esp', 'MISC_dn_MiscOutfitPack'): {}, ('mycart_biohazard.esp', 'dn_MC_Hazmat_Suit'): {'Tinted': 'Tinted Visor'},
    ('mycart_biohazard.esp', 'dn_MC_Hazmat_Helmet'): {}, ('minutemen_scout.esp', 'Tumba_INNR_CommonArmor'): {}, ('(tumba) gunner - ghillie armor.esp', 'Tumba_INNR_Ghillie'): {},
    ('nexus_pmc.esp', 'dn_Ev_PMC'): {'Vest, UnderSuit': 'Vest, Undersuit', 'Vest (Variant)': 'Vest 2', 'Vest (Variant), UnderSuit': 'Vest 2, Undersuit', 'Ears Protection': 'Ear Protection'},
    ('gunner_operator.esp', 'dn_Ev_GO'): {'Default': '', 'Cap/Headset': 'Headset', 'Cap/HeadSet/Balaclava': 'Headset, Balaclava', 'Gunner Torn': 'Torn Gunner Shirt', 'Gunner Injured': 'Injured Gunner Shirt', 'BOS Shirt': 'BoS Shirt'},
    ('re_pack_bsaa.esp', 'dn_BSAA_Outfit'): {'Marpat Woodland': 'MARPAT Woodland', 'Marpat Woodland Gear': 'MARPAT Woodland Gear'}, ('re_pack_bsaa.esp', 'dn_BSAA_Helmet'): {}, ('re_pack_uss.esp', 'dn_USS_Alpha_Outfit'): {},
    ('rangergearnew.esp', 'dn_RangerGear'): {}, ('stealthsuitdrk.esp', 'INNR_StealthSuit'): {}, ('tumba_gunner_collection.esp', 'dn_InfantryArmor_TGC'): {}, ('bpdriot.esp', 'dn_RiotArmor'): {},
    ('vaultoutfitpack.esl', 'VLT_dn_VaultSuit'): {}, ('westtektacticaloptics.esp', 'WestTek_TacticalOpticsNaming'): {}, ('fs_sunglasseswarbygriffin.esp', 'FS_dn_Glasses_Warby01'): {},
}
WHOLE = {'dn_RangerGear', 'INNR_StealthSuit'}                                     # these spell the whole name out
OWN_NAME = {'VLT_dn_VaultSuit': {2}}                                              # no place for the item's own name: put it first, keep these sets
SKIP = re.compile(r'Vision(?! Goggles)|Targeting HUD|Thermal Lenses|Infrared Lenses')     # effects don't go in names
PLAIN = re.compile(r'(with|w/) |Sunglasses$|Eyeglasses$|Sleepwear$')

def _n(s): return {k: f'{{}} ({v})' for k, v in s.items()}
NAMES = {
    'bos_overhaul.esp': _n({f'Armor_{x}_scout': 'Scout' for x in '''Bos_new_Helmet New_Bos_ArmLeft New_Bos_ArmRight New_Bos_LegLeftHeavy New_Bos_LegLeftLite New_Bos_RightLeftHeavy New_Bos_LegRightLite
        New_Bos_Vest New_Bos_Scrib_bag New_Bos_Troopbag New_Bos_nvgdown New_Bos_nvgup New_Bos_Longsleeve New_Bos_LongsleeveT New_Bos_Tshirt'''.split()} | {'Armor_New_Bos_Vest_scribe': 'Scribe', 'Armor_BoS_Soldier_Underarmor_New': 'Soldier'}),
    'galac-tactredux.esp': {'ar500GlovesHeavyGunner': '(Gunner) Heavy Gloves'},
    'fv20_rss.esp': _n({'00-BlackBearsFastV1': 'V1', '00-BlackBearsFastV2': 'V2'}),
    'chinesestealthsuit.esp': {'unoc_Helm_ChineseDragoon': 'Chinese Battlemaster Helmet'},
    'minutemen_scout.esp': {'tumba_Armor_GasmaskFull': 'Gas Mask'},
    'ncrarmourpack.esl': _n({'00DCOutfitNCRTrooper02': '2'}),
    'pmoutfitpack.esl': _n({'00DCGamblerHatF03': '2', '00DCOutfitSwimSuit03': '2'}),
    'dt_mercoutfitpack.esp': _n({'DT_MercGrunt': 'Gloves', 'DT_MercVeteran': 'Gloves'}),
    'tumba_gunner_collection.esp': _n({'ClothesBountyHat_TGC': 'Gunner', 'Armor_HflamerH_TGC': 'Gunner'}),
    'rangergearnew.esp': {'Armor_NVrangerhelmRiot': 'Ranger Riot Helmet'},
    'g_survivalist.esp': _n({'G_Survivalist_Full': 'Layered'}),
}
NAMES = {(p, e.lower()): v for p, t in NAMES.items() for e, v in t.items()}

def new_name(plugin, edid, old):
    v = NAMES.get((plugin, edid.lower())); return v and v.format(old.strip())

def tidy(text, changes, after):
    t = text.strip(); t = re.sub(r'^-\s*', '', t)
    if t[:1] == '[': t = f'[{t[1:-1]} Gear]'                # BSAA: vests and packs, next to the color of the outfit
    if t[:1] in '([' and t[-1:] in ')]': t = t[1:-1]
    t = re.sub(r'\s+[-\\]\s*|[-\\]\s+', ', ', t)
    t = changes.get(t, t)
    return f'({t})' if after and t and not PLAIN.search(t) else t

def rule(key, edid, fs, live):
    """Our version of an author's naming rule. fs: fields with links; live(q): None for the game's own keyword, else whether a part or piece here has it."""
    ch = RULES[key]; sets = []; head = []
    for f in fs:
        if f[0] == b'VNAM': sets.append([])
        elif not sets: head.append(f)
        elif f[0] == b'WNAM': sets[-1].append([f])
        else: sets[-1][-1].append(f)
    star = next((i for i, s in enumerate(sets) for e in s if e[0][1] == b'*\0'), None); out = []; names = []
    if edid in OWN_NAME: star = -1; out.append([[[b'WNAM', b'*\0', []], [b'YNAM', struct.pack('<H', 10000), []]]])
    for i, s in enumerate(sets):
        if edid in OWN_NAME and i not in OWN_NAME[edid]: continue
        keep = []
        for e in s:
            t = e[0][1].rstrip(b'\0').decode('cp1252'); kw = [q for f in e for o, q in f[2]]
            if t == '*': keep.append(e); continue
            got = [live(q) for q in kw]
            if not kw or False in got or True not in got or SKIP.search(t): continue
            t = tidy(t, ch, edid not in WHOLE and star is not None and i > star)
            names.append(t); keep.append([[b'WNAM', t.encode('cp1252') + b'\0', []]] + e[1:])
        if keep: out.append(keep)
    res = [[b'EDID', f'IronMan_{edid}'.encode() + b'\0', []] if f[0] == b'EDID' else f for f in head]
    for s in out + [[]] * (10 - len(out)): res += [[b'VNAM', struct.pack('<I', len(s)), []]] + [f for e in s for f in e]
    return res, [n for n in names if n]
