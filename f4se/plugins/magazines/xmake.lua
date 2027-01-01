target("Magazines", function()
    set_version("0.9.0")
    add_rules("ironman.plugin")
    add_rules("commonlibf4.plugin", {
        name = "Magazines",
        author = "AlexDickerson",
        description = "Reloads swap magazines during a fight instead of drawing on loose ammo"
    })
    -- never copy into a game or mod folder as a side effect of building
    set_values("commonlib.plugin.install", false)
    add_files("src/*.cpp")
    add_includedirs("include", "../rig/include", "../ammo-switch/include")
    set_pcxxheader("src/pch.h")
end)

-- Counting magazines has no game dependency, so it is tested without the game.
target("MagazinesTests", function()
    set_kind("binary")
    set_default(false)
    add_files("tests/*.cpp")
    add_includedirs("src", "../../shared")
    add_tests("default")
end)
