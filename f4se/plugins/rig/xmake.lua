target("Rig", function()
    set_version("0.4.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "Rig",
        author = "AlexDickerson",
        description = "A worn rig decides what the player can reach in a fight, with a screen for its pouches"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include", "../field-inventory/include", "../magazines/include", "../ammo-switch/include")
    set_pcxxheader("src/pch.h")
end)

-- The rules have no game dependency, so they are tested without the game.
target("RigTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
