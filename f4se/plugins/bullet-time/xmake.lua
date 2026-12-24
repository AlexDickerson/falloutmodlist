target("BulletTime", function()
    set_version("0.2.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "BulletTime",
        author = "AlexDickerson",
        description = "Slows time while aiming, by an amount that depends on the type of gun"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- When time slows has no game dependency, so it is tested without the game.
target("BulletTimeTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
