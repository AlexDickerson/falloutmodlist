target("IronManGameplay", function()
    set_version("1.0.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "IronManGameplay",
        author = "AlexDickerson",
        description = "What SPECIAL, power armor and crafting do"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("main.cpp", "*/src/*.cpp")
    add_includedirs(
        "derived-stats/include"
    )
    set_pcxxheader("pch.h")
end)

-- The tests of each feature. They need no game.
includes("*/xmake.lua")
