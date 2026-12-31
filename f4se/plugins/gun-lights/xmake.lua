target("GunLights", function()
    set_version("0.2.1")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "GunLights",
        author = "AlexDickerson",
        description = "Keys for the flashlight and the laser on the gun in hand"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include")
    set_pcxxheader("src/pch.h")
end)

-- The rules have no game dependency, so they are tested without the game.
target("GunLightsTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
