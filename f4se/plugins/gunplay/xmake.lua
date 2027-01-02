add_requires("minhook v1.3.4")

target("IronManGunplay", function()
    set_version("1.0.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "IronManGunplay",
        author = "AlexDickerson",
        description = "Ammo, magazines, reloads, fire modes, handling, damage and noise of guns"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_packages("minhook")  -- damage-threshold
    add_files("main.cpp", "*/src/*.cpp")
    add_includedirs(
        "ammo-switch/include",
        "damage-threshold/include",
        "gun-noise/include",
        "magazines/include",
        "rig/include",
        "select-fire/include",
        "../ui/field-inventory/include"
    )
    set_pcxxheader("pch.h")
end)

-- The tests of each feature. They need no game.
includes("*/xmake.lua")
