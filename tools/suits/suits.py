"""The suits. Pieces and looks are editor IDs, as in tools/outfits/outfits.txt.

base     pieces that every version of the suit has
limbs    zone: the armor piece it can wear
sizes    name: look. * becomes Torso, Arm or Leg. The class (light, medium, heavy) comes from IronManArmorTiers.esp.
paints   name: look, a list of (material, replacement), or the (plugin, number) of a material swap. None is the armor's own color. "Torso/Name" is only for the torso.
palette  the materials that a paint colors when it is only a position on the armor's color palette
styles   attach point name: (armor piece, {name: (look, attach points that it brings)}). The first one is the default.
coats    attach point name: {name: look}, or as in paints a material swap or None. For the whole suit; the first one is the default.
extras   attach point name: {option: gear line of outfits.txt}. "None" is added and is the default.
meshes   attach point name: {name: attachment of the armor's mod that adds a mesh or an effect}. The first one is the default.
without  (zone, size) pairs that the mod has no piece for
"""
WHITE = [("armor\\leather\\Torso.BGSM", "IronManSuits\\LeatherTorsoWhite.BGSM"),
         ("armor\\leather\\TorsoMetalPieces.BGSM", "IronManSuits\\LeatherMetalWhite.BGSM"),
         ("armor\\leather\\TorsoStuds.BGSM", "IronManSuits\\LeatherStudsWhite.BGSM")]

# Camos for the army fatigues under the combat armor.
CAMOS = {"Olive Drab": ("more_clothes_textures.esp", 0x00087F),
         "Green Tiger Stripe 1": ("more_clothes_textures.esp", 0x0008C0),
         "Khaki": ("more_clothes_textures.esp", 0x0008C1),
         "Woodland Digital": ("more_clothes_textures.esp", 0x0008C2),
         "Green Camo": ("more_clothes_textures.esp", 0x0008EB),
         "Woodland Camo": ("more_clothes_textures.esp", 0x0008F7),
         "Green Tiger Stripe 2": ("more_clothes_textures.esp", 0x0008F8),
         "Grey Tiger Stripe": ("more_clothes_textures.esp", 0x0008F9),
         "Arid Camo": ("more_clothes_textures.esp", 0x0012A4),
         "Tan and Green Camo": ("more_clothes_textures.esp", 0x0012A5)}

METAL, COMBAT = "mod_armor_Metal_*_", "mod_armor_Combat_*_"


def limbs(family):
    return {"Torso": f"{family}_Torso", "Left Arm": f"{family}_ArmLeft", "Right Arm": f"{family}_ArmRight", "Left Leg": f"{family}_LegLeft", "Right Leg": f"{family}_LegRight"}


# The Riot armor's meshes use these materials. Its paints are positions on their color palette, except the Gunner and
# Brotherhood ones, which have materials of their own. The mod's own swaps for those two name materials that no mesh uses.
RIOT_MATERIALS = ["Helmet", "Helmet2", "Leg", "Arm", "ArmPlates", "Torso", "TorsoPlates", "TorsoSmallPlates", "TorsoSmallPlates2"]
RIOT_PALETTE = [f"Aries\\Bulldozer\\{m}.bgsm" for m in RIOT_MATERIALS]


def riot_set(folder):
    """The same materials in one of the mod's other sets, where two of them have shorter names."""
    return [(f"Aries\\Bulldozer\\{m}.bgsm", f"Aries\\Bulldozer\\{folder}\\{m.removeprefix('Torso') if 'Small' in m else m}.bgsm")
            for m in RIOT_MATERIALS]


def riot_paints(part):
    colors = {"Standard": "0", "Reinforced": "1", "Shadowed": "1B", "Fiberglass": "2", "Polymer": "3"}
    return named(part + "_Material_", colors) | {name: riot_set(name) for name in ("Brotherhood", "Gunner")}


def emblems(part, names):
    return {shown: f"RiotArmor_{part}_{end}" for shown, end in names.items()}


def named(prefix, names):
    return {shown: prefix + end for shown, end in names.items()}


SUITS = {
    "Leather Armor": dict(
        base=["Armor_Raider_Underarmor"],
        limbs=limbs("Armor_Leather"),
        sizes={"Light": "mod_armor_Leather_*_Size_A", "Medium": "mod_armor_Leather_*_Size_B", "Heavy": "mod_armor_Leather_*_Size_C"},
        paints={"Brown": None, "Shadowed": "mod_armor_Leather_*_Material_3B", "White": WHITE},
        extras={}),
    "Metal Armor": dict(
        base=["Armor_Raider_Underarmor"],
        limbs=limbs("Armor_Metal"),
        sizes={"Light": METAL + "Size_A", "Medium": METAL + "Size_B", "Heavy": METAL + "Size_C"},
        paints={"Standard": None, "Painted": METAL + "Material_1", "Enameled": METAL + "Material_2", "Shadowed": METAL + "Material_2B",
                "Alloyed": METAL + "Material_3", "Polished": METAL + "Material_4"},
        extras={}),
    "Combat Armor": dict(
        base=["ClothesFatiguesPreWar"],
        limbs=limbs("Armor_Combat"),
        sizes={"Light": COMBAT + "Size_A", "Medium": COMBAT + "Size_B", "Heavy": COMBAT + "Size_C"},
        paints={"Standard": COMBAT + "Material_0", "Reinforced": COMBAT + "Material_1", "Shadowed": COMBAT + "Material_1B",
                "Fiberglass": COMBAT + "Material_2", "Polymer": COMBAT + "Material_3", "Torso/BoS Markings": COMBAT + "Material_0B",
                "Minutemen Blue": ("tumba_mm_armor_collection.esp", 0x00004B)},
        palette=["armor\\combat\\CombatArmor_Torso.BGSM", "armor\\combat\\CombatArmor_Arm.BGSM", "armor\\combat\\CombatArmor_Leg.BGSM",
                 "armor\\combat\\ChestDecalStar.BGSM"],
        coats={"Fatigues": {"Standard": None, **CAMOS}},
        extras={}),
    "BoS Recon Armor": dict(
        base=["CROSSArmor_Bos_Gloves"],
        limbs={}, sizes={}, paints={},
        styles={"Coat": ("CROSSArmor_Bos_LongCoat", {
                    "Full Overcoat": ("CROSSomod_Bos_Longcoat_AddonIndex_4", ["Coat Belt", "Armband"]),
                    "Short Coat": ("CROSSomod_Bos_Longcoat_AddonIndex_3", ["Coat Belt", "Armband"]),
                    "Long Vest": ("CROSSomod_Bos_Longcoat_AddonIndex_2", ["Coat Belt"]),
                    "Short Vest": ("CROSSomod_Bos_Longcoat_AddonIndex_1", ["Coat Belt"]),
                    "No Coat": (None, [])}),
                "Undershirt": ("CROSSArmor_Bos_Outfit", {
                    "T-Shirt": ("CROSSomod_Bos_Outfit_AddonIndex_1", []),
                    "No T-Shirt": ("CROSSomod_Bos_Outfit_AddonIndex_2", [])})},
        coats={"Color": {"Standard": "CROSSomod_Bos_Material_Standard", "Officer": "CROSSomod_Bos_Material_Officer"}},
        extras={"Belt": {"Belt": "bos_belt", "Belt with Pouches": "bos_pouches"}, "Radio": {"Radio": "bos_radio"},
                "Coat Belt": {"Coat Belt": "bos_coatbelt"}, "Armband": {"Armband": "bos_armband"}}),
    "IEX Expedition Suit": dict(
        base=["CROSSArmo_ret_gloves01"],
        limbs={}, sizes={}, paints={},
        styles={"Jacket": ("CROSSArmo_ret_outfit01", {
                    "Closed Jacket": ("CROSSomod_Outfit_AddonIndex_1", []),
                    "Kellogg": ("CROSSomod_Outfit_AddonIndex_2", []),
                    "Open Jacket": ("CROSSomod_Outfit_AddonIndex_3", ["T-Shirt"]),
                    "No Jacket": ("CROSSomod_Outfit_AddonIndex_4", ["T-Shirt"]),
                    "Loose Open Jacket": ("CROSSomod_Outfit_AddonIndex_5", ["T-Shirt"]),
                    "Loose": ("CROSSomod_Outfit_AddonIndex_6", []),
                    "Loose, No Jacket": ("CROSSomod_Outfit_AddonIndex_7", ["T-Shirt"])})},
        coats={"Color": {"Classic Institute": "CROSSomod_skin_0Default", "Modern Institute": "CROSSomod_skin_ModernInst", "Synth Retention": "CROSSomod_skin_SRB"},
               "Arm Patch": {"Classic Institute": "CROSSomod_outfitpatch_01_classicInst", "Modern Institute": "CROSSomod_outfitpatch_02_modernInst",
                             "Synth Retention": "CROSSomod_outfitpatch_srb", "Army": "CROSSomod_outfitpatch_Army", "Pre-War Flag": "CROSSomod_outfitpatch_PreWarFlag",
                             "Medic, Red": "CROSSomod_outfitpatch_medicred", "Medic, Blue": "CROSSomod_outfitpatch_medicblue", "BoS": "CROSSomod_outfitpatch_03_BoS",
                             "Minutemen": "CROSSomod_outfitpatch_04_Minutemen", "Gunners": "CROSSomod_outfitpatch_05_Gunner", "Enclave": "CROSSomod_outfitpatch_06_Enclave",
                             "Railroad": "CROSSomod_outfitpatch_07_Railroad", "Outcasts": "CROSSomod_outfitpatch_outcast"}},
        extras={"Belt": {"Belt": "iex_belt", "Kellogg's Belt": "iex_kellogg", "Belt with Mask": "iex_maskbelt"}, "T-Shirt": {"T-Shirt": "iex_shirt"}}),
    "Riot Armor": dict(
        base=["Armor_Riot_Underarmor"],
        limbs=limbs("Armor_Riot"),
        sizes={"Light": "mod_armor_Riot_*_Size_A", "Medium": "mod_armor_Riot_*_Size_B", "Heavy": "mod_armor_Riot_*_Size_C"},
        without=[("Torso", "Heavy")],
        paints=riot_paints("mod_armor_Riot_*"),
        palette=RIOT_PALETTE,
        coats={"Gorget Logo": emblems("Gorget", {"Boston Police": "BPD", "No": "Null", "Gunners": "Gunners", "Brotherhood": "Brotherhood",
                                                 "Minutemen": "Minutemen", "Railroad": "Railroad", "Elite Riot": "EliteRiot",
                                                 "HalluciGen": "Hallucigen", "Bomb Disposal": "BombDisposal", "Diamond City": "DC", "Enclave": "Enclave"}),
               "Chest Emblem": emblems("Chest", {"Boston Police": "BPD", "No": "Null", "Gunners": "Gunners", "Minutemen": "Minutemen",
                                                 "HalluciGen": "Hallucigen", "Knight": "Knight", "Knight Sergeant": "KnightSergeant",
                                                 "Knight Corporal": "KnightCorporal", "Knight Lieutenant": "KnightLieutenant",
                                                 "Knight Captain": "KnightCaptain", "Knight Commander": "KnightCommander",
                                                 "Paladin": "KnightPaladin", "Enclave": "Enclave", "Ranger": "Ranger",
                                                 "Diamond City": "DC", "Sinner's": "Sinner"})},
        extras={}),
    # The shell is always on. The masks, eye mods and lamps are the mod's own meshes, which clip onto it.
    "Riot Helmet": dict(
        head="Plating", base=[], limbs={}, sizes={}, paints={}, extras={},
        keywords=["ArmorBodyPartHead"],
        styles={"Plating": ("Armor_Riot_Helmet", {shown: ("mod_armor_Riot_Helmet_" + end, []) for shown, end in
                    {"No Armor Plating": "NoPlating", "Armor Plating": "Plating", "Tactical Mask": "NoPlatingTactical",
                     "Tactical Mask with Armor Plating": "PlatingTactical"}.items()})},
        meshes={"Mask": named("mod_armor_Riot_Helmet_",
                    {"Visor": "Visor", "No Mask": "NoMask", "Riot Mask": "Mask", "Plated Riot Mask": "MaskHeavy", "Light Riot Mask": "MaskScout",
                     "Elite Riot Mask": "MaskElite", "Elite Riot Mask Mk. II": "MaskEliteMk2", "Prototype Riot Mask": "MaskAdvanced"}),
                "Eye Mod": named("mod_armor_Riot_Helmet_",
                    {"No Eye Mod": "VisionNull", "Night Vision Goggles": "NightVisionExternal", "Night Vision Lenses": "NightVisionLens",
                     "Infrared Targeter": "HunterVisionExternal", "Infrared Lenses": "HunterVisionLens",
                     "Thermal Goggles": "ThermalVisionExternal", "Thermal Lenses": "ThermalVisionLens"}),
                "Headlamp": named("Armor_Riot_Helmet_",
                    {"Headlamp": "Headlamp", "No Headlamp": "NoHeadlamp", "Bright Headlamp": "HeadlampBright", "Tactical Red Headlamp": "HeadlampRed",
                     "Orange Headlamp": "HeadlampOrange", "Green Headlamp": "HeadlampGreen", "Blue Headlamp": "HeadlampBlue",
                     "Purple Headlamp": "HeadlampPurple"})},
        coats={"Color": riot_paints("mod_armor_Riot_Helmet"),
               "Symbol": emblems("Helmet", {"Boston Police": "BPD", "No": "Null", "You're Fucked": "Gunners", "Shark Jaws": "Gunners1",
                                            "Kill Count": "Gunners2", "Minutemen": "Minutemen", "HalluciGen": "Hallucigen", "Diamond City": "DC"})},
        palette=RIOT_PALETTE),
    # A helmet: no pieces of its own, only what is chosen. The mod's own headlamp, headset and canisters fit the slots that
    # a choice opens.
    "BoS Recon Helmet": dict(
        head="Helmet", base=[], limbs={}, sizes={}, paints={}, extras={},
        keywords=["ArmorBodyPartHead", "CROSSma_bos", "CROSSma_bos_Helmet", "CROSSma_bos_Gasmask"],
        styles={"Helmet": ("CROSSArmor_Bos_Helmet", {
                    name: (f"CROSSomod_Bos_Helmet_AddonIndex_{n}", ["CROSSap_HeadLamp", "CROSSap_Headset"])
                    for n, name in enumerate(["Helmet, Goggles Down", "Helmet, Goggles Up", "Plain Helmet"], 1)}),     # always on: the item hides the hair
                "Eyewear": ("CROSSArmor_Bos_Glasses", {"No Eyewear": (None, [])} | {
                    name: (f"CROSSomod_Bos_Glasses_AddonIndex_{n}", [])
                    for n, name in enumerate(["Shades", "Loose Goggles, Up", "Loose Goggles, Down"], 1)}),
                "Gas Mask": ("CROSSArmor_Bos_Gasmask", {"No Gas Mask": (None, [])} | {
                    name: (f"CROSSomod_Bos_Gasmask_AddonIndex_{n}", ["CROSSap_Gasmask_Cannister"])
                    for n, name in enumerate(["Gas Mask", "Gas Mask with Strap"], 1)})},
        coats={"Color": {"Standard": "CROSSomod_Bos_Material_Standard", "Officer": "CROSSomod_Bos_Material_Officer"}}),   # the others are placeholders
}
