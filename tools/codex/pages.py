"""The pages of the bestiary, and the names of what is on them. Edit this file to add or move a page."""

# group, page, what it is, [[tab, editor ID of an NPC or a leveled NPC list], ...]
# With one entry, the tabs are made from the different creatures in the list.
ENEMIES = [
    ("People", "Raider", "Human", [
        ["Gunman", "LvlRaider"], ["Automatic", "LvlRaiderAuto"], ["Melee", "LvlRaiderMelee"], ["Grenadier", "LvlRaiderGrenade"],
        ["Boss", "LvlRaiderBoss"], ["Power armor", "LvlRaiderPowerArmor"]]),
    ("People", "Forged", "Human", [
        ["Gunman", "LvlForged"], ["Flamer", "LvlForgedFlamer"], ["Melee", "LvlForgedMelee"], ["Grenadier", "LvlForgedGrenadier"], ["Boss", "LvLForged_Boss"]]),
    ("People", "Gunner", "Human", [
        ["Semi-auto", "LvlGunnerSemiAuto"], ["Automatic", "LvlGunnerAuto"], ["Shotgun", "LvlGunnerShotgun"], ["Sniper", "LvlGunnerSniper"],
        ["Melee", "LvlGunnerMelee"], ["Boss", "LvlGunnerBoss"], ["Power armor", "LvlGunnerBoss_PowerArmor"]]),
    ("People", "Triggerman", "Human", [["Gunman", "LvlTriggerman"], ["Pistol", "LvlTriggermanPistol"], ["Melee", "LvlTriggermanMelee"]]),
    ("People", "Rust Devil", "Human", [["Gunman", "DLC01LvlBotRaider"], ["Melee", "DLC01LvlBotRaiderMelee"]]),
    ("People", "Brotherhood of Steel", "Human", [
        ["Semi-auto", "LvlBoSSoldier_CombatArmor_Semi"], ["Automatic", "LvlBoSSoldier_CombatArmor_Auto"], ["Scribe", "LvlBoSScribe"],
        ["Power armor", "LvlBoSSoldier_PowerArmor_Auto"], ["Big gun", "LvlBoSSoldier_PowerArmor_BigGun"]]),
    ("People", "Minuteman", "Human", [["Minuteman", "LvlMinuteman"]]),
    ("People", "Railroad Agent", "Human", [["Agent", "LvlRRagent"]]),
    ("People", "Child of Atom", "Human", [["Member", "LvlChildrenofAtom"], ["Boss", "LvlChildrenofAtomBoss"]]),
    ("People", "Pillar of the Community", "Human", [["Member", "LvlPrewarCultist"], ["Boss", "LvlPrewarCultistBoss"]]),
    ("People", "Scavenger", "Human", [["Scavenger", "LvlScavenger"]]),
    ("People", "Diamond City Security", "Human", [["Guard", "LvlSecurityDiamondCity"]]),
    ("People", "Compound Guard", "Human", [["Guard", "LvlCovenantHQSecurity"]]),
    ("Mutants", "Super Mutant", "Mutated human", [
        ["Rifle", "LvlSupermutantRifle"], ["Automatic", "LvlSupermutantAuto"], ["Melee", "LvlSupermutantMelee"], ["Grenadier", "LvlSupermutantGrenade"],
        ["Minigun", "LvlSupermutantMinigun"], ["Missile launcher", "LvlSupermutantMissile"], ["Boss", "LvlSupermutantBoss"]]),
    ("Mutants", "Suicider", "Mutated human", [["Suicider", "LvlSupermutantSuicider"]]),
    ("Mutants", "Behemoth", "Mutated human", [["Behemoth", "LvlSMBehemoth"]]),
    ("Mutants", "Mutant Hound", "Mutated dog", [["Hound", "LvlMutantHound"]]),
    ("Mutants", "Feral Ghoul", "Ghoul", [["Ghoul", "LvlFeralGhoul"]]),
    ("Mutants", "Glowing One", "Ghoul", [["Glowing One", "LvlFeralGhoulGlowingOne"]]),
    ("Synths", "Synth", "Synth", [["Rifle", "LvlSynth"], ["Automatic", "LvlSynthAuto"], ["Melee", "LvlSynthMelee"], ["Boss", "LvlSynthBoss"], ["Institute", "LvlSynth_Institute"]]),
    ("Synths", "Courser", "Synth", [["Courser", "LvlSynthCourser"]]),
    ("Creatures", "Deathclaw", "Mutated reptile", [["Deathclaw", "LvlDeathclaw"]]),
    ("Creatures", "Yao Guai", "Mutated bear", [["Yao Guai", "LvlYaoGuai"]]),
    ("Creatures", "Radscorpion", "Mutated scorpion", [["Radscorpion", "LvlRadscorpion"]]),
    ("Creatures", "Mirelurk", "Mutated crab", [["Mirelurk", "LvlMirelurkCrab"]]),
    ("Creatures", "Mirelurk Hunter", "Mutated lobster", [["Hunter", "LvlMirelurkHunter"]]),
    ("Creatures", "Mirelurk King", "Mutated turtle", [["King", "LvlMirelurkKing"]]),
    ("Creatures", "Mirelurk Queen", "Mutated crab", [["Queen", "LvlMirelurkQueen"]]),
    ("Creatures", "Mole Rat", "Mutated rodent", [["Mole Rat", "LvlMolerat"]]),
    ("Creatures", "Mongrel", "Dog", [["Mongrel", "LvlViciousDog"], ["Raider dog", "LvlRaiderDog"]]),
    ("Creatures", "Radstag", "Mutated deer", [["Radstag", "LvlRadStag"]]),
    ("Creatures", "Bloodbug", "Mutated insect", [["Bloodbug", "LvlBloodbug"]]),
    ("Creatures", "Bloatfly", "Mutated insect", [["Bloatfly", "LvlBloatfly"]]),
    ("Creatures", "Stingwing", "Mutated insect", [["Stingwing", "LvlStingwing"]]),
    ("Creatures", "Radroach", "Mutated insect", [["Radroach", "LvlRadRoach"]]),
    ("Robots", "Protectron", "Robot", [["Protectron", "LvlProtectron"]]),
    ("Robots", "Mr. Handy", "Robot", [["Mr. Handy", "LvlMrHandy_Standard"]]),
    ("Robots", "Mr. Gutsy", "Robot", [["Mr. Gutsy", "LvlMrGutsy"]]),
    ("Robots", "Assaultron", "Robot", [["Assaultron", "LvlAssaultron"]]),
    ("Robots", "Sentry Bot", "Robot", [["Sentry Bot", "LvlSentryBot"]]),
    ("Robots", "Eyebot", "Robot", [["Eyebot", "LvlEyeBot"]]),
    ("Robots", "Turret", "Machine", [["Bubble", "LvlTurretBubble"], ["Tripod", "LvlTurretTripod"]]),
    ("Robots", "Robobrain", "Robot", [["Robobrain", "DLC01LvlMechRoboBrain"]]),
    ("Robots", "Mechanist Robot", "Robot", [["Mechanist", "DLC01LvlMechBot"], ["Rust Devil", "DLC01LvlBotRaiderBot_Random"]]),
]

# The gun families of IronMan_GunFamilies.txt, in the order of the list.
GUN_GROUPS = [("pistol", "Pistols"), ("smg", "Submachine guns"), ("shotgun", "Shotguns"), ("semi", "Semi-auto rifles"), ("assault", "Automatic rifles"),
              ("bolt", "Bolt and lever actions"), ("lmg", "Machine guns"), ("energy", "Energy weapons"), ("", "Heavy and special")]
# Guns without a family that fire one of these are energy weapons.
ENERGY_ROUNDS = "Cell|Cartridge|Core|Charge|Gamma|Alien"

# These tabs are in power armor, which the game puts around them from outside their inventory.
HEADS = {"Feral Ghoul": "fallout4.esm|08EC49"}  # a skin of its own, one of several
SUITS = ("Power armor", "Big gun")
SUIT_ARMOR = 100  # the tier of every suit, see tools/armor-tiers
RAIDER_SUIT = ["Armor_Power_Raider_Torso", "Armor_Power_Raider_Helm", "Armor_Power_Raider_ArmLeft", "Armor_Power_Raider_ArmRight", "Armor_Power_Raider_LegLeft", "Armor_Power_Raider_LegRight"]
FRAMES = {"Raider": "ArmorPoweredFrameRaider", "Brotherhood of Steel": "ArmorPoweredFrameBOS"}  # what is under the plates
SOLDIER_SUIT = [i.replace("Raider", "T60") for i in RAIDER_SUIT]
