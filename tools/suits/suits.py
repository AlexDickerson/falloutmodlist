"""The suits. Pieces and looks are editor IDs, as in tools/outfits/outfits.txt.

base     pieces that every version of the suit has
limbs    zone: the armor piece it can wear
sizes    name: look. * becomes Torso, Arm or Leg. The class (light, medium, heavy) comes from IronManArmorTiers.esp.
paints   name: look, or a list of (material, replacement). None is the armor's own color.
extras   attach point name: {option: gear line of outfits.txt}. "None" is added and is the default.
"""
WHITE = [("armor\\leather\\Torso.BGSM", "IronManSuits\\LeatherTorsoWhite.BGSM"),
         ("armor\\leather\\TorsoMetalPieces.BGSM", "IronManSuits\\LeatherMetalWhite.BGSM"),
         ("armor\\leather\\TorsoStuds.BGSM", "IronManSuits\\LeatherStudsWhite.BGSM")]

SUITS = {
    "Leather Armor": dict(
        base=["Armor_Raider_Underarmor"],
        limbs={"Torso": "Armor_Leather_Torso", "Left Arm": "Armor_Leather_ArmLeft", "Right Arm": "Armor_Leather_ArmRight",
               "Left Leg": "Armor_Leather_LegLeft", "Right Leg": "Armor_Leather_LegRight"},
        sizes={"Light": "mod_armor_Leather_*_Size_A", "Medium": "mod_armor_Leather_*_Size_B", "Heavy": "mod_armor_Leather_*_Size_C"},
        paints={"Brown": None, "Shadowed": "mod_armor_Leather_*_Material_3B", "White": WHITE},
        extras={}),
    "BoS Recon Armor": dict(
        base=["CROSSArmor_Bos_Outfit", "CROSSArmor_Bos_LongCoat", "CROSSArmor_Bos_Gloves"],
        limbs={}, sizes={}, paints={},
        extras={"Belt": {"Belt": "bos_belt", "Belt with Pouches": "bos_pouches"}, "Radio": {"Radio": "bos_radio"},
                "Coat Belt": {"Coat Belt": "bos_coatbelt"}, "Armband": {"Armband": "bos_armband"}}),
}
