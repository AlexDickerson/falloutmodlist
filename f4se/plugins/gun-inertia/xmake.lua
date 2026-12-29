target("GunInertia", function()
    set_version("0.1.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "GunInertia",
        author = "AlexDickerson",
        description = "The gun in hand lags behind the view and settles, in first person"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    set_pcxxheader("src/pch.h")
end)

-- The motion has no game dependency, so it is tested without the game.
target("GunInertiaTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src")
    add_tests("default")
end)
