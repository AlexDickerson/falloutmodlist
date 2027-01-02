target("IronManVisuals", function()
    set_version("1.0.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "IronManVisuals",
        author = "AlexDickerson",
        description = "Muzzle flashes, gun lights, night vision and world colors"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("main.cpp", "*/src/*.cpp")
    add_includedirs(
        "gun-lights/include"
    )
    set_pcxxheader("pch.h")
end)

-- The tests of each feature. They need no game.
includes("*/xmake.lua")
