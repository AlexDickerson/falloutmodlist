"""The suits. Pieces and looks are editor IDs, as in tools/outfits/outfits.txt.

base     pieces that every version of the suit has
limbs    zone: the armor piece it can wear
sizes    name: look. * becomes Torso, Arm or Leg. The class (light, medium, heavy) comes from IronManArmorTiers.esp.
paints   name: look, a list of (material, replacement), or the (plugin, number) of a material swap. None is the armor's own color. "Torso/Name" is only for the torso.
palette  the materials that a paint colors when it is only a position on the armor's color palette
styles   attach point name: (armor piece, {name: (look, attach points that it brings)}). The first one is the default.
coats    attach point name: {name: look}, or as in paints a material swap or None. For the whole suit; the first one is the default.
size_armor  size: {zone: armor piece}, for families whose sizes are separate armors rather than looks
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


def gunner(pattern, names):
    return {shown: (pattern.replace("*", end), []) for shown, end in names.items()}


def gunner_paints(coa=False):
    """Green is how the meshes come."""
    names = {"Red Paint": "Red", "Children of Atom Paint": "CoA", "Woodland Camo Paint": "CamoWoodland", "Grey Paint": "Grey",
             "Atomic Camo Paint": "CamoCoA", "Wasteland Camo Paint": "CamoWasteland", "Dark Grey Paint": "DarkGrey", "Blue Paint": "Blue",
             "Orange Paint": "Orange"}
    if not coa:
        del names["Children of Atom Paint"]
    return {"Green Paint": None, **{shown: f"Mod_armor_Infantry_paint_{end}_TGC" for shown, end in names.items()}}


def gunner_decals(own):
    """The one the armor comes with is first."""
    names = {"No Decal": "None", "Army Decal": "Army", "Brotherhood Decal": "BOS", "Atom Cats Decal": "Atomcats",
             "Deathclaw Decal": "Deathclaw", "Enforcer Decal": "Circle", "Sharpshooter Decal": "Beret", "Engineer Decal": "Engineer",
             "Infantry Decal": "Hat", "Power Armor Decal": "PA", "Marauder Decal": "Skull", "Raider Decal": "Weird", "Minutemen Decal": "MM"}
    first, = (shown for shown, end in names.items() if end == own)
    return {shown: "Mod_Armor_TGC_Emblem_" + names[shown] for shown in [first, *(n for n in names if n != first)]}


def ranger_pieces(elite):
    """What the Ranger mod wears over its coats, each its own armor there. Elite pieces go with the riot coat."""
    def plate(where, raider, metal, best):
        names = {f"No {where} Plate": None, f"Raider {where} Plate": raider, f"Metal {where} Plate": metal}
        return names | ({f"Elite {where} Plate": best} if elite else {})

    pieces = {"Torso Plate": plate("Torso", "Armor_NVRanger_RaiderTorso", "Armor_NVRanger_MetalTorso", "Armor_Elite_Torso"),
              "Harness": {"No Harness": None, "Leather Harness": "Armor_NVRanger_LeatherHarness"},
              "Left Arm Plate": plate("Left Arm", "Armor_NVRanger_RaiderArm_L", "Armor_NVRanger_MetalArm_L", "Armor_Elite_ArmLeft"),
              "Right Arm Plate": plate("Right Arm", "Armor_NVRanger_RaiderArm_R", "Armor_NVRanger_MetalArm_R", "Armor_Elite_ArmRight")}
    if elite:
        pieces |= {f"{side} Leg Plate": {f"No {side} Leg Plate": None, f"Elite {side} Leg Plate": f"Armor_Elite_Leg{side}"}
                   for side in ("Left", "Right")}
    for side, end in (("Left", "L"), ("Right", "R")):
        pieces[f"{side} Bandolier"] = {f"No {side} Bandolier": None, f"{side} Bandolier": f"Armor_NVRanger_Bandolier{end}",
                                       f"{side} 10mm Bandolier": f"Armor_NVRanger_Bandolier{end}10mm"}
        pieces[f"{side} Pouches"] = {f"No {side} Pouches": None, f"{side} Pouches": f"Armor_NVRanger_Bandolier{end}Bags"}
    return pieces


def ranger_coats():
    """The mod's decals change a material that neither coat has, and its leathers one that the riot coat doesn't have."""
    return {"Color": {"Standard Leather": None, **named("rangercoat_", {"Desert Camo": "DesCamo", "Tycho Leather": "TychoLeather",
                                                                       "Black Leather": "BlackLeather"})}}


def ranger_head():
    """The mask is its own armor in the mod, and the lamp behind its lenses an attachment of the mask.

    Only the red one shows. The others are for what they do to the wearer's sight, which parts don't carry."""
    return dict(
        second=True, head="Shell", limbs={}, sizes={}, paints={}, extras={},
        pieces={"Mask": {"No Mask": None, "Ranger Mask": "Armor_RangerMask", "Basic Riot Mask": "Armor_RangerMaskBasRiot",
                         "Advanced Riot Mask": "Armor_RangerMaskAdvRiot", "Elite Riot Mask": "Armor_RangerMaskEliteRiot",
                         "Tanner's Rebreather": "Armor_RangerMaskT"}},
        meshes={"Visor": {"Clear Lenses": None, "Red Lenses": "rangermask_PredaVisor"}})


def nuka(family, size, end=""):
    """A Nuka-World family's limbs. Its arms and legs come in numbered or lettered cuts; end picks one for each."""
    arm, leg = end if isinstance(end, tuple) else (end, end)
    stem = f"DLC04_Armor_{family}_{size}_"
    return {"Torso": stem + "Torso", "Left Arm": stem + "ArmLeft" + arm, "Right Arm": stem + "ArmRight" + arm,
            "Left Leg": stem + "LegLeft" + leg, "Right Leg": stem + "LegRight" + leg}


def nuka_suit(family, limbs_light, limbs_heavy, under, **more):
    return dict(third=True, base=[], limbs=limbs_light, sizes={"Light": None, "Heavy": None}, size_armor={"Heavy": limbs_heavy},
                paints={}, extras={},
                pieces={"Underclothes": {shown: f"DLC04_Armor_{family}_Underarmor_{n}" for shown, n in under.items()}}, **more)


def cross(prefix, names):
    return {shown: prefix + end for shown, end in names.items()}


def db507_colors():
    return {"Color": cross("CROSSomod_skin_", {
        "Atom's Chosen": "CoA", "Default": "0Default", "Enclave": "Enclave", "Vault-Tec Security": "Vault", "Brotherhood": "BoS",
        "Army Camo": "ArmyCamo", "Minutemen": "MM", "Bush Camo": "BushCamo", "Drab": "Drab", "Modern Institute": "ModernInst",
        "Classic Institute": "ClassicInst", "Kommando Camo": "KommandoCamo", "Urban Camo": "UrbanCamo", "Outcast": "Outcast",
        "Railroad": "RR"})}


def db507_plate(where, end):
    armor = f"CROSSArmo_coa_Armor_{end}"
    return {f"No {where} Armor": None, f"Half {where} Armor": (armor, "CROSSomod_Armor_AddonIndex_1"),
            f"Full {where} Armor": (armor, "CROSSomod_Armor_AddonIndex_2")}


def secret_service_paints():
    """Standard is how the meshes come, and the same as the mod's base paint."""
    return {"Standard": None, **named("XXX_om_SS_Armor_", {
        "Desert": "Desert", "Desert Mk. II": "Desert_1", "Forest": "Forest", "Navy": "Navy", "Urban": "Urban",
        "Woodland": "Woodland", "Military": "Military"})}


def on(zones, shown, look):
    """A paint that only some pieces take."""
    return {f"{zone}/{shown}": look for zone in zones}


def enforcer_head():
    return {"Color": {"Enforcer Paint": "Enforcer_Material_Minuteman", "No Paint": "Enforcer_Material_NoPaint"}}


def heavy_bos_decals():
    names = {"No Decal": "No"}
    for shown, end in {"Brotherhood": "BoS", "Enclave": "Enclave", "Institute": "Institute", "Minutemen": "Minutemen", "Railroad": "Railroad",
                       "Star": "Star"}.items():
        names |= {f"{shown} Decal, {color}": f"{end}_{color.lower()}" for color in ("Black", "White")}
    names |= {"Outcast Decal": "outcast", "Vault-Tec Decal": "Vaulttec"}
    return named("Heavybos_decal_", names)


def heavy_bos_paints():
    return named("Heavybos_Paintjob_", {"Standard": "1_default", "Enclave": "2_grey", "Outcast": "3_outcast", "Red": "4_red",
                                        "Yellow": "5_yellow"})


def bos_uniform_color():
    return {"Color": {"Brotherhood Grey": None, "Scout Camo": [
        "New_Bos_Vest_Camo", "New_Bos_uniform_Camo", "New_Bos_arm_Camo", "New_Bos_leg_Camo", "New_Bos_bags_Camo", "New_Bos_gloves_Camo"]}}


def colors_2077():
    return {"Color": cross("CROSSomod_skin_", {"Default": "0Default", "Winter": "Winter", "Trauma Team": "Medic"})}


def flight_colors():
    return {"Color": cross("CROSSomod_skin_", {"Default": "0Default", "Enclave": "Enclave", "Brotherhood": "BoS", "Black": "Black",
                                              "Minutemen": "Blue", "Brown": "Brown", "Grey and Red": "GreyRed", "Green": "Green",
                                              "Institute": "Inst"})}


def pmc_cloth(part):
    return {f"{shown} {part}": f"omod_PMC_Outfit_{part}_Material_Swap_{end}" for shown, end in
            {"Grey": "Default", "OD": "OD", "Tan": "Sand", "Sand": "Sand_Camo", "CE": "OD_Camo", "Urban": "Grey_Camo", "Black": "Black"}.items()}


def mojave_colors():
    return {"Color": cross("CROSSomod_skin_", {"Default": "0Default", "Olive": "Olive", "Military": "Gunner"})}


def numbered(prefix, names):
    return {shown: prefix + end for shown, end in names.items()}


def stalker_jacket_colors():
    return numbered("XXX_om_Stalker_Jacket_", {f"{c} Jacket": e for c, e in {"Default": "Base", "Brown": "Brown", "Children of Atom": "CoA",
                                                "Grey": "Grey", "Sand": "Sand", "White": "White"}.items()})


def galactac():
    """Galac-Tac Redux's uniform and gear. The arm guards are limbs, with sizes and paints; the rest are pieces, each in
    a few colors, since one suit holds 32 of those."""
    ar, soft = "mod_armor_Ar500", {"Black": "Black", "Tan": "tan", "Green": "Green", "Coyote": "Coyote"}
    vests = {}
    for color, end in soft.items():
        for kind, kit in (("Soft Vest", "SoftvestKitloadout"), ("Soft Vest, Full Kit", "SoftvestKitFull")):
            vests[f"{color} {kind}"] = ("ar500vestsoft", f"{ar}_Softvest{end}", f"{ar}_Softvestpocketcolor{end}", f"{ar}_{kit}")
        vests[f"{color} Plate Carrier"] = ("ar500vest_GTPlates", f"{ar}_paint_{end}_GT", f"{ar}_paint_{end}_GTplates",
                                           f"{ar}_paint_{end}_GTpockets", f"{ar}_GTpockets")
    two = {"Black": ("black", "sBlack"), "Tan": ("tan", "Tan")}
    belts = {f"{color} {kind}": ("ar500Belt", f"{ar}beltwebcolor{low}", f"{ar}beltpocketcolor{low}", f"{ar}{kit}")
             for color, (low, _) in two.items() for kind, kit in (("Webbing Belt", "beltwebbingonly"), ("Belt Kit", "beltfullkit"))}
    packs = {f"{color} {kind}": (armor, f"{ar}_Backpackcolor{end}", f"{ar}_BackpackKitcolor{color}")
             for color, (_, end) in two.items()
             for kind, armor in (("Large Pack", "ar500Largebackpack"), ("Shooter's Pack", "ar500Shooterspack"), ("Small Pack", "ar500Smallbackpack"))}
    colors = ("Black", "Tan", "Green", "Coyote")
    return dict(
        third=True, repaints=True, painted_pieces=True, base=["AR500uniform"], extras={},
        limbs={"Left Arm": "ar500GTLeftArmlite", "Right Arm": "ar500GTRightArmlite"},
        sizes={"Shoulder": f"{ar}_armLitehalf", "Bracer": f"{ar}_armLitefull", "Heavy": None},
        size_armor={"Heavy": {"Left Arm": "ar500GTLeftArmsoftarmorheavy", "Right Arm": "ar500GTRightArmsoftheavy"}},
        paints={"Black": None} | {c: f"{ar}Arm_paint_{c}" for c in colors[1:]},
        coats={"Pants": {f"{c} Pants": f"{ar}_clothes{c.lower()}" for c in colors},
               "Shirt": {f"{c} Shirt": f"{ar}_clothes{c}shirt" for c in colors}},
        pieces={"Vest": vests | {"No Vest": None},
                "Gloves": {f"{c} Gloves": ("ar500Gloves", f"{ar}_Glove{c}") for c in ("Black", "Tan")} | {"No Gloves": None},
                "Belt": belts | {"No Belt": None},
                "Backpack": {"No Pack": None} | packs,
                "Neck Cover": {"No Shemagh": None, "Shemagh": "ar500Shemagh_cape"}})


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
        extras={"Belt": {"Belt": "iex_belt", "Kellogg's Belt": "iex_kellogg", "Belt with Mask": "iex_maskbelt"}, "T-Shirt": {"T-Shirt": "iex_shirt"}},
        under=("T-Shirt",)),     # the shirt comes with every open or missing jacket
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
    # Heads whose helmet is itself a mesh on an empty model, so it is a part with one choice. Each list starts with what the mod puts on.
    "BSAA Operator Helmet": dict(
        head="Helmet", base=["Helmet_BSAA_Helmet_Re6"], limbs={}, sizes={}, paints={}, extras={},
        
        meshes={"Helmet": {"Operator Helmet": "omod_BSAA_Helmet_Re6"},
                "Balaclava": {"Balaclava": "omod_BSAA_Helmet_Re5_Balaclava_On", "No Balaclava": "omod_BSAA_Helmet_Re5_Balaclava_Off"},
                "Goggles": {"No Goggles": "omod_BSAA_Helmet_Re6_Goggles_Off", "Goggles, Up": "omod_BSAA_Helmet_Re6_Goggles_Up",
                            "Goggles, Down": "omod_BSAA_Helmet_Re6_Goggles_Down"},
                "Nightvision": {shown: "omod_BSAA_Helmet_Re6_NVG_" + end for shown, end in {
                    "Nightvision Binocular Up": "Up_Bino", "Nightvision Binocular Down": "Down_Bino", "Nightvision Monocular Up": "Up_Mono",
                    "Nightvision Monocular Down": "Down_Mono", "No Nightvision": "Off"}.items()},
                "Lamp": {"Lamp": "omod_BSAA_Helmet_Re6_Lamp_On", "No Lamp": "omod_BSAA_Helmet_Re6_Lamp_Off"}}),
    "BSAA Infantry Helmet": dict(
        head="Helmet", base=["Helmet_BSAA_Helmet_Re5"], limbs={}, sizes={}, paints={}, extras={},
        
        meshes={"Helmet": {"Infantry Helmet": "omod_BSAA_Helmet_Re5"},
                "Balaclava": {"Balaclava": "omod_BSAA_Helmet_Re5_Balaclava_On", "No Balaclava": "omod_BSAA_Helmet_Re5_Balaclava_Off"},
                "Eyewear": {"No Goggles or Visor": "omod_BSAA_Helmet_Re5_Goggles_Off"} | {
                    shown: "omod_BSAA_Helmet_Re5_" + end for shown, end in {
                        "Goggles, Up": "Goggles_Up", "Goggles, Down": "Goggles_Down", "Riot Visor, Up": "Riot_Visor_Up", "Riot Visor, Down": "Riot_Visor_Down"}.items()},
                "Nightvision": {shown: "omod_BSAA_Helmet_Re6_NVG_" + end for shown, end in {
                    "No Nightvision": "Off", "Nightvision Binocular Up": "Up_Bino", "Nightvision Binocular Down": "Down_Bino",
                    "Nightvision Monocular Up": "Up_Mono", "Nightvision Monocular Down": "Down_Mono"}.items()},
                "Lamp": {"No Lamp": "omod_BSAA_Helmet_Re6_Lamp_Off", "Lamp": "omod_BSAA_Helmet_Re6_Lamp_On"}}),
    "BSAA Operator Headgear": dict(
        head="Balaclava", base=["Helmet_BSAA_Headgear_Operator"], limbs={}, sizes={}, paints={}, extras={},
        
        meshes={"Balaclava": {"Balaclava": "omod_BSAA_Headgear_Operator_Balaclava"},
                "Headgear": {shown: "omod_BSAA_Headgear_Operator_" + end for shown, end in {
                    "Cap": "Cap", "Beanie": "Beanie", "Cap with Goggles": "Cap_G", "Cap with Goggles and Headset": "Cap_G_H",
                    "Beret with Headset": "Beret_H", "Beret with Goggles and Headset": "Beret_G_H", "Goggles and Headset": "G_H"}.items()}}),
    # The mod's "Pants" and "Shirt" camos of this headgear are its helmet cover and balaclava. "No Headgear" is left out, and so is
    # its raised PVS-7 for goggles, which hangs in the air in front of the helmet.
    "Gunner Militia Headgear": dict(
        head="Helmet", base=["GM_Helmet_0"], limbs={}, sizes={}, paints={}, extras={},
        meshes={"Helmet": {shown: "omod_CPA_H_1_" + end for shown, end in {
                    "Helmet": "Helmet_1", "Helmet Without Straps": "Helmet_2", "Helmet Bush": "Helmet_3", "Helmet Bush Prototype": "Helmet_4",
                    "Riot Helmet": "Helmet_5", "UDT Headset": "Helmet_6", "Fast Helmet": "Helmet_7", "Fast Helmet with Headset": "Helmet_8",
                    "Brodie Helmet": "Helmet_9", "Helmet with UDT": "Helmet_10", "Beret": "Beret_0", "Beret with Headset": "Beret_1"}.items()},
                "Balaclava": named("omod_CPA_H_0_Balaclava_", {"Balaclava, One Hole": "1", "Balaclava, Three Holes": "2", "No Balaclava": "0"}),
                "Goggles": named("omod_CPA_H_3_", {"No Goggles": "No_Googles", "Goggles, Up": "Googles_Up_0", "Goggles, Down": "Googles_Down_0",
                    "Goggles, Up (for PVS-7)": "Googles_Up_1", "Riot Visor, Up": "Riot_Visor_Up", "Riot Visor, Down": "Riot_Visor_Down"}),
                "Nightvision": named("omod_CPA_H_2_", {"No Nightvision": "NVG_0", "Nightvision Frame": "NVG_Frame_0", "PVS-7 Down": "NVG_On",
                    "PVS-7 Up": "NVG_Off", "PVS-7 Down, over Goggles": "NVG_On_Goggles",
                    "GPNVG-18 Down": "GPNVG_On", "GPNVG-18 Up": "GPNVG_Off"}),
                "Gas Mask": named("omod_CPA_H_4_", {"No Gas Mask": "Gasmask_0", "M40 Gas Mask": "GasMask_1", "MCU-2/P Gas Mask": "GasMask_2",
                    "GP5 Gas Mask": "GasMask_3", "GP5 Gas Mask with Bag": "GasMask_4", "GP5 Gas Mask with Hose": "GasMask_5"})},
        coats={"Helmet Camo": named("omod_CPA_Outfit_MatSwap_Pants_", {
                    "CE Helmet Camo": "1", "Gendarmerie Helmet Camo": "2", "Tundra Helmet Camo": "3", "USEC Helmet Camo": "4", "Black CE Helmet Camo": "5"}),
               "Balaclava Camo": named("omod_CPA_Outfit_MatSwap_Shirt_", {
                    "Gendarmerie Balaclava Camo": "3", "CE Balaclava Camo": "1", "Grey Balaclava Camo": "2", "Tundra Balaclava Camo": "4",
                    "USEC Balaclava Camo": "5", "Black CE Balaclava Camo": "6"}),
               "Beret": named("omod_CPA_Beret_Matswap_", {"Red Beret": "STD", "Black Beret": "Black", "Blue Beret": "Blue", "Green Beret": "Green"}),
               "Mask": named("omod_CPA_GM_", {"White/Grey Gas Mask": "Default", "Black Gas Mask": "Black"})}),
    # The Gunner Collection's armors are whole meshes that its configuration picks. Its linings only change numbers, so they are
    # not parts. The mk II combat armor and helmet have nothing that changes their look.
    "Gunner Infantry Armor": dict(
        second=True, whole="Configuration", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Configuration": ("Armor_Infantry_TGC", gunner("Mod_armor_Infantry_config_*_TGC", {
                    "Basic Configuration": "Basic", "Scout Configuration": "Scout", "Assault Configuration": "Assault",
                    "Trooper Configuration": "Trooper", "Recon Configuration": "Recon", "Vanguard Configuration": "Vanguard",
                    "Flamer Configuration": "Flamer", "Trader Configuration": "Trader", "Ghillie Suit Configuration": "Ghillie",
                    "Lightweight Configuration": "Light"}))},
        coats={"Paint": gunner_paints(coa=True), "Decal": gunner_decals("Hat")}),
    "Gunner Infantry Helmet": dict(
        second=True, head="Configuration", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Configuration": ("Armor_InfantryH_TGC", gunner("Mod_armor_InfantryH_Config_*_TGC", {
                    "Basic Helmet": "Basic", "Vanguard Helmet": "Vanguard", "Scout Helmet": "Scout", "Heavy Assault Helmet": "Assault",
                    "Ghillie Suit Helmet": "Ghillie"}))},
        coats={"Paint": gunner_paints(), "Decal": gunner_decals("Hat")}),
    "Gunner Heavy Assault Armor": dict(
        second=True, repaints=True, base=["Armor_HeavyAssault_Torso_TGC"], limbs={}, sizes={}, paints={}, extras={},
        coats={"Paint": gunner_paints(coa=True)}),
    "Gunner Heavy Flamer Helmet": dict(
        second=True, head="Configuration", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Configuration": ("Armor_HflamerH_TGC", {"Flamer Helmet": ("Mod_armor_InfantryH_Null_TGC", [])})},
        coats={"Paint": gunner_paints(coa=True), "Decal": gunner_decals("Engineer")}),
    "Gunner Tactical Armor": dict(
        second=True, whole="Configuration", base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Configuration": ("Armor_Tactical_TGC", gunner("mod_armor_Tactical_*_TGC", {
                    "Armored Configuration": "Size2", "Lightweight Configuration": "Size1"}))}),
    "Gunner Tactical Helmet": dict(
        second=True, head="Configuration", base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Configuration": ("Armor_TacticalH_TGC", gunner("mod_armor_TacticalH_*_TGC", {
                    "Basic Helmet": "Size1", "Helmet and Goggles": "Size2", "Full Helmet": "Size3"}))}),
    "Gunner Kevlar Armor": dict(
        second=True, whole="Configuration", base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Configuration": ("Armor_Kevlar_TGC", gunner("mod_armor_Kevlar_*_TGC", {
                    "Light Kevlar": "Size1", "Medium Kevlar": "Size2", "Heavy Kevlar": "Size3"}))}),
    "Gunner Kevlar Helmet": dict(
        second=True, head="Configuration", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Configuration": ("Armor_KevlarH_TGC", gunner("mod_armor_KevlarH_*_TGC", {
                    "Basic Helmet": "Size1", "Helmet and Goggles": "Size2", "Full Helmet": "Size3"}))},
        coats={"Decal": gunner_decals("Skull")}),
    # The Chosen of Atom mod's DB-507: clothes and plates that it sells apart. Its head modules only change what the wearer
    # sees. One color covers everything here.
    "DB-507 Suit": dict(
        second=True, whole="Legwear", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Legwear": ("CROSSArmo_coa_Outfit01", {
                    f"{cut} with {harness}": (["CROSSomod_Outfit_Pants_IndexMod_0" + pants, "CROSSomod_Outfit_Belt_Toggle_" + belt], [])
                    for cut, pants in (("Pants", "1"), ("Shorts", "2"))
                    for harness, belt in (("Pocketed Harness", "Enabled_10"), ("Harness", "Disabled_00"), ("Belt", "Enabled_20"))})},
        pieces={"Chest Armor": {"No Chest Armor": None, "Chest Armor": "CROSSArmo_coa_Armor_Chest"},
                "Left Arm Armor": db507_plate("Left Arm", "Arm_Left"), "Right Arm Armor": db507_plate("Right Arm", "Arm_Right"),
                "Left Leg Armor": db507_plate("Left Leg", "Leg_Left"), "Right Leg Armor": db507_plate("Right Leg", "Leg_Right"),
                "Overcoat": {"No Overcoat": None} | {
                    f"{coat}{hood}": ("CROSSArmo_coa_Overcoat01", "CROSSomod_Overcoat_SleevesIndex_" + sleeves, "CROSSomod_Overcoat_HoodIndex_" + up)
                    for coat, sleeves in (("Overcoat", "1"), ("Sleeveless Overcoat", "2"))
                    for hood, up in (("", "00"), (" with Hood", "10"))},
                "Gloves": {"Gloves": "CROSSArmo_coa_Gloves01"}},       # the suit covers the hands, so they are never off
        coats=db507_colors() | {"Patch": {"No Patch": "CROSSomod_outfitpatch_Blank", **cross("CROSSomod_outfitpatch_", {
            f"{shown} Patch": end for shown, end in {
                "Army": "Army", "Pre-War Flag": "PreWarFlag", "Modern Institute": "modernInst", "Gunner": "Gunner", "Railroad": "Railroad",
                "Red Medic": "medicred", "Blue Medic": "medicblue", "Synth Retention": "srb", "Outcasts": "outcast", "Brotherhood": "BoS",
                "Minutemen": "Minutemen", "Classic Institute": "classicInst", "Enclave": "Enclave", "PLA": "PLA", "Talon": "Talon",
                "NCR Flag": "NCRFLAG", "NCR Ranger": "NCRranger", "NCR Ranger Alternate": "NcrRangerAlt", "Vault 88": "88",
                "Vault 111": "111"}.items()})}}),
    "DB-507 Helmet": dict(
        second=True, head="Helmet", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Helmet": ("CROSSArmo_coa_Helmet01", {"Open Helmet": ("CROSSomod_Helmet_Index01", []),
                                                      "Visored Helmet": ("CROSSomod_Helmet_Index02", [])})},
        pieces={"Mask": {"No Mask": None, "Mask": ("CROSSArmo_coa_Mask01", "CROSSomod_Mask_AddonIndex_1"),
                         "Mask without Straps": ("CROSSArmo_coa_Mask01", "CROSSomod_Mask_AddonIndex_2")}},
        coats=db507_colors() | {"Mask Glass": cross("CROSSomod_maskglass_", {
            f"{shown} Mask Glass": end for shown, end in {
                "Black": "Black", "Gold": "Gold", "Blue": "Blue", "Orange": "Red"}.items()})}),       # the rest look the same as black
    # The Courser mod's Strigidae. Its other colors are low-resolution placeholders, and its helmet modules and headlamps only
    # change what the wearer sees or what a light shows. Its leggings differ only under the pants, and its white visor light is
    # orange. The neck covers made for women don't show on a man, and couldn't be checked.
    "Strigidae Suit": dict(
        second=True, whole="Legwear", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Legwear": ("CROSSArmor_CE_Outfit01", {shown: ("CROSSomod_CE_Outfit_AddonIndex_" + end, []) for shown, end in
                    {"Pants": "4", "Leggings": "1"}.items()})},
        meshes={"Neck Cover": {"No Neck Cover": "CROSSomod_CE_TorsoNeck_Disabled", **cross("CROSSomod_CE_TorsoNeck_", {
                    "Short Neck Cover": "Enabled_m", "Tall Neck Cover": "EnabledTall_m",
                    "Short Neck Cover, Female Fit": "Enabled", "Tall Neck Cover, Female Fit": "EnabledTall"})}},
        pieces={"Overcoat": {"No Overcoat": None} | {shown: ("CROSSArmor_CE_LongCoat01", "CROSSomod_CE_Longcoat_AddonIndex_" + end)
                    for shown, end in {"Full Overcoat": "1", "Sleeveless Overcoat": "2", "Short Coat": "3", "Sleeveless Short Coat": "4"}.items()},
                "Armguards": {shown: ("CROSSArmor_CE_Gloves01", "CROSSomod_CE_Gloves_AddonIndex_" + end)
                    for shown, end in {"Full Armguards": "2", "Gloves": "1", "Armguards without Gloves": "3"}.items()}},
        coats={"Color": cross("CROSSomod_CE_Material_", {"Standard Issue": "Brown", "Residential": "White"})}),
    "Strigidae Visor": dict(
        second=True, head="Shell", repaints=True, base=["CROSSArmor_CE_Helmet01"], limbs={}, sizes={}, paints={}, extras={},
        coats={"Color": cross("CROSSomod_CE_Material_", {"Standard Issue": "Brown", "Residential": "White"}),
               "Visor Light": cross("CROSSomod_CE_VisorEffect_", {
                    "Orange Visor Light": "Orange", "No Visor Light": "Disabled", "Red Visor Light": "Red", "Green Visor Light": "Green",
                    "Yellow Visor Light": "Yellow", "Blue Visor Light": "Blue"})}),
    # TheKite's Handmaiden. Its shirtless cuts are left out, and its underwear is always on. The corset and the garter are under
    # the shirt and vest, where they don't show on a man, and neither do the suspenders made for women.
    "Handmaiden Suit": dict(
        second=True, whole="Legwear", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Legwear": ("CROSSArmor_hm_Outfit01", {shown: ("CROSSomod_hm_Outfit_AddonIndex_" + end, []) for shown, end in
                    {"Pants and Shirt": "1"}.items()})},
        meshes={"T-Shirt": {"Underwear": "CROSSomod_hm_Torso_Underwear_Enabled"},
                "Suspenders": {"No Suspenders": "CROSSomod_hm_Torso_suspenders_Disabled",
                               "Suspenders": "CROSSomod_hm_Torso_suspenders_enabled_m",
                               "Suspenders, Female Fit": "CROSSomod_hm_Torso_suspenders_enabled"},
                "Lamp": {"No Lamp": "CROSSomod_hm_lamp_Disabled", "Back Right Lamp": "CROSSomod_hm_lamp_BackRight",
                         "Front Left Lamp": "CROSSomod_hm_lamp_FrontLeft"}},
        pieces={"Overcoat": {"No Overcoat": None} | {shown: ("CROSSArmor_hm_LongCoat01", "CROSSomod_hm_Longcoat_AddonIndex_" + end)
                    for shown, end in {"Buttoned Overcoat": "1", "Open Overcoat": "2", "Buttoned Short Coat": "3", "Open Short Coat": "4",
                                       "Buttoned Cutoff Coat": "5", "Open Cutoff Coat": "6"}.items()},
                "Gloves": {"Gloves": "CROSSArmor_hm_Gloves01"}},
        coats={"Color": {"Black and Grey": "CROSSomod_skin_BlackGrey_standard", "White and Red": "CROSSomod_CE_Material_White",
                         "Private Eye Tan": "CROSSomod_skin_tan"},
               "Lamp Color": cross("CROSSomod_hm_lampmat_", {
                    "Black Lamp Glass": "black", "Red Lamp Glass": "red", "Green Lamp Glass": "green", "Yellow Lamp Glass": "Yellow",
                    "Blue Lamp Glass": "blue"})}),
    "Handmaiden Fedora": dict(
        second=True, head="Shell", repaints=True, base=["CROSSArmor_hm_Helmet01"], limbs={}, sizes={}, paints={}, extras={},
        coats={"Color": {"Black and Grey": "CROSSomod_skin_BlackGrey_standard", "White and Red": "CROSSomod_CE_Material_White",
                         "Private Eye Tan": "CROSSomod_skin_tan"}}),
    "Secret Service Armor": dict(
        second=True, repaints=True, base=["ClothesFatiguesPreWar"], limbs=limbs("XXX_Armor_SS"),
        sizes={"Full": None}, paints=secret_service_paints(), extras={}),
    # The Enforcer and Turncoat pieces take the metal armor's sizes. Its finishes don't show on them, so they are not paints.
    # The plate helmet has nothing that changes its look, so it is not made modular.
    "Enforcer Armor": dict(
        second=True, repaints=True, base=[], limbs=limbs("Armor_Enforcer"),
        sizes={"Light": METAL + "Size_A", "Medium": METAL + "Size_B", "Heavy": METAL + "Size_C"},
        paints=on(("Torso", "Left Arm", "Right Arm"), "Enforcer Paint", "Enforcer_Material_Minuteman")
               | on(("Torso", "Left Arm", "Right Arm"), "No Paint", "Enforcer_Material_NoPaint")
               | on(("Torso",), "Turncoat Paint", "Enforcer_Material_ExMinuteman"),
        extras={}),
    "Turncoat Armor": dict(
        second=True, repaints=True, base=[], limbs=limbs("Armor_Turncoat"),
        sizes={"Light": METAL + "Size_A", "Medium": METAL + "Size_B", "Heavy": METAL + "Size_C"},
        plain=("Torso",), without=[("Torso", "Medium"), ("Torso", "Heavy")],
        paints=on(("Torso",), "Turncoat Paint", "Enforcer_Material_ExMinuteman") | on(("Torso",), "No Paint", "Enforcer_Material_NoPaint"),
        extras={}),       # the paints don't show on its arms
    "Enforcer Helmet": dict(
        second=True, head="Helmet", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Helmet": ("Armor_Enforcer_Helmet", {shown: ("mod_armor_Enforcer_Helmet_Size_" + end, []) for shown, end in
                    {"Medium Helmet": "B", "Light Helmet": "A", "Heavy Helmet": "C"}.items()})},
        coats=enforcer_head()),
    "Turncoat Gas Mask": dict(second=True, head="Shell", repaints=True, base=["Armor_Turncoat_GHelmet"], limbs={}, sizes={},
                              paints={}, extras={}, coats=enforcer_head()),
    "Secret Service Helmet": dict(second=True, head="Shell", repaints=True, base=["XXX_Armor_SS_Helmet"], limbs={}, sizes={},
                                  paints={}, extras={}, coats={"Color": secret_service_paints()}),
    "Heavy BoS Armor": dict(
        second=True, repaints=True, base=["ClothesFatiguesPreWar"],
        limbs={"Torso": "Armor_HeavyBos_torso", "Left Arm": "Armor_HeavyBos_LArm", "Right Arm": "Armor_HeavyBOS_Rarm",
               "Left Leg": "Armor_HeavyBoS_LLeg", "Right Leg": "Armor_HeavyBoS_Rleg"},
        sizes={"Full": None}, paints=heavy_bos_paints(), coats={"Decal": heavy_bos_decals()}, extras={}),
    "Heavy BoS Helmet": dict(
        second=True, head="Helmet", repaints=True, base=["Armor_HeavyBoS_Helmettest"], limbs={}, sizes={}, paints={}, extras={},
        meshes={"Helmet": {"B-35C Helmet": "Helmet_HeavyBOS_mod"}},
        coats={"Color": heavy_bos_paints()}),      # its decals don't show, and its other visors take the glass away
    "BOS Armor": dict(
        second=True, base=["Armor_New_Bos_gloves"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Uniform": {"Long Sleeves": "Armor_New_Bos_Longsleeve", "T-Shirt": "Armor_New_Bos_Tshirt",
                            "Layered T-Shirt": "Armor_New_Bos_LongsleeveT"},
                "Vest": {"No Vest": None, "Vest": ("Armor_New_Bos_Vest", "New_Bos_Vest_no_pockets"),
                         "Pocketed Vest": ("Armor_New_Bos_Vest", "New_Bos_Vest_Kit")},
                "Left Arm Plate": {"No Left Arm Plate": None, "Left Arm Plate": "Armor_New_Bos_ArmLeft"},
                "Right Arm Plate": {"No Right Arm Plate": None, "Right Arm Plate": "Armor_New_Bos_ArmRight"},
                **{f"{side} Leg Plate": {f"No {side} Leg Plate": None, f"Light {side} Leg Plate": f"Armor_New_Bos_Leg{side}Lite",
                                         f"Heavy {side} Leg Plate": (heavy, "New_Bos_legs_no_pockets"),
                                         f"Pocketed {side} Leg Plate": (heavy, "New_Bos_leg_Kit")}
                   for side, heavy in (("Left", "Armor_New_Bos_LegLeftHeavy"), ("Right", "Armor_New_Bos_RightLeftHeavy"))},
                "Backpack": {"No Backpack": None, "Backpack": "Armor_New_Bos_Scrib_bag", "Hard Pack": "Armor_New_Bos_Troopbag"}},
        coats=bos_uniform_color()),
    "BOS Armor Helmet": dict(second=True, head="Shell", base=["Armor_Bos_new_Helmet"], limbs={}, sizes={}, paints={}, extras={},
                             coats={"Color": {"Brotherhood Grey": None, "Scout Camo": "New_Bos_Helmet_Camo"}}),
    # The 2077 mod's other colors are low-resolution placeholders.
    "2077 Suit": dict(
        third=True, whole="Footwear", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Footwear": ("CROSSArmo_77_outfit01", {shown: ("CROSSomod_Outfit_AddonIndex_" + end, []) for shown, end in
                    {"Sneakers": "1", "Military Boots": "2"}.items()})},
        pieces={"Jacket": {"No Jacket": None, "Jacket with Collar": ("CROSSArmo_77_Overcoat01", "CROSSomod_Overcoat_AddonIndex_1"),
                           "Jacket without Collar": ("CROSSArmo_77_Overcoat01", "CROSSomod_Overcoat_AddonIndex_2")},
                "Gloves": {"Gloves": "CROSSArmo_77_gloves01"}},
        coats=colors_2077() | {
            "Decal": cross("CROSSomod_outfitpatch_", {f"{shown} Decal": end for shown, end in {
                "Default": "default", "No": "None", "Army": "Army", "Arasaka": "Arasaka", "Bear": "Bear", "AMS": "BlackPurple",
                "Brotherhood": "Brotherhood", "Enclave": "Enclave", "Gunner": "Gunner", "Hamada Red": "Hamada-Yellowred",
                "Hamada White": "Hamada-White", "Hornet": "Hornet", "Institute": "Institute", "Medic": "medic", "Owl": "Owl",
                "Pill": "Akira", "Vault Boy": "Vault_EN", "Japanese Vault Boy": "Vault_JP", "Wolf": "Wolf"}.items()}),
            "Glow": cross("CROSSomod_ExtraColor_", {f"{shown} Glow": end for shown, end in {
                "Orange": "Default", "Yellow": "Yellow", "White": "white", "Green": "green", "Purple": "Purple",
                "Light Blue": "LightBlue", "Red": "Red", "Blue": "Blue"}.items()})}),
    "2077 Headset": dict(
        third=True, head="Mask", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Mask": ("CROSSArmo_77_Headset01", {shown: ("CROSSomod_Mask_AddonIndex_" + end, []) for shown, end in
                    {"Oni Holo Mask": "1", "Headset Alone": "2", "Faceless Holo Mask": "3"}.items()})},
        coats=colors_2077()),
    "Vertibird Flight Suit": dict(
        third=True, whole="Harness", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Harness": ("CROSSArmo_bsj_Outfit01", {shown: ("CROSSomod_Outfit_Index_" + end, []) for shown, end in
                    {"Harness": "01", "No Harness": "02"}.items()})},
        pieces={"Jacket": {"No Jacket": None, "Jacket": ("CROSSArmo_bsj_Overcoat", "CROSSomod_Chest_IndexMod_01"),
                           "Sleeveless Jacket": ("CROSSArmo_bsj_Overcoat", "CROSSomod_Chest_IndexMod_02")},
                "Gloves": {"Gloves": "CROSSArmo_bsj_gloves"}},
        coats=flight_colors()),
    "Vertibird Flight Helmet": dict(
        third=True, head="Helmet", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Helmet": ("CROSSArmo_bsj_head01", {shown: ("CROSSomod_Helmet_Index" + end, []) for shown, end in
                    {"Closed Helmet": "01", "Open Helmet": "02", "Helmet without Goggles": "03"}.items()})},
        meshes={"Helmet Armor": {"No Helmet Armor": "CROSSomod_HelmetAddon_Disabled", "Helmet Armor": "CROSSomod_HelmetAddon_Enabled"}},
        coats=flight_colors() | {"Goggles": cross("CROSSomod_maskglass_", {f"{shown} Goggles": end for shown, end in {
            "Gold": "Gold", "Light Blue": "blue2", "Blue": "Blue", "Enclave Green": "Green", "Light Green": "Green_light",
            "Orange": "Orange", "Yellow": "Yellow", "Red": "Red", "Grey": "Grey"}.items()})}),
    "PMC Operator Suit": dict(
        third=True, whole="Vest", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Vest": ("Outfit_Tital_PMC_Outfit", {shown: ("omod_PMC_Outfit_Vest_" + end, []) for shown, end in
                    {"Vest": "With", "No Vest": "Without", "Vest and Suit": "With_Suit", "Second Vest": "With_2",
                     "Second Vest and Suit": "With_Suit_2"}.items()})},
        pieces={"Gloves": {"Gloves": "Outfit_Tital_PMC_Gloves"}},
        coats={"Pants": pmc_cloth("Pants"), "Shirt": pmc_cloth("Shirt"),
               "Gear": {"Tan Gear": "omod_PMC_Outfit_Equipement_Material_Swap_Default",
                        "Black Gear": "omod_PMC_Outfit_Equipement_Material_Swap_Black_Red"},
               "Patch": {f"{shown} Patch": "omod_PMC_Outfit_Patch_Material_Swap_" + end for shown, end in {
                    "No": "Default", "US Flag": "1", "JTF2": "2", "UK": "3", "Canada": "4", "Vietnam": "5", "Brazil": "BR", "Skull": "GR",
                    "Made in France": "FR", "Ukraine": "UKR", "Iran": "IR", "Russia": "RU", "Wales": "6"}.items()}}),
    "PMC FAST-MT Helmet": dict(
        # The helmet itself leaves the long hair (slot 31) alone, or the head looks bald without the balaclava, which hides it.
        third=True, head="Helmet", repaints=True, worn={30}, base=["Helmet_Tital_PMC_Fast_Code"], limbs={}, sizes={}, paints={}, extras={},
        meshes={"Helmet": {"Helmet with Straps": "omod_PMC_Helmet_FAST_1", "Helmet without Straps": "omod_PMC_Helmet_FAST_0"},
                "Balaclava": {"Balaclava": "omod_PMC_Helmet_Balaclava_1", "No Face Cover": "omod_PMC_Helmet_Balaclava_0"},
                "Headset": named("omod_PMC_Helmet_Lower_", {"No Headset": "0", "Headphones": "Headphones", "Ear Protection": "EarProtection",
                                                            "Mandible": "Mandibles"}),
                "Visor": named("omod_PMC_Helmet_Upper_", {"No Visor or Nightvision": "0", "Nightvision Up": "NVG_UP",
                                                          "Nightvision Down": "NVG_Down", "Visor Up": "Visor_UP", "Visor Down": "Visor_Down"})},
        coats={"Color": named("omod_PMC_Helmet_Material_Swap_", {"Black": "Black", "OD Green": "OD", "Tan": "Tan"})}),
    # The mod's vest, harness and chest rig are worn in the same place, so one of them at a time. The shirt it makes for women only,
    # and its two vest loadouts for women, are left out, and so are the
    # injured pants, which look like the others.
    "Gunner Operator Suit": dict(
        third=True, whole="Cut", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Cut": ("Outfit_Tital_GO_Outfit_Combat", {shown: ("omod_GO_Outfit_0" + end, []) for shown, end in
                    {"Combat Shirt": "1", "Rolled Combat Shirt": "2", "Rolled Combat Shirt with Sleeves": "3", "Geared Combat Shirt": "4",
                     "Geared Rolled Combat Shirt": "5"}.items()})},
        pieces={"Chest Gear": {"No Chest Gear": None,
                               "Vest": ("Armor_Tital_GO_Vest", "omod_GO_Vest_01"),
                               "Vest, Second Loadout": ("Armor_Tital_GO_Vest", "omod_GO_Vest_02"),
                               "Harness": ("Armor_Tital_GO_Harness", "omod_GO_Harness_01"),
                               "Harness with Holster": ("Armor_Tital_GO_Harness", "omod_GO_Harness_02"),
                               "Chest Rig": "Armor_Tital_GO_Chest_Rig",
                               "Vest, Third Loadout": ("Armor_Tital_GO_Vest", "omod_GO_Vest_03"),
                               "Vest, Fourth Loadout": ("Armor_Tital_GO_Vest", "omod_GO_Vest_04")},
                "Gloves": {"Gloves": "Outfit_Tital_GO_Gloves"}},
        coats={"Pants": {"Gunner Pants": "omod_PMC_Outfit_Pants_Material_Swap_Default",
                         **named("omod_GO_Outfit_Pants_Material_Swap_", {"Blue Pants": "Blue", "Coyote Pants": "Coyote", "Black Pants": "Black"})},
               "Shirt": named("omod_GO_Outfit_Shirt_Material_Swap_", {
                    "Gunner Shirt": "Gunner_Default", "White Shirt": "White", "Minutemen Shirt": "Minute", "Brotherhood Shirt": "BOS",
                    "Black Shirt": "Black", "Injured Shirt": "Gunner_Injured", "Torn Shirt": "Gunner_Torn"}),
               "Gear": named("omod_GO_Outfit_Equipement_Material_Swap_", {"Black Gear": "Default", "Coyote Gear": "Coyote"})}),
    # The other colors of the Mojave Manhunter are low-resolution placeholders.
    "Mojave Manhunter Suit": dict(
        third=True, whole="Legwear", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Legwear": ("CROSSArmo_mo_outfit01", {f"{belt}, {legs} Pants": (
                    ["CROSSomod_Outfit_Belt_Toggle_" + one, "CROSSomod_OutfitBootsToggle_" + legs.replace("-In", "In") + "Pants"], [])
                    for belt, one in (("Belt", "Enabled"), ("No Belt", "Disabled")) for legs in ("Loose", "Tucked")})},
        pieces={"Vest": {"No Vest": None, "Vest": ("CROSSArmo_mo_vest01", "CROSSomod_Vest_AddonIndex_1"),
                         "Half Vest": ("CROSSArmo_mo_vest01", "CROSSomod_Vest_AddonIndex_2")},
                "Overcoat": {"No Duster": None} | {f"{length}{cut}": ("CROSSArmo_mo_Overcoat01", "CROSSomod_Overcoat_AddonIndex_" + sleeves,
                                                                     "CROSSomod_Overcoat_LengthToggle_" + toggle)
                    for length, toggle in (("Long Duster", "Long"), ("Short Duster", "Short")) for cut, sleeves in (("", "1"), (" without Sleeves", "2"))},
                "Gloves": {"Gloves": "CROSSArmo_mo_gloves01"}},
        coats=mojave_colors()),
    "Mojave Manhunter Mask": dict(
        third=True, head="Mask", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Mask": ("CROSSArmo_mo_mask01", {shown: ("CROSSomod_Mask_AddonIndex_" + end, []) for shown, end in
                    {"Mask with Straps": "1", "Mask without Straps": "2"}.items()})},
        meshes={"Filters": cross("CROSSomod_Mask_Filters_", {"Right Filter": "02", "No Filter": "00", "Left Filter": "03", "Both Filters": "01"})},
        coats=mojave_colors()),
    "Mojave Manhunter Hat": dict(third=True, head="Shell", repaints=True, base=["CROSSArmo_mo_hat01"], limbs={}, sizes={}, paints={},
                                 extras={}, coats=mojave_colors()),
    "Stalker Suit": dict(
        third=True, repaints=True, base=["XXX_Stalker_Suit"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Jacket": {"No Jacket": None, "Spiked Jacket": "XXX_Stalker_Jacket", "Jacket": "XXX_Stalker_Jacket_No_Spikes"}},
        coats={"Pants": numbered("XXX_om_Stalker_Pants_", {"Default Pants": "Base", **{f"Camo {n} Pants": f"V{n}" for n in range(1, 6)}}),
               "Color": stalker_jacket_colors(),
               "Logo": numbered("XXX_om_Stalker_Jacket_logo_", {f"{shown} Logo": end for shown, end in {
                    "No": "No_Logo", "Brotherhood": "Brotherhood", "Children of Atom": "CoA", "Enclave": "Enclave", "Institute": "Institute",
                    "Minutemen": "Minuteman", "Underground": "Undeground"}.items()})}),
    "Stalker Hood": dict(third=True, head="Shell", repaints=True, base=["XXX_Stalker_Hood"], limbs={}, sizes={}, paints={}, extras={},
                         coats={"Color": stalker_jacket_colors()}),
    "Modern Assassin Suit": dict(
        third=True, repaints=True, base=["XXX_Modern_Assassin_Armor"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Left Arm Plate": {"No Left Arm Plate": None, "Left Arm Plate": "XXX_Modern_Assassin_Arm_Left"},
                "Right Arm Plate": {"No Right Arm Plate": None, "Right Arm Plate": "XXX_Modern_Assassin_Arm_Right"},
                "Knee Pads": {"No Knee Pads": None, "Knee Pads": "XXX_Modern_Assassin_KneePads"},
                "Gloves": {"Gloves": "XXX_Modern_Assassin_Gloves"}},
        coats={"Pants": numbered("XXX_om_Modern_Assassin_Armor_", {
                    "Default Pants": "Base", "Grey City Pants": "V1", "Chocolate Chip Pants": "V2", "Navy Pants": "V3", "Woodland Pants": "V4",
                    "Urban Pants": "V5"}),
               "Color": numbered("XXX_om_Modern_Assassin_Armor_Top_", {f"{c} Body Armor": e for c, e in
                    {"Default": "Base", "Olive": "Olive", "Sand": "Sand"}.items()}),
               "Knee Pad Color": numbered("XXX_om_Modern_Assassin_KneePads_", {f"{c} Knee Pads": e for c, e in
                    {"Default": "Base", "Olive": "Olive", "Sand": "Sand"}.items()}),
               "Glove Color": numbered("XXX_om_Modern_Assassin_Gloves_", {f"{c} Gloves": e for c, e in
                    {"Default": "Base", "Olive": "Olive", "Sand": "Sand"}.items()})}),
    "Modern Assassin Mask": dict(
        third=True, head="Shell", repaints=True, base=["XXX_Modern_Assassin_Mask"], limbs={}, sizes={}, paints={}, extras={},
        coats={"Color": numbered("XXX_om_Modern_Assassin_Mask_", {f"{s} Mask": e for s, e in
                    {"Default": "Base", "Skull": "Skull", "Clown": "Clown", "Guy Fawkes": "GuyFawkes", "Venom": "Venom"}.items()})}),
    "Recon Suit": dict(
        third=True, repaints=True, base=["XXX_Recon_Suit"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Gloves": {"Gloves": "XXX_Recon_Gloves"}},
        coats={"Color": numbered("XXX_om_Recon_Suit_", {"Default": "Color_Base", "Desert": "Desert_1", "Desert Mk. II": "Desert_2",
                    "Navy": "Navy", "Tiger": "Tiger", "Urban": "Urban", "Woodland": "Woodland_1", "Woodland Mk. II": "Woodland_2"}),
               "Chest Color": numbered("XXX_om_Recon_Chest_Color_", {f"{s} Chest": e for s, e in {"Default": "Base", "Desert": "Desert_1",
                    "Desert Mk. II": "Desert_2", "Navy": "Navy", "Tiger": "Tiger", "Urban": "Urban", "Woodland": "Woodland_1",
                    "Woodland Mk. II": "Woodland_2"}.items()}),
               "Logo": numbered("XXX_om_Recon_Suit_Logo_", {f"{s} Logo": e for s, e in {"No": "NoLogo", "Army": "Army",
                    "Minutemen": "MinuteMan", "Brotherhood": "Brotherhood", "Institute": "Institute", "Nuka-Cola": "NukaCola",
                    "Vault-Tec": "VaulTec", "Enclave": "Enclave", "Raider": "Raider", "Atom Cats": "AtomCats"}.items()})}),
    "Cyberpunk Suit": dict(
        third=True, repaints=True, base=["XXX_CyberPunk_Suit"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Jacket": {"No Jacket": None, "Jacket": "XXX_CyberPunk_Jacket", "Vest": "XXX_CyberPunk_Vest"},
                "Gloves": {"Gloves": "XXX_CyberPunk_Gloves"}},
        coats={"Color": numbered("XXX_om_CyberPunk_Suit_", {"Default": "Base", "Red Fury": "Red", "Snow White": "White",
                    "Institute": "Institute", "Cyber": "Cyber", "Army": "Army", "Vault": "Vault", "Yellow": "Yellow", "Denim": "Denim"}),
               "Logo": numbered("XXX_om_CyberPunk_Suit_Logo_", {f"{s} Logo": e for s, e in {"Default": "Base", "No": "NoLogo",
                    "Army": "Army", "Brotherhood": "Brotherhood", "Fury": "Fury", "Nuka-Cola": "NukaCola", "Vault-Tec": "VaulTec",
                    "Enclave": "Enclave", "Raider": "Raider"}.items()})}),
    "Black Widow Suit": dict(
        third=True, repaints=True, base=["XXX_Black_Widow_Gloves"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Uniform": {"Black Widow": "XXX_Black_Widow_Suit", "Tactical": "XXX_Black_Widow_Suit_Tactical"}},
        coats={"Color": numbered("XXX_om_Black_Widow_Suit_", {"Default": "Base", "Red": "Red", "White": "White", "Navy Camo": "Navy",
                    "Forest Camo": "Forest", "Desert Camo": "Desert"})}),
    "Chinese Stealth Suit": dict(
        third=True, repaints=True, base=["unoc_Armor_ChineseStealthSuit"], limbs={}, sizes={}, paints={}, extras={},
        coats={"Color": numbered("unoc_CSSMaterial_", {"Worn": "Null", "Military": "Military", "Black": "HeiGui"})}),
    "Enclave Operator Suit": dict(
        third=True, whole="Cut", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Cut": ("Outfit_Tital_EO_Outfit", {shown: ("omod_EO_Outfit_" + end, []) for shown, end in
                    {"Plain Shirt": "00", "Harness": "01", "Chest Rig": "10", "Geared Chest Rig": "11",
                     "Geared Chest Rig, Female": "12"}.items()})}),
    "Enclave Operator Balaclava": dict(
        third=True, head="Cover", repaints=True, base=[], limbs={}, sizes={}, paints={}, extras={},
        styles={"Cover": ("Armor_Tital_EO_Balaclava", {shown: ("omod_EO_Helmet_" + end, []) for shown, end in
                    {"Balaclava and Beret": "00", "Balaclava, Beret and Goggles": "01"}.items()})}),
    # The Ranger set. Its coat attachments for boots, gloves and plates only change numbers.
    "Veteran Ranger Armor": dict(
        second=True, base=["Armor_NVRangerCoat"], limbs={}, sizes={}, paints={}, extras={},
        pieces=ranger_pieces(False), coats=ranger_coats()),
    "Riot Gear Ranger Armor": dict(
        second=True, base=["Armor_NVRangerCoatRiot"], limbs={}, sizes={}, paints={}, extras={},
        pieces=ranger_pieces(True)),
    "Veteran Ranger Helmet": dict(base=["Armor_NVrangerhelm"], coats={"Color": {"Standard": None, "Desert Camo": "rangerhelm_DesCamo"}},
                                  **ranger_head()),
    "Riot Gear Ranger Helmet": dict(base=["Armor_NVrangerhelmRiot"], **ranger_head()),
    # The Gunner Operator heads are whole meshes that the mod picks between.
    "Gunner Operator Helmet": dict(
        head="Helmet", base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Helmet": ("Headgear_Tital_GD_TC_Helmet", {shown: ("omod_GD_Helmet_" + end, []) for shown, end in
                    {"Goggles Cover": "01", "Goggles": "02", "Bush Cover": "03"}.items()})}),
    "Gunner Operator Cap": dict(
        head="Headgear", base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Headgear": ("Headgear_Tital_GO_Cap", {shown: ("omod_GO_Headgear_" + end, []) for shown, end in
                    {"Cap, Headset and Balaclava": "02", "Cap and Headset": "01"}.items()})},
        coats={"Color": named("omod_GO_Cap_Material_Swap_", {"Gunner": "Gunner", "Black": "Black", "Blue": "Blue"})}),
    "Gunner Operator Gas Mask": dict(
        head="Mask", base=[], limbs={}, sizes={}, paints={}, extras={}, keywords=["ArmorBodyPartHead"],
        styles={"Mask": ("Headgear_Tital_GD_Gasmask_Geared", {shown: ("omod_GD_Gasmask_" + end, []) for shown, end in
                    {"Gas Mask, Helmet and Goggles": "01", "Gas Mask and Helmet": "02"}.items()})}),
    # A head: the mod's mask is which helmet mesh is on, and one of them is always on.
    "Galac-Tac Helmet": dict(
        head="Mask", base=[], limbs={}, sizes={}, paints={}, extras={},
        keywords=["ArmorBodyPartHead"],
        # The mod's HUD masks are these with the power armor targeting display on them, which parts don't carry.
        styles={"Mask": ("ar500GTHelmet", {shown: ("mod_armor_Ar500_" + end, []) for shown, end in {
                    "Medium Mask": "maskon", "Light Mask": "maskonlite", "Light Mask, Blacked Out": "maskondarklite",
                    "Medium Mask, Blacked Out": "maskondark", "Heavy Mask": "maskonheavy", "Heavy Mask, Blacked Out": "maskondarkheavy",
                    "Ghost's Choice, Medium": "maskonghostM", "Ghost's Choice, Heavy": "maskonghost", "Enclave Mask": "maskEnclave"}.items()})},
        # This mesh names a material that the mod doesn't have, which leaves the front mount purple.
        fixes={"Light Mask, Blacked Out": [(r"Tital\Danny\Helmet\FAST_black.bgsm", r"ar500\helmet\FAST_black.bgsm")]},
        coats={"Color": named("mod_armor_Ar500helmet_Paint_", {
                    "Black": "black", "Tan": "tan", "Green": "green", "Coyote": "Coyote", "Grey": "Gray", "Spectra": "Spectra", "Echo": "Echo",
                    "Wastelander Enclave": "Enclave_Wastlander", "Black Shark": "shark", "Grey Shark Camo": "GreyCamoShark", "Grey Camo": "GreyCamo",
                    "Black Camo": "black_Camo", "Coyote Camo": "CoyoteCamo", "Green Camo": "greencamo", "Tan Camo": "tancamo", "Dark Green": "BH",
                    "Urban Camo": "Urban_Camo", "Green Camo CADPAT": "greencamo_Alt", "Woodland Splinter Camo": "tancamo_alt",
                    "Urban Splinter Camo": "Urban_Splinter", "Tan Enclave": "Enclave_Tan", "Grey Enclave": "Enclave_Grey"}),
               "Headphones": named("mod_armor_Ar500Headphones_Paint_", {
                    "Black Headphones": "black", "Tan Headphones": "tan", "Coyote Headphones": "Coyota", "Green Headphones": "Green",
                    "Grey Headphones": "Gray"}),
               "Patch": named("mod_armor_", {
                    "No Patch": "Ar500patches", "BoS Patch": "Ar500patchesbos", "Gun's and Coffee Patch": "Ar500patchesCoffee",
                    "Blackwater Patch": "Ar500patchesblackwater",
                    "Galac-Tac Patch": "Ar500patchesGT", "Institute Patch": "Ar500patchesin",
                    "Joker 1 Patch": "Ar500patchesjoker1", "Joker 2 Patch": "Ar500patchesjoker2", "KC4M Patch": "Ar500patcheskiller",
                    "Bounty Hunter Patch": "Ar500patcheSmando", "Minutemen Patch": "Ar500patcheSMM", "NCR Patch": "Ar500patchesNCR",
                    "Peace through volume Patch": "Ar500patchespeace", "Railroad Patch": "Ar500patchesRR",
                    "Sheepdog Blue Line Patch": "Ar500patchessheepdog", "St Mike Patch": "Ar500patchesSTmike", "3% 1 Patch": "Ar500patchesST",
                    "3% 2 Patch": "Ar500patchesST1", "3% 3 Patch": "Ar500patchesST2", "BRCC Patch": "Ar500patchesBRCC",
                    "Pre-War Flag Patch": "Ar500patchesUSA", "Enclave Patch": "Ar500patchesenclave", "USA (Modern) Patch": "Ar500patchesUSAM",
                    "Blood O Neg Patch": "Ar500patchesBloodOneg", "Blood O Pos Patch": "Ar500patchesBloodOPos",
                    "Blood A Pos Patch": "Ar500patchesBloodAPos", "Blood AB Neg Patch": "Ar500patchesBloodABneg",
                    "Blood AB Pos Patch": "Ar500patchesBloodABPos", "Blood A Neg Patch": "Ar500patchesBloodANeg",
                    "Blood B Neg Patch": "Ar500patchesBloodBneg", "Blood B Pos Patch": "Ar500patchesBloodBpos", "Bye Falicia Patch": "Ar500patchesBye",
                    "Boobaa Patch": "Ar500patchesBoba", "CBD Patch": "Ar500patchesCBD", "Creasy Bear Patch": "Ar500patchesCreasy",
                    "Diabeetus Patch": "Ar500patchesDiabet", "Dick-in-a-patch Patch": "Ar500patchesDick", "Frag Out Patch": "Ar500patchesfrag",
                    "Fuck Yarself Patch": "Ar500patchesfuck", "Would you like to know more? Patch": "Ar500patchesKnowmore",
                    "Life Taker Patch": "Ar500patchesLifetaker", "Low Life Patch": "Ar500patchesLowlife",
                    "Uncomfortably Moist Patch": "Ar500patchesMoist", "Shit Hawks Patch": "Ar500patchesShithawks",
                    "Swingline Stapler Patch": "Ar500patchesStapler", "The Child Patch": "Ar500patchesthechild", "TK-421 Patch": "Ar500patchesTK421",
                    "Violence Patch": "Ar500patchesViolence", "Tactical Yukon Patch": "Ar500patchesyukon", "ATF Patch": "Ar500patchesAtf",
                    "Enclave Task Force Patch": "Ar500patchesTaskforce", "End Bloodlines Patch": "Ar500patchesEndblood",
                    "Admit 1 Patch": "Ar500patchesVAl", "BoS Battle Flag Patch": "Ar500patchesBosBattle", "Admit 1 Blue Line Patch": "Ar500patchesVAlB",
                    "UC of Mando Patch": "Ar500UCM", "UC of Mandalor Patch": "Ar500patchesUCM", "ACE Patch": "new_Ar500patchACE",
                    "Operator Chan Patch": "new_Ar500patchChan", "Screamer Patch": "new_Ar500patchMedic", "Space Gunner Patch": "new_Ar500patchGunner",
                    "Nuka-Cola Patch": "new_Ar500patchCola", "Toss a Cap Patch": "Ar500patchesCaps"})}),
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
    # The game's own sets that are worn by limb, and Nuka-World's.
    "Raider Armor": dict(
        third=True, base=[], limbs=limbs("Armor_RaiderMod"),
        sizes={"Light": None, "Medium": "mod_armor_RaiderMod_*_Size_B", "Heavy": "mod_armor_RaiderMod_*_Size_C"},
        paints={}, extras={},
        pieces={"Underclothes": {"Road Leathers": "Armor_Raider_Underarmor", "Raider Leathers": "Armor_RaiderMod_Underarmor"}}),
    "Synth Armor": dict(
        third=True, base=["Armor_Synth_Underarmor"], limbs=limbs("Armor_Synth"),
        sizes={"Light": "mod_armor_Synth_*_Size_A", "Medium": "mod_armor_Synth_*_Size_B", "Heavy": "mod_armor_Synth_*_Size_C"},
        paints={}, extras={}),
    "Robot Armor": dict(
        third=True, base=["Armor_Raider_Underarmor"], limbs=limbs("DLC01_Armor_Robot"),
        sizes={"Light": METAL + "Size_A", "Medium": METAL + "Size_B", "Heavy": METAL + "Size_C"},
        paints={}, extras={}),
    "Marine Armor": dict(
        third=True, base=["DLC03_Armor_Marine_UnderArmor_Body"], limbs=limbs("DLC03_Armor_Marine"), sizes={"Standard": None},
        paints={}, extras={}),
    "Trapper Armor": dict(
        third=True, base=["DLC03_Armor_Trapper_Underarmor"], limbs=limbs("DLC03_Armor_Trapper_Size_B"),
        sizes={"Light": None, "Heavy": None}, size_armor={"Heavy": limbs("DLC03_Armor_Trapper_Size_C")}, paints={}, extras={}),
    "Disciples Armor": nuka_suit("Disciples", nuka("Disciples", "Light", "_01"), nuka("Disciples", "Heavy", "_A"),
                                 {"Wrapped": "01", "Strapped": "02", "Metal": "03", "Spiked": "04"}),
    "Operators Armor": nuka_suit("Operators", nuka("Operators", "Light", ("_01", "")) | {"Torso": "DLC04_Armor_Operators_Light_Torso_01"},
                                 nuka("Operators", "Heavy", "_A"), {"Suit": "01", "Second Suit": "02", "Third Suit": "03", "Fourth Suit": "04"}),
    "Pack Armor": nuka_suit("Pack", nuka("Pack", "Light"), nuka("Pack", "Heavy"),
                            {"Sweater and Furry Pants": "04", "Ripped Shirt": "03", "Sweater and Shorts": "05"}),
    # The Umbrella soldiers' outfits: the Alpha Team's by role, and the UC operator with its choice of vest. The other USS
    # outfits have nothing to change.
    "USS Alpha Team Armor": dict(
        third=True, whole="Role", base=["Gloves_USS"], limbs={}, sizes={}, paints={}, extras={},
        styles={"Role": ("Outfit_USS_Alpha_Team", {shown: ("omod_USS_Outfit_Alpha_Team_" + shown.replace(" ", ""), [])
                    for shown in ("Operator", "Specialist", "Leader", "Lone Wolf")})}),     # its "Hunk" textures are missing
    "UC Operator Armor": dict(
        third=True, base=["Outfit_USS_DMC_Operator", "Gloves_USS_RE2R_Hunk"], limbs={}, sizes={}, paints={}, extras={},
        pieces={"Vest": {shown: ("Vest_DMC_UC", "omod_UC_Vest_" + end) for shown, end in
                    {"Umbrella Corps Plate Carrier": "2", "Plate Carrier": "4", "Tactical Vest": "3", "Light Vest": "1_Hunk"}.items()}
                | {"No Vest": None}}),
    # The plate carriers of the AR500 mod, each its own armor there, over the game's fatigues.
    "AR500 Vest": dict(
        third=True, base=["ClothesFatiguesPreWar"], limbs={}, sizes={}, paints={}, extras={}, coats={"Fatigues": {"Standard": None, **CAMOS}},
        pieces={"Vest": {f"{color} {kind}": f"ar500{stem}{end}" for kind, stem, ends in (
                    ("Plate Carrier", "smooth_", ("L", "Lblack", "LGreen")),
                    ("Three Magazine Vest", "30x3_", ("ltan", "lTanblack", "lTangreen")),
                    ("One Magazine Vest", "30x1_", ("l", "lBlack", "lGreen")),
                    ("Six Magazine Vest", "30x6_", ("l", "lBlack", "lGreen")),
                    ("Medic Vest", "Medic_", ("L", "LBlack", "LGreen"))) for color, end in zip(("Tan", "Black", "Green"), ends)}
                | {"No Vest": None}}),
    "Galac-Tac Armor": galactac(),
}
