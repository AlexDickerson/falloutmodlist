target("GunSounds", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "GunSounds",
        author = "AlexDickerson",
        description = "Makes the player's gunshots from one recording, shaped by round, barrel and muzzle device"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- Making the sounds has no game dependency, so it is tested without the game.
target("GunSoundsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
