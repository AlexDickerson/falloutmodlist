target("IronManUI", function()
    set_version("1.0.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "IronManUI",
        author = "AlexDickerson",
        description = "Our own HUD, inventory, item cards, previews and prompts"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("main.cpp", "*/src/*.cpp")
    add_includedirs(
        "field-inventory/include",
        "hud/include",
        "item-card-info/include",
        "../gameplay/derived-stats/include",
        "../gunplay/damage-threshold/include",
        "../gunplay/gun-noise/include",
        "../gunplay/magazines/include",
        "../gunplay/rig/include",
        "../gunplay/select-fire/include",
        "../gunplay/weapon-strength/include",
        "../visuals/gun-lights/include"
    )
    add_syslinks("user32")  -- worn-preview
    add_syslinks("ole32", "windowscodecs")  -- field-inventory: the map picture as a JPEG
    set_pcxxheader("pch.h")
end)

-- The tests of each feature. They need no game.
includes("*/xmake.lua")
