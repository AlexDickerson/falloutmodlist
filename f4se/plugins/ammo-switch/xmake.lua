target("AmmoSwitch", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "AmmoSwitch",
        author = "AlexDickerson",
        description = "Switches the ammo type of the gun in hand with one key"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include", "../magazines/include")
    set_pcxxheader("src/pch.h")
end)

-- Choosing the next ammo has no game dependency, so it is tested without the game.
target("AmmoSwitchTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
