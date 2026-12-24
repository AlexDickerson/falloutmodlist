target("PowerArmorWeapons", function()
    set_version("0.1.3")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "PowerArmorWeapons",
        author = "AlexDickerson",
        description = "Limits the listed weapons to power armor, for the player and human NPCs"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)
