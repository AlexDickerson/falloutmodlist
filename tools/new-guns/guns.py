"""What build.py does to each further gun mod. Part numbers are the mods' own object IDs.

Per mod:
  plugin   the mod's plugin
  only     slot -> the parts of that slot that are kept; its other parts are retired
  gone     further retired parts
  rename   mod name -> name on the list (made-up brands, long names)
  names    part -> name, where one part needs its own
  capacity part -> rounds, where the real gun differs
  irons    parts that are iron sights (no zoom)
  include  slot -> the part whose light or laser, and changes to the gun, every part giving that slot takes on:
           the mod's lasers and lights are casings, lit by a second part (casings.py)
  guns     the guns, each with four spawn builds

Color copies are found by their names (see colors() in build.py) and retired. A slot with one part left has no
recipe for it: there is nothing to choose.
"""

F4 = "fallout4.esm"
MUNITIONS = "munitions - an ammo expansion.esl"
ADVANCED = "munitions - advanced calibers.esp"

A45 = (F4, 0x01F66A)
A9 = (MUNITIONS, 0xFAF)
A22 = (MUNITIONS, 0xFB1)
A556 = (F4, 0x01F278)
A762 = ("dlcnukaworld.esm", 0x037897)
A12G = (F4, 0x01F673)
A4G = (MUNITIONS, 0x5)
A939 = (MUNITIONS, 0x30)
A50 = (F4, 0x01F279)
A338 = (ADVANCED, 0xAE)
A408 = (ADVANCED, 0x19)

SIGHT = (F4, 0x022499)
NULL_MUZZLE, SHOTGUN_RANGE = (F4, 0x04F21D), (F4, 0x0498A1)


def sig(plugin, weapon, full, item, ammo, weight, sight, builds):
    return dict(weapon=weapon, full=full, item=item, ammo=ammo, weight=weight, sidearm=True, own_slot=sight,
                builds=builds)


# names that are the same in the three Black Ops 6 guns
BO6_NAMES = {
    "K&S Red Dot": "Tube Red Dot Sight", "OM3 '92 Holo": "Holo Sight Mk I", "Pinpoint Holoscout": "Holo Sight Mk II",
    "Accu-Spot Ultra Holo": "Holo Sight Mk III", "K&S Thermal Holo": "Thermal Holo Sight",
    "Kepler Red Dot": "Red Dot Sight", "R&K Multizoom": "Variable Zoom Sight", "Prismatech 4X": "4x Prism Sight",
    "Pinpoint Hybrid": "Hybrid Sight Mk I", "Prismapoint Hybrid": "Hybrid Sight Mk II",
    "Otero Red Dot": "Open Red Dot Sight", "Remuda Mini Reflex": "Mini Reflex Sight Mk I",
    "Otero Micro Dot": "Micro Red Dot Sight", "Kepler Microflex": "Mini Reflex Sight Mk II",
    "Merlin Mini": "Mini Reflex Sight Mk III", "Prismatech Reflex": "Reflex Sight Mk I",
    "Volzhskiy Reflex": "Reflex Sight Mk II", "Merlin Reflex": "Reflex Sight Mk III",
    "Dobrych MF Reflex": "Reflex Sight Mk IV", "ACCU-Spot Reflex": "Reflex Sight Mk V", "Willis 3X": "3x Sight",
    "Jason Armory 2x": "2x Sight", "Otero Thermal 2x": "2x Thermal Sight", "Blandwell 7x Scope": "7x Scope",
    "Dobrych 4x": "4x Sight", "Fast Motion Laser": "Compact Laser", "Steady Aim Laser": "Box Laser",
    "Strelok Laser": "Tube Laser", "Tactical Laser": "Tactical Laser Box", "Empty": "No Laser",
}

MODS = [
    dict(
        plugin="SigSauerP220.esp", tr="SigSauerP220_TR.esp",
        only={"ap_SigSauerP220_Damage": (0x17952,), F4 + ":024004": (0x1796C,), F4 + ":02249F": (0x17956,),
              "ap_SigSauerP220_LSO": (0x1792F, 0x17930), "ap_SigSauerP220_Materials": ()},
        rename={"Flashlight Foxtrot 2": "Foxtrot 2 Flashlight", "Glowing": "Glow Sights",
                "FAB Defence": "FAB Rail Adapter"},
        names={0x1798A: "Iron Sights"},
        capacity={0x1796D: 8}, irons=(0x1798A, 0x1909D),
        guns=[sig("SigSauerP220.esp", 0x179A8, "SIG Sauer P220", "P220", A45, 2.4, "ap_SigSauerP220_Sight", (
            ("Service pistol", (0x17951, 0x17956, 0x1796D, 0x1796C, 0x1798A, 0x17952, 0x1796E, 0x17979)),
            ("Glow sights", (0x17951, 0x17956, 0x1796D, 0x1796C, 0x1909D, 0x17952, 0x1796E, 0x17979)),
            ("Reflex", (0x17951, 0x17956, 0x1796D, 0x1796C, 0x17996, 0x17952, 0x1796E, 0x17979)),
            ("Light", (0x17951, 0x17956, 0x1796D, 0x1796C, 0x1798A, 0x17952, 0x1796E, 0x17978, 0x1797D)),
        ))],
    ),
    dict(
        plugin="SigSauerP226.esp", tr="SigSauerP226_TR.esp",
        only={"ap_SigSauerP226_Damage": (0x1522F,), F4 + ":024004": (0x15265,), F4 + ":02249F": (0x15237,),
              "ap_SigSauerP226_LSO": (0x15238, 0x15239), "ap_SigSauerP226_Materials": ()},
        rename={"Glowing": "Glow Sights", "Suppressor Gemtech Tundra": "Gemtech Tundra Suppressor",
                "Suppressor Gemtech 9 Lunar Short": "Gemtech Lunar Short Suppressor",
                "Suppressor Gemtech 9 Lunar": "Gemtech Lunar Suppressor",
                "Suppressor Rugged Obsidian 9": "Obsidian 9 Suppressor",
                "Suppressor Rugged Obsidian 9 Short": "Obsidian 9 Short Suppressor",
                "Suppressor Ryder9 Ti2": "Ryder 9 Ti2 Suppressor", "Suppressor Illusion 9": "Illusion 9 Suppressor",
                "Suppressor Osprey 2": "Osprey Suppressor"},
        names={0x15288: "Iron Sights"}, irons=(0x15288, 0x1909E),
        guns=[sig("SigSauerP226.esp", 0x15298, "SIG Sauer P226", "P226", A9, 2.4, "ap_SigSauerP226_Sight", (
            ("Service pistol", (0x1522D, 0x15237, 0x1524B, 0x15265, 0x15288, 0x1522F, 0x1525C)),
            ("Light", (0x1522D, 0x15237, 0x1524B, 0x15265, 0x15288, 0x1522F, 0x1525C, 0x15271)),
            ("Reflex", (0x1522D, 0x15237, 0x1524B, 0x15265, 0x15286, 0x1522F, 0x1525C)),
            ("Suppressed", (0x1522E, 0x1524F, 0x15237, 0x1524C, 0x15265, 0x15288, 0x1522F, 0x1525C)),
        ))],
    ),
    dict(
        plugin="SigSauerP322.esp", tr="SigSauerP322_TR.esp",
        only={"ap_SigSauerP322_Damage": (0x149B0,), F4 + ":024004": (0x149C9,), F4 + ":02249F": (0xFA1,),
              "ap_SigSauerP322_LSO": (0x132A2, 0x132A3), "ap_SigSauerP322_Materials": ()},
        rename={"Glowing": "Glow Sights", "Sig Romeo2": "Romeo2", "Sig Romeo Zero": "Romeo Zero",
                "Sig Romeo Zero FDE": "Romeo Zero FDE", "Suppressor GM-22": "GM-22 Suppressor",
                "Suppressor SRD22X": "SRD22X Suppressor"},
        names={0x149D4: "Iron Sights"}, capacity={0x149BF: 20}, irons=(0x149D4, 0x190A1),
        guns=[sig("SigSauerP322.esp", 0x14A09, "SIG Sauer P322", "P322", A22, 1.4, "ap_SigSauerP322_Sight", (
            ("Service pistol", (0x149AF, 0xFA1, 0x149BF, 0x149C9, 0x149D4, 0x149B0, 0x149D7)),
            ("Light", (0x149AF, 0xFA1, 0x149BF, 0x149C9, 0x149D4, 0x149B0, 0x149D7, 0x149BA)),
            ("Reflex", (0x149AF, 0xFA1, 0x149BF, 0x149C9, 0x14A00, 0x149B0, 0x149D7)),
            ("Suppressed", (0xF9E, 0x149D9, 0xFA1, 0x149BF, 0x149C9, 0x149D4, 0x149B0, 0x149D7)),
        ))],
    ),
    dict(
        plugin="SigSauerP365.esp", tr="SigSauerP365_TR.esp",
        only={"ap_SigSauerP365_Damage": (0x151B0,), F4 + ":024004": (0x151AF,), F4 + ":02249F": (0x151BB,),
              "ap_SigSauerP365_LSO": (0x132A6, 0x132A7)},
        rename={"Glowing": "Glow Sights", "Docter Mini C": "Docter Sight C Mini"},
        names={0x151F3: "Iron Sights"}, irons=(0x151F3, 0x190A2),
        guns=[sig("SigSauerP365.esp", 0x15202, "SIG Sauer P365 XMacro", "P365", A9, 1.3, "ap_SigSauerP365_Sight", (
            ("Service pistol", (0x15203, 0x151BB, 0x15204, 0x151AF, 0x151F3, 0x151B0, 0x15205)),
            ("Glow sights", (0x15203, 0x151BB, 0x15204, 0x151AF, 0x190A2, 0x151B0, 0x15205)),
            ("Reflex", (0x15203, 0x151BB, 0x15204, 0x151AF, 0x151F4, 0x151B0, 0x15205)),
            ("Light", (0x15203, 0x151BB, 0x15204, 0x151AF, 0x151F3, 0x151B0, 0x15205, 0x151E5)),
        ))],
    ),
    dict(
        plugin="HK45.esp",
        only={F4 + ":024004": (0x20,), "ap_Ammo": (0x4D2C,), "ap_gun_Scope1": (0x4CA8, 0x4CA9),
              "ap_HK45Light": (0x4D10,), "ap_HoloLaser": (0x4D19,), "ap_NcLaser": (0x4D1C,),
              "ap_LaserRed": (0x4D1F,)},
        include={"ap_HK45Light": 0x4D10, "ap_HoloLaser": 0x4D19},
        rename={"MK23 II Socom Suppressor": "Mk23 Suppressor", "Osprey .45": "Osprey 45 Suppressor",
                "Advanced Armament Corp Ti-Rant 45 Short suppressor": "Ti-Rant 45 Suppressor",
                "BANISH 45": "Banish 45 Suppressor",
                "V Seven Weapon Systems Helios Linear Compensator 45ACP": "Helios Compensator",
                "V Seven Weapon Systems Helios Linear Compensator 45ACP Black": "Helios Compensator Black",
                "KVP XL 45ACP Linear Compensator": "KVP Compensator", "Iron": "Iron Sights",
                "Thread protector": "Thread Protector",
                "Inforce APL Handgun Weapon Mounted Light": "Inforce APL Light",
                "Inforce APCL Handgun Weapon Mounted Light": "Inforce APLc Light",
                "Trijicon RMR reflex sight": "Trijicon RMR", "Trijicon RMR reflex sight FDE": "Trijicon RMR FDE",
                "SIG SAUER Foxtrot1x": "Foxtrot1x Light", "SIG SAUER Foxtrot1x FDE": "Foxtrot1x Light FDE"},
        names={0x4CA8: "No Night Sights", 0x4CA9: "Tritium Sights"},
        irons=(0x4C7B,),
        guns=[dict(weapon=0x1E, full="Heckler & Koch HK45C", item="HK45C", ammo=A45, weight=2.0, sidearm=True,
                   own_slot=SIGHT, builds=(
                       ("Service pistol", (0x20, 0x21, 0x4C7B, 0x4C7E, 0x4C8D, 0x4D2C, 0x4CA8)),
                       ("Light", (0x20, 0x21, 0x4C7B, 0x4C7E, 0x4C97, 0x4D10, 0x4D2C, 0x4CA9)),
                       ("Reflex", (0x20, 0x21, 0x4C89, 0x4C7E, 0x4C8D, 0x4D2C, 0x4CA8)),
                       ("Suppressed", (0x20, 0x22, 0x4C7B, 0x4C80, 0x4C8D, 0x4D2C, 0x4CA9)),
                   ))],
    ),
    dict(
        plugin="M2Agency.esp", tr="M2AgencyTacticalReloadPatch.esp",
        only={F4 + ":024004": (0x810,), "ap_Agency_Ammo": (0xFCC,), "ap_gun_Agency_Materials": (0x1F63,),
              "ap_Agency_ModRailRightLSOptions": (0xFEF, 0xFF0), "ap_Agency_ModRailLeftLSOptions": (0x1000, 0x1001)},
        gone=(0x1FCC,),
        rename={"Stock": "Field Stock", "Stock w/ Pistol Grip": "Pistol Grip Stock",
                "Stock Folded w/ Pistol Grip": "Folded Pistol Grip Stock", "Long": "Long Magazine Tube",
                "Short": "Short Magazine Tube", "CMB Muzzle Break": "CMB Muzzle Brake",
                "Suppressor Osprey": "Osprey Suppressor", "Standard": "Iron Sights", "AGENCY": "Agency Angled Grip", "Thread protector": "Thread Protector"},
        names={0x810: "Standard Receiver", 0x80E: "Standard Barrel"},
        irons=(0x1028,),
        guns=[dict(weapon=0x800, full="Benelli M2", item="M2", ammo=A12G, own_slot="ap_Agency_Scope", builds=(
            ("Field", (0x80E, 0x810, 0x811, 0xFCC, 0xFD4, 0x1011, 0x1028, 0x1F63, 0x1005, 0xFE6, 0xFF4)),
            ("Tactical", (0x80E, 0x810, 0x1FC2, 0xFCC, 0xFD3, 0x101C, 0x1028, 0x1F63, 0x1005, 0xFE6, 0xFED)),
            ("Reflex", (0x80E, 0x810, 0x1FC2, 0xFCC, 0xFD3, 0x1011, 0x1F7D, 0x1F63, 0x1005, 0xFE4, 0xFF4)),
            ("Suppressed", (0x80E, 0x810, 0x1FC2, 0xFCC, 0xFD4, 0x1020, 0x1F87, 0x1F63, 0xFFD, 0xFE6, 0xFF4)),
        ))],
    ),
    dict(
        plugin="Groza.esp", tr="Groza_TR.esp", no_scripts=True,
        only={F4 + ":024004": (0x3F6A,), "ap_Groza_Mag": (0x3EBB,), "ap_Groza_Damage": (0xAFED,),
              "ap_Groza_LSOptions": (0x3E8D, 0x3E8E), "ap_Groza_GL": ()},
        gone=(0x3EAD,),  # the grenade launcher: its own round, a switcher item and scripts that print debug messages
        rename={"Ots-14 Mag (9x39mm)": "20-Round Magazine", "Laser and Spot OFF": "Laser and Light Off",
                "Laser and Spot ON": "Laser and Light On", "Grip": "Foregrip Barrel",
                "Suppressor": "Suppressed Barrel", "Bakelite": "Bakelite Grip", "Plastic": "Plastic Grip",
                "AK12": "AK-12 Grip", "FAB": "FAB Grip", "MOE": "MOE Grip", "ZenitCo RK-3": "RK-3 Grip",
                "Laser": "Laser Sight"},
        names={0xFF2: "Short Barrel", 0x3F6A: "Standard Receiver", 0x3EC8: "Plastic Handguard", 0x3E37: "Wood Handguard",
               0x3EC7: "Tactical Handguard", 0x3F3B: "Custom Handguard", 0x3FB6: "Iron Sights", 0xFB6: "Iron Sights",
               0x3FBC: "Iron Sights", 0x3EDA: "No Sight"},
        irons=(0xFB6, 0x3FBC),
        guns=[dict(weapon=0xFF1, full="KBP OTs-14 Groza", item="Groza", ammo=A939, own_slot="ap_Groza_PistolGrip",
                   fire=("auto",), desc="Switches between semi and full auto.", builds=(
                       ("Service rifle", (0x3F6A, 0x3EBB, 0x3E37, 0xFB6, 0x3EAC, 0xAFED, 0x3EC0)),
                       ("Reflex", (0x3F6A, 0x3EBB, 0x3EC8, 0x3FAF, 0x3EAC, 0xAFED, 0x3ECA)),
                       ("Tactical", (0x3F6A, 0x3EBB, 0x3EC7, 0x3EE0, 0x3EAC, 0xAFED, 0x3ECE, 0x3F24, 0x17A4)),
                       ("Suppressed", (0x3F6A, 0x3EBB, 0x3EC7, 0x3F15, 0xFA6, 0xAFED, 0x3FE7, 0x3F23, 0x17A4)),
                   ))],
    ),
    dict(
        plugin="PigAAMKS23.esp",
        only={F4 + ":024004": (0xFB1, 0x12F16), "ap_gun_Mag25mm": (), F4 + ":05D4D7": (0x17B18,)},
        rename={"Folded stock": "Folded Stock", "Standard Sights": "Iron Sights"},
        names={0x17B18: "Buckshot"},
        unique_parts=(0x12F16,),  # the Molniyeotvod's receiver keeps its own round
        irons=(0x1756,),
        guns=[dict(weapon=0x1277C, full="KS-23", item="KS-23", ammo=A4G, own_slot=SIGHT, builds=(
            ("Service shotgun", (SHOTGUN_RANGE, 0x1F03, 0x1754, 0xFB1, 0x1756, NULL_MUZZLE, 0x17B18)),
            ("Folding", (SHOTGUN_RANGE, 0x1F03, 0x12F1A, 0xFB1, 0x1756, NULL_MUZZLE, 0x17B18)),
            ("Long", (SHOTGUN_RANGE, 0xFA3, 0x1751, 0xFB1, 0x1756, NULL_MUZZLE, 0x17B18)),
            ("Suppressed", (SHOTGUN_RANGE, 0x1F03, 0x1754, 0xFB1, 0x18A56, 0x1759, 0x17B18)),
        ))],
    ),
    dict(
        plugin="Winters_Katt-AMR.esp", tr="Winters_Katt-AMR_TR_Patch.esp",
        only={F4 + ":024004": (0x1F48,), "ap_Katt-AMR_Damage": (0x179E,), "ap_Katt-AMR_AmmoType": (0x29AE,),
              "ap_Katt-AMR_Sprint": (0x29E0,)},
        rename={
            "Tempus Aura Heavy Long Barrel": "Heavy Long Barrel", "Zang-34 Barrel": "Long Barrel",
            'Peroition 24" Short Barrel': "Short Barrel", "Tyrannical LX9 Grip": "Target Grip",
            "FSS Macth Assault Grip": "Assault Grip", "Phantom Grip": "Skeleton Grip",
            "Singer LR Grip": "Marksman Grip", "Tacgrip": "Tactical Grip", "BMV-338": "Compensator Mk I",
            "Cronen DM338": "Compensator Mk II", "Shred CP90": "Compensator Mk III", "XKR Kraken": "Compensator Mk IV",
            "TA CG76": "Compensator Mk V", "AP-390 Flash Hider": "Flash Hider Mk I", "Ported DZ38": "Flash Hider Mk II",
            "Dark KX50 Flash Hider": "Flash Hider Mk III", "Demon Helix T7": "Flash Hider Mk IV",
            "NilSound 90": "Suppressor Mk I", "FTAC Dreadnaught": "Suppressor Mk II",
            "FTAC Reaper": "Suppressor Mk III", "Bruen Agent 90": "Suppressor Mk IV",
            "Talon Sixteen": "Suppressor Mk V", "EXF Relentless-40": "Suppressor Mk VI",
            "Schlager 3.4X": "3.4x Scope", "Forge Tac Delta 4": "4x Scope Mk I", "Cronen Zero-P Optic": "4x Scope Mk II",
            "SZ Bullseye Optic": "4x Scope Mk III", "DR582 Hybrid Sight": "Hybrid Sight Mk I",
            "DR582 Hybrid Sight (Folded)": "Hybrid Sight Mk I (Folded)", "Hybrid Firepoint": "Hybrid Sight Mk II",
            "SZ Vortex-90": "Hybrid Sight Mk III", "SZ Vortex-90 (Folded)": "Hybrid Sight Mk III (Folded)",
            "Thermo-Optic X9": "Thermal Hybrid Sight", "Thermo-Optic X9 (Folded)": "Thermal Hybrid Sight (Folded)",
            "BPZ40 Hybrid": "Hybrid Sight Mk IV", "SZ Oscar-9": "Hybrid Sight Mk V", "Angel-40 4.8X": "4.8x Scope",
            "Angel-40 4.8X (Folded)": "4.8x Scope (Folded)", "DXS Coriolis V4": "Marksman Scope",
            "Signal 50 8X": "8x Scope", "SP-X 80 6.6X": "6.6x Scope", "MCPR-300 9.5X": "9.5x Scope",
            "Corio 13X VRS": "13x Scope", "Raptor-FVM40": "Long Range Scope Mk I",
            "Luca Field-6": "Long Range Scope Mk II", "Requiem-9 Heavy Bolt": "Heavy Bolt",
            "Ephemeral Quickbolt": "Light Bolt", "Level Aim Bipod": "Bipod Mk I", "Cornerstone Bipod": "Bipod Mk II",
            "XTEN Stable Shot": "Bipod Mk III", "SZ 1mw PEQ": "Laser Box Mk I", "Schlager PEQ Box IV": "Laser Box Mk II",
            "1mw Laser Box": "Laser Box Mk III", "Stovl DR Laser Box": "Laser Box Mk IV",
            "Corio LAZ-44 V3": "Laser Box Mk V", "Corvus PEQ Beam-5": "Laser Box Mk VI",
            "FSS OLE-V Laser": "Laser Box Mk VII", "FTAC Grimline Laser": "Laser Box Mk VIII",
            "Canted Vibro-Dot7": "Canted Laser", "Luminate-44": "Weapon Light Mk I", "DXS Flash 90": "Weapon Light Mk II",
        },
        names={0x1EFD: "Standard Muzzle Brake", 0x29AE: "Standard", 0x2957: "No Attachment"},
        irons=(0x28F5,),
        guns=[dict(weapon=0x1, full="AMSD OM 50 Nemesis", item="OM 50", ammo=A50, own_slot="ap_Katt-AMR_Scope", builds=(
            ("Service rifle", (0x1F48, 0x1FE1, 0x10, 0x13, 0x179E, 0x1EFD, 0x1F57, 0x2822, 0x1FFC, 0x28E1, 0x2957, 0x29AE, 0x29E0)),
            ("Iron sights", (0x1F48, 0x28F5, 0x28DB, 0x13, 0x179E, 0x1EFD, 0x1F57, 0x2822, 0x1FFC, 0x28E1, 0x2957, 0x29AE, 0x29E0)),
            ("Long range", (0x1F48, 0x2993, 0x28D9, 0x290C, 0x179E, 0x1EFD, 0x2914, 0x28FE, 0x1FFC, 0x2919, 0x2957, 0x29AE, 0x29E0)),
            ("Suppressed", (0x1F48, 0x2981, 0x10, 0x290D, 0x179E, 0x2937, 0x1F57, 0x28FF, 0x1FFC, 0x28E1, 0x2958, 0x29AE, 0x29E0)),
        ))],
    ),
    dict(
        plugin="L118A2.esp",
        only={F4 + ":024004": (0x1, 0x206D), "ap_gun_Mat": (0x1B,), "ap_Ammo_Universal": (0x1EF1,),
              "ap_Reticle_Acog": (0x3922,), "ap_Reticle_Specter": (0x38ED,),
              "ap_EFTLight": (0x1FF3,), "ap_HoloLaser": (0x1FF5,), "ap_NcLaser": (0x1FFA,),
              "ap_LaserRed": (0x1FFF,)},
        include={"ap_EFTLight": 0x1FF3, "ap_HoloLaser": 0x1FF5, "ap_LaserRed": 0x1FFF},
        rename={"Standard w/o Sight": "Standard Muzzle without Sight", "Iron": "Iron Sights", "Folded": "Folded Bipod",
                "Unfolded": "Unfolded Bipod", "Sidemount": "Side Mount", "6x": "6x Zoom", "8x": "8x Zoom",
                "12x": "12x Zoom", "20x": "20x Zoom"},
        names={0x23: "Standard Cheek Rest", 0x24: "Raised Cheek Rest", 0x208B: "Standard Cheek Rest",
               0x208C: "Raised Cheek Rest", 0x2A: "No Bipod", 0x2099: "No Bipod", 0x2092: "Iron Sights",
               0x1EF1: "Standard", 0x1B: "Standard", 0x3922: "Standard", 0x38ED: "Standard",
               0x1E: "", 0x2091: ""},
        items={"C14": "C14", "L118A2": "L115A3", "": "L115/C14"},
        irons=(0x43, 0x2092),
        guns=[
            dict(weapon=0x2, full="Accuracy International L115A3", item="L115A3", ammo=A338, own_slot=SIGHT, builds=(
                ("Service rifle", (0x1, 0xF, 0x1FD4, 0x1FDA, 0x35, 0x1B, 0x1E, 0x23, 0x2B, 0x3F, 0x1EF1, 0x1FCE)),
                ("Iron sights", (0x1, 0xF, 0x43, 0x35, 0x1B, 0x1E, 0x23, 0x2A, 0x3F, 0x1EF1)),
                ("Long range", (0x1, 0x12, 0x1FD4, 0x1FDA, 0x218F, 0x1B, 0x1E, 0x24, 0x2C, 0x3F, 0x1EF1, 0x1FCE)),
                ("Suppressed", (0x1, 0xF, 0x46, 0x2062, 0x3B, 0x1B, 0x1E, 0x23, 0x2B, 0x3F, 0x1EF1, 0x1FCE)),
            )),
            dict(weapon=0x206C, full="PGW C14 Timberwolf", item="C14", ammo=A338, own_slot=SIGHT, builds=(
                ("Service rifle", (0x206D, 0x2071, 0x2976, 0x2972, 0x2075, 0x1B, 0x2091, 0x208B, 0x2131, 0x1EF1, 0x1FCE)),
                ("Iron sights", (0x206D, 0x2071, 0x2092, 0x2075, 0x1B, 0x2091, 0x208B, 0x2099, 0x1EF1)),
                ("Folded", (0x206D, 0x2072, 0x2147, 0x1FDA, 0x2075, 0x1B, 0x2091, 0x208C, 0x212F, 0x1EF1, 0x1FCE)),
                ("Suppressed", (0x206D, 0x2071, 0x2145, 0x2062, 0x2076, 0x1B, 0x2091, 0x208B, 0x2131, 0x1EF1, 0x1FCE)),
            )),
        ],
    ),
    dict(
        plugin="[COD]BO6Hugo.esp", tr="[COD]BO6Hugo_TR_patch.esp",
        only={F4 + ":024004": (0x636A,), "ap_Shared_Ammunition": (0xC5D7,), "ap_Shared_Damage": (0xC5D8,),
              "ap_Shared_Perks": (0xC5DD,)},
        rename=dict(BO6_NAMES, **{"Iron Sight": "Iron Sights", "None": "Standard Handguard",
                                  "Marksman Bipod": "Marksman Bipod"}),
        names={0x636A: "Standard Receiver", 0xC5B2: "Standard Scope", 0x635D: "Standard", 0xC5D7: "Standard",
               0xC5D8: "Standard", 0xC5DD: "Standard"},
        irons=(0x630F,),
        guns=[dict(weapon=0x6304, full="CheyTac M200", item="M200", ammo=A408, own_slot="ap_BO6_Hugo_Scope", builds=(
            ("Service rifle", (0x636A, 0x630D, 0x630E, 0x6310, 0x635D, 0x6366, 0x6363, 0xC5B2, 0x63B1, 0xC67F, 0xC5D7, 0xC5D8, 0xC5DD)),
            ("Iron sights", (0x636A, 0x630D, 0x630E, 0x6310, 0x635D, 0x6366, 0x6363, 0x630F, 0x63B1, 0xC67F, 0xC5D7, 0xC5D8, 0xC5DD)),
            ("Long range", (0x636A, 0xC61E, 0xC62A, 0xC620, 0x635D, 0xC62E, 0xC6AC, 0xC67D, 0x63B1, 0xC67F, 0xC5D7, 0xC5D8, 0xC5DD)),
            ("Suppressed", (0x636A, 0x630D, 0xC62B, 0x6310, 0x635D, 0x6366, 0xC6AE, 0xC67E, 0xC625, 0xC67F, 0xC5D7, 0xC5D8, 0xC5DD)),
        ))],
    ),
    dict(
        plugin="[COD]BO6Kent.esp", tr="[COD]BO6Kent_TR_patch.esp",
        only={F4 + ":024004": (0xB757,), "ap_Shared_Ammunition": (0x27FA,), "ap_Shared_Damage": (0x27FB,),
              "ap_Shared_Perks": (0x2800,)},
        rename=BO6_NAMES,
        names={0xB757: "Standard Receiver", 0x1ED2: "Iron Sights", 0x3086: "Standard", 0x27FA: "Standard",
               0x27FB: "Standard", 0x2800: "Standard", 0x9147: "Standard Handguard"},
        irons=(0x1ED2,),
        guns=[dict(weapon=0xF99, full="Heckler & Koch HK433", item="HK433", ammo=A556, own_slot="ap_BO6Kent_Scope",
                   fire=("auto",), desc="Switches between semi and full auto.", builds=(
                       ("Service rifle", (0xB757, 0x1ECF, 0x1ED0, 0x1ED2, 0x1ED3, 0x9147, 0x6B52, 0x11AA1, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x3929)),
                       ("Reflex", (0xB757, 0x1ECF, 0x1ED0, 0x3958, 0x1ED3, 0x393A, 0x6B52, 0x11AA1, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x3929)),
                       ("Marksman", (0xB757, 0x3935, 0x3946, 0x3952, 0x1ED3, 0x393B, 0x3931, 0x3942, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x3929)),
                       ("Suppressed", (0xB757, 0x1ECF, 0x3944, 0x394A, 0x39B2, 0x393C, 0x392F, 0x393F, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x392B)),
                   ))],
    ),
    dict(
        plugin="[COD]BO6Gilroy.esp", tr="[COD]BO6Gilroy_TR_patch.esp",
        only={F4 + ":024004": (0xB757,), "ap_Shared_Ammunition": (0x27FA,), "ap_Shared_Damage": (0x27FB,),
              "ap_Shared_Perks": (0x2800,)},
        gone=(0x39E4,),  # the M67 magazine changes the round
        rename=BO6_NAMES,
        names={0xB757: "Standard Receiver", 0x1ED2: "Iron Sights", 0x3086: "Standard", 0x27FA: "Standard",
               0x27FB: "Standard", 0x2800: "Standard", 0x9147: "Standard Handguard"},
        irons=(0x1ED2,),
        guns=[dict(weapon=0xF99, full="IWI Galil ACE 32", item="Galil ACE", ammo=A762, own_slot="ap_BO6_Gilroy_Scope",
                   fire=("auto",), desc="Switches between semi and full auto.", builds=(
                       ("Service rifle", (0xB757, 0x1ECF, 0x1ED0, 0x1ED2, 0x1ED3, 0x9147, 0x6B52, 0x11AA1, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x393B)),
                       ("Reflex", (0xB757, 0x1ECF, 0x1ED0, 0x39BC, 0x1ED3, 0x3947, 0x6B52, 0x11AA1, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x393B)),
                       ("Marksman", (0xB757, 0x3970, 0x395D, 0x39B6, 0x1ED3, 0x3948, 0x3943, 0x3959, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x393B)),
                       ("Suppressed", (0xB757, 0x1ECF, 0x395B, 0x39AE, 0x39E3, 0x3949, 0x3941, 0x3956, 0x27FA, 0x2800, 0x27FB, 0x3086, 0x393D)),
                   ))],
    ),
]

# The 15 grenades and mines keep their records; only their recipes go, and the three copies stay unused.
GRENADES = "BH_GrenadePack_Russian.esp"

# gun mods' changes to vanilla records that the plugin writes itself
MODDABLE_LIST = (F4, 0x1E32C9)
NO_INJECTION = ("PigAAMKS23.esp", "Groza.esp")   # quests that would put guns into loot, or run the launcher
